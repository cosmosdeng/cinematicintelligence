"""WeMM-Video Transformers 适配器（PRD Phase 3）。

-   revision 固定（TECHNICAL_DECISIONS D-04），trust_remote_code=True 保留；
-   模型懒加载并复用，进程内共享单例（不得每次调用重新加载）；
-   GPU 推理以锁串行化，避免并发踩显存；
-   失败抛 ModelExecutionError，不返回空结果；
-   记录耗时与显存占用（PRD Phase 3 步骤 9）。
"""

import logging
import threading
import time
from pathlib import Path

logger = logging.getLogger("cinematic.wemm")

from app.domain.modeling import (
    AudioAnalysisConfig,
    AudioAnalysisResult,
    ImageAnalysisConfig,
    ImageAnalysisResult,
    ModelExecutionError,
    ResourceUsage,
    VideoAnalysisConfig,
    VideoAnalysisResult,
)

DEFAULT_MODEL_ID = "tencent/WeMM-Video-2B"
DEFAULT_REVISION = "f569414674a7452f60352c2981ee68f7c548e7f8"


class ModelOOMError(ModelExecutionError):
    """显存不足（或注入模拟的 OOM）。可释放模型后 retry。"""


def _is_oom(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return "out of memory" in msg or "cuda" in msg and "memory" in msg or isinstance(exc, MemoryError)


class WeMMTransformersAdapter:
    def __init__(
        self,
        model_id: str = DEFAULT_MODEL_ID,
        revision: str = DEFAULT_REVISION,
        device_map: str = "auto",
    ):
        self._model_id = model_id
        self._revision = revision
        self._device_map = device_map
        self._processor = None
        self._model = None
        self._lock = threading.Lock()
        self._load_lock = threading.Lock()
        self._last_used = time.monotonic()
        self._idle_ttl_s = None

    # ---- 模型加载（复用） ----

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        with self._load_lock:  # 双检锁：并发首载只加载一次（Phase 8）
            if self._model is not None:
                return
            self._load()

    def _load(self) -> None:
        try:
            import torch
            from transformers import AutoModelForImageTextToText, AutoProcessor
        except Exception as exc:
            raise ModelExecutionError(f"导入 transformers/torch 失败: {exc}") from exc

        try:
            self._processor = AutoProcessor.from_pretrained(
                self._model_id,
                revision=self._revision,
                trust_remote_code=True,
            )
            self._model = AutoModelForImageTextToText.from_pretrained(
                self._model_id,
                revision=self._revision,
                trust_remote_code=True,
                dtype=torch.bfloat16,
                device_map=self._device_map,
            )
            self._model.eval()
            self._last_used = time.monotonic()
            self._start_idle_watchdog()
        except Exception as exc:
            self._processor = None
            self._model = None
            raise ModelExecutionError(
                f"加载模型失败: {self._model_id}@{self._revision}: {exc}"
            ) from exc

    # ---- 资源统计 ----

    @staticmethod
    def _gpu_snapshot() -> dict:
        import torch

        if not torch.cuda.is_available():
            return {"gpu_name": None, "device": "cpu"}
        return {
            "gpu_name": torch.cuda.get_device_name(0),
            "device": torch.cuda.get_device_name(0),
            "gpu_mem_allocated_mb": round(
                torch.cuda.memory_allocated(0) / 1024 / 1024, 1
            ),
        }

    def _start_idle_watchdog(self) -> None:
        """空闲超时卸载模型（model_idle_ttl_s）。"""
        def _watch():
            from app.config import get_settings

            ttl = get_settings().model_idle_ttl_s
            while self._model is not None:
                time.sleep(min(60, max(5, ttl // 6 or 30)))
                if self._model is None:
                    return
                if time.monotonic() - self._last_used > ttl:
                    logger.info("model idle > %ss, unloading", ttl)
                    self.release()
                    return

        t = threading.Thread(target=_watch, daemon=True, name="wemm-idle-watch")
        t.start()

    def _timeout_s(self) -> int:
        from app.config import get_settings

        return get_settings().model_timeout_s

    def release(self) -> None:
        """释放模型显存（OOM 后清理 / 空闲卸载）。"""
        with self._load_lock:
            self._model = None
            self._processor = None
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass
        logger.info("model released")

    def _generate(self, inputs, config_params: dict) -> tuple[str, ResourceUsage]:
        import torch

        self._ensure_loaded()
        assert self._model is not None and self._processor is not None

        with self._lock:
            if torch.cuda.is_available():
                torch.cuda.reset_peak_memory_stats()
                torch.cuda.synchronize()
            snapshot_before = self._gpu_snapshot()
            t0 = time.perf_counter()
            timeout_s = config_params.get("timeout_s") or self._timeout_s()
            timed_out = threading.Event()
            timer = threading.Timer(timeout_s, timed_out.set)
            timer.start()
            try:
                with torch.inference_mode():
                    output = self._model.generate(
                        **inputs,
                        max_new_tokens=config_params["max_new_tokens"],
                        do_sample=config_params.get("do_sample", False),
                    )
                if torch.cuda.is_available():
                    torch.cuda.synchronize()
            except Exception as exc:
                if _is_oom(exc):
                    self.release()
                    raise ModelOOMError(f"模型推理显存不足: {exc}") from exc
                raise ModelExecutionError(f"模型推理失败: {exc}") from exc
            finally:
                timer.cancel()
            duration_ms = int((time.perf_counter() - t0) * 1000)
            if timed_out.is_set():
                # torch.generate 不可强杀：超时为"标记+不再受理"语义（如实记录）
                raise ModelExecutionError(
                    f"模型推理超时（>{timeout_s}s，结果已产出但判超时丢弃）"
                )
            self._last_used = time.monotonic()

            completion = output[0, inputs.input_ids.shape[1] :]
            text = self._processor.tokenizer.decode(
                completion, skip_special_tokens=True
            )
            if not text.strip():
                raise ModelExecutionError("模型返回空输出")

        usage = ResourceUsage(
            duration_ms=duration_ms,
            gpu_name=snapshot_before.get("gpu_name"),
            device=snapshot_before.get("device"),
            gpu_mem_allocated_mb=snapshot_before.get("gpu_mem_allocated_mb"),
            gpu_mem_peak_mb=(
                round(torch.cuda.max_memory_allocated(0) / 1024 / 1024, 1)
                if torch.cuda.is_available()
                else None
            ),
        )
        return text, usage

    # ---- VideoUnderstandingPort ----

    def analyze_video(
        self,
        media_uri: str,
        prompt: str,
        config: VideoAnalysisConfig,
    ) -> VideoAnalysisResult:
        path = Path(media_uri)
        if not path.is_file():
            raise ModelExecutionError(f"媒体文件不存在: {path}")

        self._ensure_loaded()
        assert self._processor is not None and self._model is not None

        try:
            media_kw = (
                {"video_audio": str(path)} if config.include_audio else {"videos": str(path)}
            )
            inputs = self._processor(
                question=prompt,
                **media_kw,
                fps=config.fps,
                max_frames=config.max_frames,
                total_pixels=config.total_pixels,
                return_tensors="pt",
            ).to(self._model.device)
        except Exception as exc:
            raise ModelExecutionError(f"视频预处理失败: {exc}") from exc

        text, usage = self._generate(
            inputs,
            {"max_new_tokens": config.max_new_tokens, "do_sample": config.do_sample},
        )
        return VideoAnalysisResult(
            raw_text=text,
            model_id=config.model_id,
            model_revision=config.model_revision,
            parameters=config.model_dump(mode="json"),
            resources=usage,
        )

    def analyze_images(
        self,
        image_uris: list[str],
        prompt: str,
        config: ImageAnalysisConfig,
    ) -> ImageAnalysisResult:
        for uri in image_uris:
            if not Path(uri).is_file():
                raise ModelExecutionError(f"图片文件不存在: {uri}")
        if not image_uris:
            raise ModelExecutionError("image_uris 不能为空")

        self._ensure_loaded()
        assert self._processor is not None and self._model is not None

        try:
            inputs = self._processor(
                question=prompt,
                images=image_uris,
                return_tensors="pt",
            ).to(self._model.device)
        except Exception as exc:
            raise ModelExecutionError(f"图片预处理失败: {exc}") from exc

        text, usage = self._generate(
            inputs,
            {"max_new_tokens": config.max_new_tokens, "do_sample": config.do_sample},
        )
        return ImageAnalysisResult(
            raw_text=text,
            model_id=config.model_id,
            model_revision=config.model_revision,
            parameters=config.model_dump(mode="json"),
            resources=usage,
        )

    def analyze_audio(
        self,
        audio_uri: str,
        prompt: str,
        config: AudioAnalysisConfig,
    ) -> AudioAnalysisResult:
        path = Path(audio_uri)
        if not path.is_file():
            raise ModelExecutionError(f"音频文件不存在: {path}")

        self._ensure_loaded()
        assert self._processor is not None and self._model is not None

        try:
            inputs = self._processor(
                question=prompt,
                audio=str(path),
                return_tensors="pt",
            ).to(self._model.device)
        except Exception as exc:
            raise ModelExecutionError(f"音频预处理失败: {exc}") from exc

        text, usage = self._generate(
            inputs,
            {"max_new_tokens": config.max_new_tokens, "do_sample": config.do_sample},
        )
        return AudioAnalysisResult(
            raw_text=text,
            model_id=config.model_id,
            model_revision=config.model_revision,
            parameters=config.model_dump(mode="json"),
            resources=usage,
        )


_shared_adapter: WeMMTransformersAdapter | None = None
_shared_lock = threading.Lock()


def get_shared_adapter() -> WeMMTransformersAdapter:
    """进程内共享适配器（模型只加载一次）。"""
    global _shared_adapter
    with _shared_lock:
        if _shared_adapter is None:
            _shared_adapter = WeMMTransformersAdapter()
        return _shared_adapter

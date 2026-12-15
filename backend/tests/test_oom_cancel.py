import threading
from pathlib import Path
from uuid import uuid4

import pytest

from app.application import task_runner
from app.application.use_cases.run_model_execution import run_image_analysis
from app.domain.modeling import (
    ImageAnalysisConfig,
    ImageAnalysisResult,
    ModelExecutionError,
    ResourceUsage,
)
from app.infrastructure.models.wemm_adapter import (
    ModelOOMError,
    WeMMTransformersAdapter,
    _is_oom,
)


class OOMPort:
    def __init__(self):
        self.calls = 0

    def analyze_images(self, image_uris, prompt, config):
        self.calls += 1
        raise ModelOOMError("模型推理显存不足: CUDA out of memory")

    def analyze_video(self, *a, **k):  # pragma: no cover
        raise NotImplementedError

    def analyze_audio(self, *a, **k):  # pragma: no cover
        raise NotImplementedError


class Repo:
    def __init__(self):
        self.items = {}

    def add(self, e):
        self.items[e.id] = e
        return e

    def save(self, e):
        self.items[e.id] = e
        return e

    def find_succeeded_by_cache_key(self, key):
        return None


def test_is_oom_classifier():
    assert _is_oom(RuntimeError("CUDA out of memory. Tried to allocate"))
    assert _is_oom(MemoryError())
    assert not _is_oom(ValueError("bad input"))


def test_oom_marks_failed_and_keeps_context(tmp_path: Path):
    """注入 OOM：任务 failed、error_json 保留上下文、可 retry。"""
    img = tmp_path / "a.jpg"
    img.write_bytes(b"x")
    repo = Repo()
    port = OOMPort()

    outcome = run_image_analysis(
        exec_repo=repo, port=port, image_uris=[str(img)], prompt="p",
        config=ImageAnalysisConfig(), output_dir=tmp_path / "out",
    )
    assert outcome.execution.status == "failed"
    assert "显存不足" in outcome.execution.error_json["error"]
    assert outcome.execution.error_json["stage"] == "inference"

    # retry：换一个能成功的 Port，同输入重跑成功（失败不入缓存）
    class OkPort:
        def analyze_images(self, image_uris, prompt, config):
            return ImageAnalysisResult(
                raw_text="ok", model_id="m", model_revision="r",
                resources=ResourceUsage(duration_ms=1),
            )

        def analyze_video(self, *a, **k):
            raise NotImplementedError

        def analyze_audio(self, *a, **k):
            raise NotImplementedError

    outcome2 = run_image_analysis(
        exec_repo=repo, port=OkPort(), image_uris=[str(img)], prompt="p",
        config=ImageAnalysisConfig(), output_dir=tmp_path / "out",
    )
    assert outcome2.execution.status == "succeeded"


def test_adapter_oom_releases_model():
    """真适配器路径：generate 抛 OOM → ModelOOMError 且模型被释放。

    需要 torch（_generate 走真实推理路径）；CI 不装 ML 栈时跳过（D-10 懒加载）。
    """
    pytest.importorskip("torch")
    adapter = WeMMTransformersAdapter()
    adapter._processor = object()
    adapter._model = object()

    class FakeModel:
        def generate(self, **kw):
            raise RuntimeError("CUDA out of memory. Tried to allocate 2.00 GiB")

    class FakeInputs(dict):
        @property
        def input_ids(self):
            class T:
                shape = (1, 3)
            return T()

    adapter._model = FakeModel()
    with pytest.raises(ModelOOMError):
        adapter._generate(FakeInputs(), {"max_new_tokens": 8})
    assert adapter._model is None  # 已释放


def test_model_timeout_setting_wired():
    from app.config import get_settings
    from app.infrastructure.media import (
        ffprobe_adapter,
        frame_extraction,
        scene_detection,
    )

    s = get_settings()
    assert ffprobe_adapter._timeout_s() == s.ffprobe_timeout_s
    assert frame_extraction._timeout_s() == s.frame_extract_timeout_s
    assert scene_detection._timeout_s() == s.scene_detect_timeout_s
    adapter = WeMMTransformersAdapter()
    assert adapter._timeout_s() == s.model_timeout_s


def test_concurrent_tasks_serialized_by_semaphore():
    """并发信号量限流：max=1 时两任务串行进入临界区。"""
    task_runner.reset_semaphores()
    import app.config as config_mod

    s = config_mod.Settings(_env_file=None)
    s.max_concurrent_model_tasks = 1
    config_mod.get_settings.cache_clear()

    state = {"inside": 0, "max_inside": 0, "errors": 0}
    lock = threading.Lock()

    def worker():
        try:
            sem = task_runner.acquire("model")
            with lock:
                state["inside"] += 1
                state["max_inside"] = max(state["max_inside"], state["inside"])
            threading.Event().wait(0.05)
            with lock:
                state["inside"] -= 1
            task_runner.release(sem)
        except Exception:
            state["errors"] += 1

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert state["errors"] == 0
    assert state["max_inside"] == 1  # 串行
    task_runner.reset_semaphores()
    config_mod.get_settings.cache_clear()

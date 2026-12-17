"""模型执行记录用例：调用 VideoUnderstandingPort 并记录 ModelExecution。

-   原始文本与结构化结果写入 output_uri 指向的 JSON 文件（不可变归档）；
-   失败时记录 error_json，状态置 failed，不静默吞错（PRD Phase 3）；
-   结构化解析失败允许一次修复重试，仍失败则保存错误（PRD §9.5）。
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from app.application.ports import VideoUnderstandingPort
from app.application.task_runner import compute_cache_key
from app.application.structured_output import (
    _REPAIR_PROMPT_TEMPLATE,
    STRUCTURED_PROMPT_TEMPLATE,
    StructuredVideoAnalysis,
    parse_structured_analysis,
)
from app.domain.modeling import (
    AudioAnalysisConfig,
    ImageAnalysisConfig,
    ModelExecution,
    ModelExecutionError,
    VideoAnalysisConfig,
)


class ModelExecutionOutcome(BaseModel):
    execution: ModelExecution
    raw_text: str
    structured: StructuredVideoAnalysis | None = None


def _write_output(
    output_dir: Path,
    exec_id: UUID,
    raw_text: str,
    structured: StructuredVideoAnalysis | None,
    parse_error: str | None,
    resources: dict[str, Any],
) -> str:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{exec_id}.json"
    path.write_text(
        json.dumps(
            {
                "raw_text": raw_text,
                "structured": structured.model_dump(mode="json") if structured else None,
                "parse_error": parse_error,
                "resources": resources,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    return str(path)


def _input_fingerprint(uris: list[str]) -> str:
    """输入指纹：图片取内容 sha256（跨 run 稳定）；大文件用 path+size+mtime。"""
    import hashlib

    h = hashlib.sha256()
    for uri in uris:
        path = Path(uri)
        h.update(uri.encode("utf-8"))
        try:
            if path.stat().st_size <= 8 * 1024 * 1024:
                h.update(hashlib.sha256(path.read_bytes()).digest())
            else:
                st = path.stat()
                h.update(f"{st.st_size}:{st.st_mtime_ns}".encode())
        except OSError:
            h.update(b"missing")
    return h.hexdigest()


def _try_reuse(
    exec_repo: Any,
    cache_key: str,
    *,
    provider: str,
    config: Any,
    manifest: dict[str, Any],
    analysis_run_id: UUID | None,
) -> ModelExecutionOutcome | None:
    """缓存命中：跳过模型调用，复用归档输出并记 reused 追溯行。"""
    finder = getattr(exec_repo, "find_succeeded_by_cache_key", None)
    if finder is None:
        return None
    cached = finder(cache_key)
    if cached is None or not cached.output_uri:
        return None
    out_path = Path(cached.output_uri)
    if not out_path.is_file():
        return None
    try:
        payload = json.loads(out_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    record = ModelExecution(
        analysis_run_id=analysis_run_id,
        provider=provider,
        model_id=config.model_id,
        model_revision=config.model_revision,
        runtime="cache-hit",
        parameters_json=config.model_dump(mode="json"),
        input_manifest={**manifest, "reused": True, "reused_from": str(cached.id)},
        cache_key=cache_key,
        output_uri=cached.output_uri,
        duration_ms=0,
        status="succeeded",
        resource_json={"reused": True},
    )
    exec_repo.add(record)

    raw_text = payload.get("raw_text", "")
    structured = None
    structured_data = payload.get("structured")
    if structured_data:
        try:
            from app.application.structured_output import StructuredVideoAnalysis

            structured = StructuredVideoAnalysis.model_validate(structured_data)
        except Exception:
            structured = None
    return ModelExecutionOutcome(
        execution=record, raw_text=raw_text, structured=structured
    )


def run_video_analysis(
    *,
    exec_repo: Any,
    port: VideoUnderstandingPort,
    media_uri: str,
    prompt: str,
    config: VideoAnalysisConfig,
    output_dir: Path,
    analysis_run_id: UUID | None = None,
    structured: bool = True,
) -> ModelExecutionOutcome:
    effective_prompt = prompt
    if structured:
        effective_prompt = STRUCTURED_PROMPT_TEMPLATE.format(base_prompt=prompt)

    cache_key = compute_cache_key(
        "video", _input_fingerprint([media_uri]), effective_prompt,
        config.model_dump(mode="json"),
    )
    reused = _try_reuse(
        exec_repo, cache_key,
        provider="wemm-transformers", config=config,
        manifest={"media_uri": media_uri, "prompt": prompt},
        analysis_run_id=analysis_run_id,
    )
    if reused is not None:
        return reused

    record = ModelExecution(
        analysis_run_id=analysis_run_id,
        provider="wemm-transformers",
        model_id=config.model_id,
        model_revision=config.model_revision,
        runtime="transformers+torch",
        parameters_json=config.model_dump(mode="json"),
        input_manifest={"media_uri": media_uri, "prompt": prompt},
        cache_key=cache_key,
        status="running",
        started_at=datetime.now(timezone.utc),
    )
    exec_repo.add(record)

    t0 = time.perf_counter()
    try:
        result = port.analyze_video(media_uri, effective_prompt, config)
    except Exception as exc:
        record.status = "failed"
        record.error_json = {"stage": "inference", "error": str(exc)}
        record.completed_at = datetime.now(timezone.utc)
        record.duration_ms = int((time.perf_counter() - t0) * 1000)
        exec_repo.save(record)
        return ModelExecutionOutcome(
            execution=record, raw_text="", structured=None
        )

    raw_text = result.raw_text
    structured_result: StructuredVideoAnalysis | None = None
    parse_error: str | None = None

    if structured:
        try:
            structured_result = parse_structured_analysis(raw_text)
        except ModelExecutionError as exc:
            # 一次修复重试（PRD §9.5）
            repair_prompt = _REPAIR_PROMPT_TEMPLATE.format(
                error=exc, previous=raw_text[:4000]
            )
            try:
                retry = port.analyze_video(media_uri, repair_prompt, config)
                raw_text = raw_text + "\n---repair---\n" + retry.raw_text
                structured_result = parse_structured_analysis(retry.raw_text)
            except Exception as retry_exc:
                parse_error = f"{exc} | repair: {retry_exc}"

    resources = result.resources.model_dump(mode="json")
    record.output_uri = _write_output(
        output_dir,
        record.id,
        raw_text,
        structured_result,
        parse_error,
        resources,
    )
    record.duration_ms = result.resources.duration_ms or int(
        (time.perf_counter() - t0) * 1000
    )
    record.resource_json = resources
    record.status = "succeeded" if (not structured or structured_result) else "failed"
    if parse_error:
        record.error_json = {"stage": "parse", "error": parse_error}
    record.completed_at = datetime.now(timezone.utc)
    exec_repo.save(record)
    return ModelExecutionOutcome(
        execution=record, raw_text=raw_text, structured=structured_result
    )


def run_image_analysis(
    *,
    exec_repo: Any,
    port: VideoUnderstandingPort,
    image_uris: list[str],
    prompt: str,
    config: ImageAnalysisConfig,
    output_dir: Path,
    analysis_run_id: UUID | None = None,
) -> ModelExecutionOutcome:
    cache_key = compute_cache_key(
        "image", _input_fingerprint(image_uris), prompt,
        config.model_dump(mode="json"),
    )
    reused = _try_reuse(
        exec_repo, cache_key,
        provider="wemm-transformers", config=config,
        manifest={"image_uris": image_uris, "prompt": prompt},
        analysis_run_id=analysis_run_id,
    )
    if reused is not None:
        return reused

    record = ModelExecution(
        analysis_run_id=analysis_run_id,
        provider="wemm-transformers",
        model_id=config.model_id,
        model_revision=config.model_revision,
        runtime="transformers+torch",
        parameters_json=config.model_dump(mode="json"),
        input_manifest={"image_uris": image_uris, "prompt": prompt},
        cache_key=cache_key,
        status="running",
        started_at=datetime.now(timezone.utc),
    )
    exec_repo.add(record)

    t0 = time.perf_counter()
    try:
        result = port.analyze_images(image_uris, prompt, config)
    except Exception as exc:
        record.status = "failed"
        record.error_json = {"stage": "inference", "error": str(exc)}
        record.completed_at = datetime.now(timezone.utc)
        record.duration_ms = int((time.perf_counter() - t0) * 1000)
        exec_repo.save(record)
        return ModelExecutionOutcome(execution=record, raw_text="", structured=None)

    resources = result.resources.model_dump(mode="json")
    record.output_uri = _write_output(
        output_dir, record.id, result.raw_text, None, None, resources
    )
    record.duration_ms = result.resources.duration_ms or int(
        (time.perf_counter() - t0) * 1000
    )
    record.resource_json = resources
    record.status = "succeeded"
    record.completed_at = datetime.now(timezone.utc)
    exec_repo.save(record)
    return ModelExecutionOutcome(execution=record, raw_text=result.raw_text)


def run_audio_analysis(
    *,
    exec_repo: Any,
    port: VideoUnderstandingPort,
    audio_uri: str,
    prompt: str,
    config: AudioAnalysisConfig,
    output_dir: Path,
    analysis_run_id: UUID | None = None,
) -> ModelExecutionOutcome:
    cache_key = compute_cache_key(
        "audio", _input_fingerprint([audio_uri]), prompt,
        config.model_dump(mode="json"),
    )
    reused = _try_reuse(
        exec_repo, cache_key,
        provider="wemm-transformers", config=config,
        manifest={"audio_uri": audio_uri, "prompt": prompt},
        analysis_run_id=analysis_run_id,
    )
    if reused is not None:
        return reused

    record = ModelExecution(
        analysis_run_id=analysis_run_id,
        provider="wemm-transformers",
        model_id=config.model_id,
        model_revision=config.model_revision,
        runtime="transformers+torch",
        parameters_json=config.model_dump(mode="json"),
        input_manifest={"audio_uri": audio_uri, "prompt": prompt},
        cache_key=cache_key,
        status="running",
        started_at=datetime.now(timezone.utc),
    )
    exec_repo.add(record)
    t0 = time.perf_counter()
    try:
        result = port.analyze_audio(audio_uri, prompt, config)
    except Exception as exc:
        record.status = "failed"
        record.error_json = {"stage": "inference", "error": str(exc)}
        record.completed_at = datetime.now(timezone.utc)
        record.duration_ms = int((time.perf_counter() - t0) * 1000)
        exec_repo.save(record)
        return ModelExecutionOutcome(execution=record, raw_text="", structured=None)

    resources = result.resources.model_dump(mode="json")
    record.output_uri = _write_output(
        output_dir, record.id, result.raw_text, None, None, resources
    )
    record.duration_ms = result.resources.duration_ms or int(
        (time.perf_counter() - t0) * 1000
    )
    record.resource_json = resources
    record.status = "succeeded"
    record.completed_at = datetime.now(timezone.utc)
    exec_repo.save(record)
    return ModelExecutionOutcome(execution=record, raw_text=result.raw_text)

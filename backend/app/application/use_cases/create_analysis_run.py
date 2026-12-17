from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from app.application.errors import InvalidMediaError, NotFoundError
from app.application.ports import AnalysisRunRepository, MediaRepository
from app.application.use_cases.run_shot_pipeline import DEFAULT_CONFIG, PIPELINE_VERSION
from app.domain.timeline import AnalysisRun
from app.naming import UNDERSTANDING_COMPONENT


def create_analysis_run(
    media_repo: MediaRepository,
    run_repo: AnalysisRunRepository,
    media_id: UUID,
    config: dict[str, Any] | None = None,
) -> AnalysisRun:
    """创建分析任务（PRD FR-005/FR-006）。前置：媒体已 probe 且含视频流。"""
    media = media_repo.get(media_id)
    if media is None:
        raise NotFoundError("MediaAsset", str(media_id))
    if media.probe_json is None:
        raise InvalidMediaError(f"媒体尚未探测元数据，请先执行 probe: {media.filename}")
    if not media.has_video:
        raise InvalidMediaError(f"媒体不含视频流，无法进行 Shot 分析: {media.filename}")
    if media.duration_us is None or media.duration_us <= 0:
        raise InvalidMediaError(f"媒体缺少有效时长: {media.filename}")

    merged = {**DEFAULT_CONFIG, **(config or {})}
    run = AnalysisRun(
        media_asset_id=media_id,
        pipeline_version=PIPELINE_VERSION,
        model_manifest={
            "scene_detector": "ffmpeg-scene",
            "frame_extractor": "ffmpeg",
            "understanding_engine": UNDERSTANDING_COMPONENT,
        },
        config_json=merged,
    )
    return run_repo.add(run)

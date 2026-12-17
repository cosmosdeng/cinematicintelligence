from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class RunStatus(StrEnum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    cancelled = "cancelled"


class ReviewStatus(StrEnum):
    unreviewed = "unreviewed"
    accepted = "accepted"
    corrected = "corrected"
    rejected = "rejected"


class AnalysisRun(BaseModel):
    """一次分析配置与结果（PRD §8.3）。重新分析创建新 Run，不覆盖旧结果。"""

    id: UUID = Field(default_factory=uuid4)
    media_asset_id: UUID
    status: RunStatus = RunStatus.queued
    pipeline_version: str
    model_manifest: dict[str, Any] = Field(default_factory=dict)
    config_json: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_json: dict[str, Any] | None = None


class Scene(BaseModel):
    """场景：一个或多个连续 Shot 的聚合（PRD §8.3，FR-041）。"""

    id: UUID = Field(default_factory=uuid4)
    analysis_run_id: UUID
    index: int
    start_us: int
    end_us: int
    boundary_confidence: float | None = None
    summary: str | None = None
    review_status: ReviewStatus = ReviewStatus.unreviewed


class Shot(BaseModel):
    """镜头：连续拍摄段。时间区间左闭右开 [start_us, end_us)（PRD §8.4）。"""

    id: UUID = Field(default_factory=uuid4)
    scene_id: UUID
    analysis_run_id: UUID
    index: int
    start_us: int
    end_us: int
    duration_us: int
    representative_frame_id: UUID | None = None
    shot_type: str | None = None
    camera_angle: str | None = None
    camera_movement: str | None = None
    composition_json: dict[str, Any] | None = None
    color_analysis_json: dict[str, Any] | None = None
    # 外部上游（FilmSens）导入时保留的可追溯键；原生检测为 None。
    source_key: str | None = None
    source_detector: str | None = None
    review_status: ReviewStatus = ReviewStatus.unreviewed


class Frame(BaseModel):
    """抽帧产物（PRD §8.3）。timestamp_us 为帧在源媒体中的时间码。"""

    id: UUID = Field(default_factory=uuid4)
    shot_id: UUID
    timestamp_us: int
    image_uri: str
    width: int | None = None
    height: int | None = None
    extraction_config: dict[str, Any] = Field(default_factory=dict)


class ShotBoundary(BaseModel):
    """场景检测输出的边界候选（PRD FR-013）。"""

    timestamp_us: int
    score: float | None = None

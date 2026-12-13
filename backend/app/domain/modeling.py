from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class ModelExecutionError(Exception):
    """模型执行失败。不得被静默转换成空结果（PRD Phase 3 注意事项）。"""


class VideoAnalysisConfig(BaseModel):
    """视频理解推理配置。模型加载与推理配置分离（PRD Phase 3 步骤 4）。

    include_audio=False 时仅提供视频流（TEST-B 无音频视频）。
    """

    model_id: str = "tencent/WeMM-Video-2B"
    model_revision: str = "f569414674a7452f60352c2981ee68f7c548e7f8"
    max_new_tokens: int = Field(default=768, ge=1, le=8192)
    fps: float | None = Field(default=1.0, gt=0)
    max_frames: int | None = Field(default=64, ge=1)
    total_pixels: int | None = Field(default=1_048_576, ge=1)
    do_sample: bool = False
    include_audio: bool = True


class AudioAnalysisConfig(BaseModel):
    """纯音频推理配置（TEST-A）。"""

    model_id: str = "tencent/WeMM-Video-2B"
    model_revision: str = "f569414674a7452f60352c2981ee68f7c548e7f8"
    max_new_tokens: int = Field(default=768, ge=1, le=8192)
    do_sample: bool = False


class ImageAnalysisConfig(BaseModel):
    model_id: str = "tencent/WeMM-Video-2B"
    model_revision: str = "f569414674a7452f60352c2981ee68f7c548e7f8"
    max_new_tokens: int = Field(default=256, ge=1, le=8192)
    do_sample: bool = False


class ResourceUsage(BaseModel):
    """单次推理的资源占用（PRD Phase 3 步骤 9）。"""

    duration_ms: int | None = None
    gpu_name: str | None = None
    gpu_mem_allocated_mb: float | None = None
    gpu_mem_peak_mb: float | None = None
    device: str | None = None


class VideoAnalysisResult(BaseModel):
    raw_text: str
    model_id: str
    model_revision: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    resources: ResourceUsage = Field(default_factory=ResourceUsage)
    output_uri: str | None = None


class ImageAnalysisResult(BaseModel):
    raw_text: str
    model_id: str
    model_revision: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    resources: ResourceUsage = Field(default_factory=ResourceUsage)
    output_uri: str | None = None


AudioAnalysisResult = VideoAnalysisResult


class ModelExecution(BaseModel):
    """模型执行记录（PRD §8.3）。

    原始输出保存在 output_uri 指向的 JSON 文件
    （{"raw_text": ..., "structured": ..., "resources": ...}），
    不可被人工修改覆盖（PRD §8.4 约束 5）。
    resource_json 为 Sprint 3 扩展字段（GPU 显存等，PRD Phase 3 步骤 9）。
    """

    id: UUID = Field(default_factory=uuid4)
    analysis_run_id: UUID | None = None
    provider: str
    model_id: str
    model_revision: str
    runtime: str
    parameters_json: dict[str, Any] = Field(default_factory=dict)
    input_manifest: dict[str, Any] = Field(default_factory=dict)
    cache_key: str | None = None
    output_uri: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    duration_ms: int | None = None
    status: str = "queued"
    error_json: dict[str, Any] | None = None
    resource_json: dict[str, Any] | None = None

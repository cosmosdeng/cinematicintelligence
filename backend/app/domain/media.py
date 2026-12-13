from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class ProbeResult(BaseModel):
    """FFprobe 探测结果的结构化表示（PRD FR-010）。

    时间一律为整数微秒（PRD §8.1）；帧率为 num/den 整数对。
    """

    duration_us: int | None = None
    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    frame_rate_num: int | None = None
    frame_rate_den: int | None = None
    has_video: bool = False
    has_audio: bool = False
    raw: dict[str, Any] = Field(default_factory=dict)


class MediaAsset(BaseModel):
    """媒体资产。字段依据 PRD §8.3；探测字段在 ProbeMedia 后填充。"""

    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    source_uri: str
    filename: str
    file_size: int
    checksum: str
    duration_us: int | None = None
    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    frame_rate_num: int | None = None
    frame_rate_den: int | None = None
    has_video: bool = False
    has_audio: bool = False
    probe_json: dict[str, Any] | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MediaImportRequest(BaseModel):
    """媒体导入请求：登记本地文件路径/URI（PRD FR-002）。"""

    source_uri: str = Field(min_length=1)

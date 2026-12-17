"""对白转写领域模型（FilmSens/Whisper 导入的独立证据，不冒充视频观察）。"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class TranscriptStatus(StrEnum):
    estimated = "estimated"
    partial = "partial"
    unavailable = "unavailable"
    disabled = "disabled"


class TranscriptSegment(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    sequence_index: int
    shot_index: int | None = None
    start_us: int
    end_us: int
    text: str
    confidence: float | None = None
    attributes_json: dict = Field(default_factory=dict)


class Transcription(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    analysis_run_id: UUID
    status: TranscriptStatus
    language: str | None = None
    model: str | None = None
    source: str | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    segments: list[TranscriptSegment] = Field(default_factory=list)

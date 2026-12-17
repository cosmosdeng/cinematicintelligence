"""FilmSens → CI 上游交接合同（filmsens-to-ci/1.0）。

这份合同只承接 FilmSens 的“镜头准备”结果：镜头边界与对白转写。
FilmSens 的叙事、因果、情绪等语义分析不在这里传输，避免两套证据模型混用。

时间轴权威值是整数帧号：start_frame/end_frame 左闭右开，
必须从 0 连续覆盖到 frame_count。CI 内部统一使用整数微秒，换算只在这里做一次。
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


CONTRACT_VERSION = "filmsens-to-ci/1.0"


def frame_to_us(frame: int, fps_num: int, fps_den: int) -> int:
    """把帧号换算为微秒；四舍五入到最近微秒，避免浮点累积误差。"""
    if frame < 0 or fps_num <= 0 or fps_den <= 0:
        raise ValueError("frame must be >= 0 and fps must be positive")
    numerator = frame * fps_den * 1_000_000
    return (numerator + fps_num // 2) // fps_num


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FilmsensSource(_StrictModel):
    system: Literal["filmsens"] = "filmsens"
    project_id: str = Field(min_length=1, max_length=128)
    project_name: str | None = Field(default=None, max_length=512)
    exported_at: datetime


class FilmsensMedia(_StrictModel):
    uri: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(gt=0)
    duration_us: int = Field(gt=0)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    video_codec: str | None = None
    audio_codec: str | None = None
    fps_num: int = Field(gt=0)
    fps_den: int = Field(gt=0)
    frame_count: int = Field(gt=0)
    has_audio: bool = False

    @field_validator("sha256", mode="before")
    @classmethod
    def _normalise_sha256(cls, value: object) -> object:
        return value.lower() if isinstance(value, str) else value


class FilmsensShot(_StrictModel):
    index: int = Field(ge=0)
    shot_id: str = Field(min_length=1, max_length=64)
    start_frame: int = Field(ge=0)
    end_frame: int = Field(gt=0)
    detector: str = Field(min_length=1, max_length=128)
    raw_boundaries: list[int] = Field(default_factory=list)
    accepted_boundaries: list[int] = Field(default_factory=list)
    manual_edited: bool = False


class FilmsensTranscriptSegment(_StrictModel):
    shot_index: int | None = Field(default=None, ge=0)
    start_us: int = Field(ge=0)
    end_us: int = Field(gt=0)
    text: str = Field(min_length=1)
    confidence: float | None = Field(default=None, ge=0, le=1)


class FilmsensTranscription(_StrictModel):
    status: Literal["estimated", "partial", "unavailable", "disabled"]
    language: str | None = None
    model: str | None = None
    source: str | None = None
    error: str | None = None
    segments: list[FilmsensTranscriptSegment] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_segments_match_status(self) -> "FilmsensTranscription":
        if self.status in ("disabled", "unavailable") and self.segments:
            raise ValueError("disabled/unavailable transcription cannot carry segments")
        for segment in self.segments:
            if segment.end_us <= segment.start_us:
                raise ValueError("transcript segment must satisfy start_us < end_us")
        return self


class FilmsensHandoff(_StrictModel):
    contract_version: Literal["filmsens-to-ci/1.0"]
    export_id: UUID
    source: FilmsensSource
    media: FilmsensMedia
    shots: list[FilmsensShot] = Field(min_length=1)
    transcription: FilmsensTranscription

    @model_validator(mode="after")
    def _check_timeline(self) -> "FilmsensHandoff":
        expected_start = 0
        for expected_index, shot in enumerate(self.shots):
            if shot.index != expected_index:
                raise ValueError("shots must be indexed contiguously from 0")
            if shot.start_frame != expected_start:
                raise ValueError("shots must be contiguous and ordered without gaps or overlaps")
            if shot.end_frame <= shot.start_frame:
                raise ValueError("shot must satisfy start_frame < end_frame")
            expected_start = shot.end_frame
        if expected_start != self.media.frame_count:
            raise ValueError("shots must cover the whole video ending at media.frame_count")

        total_us = frame_to_us(
            self.media.frame_count, self.media.fps_num, self.media.fps_den
        )
        for segment in self.transcription.segments:
            if segment.end_us > total_us + 1:
                raise ValueError("transcript segment exceeds media duration")
            if segment.shot_index is not None and segment.shot_index >= len(self.shots):
                raise ValueError("transcript segment references an unknown shot_index")
        return self

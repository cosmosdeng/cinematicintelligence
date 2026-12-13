from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from app.domain.timeline import ReviewStatus


class EpistemicStatus(StrEnum):
    observed = "observed"
    inferred = "inferred"
    uncertain = "uncertain"
    unknown = "unknown"


class Entity(BaseModel):
    """项目级实体（PRD §8.3）。人物身份跨 Run 在此归并。"""

    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    entity_type: str = "person"
    canonical_name: str
    description: str | None = None
    attributes_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class EntityOccurrence(BaseModel):
    """实体在某 Run 时间轴上的出现（PRD §8.3）。区间左闭右开。"""

    id: UUID = Field(default_factory=uuid4)
    entity_id: UUID
    analysis_run_id: UUID
    start_us: int
    end_us: int
    shot_id: UUID | None = None
    confidence: float | None = None
    evidence_ids: list[UUID] = Field(default_factory=list)


class Evidence(BaseModel):
    """证据（PRD §8.3）：帧 / 音频 / 文本摘录，尽可能被观察与推断引用。"""

    id: UUID = Field(default_factory=uuid4)
    media_asset_id: UUID
    evidence_type: str  # frame | audio | text
    start_us: int | None = None
    end_us: int | None = None
    frame_uri: str | None = None
    audio_uri: str | None = None
    text_excerpt: str | None = None
    source_description: str | None = None


class Observation(BaseModel):
    """观察与推断统一记录（PRD §8.3）。

    epistemic_status 区分：observed=模型/算法直接观察；inferred=基于观察的
    推断；uncertain/unknown=证据不足。原始模型结果不由人工覆盖（PRD §8.4-5），
    人工修订走 review_status + Annotation（后续 Phase）。
    """

    id: UUID = Field(default_factory=uuid4)
    analysis_run_id: UUID
    target_type: str  # shot | entity | entity_link
    target_id: UUID
    category: str  # person_appearance | person_identity_link | ...
    content: str
    confidence: float | None = None
    evidence_ids: list[UUID] = Field(default_factory=list)
    model_execution_id: UUID | None = None
    epistemic_status: EpistemicStatus = EpistemicStatus.observed
    review_status: ReviewStatus = ReviewStatus.unreviewed
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

"""人工标注与修订（PRD FR-063/FR-064）。

原则（PRD §8.4-5）：原始模型结果不可被人工修改覆盖；人工修订作为
Annotation 追加保存，Observation.review_status 同步最新审阅状态。
"""

from datetime import datetime, timezone
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class ReviewAction(StrEnum):
    accept = "accept"
    correct = "correct"
    reject = "reject"


class Annotation(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    observation_id: UUID
    analysis_run_id: UUID
    action: ReviewAction
    corrected_content: str | None = None
    note: str | None = None
    author: str = "human"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AnnotationCreate(BaseModel):
    action: ReviewAction
    corrected_content: str | None = None
    note: str | None = None


class AnnotationPatch(BaseModel):
    corrected_content: str | None = None
    note: str | None = None

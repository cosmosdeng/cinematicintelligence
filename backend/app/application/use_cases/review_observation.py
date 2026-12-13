"""人工审阅用例（PRD FR-063/FR-064）。

原始 Observation 内容永不修改；每次审阅追加 Annotation，
并把 Observation.review_status 同步为最新审阅状态。
"""

from typing import Any
from uuid import UUID

from app.application.errors import NotFoundError
from app.domain.annotations import Annotation, AnnotationCreate, ReviewAction
from app.domain.entities import ReviewStatus

_ACTION_TO_STATUS = {
    ReviewAction.accept: ReviewStatus.accepted.value,
    ReviewAction.correct: ReviewStatus.corrected.value,
    ReviewAction.reject: ReviewStatus.rejected.value,
}


def review_observation(
    *,
    observation_repo: Any,
    annotation_repo: Any,
    observation_id: UUID,
    data: AnnotationCreate,
) -> Annotation:
    obs = observation_repo.get(observation_id)
    if obs is None:
        raise NotFoundError("Observation", str(observation_id))
    if data.action == ReviewAction.correct and not (
        data.corrected_content and data.corrected_content.strip()
    ):
        raise ValueError("correct 动作必须提供 corrected_content")

    annotation = annotation_repo.add(Annotation(
        observation_id=observation_id,
        analysis_run_id=obs.analysis_run_id,
        action=data.action,
        corrected_content=data.corrected_content,
        note=data.note,
    ))
    observation_repo.set_review_status(
        observation_id, _ACTION_TO_STATUS[data.action]
    )
    return annotation

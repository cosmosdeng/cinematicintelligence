import json
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, PlainTextResponse, Response
from sqlalchemy.orm import Session

from app.application.export_service import (
    build_export_csv,
    build_export_json,
    build_export_markdown,
)
from app.application.use_cases.review_observation import review_observation
from app.domain.annotations import Annotation, AnnotationCreate, AnnotationPatch
from app.domain.entities import Observation
from app.infrastructure.database.base import get_db
from app.infrastructure.database.repositories import (
    SqlAlchemyAnalysisRunRepository,
    SqlAlchemyAnnotationRepository,
    SqlAlchemyEntityRepository,
    SqlAlchemyEvidenceRepository,
    SqlAlchemyMediaRepository,
    SqlAlchemyObservationRepository,
    SqlAlchemyOccurrenceRepository,
    SqlAlchemySequenceRepository,
    SqlAlchemyTimelineRepository,
    SqlAlchemyTranscriptionRepository,
)

router = APIRouter(tags=["review"])


@router.post(
    "/observations/{observation_id}/review",
    response_model=Annotation,
    status_code=status.HTTP_201_CREATED,
)
def post_review(
    observation_id: UUID,
    data: AnnotationCreate,
    db: Session = Depends(get_db),
) -> Annotation:
    try:
        return review_observation(
            observation_repo=SqlAlchemyObservationRepository(db),
            annotation_repo=SqlAlchemyAnnotationRepository(db),
            observation_id=observation_id,
            data=data,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc


@router.get("/observations/{observation_id}/annotations", response_model=list[Annotation])
def list_annotations(observation_id: UUID, db: Session = Depends(get_db)) -> list[Annotation]:
    return SqlAlchemyAnnotationRepository(db).list_by_observation(observation_id)


@router.patch("/annotations/{annotation_id}", response_model=Annotation)
def patch_annotation(
    annotation_id: UUID,
    data: AnnotationPatch,
    db: Session = Depends(get_db),
) -> Annotation:
    repo = SqlAlchemyAnnotationRepository(db)
    ann = repo.get(annotation_id)
    if ann is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Annotation not found")
    if data.corrected_content is not None:
        ann.corrected_content = data.corrected_content
    if data.note is not None:
        ann.note = data.note
    return repo.save(ann)


@router.get("/observations/{observation_id}", response_model=Observation)
def get_observation(observation_id: UUID, db: Session = Depends(get_db)) -> Observation:
    obs = SqlAlchemyObservationRepository(db).get(observation_id)
    if obs is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Observation not found")
    return obs


@router.get("/analysis-runs/{run_id}/export")
def export_run(
    run_id: UUID,
    format: str = Query("json", pattern="^(json|markdown|csv)$"),
    include_unreviewed: bool = Query(True),
    db: Session = Depends(get_db),
):
    run = SqlAlchemyAnalysisRunRepository(db).get(run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="AnalysisRun not found")
    media = SqlAlchemyMediaRepository(db).get(run.media_asset_id)
    timeline = SqlAlchemyTimelineRepository(db)
    transcription = SqlAlchemyTranscriptionRepository(db).get_by_run(run_id)
    data = build_export_json(
        run=run,
        media=media,
        shots=timeline.list_shots(run_id),
        scenes=timeline.list_scenes(run_id),
        sequences=SqlAlchemySequenceRepository(db).list_by_run(run_id),
        observations=SqlAlchemyObservationRepository(db).list_by_run(run_id),
        annotations=SqlAlchemyAnnotationRepository(db).list_by_run(run_id),
        entities=SqlAlchemyEntityRepository(db).list_by_project(media.project_id) if media else [],
        occurrences=SqlAlchemyOccurrenceRepository(db).list_by_run(run_id),
        include_unreviewed=include_unreviewed,
        transcription=transcription,
    )
    if format == "json":
        return Response(
            content=json.dumps(data, ensure_ascii=False, indent=1),
            media_type="application/json",
        )
    if format == "markdown":
        return PlainTextResponse(build_export_markdown(data), media_type="text/markdown")
    return Response(
        content=build_export_csv(timeline.list_shots(run_id)),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="run_{run_id}_shots.csv"'},
    )


@router.get("/media/{media_id}/stream")
def stream_media(media_id: UUID, db: Session = Depends(get_db)) -> FileResponse:
    media = SqlAlchemyMediaRepository(db).get(media_id)
    if media is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="MediaAsset not found")
    path = Path(media.source_uri)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="源文件不可用")
    media_type = "video/quicktime" if path.suffix.lower() in (".mov", ".qt") else "video/mp4"
    return FileResponse(path, media_type=media_type)


@router.get("/evidence/{evidence_id}/image")
def get_evidence_image(evidence_id: UUID, db: Session = Depends(get_db)) -> FileResponse:
    ev = SqlAlchemyEvidenceRepository(db).get(evidence_id)
    if ev is None or not ev.frame_uri:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="证据帧不存在")
    path = Path(ev.frame_uri)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="帧文件不可用")
    return FileResponse(path, media_type="image/jpeg")

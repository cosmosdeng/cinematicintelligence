import logging
import traceback
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.application import task_runner
from app.application.task_runner import set_stage
from app.application.use_cases.run_person_pipeline import run_person_pipeline
from app.config import get_settings
from app.domain.entities import Entity, EntityOccurrence, Evidence, Observation
from app.infrastructure.database.base import get_db, get_session_factory
from app.infrastructure.database.repositories import (
    SqlAlchemyAnalysisRunRepository,
    SqlAlchemyEntityRepository,
    SqlAlchemyEvidenceRepository,
    SqlAlchemyMediaRepository,
    SqlAlchemyModelExecutionRepository,
    SqlAlchemyObservationRepository,
    SqlAlchemyOccurrenceRepository,
    SqlAlchemyTimelineRepository,
)
from app.infrastructure.models.wemm_adapter import get_shared_adapter

logger = logging.getLogger("cinematic.person")
router = APIRouter(tags=["entities"])


def _execute_person_analysis(run_id: UUID) -> None:
    sem = task_runner.acquire("model")
    session = get_session_factory()()
    try:
        run_repo = SqlAlchemyAnalysisRunRepository(session)
        run = run_repo.get(run_id)
        if run is None:
            return
        media = SqlAlchemyMediaRepository(session).get(run.media_asset_id)
        if media is None:
            return
        timeline = SqlAlchemyTimelineRepository(session)
        shots = timeline.list_shots(run_id)
        frames_by_shot = {}
        for shot in shots:
            if shot.representative_frame_id:
                from app.infrastructure.database.models import FrameORM

                row = session.get(FrameORM, shot.representative_frame_id)
                if row:
                    from app.domain.timeline import Frame

                    frames_by_shot[shot.id] = Frame(
                        id=row.id,
                        shot_id=row.shot_id,
                        timestamp_us=row.timestamp_us,
                        image_uri=row.image_uri,
                    )

        set_stage(run, "person", "running")
        task_runner.report_stage_progress(
            run, "person", phase="person_detection", completed=0, total=len(shots)
        )
        run_repo.save(run)
        session.commit()

        def report_progress(phase: str, completed: int, total: int) -> None:
            task_runner.report_stage_progress(
                run, "person", phase=phase, completed=completed, total=total
            )
            run_repo.save(run)
            session.commit()

        result = run_person_pipeline(
            run_id=run_id,
            project_id=media.project_id,
            media_asset_id=media.id,
            shots=shots,
            frames_by_shot=frames_by_shot,
            port=get_shared_adapter(),
            exec_repo=SqlAlchemyModelExecutionRepository(session),
            evidence_repo=SqlAlchemyEvidenceRepository(session),
            observation_repo=SqlAlchemyObservationRepository(session),
            entity_repo=SqlAlchemyEntityRepository(session),
            occurrence_repo=SqlAlchemyOccurrenceRepository(session),
            output_dir=get_settings().data_dir / "model_outputs",
            cancel_event=task_runner.get_cancel_event(run_id),
            commit_fn=session.commit,
            progress_fn=report_progress,
        )
        if result.cancelled:
            set_stage(run, "person", "cancelled")
        else:
            set_stage(run, "person", "succeeded")
        run_repo.save(run)
        session.commit()
    except Exception as exc:
        # 失败保留上下文：per-stage commit 已持久化产物，此处只记录错误
        logger.exception("person analysis failed run=%s", run_id)
        try:
            session.rollback()
            run_repo = SqlAlchemyAnalysisRunRepository(session)
            run = run_repo.get(run_id)
            if run is not None:
                set_stage(run, "person", "failed", error=str(exc))
                run.error_json = {
                    "stage": "person",
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                }
                run_repo.save(run)
                session.commit()
        except Exception:
            session.rollback()
    finally:
        task_runner.discard_cancel_event(run_id)
        session.close()
        task_runner.release(sem)


@router.post(
    "/analysis-runs/{run_id}/person-analysis",
    status_code=status.HTTP_202_ACCEPTED,
)
def post_person_analysis(
    run_id: UUID, background: BackgroundTasks, db: Session = Depends(get_db)
) -> dict:
    run = SqlAlchemyAnalysisRunRepository(db).get(run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="AnalysisRun not found")
    if run.status != "succeeded":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=f"分析任务状态为 {run.status}，人物分析需要已完成的 Shot 分析",
        )
    stages = run.config_json.get("stages", {})
    if stages.get("person", {}).get("status") in ("queued", "running"):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="人物分析已在进行中")
    if stages.get("cinematic", {}).get("status") in ("queued", "running"):
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="影视分析正在进行中，请等待完成后再运行人物关联"
        )
    set_stage(run, "person", "queued")
    SqlAlchemyAnalysisRunRepository(db).save(run)
    db.commit()
    background.add_task(_execute_person_analysis, run_id)
    return {"run_id": str(run_id), "status": "queued"}


@router.get("/analysis-runs/{run_id}/entities", response_model=list[Entity])
def list_run_entities(run_id: UUID, db: Session = Depends(get_db)) -> list[Entity]:
    if SqlAlchemyAnalysisRunRepository(db).get(run_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="AnalysisRun not found")
    occs = SqlAlchemyOccurrenceRepository(db).list_by_run(run_id)
    entity_ids = {o.entity_id for o in occs}
    entity_repo = SqlAlchemyEntityRepository(db)
    return [e for eid in entity_ids if (e := entity_repo.get(eid))]


@router.get(
    "/analysis-runs/{run_id}/entity-occurrences",
    response_model=list[EntityOccurrence],
)
def list_run_occurrences(
    run_id: UUID, db: Session = Depends(get_db)
) -> list[EntityOccurrence]:
    if SqlAlchemyAnalysisRunRepository(db).get(run_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="AnalysisRun not found")
    return SqlAlchemyOccurrenceRepository(db).list_by_run(run_id)


@router.get("/analysis-runs/{run_id}/observations", response_model=list[Observation])
def list_run_observations(run_id: UUID, db: Session = Depends(get_db)) -> list[Observation]:
    if SqlAlchemyAnalysisRunRepository(db).get(run_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="AnalysisRun not found")
    return SqlAlchemyObservationRepository(db).list_by_run(run_id)


@router.get("/shots/{shot_id}/evidence", response_model=list[Evidence])
def list_shot_evidence(shot_id: UUID, db: Session = Depends(get_db)) -> list[Evidence]:
    observations = SqlAlchemyObservationRepository(db).list_by_target("shot", shot_id)
    evidence_ids = [e for o in observations for e in o.evidence_ids]
    out = []
    seen = set()
    for eid in evidence_ids:
        if eid in seen:
            continue
        seen.add(eid)
        ev = SqlAlchemyEvidenceRepository(db).get(eid)
        if ev:
            out.append(ev)
    return out

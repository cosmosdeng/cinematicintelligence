"""FilmSens 上游集成：幂等导入、后端时间轴与对白转写读取。"""

from __future__ import annotations

import secrets
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.application.use_cases.import_filmsens_handoff import (
    FilmsensImportOutcome,
    import_filmsens_handoff,
)
from app.config import get_settings
from app.domain.filmsens import FilmsensHandoff
from app.domain.transcription import Transcription
from app.infrastructure.database.base import get_db, get_session_factory
from app.infrastructure.database.models import FilmsensImportORM
from app.infrastructure.database.repositories import (
    SqlAlchemyAnalysisRunRepository,
    SqlAlchemyFilmsensImportRepository,
    SqlAlchemyTranscriptionRepository,
)
from app.presentation.api.timeline import _execute_pipeline


router = APIRouter(tags=["filmsens"])


def _require_filmsens_token(
    x_filmsens_token: str | None = Header(default=None, alias="X-Filmsens-Token"),
) -> None:
    expected = get_settings().filmsens_import_token
    if expected and not secrets.compare_digest(x_filmsens_token or "", expected):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, detail="invalid or missing X-Filmsens-Token"
        )


def _import_response(
    record: FilmsensImportORM, session: Session, *, created: bool | None = None
) -> dict:
    run = SqlAlchemyAnalysisRunRepository(session).get(record.analysis_run_id)
    if run is None:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, detail="导入的 Run 丢失")
    data = {
        "export_id": record.export_id,
        "contract_version": record.contract_version,
        "project_id": str(record.ci_project_id),
        "media_id": str(record.media_asset_id),
        "analysis_run_id": str(record.analysis_run_id),
        "run_status": run.status.value,
        "workflow_status": _workflow_status(run),
        "understanding_engine": "FilmMind",
        "auto_understanding": bool(run.model_manifest.get("auto_downstream", False)),
        "status_url": f"/api/analysis-runs/{record.analysis_run_id}",
        "transcript_url": f"/api/analysis-runs/{record.analysis_run_id}/transcript",
        "error": run.error_json,
    }
    if created is not None:
        data["created"] = created
    return data


def _workflow_status(run) -> str:
    """导入工作流总状态；CI 原始 run.status 保持现有单阶段语义。"""
    base = run.status.value
    if not run.model_manifest.get("auto_downstream", False):
        return base
    if base in ("queued", "running", "failed", "cancelled"):
        return base
    stages = run.config_json.get("stages", {})
    values = [stages.get(name, {}).get("status", "missing") for name in ("person", "cinematic")]
    if all(value == "succeeded" for value in values):
        return "succeeded"
    if any(value in ("queued", "running") for value in values):
        return "running"
    if any(value == "failed" for value in values):
        return "failed"
    if any(value == "cancelled" for value in values):
        return "cancelled"
    return base


def _run_import_workflow(run_id: UUID) -> None:
    """先复用 CI 时间轴/抽帧，再自动串行人物与影视阶段，完成一键工作流。"""
    from app.presentation.api.cinematic import _execute as _execute_cinematic
    from app.presentation.api.entities import _execute_person_analysis

    _execute_pipeline(run_id)
    session = get_session_factory()()
    try:
        runs = SqlAlchemyAnalysisRunRepository(session)
        run = runs.get(run_id)
        if run is None or run.status.value != "succeeded":
            return
        if not run.model_manifest.get("auto_downstream", False):
            return
    finally:
        session.close()

    _execute_person_analysis(run_id)
    session = get_session_factory()()
    try:
        runs = SqlAlchemyAnalysisRunRepository(session)
        run = runs.get(run_id)
        if run is None:
            return
        person_status = run.config_json.get("stages", {}).get("person", {}).get("status")
        if person_status == "cancelled":
            # 取消人物阶段即取消该导入工作流的剩余阶段，避免停在永远 queued。
            from app.application.task_runner import set_stage

            set_stage(run, "cinematic", "cancelled")
            runs.save(run)
            session.commit()
            return
    finally:
        session.close()
    _execute_cinematic(run_id)


@router.post(
    "/integrations/filmsens/imports",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(_require_filmsens_token)],
)
def post_filmsens_import(
    payload: FilmsensHandoff,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict:
    """接收 FilmSens 只读交接包；同一 export_id 幂等，不同内容复用 ID 会被拒绝。"""
    try:
        outcome: FilmsensImportOutcome = import_filmsens_handoff(db, payload)
        db.commit()
    except IntegrityError:
        # 并发重复发送：另一请求先落库，回滚后按幂等已有记录处理。
        db.rollback()
        outcome = import_filmsens_handoff(db, payload)
        db.commit()
    record = outcome.record
    if outcome.created:
        background.add_task(_run_import_workflow, record.analysis_run_id)
    return _import_response(record, db, created=outcome.created)


@router.get(
    "/integrations/filmsens/imports/{export_id}",
    dependencies=[Depends(_require_filmsens_token)],
)
def get_filmsens_import(export_id: str, db: Session = Depends(get_db)) -> dict:
    record = SqlAlchemyFilmsensImportRepository(db).get(export_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="FilmSens import not found")
    return _import_response(record, db)


@router.get("/analysis-runs/{run_id}/transcript", response_model=Transcription)
def get_run_transcript(run_id: UUID, db: Session = Depends(get_db)) -> Transcription:
    if SqlAlchemyAnalysisRunRepository(db).get(run_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="AnalysisRun not found")
    transcription = SqlAlchemyTranscriptionRepository(db).get_by_run(run_id)
    if transcription is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="该 Run 尚无转写")
    return transcription

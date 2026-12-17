import logging
import subprocess
import tempfile
import traceback
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.application import task_runner
from app.application.task_runner import set_stage
from app.application.use_cases.run_cinematic_analysis import run_cinematic_analysis
from app.config import get_settings
from app.infrastructure.database.base import get_db, get_session_factory
from app.infrastructure.database.models import FrameORM
from app.infrastructure.database.repositories import (
    SqlAlchemyAnalysisRunRepository,
    SqlAlchemyEvidenceRepository,
    SqlAlchemyMediaRepository,
    SqlAlchemyModelExecutionRepository,
    SqlAlchemyObservationRepository,
    SqlAlchemySequenceRepository,
    SqlAlchemyTimelineRepository,
)
from app.domain.timeline import Frame
from app.infrastructure.models.wemm_adapter import get_shared_adapter

logger = logging.getLogger("cinematic.pipeline")
router = APIRouter(tags=["cinematic"])


def _report_path(run_id: UUID) -> Path:
    return (
        get_settings().data_dir / "model_outputs" / "cinematic" / str(run_id) / "report.md"
    )


def _extract_audio(media_source_uri: str) -> str | None:
    """从源媒体抽取音轨（Phase 8：替代硬编码 fixture）。"""
    settings = get_settings()
    out = Path(tempfile.gettempdir()) / f"ci-audio-{Path(media_source_uri).stem}.wav"
    if not out.is_file():
        cmd = [
            settings.ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
            "-i", media_source_uri,
            "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
            str(out),
        ]
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=300
        )
        if proc.returncode != 0 or not out.is_file():
            logger.warning("audio extract failed: %s", proc.stderr[:200])
            return None
    return str(out)


def _execute(run_id: UUID) -> None:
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
                row = session.get(FrameORM, shot.representative_frame_id)
                if row:
                    frames_by_shot[shot.id] = Frame(
                        id=row.id, shot_id=row.shot_id,
                        timestamp_us=row.timestamp_us, image_uri=row.image_uri,
                    )
        settings = get_settings()

        set_stage(run, "cinematic", "running")
        task_runner.report_stage_progress(
            run, "cinematic", phase="preparing", completed=0, total=1
        )
        run_repo.save(run)
        session.commit()

        def report_progress(phase: str, completed: int, total: int) -> None:
            task_runner.report_stage_progress(
                run, "cinematic", phase=phase, completed=completed, total=total
            )
            run_repo.save(run)
            session.commit()

        audio_uri = _extract_audio(media.source_uri)
        report_progress("preparing", 1, 1)
        run_cinematic_analysis(
            run_id=run_id,
            media_asset_id=media.id,
            media_source_uri=media.source_uri,
            shots=shots,
            frames_by_shot=frames_by_shot,
            port=get_shared_adapter(),
            exec_repo=SqlAlchemyModelExecutionRepository(session),
            evidence_repo=SqlAlchemyEvidenceRepository(session),
            observation_repo=SqlAlchemyObservationRepository(session),
            sequence_repo=SqlAlchemySequenceRepository(session),
            shot_repo=timeline,
            output_dir=settings.data_dir / "model_outputs",
            audio_uri=audio_uri,
            skip_transition_detection=(
                run.model_manifest.get("timeline_source") == "filmsens_import"
            ),
            cancel_event=task_runner.get_cancel_event(run_id),
            commit_fn=session.commit,
            progress_fn=report_progress,
        )
        set_stage(run, "cinematic", "succeeded")
        run_repo.save(run)
        session.commit()
    except Exception as exc:
        logger.exception("cinematic analysis failed run=%s", run_id)
        try:
            session.rollback()
            run_repo = SqlAlchemyAnalysisRunRepository(session)
            run = run_repo.get(run_id)
            if run is not None:
                set_stage(run, "cinematic", "failed", error=str(exc))
                run.error_json = {
                    "stage": "cinematic",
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


@router.post("/analysis-runs/{run_id}/cinematic-analysis", status_code=status.HTTP_202_ACCEPTED)
def post_cinematic_analysis(
    run_id: UUID, background: BackgroundTasks, db: Session = Depends(get_db)
) -> dict:
    run = SqlAlchemyAnalysisRunRepository(db).get(run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="AnalysisRun not found")
    if run.status != "succeeded":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=f"任务状态 {run.status}，影视分析需要已完成的 Shot 分析",
        )
    stages = run.config_json.get("stages", {})
    if stages.get("cinematic", {}).get("status") in ("queued", "running"):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="影视分析已在进行中")
    if stages.get("person", {}).get("status") in ("queued", "running"):
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="人物关联正在进行中，请等待完成后再运行影视分析"
        )
    set_stage(run, "cinematic", "queued")
    SqlAlchemyAnalysisRunRepository(db).save(run)
    db.commit()
    background.add_task(_execute, run_id)
    return {"run_id": str(run_id), "status": "queued"}


@router.get("/analysis-runs/{run_id}/cinematic-report", response_class=PlainTextResponse)
def get_cinematic_report(run_id: UUID) -> str:
    path = _report_path(run_id)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="报告尚未生成")
    return path.read_text(encoding="utf-8")


@router.get("/analysis-runs/{run_id}/sequences")
def get_sequences(run_id: UUID, db: Session = Depends(get_db)) -> list[dict]:
    if SqlAlchemyAnalysisRunRepository(db).get(run_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="AnalysisRun not found")
    rows = SqlAlchemySequenceRepository(db).list_by_run(run_id)
    return [
        {
            "id": str(r.id), "index": r.index, "label": r.label,
            "start_us": r.start_us, "end_us": r.end_us,
        }
        for r in rows
    ]

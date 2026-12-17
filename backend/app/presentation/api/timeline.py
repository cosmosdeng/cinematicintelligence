from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.application import task_runner
from app.application.use_cases.create_analysis_run import create_analysis_run
from app.application.use_cases.run_shot_pipeline import run_shot_pipeline
from app.config import get_settings
from app.domain.timeline import AnalysisRun, RunStatus, Scene, Shot
from app.infrastructure.database.base import get_db, get_session_factory
from app.infrastructure.database.repositories import (
    SqlAlchemyAnalysisRunRepository,
    SqlAlchemyMediaRepository,
    SqlAlchemyTimelineRepository,
)
from app.infrastructure.media.frame_extraction import FFmpegFrameExtractor
from app.infrastructure.media.scene_detection import FFmpegSceneDetector

router = APIRouter(tags=["timeline"])


class AnalysisRunCreate(BaseModel):
    config: dict | None = None


class RetryRequest(BaseModel):
    target: str = "shot"  # shot | person | cinematic


def _frames_dir(media_id: UUID, run_id: UUID) -> Path:
    return get_settings().data_dir / "frames" / str(media_id) / str(run_id)


def _execute_pipeline(run_id: UUID) -> None:
    sem = task_runner.acquire("cpu")
    session = get_session_factory()()
    try:
        run_repo = SqlAlchemyAnalysisRunRepository(session)
        run = run_repo.get(run_id)
        if run is None or run.status == RunStatus.cancelled:
            return
        media = SqlAlchemyMediaRepository(session).get(run.media_asset_id)
        if media is None:
            raise ValueError(f"MediaAsset 不见了: {run.media_asset_id}")

        cancel_event = task_runner.get_cancel_event(run_id)
        settings = get_settings()
        imported = run.model_manifest.get("timeline_source") == "filmsens_import"
        run_shot_pipeline(
            run=run,
            media_source_uri=media.source_uri,
            media_duration_us=media.duration_us,
            frames_dir=_frames_dir(media.id, run_id),
            run_repo=run_repo,
            timeline_repo=SqlAlchemyTimelineRepository(session),
            detector=FFmpegSceneDetector(settings.ffmpeg_path),
            extractor=FFmpegFrameExtractor(settings.ffmpeg_path, settings.ffprobe_path),
            cancel_event=cancel_event,
            config=run.config_json,
            media_checksum=media.checksum,
            provided_timeline=(
                run.model_manifest.get("imported_timeline", []) if imported else None
            ),
            commit_fn=session.commit,
        )
        session.commit()
    except Exception as exc:
        # 后台任务不向外抛出；尽力把失败写进 run 记录（失败保留上下文）
        session.rollback()
        try:
            run = SqlAlchemyAnalysisRunRepository(session).get(run_id)
            if run is not None and run.status not in (
                RunStatus.succeeded,
                RunStatus.failed,
                RunStatus.cancelled,
            ):
                run.status = RunStatus.failed
                run.error_json = {
                    "error": str(exc),
                    "traceback": __import__("traceback").format_exc(),
                }
                SqlAlchemyAnalysisRunRepository(session).save(run)
                session.commit()
        except Exception:
            session.rollback()
    finally:
        task_runner.discard_cancel_event(run_id)
        session.close()
        task_runner.release(sem)


@router.post(
    "/media/{media_id}/analysis-runs",
    response_model=AnalysisRun,
    status_code=status.HTTP_202_ACCEPTED,
)
def post_analysis_runs(
    media_id: UUID,
    data: AnalysisRunCreate,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> AnalysisRun:
    run = create_analysis_run(
        SqlAlchemyMediaRepository(db),
        SqlAlchemyAnalysisRunRepository(db),
        media_id,
        data.config,
    )
    # BackgroundTasks 先于 get_db 的 teardown commit 执行，必须先提交
    # 让后台线程能看到 run 行（READ COMMITTED）
    db.commit()
    background.add_task(_execute_pipeline, run.id)
    return run


@router.get("/analysis-runs/{run_id}", response_model=AnalysisRun)
def get_analysis_run(run_id: UUID, db: Session = Depends(get_db)) -> AnalysisRun:
    run = SqlAlchemyAnalysisRunRepository(db).get(run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="AnalysisRun not found")
    return run


def _running_stage(run: AnalysisRun) -> str | None:
    for name in ("person", "cinematic"):
        if run.config_json.get("stages", {}).get(name, {}).get("status") == "running":
            return name
    return None


@router.post("/analysis-runs/{run_id}/cancel", response_model=AnalysisRun)
def cancel_analysis_run(run_id: UUID, db: Session = Depends(get_db)) -> AnalysisRun:
    run_repo = SqlAlchemyAnalysisRunRepository(db)
    run = run_repo.get(run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="AnalysisRun not found")

    # Shot 管线运行中：取消 run
    if run.status in (RunStatus.queued, RunStatus.running):
        task_runner.request_cancel(run_id)
        if run.status == RunStatus.queued:
            run.status = RunStatus.cancelled
            run_repo.save(run)
        return run

    # person/cinematic 阶段运行中：取消该阶段
    if run.status == RunStatus.succeeded and _running_stage(run):
        task_runner.request_cancel(run_id)
        return run

    # 幂等：已取消的任务重复取消直接返回
    if run.status == RunStatus.cancelled:
        return run

    raise HTTPException(
        status.HTTP_409_CONFLICT,
        detail=f"任务已处于终态 {run.status} 且无进行中的阶段，无法取消",
    )


@router.post(
    "/analysis-runs/{run_id}/retry",
    response_model=AnalysisRun,
    status_code=status.HTTP_202_ACCEPTED,
)
def retry_analysis_run(
    run_id: UUID,
    data: RetryRequest,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> AnalysisRun:
    run_repo = SqlAlchemyAnalysisRunRepository(db)
    run = run_repo.get(run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="AnalysisRun not found")

    if data.target == "shot":
        if run.status not in (RunStatus.failed, RunStatus.cancelled):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail=f"仅 failed/cancelled 的 Shot 分析可重试（当前 {run.status}）",
            )
        run.status = RunStatus.queued
        run.error_json = None
        run.completed_at = None
        run_repo.save(run)
        db.commit()
        background.add_task(_execute_pipeline, run.id)
        return run

    if data.target in ("person", "cinematic"):
        if run.status != RunStatus.succeeded:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail="阶段重试要求 Shot 分析已 succeeded",
            )
        stage = run.config_json.get("stages", {}).get(data.target, {})
        if stage.get("status") not in ("failed", "cancelled"):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail=f"{data.target} 阶段当前 {stage.get('status', '未运行')}，不可重试",
            )
        from app.presentation.api import cinematic as cinematic_api
        from app.presentation.api import entities as entities_api

        runner = (
            entities_api._execute_person_analysis
            if data.target == "person"
            else cinematic_api._execute
        )
        db.commit()
        background.add_task(runner, run.id)
        return run

    raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="target 非法")


@router.get("/analysis-runs/{run_id}/scenes", response_model=list[Scene])
def list_run_scenes(run_id: UUID, db: Session = Depends(get_db)) -> list[Scene]:
    if SqlAlchemyAnalysisRunRepository(db).get(run_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="AnalysisRun not found")
    return SqlAlchemyTimelineRepository(db).list_scenes(run_id)


@router.get("/scenes/{scene_id}/shots", response_model=list[Shot])
def list_scene_shots(scene_id: UUID, db: Session = Depends(get_db)) -> list[Shot]:
    repo = SqlAlchemyTimelineRepository(db)
    if repo.get_scene(scene_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Scene not found")
    return repo.list_shots_of_scene(scene_id)


@router.get("/shots/{shot_id}", response_model=Shot)
def get_shot(shot_id: UUID, db: Session = Depends(get_db)) -> Shot:
    shot = SqlAlchemyTimelineRepository(db).get_shot(shot_id)
    if shot is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Shot not found")
    return shot


@router.get("/media/{media_id}/analysis-runs", response_model=list[AnalysisRun])
def list_media_runs(media_id: UUID, db: Session = Depends(get_db)) -> list[AnalysisRun]:
    if SqlAlchemyMediaRepository(db).get(media_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="MediaAsset not found")
    return SqlAlchemyAnalysisRunRepository(db).list_by_media(media_id)

"""Shot 结构分析 Pipeline（PRD §9.1 阶段：Detect Shot Boundaries →
Extract Representative Frames → Persist）。

-   时间区间左闭右开 [start_us, end_us)（PRD §8.4）；
-   可重复运行：每次执行创建新 AnalysisRun，不覆盖旧结果（PRD §8.2）；
-   协作式取消：cancel_event 在每个 Shot 处理前检查；
-   Phase 8（D-15）：阶段状态写 config_json["stages"]、阶段缓存
    （cache_key 内含媒体 checksum+配置+版本）、断点续跑、per-stage commit。
"""

import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from uuid import UUID

from app.application.errors import InvalidMediaError, NotFoundError
from app.application.ports import (
    AnalysisRunRepository,
    FrameExtractionPort,
    MediaRepository,
    SceneDetectionPort,
    TimelineRepository,
)
from app.application.task_runner import (
    compute_cache_key,
    set_stage,
    stage_done,
)
from app.domain.timeline import (
    AnalysisRun,
    Frame,
    RunStatus,
    Scene,
    Shot,
    ShotBoundary,
)

# 0.4.0：支持 FilmSens 导入时间轴（跳过自定义 FFmpeg 切点），并持久化来源键。
PIPELINE_VERSION = "0.4.0"

DEFAULT_CONFIG: dict[str, Any] = {
    # 0.15 由 docs/SHOT_BOUNDARY_EVALUATION.md 在 test.mov 上对比得出
    # （0.3 会漏检 score≈0.19 的软切；0.1 以下易吃入过渡残差）
    "scene_threshold": 0.15,
    "scene_grouping": "one_to_one",
    "representative_frame": "shot_middle",
}


def boundaries_to_shots(
    boundaries: list[ShotBoundary], duration_us: int
) -> list[tuple[int, int]]:
    """把边界列表切成 [start_us, end_us) 区间。忽略越界/重复边界。"""
    cuts = sorted({b.timestamp_us for b in boundaries if 0 < b.timestamp_us < duration_us})
    edges = [0, *cuts, duration_us]
    return [(edges[i], edges[i + 1]) for i in range(len(edges) - 1) if edges[i] < edges[i + 1]]


def group_shots_into_scenes(
    shots: list[Shot], strategy: str = "one_to_one"
) -> dict[int, int]:
    """返回 shot.index → scene 编号 的映射。

    Sprint 2 策略 "one_to_one"：每个 Shot 独占一个 Scene。
    基于内容的多镜头 Scene 分组依赖视觉理解（Sprint 5/6），此处仅保证
    数据模型支持一个 Scene 含多个 Shot（见 tests）。
    """
    if strategy != "one_to_one":
        raise ValueError(f"未知 scene_grouping 策略: {strategy}")
    return {s.index: s.index for s in shots}


def run_shot_pipeline(
    *,
    run: AnalysisRun,
    media_source_uri: str,
    media_duration_us: int | None,
    frames_dir: Path,
    run_repo: AnalysisRunRepository,
    timeline_repo: TimelineRepository,
    detector: SceneDetectionPort,
    extractor: FrameExtractionPort,
    cancel_event: threading.Event | None = None,
    config: dict[str, Any] | None = None,
    media_checksum: str | None = None,
    provided_timeline: list[dict[str, Any]] | None = None,
    commit_fn: Callable[[], None] | None = None,
) -> AnalysisRun:
    cfg = {
        **DEFAULT_CONFIG,
        **{k: v for k, v in (config or {}).items() if k != "stages"},
    }
    # 保留历史阶段状态（retry/resume 语义），仅覆盖配置键
    preserved_stages = dict(run.config_json.get("stages", {}))
    run.config_json = {**cfg, "stages": preserved_stages}
    run.status = RunStatus.running
    if run.started_at is None:
        run.started_at = datetime.now(timezone.utc)
    run_repo.save(run)
    if commit_fn:
        commit_fn()

    cache_key = compute_cache_key(
        media_checksum,
        cfg,
        PIPELINE_VERSION,
        "provided_timeline" if provided_timeline is not None else "detected",
        provided_timeline or [],
    )
    try:
        result = _execute(
            run=run,
            media_source_uri=media_source_uri,
            media_duration_us=media_duration_us,
            frames_dir=frames_dir,
            timeline_repo=timeline_repo,
            detector=detector,
            extractor=extractor,
            cancel_event=cancel_event,
            cfg=cfg,
            cache_key=cache_key,
            provided_timeline=provided_timeline,
            commit_fn=commit_fn,
        )
    except Exception as exc:
        run.status = RunStatus.failed
        run.completed_at = datetime.now(timezone.utc)
        run.error_json = {
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        run_repo.save(run)
        if commit_fn:
            commit_fn()
        return run

    if result == "cancelled":
        run.status = RunStatus.cancelled
    else:
        run.status = RunStatus.succeeded
    run.completed_at = datetime.now(timezone.utc)
    run_repo.save(run)
    if commit_fn:
        commit_fn()
    return run


def _execute(
    *,
    run: AnalysisRun,
    media_source_uri: str,
    media_duration_us: int | None,
    frames_dir: Path,
    timeline_repo: TimelineRepository,
    detector: SceneDetectionPort,
    extractor: FrameExtractionPort,
    cancel_event: threading.Event | None,
    cfg: dict[str, Any],
    cache_key: str,
    provided_timeline: list[dict[str, Any]] | None,
    commit_fn: Callable[[], None] | None,
) -> str:
    path = Path(media_source_uri)
    if not path.is_file():
        raise InvalidMediaError(f"源文件不可用: {path}")
    if media_duration_us is None or media_duration_us <= 0:
        raise InvalidMediaError(f"媒体缺少有效时长，请先执行 probe: {path}")

    # ---- 阶段 1：shot_detect（边界→scenes/shots） ----
    existing_shots = timeline_repo.list_shots(run.id)
    if stage_done(run, "shot_detect", cache_key) and existing_shots:
        shots = existing_shots
        set_stage(run, "shot_detect", "succeeded", cache_key=cache_key)
    else:
        set_stage(run, "shot_detect", "running", cache_key=cache_key)
        if cancel_event is not None and cancel_event.is_set():
            set_stage(run, "shot_detect", "cancelled", cache_key=cache_key)
            return "cancelled"
        if existing_shots:
            # 配置已变的重跑：清场后重建（scenes/shots 先删）
            timeline_repo.delete_timeline(run.id)
        if provided_timeline is not None:
            # FilmSens 导入：不重新侦测镜头，逐项校验连续覆盖后原样采用上游边界。
            try:
                items: list[dict[str, Any]] = []
                cursor = 0
                for expected_index, raw in enumerate(provided_timeline):
                    start = int(raw["start_us"])
                    end = int(raw["end_us"])
                    if (
                        start != cursor
                        or end <= start
                        or end > media_duration_us
                    ):
                        raise InvalidMediaError(
                            f"导入时间轴非法（index={expected_index}, "
                            f"start_us={start}, end_us={end}, "
                            f"previous_end_us={cursor}）"
                        )
                    items.append({**raw, "start_us": start, "end_us": end})
                    cursor = end
                if not items or cursor != media_duration_us:
                    raise InvalidMediaError(
                        f"导入时间轴未连续覆盖完整媒体: end_us={cursor}, "
                        f"duration_us={media_duration_us}"
                    )
                shots = [
                    Shot(
                        analysis_run_id=run.id,
                        scene_id=UUID(int=0),
                        index=i,
                        start_us=item["start_us"],
                        end_us=item["end_us"],
                        duration_us=item["end_us"] - item["start_us"],
                        source_key=item.get("source_key"),
                        source_detector=item.get("source_detector"),
                    )
                    for i, item in enumerate(items)
                ]
            except Exception as exc:
                set_stage(
                    run, "shot_detect", "failed", cache_key=cache_key, error=str(exc)
                )
                raise
        else:
            try:
                boundaries = detector.detect_boundaries(
                    path, threshold=float(cfg["scene_threshold"])
                )
            except Exception as exc:
                set_stage(
                    run, "shot_detect", "failed", cache_key=cache_key, error=str(exc)
                )
                raise
            intervals = boundaries_to_shots(boundaries, media_duration_us)
            if not intervals:
                set_stage(run, "shot_detect", "failed", cache_key=cache_key,
                          error="no shot intervals")
                raise InvalidMediaError(f"未产生任何 Shot 区间: {path}")

            shots = [
                Shot(
                    analysis_run_id=run.id,
                    scene_id=UUID(int=0),  # 占位，分组后回填
                    index=i,
                    start_us=start,
                    end_us=end,
                    duration_us=end - start,
                )
                for i, (start, end) in enumerate(intervals)
            ]
        scene_of_shot = group_shots_into_scenes(
            shots, strategy=str(cfg["scene_grouping"])
        )
        scenes: dict[int, Scene] = {}
        for shot in shots:
            scene_idx = scene_of_shot[shot.index]
            if scene_idx not in scenes:
                scenes[scene_idx] = Scene(
                    analysis_run_id=run.id,
                    index=scene_idx,
                    start_us=shot.start_us,
                    end_us=shot.end_us,
                )
            else:
                scenes[scene_idx].end_us = shot.end_us
            shot.scene_id = scenes[scene_idx].id

        timeline_repo.add_scenes(list(scenes.values()))
        timeline_repo.add_shots(shots)
        set_stage(run, "shot_detect", "succeeded", cache_key=cache_key)
        if commit_fn:
            commit_fn()

    # ---- 阶段 2：frame_extract（代表帧） ----
    set_stage(run, "frame_extract", "running", cache_key=cache_key)
    for shot in shots:
        if cancel_event is not None and cancel_event.is_set():
            set_stage(run, "frame_extract", "cancelled", cache_key=cache_key)
            return "cancelled"
        if shot.representative_frame_id is not None:
            continue  # 断点续跑：跳过已抽取
        mid_us = shot.start_us + (shot.duration_us // 2)
        out_path = frames_dir / f"shot_{shot.index:04d}.jpg"
        try:
            width, height = extractor.extract_frame(path, mid_us, out_path)
        except Exception as exc:
            set_stage(run, "frame_extract", "failed", cache_key=cache_key,
                      error=f"shot {shot.index}: {exc}")
            raise
        frame = Frame(
            shot_id=shot.id,
            timestamp_us=mid_us,
            image_uri=str(out_path),
            width=width,
            height=height,
            extraction_config={
                "source": cfg["representative_frame"],
                "ffmpeg": "-ss/middle -frames:v 1 -q:v 2",
            },
        )
        timeline_repo.add_frames([frame])
        shot.representative_frame_id = frame.id
        timeline_repo.save_shot(shot)
        if commit_fn:
            commit_fn()  # per-shot 提交，失败保留已抽帧

    set_stage(run, "frame_extract", "succeeded", cache_key=cache_key)
    return "succeeded"

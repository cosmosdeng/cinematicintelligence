"""Cinematic Analysis Pipeline 编排（PRD Phase 6）。

对既有 Shot 分析 Run 执行各能力并落库：
-   Shot 字段回填：shot_type / camera_angle / camera_movement /
    composition_json / color_analysis_json（PRD §8.3）
-   Observation：观察与推断分开（FR-052），挂证据帧与 model_execution_id
-   Sequence 表 + 整片报告（模板渲染，不以模型长文本为唯一资产）
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from uuid import UUID

from app.application.cinematic_analysis import (
    MOVEMENT_PROMPT,
    SHOT_PROFILE_PROMPT,
    parse_audio_events,
    parse_movement_segments,
    parse_shot_profile,
)
from app.application.cinematic_deterministic import (
    align_audiovisual,
    build_emotion_timeline,
    classify_transitions,
    compute_color_stats,
    compute_rhythm,
    group_sequences,
    render_film_report,
)
from app.application.ports import VideoUnderstandingPort
from app.application.use_cases.run_model_execution import (
    run_audio_analysis,
    run_image_analysis,
    run_video_analysis,
)
from app.domain.cinematic import (
    AudioEvent,
    CinematicAnalysisBundle,
    MovementSegment,
    ShotProfile,
)
from app.domain.entities import EpistemicStatus, Evidence, Observation
from app.domain.modeling import AudioAnalysisConfig, ImageAnalysisConfig, VideoAnalysisConfig
from app.domain.timeline import Frame, Shot
from app.infrastructure.media.scene_detection import FFmpegSceneDetector


logger = logging.getLogger("cinematic.pipeline")


@dataclass
class CinematicPipelineResult:
    bundle: CinematicAnalysisBundle
    report_markdown: str = ""
    observations: list[Observation] = field(default_factory=list)
    model_calls: int = 0
    cancelled: bool = False


def run_cinematic_analysis(
    *,
    run_id: UUID,
    media_asset_id: UUID,
    media_source_uri: str,
    shots: list[Shot],
    frames_by_shot: dict[UUID, Frame],
    port: VideoUnderstandingPort,
    exec_repo: Any,
    evidence_repo: Any,
    observation_repo: Any,
    sequence_repo: Any,
    shot_repo: Any,
    output_dir: Path,
    audio_uri: str | None = None,
    detector: Any | None = None,
    skip_transition_detection: bool = False,
    cancel_event: Any | None = None,
    commit_fn: Any | None = None,
    progress_fn: Callable[[str, int, int], None] | None = None,
) -> CinematicPipelineResult:
    bundle = CinematicAnalysisBundle(
        media_asset_id=str(media_asset_id), analysis_run_id=str(run_id)
    )
    out = output_dir / "cinematic" / str(run_id)
    out.mkdir(parents=True, exist_ok=True)
    ordered = sorted(shots, key=lambda s: s.index)
    observations: list[Observation] = []
    calls = 0

    def report_progress(phase: str, completed: int, total: int) -> None:
        if progress_fn is not None:
            progress_fn(phase, completed, total)

    # ---- 1. 逐镜静态档案（FR-020/021/027印象/FR-052 可观察情绪） ----
    report_progress("shot_profiles", 0, len(ordered))
    for shot_number, shot in enumerate(ordered, start=1):
        if cancel_event is not None and cancel_event.is_set():
            result = CinematicPipelineResult(bundle=bundle, cancelled=True)
            return result
        frame = frames_by_shot.get(shot.id)
        if frame is None:
            report_progress("shot_profiles", shot_number, len(ordered))
            continue
        outcome = run_image_analysis(
            exec_repo=exec_repo, port=port,
            image_uris=[frame.image_uri],
            prompt=SHOT_PROFILE_PROMPT,
            config=ImageAnalysisConfig(max_new_tokens=640),
            output_dir=out, analysis_run_id=run_id,
        )
        calls += 1
        try:
            profile = parse_shot_profile(outcome.raw_text)
        except Exception as exc:
            logger.warning("shot %s profile parse failed: %s", shot.index, exc)
            report_progress("shot_profiles", shot_number, len(ordered))
            continue
        bundle.shot_profiles[shot.index] = profile

        evidence = evidence_repo.add(Evidence(
            media_asset_id=media_asset_id, evidence_type="frame",
            start_us=frame.timestamp_us, end_us=frame.timestamp_us,
            frame_uri=frame.image_uri,
            source_description=f"shot {shot.index} 代表帧",
        ))
        shot_repo.save_profile(shot, profile)
        observations.append(observation_repo.add(Observation(
            analysis_run_id=run_id, target_type="shot", target_id=shot.id,
            category="cinematic_shot_profile",
            content=(
                f"{profile.shot_size.value}/{profile.camera_angle.value}; "
                f"action: {profile.visible_action}; setting: {profile.setting}"
            ),
            confidence=profile.confidence, evidence_ids=[evidence.id],
            model_execution_id=outcome.execution.id,
            epistemic_status=EpistemicStatus.observed,
        )))
        if profile.emotion_inferred:
            observations.append(observation_repo.add(Observation(
                analysis_run_id=run_id, target_type="shot", target_id=shot.id,
                category="emotion_inferred",
                content=profile.emotion_inferred,
                evidence_ids=[evidence.id],
                model_execution_id=outcome.execution.id,
                epistemic_status=EpistemicStatus.inferred,
            )))
        try:
            bundle.color_stats[shot.index] = compute_color_stats(frame.image_uri)
            shot_repo.save_color(
                shot, bundle.color_stats[shot.index], profile.color_impression
            )
        except Exception as exc:
            logger.warning("shot %s color stats failed: %s", shot.index, exc)
        report_progress("shot_profiles", shot_number, len(ordered))

    # ---- 2. 时序运动（FR-022/023，视觉-only 视频） ----
    movement_segments: list[MovementSegment] = []
    report_progress("movement", 0, 1)
    try:
        outcome = run_video_analysis(
            exec_repo=exec_repo, port=port,
            media_uri=media_source_uri,
            prompt=MOVEMENT_PROMPT,
            config=VideoAnalysisConfig(include_audio=False, max_new_tokens=1024),
            output_dir=out, analysis_run_id=run_id, structured=False,
        )
        calls += 1
        movement_segments = parse_movement_segments(outcome.raw_text)
    except Exception as exc:
        logger.warning("movement analysis failed: %s", exc)
        movement_segments = []
    report_progress("movement", 1, 1)
    bundle.movement_segments = movement_segments
    for shot in ordered:
        mid = (shot.start_us + shot.end_us) / 2 / 1e6
        seg = next((s for s in movement_segments if s.start_s <= mid < s.end_s), None)
        if seg is not None:
            shot_repo.save_movement(shot, seg.camera_movement.value)

    # ---- 3. 声音事件（FR-033/034，独立音轨） ----
    audio_events: list[AudioEvent] = []
    if audio_uri:
        report_progress("audio_events", 0, 1)
        try:
            from app.application.cinematic_analysis import AUDIO_EVENTS_PROMPT

            outcome = run_audio_analysis(
                exec_repo=exec_repo, port=port, audio_uri=audio_uri,
                prompt=AUDIO_EVENTS_PROMPT,
                config=AudioAnalysisConfig(max_new_tokens=768),
                output_dir=out, analysis_run_id=run_id,
            )
            calls += 1
            audio_events = parse_audio_events(outcome.raw_text)
        except Exception as exc:
            logger.warning("audio events failed: %s", exc)
            audio_events = []
        report_progress("audio_events", 1, 1)
    bundle.audio_events = audio_events

    # ---- 4. 确定性聚合：节奏/转场/声画/情绪/Sequence ----
    report_progress("finalizing", 0, 1)
    bundle.rhythm = compute_rhythm(ordered)
    if skip_transition_detection:
        # 导入时间轴来自 OmniShotCut；不再用 FFmpeg 的另一套切点冒充转场分数。
        bundle.transitions = []
    else:
        det = detector or FFmpegSceneDetector()
        try:
            boundaries = det.detect_boundaries(Path(media_source_uri), threshold=0.15)
            bundle.transitions = classify_transitions(boundaries)
        except Exception as exc:
            logger.warning("transition classify failed: %s", exc)
            bundle.transitions = []
    bundle.audiovisual_relations = align_audiovisual(audio_events, ordered)
    bundle.emotion_timeline = build_emotion_timeline(ordered, bundle.shot_profiles)
    bundle.sequences = group_sequences(ordered, bundle.shot_profiles)
    if hasattr(sequence_repo, "delete_by_run"):
        sequence_repo.delete_by_run(run_id)  # 幂等重跑（D-15）
    for seq in bundle.sequences:
        sequence_repo.add(seq, run_id)

    # ---- 5. 整片报告（模板渲染） ----
    report = render_film_report(
        media_filename=Path(media_source_uri).name,
        shots=ordered,
        profiles=bundle.shot_profiles,
        color_stats=bundle.color_stats,
        rhythm=bundle.rhythm,
        transitions=bundle.transitions,
        movement_note="；".join(
            f"[{s.start_s:.2f}-{s.end_s:.2f}s] {s.camera_movement.value}: "
            f"{s.subject_movement}"
            for s in movement_segments
        ) or "（无）",
        audio_events=audio_events,
        relations=bundle.audiovisual_relations,
        sequences=bundle.sequences,
        emotion_timeline=bundle.emotion_timeline,
    )
    (out / "report.md").write_text(report, encoding="utf-8")
    (out / "bundle.json").write_text(bundle.model_dump_json(indent=1), encoding="utf-8")
    report_progress("finalizing", 1, 1)

    return CinematicPipelineResult(
        bundle=bundle, report_markdown=report,
        observations=observations, model_calls=calls,
    )

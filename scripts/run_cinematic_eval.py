"""对既有 Shot 分析 Run 执行 Cinematic Analysis Pipeline 并输出摘要。

用法：.venv/bin/python scripts/run_cinematic_eval.py --run-id <uuid> [--audio <wav>]
"""
import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))
from uuid import UUID  # noqa: E402

from app.application.use_cases.run_cinematic_analysis import run_cinematic_analysis  # noqa: E402
from app.domain.timeline import Frame  # noqa: E402
from app.infrastructure.database.base import get_session_factory  # noqa: E402
from app.infrastructure.database.models import FrameORM  # noqa: E402
from app.infrastructure.database.repositories import (  # noqa: E402
    SqlAlchemyAnalysisRunRepository,
    SqlAlchemyEvidenceRepository,
    SqlAlchemyMediaRepository,
    SqlAlchemyModelExecutionRepository,
    SqlAlchemyObservationRepository,
    SqlAlchemySequenceRepository,
    SqlAlchemyTimelineRepository,
)
from app.infrastructure.models.wemm_adapter import get_shared_adapter  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--audio", default=str(PROJECT_ROOT / "tests/fixtures/modality/test_audio_only.wav"))
    args = parser.parse_args()
    run_id = UUID(args.run_id)
    session = get_session_factory()()
    try:
        run = SqlAlchemyAnalysisRunRepository(session).get(run_id)
        media = SqlAlchemyMediaRepository(session).get(run.media_asset_id)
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
        result = run_cinematic_analysis(
            run_id=run_id, media_asset_id=media.id,
            media_source_uri=media.source_uri, shots=shots,
            frames_by_shot=frames_by_shot, port=get_shared_adapter(),
            exec_repo=SqlAlchemyModelExecutionRepository(session),
            evidence_repo=SqlAlchemyEvidenceRepository(session),
            observation_repo=SqlAlchemyObservationRepository(session),
            sequence_repo=SqlAlchemySequenceRepository(session),
            shot_repo=timeline,
            output_dir=PROJECT_ROOT / "data/model_outputs",
            audio_uri=args.audio if Path(args.audio).is_file() else None,
        )
        session.commit()
    finally:
        session.close()

    b = result.bundle
    print(f"模型调用 {result.model_calls} 次；观察 {len(result.observations)} 条")
    print(f"镜头档案 {len(b.shot_profiles)}  色彩 {len(b.color_stats)}  "
          f"运动段 {len(b.movement_segments)}  音频事件 {len(b.audio_events)}")
    print(f"节奏: {b.rhythm.pacing_trend}（{b.rhythm.note}）")
    print(f"转场: {len(b.transitions)}（硬切 "
          f"{sum(1 for t in b.transitions if t.transition_type=='hard_cut')}）")
    print(f"Sequence: {[(s.index, s.label, s.shot_indexes) for s in b.sequences]}")
    print(f"声画关系: {len(b.audiovisual_relations)}")
    out = PROJECT_ROOT / "data/model_outputs/cinematic" / str(run_id)
    print(f"报告: {out / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())


def reaggregate(run_id: UUID) -> None:
    """从已保存 bundle.json 重算 Sequence/报告（不调用模型）。"""
    from app.application.cinematic_deterministic import (
        build_emotion_timeline,
        group_sequences,
        render_film_report,
    )
    from app.domain.cinematic import CinematicAnalysisBundle
    from app.domain.timeline import Shot as ShotModel
    from app.infrastructure.database.models import SequenceORM

    out = PROJECT_ROOT / "data/model_outputs/cinematic" / str(run_id)
    bundle = CinematicAnalysisBundle.model_validate_json((out / "bundle.json").read_text(encoding="utf-8"))
    session = get_session_factory()()
    try:
        timeline = SqlAlchemyTimelineRepository(session)
        shots = timeline.list_shots(run_id)
        ordered = sorted(shots, key=lambda s: s.index)
        bundle.sequences = group_sequences(ordered, bundle.shot_profiles)
        bundle.emotion_timeline = build_emotion_timeline(ordered, bundle.shot_profiles)
        session.query(SequenceORM).filter_by(analysis_run_id=run_id).delete()
        seq_repo = SqlAlchemySequenceRepository(session)
        for seq in bundle.sequences:
            seq_repo.add(seq, run_id)
        media = SqlAlchemyMediaRepository(session).get(
            SqlAlchemyAnalysisRunRepository(session).get(run_id).media_asset_id
        )
        report = render_film_report(
            media_filename=Path(media.source_uri).name, shots=ordered,
            profiles=bundle.shot_profiles, color_stats=bundle.color_stats,
            rhythm=bundle.rhythm, transitions=bundle.transitions,
            movement_note="；".join(
                f"[{s.start_s:.2f}-{s.end_s:.2f}s] {s.camera_movement.value}: {s.subject_movement}"
                for s in bundle.movement_segments
            ) or "（无）",
            audio_events=bundle.audio_events, relations=bundle.audiovisual_relations,
            sequences=bundle.sequences, emotion_timeline=bundle.emotion_timeline,
        )
        (out / "report.md").write_text(report, encoding="utf-8")
        (out / "bundle.json").write_text(bundle.model_dump_json(indent=1), encoding="utf-8")
        session.commit()
        print("sequences:", [(s.index, s.label, s.shot_indexes) for s in bundle.sequences])
    finally:
        session.close()

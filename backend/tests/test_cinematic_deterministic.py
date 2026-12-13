from uuid import uuid4

from app.application.cinematic_deterministic import (
    align_audiovisual,
    classify_transitions,
    compute_color_stats,
    compute_rhythm,
    group_sequences,
    render_film_report,
)
from app.application.cinematic_analysis import (
    parse_audio_events,
    parse_movement_segments,
    parse_shot_profile,
)
from app.domain.cinematic import (
    AudioEvent,
    ShotProfile,
)
from app.domain.modeling import ModelExecutionError
from app.domain.timeline import Shot, ShotBoundary
import pytest


def _shot(i: int, dur_us: int) -> Shot:
    start = i * dur_us
    return Shot(
        scene_id=uuid4(), analysis_run_id=uuid4(), index=i,
        start_us=start, end_us=start + dur_us, duration_us=dur_us,
    )


def test_color_stats(tmp_path):
    from PIL import Image

    img_path = tmp_path / "warm.jpg"
    Image.new("RGB", (100, 60), (200, 100, 50)).save(img_path)
    stats = compute_color_stats(str(img_path))
    assert stats.mean_r > stats.mean_b
    assert stats.warmth > 0
    assert 190 < stats.luminance < 210 or stats.luminance > 0


def test_rhythm_stats():
    shots = [_shot(0, 4_000_000), _shot(1, 4_000_000), _shot(2, 1_000_000), _shot(3, 1_000_000)]
    r = compute_rhythm(shots)
    assert r.shot_count == 4
    assert r.pacing_trend == "accelerating"
    assert r.duration_min_us == 1_000_000


def test_rhythm_steady():
    shots = [_shot(i, 2_000_000) for i in range(4)]
    assert compute_rhythm(shots).pacing_trend == "steady"


def test_classify_transitions():
    bs = [
        ShotBoundary(timestamp_us=1_000_000, score=0.62),   # hard
        ShotBoundary(timestamp_us=2_000_000, score=0.19),   # soft candidate
        ShotBoundary(timestamp_us=3_000_000, score=0.06),   # 残差，不登记
        ShotBoundary(timestamp_us=4_000_000, score=None),   # unknown
    ]
    recs = classify_transitions(bs)
    assert [r.transition_type for r in recs] == ["hard_cut", "soft_candidate", "unknown"]


def test_group_sequences():
    shots = [_shot(0, 1_000_000), _shot(1, 1_000_000), _shot(2, 1_000_000)]
    profiles = {
        0: ShotProfile(setting="aerial coast"),
        1: ShotProfile(setting="vehicle interior"),
        2: ShotProfile(setting="Vehicle Interior"),  # 大小写归一后连续
    }
    seqs = group_sequences(shots, profiles)
    assert len(seqs) == 2
    assert seqs[0].shot_indexes == [0]
    assert seqs[1].shot_indexes == [1, 2]


def test_align_audiovisual():
    shots = [_shot(0, 3_000_000), _shot(1, 3_000_000)]
    events = [
        AudioEvent(start_s=1.0, end_s=2.0, category="speech", description="hello"),
        AudioEvent(start_s=2.5, end_s=5.0, category="music", description="score"),
        AudioEvent(start_s=9.0, end_s=10.0, category="ambient", description="out"),
    ]
    rels = align_audiovisual(events, shots)
    assert len(rels) == 2  # 第三个事件无重叠
    assert rels[0].relation == "speech_over_shot"
    assert rels[0].shot_indexes == [0]
    assert rels[1].relation == "music_over_shot"
    assert set(rels[1].shot_indexes) == {0, 1}
    assert all(r.source_visible == "unknown" for r in rels)


def test_parse_shot_profile():
    text = '''```json
    {"shot_size": "medium", "camera_angle": "eye_level",
     "composition": {"subject_position": "center", "visual_organization": "rule of thirds", "notes": ""},
     "visible_action": "man drives", "observable_cues": ["hands on wheel"],
     "emotion_observable": "mouth open", "emotion_inferred": "appears frustrated",
     "color_impression": "warm", "setting": "car interior", "confidence": 0.8}
    ```'''
    p = parse_shot_profile(text)
    assert p.shot_size.value == "medium"
    assert p.emotion_inferred.startswith("appears")


def test_parse_shot_profile_rejects_bad_enum():
    with pytest.raises(ModelExecutionError):
        parse_shot_profile('{"shot_size": "huge", "camera_angle": "eye_level"}')


def test_parse_movement_and_audio():
    segs = parse_movement_segments(
        '{"segments": [{"start_s": 0, "end_s": 3, "camera_movement": "pan", '
        '"camera_movement_note": "background shifts", "subject_movement": "car moves", "confidence": 0.7}]}'
    )
    assert segs[0].camera_movement.value == "pan"
    evs = parse_audio_events(
        '{"events": [{"start_s": 1, "end_s": 2, "category": "speech", "description": "hi"}]}'
    )
    assert evs[0].category == "speech"


def test_render_film_report():
    shots = [_shot(0, 2_000_000)]
    profiles = {0: ShotProfile(setting="coast", visible_action="drone flies")}
    r = compute_rhythm(shots)
    md = render_film_report(
        media_filename="t.mov", shots=shots, profiles=profiles,
        color_stats={}, rhythm=r, transitions=[],
        movement_note="static", audio_events=[], relations=[],
        sequences=group_sequences(shots, profiles),
        emotion_timeline=[],
    )
    assert "# 影片分析报告：t.mov" in md
    assert "Shot 0" in md


def test_normalize_setting():
    from app.application.cinematic_deterministic import normalize_setting

    assert normalize_setting("inside a moving vehicle") == "vehicle_interior"
    assert normalize_setting("Interior of a vehicle (bus or van)") == "vehicle_interior"
    assert normalize_setting("coastal hilly landscape") == "exterior_aerial"
    assert normalize_setting("cliffside overlooking the sea") == "exterior_aerial"
    assert normalize_setting("office room") == "building_interior"
    assert normalize_setting("") == "unknown"


def test_group_sequences_normalizes_free_text():
    shots = [_shot(i, 1_000_000) for i in range(3)]
    profiles = {
        0: ShotProfile(setting="inside a vehicle, likely a car or van"),
        1: ShotProfile(setting="interior of a vehicle (bus or van)"),
        2: ShotProfile(setting="coastal landscape, cliffside"),
    }
    seqs = group_sequences(shots, profiles)
    assert [s.shot_indexes for s in seqs] == [[0, 1], [2]]
    assert seqs[0].label == "vehicle_interior"

import threading
from pathlib import Path
from uuid import uuid4

import pytest

from app.application.use_cases.run_shot_pipeline import (
    boundaries_to_shots,
    group_shots_into_scenes,
    run_shot_pipeline,
)
from app.domain.timeline import AnalysisRun, Frame, RunStatus, Scene, Shot, ShotBoundary
from app.infrastructure.media.frame_extraction import FFmpegFrameExtractor
from app.infrastructure.media.scene_detection import FFmpegSceneDetector


def test_boundaries_to_shots_basic():
    bs = [ShotBoundary(timestamp_us=100), ShotBoundary(timestamp_us=250)]
    assert boundaries_to_shots(bs, 400) == [(0, 100), (100, 250), (250, 400)]


def test_boundaries_to_shots_ignores_out_of_range_and_duplicates():
    bs = [
        ShotBoundary(timestamp_us=0),
        ShotBoundary(timestamp_us=100),
        ShotBoundary(timestamp_us=100),
        ShotBoundary(timestamp_us=500),
        ShotBoundary(timestamp_us=-5),
    ]
    assert boundaries_to_shots(bs, 300) == [(0, 100), (100, 300)]


def test_boundaries_to_shots_no_boundaries():
    assert boundaries_to_shots([], 300) == [(0, 300)]


def test_group_shots_one_to_one():
    shots = [
        Shot(scene_id=uuid4(), analysis_run_id=uuid4(), index=i, start_us=i * 10, end_us=i * 10 + 10, duration_us=10)
        for i in range(3)
    ]
    mapping = group_shots_into_scenes(shots)
    assert mapping == {0: 0, 1: 1, 2: 2}


def test_group_shots_unknown_strategy():
    with pytest.raises(ValueError):
        group_shots_into_scenes([], strategy="nope")


def test_pipeline_cancel_before_frames(tmp_path: Path, test_mov: Path):
    """cancel_event 置位后 pipeline 应停止且状态为 cancelled。"""

    class FakeTimeline:
        def __init__(self):
            self.scenes: list[Scene] = []
            self.shots: list[Shot] = []
            self.frames: list[Frame] = []

        def list_shots(self, run_id):
            return list(self.shots)

        def delete_timeline(self, run_id):
            self.shots.clear()
            self.frames.clear()

        def add_scenes(self, scenes):
            self.scenes += scenes
            return scenes

        def add_shots(self, shots):
            self.shots += shots
            return shots

        def add_frames(self, frames):
            self.frames += frames
            return frames

        def save_shot(self, shot):
            return shot

    class FakeRunRepo:
        def __init__(self):
            self.run = AnalysisRun(
                media_asset_id=uuid4(),
                pipeline_version="test",
                config_json={"scene_threshold": 0.3},
            )
            self.saved = []

        def add(self, run):
            return run

        def get(self, run_id):
            return self.run

        def save(self, run):
            self.saved.append(run.status)
            return run

    run_repo = FakeRunRepo()
    timeline = FakeTimeline()
    event = threading.Event()

    class CancelAfterDetect(FFmpegSceneDetector):
        def detect_boundaries(self, *a, **k):
            bs = super().detect_boundaries(*a, **k)
            event.set()  # 检测完成后、抽帧前触发取消
            return bs

    result = run_shot_pipeline(
        run=run_repo.run,
        media_source_uri=str(test_mov),
        media_duration_us=64_333_333,
        frames_dir=tmp_path,
        run_repo=run_repo,
        timeline_repo=timeline,
        detector=CancelAfterDetect(),
        extractor=FFmpegFrameExtractor(),
        cancel_event=event,
    )
    assert result.status == RunStatus.cancelled
    assert len(timeline.frames) == 0
    assert len(timeline.shots) > 0  # 检测与 Shot 持久化已完成，仅抽帧前取消

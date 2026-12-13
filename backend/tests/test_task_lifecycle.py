import threading
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.application.task_runner import mark_orphan_runs
from app.application.use_cases.run_shot_pipeline import run_shot_pipeline
from app.domain.timeline import AnalysisRun, RunStatus, Scene, Shot
from app.infrastructure.database.base import get_session_factory
from app.infrastructure.database.repositories import (
    SqlAlchemyAnalysisRunRepository,
    SqlAlchemyTimelineRepository,
)
from app.infrastructure.media.frame_extraction import FFmpegFrameExtractor
from app.infrastructure.media.scene_detection import FFmpegSceneDetector


class ExplodingDetector:
    def detect_boundaries(self, path, threshold):
        raise RuntimeError("ffmpeg 场景检测炸了")


class FakeTimeline:
    def __init__(self):
        self.scenes: list[Scene] = []
        self.shots: list[Shot] = []
        self.frames = []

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
    def __init__(self, run: AnalysisRun):
        self.run = run
        self.save_count = 0

    def add(self, run):
        return run

    def get(self, run_id):
        return self.run

    def save(self, run):
        self.save_count += 1
        return run


def test_failed_run_keeps_context_and_partial_artifacts(tmp_path: Path, test_mov: Path):
    """失败任务保留上下文：error_json 含 stage/traceback；已成产物不丢。"""
    run = AnalysisRun(media_asset_id=uuid4(), pipeline_version="test",
                      config_json={})
    repo = FakeRunRepo(run)
    timeline = FakeTimeline()
    commits = []

    result = run_shot_pipeline(
        run=run,
        media_source_uri=str(test_mov),
        media_duration_us=64_333_333,
        frames_dir=tmp_path,
        run_repo=repo,
        timeline_repo=timeline,
        detector=ExplodingDetector(),
        extractor=FFmpegFrameExtractor(),
        commit_fn=lambda: commits.append(1),
        media_checksum="deadbeef",
    )
    assert result.status == RunStatus.failed
    assert result.error_json is not None
    assert "场景检测炸了" in result.error_json["error"]
    assert "Traceback" in result.error_json["traceback"]
    # 阶段状态保留失败原因
    assert result.config_json["stages"]["shot_detect"]["status"] == "failed"
    assert "场景检测炸了" in result.config_json["stages"]["shot_detect"]["error"]


def test_cache_skips_redo_on_retry(tmp_path: Path, test_mov: Path):
    """retry/resume：已成功阶段输入未变则跳过（检测只跑一次）。"""
    calls = {"detect": 0}

    class CountingDetector(FFmpegSceneDetector):
        def detect_boundaries(self, *a, **k):
            calls["detect"] += 1
            return super().detect_boundaries(*a, **k)

    run = AnalysisRun(media_asset_id=uuid4(), pipeline_version="test")
    repo = FakeRunRepo(run)
    timeline = FakeTimeline()
    kwargs = dict(
        run=run,
        media_source_uri=str(test_mov),
        media_duration_us=64_333_333,
        frames_dir=tmp_path,
        run_repo=repo,
        timeline_repo=timeline,
        detector=CountingDetector(),
        extractor=FFmpegFrameExtractor(),
        media_checksum="abc123",
    )
    r1 = run_shot_pipeline(**kwargs)
    assert r1.status == RunStatus.succeeded
    assert calls["detect"] == 1
    assert len(timeline.frames) > 0

    # 同配置重跑（模拟 retry）：shot_detect 缓存命中，帧已全抽 → 零检测零抽帧
    r2 = run_shot_pipeline(**kwargs)
    assert r2.status == RunStatus.succeeded
    assert calls["detect"] == 1  # 未再调用检测

    # 输入变更（checksum 变）→ 重新检测
    kwargs["media_checksum"] = "changed"
    r3 = run_shot_pipeline(**kwargs)
    assert r3.status == RunStatus.succeeded
    assert calls["detect"] == 2


def _setup_run(client: TestClient, test_mov: Path) -> str:
    project_id = client.post("/api/projects", json={"name": "lifecycle"}).json()["id"]
    media = client.post(
        f"/api/projects/{project_id}/media", json={"source_uri": str(test_mov)}
    ).json()
    client.post(f"/api/media/{media['id']}/probe")
    run = client.post(f"/api/media/{media['id']}/analysis-runs", json={}).json()
    return run["id"]


def _wait_terminal(client: TestClient, run_id: str, timeout_s: float = 60):
    import time

    deadline = time.time() + timeout_s
    while time.time() < deadline:
        run = client.get(f"/api/analysis-runs/{run_id}").json()
        if run["status"] in ("succeeded", "failed", "cancelled"):
            return run
        time.sleep(0.2)
    raise AssertionError("not terminal")


def test_retry_endpoint(client: TestClient, test_mov: Path):
    run_id = _setup_run(client, test_mov)
    run = _wait_terminal(client, run_id)
    assert run["status"] == "succeeded"

    # 成功的 run 不可 retry
    resp = client.post(f"/api/analysis-runs/{run_id}/retry", json={"target": "shot"})
    assert resp.status_code == 409

    # 人为标 failed 后 retry → 重新执行成功（缓存命中路径）
    session = get_session_factory()()
    try:
        repo = SqlAlchemyAnalysisRunRepository(session)
        run_d = repo.get(__import__("uuid").UUID(run_id))
        run_d.status = RunStatus.failed
        run_d.error_json = {"stage": "shot_detect", "error": "injected"}
        repo.save(run_d)
        session.commit()
    finally:
        session.close()

    resp = client.post(f"/api/analysis-runs/{run_id}/retry", json={"target": "shot"})
    assert resp.status_code == 202, resp.text
    run = _wait_terminal(client, run_id)
    assert run["status"] == "succeeded"


def test_cancel_idempotent(client: TestClient, test_mov: Path):
    run_id = _setup_run(client, test_mov)
    run = _wait_terminal(client, run_id)
    # 把 run 改成 queued 来测取消流程
    session = get_session_factory()()
    try:
        repo = SqlAlchemyAnalysisRunRepository(session)
        run_d = repo.get(__import__("uuid").UUID(run_id))
        run_d.status = RunStatus.queued
        repo.save(run_d)
        session.commit()
    finally:
        session.close()

    r1 = client.post(f"/api/analysis-runs/{run_id}/cancel")
    assert r1.status_code == 200
    assert r1.json()["status"] == "cancelled"
    # 幂等：再取消仍 200
    r2 = client.post(f"/api/analysis-runs/{run_id}/cancel")
    assert r2.status_code == 200
    assert r2.json()["status"] == "cancelled"
    # 成功的 run 不能取消
    session = get_session_factory()()
    try:
        repo = SqlAlchemyAnalysisRunRepository(session)
        run_d = repo.get(__import__("uuid").UUID(run_id))
        run_d.status = RunStatus.succeeded
        repo.save(run_d)
        session.commit()
    finally:
        session.close()
    r3 = client.post(f"/api/analysis-runs/{run_id}/cancel")
    assert r3.status_code == 409


def test_orphan_run_recovery(client: TestClient, test_mov: Path):
    run_id = _setup_run(client, test_mov)
    session = get_session_factory()()
    try:
        repo = SqlAlchemyAnalysisRunRepository(session)
        run_d = repo.get(__import__("uuid").UUID(run_id))
        run_d.status = RunStatus.running  # 模拟进程崩溃残留
        repo.save(run_d)
        session.commit()

        recovered = mark_orphan_runs(repo)
        assert recovered >= 1
        session.commit()

        run_d = repo.get(__import__("uuid").UUID(run_id))
        assert run_d.status == RunStatus.failed
        assert run_d.error_json["stage"] == "lifecycle"
    finally:
        session.close()

import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.domain.timeline import RunStatus
from app.infrastructure.database.base import get_session_factory
from app.infrastructure.database.models import FrameORM


def _wait_for_run(client: TestClient, run_id: str, timeout_s: float = 60) -> dict:
    """轮询直至分析任务进入终态（BackgroundTasks 在后台线程执行）。"""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        run = client.get(f"/api/analysis-runs/{run_id}").json()
        if run["status"] in ("succeeded", "failed", "cancelled"):
            return run
        time.sleep(0.2)
    raise AssertionError(f"分析任务未在 {timeout_s}s 内结束: {run}")


def _setup_media(client: TestClient, test_mov: Path) -> tuple[str, str]:
    """返回 (project_id, media_id)，媒体已 probe。"""
    project_id = client.post("/api/projects", json={"name": "时间轴测试"}).json()["id"]
    media = client.post(
        f"/api/projects/{project_id}/media",
        json={"source_uri": str(test_mov)},
    ).json()
    client.post(f"/api/media/{media['id']}/probe")
    return project_id, media["id"]


def test_full_timeline_flow(client: TestClient, test_mov: Path):
    """Sprint 2 验收：创建分析任务 → Shot/Scene 结构 → 代表帧 → 时间轴查询。"""
    _, media_id = _setup_media(client, test_mov)

    resp = client.post(
        f"/api/media/{media_id}/analysis-runs",
        json={"config": {"scene_threshold": 0.3}},
    )
    assert resp.status_code == 202, resp.text
    run = resp.json()
    run_id = run["id"]
    assert run["status"] in ("queued", "running", "succeeded")
    assert run["pipeline_version"] == "0.3.0"

    # 后台线程执行，轮询直至终态
    run = _wait_for_run(client, run_id)
    assert run["status"] == "succeeded", run.get("error_json")
    assert run["started_at"] and run["completed_at"]

    resp = client.get(f"/api/analysis-runs/{run_id}/scenes")
    assert resp.status_code == 200
    scenes = resp.json()
    assert len(scenes) >= 2, f"64s 多镜头素材应检出多个 Scene: {len(scenes)}"

    total_shots = 0
    total_frames = 0
    for scene in scenes:
        assert scene["start_us"] < scene["end_us"]
        resp = client.get(f"/api/scenes/{scene['id']}/shots")
        assert resp.status_code == 200
        shots = resp.json()
        assert shots, f"scene {scene['index']} 没有 shots"
        for shot in shots:
            # 每个 Shot 有起止时间且区间左闭右开
            assert shot["start_us"] < shot["end_us"]
            assert shot["duration_us"] == shot["end_us"] - shot["start_us"]
            assert shot["representative_frame_id"]
            resp = client.get(f"/api/shots/{shot['id']}")
            assert resp.status_code == 200
            detail = resp.json()
            assert detail["id"] == shot["id"]
            total_shots += 1

            # 代表帧与时间码对应：帧位于 Shot 区间内（中点）
            session = get_session_factory()()
            try:
                frame = session.get(FrameORM, shot["representative_frame_id"])
                assert frame is not None
                assert str(frame.shot_id) == shot["id"]
                assert shot["start_us"] <= frame.timestamp_us < shot["end_us"]
                assert Path(frame.image_uri).is_file()
                total_frames += 1
            finally:
                session.close()

    # Shot 区间不重叠、按 index 连续
    resp = client.get(f"/api/analysis-runs/{run_id}/scenes")
    all_shots = []
    for scene in resp.json():
        all_shots += client.get(f"/api/scenes/{scene['id']}/shots").json()
    all_shots.sort(key=lambda s: s["index"])
    for a, b in zip(all_shots, all_shots[1:]):
        assert a["end_us"] <= b["start_us"]
    assert total_shots == len(all_shots) == total_frames


def test_analysis_run_requires_probed_video(client: TestClient, test_mov: Path):
    project_id = client.post("/api/projects", json={"name": "未探测"}).json()["id"]
    media = client.post(
        f"/api/projects/{project_id}/media",
        json={"source_uri": str(test_mov)},
    ).json()
    resp = client.post(f"/api/media/{media['id']}/analysis-runs", json={})
    assert resp.status_code == 422
    assert "probe" in resp.json()["detail"]


def test_analysis_run_missing_media(client: TestClient):
    resp = client.post(
        "/api/media/00000000-0000-0000-0000-000000000000/analysis-runs", json={}
    )
    assert resp.status_code == 404


def test_timeline_404s(client: TestClient):
    assert client.get("/api/analysis-runs/00000000-0000-0000-0000-000000000000").status_code == 404
    assert client.get("/api/analysis-runs/00000000-0000-0000-0000-000000000000/scenes").status_code == 404
    assert client.get("/api/scenes/00000000-0000-0000-0000-000000000000/shots").status_code == 404
    assert client.get("/api/shots/00000000-0000-0000-0000-000000000000").status_code == 404


def test_reanalysis_creates_new_run(client: TestClient, test_mov: Path):
    """PRD FR-007：重新分析创建新 Run，不覆盖旧结果。"""
    _, media_id = _setup_media(client, test_mov)
    run1 = client.post(f"/api/media/{media_id}/analysis-runs", json={}).json()
    run2 = client.post(f"/api/media/{media_id}/analysis-runs", json={}).json()
    assert run1["id"] != run2["id"]
    assert _wait_for_run(client, run1["id"])["status"] == "succeeded"
    assert _wait_for_run(client, run2["id"])["status"] == "succeeded"

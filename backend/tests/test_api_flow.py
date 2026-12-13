import hashlib
from pathlib import Path

from fastapi.testclient import TestClient


def test_full_media_flow(client: TestClient, test_mov: Path):
    """Sprint 1 验收：创建项目 → 导入媒体 → 探测元数据 → 查询媒体详情。"""
    resp = client.post(
        "/api/projects",
        json={"name": "验收项目", "description": "Sprint 1 验收"},
    )
    assert resp.status_code == 201, resp.text
    project = resp.json()
    project_id = project["id"]
    assert project["name"] == "验收项目"
    assert project["status"] == "active"

    resp = client.post(
        f"/api/projects/{project_id}/media",
        json={"source_uri": str(test_mov)},
    )
    assert resp.status_code == 201, resp.text
    media = resp.json()
    media_id = media["id"]
    assert media["filename"] == "test.mov"
    assert media["file_size"] == test_mov.stat().st_size
    expected_checksum = hashlib.sha256(test_mov.read_bytes()).hexdigest()
    assert media["checksum"] == expected_checksum
    assert media["duration_us"] is None  # 导入阶段尚未探测

    resp = client.post(f"/api/media/{media_id}/probe")
    assert resp.status_code == 200, resp.text
    probed = resp.json()
    assert probed["has_video"] is True
    assert probed["has_audio"] is True
    assert probed["width"] == 1920
    assert probed["height"] == 1080
    assert probed["video_codec"] == "h264"
    assert probed["audio_codec"] == "pcm_s24le"
    assert probed["frame_rate_num"] == 24
    assert probed["frame_rate_den"] == 1
    assert abs(probed["duration_us"] - 64_333_333) < 1000
    assert probed["probe_json"] and "streams" in probed["probe_json"]

    resp = client.get(f"/api/media/{media_id}")
    assert resp.status_code == 200, resp.text
    detail = resp.json()
    assert detail["id"] == media_id
    assert detail["project_id"] == project_id
    assert detail["duration_us"] == probed["duration_us"]

    resp = client.get(f"/api/projects/{project_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == project_id


def test_project_list_and_detail(client: TestClient):
    resp = client.post("/api/projects", json={"name": "P1"})
    assert resp.status_code == 201
    resp = client.post("/api/projects", json={"name": "P2", "description": "第二个"})
    assert resp.status_code == 201

    resp = client.get("/api/projects")
    assert resp.status_code == 200
    names = {p["name"] for p in resp.json()}
    assert names == {"P1", "P2"}

    resp = client.get("/api/projects/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404


def test_import_media_to_missing_project(client: TestClient, test_mov: Path):
    resp = client.post(
        "/api/projects/00000000-0000-0000-0000-000000000000/media",
        json={"source_uri": str(test_mov)},
    )
    assert resp.status_code == 404

from pathlib import Path

from fastapi.testclient import TestClient


def _create_project(client: TestClient) -> str:
    resp = client.post("/api/projects", json={"name": "错误用例"})
    assert resp.status_code == 201
    return resp.json()["id"]


def test_import_missing_file(client: TestClient, tmp_path: Path):
    project_id = _create_project(client)
    resp = client.post(
        f"/api/projects/{project_id}/media",
        json={"source_uri": str(tmp_path / "不存在.mp4")},
    )
    assert resp.status_code == 422
    assert "文件不存在" in resp.json()["detail"]


def test_import_directory(client: TestClient, tmp_path: Path):
    project_id = _create_project(client)
    resp = client.post(
        f"/api/projects/{project_id}/media",
        json={"source_uri": str(tmp_path)},
    )
    assert resp.status_code == 422
    assert "不是普通文件" in resp.json()["detail"]


def test_import_empty_file(client: TestClient, tmp_path: Path):
    project_id = _create_project(client)
    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"")
    resp = client.post(
        f"/api/projects/{project_id}/media",
        json={"source_uri": str(empty)},
    )
    assert resp.status_code == 422
    assert "文件为空" in resp.json()["detail"]


def test_probe_unusable_media(client: TestClient, tmp_path: Path):
    """导入可登记任意文件，但探测非媒体文件须给出明确错误（FR-004）。"""
    project_id = _create_project(client)
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"this is not a media file")
    resp = client.post(
        f"/api/projects/{project_id}/media",
        json={"source_uri": str(junk)},
    )
    assert resp.status_code == 201
    media_id = resp.json()["id"]

    resp = client.post(f"/api/media/{media_id}/probe")
    assert resp.status_code == 422
    assert "FFprobe 探测失败" in resp.json()["detail"]


def test_probe_missing_media(client: TestClient):
    resp = client.post("/api/media/00000000-0000-0000-0000-000000000000/probe")
    assert resp.status_code == 404


def test_get_missing_media(client: TestClient):
    resp = client.get("/api/media/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404

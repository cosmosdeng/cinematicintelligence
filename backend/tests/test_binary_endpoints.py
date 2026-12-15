"""二进制/健康端点补盲：/healthz、/api/media/{id}/stream、/api/evidence/{id}/image。

冒烟口径（CI 红线：计划与事实严格区分）：只断言响应码、Content-Type 与
字节完整性，不涉及播放/渲染正确性。媒体/证据行直接入库（错误路径走不了
import_media 的存在性校验），文件走 tmp_path 或既有 fixture。
"""

from pathlib import Path
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from PIL import Image


def _new_project(client: TestClient) -> UUID:
    return UUID(client.post("/api/projects", json={"name": "端点补盲"}).json()["id"])


def _insert_media(project_id: UUID, source_uri: Path) -> UUID:
    from app.domain.media import MediaAsset
    from app.infrastructure.database.base import get_session_factory
    from app.infrastructure.database.repositories import SqlAlchemyMediaRepository

    session = get_session_factory()()
    try:
        media = SqlAlchemyMediaRepository(session).add(
            MediaAsset(
                project_id=project_id,
                source_uri=str(source_uri),
                filename=Path(source_uri).name,
                file_size=1,
                checksum="0" * 64,
            )
        )
        session.commit()
        return media.id
    finally:
        session.close()


def _insert_evidence(media_asset_id: UUID, frame_uri: str | None) -> UUID:
    from app.domain.entities import Evidence
    from app.infrastructure.database.base import get_session_factory
    from app.infrastructure.database.repositories import SqlAlchemyEvidenceRepository

    session = get_session_factory()()
    try:
        ev = SqlAlchemyEvidenceRepository(session).add(
            Evidence(
                media_asset_id=media_asset_id,
                evidence_type="frame",
                frame_uri=frame_uri,
            )
        )
        session.commit()
        return ev.id
    finally:
        session.close()


def _write_jpeg(path: Path) -> Path:
    Image.new("RGB", (4, 4), (12, 34, 56)).save(path, format="JPEG")
    return path


# ---- /healthz ---------------------------------------------------------------


def test_healthz(client: TestClient):
    resp = client.get("/healthz")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"status": "ok"}


# ---- /api/media/{id}/stream -------------------------------------------------


def test_stream_media_mov(client: TestClient, test_mov: Path):
    media_id = _insert_media(_new_project(client), test_mov)
    resp = client.get(f"/api/media/{media_id}/stream")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "video/quicktime"
    assert len(resp.content) == test_mov.stat().st_size


def test_stream_media_mp4_content_type(client: TestClient, tmp_path: Path):
    mp4 = tmp_path / "clip.mp4"
    mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 32)
    media_id = _insert_media(_new_project(client), mp4)
    resp = client.get(f"/api/media/{media_id}/stream")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "video/mp4"
    assert len(resp.content) == mp4.stat().st_size


def test_stream_media_source_missing(client: TestClient, tmp_path: Path):
    media_id = _insert_media(_new_project(client), tmp_path / "gone.mov")
    resp = client.get(f"/api/media/{media_id}/stream")
    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == "源文件不可用"


def test_stream_media_not_found(client: TestClient):
    resp = client.get(f"/api/media/{uuid4()}/stream")
    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == "MediaAsset not found"


# ---- /api/evidence/{id}/image -----------------------------------------------


def test_evidence_image(client: TestClient, tmp_path: Path):
    frame = _write_jpeg(tmp_path / "frame.jpg")
    media_id = _insert_media(_new_project(client), frame)
    ev_id = _insert_evidence(media_id, str(frame))
    resp = client.get(f"/api/evidence/{ev_id}/image")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "image/jpeg"
    assert len(resp.content) == frame.stat().st_size


def test_evidence_image_no_frame_uri(client: TestClient, tmp_path: Path):
    media_id = _insert_media(_new_project(client), tmp_path / "clip.mp4")
    ev_id = _insert_evidence(media_id, None)
    resp = client.get(f"/api/evidence/{ev_id}/image")
    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == "证据帧不存在"


def test_evidence_image_frame_missing(client: TestClient, tmp_path: Path):
    media_id = _insert_media(_new_project(client), tmp_path / "clip.mp4")
    ev_id = _insert_evidence(media_id, str(tmp_path / "gone.jpg"))
    resp = client.get(f"/api/evidence/{ev_id}/image")
    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == "帧文件不可用"


def test_evidence_image_not_found(client: TestClient):
    resp = client.get(f"/api/evidence/{uuid4()}/image")
    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == "证据帧不存在"

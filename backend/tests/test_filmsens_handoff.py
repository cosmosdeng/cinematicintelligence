"""FilmSens → CI 交接合同、幂等导入、导入时间轴与转写证据的回归测试。"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.domain.filmsens import frame_to_us


def _valid_payload(test_mov: Path) -> dict:
    digest = hashlib.sha256(test_mov.read_bytes()).hexdigest()
    fps_num, fps_den, frame_count = 24, 1, 1544
    # 4 段（每段 386 帧）的 FilmSens/OmniShotCut 示例时间轴；刻意与 FFmpeg 场景检测不同。
    edges = [0, 386, 772, 1158, frame_count]
    total_us = frame_to_us(frame_count, fps_num, fps_den)
    return {
        "contract_version": "filmsens-to-ci/1.0",
        "export_id": str(uuid4()),
        "source": {
            "system": "filmsens",
            "project_id": "film_handoff_test",
            "project_name": "test.mov",
            "exported_at": "2026-12-17T02:00:00+00:00",
        },
        "media": {
            "uri": str(test_mov),
            "sha256": digest,
            "size_bytes": test_mov.stat().st_size,
            "duration_us": total_us,
            "width": 1920,
            "height": 1080,
            "video_codec": "h264",
            "audio_codec": "pcm_s24le",
            "fps_num": fps_num,
            "fps_den": fps_den,
            "frame_count": frame_count,
            "has_audio": True,
        },
        "shots": [
            {
                "index": i,
                "shot_id": f"shot_{i + 1:03d}",
                "start_frame": edges[i],
                "end_frame": edges[i + 1],
                "detector": "omnishotcut_v1.5",
                "raw_boundaries": [386, 772, 1158],
                "accepted_boundaries": [386, 772, 1158],
                "manual_edited": False,
            }
            for i in range(4)
        ],
        "transcription": {
            "status": "partial",
            "language": "en",
            "model": "small",
            "source": "whisper_small",
            "error": "shot 4: unavailable",
            "segments": [
                {
                    "shot_index": 0,
                    "start_us": 1_000_000,
                    "end_us": 2_000_000,
                    "text": "Hello from the first shot",
                    "confidence": 0.91,
                },
                {
                    "shot_index": None,
                    "start_us": frame_to_us(386, fps_num, fps_den) + 100_000,
                    "end_us": frame_to_us(386, fps_num, fps_den) + 900_000,
                    "text": "Second shot line mapped by overlap",
                    "confidence": None,
                },
            ],
        },
    }


def _all_shots(client: TestClient, run_id: str) -> list[dict]:
    shots: list[dict] = []
    for scene in client.get(f"/api/analysis-runs/{run_id}/scenes").json():
        shots += client.get(f"/api/scenes/{scene['id']}/shots").json()
    return sorted(shots, key=lambda item: item["index"])


def test_import_creates_imported_timeline_without_ffmpeg_detection(
    client: TestClient, test_mov: Path, monkeypatch
):
    # 测试目标包含自动下游调度；显式覆盖本机 .env（无 GPU 的 Windows 开发机
    # 常把它设为 false），不依赖开发者本地配置。
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "filmsens_auto_downstream", True)
    class ExplodingDetector:
        def __init__(self, *args, **kwargs):
            pass

        def detect_boundaries(self, *args, **kwargs):
            raise AssertionError("FilmSens 导入不应再次运行 FFmpeg 场景检测")

    monkeypatch.setattr(
        "app.presentation.api.timeline.FFmpegSceneDetector", ExplodingDetector
    )
    calls: list[str] = []

    def fake_person(run_id):
        from app.application.task_runner import set_stage
        from app.infrastructure.database.base import get_session_factory
        from app.infrastructure.database.repositories import SqlAlchemyAnalysisRunRepository

        session = get_session_factory()()
        try:
            repo = SqlAlchemyAnalysisRunRepository(session)
            run = repo.get(run_id)
            calls.append("person")
            set_stage(run, "person", "succeeded")
            repo.save(run)
            session.commit()
        finally:
            session.close()

    def fake_cinematic(run_id):
        from app.application.task_runner import set_stage
        from app.infrastructure.database.base import get_session_factory
        from app.infrastructure.database.repositories import SqlAlchemyAnalysisRunRepository

        session = get_session_factory()()
        try:
            repo = SqlAlchemyAnalysisRunRepository(session)
            run = repo.get(run_id)
            calls.append("cinematic")
            set_stage(run, "cinematic", "succeeded")
            repo.save(run)
            session.commit()
        finally:
            session.close()

    monkeypatch.setattr("app.presentation.api.entities._execute_person_analysis", fake_person)
    monkeypatch.setattr("app.presentation.api.cinematic._execute", fake_cinematic)
    payload = _valid_payload(test_mov)
    resp = client.post("/api/integrations/filmsens/imports", json=payload)
    assert resp.status_code == 202, resp.text
    imported = resp.json()
    assert imported["created"] is True
    assert imported["workflow_status"] in ("queued", "running", "succeeded")
    run_id = imported["analysis_run_id"]

    run = client.get(f"/api/analysis-runs/{run_id}").json()
    assert run["status"] == "succeeded", run.get("error_json")
    assert run["model_manifest"]["timeline_source"] == "filmsens_import"
    assert run["model_manifest"]["understanding_engine"] == "FilmMind"
    assert run["model_manifest"]["filmsens"]["export_id"] == payload["export_id"]
    assert calls == ["person", "cinematic"]
    assert run["config_json"]["stages"]["person"]["status"] == "succeeded"
    assert run["config_json"]["stages"]["cinematic"]["status"] == "succeeded"
    status_now = client.get(f"/api/integrations/filmsens/imports/{payload['export_id']}").json()
    assert status_now["workflow_status"] == "succeeded"
    frames = client.get(f"/api/analysis-runs/{run_id}/scenes").json()
    assert len(frames) == 4
    shots = _all_shots(client, run_id)
    assert [s["index"] for s in shots] == [0, 1, 2, 3]
    assert [s["start_us"] for s in shots] == [
        frame_to_us(n, 24, 1) for n in (0, 386, 772, 1158)
    ]
    assert [s["end_us"] for s in shots][-1] == frame_to_us(1544, 24, 1)
    assert all(s["representative_frame_id"] for s in shots)
    assert all(s["source_detector"] == "omnishotcut_v1.5" for s in shots)
    assert [s["source_key"] for s in shots] == [f"shot_{i:03d}" for i in range(1, 5)]

    tx = client.get(f"/api/analysis-runs/{run_id}/transcript").json()
    assert tx["status"] == "partial"
    assert tx["language"] == "en"
    assert [s["shot_index"] for s in tx["segments"]] == [0, 1]
    assert tx["segments"][1]["text"] == "Second shot line mapped by overlap"

    exported = client.get(f"/api/analysis-runs/{run_id}/export?format=json").json()
    assert exported["transcription"]["status"] == "partial"
    assert exported["understanding_engine"] == "FilmMind"
    assert exported["transcription"]["segments"][0]["text"] == "Hello from the first shot"
    markdown = client.get(f"/api/analysis-runs/{run_id}/export?format=markdown").text
    assert "对白转写（上游证据，非视觉观察）" in markdown
    assert "Second shot line mapped by overlap" in markdown

    # 同一 export 重发不新建项目/媒体/Run，也不再排后台任务。
    again = client.post("/api/integrations/filmsens/imports", json=payload)
    assert again.status_code == 202, again.text
    assert again.json()["created"] is False
    assert again.json()["analysis_run_id"] == run_id
    assert calls == ["person", "cinematic"]
    runs = client.get(f"/api/media/{imported['media_id']}/analysis-runs").json()
    assert len(runs) == 1

    # 相同 export_id 携带不同内容不能覆盖原导入。
    tampered = copy.deepcopy(payload)
    tampered["transcription"]["segments"][0]["text"] = "changed after export"
    conflict = client.post("/api/integrations/filmsens/imports", json=tampered)
    assert conflict.status_code == 422
    assert "export_id" in conflict.json()["detail"]


def test_import_rejects_bad_checksum_and_noncontiguous_timeline(
    client: TestClient, test_mov: Path
):
    bad_sha = _valid_payload(test_mov)
    bad_sha["media"]["sha256"] = "0" * 64
    resp = client.post("/api/integrations/filmsens/imports", json=bad_sha)
    assert resp.status_code == 422
    assert "SHA-256" in resp.json()["detail"]

    gap = _valid_payload(test_mov)
    gap["shots"][1]["start_frame"] += 1
    resp = client.post("/api/integrations/filmsens/imports", json=gap)
    assert resp.status_code == 422
    assert "contiguous" in str(resp.json())

    missing = _valid_payload(test_mov)
    missing["shots"].pop()
    resp = client.post("/api/integrations/filmsens/imports", json=missing)
    assert resp.status_code == 422
    assert "frame_count" in str(resp.json())

    bad_status = _valid_payload(test_mov)
    bad_status["transcription"]["status"] = "disabled"
    resp = client.post("/api/integrations/filmsens/imports", json=bad_status)
    assert resp.status_code == 422
    assert "cannot carry segments" in str(resp.json())


def test_transcript_endpoint_404_for_unknown_and_native_run(
    client: TestClient, test_mov: Path
):
    assert client.get(
        "/api/analysis-runs/00000000-0000-0000-0000-000000000000/transcript"
    ).status_code == 404
    project_id = client.post("/api/projects", json={"name": "native"}).json()["id"]
    media = client.post(
        f"/api/projects/{project_id}/media", json={"source_uri": str(test_mov)}
    ).json()
    client.post(f"/api/media/{media['id']}/probe")
    run = client.post(f"/api/media/{media['id']}/analysis-runs", json={}).json()
    resp = client.get(f"/api/analysis-runs/{run['id']}/transcript")
    assert resp.status_code == 404
    assert "尚无转写" in resp.json()["detail"]

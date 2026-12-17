"""FilmSens 独立组件交接构建器测试（标准库，无 GPU/模型依赖）。"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
HANDOFF_PATH = PROJECT_ROOT / "components" / "filmsens" / "app" / "ci_handoff.py"


def _load_handoff():
    spec = importlib.util.spec_from_file_location("filmsens_ci_handoff_under_test", HANDOFF_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fixture(tmp_path: Path) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    video = tmp_path / "sample.mov"
    video.write_bytes(b"not-a-real-video-but-content-addressed")
    project = tmp_path / "film_example"
    project.mkdir()
    info = {
        "name": "sample.mov",
        "size": video.stat().st_size,
        "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
        "duration": 2.0,
        "fps": 24,
        "width": 1280,
        "height": 720,
        "frame_count": 48,
        "audio_tracks": [{"codec": "pcm_s24le"}],
    }
    meta = {"project_id": "film_example", "video_path": str(video), "info": info}
    (project / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    shots = [
        {
            "shot_id": "shot_001",
            "timecode": {"start": 0.0, "end": 1.0, "start_frame": 0, "end_frame": 24, "fps": 24},
            "detector_source": "omnishotcut_v1.5",
            "detection_verification": {
                "raw_boundaries": [12, 24],
                "accepted_boundaries": [24],
            },
            "transcription": {
                "status": "estimated",
                "language": "en",
                "model": "small",
                "source": "whisper_small",
                "segments": [
                    {"start": 0.2, "end": 0.8, "text": " hello", "confidence": 0.9}
                ],
            },
        },
        {
            "shot_id": "shot_002",
            "timecode": {"start": 1.0, "end": 2.0, "start_frame": 24, "end_frame": 48, "fps": 24},
            "detector_source": "omnishotcut_v1.5",
            "detection_verification": {
                "raw_boundaries": [12, 24],
                "accepted_boundaries": [24],
            },
            "transcription": {
                "status": "estimated",
                "language": "en",
                "model": "small",
                "source": "whisper_small",
                "segments": [
                    {"start": 1.100001, "end": 1.6, "text": " world", "confidence": None}
                ],
            },
        },
    ]
    (project / "shots.json").write_text(json.dumps(shots), encoding="utf-8")
    return project


def test_build_handoff_contract(tmp_path: Path):
    mod = _load_handoff()
    project = _fixture(tmp_path)
    payload = mod.build_handoff(project, export_id="00000000-0000-0000-0000-000000000123")
    assert payload["contract_version"] == "filmsens-to-ci/1.0"
    assert payload["export_id"] == "00000000-0000-0000-0000-000000000123"
    assert payload["source"]["project_id"] == "film_example"
    media = payload["media"]
    assert (media["fps_num"], media["fps_den"], media["frame_count"]) == (24, 1, 48)
    assert media["duration_us"] == 2_000_000
    assert media["sha256"] == hashlib.sha256((tmp_path / "sample.mov").read_bytes()).hexdigest()
    assert [(s["start_frame"], s["end_frame"]) for s in payload["shots"]] == [
        (0, 24), (24, 48)
    ]
    assert not any(s["manual_edited"] for s in payload["shots"])
    assert payload["transcription"]["status"] == "estimated"
    assert [s["shot_index"] for s in payload["transcription"]["segments"]] == [0, 1]
    assert payload["transcription"]["segments"][0]["start_us"] == 200_000
    assert payload["transcription"]["segments"][1]["start_us"] == 1_100_001


def test_build_handoff_rejects_gap_and_counts_manual_edit(tmp_path: Path):
    mod = _load_handoff()
    project = _fixture(tmp_path)
    shots_path = project / "shots.json"
    shots = json.loads(shots_path.read_text(encoding="utf-8"))
    shots[1]["timecode"]["start_frame"] = 25
    shots[1]["timecode"]["start"] = 25 / 24
    shots_path.write_text(json.dumps(shots), encoding="utf-8")
    with pytest.raises(mod.HandoffError, match="不连续"):
        mod.build_handoff(project)

    project2 = _fixture(tmp_path / "second")
    shots_path = project2 / "shots.json"
    shots = json.loads(shots_path.read_text(encoding="utf-8"))
    shots[0]["timecode"]["end_frame"] = 23
    shots[1]["timecode"]["start_frame"] = 23
    shots_path.write_text(json.dumps(shots), encoding="utf-8")
    payload = mod.build_handoff(project2)
    assert all(s["manual_edited"] for s in payload["shots"])


def test_fractional_fps_round_trip_and_export_file(tmp_path: Path):
    mod = _load_handoff()
    project = _fixture(tmp_path)
    meta_path = project / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["info"]["fps"] = 23.976
    meta["info"]["frame_count"] = 48
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    shots_path = project / "shots.json"
    shots = json.loads(shots_path.read_text(encoding="utf-8"))
    shots[0]["timecode"].update({"start_frame": 0, "end_frame": 24})
    shots[1]["timecode"].update({"start_frame": 24, "end_frame": 48})
    shots_path.write_text(json.dumps(shots), encoding="utf-8")
    out = tmp_path / "exports" / "handoff.json"
    payload = mod.export_handoff_file(project, out)
    assert (payload["media"]["fps_num"], payload["media"]["fps_den"]) == (24000, 1001)
    assert json.loads(out.read_text(encoding="utf-8"))["export_id"] == payload["export_id"]


def test_send_and_status_use_contract_route_and_token(tmp_path: Path):
    mod = _load_handoff()
    project = _fixture(tmp_path)
    payload = mod.build_handoff(project)
    seen: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            seen.append({
                "method": "POST",
                "path": self.path,
                "token": self.headers.get("X-Filmsens-Token"),
                "body": json.loads(self.rfile.read(length).decode("utf-8")),
            })
            self._respond({"analysis_run_id": "run-1", "run_status": "queued"})

        def do_GET(self):
            seen.append({
                "method": "GET", "path": self.path,
                "token": self.headers.get("X-Filmsens-Token"),
            })
            self._respond({"analysis_run_id": "run-1", "run_status": "succeeded"})

        def _respond(self, body):
            raw = json.dumps(body).encode()
            self.send_response(202)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        result = mod.send_to_ci(payload, base + "/", token="secret")
        assert result["run_status"] == "queued"
        state = mod.get_ci_import(payload["export_id"], base, token="secret")
        assert state["run_status"] == "succeeded"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    assert seen[0]["path"] == "/api/integrations/filmsens/imports"
    assert seen[0]["token"] == "secret"
    assert seen[0]["body"] == payload
    assert seen[1]["path"] == f"/api/integrations/filmsens/imports/{payload['export_id']}"

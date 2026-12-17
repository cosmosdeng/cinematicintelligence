"""PRD §11.4 质量门槛补充用例：超短视频、日志贯穿、（坏编码已有
test_media_errors.test_probe_unusable_media 覆盖）。"""

import logging
import subprocess
import time
from pathlib import Path

from fastapi.testclient import TestClient


def _make_short_video(tmp_path: Path) -> Path:
    from app.config import get_settings

    out = tmp_path / "short.mp4"
    subprocess.run(
        [
            get_settings().ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=320x240:d=0.5",
            "-c:v", "libx264", "-preset", "veryfast", str(out),
        ],
        check=True, capture_output=True,
    )
    return out


def test_super_short_video_full_flow(client: TestClient, tmp_path: Path):
    """超短视频（0.5s）：导入/探测/Shot 分析应有明确行为而非崩溃。"""
    video = _make_short_video(tmp_path)
    project_id = client.post("/api/projects", json={"name": "short"}).json()["id"]
    media = client.post(
        f"/api/projects/{project_id}/media", json={"source_uri": str(video)}
    ).json()
    probed = client.post(f"/api/media/{media['id']}/probe")
    assert probed.status_code == 200
    assert probed.json()["duration_us"] is not None
    assert probed.json()["duration_us"] < 1_500_000

    run = client.post(f"/api/media/{media['id']}/analysis-runs", json={}).json()
    deadline = time.time() + 60
    while time.time() < deadline:
        r = client.get(f"/api/analysis-runs/{run['id']}").json()
        if r["status"] in ("succeeded", "failed", "cancelled"):
            break
        time.sleep(0.2)
    assert r["status"] == "succeeded", r.get("error_json")
    scenes = client.get(f"/api/analysis-runs/{run['id']}/scenes").json()
    assert len(scenes) >= 1  # 至少一个整段 Shot


def test_logging_run_id_context(client: TestClient, test_mov: Path, caplog):
    """结构化日志：logger 输出带 run_id 字段（contextvar 默认 '-'）。"""
    from app.logging_config import RunContextFilter
    from app.application.task_runner import run_id_var

    record_logger = logging.getLogger("cinematic.testlog")
    record_logger.addFilter(RunContextFilter())
    try:
        with caplog.at_level(logging.INFO):
            record_logger.info("hello without run")
            token = run_id_var.set("run-xyz")
            record_logger.info("hello with run")
            run_id_var.reset(token)
    finally:
        record_logger.removeFilter(record_logger.filters[0])

    msgs = [(r.message, getattr(r, "run_id", None)) for r in caplog.records
            if r.name == "cinematic.testlog"]
    assert msgs[0][1] == "-"
    assert msgs[1][1] == "run-xyz"

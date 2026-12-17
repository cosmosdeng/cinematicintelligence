"""FilmSens 网页运行日志后端环形缓冲与前端回归锚点（无需 GPU/数据库）。"""

from __future__ import annotations

import importlib.util
import logging
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_log_buffer():
    path = PROJECT_ROOT / "components" / "filmsens" / "app" / "log_buffer.py"
    spec = importlib.util.spec_from_file_location("filmsens_log_buffer_under_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ring_log_handler_orders_filters_bounds_and_handles_restart_cursor():
    mod = _load_log_buffer()
    ring = mod.RingLogHandler(max_records=3)
    logger = logging.getLogger("filmsens.tests.console")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(ring)
    try:
        for number in range(4):
            logger.info("line-%s", number)
        snapshot = ring.since(after=0, limit=300)
        assert snapshot["latest"] == 4
        assert [item["message"] for item in snapshot["logs"]] == ["line-1", "line-2", "line-3"]
        assert [item["seq"] for item in snapshot["logs"]] == [2, 3, 4]
        assert ring.since(after=3)["logs"][0]["message"] == "line-3"
        # Frontend cursor from an old server process must not hide the new ring.
        after_restart = ring.since(after=999)
        assert after_restart["latest"] == 4
        assert len(after_restart["logs"]) == 3
        try:
            raise RuntimeError("diagnostic detail")
        except RuntimeError:
            logger.exception("task failed")
        assert "RuntimeError: diagnostic detail" in ring.since(after=4)["logs"][0]["message"]
    finally:
        logger.removeHandler(ring)


def test_filmsens_page_has_console_and_zero_field_post_fix():
    html = (PROJECT_ROOT / "components" / "filmsens" / "frontend" / "index.html").read_text(
        encoding="utf-8"
    )
    assert 'id="consolePanel"' in html
    assert 'id="consoleBody"' in html
    assert "fetch('/logs?after='" in html or 'fetch("/logs?after="' in html
    # The regression: empty browser FormData was rejected by python-multipart.
    assert "if (!entries.length) return { method: 'POST' };" in html
    assert "python-multipart==0.0.20" in (
        PROJECT_ROOT / "components" / "filmsens" / "requirements.txt"
    ).read_text(encoding="utf-8")


def test_filmsens_parsing_is_separate_from_filmind_understanding():
    root = PROJECT_ROOT / "components" / "filmsens"
    page = (root / "frontend" / "index.html").read_text(encoding="utf-8")
    main = (root / "app" / "main.py").read_text(encoding="utf-8")
    parser = (root / "app" / "shot_parser.py").read_text(encoding="utf-8")
    # FilmSens parsing path must not invoke a semantic vision provider.
    assert "from app.shot_builder import build_shots_from_detection" not in main
    assert "build_parsed_shots" in main
    assert "analyze_shot_visual(" not in parser
    assert "semantic_status = \"delegated_to_filmind\"" in parser
    assert "parse_status" in parser
    # Send is a manual user action to FilmMind; legacy semantic controls are hidden.
    assert "发送给 FilmMind" in page
    assert "/send-to-filmind" in page
    assert 'id="analyzeBtn" disabled hidden' in page
    assert 'id="agentPanel"' not in page or '<aside class="panel" hidden>' in page


def test_filmsens_byte_ranges_enable_browser_video_seeking(tmp_path):
    import pytest

    spec = importlib.util.spec_from_file_location(
        "filmsens_media_stream_under_test",
        PROJECT_ROOT / "components" / "filmsens" / "app" / "media_stream.py",
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert module.parse_byte_range(None, 100) is None
    assert module.parse_byte_range("bytes=0-9", 100) == (0, 9)
    assert module.parse_byte_range("bytes=0-", 100) == (0, 99)
    assert module.parse_byte_range("bytes=90-", 100) == (90, 99)
    assert module.parse_byte_range("bytes=-10", 100) == (90, 99)
    assert module.parse_byte_range("bytes=50-200", 100) == (50, 99)
    assert module.parse_byte_range("bytes=0-9,20-29", 100) is None
    for invalid in ("bytes=100-", "bytes=20-10", "bytes=-0", "bytes=abc-def"):
        with pytest.raises(module.InvalidRange):
            module.parse_byte_range(invalid, 100)

    target = tmp_path / "media.bin"
    target.write_bytes(bytes(range(100)))
    assert b"".join(module.iter_file_range(target, 90, 99, chunk_size=3)) == bytes(range(90, 100))
    # Shot-card click now seeks; the server must advertise real byte ranges.
    page = (PROJECT_ROOT / "components" / "filmsens" / "frontend" / "index.html").read_text(
        encoding="utf-8"
    )
    assert "if (seekToStart) seek(tc.start);" in page
    assert "loadedmetadata" in page and "pendingSeekTime" in page

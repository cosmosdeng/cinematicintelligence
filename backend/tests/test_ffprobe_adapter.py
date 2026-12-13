from pathlib import Path

import pytest

from app.infrastructure.media.ffprobe_adapter import FFprobeAdapter, _parse_frame_rate


def test_parse_frame_rate_valid():
    assert _parse_frame_rate("24/1") == (24, 1)
    assert _parse_frame_rate("24000/1001") == (24000, 1001)


def test_parse_frame_rate_invalid():
    assert _parse_frame_rate(None) is None
    assert _parse_frame_rate("") is None
    assert _parse_frame_rate("0/0") is None
    assert _parse_frame_rate("25") is None
    assert _parse_frame_rate("a/b") is None


def test_probe_real_video(test_mov: Path):
    result = FFprobeAdapter().probe(test_mov)
    assert result.has_video is True
    assert result.has_audio is True
    assert result.width == 1920
    assert result.height == 1080
    assert result.video_codec == "h264"
    assert result.audio_codec == "pcm_s24le"
    assert (result.frame_rate_num, result.frame_rate_den) == (24, 1)
    assert result.duration_us == pytest.approx(64_333_333, abs=1000)
    assert "streams" in result.raw


def test_probe_missing_file(tmp_path: Path):
    with pytest.raises(ValueError):
        FFprobeAdapter().probe(tmp_path / "nope.mp4")


def test_probe_not_media(tmp_path: Path):
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"not a media file")
    with pytest.raises(ValueError):
        FFprobeAdapter().probe(junk)

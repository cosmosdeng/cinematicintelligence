"""Shared ffmpeg discovery and invocation.

The binary is resolved from configuration, environment variables, PATH or the
bundled Windows build (relative to the project root, not the current working
directory), so the service works on Linux and from any launch directory.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from app.config import CONFIG, ROOT
from app.errors import MediaError


def _search_directories() -> list[Path]:
    directories: list[Path] = []
    ffmpeg_cfg = CONFIG.get("ffmpeg", {})
    for key in ("binary", "probe_binary"):
        value = ffmpeg_cfg.get(key)
        if value:
            directories.append(Path(value).parent)
    env_binary = os.environ.get("FILMSENS_FFMPEG")
    if env_binary:
        directories.append(Path(env_binary).parent)
    for value in ffmpeg_cfg.get("extra_search_paths", []):
        directories.append(Path(value))
    directories.append(ROOT / "ffmpeg_bin" / "ffmpeg-master-latest-win64-gpl" / "bin")
    return [d for d in directories if d.is_dir()]


def resolve_binary(name: str) -> str:
    """Resolve an ffmpeg-family binary. Raises MediaError when unavailable."""
    ffmpeg_cfg = CONFIG.get("ffmpeg", {})
    configured = ffmpeg_cfg.get("binary" if name == "ffmpeg" else "probe_binary")
    env_binary = os.environ.get("FILMSENS_FFMPEG") if name == "ffmpeg" else os.environ.get("FILMSENS_FFPROBE")
    for candidate in (env_binary, configured):
        if candidate and Path(candidate).exists():
            return str(candidate)

    on_path = shutil.which(name)
    if on_path:
        return on_path

    suffix = ".exe" if os.name == "nt" else ""
    for directory in _search_directories():
        candidate = directory / f"{name}{suffix}"
        if candidate.exists():
            return str(candidate)

    raise MediaError(
        f"{name} not found. Install ffmpeg, set FILMSENS_{name.upper()}, "
        'or configure ffmpeg.binary in config.json.'
    )


def run_ffmpeg(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    command = [resolve_binary("ffmpeg"), "-hide_banner", "-loglevel", "error"] + [str(a) for a in args]
    try:
        proc = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
    except OSError as exc:
        raise MediaError(f"could not execute ffmpeg: {exc}") from exc
    if check and proc.returncode != 0:
        detail = (proc.stderr or "").strip()[-800:]
        raise MediaError(f"ffmpeg exited with code {proc.returncode}: {detail}")
    return proc


def run_ffprobe(args: list[str]) -> dict:
    command = [resolve_binary("ffprobe"), "-v", "error", "-of", "json"] + [str(a) for a in args]
    try:
        proc = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
    except OSError as exc:
        raise MediaError(f"could not execute ffprobe: {exc}") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or "").strip()[-800:]
        raise MediaError(f"ffprobe exited with code {proc.returncode}: {detail}")
    try:
        import json

        return json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise MediaError(f"ffprobe returned invalid JSON: {exc}") from exc


def extract_audio_segment(video_path: str, start: float, end: float, out_wav: Path) -> Path:
    if end <= start:
        raise MediaError(f"invalid audio segment: {start} -> {end}")
    run_ffmpeg(
        [
            "-y",
            "-i", video_path,
            "-ss", f"{start:.3f}",
            "-to", f"{end:.3f}",
            "-vn",
            "-ac", "1",
            "-ar", "16000",
            "-f", "wav",
            str(out_wav),
        ]
    )
    if not out_wav.exists() or out_wav.stat().st_size == 0:
        raise MediaError(f"ffmpeg produced no audio for {video_path} [{start}, {end}]")
    return out_wav

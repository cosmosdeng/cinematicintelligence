"""Pluggable shot detection: built-in frame differences or OmniShotCut v1.5."""

from __future__ import annotations

import json
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, List

from app.config import CONFIG, ROOT
from app.errors import DetectionError
from app.media_pipeline import (
    _frame_difference,
    _read_small_frame,
    _shot_record,
    detect_shots as detect_shots_frame_diff,
)


def _resolve(path: str | Path) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else ROOT / candidate


def detect_shots(video_path: str, config: Dict[str, Any] | None = None) -> List[Dict[str, Any]]:
    cfg = config or CONFIG
    settings = cfg.get("analysis", {}).get("shot_detection", {})
    provider = settings.get("provider", "frame_diff")
    if provider == "frame_diff":
        return detect_shots_frame_diff(video_path, cfg)
    if provider == "omnishotcut":
        return _detect_omnishotcut(video_path, cfg)
    raise DetectionError(f"unknown shot detector: {provider!r}")


def _frame_metadata(video_path: str) -> tuple[float, int]:
    import cv2

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap.release()
        raise DetectionError(f"cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    if not fps or fps <= 0 or total <= 0:
        raise DetectionError(f"invalid video metadata: fps={fps}, frames={total}")
    return fps, total


def _verify_boundaries(
    video_path: str, boundaries: List[int], config: Dict[str, Any], fps: float
) -> List[int]:
    """Drop subtitle-only cuts: small frame diff on an already bright frame."""
    settings = config.get("analysis", {}).get("omnishotcut", {})
    if not settings.get("verify", True):
        return boundaries
    diff_threshold = float(settings.get("verify_diff_threshold", 0.05))
    black_threshold = float(settings.get("verify_black_threshold", 5.0))
    width = int(
        config.get("analysis", {}).get("shot_detection", {}).get("analysis_width", 160)
    )

    import cv2

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap.release()
        return boundaries
    accepted = []
    for frame in boundaries:
        before = _read_small_frame(cap, frame - 1, width)
        after = _read_small_frame(cap, frame, width)
        if before is None or after is None:
            accepted.append(frame)
            continue
        difference = _frame_difference(before, after)
        brightness = float(cv2.mean(before)[0])
        if settings.get("merge_black_lead_in", True) and brightness <= black_threshold:
            continue
        if difference >= diff_threshold:
            accepted.append(frame)
    cap.release()
    return accepted


def _detect_omnishotcut(video_path: str, config: Dict[str, Any]) -> List[Dict[str, Any]]:
    settings = config.get("analysis", {}).get("omnishotcut", {})
    uv = _resolve(settings.get("uv_path", ".tools/uv/uv.exe"))
    if not uv.is_file():
        # Linux/容器里通常由 PATH 提供 uv；config.example.json 使用 "uv"。
        found_uv = shutil.which(str(settings.get("uv_path", "uv")))
        if found_uv:
            uv = Path(found_uv).resolve()
    script = _resolve(settings.get("script_path", "tools/omnishotcut_infer.py"))
    checkpoint = _resolve(
        settings.get("checkpoint", "models/OmniShotCut_v1.5/OmniShotCut_ckpt.pth")
    )
    for label, path in (("uv", uv), ("script", script), ("checkpoint", checkpoint)):
        if not path.is_file():
            raise DetectionError(f"OmniShotCut {label} not found: {path}")

    output_dir = _resolve(settings.get("output_dir", "results"))
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"omnishotcut_{uuid.uuid4().hex[:8]}.json"
    command = (
        [str(uv)]
        + list(settings.get("uv_args", []))
        + [
            "python", str(script),
            str(Path(video_path).resolve()),
            str(checkpoint),
            str(output),
            str(settings.get("mode", "clean_shot")),
            str(settings.get("overlap", 10)),
        ]
    )
    try:
        completed = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=float(settings.get("timeout_seconds", 900)),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DetectionError(f"OmniShotCut inference failed: {exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or "").strip()[-1500:]
        raise DetectionError(f"OmniShotCut exited with {completed.returncode}: {detail}")
    if not output.is_file():
        raise DetectionError("OmniShotCut produced no result file")

    result = json.loads(output.read_text(encoding="utf-8"))
    ranges = result.get("ranges") or []
    fps, total = _frame_metadata(video_path)
    raw_boundaries = sorted(
        {
            int(boundary)
            for shot_range in ranges
            for boundary in shot_range
            if 0 < int(boundary) < total
        }
    )
    boundaries = _verify_boundaries(video_path, raw_boundaries, config, fps)

    min_frames = max(
        1,
        int(
            float(
                config.get("analysis", {}).get("shot_detection", {}).get("min_shot_seconds", 0.5)
            )
            * fps
        ),
    )
    valid = [0]
    for boundary in boundaries:
        if boundary >= valid[-1] + min_frames and boundary < total - 1:
            valid.append(boundary)
    if len(valid) > 1 and total - valid[-1] < min_frames:
        valid.pop()
    valid.append(total)

    shots = []
    for number, (start, end) in enumerate(zip(valid, valid[1:]), start=1):
        record = _shot_record(number, start, end, fps)
        record["source"] = "omnishotcut_v1.5"
        record["verification"] = {
            "enabled": bool(settings.get("verify", True)),
            "raw_boundaries": raw_boundaries,
            "accepted_boundaries": boundaries,
        }
        shots.append(record)
    if not shots:
        raise DetectionError("OmniShotCut returned no usable shot ranges")
    return shots

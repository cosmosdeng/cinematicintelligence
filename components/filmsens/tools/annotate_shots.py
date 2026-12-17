"""Manually annotate shot boundaries by stepping through a video frame by frame.

Keys:
    Left / Right   previous / next frame
    Up / Down      jump 1 second forward / backward
    Space          play / pause
    s              toggle a cut at the current frame
    a / n          jump to previous / next marked cut
    d              undo the most recently added cut
    h              toggle the on-screen help
    q / Esc        quit (annotations are auto-saved on every change)

The output JSON is directly usable as --gt for tools/evaluate_shot_detection.py:

    {"video": "...", "fps": 24.0, "boundaries": [355, 458, ...]}

Usage:
    python tools/annotate_shots.py --video test.mov --output annotations/test.mov.json
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
WINDOW = "FilmSens shot annotation"
HELP_LINES = [
    "LEFT/RIGHT: -/+1 frame   UP/DOWN: -/+1 second   SPACE: play/pause",
    "s: toggle cut here   a/n: prev/next cut   d: undo last added cut",
    "h: help   q/Esc: quit (auto-saved on every change)",
]


def normalize_key(code: int) -> int:
    """Map OpenCV key codes, including Windows extended arrow keys, to small ints."""
    if code < 0:
        return -1
    windows_arrows = {2424832: 81, 2490368: 82, 2555904: 83, 2621440: 84}
    if code in windows_arrows:
        return windows_arrows[code]
    low = code & 0xFF
    return low if low in (81, 82, 83, 84) else low


def timecode(frame: int, fps: float) -> str:
    """Non-drop-frame HH:MM:SS:FF for a zero-based frame index."""
    seconds = frame / fps
    whole = int(seconds)
    frames = int(round((seconds - whole) * fps))
    if frames >= round(fps):
        frames -= round(fps)
        whole += 1
    return f"{whole // 3600:02d}:{whole % 3600 // 60:02d}:{whole % 60:02d}:{frames:02d}"


def load_boundaries(path: Path) -> list[int]:
    """Resume an existing annotation file; missing files start from zero cuts."""
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    values = data.get("boundaries", []) if isinstance(data, dict) else data
    return sorted({int(value) for value in values if int(value) > 0})


def save_boundaries(path: Path, video: str, fps: float, boundaries: list[int]) -> None:
    """Atomically write a JSON compatible with evaluate_shot_detection.py."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    payload = {
        "video": video,
        "fps": fps,
        "boundaries": sorted(set(boundaries)),
    }
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def read_frame(capture: cv2.VideoCapture, index: int):
    capture.set(cv2.CAP_PROP_POS_FRAMES, index)
    success, frame = capture.read()
    return frame if success else None


def draw_overlay(
    image,
    frame_index: int,
    total_frames: int,
    fps: float,
    boundaries: list[int],
    playing: bool,
    show_help: bool,
    last_key: int = -1,
):
    canvas = image.copy()
    height, width = canvas.shape[:2]
    shade = canvas.copy()
    cv2.rectangle(shade, (0, 0), (width, 52), (0, 0, 0), -1)
    bottom = 70 if show_help else 44
    cv2.rectangle(shade, (0, height - bottom), (width, height), (0, 0, 0), -1)
    cv2.addWeighted(shade, 0.62, canvas, 0.38, 0, canvas)

    status = "PLAY" if playing else "PAUSE"
    cv2.putText(
        canvas,
        f"Frame {frame_index}/{total_frames - 1}   TC {timecode(frame_index, fps)}   {status}   key={last_key}",
        (12, 24),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (120, 255, 120),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        f"Cuts: {len(boundaries)}   last: {boundaries[-5:]}",
        (12, height - bottom + 18),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (255, 235, 150),
        1,
        cv2.LINE_AA,
    )

    x_start, x_end = 12, width - 12
    y = height - 12
    cv2.line(canvas, (x_start, y), (x_end, y), (90, 90, 90), 2)
    for boundary in boundaries:
        x = int(x_start + (x_end - x_start) * boundary / max(1, total_frames - 1))
        cv2.circle(canvas, (x, y), 4, (0, 0, 255), -1)
    current_x = int(x_start + (x_end - x_start) * frame_index / max(1, total_frames - 1))
    cv2.circle(canvas, (current_x, y), 5, (255, 255, 0), -1)

    if show_help:
        for offset, text in enumerate(HELP_LINES):
            cv2.putText(
                canvas,
                text,
                (12, height - bottom + 36 + offset * 16),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.42,
                (210, 210, 210),
                1,
                cv2.LINE_AA,
            )
    return canvas


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path, help="video path (relative paths resolve against the project root)")
    parser.add_argument("--output", required=True, type=Path, help="annotation JSON path; existing cuts are loaded for resuming")
    parser.add_argument("--fps", type=float, help="override video frame rate")
    parser.add_argument("--max-width", type=int, default=1280, help="display width limit (default: 1280)")
    args = parser.parse_args()

    video = args.video if args.video.is_absolute() else ROOT / args.video
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if not video.is_file():
        raise SystemExit(f"video not found: {video}")

    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise SystemExit(f"cannot open video: {video}")
    total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = args.fps or capture.get(cv2.CAP_PROP_FPS) or 24.0
    if total_frames <= 0:
        capture.release()
        raise SystemExit(f"invalid frame count: {total_frames}")

    boundaries = load_boundaries(output)
    added_stack: list[int] = []
    frame_index = 0
    playing = False
    show_help = True
    last_key = -1
    delay = max(1, int(round(1000 / fps)))

    print(f"Video: {video}")
    print(f"Frames: {total_frames}  fps: {fps}  existing cuts: {len(boundaries)}")
    print(f"Output: {output}  (auto-saved on every change)")

    try:
        while True:
            frame = read_frame(capture, frame_index)
            if frame is None:
                playing = False
                frame_index = max(0, frame_index - 1)
                frame = read_frame(capture, frame_index)
                if frame is None:
                    break

            if frame.shape[1] > args.max_width:
                ratio = args.max_width / frame.shape[1]
                frame = cv2.resize(frame, (args.max_width, int(frame.shape[0] * ratio)))
            display = draw_overlay(
                frame, frame_index, total_frames, fps, boundaries, playing, show_help, last_key
            )
            cv2.imshow(WINDOW, display)

            raw_key = cv2.waitKeyEx(delay if playing else 0)
            key = normalize_key(raw_key)
            if raw_key >= 0:
                last_key = raw_key
            if key in (ord("q"), 27):
                break
            if key == ord("h"):
                show_help = not show_help
            elif key == 81:  # left
                playing = False
                frame_index = max(0, frame_index - 1)
            elif key == 83:  # right
                playing = False
                frame_index = min(total_frames - 1, frame_index + 1)
            elif key == 82:  # up
                playing = False
                frame_index = min(total_frames - 1, frame_index + int(round(fps)))
            elif key == 84:  # down
                playing = False
                frame_index = max(0, frame_index - int(round(fps)))
            elif key == 32:  # space
                playing = not playing
            elif key == ord("s"):
                if frame_index in boundaries:
                    boundaries.remove(frame_index)
                    added_stack = [item for item in added_stack if item != frame_index]
                elif 0 < frame_index < total_frames - 1:
                    boundaries.append(frame_index)
                    added_stack.append(frame_index)
                save_boundaries(output, str(video.resolve()), fps, boundaries)
            elif key == ord("d"):
                if added_stack:
                    removed = added_stack.pop()
                    if removed in boundaries:
                        boundaries.remove(removed)
                    save_boundaries(output, str(video.resolve()), fps, boundaries)
            elif key == ord("a"):
                earlier = [cut for cut in boundaries if cut < frame_index]
                if earlier:
                    frame_index = max(earlier)
                    playing = False
            elif key == ord("n"):
                later = [cut for cut in boundaries if cut > frame_index]
                if later:
                    frame_index = min(later)
                    playing = False
            elif playing:
                frame_index += 1
                if frame_index >= total_frames:
                    frame_index = total_frames - 1
                    playing = False
    finally:
        capture.release()
        cv2.destroyAllWindows()

    save_boundaries(output, str(video.resolve()), fps, boundaries)
    print(f"Saved {len(boundaries)} cuts to {output}")
    print(f"Boundaries: {sorted(boundaries)}")


if __name__ == "__main__":
    main()

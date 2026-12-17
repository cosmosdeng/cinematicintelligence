"""Evaluate shot-boundary detection against ground truth or another detector.

Ground-truth JSON accepts any of these keys (internal cut frames only, excluding
frame 0 and the final frame):

    {"fps": 24, "boundaries": [355, 458, ...]}
    {"fps": 24, "cuts_seconds": [14.792, 19.083, ...]}
    {"fps": 24, "cuts_timecode": ["00:00:14:19", "00:00:19:01", ...]}

A prediction may also be a shots.json file (list of Shot records) or an
OmniShotCut results file with a "ranges" key; both are converted to internal
cut frames. Frame 0 and the last frame are always ignored as boundaries.

Usage:
    python tools/evaluate_shot_detection.py --gt annotations.json --pred projects/film_x/shots.json
    python tools/evaluate_shot_detection.py --gt results/omnishotcut_a.json --pred projects/film_x/shots.json --agreement
    python tools/evaluate_shot_detection.py --gt a.json --pred b.json --tolerance 2 --json-out report.json
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def _timecode_to_frames(value: str, fps: float) -> int:
    parts = str(value).strip().split(":")
    if len(parts) != 4:
        raise ValueError(f"invalid HH:MM:SS:FF timecode: {value!r}")
    hours, minutes, seconds, frames = (int(part) for part in parts)
    return round((hours * 3600 + minutes * 60 + seconds) * fps + frames)


def load_boundaries(path: Path, fps: float | None = None) -> tuple[list[int], float | None]:
    """Load internal cut frames from GT, shots.json, or OmniShotCut results."""
    data = json.loads(path.read_text(encoding="utf-8"))
    values: Any = None

    if isinstance(data, list):
        values = [shot.get("timecode", {}).get("start_frame") for shot in data]
        if fps is None and data and isinstance(data[0], dict):
            fps = data[0].get("timecode", {}).get("fps")
    elif isinstance(data, dict):
        fps = data.get("fps", fps)
        if "boundaries" in data:
            values = data["boundaries"]
        elif "cuts_seconds" in data:
            if not fps:
                raise ValueError(f"{path}: cuts_seconds requires fps")
            values = [round(float(seconds) * float(fps)) for seconds in data["cuts_seconds"]]
        elif "cuts_timecode" in data:
            if not fps:
                raise ValueError(f"{path}: cuts_timecode requires fps")
            values = [_timecode_to_frames(tc, float(fps)) for tc in data["cuts_timecode"]]
        elif "ranges" in data:
            values = [shot_range[0] for shot_range in data["ranges"][1:]]
        elif "shots" in data and isinstance(data["shots"], list):
            values = [shot.get("timecode", {}).get("start_frame") for shot in data["shots"][1:]]
    else:
        raise ValueError(f"{path}: unsupported JSON structure")

    if values is None:
        raise ValueError(f"{path}: no boundaries found (expected boundaries/cuts_seconds/cuts_timecode/ranges/shots)")
    if any(value is None for value in values):
        raise ValueError(f"{path}: missing start_frame in one or more shots")

    frames = sorted({int(round(float(value))) for value in values if int(round(float(value))) > 0})
    return frames, fps


def evaluate(
    reference: list[int], prediction: list[int], tolerance: int
) -> dict[str, Any]:
    """Match boundaries one-to-one within tolerance and compute metrics."""
    pairs = sorted(
        (
            (abs(ref - pred), ref_index, pred_index)
            for ref_index, ref in enumerate(reference)
            for pred_index, pred in enumerate(prediction)
            if abs(ref - pred) <= tolerance
        )
    )
    used_ref: set[int] = set()
    used_pred: set[int] = set()
    matched: list[dict[str, int]] = []
    for distance, ref_index, pred_index in pairs:
        if ref_index in used_ref or pred_index in used_pred:
            continue
        used_ref.add(ref_index)
        used_pred.add(pred_index)
        matched.append(
            {
                "reference_frame": reference[ref_index],
                "prediction_frame": prediction[pred_index],
                "error_frames": distance,
            }
        )

    matched.sort(key=lambda item: item["reference_frame"])
    true_positive = len(matched)
    false_positive = len(prediction) - true_positive
    false_negative = len(reference) - true_positive
    precision = true_positive / (true_positive + false_positive) if prediction else 0.0
    recall = true_positive / (true_positive + false_negative) if reference else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    errors = [item["error_frames"] for item in matched]

    return {
        "metrics": {
            "reference_boundaries": len(reference),
            "prediction_boundaries": len(prediction),
            "reference_shots": len(reference) + 1,
            "prediction_shots": len(prediction) + 1,
            "true_positive": true_positive,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "matched_mean_error_frames": round(statistics.fmean(errors), 3) if errors else None,
            "matched_median_error_frames": statistics.median(errors) if errors else None,
            "matched_max_error_frames": max(errors) if errors else None,
        },
        "details": {
            "matched": matched,
            "false_positive_frames": [pred for index, pred in enumerate(prediction) if index not in used_pred],
            "false_negative_frames": [ref for index, ref in enumerate(reference) if index not in used_ref],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gt", required=True, type=Path, help="ground-truth annotation (or reference detector with --agreement)")
    parser.add_argument("--pred", required=True, type=Path, help="predicted shots.json or OmniShotCut results JSON")
    parser.add_argument("--tolerance", type=int, default=2, help="matching tolerance in frames (default: 2)")
    parser.add_argument("--agreement", action="store_true", help="compare two detectors; report agreement, not accuracy")
    parser.add_argument("--json-out", type=Path, help="optional path for the full JSON report")
    args = parser.parse_args()

    if args.tolerance < 0:
        parser.error("--tolerance must be >= 0")

    reference, ref_fps = load_boundaries(args.gt)
    prediction, pred_fps = load_boundaries(args.pred, ref_fps)
    result = evaluate(reference, prediction, args.tolerance)
    title = "Detector agreement (not accuracy)" if args.agreement else "Detection accuracy vs ground truth"
    result = {
        "mode": "agreement" if args.agreement else "accuracy",
        "title": title,
        "reference": {"path": str(args.gt.resolve()), "fps": ref_fps},
        "prediction": {"path": str(args.pred.resolve()), "fps": pred_fps or ref_fps},
        "tolerance_frames": args.tolerance,
        **result,
    }

    metrics = result["metrics"]
    print(title)
    print(f"  reference: {metrics['reference_boundaries']} cuts / {metrics['reference_shots']} shots")
    print(f"  prediction: {metrics['prediction_boundaries']} cuts / {metrics['prediction_shots']} shots")
    print(f"  matched: {metrics['true_positive']}  FP: {metrics['false_positive']}  FN: {metrics['false_negative']}")
    print(f"  precision={metrics['precision']}  recall={metrics['recall']}  f1={metrics['f1']}")
    print(f"  boundary error: mean={metrics['matched_mean_error_frames']}  max={metrics['matched_max_error_frames']} frames")
    if result["details"]["false_positive_frames"]:
        print(f"  FP frames: {result['details']['false_positive_frames']}")
    if result["details"]["false_negative_frames"]:
        print(f"  FN frames: {result['details']['false_negative_frames']}")

    if args.json_out:
        target = args.json_out if args.json_out.is_absolute() else ROOT / args.json_out
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  report: {target}")


if __name__ == "__main__":
    main()

"""镜头边界评估（PRD Phase 2 交付物）：检测边界 vs 人工标注，计算 P/R/F1。

用法（D-03：用 .venv/bin/python）：
    .venv/bin/python scripts/evaluate_shot_boundaries.py \
        --media tests/fixtures/media/test.mov \
        --annotations tests/annotations/test_mov_shots.json \
        --thresholds 0.2 0.25 0.3 0.35

匹配规则：检测点与标注点在容差（默认 ±0.5s）内按距离贪心一一配对。
"""

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.infrastructure.media.scene_detection import FFmpegSceneDetector  # noqa: E402


def match_boundaries(
    detected_us: list[int], manual_us: list[int], tolerance_us: int
) -> tuple[int, list[tuple[int, int]], list[int], list[int]]:
    """返回 (TP, 配对, 未配对检测点, 未配对标注点)。贪心按距离从小到大配对。"""
    candidates = [
        (abs(d - m), di, mi)
        for di, d in enumerate(detected_us)
        for mi, m in enumerate(manual_us)
        if abs(d - m) <= tolerance_us
    ]
    candidates.sort()
    used_d: set[int] = set()
    used_m: set[int] = set()
    pairs: list[tuple[int, int]] = []
    for _, di, mi in candidates:
        if di in used_d or mi in used_m:
            continue
        used_d.add(di)
        used_m.add(mi)
        pairs.append((detected_us[di], manual_us[mi]))
    fp = [d for i, d in enumerate(detected_us) if i not in used_d]
    fn = [m for i, m in enumerate(manual_us) if i not in used_m]
    return len(pairs), pairs, fp, fn


def evaluate(
    detected_us: list[int], manual_us: list[int], tolerance_us: int
) -> dict:
    tp, pairs, fp, fn = match_boundaries(detected_us, manual_us, tolerance_us)
    precision = tp / (tp + len(fp)) if tp + len(fp) else 0.0
    recall = tp / (tp + len(fn)) if tp + len(fn) else 0.0
    f1 = (
        2 * precision * recall / (precision + recall) if precision + recall else 0.0
    )
    return {
        "tp": tp,
        "fp": len(fp),
        "fn": len(fn),
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "pairs_us": pairs,
        "false_positive_us": fp,
        "false_negative_us": fn,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media", default="tests/fixtures/media/test.mov")
    parser.add_argument("--annotations", default="tests/annotations/test_mov_shots.json")
    parser.add_argument("--thresholds", type=float, nargs="+", default=[0.3])
    parser.add_argument("--tolerance-sec", type=float, default=0.5)
    parser.add_argument("--report", help="输出 markdown 报告路径（可选）")
    args = parser.parse_args()

    media = PROJECT_ROOT / args.media
    annotation_path = PROJECT_ROOT / args.annotations
    manual_us = json.loads(annotation_path.read_text(encoding="utf-8"))["boundaries_us"]
    tolerance_us = int(args.tolerance_sec * 1_000_000)

    detector = FFmpegSceneDetector()
    print(f"媒体: {media}")
    print(f"标注: {annotation_path}（{len(manual_us)} 个边界）")
    print(f"容差: ±{args.tolerance_sec}s\n")

    report_lines = [
        "# 镜头边界评估报告（CI-EVAL-001）",
        "",
        f"- 媒体：`{args.media}`（64s 1080p24）",
        f"- 标注：`{args.annotations}`（{len(manual_us)} 个人工边界）",
        f"- 匹配容差：±{args.tolerance_sec}s，贪心一一配对",
        f"- 检测器：FFmpeg scene filter（`select='gt(scene,T)'`）",
        "",
        "| threshold | TP | FP | FN | Precision | Recall | F1 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]

    results = []
    for th in args.thresholds:
        boundaries = detector.detect_boundaries(media, threshold=th)
        detected_us = [b.timestamp_us for b in boundaries]
        r = evaluate(detected_us, manual_us, tolerance_us)
        results.append((th, r))
        print(
            f"threshold={th:.2f}  TP={r['tp']} FP={r['fp']} FN={r['fn']}  "
            f"P={r['precision']:.3f} R={r['recall']:.3f} F1={r['f1']:.3f}"
        )
        report_lines.append(
            f"| {th:.2f} | {r['tp']} | {r['fp']} | {r['fn']} | "
            f"{r['precision']:.3f} | {r['recall']:.3f} | {r['f1']:.3f} |"
        )

    th, best = max(results, key=lambda x: x[1]["f1"])
    print(f"\n最佳 F1: threshold={th:.2f}")
    if best["false_positive_us"]:
        print("  误报:", [f"{u/1e6:.3f}s" for u in best["false_positive_us"]])
    if best["false_negative_us"]:
        print("  漏报:", [f"{u/1e6:.3f}s" for u in best["false_negative_us"]])

    report_lines += [
        "",
        f"最佳阈值：{th:.2f}（F1={best['f1']:.3f}）",
        "",
    ]
    if best["false_positive_us"]:
        report_lines.append(
            "误报（False Positive）："
            + ", ".join(f"{u/1e6:.3f}s" for u in best["false_positive_us"])
        )
    if best["false_negative_us"]:
        report_lines.append(
            "漏报（False Negative）："
            + ", ".join(f"{u/1e6:.3f}s" for u in best["false_negative_us"])
        )

    if args.report:
        report_path = PROJECT_ROOT / args.report
        report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
        print(f"\n报告已写入: {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

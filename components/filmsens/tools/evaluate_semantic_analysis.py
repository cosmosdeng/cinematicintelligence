"""Evaluate semantic analysis fields against a human annotation template.

Metrics:
    categorical fields : accuracy, sklearn-free macro average
    tension (0-5)      : mean absolute error
    emotion categories : micro precision/recall/F1 over multilabel sets
    free text          : character-bigram Jaccard (lexical overlap baseline,
                         NOT semantic equivalence)
    characters         : shot-set matching via greedy Jaccard alignment
    causality          : exact triple (from_shot, to_shot, relation) F1

Fields left empty/null in the annotation are skipped, so partial annotation is
supported. Use --report for the full JSON output.

Usage:
    python tools/evaluate_semantic_analysis.py \
        --annotation annotations/film_3aa07316.semantic.json \
        --project film_3aa07316 \
        --report results/semantic_eval.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parent.parent

CATEGORICAL_PATHS = (
    "shot_size",
    "camera_angle",
    "camera_motion",
    "depth_of_field",
    "composition.subject_position",
    "composition.visual_balance",
    "lighting.quality",
    "lighting.direction",
    "lighting.contrast",
    "color.dominant_tone",
    "motion.subject_motion",
    "motion.camera_motion_intensity",
    "motion.background_motion",
)
TEXT_PATHS = ("description", "focus", "color.warm_cool_relation")


def get_path(data: dict[str, Any], dotted: str) -> Any:
    current: Any = data
    for part in dotted.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip()) or value == []


def bigrams(text: str) -> set[str]:
    compact = "".join(str(text).split())
    if len(compact) < 2:
        return {compact} if compact else set()
    return {compact[index : index + 2] for index in range(len(compact) - 1)}


def jaccard(left: set[Any], right: set[Any]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def safe_ratio(numerator: float, denominator: float) -> float:
    return round(numerator / denominator, 4) if denominator else 0.0


def evaluate_categorical(
    predictions: dict[str, dict[str, Any]], annotations: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    per_field: dict[str, dict[str, float | int]] = {}
    for field in CATEGORICAL_PATHS:
        correct = 0
        compared = 0
        mismatches: list[dict[str, Any]] = []
        for shot_id, gold in annotations.items():
            expected = get_path(gold, f"visual.{field}")
            if is_blank(expected):
                continue
            actual = get_path(predictions.get(shot_id, {}), f"visual.{field}")
            compared += 1
            if actual == expected:
                correct += 1
            else:
                mismatches.append({"shot_id": shot_id, "expected": expected, "actual": actual})
        per_field[field] = {
            "accuracy": safe_ratio(correct, compared),
            "compared": compared,
            "correct": correct,
            "mismatches": mismatches,
        }
    accuracies = [item["accuracy"] for item in per_field.values() if item["compared"]]
    return {
        "macro_accuracy": round(sum(accuracies) / len(accuracies), 4) if accuracies else None,
        "fields": per_field,
    }


def evaluate_text(
    predictions: dict[str, dict[str, Any]], annotations: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for field in TEXT_PATHS:
        scores: list[float] = []
        for shot_id, gold in annotations.items():
            expected = get_path(gold, f"visual.{field}")
            if is_blank(expected):
                continue
            actual = get_path(predictions.get(shot_id, {}), f"visual.{field}") or ""
            scores.append(jaccard(bigrams(expected), bigrams(actual)))
        result[field] = {
            "mean_bigram_jaccard": round(sum(scores) / len(scores), 4) if scores else None,
            "compared": len(scores),
        }
    return result


def evaluate_emotion(
    predictions: dict[str, dict[str, Any]], annotations: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    true_positive = false_positive = false_negative = 0
    compared = 0
    tension_errors: list[float] = []
    for shot_id, gold in annotations.items():
        expected = get_path(gold, "narrative.emotional_state.category") or []
        actual = get_path(predictions.get(shot_id, {}), "narrative.emotional_state.category") or []
        if expected:
            compared += 1
            expected_set = set(expected)
            actual_set = set(actual)
            true_positive += len(expected_set & actual_set)
            false_positive += len(actual_set - expected_set)
            false_negative += len(expected_set - actual_set)
        expected_tension = get_path(gold, "narrative.emotional_state.tension")
        actual_tension = get_path(predictions.get(shot_id, {}), "narrative.emotional_state.tension")
        if expected_tension is not None and actual_tension is not None:
            tension_errors.append(abs(float(expected_tension) - float(actual_tension)))
    if compared == 0:
        precision = recall = f1 = None
    else:
        precision = safe_ratio(true_positive, true_positive + false_positive)
        recall = safe_ratio(true_positive, true_positive + false_negative)
        f1 = safe_ratio(2 * precision * recall, precision + recall)
    return {
        "category_compared": compared,
        "micro_precision": precision,
        "micro_recall": recall,
        "micro_f1": f1,
        "tension_mae": round(sum(tension_errors) / len(tension_errors), 4) if tension_errors else None,
        "tension_compared": len(tension_errors),
    }


def evaluate_characters(
    predictions: list[dict[str, Any]], annotations: list[dict[str, Any]]
) -> dict[str, Any]:
    if not annotations:
        return {"status": "skipped", "reason": "no characters annotated"}
    predicted_sets = [set(item.get("shot_ids") or []) for item in predictions]
    used: set[int] = set()
    matches: list[dict[str, Any]] = []
    for gold in annotations:
        gold_set = set(gold.get("shot_ids") or [])
        candidates = [
            (jaccard(gold_set, predicted_sets[index]), index)
            for index in range(len(predicted_sets))
            if index not in used
        ]
        if not candidates:
            continue
        score, index = max(candidates, key=lambda item: item[0])
        if score <= 0:
            continue
        used.add(index)
        matches.append(
            {
                "annotated_name": gold.get("name"),
                "predicted_name": predictions[index].get("name"),
                "jaccard": round(score, 4),
                "annotated_shots": sorted(gold_set),
                "predicted_shots": sorted(predicted_sets[index]),
            }
        )
    matched_gold = sum(1 for match in matches if match["jaccard"] > 0)
    return {
        "annotated_characters": len(annotations),
        "predicted_characters": len(predictions),
        "aligned": len(matches),
        "matches": matches,
        "note": "alignment is by shot-set overlap, not by name; inspect matches manually",
    }


def evaluate_causality(
    predictions: list[dict[str, Any]], annotations: list[dict[str, Any]]
) -> dict[str, Any]:
    if not annotations:
        return {"status": "skipped", "reason": "no causality annotated"}

    def triples(items: Iterable[dict[str, Any]]) -> set[tuple[str, str, str]]:
        return {
            (
                str(item.get("from_shot_id")),
                str(item.get("to_shot_id")),
                str(item.get("relation")),
            )
            for item in items
        }

    gold = triples(annotations)
    predicted = triples(predictions)
    true_positive = len(gold & predicted)
    precision = safe_ratio(true_positive, len(predicted))
    recall = safe_ratio(true_positive, len(gold))
    f1 = safe_ratio(2 * precision * recall, precision + recall)

    def pairs(items: set[tuple[str, str, str]]) -> set[tuple[str, str]]:
        return {(source, target) for source, target, _ in items}

    gold_pairs = pairs(gold)
    predicted_pairs = pairs(predicted)
    pair_tp = len(gold_pairs & predicted_pairs)
    pair_precision = safe_ratio(pair_tp, len(predicted_pairs))
    pair_recall = safe_ratio(pair_tp, len(gold_pairs))
    return {
        "annotated_relations": len(gold),
        "predicted_relations": len(predicted),
        "true_positive": true_positive,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "pair_level_precision": pair_precision,
        "pair_level_recall": pair_recall,
        "pair_level_f1": safe_ratio(2 * pair_precision * pair_recall, pair_precision + pair_recall),
        "note": "pair_level_* ignores the relation label; use it when label vocabularies differ",
        "missing": sorted(gold - predicted),
        "false_positive": sorted(predicted - gold),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotation", required=True, type=Path, help="human annotation JSON")
    parser.add_argument("--project", required=True, help="project id under projects/")
    parser.add_argument("--report", type=Path, help="optional full JSON report path")
    args = parser.parse_args()

    annotation_path = args.annotation if args.annotation.is_absolute() else ROOT / args.annotation
    project_dir = ROOT / "projects" / args.project
    annotation = json.loads(annotation_path.read_text(encoding="utf-8"))
    shots = json.loads((project_dir / "shots.json").read_text(encoding="utf-8"))

    predictions = {
        shot["shot_id"]: {
            "visual": shot.get("visual") or {},
            "narrative": shot.get("narrative") or {},
        }
        for shot in shots
    }
    annotated_shots = annotation.get("shots") or {}

    characters_pred = json.loads((project_dir / "characters.json").read_text(encoding="utf-8")).get("characters", [])
    causality_pred = json.loads((project_dir / "causality.json").read_text(encoding="utf-8")).get("relations", [])

    result = {
        "annotation": str(annotation_path.resolve()),
        "annotation_mode": annotation.get("mode"),
        "project": args.project,
        "shots_compared": len(annotated_shots),
        "categorical": evaluate_categorical(predictions, annotated_shots),
        "text_overlap": evaluate_text(predictions, annotated_shots),
        "emotion": evaluate_emotion(predictions, annotated_shots),
        "characters": evaluate_characters(characters_pred, annotation.get("characters") or []),
        "causality": evaluate_causality(causality_pred, annotation.get("causality") or []),
        "caveat": "blank-mode annotation required for unbiased scores; prefilled mode tests proofreading only",
    }

    categorical = result["categorical"]
    emotion = result["emotion"]
    print(f"Semantic evaluation: {args.project}  mode={result['annotation_mode']}")
    print(f"  shots compared: {result['shots_compared']}")
    print(f"  categorical macro accuracy: {categorical['macro_accuracy']}")
    print(f"  emotion category micro-F1: {emotion['micro_f1']}  tension MAE: {emotion['tension_mae']}")
    for field, item in result["text_overlap"].items():
        print(f"  text {field}: {item['mean_bigram_jaccard']} (lexical overlap only)")
    characters = result["characters"]
    print(
        f"  characters: {characters['aligned']} aligned"
        if characters.get("aligned") is not None
        else "  characters: skipped"
    )
    causality = result["causality"]
    if causality.get("f1") is not None:
        print(
            f"  causality F1: {causality['f1']}  pair-level F1: {causality['pair_level_f1']} "
            f"(pair-level ignores relation label)"
        )
    else:
        print("  causality F1: skipped")
    print(f"  caveat: {result['caveat']}")

    if args.report:
        report_path = args.report if args.report.is_absolute() else ROOT / args.report
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  report: {report_path}")


if __name__ == "__main__":
    main()

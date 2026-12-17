"""Generate a human annotation template for semantic field evaluation.

Two modes:
    prefilled (default): copy current model values for proofreading (faster,
        but carries anchoring bias — do not treat the result as blind GT).
    blank: leave values empty for independent annotation (strict evaluation).

Usage:
    python tools/generate_semantic_template.py --project film_3aa07316 --output annotations/film_3aa07316.semantic.json
    python tools/generate_semantic_template.py --project film_3aa07316 --output annotations/film_3aa07316.semantic.blank.json --mode blank
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

ENUM_FIELDS: dict[str, list[str]] = {
    "shot_size": ["big_long", "long", "full", "medium", "medium_close_up", "close_up", "extreme_close_up", "unknown"],
    "camera_angle": ["eye_level", "high", "low", "tilted", "overhead", "unknown"],
    "camera_motion": ["static", "push_in", "pull_out", "pan", "tilt", "tracking", "crane", "handheld", "unknown"],
    "depth_of_field": ["shallow", "deep", "mixed", "unknown"],
    "composition.subject_position": ["left", "center", "right", "unknown"],
    "composition.visual_balance": ["symmetric", "asymmetric", "unknown"],
    "lighting.quality": ["hard", "soft", "mixed", "unknown"],
    "lighting.direction": ["front", "side", "back", "top", "unknown"],
    "lighting.contrast": ["low", "medium", "high", "unknown"],
    "color.dominant_tone": ["warm", "cool", "neutral", "unknown"],
    "motion.subject_motion": ["none", "low", "medium", "high", "unknown"],
    "motion.camera_motion_intensity": ["none", "low", "medium", "high", "unknown"],
    "motion.background_motion": ["none", "low", "medium", "high", "unknown"],
}


def _blank_visual() -> dict[str, Any]:
    return {
        "description": "",
        "shot_size": None,
        "camera_angle": None,
        "camera_motion": None,
        "depth_of_field": None,
        "focus": "",
        "composition": {"subject_position": None, "visual_balance": None},
        "lighting": {"quality": None, "direction": None, "contrast": None},
        "color": {"dominant_tone": None, "warm_cool_relation": ""},
        "motion": {
            "subject_motion": None,
            "camera_motion_intensity": None,
            "background_motion": None,
        },
    }


def _blank_narrative() -> dict[str, Any]:
    return {
        "emotional_state": {"category": [], "tension": None},
        "actions": [],
    }


def _copy_visual(visual: dict[str, Any]) -> dict[str, Any]:
    fields = (
        "description",
        "shot_size",
        "camera_angle",
        "camera_motion",
        "depth_of_field",
        "focus",
    )
    result = {name: copy.deepcopy(visual.get(name)) for name in fields}
    for section in ("composition", "lighting", "color", "motion"):
        result[section] = copy.deepcopy(visual.get(section) or {})
    return result


def _copy_narrative(narrative: dict[str, Any]) -> dict[str, Any]:
    state = narrative.get("emotional_state") or {}
    return {
        "emotional_state": {
            "category": copy.deepcopy(state.get("category") or []),
            "tension": state.get("tension"),
        },
        "actions": copy.deepcopy(narrative.get("actions") or []),
    }


def build_template(project_dir: Path, mode: str) -> dict[str, Any]:
    shots = json.loads((project_dir / "shots.json").read_text(encoding="utf-8"))
    annotations: dict[str, Any] = {}
    for shot in shots:
        visual = shot.get("visual") or {}
        narrative = shot.get("narrative") or {}
        annotations[shot["shot_id"]] = {
            "timecode": {
                "start_tc": shot.get("timecode", {}).get("start_tc"),
                "end_tc": shot.get("timecode", {}).get("end_tc"),
            },
            "visual": _copy_visual(visual) if mode == "prefilled" else _blank_visual(),
            "narrative": _copy_narrative(narrative) if mode == "prefilled" else _blank_narrative(),
        }

    characters: list[dict[str, Any]] = []
    if mode == "prefilled":
        source = json.loads((project_dir / "characters.json").read_text(encoding="utf-8"))
        for character in source.get("characters", []):
            characters.append(
                {
                    "character_id": character.get("character_id"),
                    "name": character.get("name"),
                    "aliases": copy.deepcopy(character.get("aliases") or []),
                    "shot_ids": copy.deepcopy(character.get("shot_ids") or []),
                }
            )

    causality: list[dict[str, Any]] = []
    if mode == "prefilled":
        source = json.loads((project_dir / "causality.json").read_text(encoding="utf-8"))
        for relation in source.get("relations", []):
            causality.append(
                {
                    "from_shot_id": relation.get("from_shot_id"),
                    "to_shot_id": relation.get("to_shot_id"),
                    "relation": relation.get("relation"),
                }
            )

    note = "Independent annotation; leave unknown fields empty/null." if mode == "blank" else (
        "Prefilled with MODEL OUTPUT for proofreading. Anchoring bias applies; "
        "use --mode blank for a strict blind ground truth."
    )
    return {
        "schema_version": "0.1",
        "project_id": project_dir.name,
        "mode": mode,
        "note": note,
        "enums": ENUM_FIELDS,
        "shots": annotations,
        "characters": characters,
        "causality": causality,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="project id under projects/")
    parser.add_argument("--output", required=True, type=Path, help="annotation JSON path")
    parser.add_argument("--mode", choices=("prefilled", "blank"), default="prefilled")
    args = parser.parse_args()

    project_dir = ROOT / "projects" / args.project
    if not (project_dir / "shots.json").is_file():
        raise SystemExit(f"project not found: {project_dir}")

    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists() and args.mode == "prefilled":
        raise SystemExit(f"refusing to overwrite existing annotation: {output}")

    template = build_template(project_dir, args.mode)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Template written: {output}")
    print(f"Mode: {args.mode}  shots: {len(template['shots'])}")
    print("Enums are embedded in the JSON under the 'enums' key for reference.")


if __name__ == "__main__":
    main()

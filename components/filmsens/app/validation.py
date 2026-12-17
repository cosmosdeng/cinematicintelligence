"""Evidence validation with real checks instead of constant scores."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from app.shot_schema import FieldStatus
from app.storage import ProjectStorage

KEY_FIELDS = ("description", "shot_size", "camera_angle", "camera_motion", "depth_of_field")


def _evidence_file_exists(project_dir: Path, path: str | None) -> bool:
    if not path:
        return False
    candidate = Path(path)
    return candidate.exists() or (project_dir / candidate).exists()


def validate_shot(shot: Dict[str, Any], project_dir: Path) -> Dict[str, Any]:
    issues: List[str] = []
    tc = shot.get("timecode", {})
    start, end = float(tc.get("start", 0)), float(tc.get("end", 0))
    evidence = shot.get("evidence", [])

    if not evidence:
        issues.append("no evidence attached")
    else:
        for item in evidence:
            timestamp = float(item.get("timestamp", -1))
            if not (start - 0.05 <= timestamp <= end + 0.05):
                issues.append(f"evidence timestamp {timestamp} outside shot [{start}, {end}]")
            if item.get("type") == "video_frame" and not _evidence_file_exists(project_dir, item.get("path")):
                issues.append("video_frame evidence has no readable keyframe file")

    annotations = shot.get("annotations", {})
    for field in KEY_FIELDS:
        annotation = annotations.get(field)
        if not annotation:
            issues.append(f"{field}: no provenance")
            continue
        status = annotation.get("status")
        if status in (FieldStatus.UNAVAILABLE.value, FieldStatus.UNKNOWN.value):
            issues.append(f"{field}: {status}")
        if not annotation.get("source"):
            issues.append(f"{field}: missing source")

    if not (shot.get("visual") or {}).get("description"):
        issues.append("visual.description is empty")
    if shot.get("analysis_status") == "failed":
        issues.append("shot analysis failed")

    from app.schema_validation import validate_shot_schema

    schema_errors = validate_shot_schema(shot)
    issues.extend(f"schema: {error}" for error in schema_errors)

    passed = not issues
    return {
        "shot_id": shot.get("shot_id"),
        "evidence_count": len(evidence),
        "schema_errors": schema_errors,
        "issues": issues,
        "passed": passed,
        "verified_fields": [f for f in KEY_FIELDS if (annotations.get(f) or {}).get("status") in ("verified", "estimated", "human_edited")],
    }


def validate_project(storage: ProjectStorage, project_id: str) -> Dict[str, Any]:
    project_dir = storage.require_project(project_id)
    shots = storage.load_json(project_dir / "shots.json", [])
    if not isinstance(shots, list) or not shots:
        return {"project_id": project_id, "validation": [], "verdict": "no_shots"}
    results = [validate_shot(shot, project_dir) for shot in shots]
    passed_count = sum(1 for result in results if result["passed"])
    return {
        "project_id": project_id,
        "validation": results,
        "summary": {
            "shot_count": len(results),
            "passed": passed_count,
            "failed": len(results) - passed_count,
        },
        "verdict": "pass" if passed_count == len(results) else "partial",
    }

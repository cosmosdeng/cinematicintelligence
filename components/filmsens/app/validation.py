"""Validate FilmSens parsing output (structure/keyframes/transcript), not semantics."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from app.shot_parser import normalize_parsed_shot
from app.storage import ProjectStorage


def _evidence_file_exists(project_dir: Path, path: str | None) -> bool:
    if not path:
        return False
    candidate = Path(path)
    return candidate.exists() or (project_dir / candidate).exists()


def validate_shot(shot: Dict[str, Any], project_dir: Path) -> Dict[str, Any]:
    shot = normalize_parsed_shot(shot)
    issues: List[str] = []
    tc = shot.get("timecode", {})
    start, end = float(tc.get("start", 0)), float(tc.get("end", 0))
    if end <= start:
        issues.append("invalid shot timecode")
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

    keyframes = shot.get("keyframes") or []
    if not keyframes:
        issues.append("no keyframes parsed for shot")
    for keyframe in keyframes:
        if not _evidence_file_exists(project_dir, keyframe):
            issues.append(f"missing keyframe file: {keyframe}")
            break
    if shot.get("parse_status") not in ("completed", "partial"):
        issues.append(f"parsing not completed: {shot.get('parse_status')}")
    if shot.get("parse_status") == "partial":
        issues.extend(str(error) for error in shot.get("analysis_errors") or ["parsing partial"])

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
        "verified_fields": ["timecode", "keyframes", "transcription"] if passed else [],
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

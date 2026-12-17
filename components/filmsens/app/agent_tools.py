"""PRD chapter 8 tool interfaces for the main Agent.

Tools return only the necessary slices of data. No tool dumps every shot of a
film into the model context, and all evidence stays traceable to shot/timecode.
"""

from __future__ import annotations

from typing import Any, Dict, List

from app.storage import ProjectStorage


def get_project_info(storage: ProjectStorage, project_id: str) -> Dict[str, Any]:
    project_dir = storage.require_project(project_id)
    meta = storage.load_json(project_dir / "meta.json", {})
    shots = storage.load_json(project_dir / "shots.json", [])
    return {
        "project_id": project_id,
        "name": meta.get("name") or meta.get("video_path"),
        "created_at": meta.get("created_at"),
        "info": meta.get("info", {}),
        "shot_count": len(shots),
        "status": meta.get("status"),
    }


def get_shot(storage: ProjectStorage, project_id: str, shot_id: str) -> Dict[str, Any] | None:
    project_dir = storage.require_project(project_id)
    shots = storage.load_json(project_dir / "shots.json", [])
    return next((shot for shot in shots if shot.get("shot_id") == shot_id), None)


def get_shots_by_time_range(
    storage: ProjectStorage, project_id: str, start_time: float, end_time: float
) -> List[Dict[str, Any]]:
    project_dir = storage.require_project(project_id)
    shots = storage.load_json(project_dir / "shots.json", [])
    return [
        {
            "shot_id": shot.get("shot_id"),
            "timecode": shot.get("timecode"),
            "description": (shot.get("visual") or {}).get("description"),
        }
        for shot in shots
        if float((shot.get("timecode") or {}).get("end", 0)) >= start_time
        and float((shot.get("timecode") or {}).get("start", 0)) <= end_time
    ]


def get_scene(storage: ProjectStorage, project_id: str, scene_id: str) -> Dict[str, Any] | None:
    project_dir = storage.require_project(project_id)
    narrative = storage.load_json(project_dir / "narrative.json", {})
    scene = next(
        (item for item in narrative.get("scenes", []) if item.get("scene_id") == scene_id), None
    )
    if not scene:
        return None
    events = [
        event
        for event in narrative.get("events", [])
        if event.get("shot_id") in scene.get("shot_ids", [])
    ]
    return {**scene, "events": events}


def get_character(
    storage: ProjectStorage, project_id: str, character_id: str
) -> Dict[str, Any] | None:
    project_dir = storage.require_project(project_id)
    characters = storage.load_json(project_dir / "characters.json", {})
    return next(
        (
            item
            for item in characters.get("characters", [])
            if item.get("character_id") == character_id
        ),
        None,
    )


def get_audio_events(
    storage: ProjectStorage, project_id: str, start_time: float, end_time: float
) -> List[Dict[str, Any]]:
    project_dir = storage.require_project(project_id)
    shots = storage.load_json(project_dir / "shots.json", [])
    events: List[Dict[str, Any]] = []
    for shot in shots:
        tc = shot.get("timecode") or {}
        if float(tc.get("end", 0)) < start_time or float(tc.get("start", 0)) > end_time:
            continue
        audio = shot.get("audio") or {}
        for kind in ("dialogue", "music", "sound_effects", "ambience"):
            for item in audio.get(kind) or []:
                events.append(
                    {
                        **item,
                        "kind": kind,
                        "shot_id": shot.get("shot_id"),
                        "timecode": tc.get("start_tc"),
                    }
                )
    return events


def get_adjacent_shots(
    storage: ProjectStorage, project_id: str, shot_id: str
) -> Dict[str, Any] | None:
    project_dir = storage.require_project(project_id)
    shots = storage.load_json(project_dir / "shots.json", [])
    for index, shot in enumerate(shots):
        if shot.get("shot_id") != shot_id:
            continue
        editing = storage.load_json(project_dir / "editing.json", {})
        edge = next(
            (
                item
                for item in editing.get("adjacency", [])
                if item.get("from") == shot_id or item.get("to") == shot_id
            ),
            None,
        )
        return {
            "previous": shots[index - 1]["shot_id"] if index > 0 else None,
            "next": shots[index + 1]["shot_id"] if index + 1 < len(shots) else None,
            "edge": edge,
        }
    return None


def get_shot_evidence(storage: ProjectStorage, project_id: str, shot_id: str) -> List[Dict[str, Any]]:
    shot = get_shot(storage, project_id, shot_id)
    if not shot:
        return []
    evidence = list(shot.get("evidence") or [])
    tc = shot.get("timecode") or {}
    evidence.append(
        {"type": "shot_interval", "timestamp": tc.get("start"), "description": tc.get("start_tc")}
    )
    return evidence


def save_analysis(
    storage: ProjectStorage,
    project_id: str,
    analysis_type: str,
    result: Dict[str, Any],
) -> Dict[str, Any]:
    allowed = {
        "narrative": "narrative.json",
        "editing": "editing.json",
        "emotion": "emotion.json",
        "characters": "characters.json",
        "causality": "causality.json",
        "sound_relationship": "sound_relationship.json",
    }
    filename = allowed.get(analysis_type)
    if not filename:
        raise ValueError(f"unsupported analysis_type: {analysis_type!r}")
    project_dir = storage.require_project(project_id)
    storage.save_json(project_dir / filename, result)
    return {"project_id": project_id, "analysis_type": analysis_type, "saved": filename}

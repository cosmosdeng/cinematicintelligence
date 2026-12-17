"""Shot/scene/film-level emotion and tension with explicit rationale."""

from __future__ import annotations

from typing import Any, Dict, List

from app.storage import ProjectStorage


def estimate_tension(shot: Dict[str, Any]) -> Dict[str, Any]:
    """Prefer model-provided emotion; fall back to a labelled heuristic."""
    narrative = shot.get("narrative", {})
    emotion = narrative.get("emotional_state") or {}
    if isinstance(emotion.get("tension"), int):
        return {
            "tension": max(0, min(5, int(emotion["tension"]))),
            "category": [str(c) for c in emotion.get("category", [])],
            "basis": ["视觉模型对画面的情绪判断"],
            "status": "estimated",
            "source": "visual_model",
        }

    rationale: List[str] = []
    tension = 2
    duration = float(shot.get("timecode", {}).get("duration", 0))
    if duration < 1.5:
        tension += 2
        rationale.append(f"短镜头 {duration}s")
    elif duration < 3:
        tension += 1
        rationale.append(f"中短镜头 {duration}s")
    motion = (shot.get("visual", {}) or {}).get("camera_motion")
    if motion in ("fast_pan", "handheld", "tracking"):
        tension += 1
        rationale.append(f"运动摄影 {motion}")
    audio = shot.get("audio", {})
    if any(audio.get(key) for key in ("dialogue", "music", "sound_effects")):
        tension += 1
        rationale.append("存在声音事件")
    return {
        "tension": max(0, min(5, tension)),
        "category": ["不确定"],
        "basis": rationale or ["无显著张力线索"],
        "status": "heuristic",
        "source": "duration_motion_audio_heuristic",
    }


def _tension_basis_links(
    shot: Dict[str, Any], editing: Dict[str, Any], previous_tension: int | None
) -> List[str]:
    """PRD 5.5: link tension to composition, music, cutting density and narrative reveal."""
    links: List[str] = []
    visual = shot.get("visual") or {}
    composition = visual.get("composition") or {}
    if composition.get("subject_position") or composition.get("visual_balance"):
        links.append(
            f"构图：主体 {composition.get('subject_position') or 'unknown'}，"
            f"平衡 {composition.get('visual_balance') or 'unknown'}"
        )
    audio = shot.get("audio") or {}
    music_events = audio.get("music") or []
    if music_events:
        labels = [str(item.get("type") or item.get("description") or "music") for item in music_events]
        links.append(f"音乐：{', '.join(labels[:3])}")
    duration = float((shot.get("timecode") or {}).get("duration") or 0)
    if duration < 1.5:
        links.append(f"剪辑密度：短镜头 {duration}s")
    events = (shot.get("narrative") or {}).get("events") or []
    actions = (shot.get("narrative") or {}).get("actions") or []
    if events or actions:
        links.append(f"叙事信息：{len(events)} 事件 / {len(actions)} 可见动作")
    if previous_tension is not None:
        current = (shot.get("narrative") or {}).get("emotional_state") or {}
        value = current.get("tension")
        if isinstance(value, int):
            delta = value - previous_tension
            if delta > 0:
                links.append(f"相对上一镜头张力上升 {delta} 分")
            elif delta < 0:
                links.append(f"相对上一镜头张力下降 {abs(delta)} 分")
    if not links:
        links.append("无可关联的构图/音乐/剪辑/叙事线索")
    return links


def build_emotion_analysis(storage: ProjectStorage, project_id: str) -> Dict[str, Any]:
    project_dir = storage.require_project(project_id)
    shots = storage.load_json(project_dir / "shots.json", [])
    narrative = storage.load_json(project_dir / "narrative.json", {})
    editing = storage.load_json(project_dir / "editing.json", {})
    results: List[Dict[str, Any]] = []
    tensions: List[int] = []
    previous_tension: int | None = None

    for shot in shots:
        assessment = estimate_tension(shot)
        assessment["basis_links"] = _tension_basis_links(shot, editing, previous_tension)
        tensions.append(assessment["tension"])
        previous_tension = assessment["tension"]
        results.append(
            {
                "shot_id": shot["shot_id"],
                "timecode": shot.get("timecode", {}),
                **assessment,
            }
        )

    scene_map: Dict[str, List[Dict[str, Any]]] = {}
    for scene in narrative.get("scenes", []):
        for shot_id in scene.get("shot_ids", []):
            scene_map[shot_id] = scene
    scene_groups: Dict[str, List[Dict[str, Any]]] = {}
    for item in results:
        scene = scene_map.get(item["shot_id"])
        scene_id = scene.get("scene_id") if scene else "scene_unsorted"
        scene_groups.setdefault(scene_id, []).append(item)
    scene_curves = []
    for scene_id, items in scene_groups.items():
        values = [item["tension"] for item in items]
        scene_curves.append(
            {
                "scene_id": scene_id,
                "start": items[0]["timecode"].get("start"),
                "end": items[-1]["timecode"].get("end"),
                "avg_tension": round(sum(values) / len(values), 2),
                "peak_tension": max(values),
                "curve": [
                    {"time": item["timecode"].get("start"), "tension": item["tension"]}
                    for item in items
                ],
            }
        )

    avg = round(sum(tensions) / len(tensions), 2) if tensions else 0
    emotion = {
        "schema_version": "0.2",
        "project_id": project_id,
        "shots": results,
        "curve": [
            {"time": item["timecode"].get("start"), "tension": item["tension"]} for item in results
        ],
        "scene_curves": scene_curves,
        "film_curve": {
            "points": [
                {"time": item["timecode"].get("start"), "tension": item["tension"]}
                for item in results
            ],
            "avg_tension": avg,
            "peak_tension": max(tensions) if tensions else 0,
            "scene_averages": [
                {"scene_id": s["scene_id"], "avg_tension": s["avg_tension"]} for s in scene_curves
            ],
        },
        "summary": {
            "avg_tension": avg,
            "min_tension": min(tensions) if tensions else 0,
            "max_tension": max(tensions) if tensions else 0,
            "scene_count": len(scene_curves),
        },
    }
    storage.save_json(project_dir / "emotion.json", emotion)
    return emotion

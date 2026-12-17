"""Scene grouping, event extraction and shot retrieval.

Scene assignments are written back to shots.json so evidence links stay
consistent across shots, scenes and exported reports.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from app.storage import ProjectStorage


def group_scenes(shots: List[Dict[str, Any]], gap_threshold: float = 1.0) -> List[Dict[str, Any]]:
    scenes: List[Dict[str, Any]] = []
    current: List[Dict[str, Any]] = []
    previous_end = None

    def close_scene(number: int) -> None:
        if current:
            scenes.append(
                {
                    "scene_id": f"scene_{number:03d}",
                    "shot_ids": [s["shot_id"] for s in current],
                    "start": current[0]["timecode"]["start"],
                    "end": current[-1]["timecode"]["end"],
                }
            )

    for shot in shots:
        tc = shot.get("timecode", {})
        start, end = tc.get("start", 0), tc.get("end", 0)
        if previous_end is None or start - previous_end > gap_threshold:
            close_scene(len(scenes) + 1)
            current = []
        current.append(shot)
        previous_end = end
    close_scene(len(scenes) + 1)
    return scenes


def extract_events(shots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    events = []
    previous: Dict[str, Any] | None = None
    for index, shot in enumerate(shots, start=1):
        visual = shot.get("visual", {})
        narrative = shot.get("narrative", {})
        description = visual.get("description")
        participants = list(narrative.get("characters") or []) + [
            detail.get("description")
            for detail in narrative.get("character_details", [])
            if isinstance(detail, dict) and detail.get("description")
        ]
        actions = narrative.get("actions", [])
        event = {
            "event_id": f"event_{index:03d}",
            "shot_id": shot["shot_id"],
            "time": shot.get("timecode", {}).get("start", 0),
            "timecode": shot.get("timecode", {}).get("start_tc"),
            "description": description,
            "status": "estimated" if description else "unavailable",
            "participants": sorted(set(participants)),
            "actions": actions,
            "preconditions": (
                [f"前一事件：{previous['description']}"]
                if previous and previous.get("description")
                else []
            ),
            "result": actions[-1] if actions else None,
            "evidence": [
                {
                    "shot_id": shot["shot_id"],
                    "timecode": shot.get("timecode", {}).get("start_tc"),
                }
            ],
            "note": "前置条件与结果基于相邻镜头顺序推断，非叙事事实",
        }
        events.append(event)
        previous = event
    return events


def _character_motivation(shots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Track observable state/action changes per character across shots."""
    per_character: Dict[str, List[Dict[str, Any]]] = {}
    for shot in shots:
        narrative = shot.get("narrative") or {}
        names = list(narrative.get("characters") or [])
        for detail in narrative.get("character_details", []):
            if isinstance(detail, dict) and detail.get("description"):
                names.append(detail["description"])
        for name in set(names):
            per_character.setdefault(name, []).append(
                {
                    "shot_id": shot.get("shot_id"),
                    "timecode": (shot.get("timecode") or {}).get("start_tc"),
                    "actions": narrative.get("actions") or [],
                    "emotion": (narrative.get("emotional_state") or {}).get("category") or [],
                    "state": [
                        detail.get("state")
                        for detail in narrative.get("character_details", [])
                        if isinstance(detail, dict) and detail.get("description") == name and detail.get("state")
                    ],
                }
            )
    result = []
    for name, appearances in per_character.items():
        changes = []
        for previous, current in zip(appearances, appearances[1:]):
            if previous["actions"] != current["actions"] or previous["emotion"] != current["emotion"]:
                changes.append(
                    {
                        "from_shot_id": previous["shot_id"],
                        "to_shot_id": current["shot_id"],
                        "change": {
                            "actions": current["actions"],
                            "emotion": current["emotion"],
                        },
                        "evidence": [
                            {"shot_id": previous["shot_id"], "timecode": previous["timecode"]},
                            {"shot_id": current["shot_id"], "timecode": current["timecode"]},
                        ],
                    }
                )
        result.append(
            {
                "character": name,
                "appearance_count": len(appearances),
                "changes": changes,
                "status": "inference",
                "note": "基于可见动作与情绪标签的变化，不等同于真实人物动机",
            }
        )
    return result


def _scene_connections(scenes: List[Dict[str, Any]], events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    connections = []
    for first, second in zip(scenes, scenes[1:]):
        first_ids, second_ids = set(first.get("shot_ids", [])), set(second.get("shot_ids", []))
        first_events = [e for e in events if e.get("shot_id") in first_ids]
        second_events = [e for e in events if e.get("shot_id") in second_ids]
        shared = set(first.get("characters", [])) & set(second.get("characters", []))
        connections.append(
            {
                "from_scene": first["scene_id"],
                "to_scene": second["scene_id"],
                "shared_events": sorted(set(e.get("description") for e in first_events + second_events if e.get("description")))[:5],
                "transition": {
                    "from_last_event": first_events[-1].get("description") if first_events else None,
                    "to_first_event": second_events[0].get("description") if second_events else None,
                },
                "gap_seconds": round(float(second.get("start", 0)) - float(first.get("end", 0)), 3),
                "status": "inference",
            }
        )
    return connections


def build_narrative_graph(storage: ProjectStorage, project_id: str) -> Dict[str, Any]:
    project_dir = storage.require_project(project_id)
    shots = storage.load_json(project_dir / "shots.json", [])
    scenes = group_scenes(shots)
    events = extract_events(shots)
    for scene in scenes:
        ids = set(scene.get("shot_ids", []))
        scene["characters"] = sorted(
            set(
                name
                for shot in shots
                if shot.get("shot_id") in ids
                for name in (shot.get("narrative") or {}).get("characters", [])
            )
        )

    scene_by_shot = {
        shot_id: scene["scene_id"]
        for scene in scenes
        for shot_id in scene["shot_ids"]
    }
    changed = False
    for shot in shots:
        scene_id = scene_by_shot.get(shot["shot_id"])
        if shot.get("scene_id") != scene_id:
            shot["scene_id"] = scene_id
            changed = True
    if changed:
        storage.save_json(project_dir / "shots.json", shots)

    narrative = {
        "schema_version": "0.2",
        "project_id": project_id,
        "scenes": scenes,
        "events": events,
        "character_motivation": _character_motivation(shots),
        "scene_connections": _scene_connections(scenes, events),
        "summary": f"共 {len(scenes)} 场 {len(shots)} 个镜头",
    }
    storage.save_json(project_dir / "narrative.json", narrative)
    return narrative


def _query_terms(query: str) -> List[str]:
    """Split queries into words plus Chinese bigrams, with no external tokenizer."""
    cleaned = re.sub(r"[^\w\u4e00-\u9fff]+", " ", query.lower())
    terms = set()
    for token in cleaned.split():
        if re.fullmatch(r"[\u4e00-\u9fff]+", token):
            terms.add(token)
            terms.update(token[index:index + 2] for index in range(len(token) - 1))
        elif token:
            terms.add(token)
    return sorted(terms, key=len, reverse=True)


def _match_entry(shot: Dict[str, Any], fallback: bool = False) -> Dict[str, Any]:
    visual = shot.get("visual", {})
    entry = {
        "shot_id": shot.get("shot_id"),
        "scene_id": shot.get("scene_id"),
        "timecode": shot.get("timecode"),
        "description": visual.get("description"),
        "visual": visual,
        "audio": shot.get("audio", {}),
        "transcription": shot.get("transcription", {}),
    }
    if fallback:
        entry["fallback"] = True
    return entry


def search_shots(storage: ProjectStorage, project_id: str, query: str, limit: int = 20) -> List[Dict[str, Any]]:
    """Retrieval over the fields that actually carry semantics."""
    project_dir = storage.require_project(project_id)
    shots = storage.load_json(project_dir / "shots.json", [])
    terms = _query_terms(query)
    if not terms:
        return []

    scored: List[tuple[int, Dict[str, Any]]] = []
    for shot in shots:
        visual = shot.get("visual", {})
        narrative = shot.get("narrative", {})
        text = " ".join(
            [
                str(visual.get("description") or ""),
                str(visual.get("shot_size") or ""),
                str(visual.get("camera_motion") or ""),
                str(visual.get("camera_angle") or ""),
                " ".join(narrative.get("characters", [])),
                " ".join(narrative.get("actions", [])),
                str(shot.get("transcription", {}).get("text") or ""),
                str(shot.get("shot_id") or ""),
            ]
        ).lower()
        score = sum(len(term) if term in text else 0 for term in terms)
        if score:
            scored.append((score, _match_entry(shot)))

    scored.sort(key=lambda item: (-item[0], item[1]["shot_id"]))
    if scored:
        return [item[1] for item in scored[:limit]]
    return [_match_entry(shot, fallback=True) for shot in shots[:min(limit, 8)]]


def build_agent_context(matches: List[Dict[str, Any]]) -> str:
    """Compact, evidence-carrying context. Never dumps the whole film."""
    lines = []
    for match in matches:
        tc = match.get("timecode", {})
        lines.append(
            f"{match['shot_id']} ({match.get('scene_id') or '-'}) "
            f"[{tc.get('start_tc') or tc.get('start')} → {tc.get('end_tc') or tc.get('end')}]: "
            f"{match.get('description') or '[语义分析不可用]'} "
            f"transcript={ (match.get('transcription') or {}).get('text', '') }"
        )
    return "\n".join(lines)


AGENT_PROMPT = """你是电影视听分析助手。只能使用给定镜头数据回答，不得编造未提供的情节。
区分“画面事实”和“分析推断”，每条结论引用 shot_id 和 HH:MM:SS:FF 帧时码。若证据不足，明确回答“证据不足”。
输出 JSON: {"answer": "中文回答", "references": [{"shot_id": "...", "timecode": "HH:MM:SS:FF-HH:MM:SS:FF"}]}"""

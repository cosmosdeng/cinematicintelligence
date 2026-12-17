"""PRD chapter 11 structured film script: act → scene → shot hierarchy.

Act division is a deterministic three-part time split and is explicitly marked
as a convention, not a claim about the filmmaker's intended structure.
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Dict, List

from app.storage import ProjectStorage


def build_structured_script(storage: ProjectStorage, project_id: str) -> Dict[str, Any]:
    project_dir = storage.require_project(project_id)
    meta = storage.load_json(project_dir / "meta.json", {})
    info = meta.get("info") or {}
    shots = storage.load_json(project_dir / "shots.json", [])
    narrative = storage.load_json(project_dir / "narrative.json", {})
    editing = storage.load_json(project_dir / "editing.json", {})
    emotion = storage.load_json(project_dir / "emotion.json", {})
    characters = storage.load_json(project_dir / "characters.json", {})
    causality = storage.load_json(project_dir / "causality.json", {})

    shot_by_id = {shot.get("shot_id"): shot for shot in shots}
    tension_by_shot = {
        item.get("shot_id"): item.get("tension")
        for item in emotion.get("shots", [])
    }
    events_by_shot = {
        event.get("shot_id"): event for event in narrative.get("events", [])
    }

    duration = float(info.get("duration") or 0)
    act_names = ["第一幕", "第二幕", "第三幕"]
    bounds = [duration / 3, duration * 2 / 3] if duration else [0, 0]

    def act_for(start: float) -> str:
        if not duration:
            return act_names[0]
        if start < bounds[0]:
            return act_names[0]
        if start < bounds[1]:
            return act_names[1]
        return act_names[2]

    acts: List[Dict[str, Any]] = []
    for act_name in act_names:
        acts.append({"act": act_name, "scenes": []})

    scene_shots: Dict[str, List[Dict[str, Any]]] = {}
    for scene in narrative.get("scenes", []):
        for shot_id in scene.get("shot_ids", []):
            if shot_id in shot_by_id:
                scene_shots.setdefault(scene["scene_id"], []).append(shot_by_id[shot_id])

    for scene in narrative.get("scenes", []):
        scene_id = scene["scene_id"]
        scene_shot_list = scene_shots.get(scene_id, [])
        if not scene_shot_list:
            continue
        act_name = act_for(float(scene.get("start") or scene_shot_list[0]["timecode"]["start"]))
        act = next(item for item in acts if item["act"] == act_name)
        shot_entries = []
        for shot in scene_shot_list:
            visual = shot.get("visual") or {}
            audio = shot.get("audio") or {}
            tc = shot.get("timecode") or {}
            event = events_by_shot.get(shot.get("shot_id")) or {}
            shot_entries.append(
                {
                    "shot_id": shot.get("shot_id"),
                    "timecode": f"{tc.get('start_tc')} - {tc.get('end_tc')}",
                    "semantic": visual.get("description"),
                    "camera": {
                        "shot_size": visual.get("shot_size"),
                        "camera_angle": visual.get("camera_angle"),
                        "camera_motion": visual.get("camera_motion"),
                        "depth_of_field": visual.get("depth_of_field"),
                        "focus": visual.get("focus"),
                    },
                    "lighting": visual.get("lighting"),
                    "color": visual.get("color"),
                    "motion": visual.get("motion"),
                    "objects": visual.get("objects"),
                    "sound": {
                        "dialogue": [item.get("text") for item in audio.get("dialogue") or [] if item.get("text")],
                        "music": audio.get("music") or [],
                        "sound_effects": audio.get("sound_effects") or [],
                        "ambience": audio.get("ambience") or [],
                    },
                    "editing": next(
                        (
                            edge.get("relation_types", {}).get("detected", [])
                            for edge in editing.get("adjacency", [])
                            if edge.get("from") == shot.get("shot_id")
                        ),
                        [],
                    ),
                    "emotion": {
                        "tension": tension_by_shot.get(shot.get("shot_id")),
                        "category": (shot.get("narrative") or {}).get("emotional_state", {}).get("category") or [],
                    },
                    "event": {
                        "description": event.get("description"),
                        "participants": event.get("participants") or [],
                        "preconditions": event.get("preconditions") or [],
                        "result": event.get("result"),
                    },
                    "evidence": shot.get("evidence") or [],
                }
            )
        act["scenes"].append(
            {
                "scene_id": scene_id,
                "start": scene.get("start"),
                "end": scene.get("end"),
                "summary": " / ".join(
                    [
                        str(event["description"])
                        for event in (
                            events_by_shot.get(shot.get("shot_id")) or {}
                            for shot in scene_shot_list
                        )
                        if event.get("description")
                    ][:3]
                ) or None,
                "characters": scene.get("characters") or [],
                "shots": shot_entries,
            }
        )

    script = {
        "schema_version": "0.2",
        "project_id": project_id,
        "film": {
            "name": info.get("name") or meta.get("name"),
            "duration": duration,
            "fps": info.get("fps"),
            "resolution": [info.get("width"), info.get("height")],
        },
        "acts": acts,
        "film_analysis": {
            "narrative_summary": narrative.get("summary"),
            "character_profiles": characters.get("characters", []),
            "causality": causality.get("relations", []),
            "scene_connections": narrative.get("scene_connections", []),
            "character_motivation": narrative.get("character_motivation", []),
            "editing_summary": editing.get("rhythm", {}),
            "emotion_curve": emotion.get("film_curve", {}),
            "theme_and_imagery": {
                "status": "unavailable",
                "note": "主题与视觉意象需人工归纳；系统仅提供 objects.visual_elements 作为线索",
                "visual_elements": sorted(
                    set(
                        element
                        for shot in shots
                        for element in ((shot.get("visual") or {}).get("objects") or {}).get("visual_elements", [])
                    )
                ),
            },
        },
        "disclaimer": "幕结构按影片时长三等分自动划分，是浏览约定，不代表创作者真实分幕意图。",
    }
    storage.save_json(project_dir / "script.json", script)
    return script


def export_script_markdown(script: Dict[str, Any]) -> str:
    """Render the structured script as readable Markdown with evidence codes."""
    lines: List[str] = []
    film = script.get("film") or {}
    lines.append(f"# 结构化剧本：{film.get('name') or script.get('project_id')}")
    lines.append("")
    lines.append(
        f"- 时长：{film.get('duration')}s · 帧率：{film.get('fps')} · 分辨率：{film.get('resolution')}"
    )
    lines.append(f"- {script.get('disclaimer')}")
    lines.append("")

    for act in script.get("acts", []):
        lines.append(f"## {act['act']}")
        for scene in act.get("scenes", []):
            lines.append("")
            lines.append(f"### {scene['scene_id']}")
            if scene.get("summary"):
                lines.append(f"场景摘要：{scene['summary']}")
            if scene.get("characters"):
                lines.append(f"出场人物：{', '.join(scene['characters'])}")
            for shot in scene.get("shots", []):
                lines.append("")
                lines.append(f"#### {shot['shot_id']} · {shot['timecode']}")
                lines.append(f"- 语义：{shot.get('semantic') or '[不可用]'}")
                camera = shot.get("camera") or {}
                lines.append(
                    f"- 摄影：景别 {camera.get('shot_size')} / 角度 {camera.get('camera_angle')} / "
                    f"运动 {camera.get('camera_motion')} / 景深 {camera.get('depth_of_field')} / 焦点 {camera.get('focus')}"
                )
                lighting = shot.get("lighting") or {}
                lines.append(
                    f"- 光线：{lighting.get('quality')} / {lighting.get('direction')} / "
                    f"对比 {lighting.get('contrast')} / 动态 {lighting.get('dynamic_change')}"
                )
                color = shot.get("color") or {}
                lines.append(
                    f"- 色彩：{color.get('dominant_tone')} / {color.get('warm_cool_relation')} / "
                    f"视觉色温 {color.get('visual_color_temperature')}（实际灯具色温：{color.get('actual_luminaire_temperature')}）"
                )
                sound = shot.get("sound") or {}
                lines.append(f"- 声音：对白 {len(sound.get('dialogue') or [])} 条 / 音乐 {len(sound.get('music') or [])} 条")
                lines.append(f"- 剪辑关系：{', '.join(shot.get('editing') or []) or '未识别'}")
                emotion = shot.get("emotion") or {}
                lines.append(f"- 情感张力：{emotion.get('tension')} · {', '.join(emotion.get('category') or [])}")
                event = shot.get("event") or {}
                if event.get("preconditions"):
                    lines.append(f"- 事件前置：{' / '.join(event['preconditions'])}")
                if event.get("result"):
                    lines.append(f"- 事件结果：{event['result']}")
                evidence = " / ".join(
                    f"{item.get('type')}@{item.get('timestamp')}" for item in shot.get("evidence") or []
                )
                lines.append(f"- 证据：{evidence or '无'}")
        lines.append("")

    analysis = script.get("film_analysis") or {}
    lines.extend(["## 全片叙事分析", str(analysis.get("narrative_summary") or "无"), ""])
    lines.extend(["## 人物关系分析", ""])
    for character in analysis.get("character_profiles", []):
        lines.append(f"- {character.get('character_id')}: {character.get('name')}（{character.get('shot_count')} 镜头）")
    lines.extend(["", "## 因果关系", ""])
    for relation in analysis.get("causality", []):
        lines.append(
            f"- {relation.get('from_shot_id')} → {relation.get('to_shot_id')}: "
            f"{relation.get('relation')}（{relation.get('status')}）"
        )
    lines.extend(["", "## 情感张力曲线", str(analysis.get("emotion_curve") or "无"), ""])
    imagery = analysis.get("theme_and_imagery") or {}
    lines.extend(["## 主题与视觉意象分析", str(imagery.get("note") or imagery.get("status")), ""])
    return "\n".join(lines)

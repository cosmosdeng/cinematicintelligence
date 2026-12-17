"""Editing graph: adjacency, 12 relation types, rhythm correlations and logic Q&A."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from app.config import CONFIG
from app.models import get_provider
from app.storage import ProjectStorage

CONTINUITY_FIELDS = ("shot_size", "camera_motion", "camera_angle")
RELATION_TYPES = (
    "动作匹配",
    "视线匹配",
    "轴线及空间连续性",
    "方向匹配",
    "形状匹配",
    "色彩匹配",
    "声音桥接",
    "时间跳跃",
    "空间跳跃",
    "平行剪辑",
    "对比蒙太奇",
    "节奏性剪辑",
)
LOGIC_QUESTIONS = (
    "为什么这个镜头接在前一个镜头之后？",
    "这个切点提供了什么叙事信息？",
    "这个切点是否改变了观众的注意力？",
    "这个组接是否建立了新的空间、时间或因果关系？",
    "这个组接是否改变了观众对人物的判断？",
)
LOGIC_PROMPT = """你是剪辑分析助手。输入是若干相邻镜头对。对每一对回答下列问题（每问1-2句）。
不要用 JSON、不要用 Markdown、不要加编号。严格按下面的纯文本格式输出，每一对镜头之间用一行 === 分隔：

from_shot_id: <镜头ID>
to_shot_id: <镜头ID>
为什么这个镜头接在前一个镜头之后？: <回答>
这个切点提供了什么叙事信息？: <回答>
这个切点是否改变了观众的注意力？: <回答>
这个组接是否建立了新的空间、时间或因果关系？: <回答>
这个组接是否改变了观众对人物的判断？: <回答>
===

必须覆盖输入中的每一对镜头，顺序一致。回答中不要出现冒号以外的分隔符。"""


def compute_adjacency(shots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    adjacency = []
    for current, following in zip(shots, shots[1:]):
        first_tc, second_tc = current.get("timecode", {}), following.get("timecode", {})
        gap = round(float(second_tc.get("start", 0)) - float(first_tc.get("end", 0)), 3)
        adjacency.append(
            {
                "from": current["shot_id"],
                "to": following["shot_id"],
                "gap": gap,
                "type": "cut" if abs(gap) < 0.01 else "temporal_gap",
                "evidence": [
                    {"type": "shot", "shot_id": current["shot_id"], "timestamp": first_tc.get("end")},
                    {"type": "shot", "shot_id": following["shot_id"], "timestamp": second_tc.get("start")},
                ],
            }
        )
    return adjacency


def visual_continuity(first: Dict[str, Any], second: Dict[str, Any]) -> Dict[str, Any]:
    first_visual, second_visual = first.get("visual", {}), second.get("visual", {})
    basis: List[str] = []
    score = 0.0
    usable = 0
    for field in CONTINUITY_FIELDS:
        left, right = first_visual.get(field), second_visual.get(field)
        if not left or not right or left == "unknown" or right == "unknown":
            continue
        usable += 1
        if left == right:
            score += 1.0
            basis.append(f"{field} 一致 ({left})")
        else:
            basis.append(f"{field} 变化 ({left} → {right})")
    if usable == 0:
        return {"score": None, "status": "unavailable", "basis": ["无可比较的已验证镜头参数"]}
    return {
        "score": round(score / usable, 2),
        "status": "estimated",
        "basis": basis,
    }


def detect_relation_types(first: Dict[str, Any], second: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic signals for the 12 PRD relation types; all labelled inference."""
    a_visual, b_visual = first.get("visual") or {}, second.get("visual") or {}
    a_narr, b_narr = first.get("narrative") or {}, second.get("narrative") or {}
    a_tc, b_tc = first.get("timecode") or {}, second.get("timecode") or {}
    a_audio, b_audio = first.get("audio") or {}, second.get("audio") or {}

    a_actions = set(a_narr.get("actions") or [])
    b_actions = set(b_narr.get("actions") or [])
    a_colors = (a_visual.get("color") or {}).get("dominant_tone")
    b_colors = (b_visual.get("color") or {}).get("dominant_tone")
    a_size, b_size = a_visual.get("shot_size"), b_visual.get("shot_size")
    a_pos = (a_visual.get("composition") or {}).get("subject_position")
    b_pos = (b_visual.get("composition") or {}).get("subject_position")
    gap = float(b_tc.get("start") or 0) - float(a_tc.get("end") or 0)
    duration_a = float(a_tc.get("duration") or 0)
    duration_b = float(b_tc.get("duration") or 0)

    signals: Dict[str, Dict[str, Any]] = {
        "动作匹配": {"hit": bool(a_actions & b_actions), "basis": sorted(a_actions & b_actions)},
        "视线匹配": {
            "hit": a_pos != b_pos and bool(a_pos) and bool(b_pos),
            "basis": [f"主体位置 {a_pos} → {b_pos}（需人工确认视线方向）"],
        },
        "轴线及空间连续性": {
            "hit": bool(set(a_narr.get("characters") or []) & set(b_narr.get("characters") or [])),
            "basis": ["共享人物，空间连续性需人工确认"],
        },
        "方向匹配": {
            "hit": a_pos == b_pos and bool(a_pos),
            "basis": [f"主体位置一致 {a_pos}"] if a_pos == b_pos and a_pos else [],
        },
        "形状匹配": {"hit": False, "basis": ["未实现形状特征比对"]},
        "色彩匹配": {
            "hit": bool(a_colors) and a_colors == b_colors,
            "basis": [f"主色调一致 {a_colors}"] if a_colors and a_colors == b_colors else [],
        },
        "声音桥接": {
            "hit": any(
                float(event.get("end") or 0) > float(a_tc.get("end") or 0)
                for kind in ("dialogue", "music", "sound_effects", "ambience")
                for event in (a_audio.get(kind) or [])
                if isinstance(event, dict)
            ),
            "basis": ["前一镜头声音事件越过切点"],
        },
        "时间跳跃": {"hit": abs(gap) >= 2, "basis": [f"镜头间隙 {round(gap, 3)}s"]},
        "空间跳跃": {"hit": False, "basis": ["未实现场景地点识别"]},
        "平行剪辑": {"hit": False, "basis": ["需人工确认平行线索"]},
        "对比蒙太奇": {
            "hit": a_size != b_size and bool(a_size) and bool(b_size),
            "basis": [f"景别对比 {a_size} → {b_size}"] if a_size != b_size and a_size and b_size else [],
        },
        "节奏性剪辑": {
            "hit": duration_a < 1.5 and duration_b < 1.5,
            "basis": [f"连续短镜头 {duration_a}s / {duration_b}s"],
        },
    }
    return {
        "detected": [name for name, item in signals.items() if item["hit"]],
        "signals": signals,
        "status": "inference",
        "note": "基于字段/时间码的推断，形状匹配、空间跳跃、平行剪辑无可靠自动信号，恒为未命中",
    }


def rhythm_correlations(shots: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Correlate shot duration with dialogue, music and tension measurements."""
    durations = [float((shot.get("timecode") or {}).get("duration") or 0) for shot in shots]
    dialogue_counts = [len(shot.get("audio", {}).get("dialogue") or []) for shot in shots]
    music_counts = [len(shot.get("audio", {}).get("music") or []) for shot in shots]
    tensions = [
        (shot.get("narrative", {}).get("emotional_state") or {}).get("tension")
        for shot in shots
    ]

    def correlation(xs: List[float], ys: List[float]) -> float | None:
        pairs = [(x, y) for x, y in zip(xs, ys) if y is not None]
        if len(pairs) < 3:
            return None
        mx = sum(x for x, _ in pairs) / len(pairs)
        my = sum(y for _, y in pairs) / len(pairs)
        numerator = sum((x - mx) * (y - my) for x, y in pairs)
        dx = sum((x - mx) ** 2 for x, _ in pairs) ** 0.5
        dy = sum((y - my) ** 2 for _, y in pairs) ** 0.5
        return round(numerator / (dx * dy), 4) if dx and dy else None

    return {
        "duration_vs_dialogue": correlation(durations, dialogue_counts),
        "duration_vs_music": correlation(durations, music_counts),
        "duration_vs_tension": correlation(durations, tensions),
        "status": "measured",
        "note": "皮尔逊相关系数；样本少于 3 或方差为 0 时为 null",
    }


def infer_logic_answers(
    adjacency: List[Dict[str, Any]], by_id: Dict[str, Dict[str, Any]],
    provider=None, config: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    cfg = config or CONFIG
    provider = provider or get_provider(cfg)
    answers: List[Dict[str, Any]] = [
        {
            "from_shot_id": edge["from"],
            "to_shot_id": edge["to"],
            "status": "unavailable",
            "source": "text_model",
            "error": None,
        }
        for edge in adjacency
    ]
    if not adjacency:
        return answers

    # One model call for all pairs: avoids N sequential LLM requests.
    payload_pairs = []
    for edge in adjacency:
        first, second = by_id[edge["from"]], by_id[edge["to"]]
        payload_pairs.append(
            {
                "from_shot_id": edge["from"],
                "to_shot_id": edge["to"],
                "current": {
                    "description": (first.get("visual") or {}).get("description"),
                    "actions": (first.get("narrative") or {}).get("actions"),
                    "audio": [e.get("text") for e in (first.get("audio", {}).get("dialogue") or []) if e.get("text")],
                },
                "next": {
                    "description": (second.get("visual") or {}).get("description"),
                    "actions": (second.get("narrative") or {}).get("actions"),
                    "audio": [e.get("text") for e in (second.get("audio", {}).get("dialogue") or []) if e.get("text")],
                },
                "relational_signals": edge.get("relation_types", {}).get("detected", []),
            }
        )

    try:
        raw = provider.analyze_text(
            json.dumps({"pairs": payload_pairs}, ensure_ascii=False), LOGIC_PROMPT
        )
        if not isinstance(raw, str):
            raise ValueError("model returned non-text response")
        blocks = [block.strip() for block in raw.split("===") if block.strip()]
        by_pair: Dict[tuple[str, str], Dict[str, str]] = {}
        for block in blocks:
            fields: Dict[str, str] = {}
            for line in block.splitlines():
                if ":" not in line:
                    continue
                key, value = line.split(":", 1)
                fields[key.strip()] = value.strip()
            source, target = fields.get("from_shot_id"), fields.get("to_shot_id")
            if source and target:
                by_pair[(source, target)] = fields
        if not by_pair:
            raise ValueError("no parseable answer blocks in model response")
        for item in answers:
            found = by_pair.get((item["from_shot_id"], item["to_shot_id"]))
            if not found:
                continue
            responses = {q: found[q] for q in LOGIC_QUESTIONS if found.get(q)}
            if not responses:
                continue
            first, second = by_id[item["from_shot_id"]], by_id[item["to_shot_id"]]
            item.update(
                {
                    "status": "inference",
                    "answers": responses,
                    "evidence": [
                        {"shot_id": item["from_shot_id"], "timecode": (first.get("timecode") or {}).get("end_tc")},
                        {"shot_id": item["to_shot_id"], "timecode": (second.get("timecode") or {}).get("start_tc")},
                    ],
                }
            )
    except Exception as exc:
        for item in answers:
            item["error"] = f"{type(exc).__name__}: {exc}"
    return answers


def build_editing_graph(storage: ProjectStorage, project_id: str) -> Dict[str, Any]:
    project_dir = storage.require_project(project_id)
    shots = storage.load_json(project_dir / "shots.json", [])
    by_id = {shot["shot_id"]: shot for shot in shots}
    adjacency = compute_adjacency(shots)

    for edge in adjacency:
        first, second = by_id[edge["from"]], by_id[edge["to"]]
        edge["visual_continuity"] = visual_continuity(first, second)
        shared_actions = set(first.get("narrative", {}).get("actions", [])) & set(
            second.get("narrative", {}).get("actions", [])
        )
        shared_characters = set(first.get("narrative", {}).get("characters", [])) & set(
            second.get("narrative", {}).get("characters", [])
        )
        edge["inferred_relation"] = {
            "action_match": bool(shared_actions),
            "shared_characters": sorted(shared_characters),
            "status": "inference",
            "basis": sorted(shared_actions),
        }
        edge["relation_types"] = detect_relation_types(first, second)

    durations = [float(shot.get("timecode", {}).get("duration", 0)) for shot in shots]
    correlations = rhythm_correlations(shots)
    logic = infer_logic_answers(adjacency, by_id)
    editing = {
        "schema_version": "0.2",
        "project_id": project_id,
        "adjacency": adjacency,
        "rhythm": {
            "shot_count": len(shots),
            "avg_duration": round(sum(durations) / len(durations), 3) if durations else 0,
            "min_duration": round(min(durations), 3) if durations else 0,
            "max_duration": round(max(durations), 3) if durations else 0,
            "short_shot_ratio": round(sum(1 for d in durations if d < 1.5) / len(durations), 3) if durations else 0,
            "correlations": correlations,
        },
        "relation_types": list(RELATION_TYPES),
        "logic_answers": logic,
        "disclaimer": "剪辑关系为基于镜头数据的分析推断，不代表导演真实创作意图。",
    }
    storage.save_json(project_dir / "editing.json", editing)
    return editing

"""Event causality inference with shot-level evidence."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from app.config import CONFIG
from app.models import OpenAICompatibleProvider, get_provider
from app.storage import ProjectStorage

CAUSALITY_PROMPT = """你是电影叙事分析助手。下面给出按时间顺序排列的事件，每个事件都有 shot_id、时间码、画面描述和动作。
请只识别输入中有明确依据的因果关系或动机关系；不要为了凑数强行连接事件，不足时返回空数组。
输出严格 JSON（不要 Markdown 代码块）：
{
  "relations": [
    {
      "from": "event_001",
      "to": "event_003",
      "relation": "导致|促使|阻止|使...发生|揭示|回应",
      "rationale": "简短中文依据，只能引用输入中的画面事实",
      "confidence": 0.0-1.0
    }
  ]
}
只输出 JSON。"""

MAX_EVENTS = 200
MAX_DESCRIPTION_CHARS = 240


def build_causality(storage: ProjectStorage, project_id: str) -> Dict[str, Any]:
    project_dir = storage.require_project(project_id)
    narrative = storage.load_json(project_dir / "narrative.json", {})
    shots = storage.load_json(project_dir / "shots.json", [])
    shot_by_id = {shot.get("shot_id"): shot for shot in shots}
    events = narrative.get("events", [])[:MAX_EVENTS]

    entries = []
    for event in events:
        shot = shot_by_id.get(event.get("shot_id"), {})
        tc = shot.get("timecode", {})
        entries.append(
            {
                "event_id": event.get("event_id"),
                "shot_id": event.get("shot_id"),
                "timecode": tc.get("start_tc") or tc.get("start"),
                "description": str(event.get("description") or "")[:MAX_DESCRIPTION_CHARS],
                "actions": event.get("actions", []),
            }
        )

    provider = get_provider(CONFIG)
    relations: List[Dict[str, Any]] = []
    status = "unavailable"
    error = None
    if entries:
        try:
            candidates: List[Any] = []
            for attempt in range(2):
                raw = provider.analyze_text(json.dumps(entries, ensure_ascii=False), CAUSALITY_PROMPT)
                parsed = OpenAICompatibleProvider._parse_json(raw)
                current = parsed.get("relations", [])
                if not isinstance(current, list):
                    raise ValueError("model relations must be a list")
                candidates = current
                if candidates or attempt == 1:
                    break
            valid_events = {event.get("event_id") for event in events}
            for candidate in candidates:
                if not isinstance(candidate, dict):
                    continue
                source = candidate.get("from")
                target = candidate.get("to")
                if source not in valid_events or target not in valid_events:
                    continue
                source_event = next(e for e in events if e.get("event_id") == source)
                target_event = next(e for e in events if e.get("event_id") == target)
                evidence_ids = [
                    sid for sid in (source_event.get("shot_id"), target_event.get("shot_id")) if sid
                ]
                evidence = []
                for shot_id in evidence_ids:
                    shot = shot_by_id.get(shot_id, {})
                    tc = shot.get("timecode", {})
                    evidence.append(
                        {
                            "shot_id": shot_id,
                            "timecode": tc.get("start_tc") or tc.get("start"),
                        }
                    )
                confidence = candidate.get("confidence")
                relations.append(
                    {
                        "from": source,
                        "to": target,
                        "from_shot_id": source_event.get("shot_id"),
                        "to_shot_id": target_event.get("shot_id"),
                        "relation": str(candidate.get("relation") or "关联"),
                        "rationale": str(candidate.get("rationale") or ""),
                        "confidence": float(confidence) if isinstance(confidence, (int, float)) else None,
                        "status": "inference",
                        "evidence": evidence,
                    }
                )
            status = "estimated"
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"

    result = {
        "schema_version": "0.2",
        "project_id": project_id,
        "relations": relations,
        "summary": {
            "relation_count": len(relations),
            "event_count": len(events),
        },
        "source": provider.name,
        "status": status,
        "error": error,
        "disclaimer": "因果关系为基于镜头数据的分析推断，不代表导演真实意图。",
    }
    storage.save_json(project_dir / "causality.json", result)
    return result

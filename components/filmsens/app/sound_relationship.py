"""Sound source and sound-image relationships across shots.

Deterministic checks (crossing cuts, leading, continuation) are measured from
timecodes. Interpretive checks (on/off-screen source, sync, contrast,
complement, independent narrative line) use the configured text model and are
always marked as inference. Nothing is reported as fact without evidence.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from app.config import CONFIG
from app.models import get_provider

RELATION_KINDS = (
    "同步声",
    "画外音",
    "声音先行",
    "声音延续",
    "声音与画面形成反差",
    "声音与画面形成补充",
    "声音与画面形成独立叙事线索",
)

PROMPT = """你是声音设计分析助手。输入是若干镜头。对每个镜头判断声音来源与声画关系。
输出严格 JSON（无 Markdown 代码块），结构：
{"shots":[{"shot_id":"...","source":"...","has_offscreen_dialogue":false,"has_offscreen_music":false,"sync_with_action":"...","narrative_information":false,"relations":[],"rationale":"..."}, ...]}
每个镜头对象的字段定义：
{
  "source": "on_screen|off_screen|unknown",
  "has_offscreen_dialogue": true|false,
  "has_offscreen_music": true|false,
  "sync_with_action": "synchronized|asynchronous|unknown",
  "narrative_information": true|false,
  "relations": ["同步声","画外音","声音先行","声音延续","声音与画面形成反差","声音与画面形成补充","声音与画面形成独立叙事线索"],
  "rationale": "简要依据"
}
relations 只能从列出的项中选择。无法判断用 unknown / false / 空数组。只输出 JSON。"""


def _events(shot: Dict[str, Any]) -> List[Dict[str, Any]]:
    audio = shot.get("audio") or {}
    result: List[Dict[str, Any]] = []
    for kind in ("dialogue", "music", "sound_effects", "ambience"):
        for event in audio.get(kind) or []:
            if not isinstance(event, dict):
                continue
            item = dict(event)
            item["kind"] = kind
            result.append(item)
    return result


def _overlaps_cut(event: Dict[str, Any], shot: Dict[str, Any]) -> bool:
    end = float((shot.get("timecode") or {}).get("end") or 0)
    start = float(event.get("start") or 0)
    stop = float(event.get("end") or start)
    return start < end < stop


def measure_time_relations(shots: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Deterministic measurements from audio event and shot timecodes."""
    crossing: List[Dict[str, Any]] = []
    leading: List[Dict[str, Any]] = []
    continuation: List[Dict[str, Any]] = []
    by_id = {shot.get("shot_id"): shot for shot in shots}

    for shot in shots:
        shot_id = shot.get("shot_id")
        for event in _events(shot):
            if _overlaps_cut(event, shot):
                crossing.append(
                    {
                        "shot_id": shot_id,
                        "kind": event["kind"],
                        "start": event.get("start"),
                        "end": event.get("end"),
                        "cut_at": (shot.get("timecode") or {}).get("end"),
                        "evidence": {"shot_id": shot_id, "timecode": (shot.get("timecode") or {}).get("end_tc")},
                    }
                )
                next_id = None
                for index, candidate in enumerate(shots):
                    if candidate.get("shot_id") == shot_id and index + 1 < len(shots):
                        next_id = shots[index + 1].get("shot_id")
                        break
                if next_id and next_id in by_id:
                    continuation.append(
                        {
                            "from_shot_id": shot_id,
                            "to_shot_id": next_id,
                            "kind": event["kind"],
                            "until": event.get("end"),
                            "evidence": {"shot_id": next_id, "timecode": (by_id[next_id].get("timecode") or {}).get("start_tc")},
                        }
                    )
            start = float(event.get("start") or 0)
            shot_start = float((shot.get("timecode") or {}).get("start") or 0)
            if start < shot_start:
                leading.append(
                    {
                        "shot_id": shot_id,
                        "kind": event["kind"],
                        "start": start,
                        "shot_start": shot_start,
                        "evidence": {"shot_id": shot_id, "timecode": (shot.get("timecode") or {}).get("start_tc")},
                    }
                )

    return {
        "crossing_cuts": crossing,
        "sound_leading_image": leading,
        "continuation": continuation,
        "status": "measured",
        "note": "crossing/leading/continuation are measured from timecodes, not model inference",
    }


def infer_relations(
    shots: List[Dict[str, Any]], provider=None, config: Dict[str, Any] | None = None
) -> Dict[str, Any]:
    """Ask the text model for interpretive source and relation labels."""
    cfg = config or CONFIG
    provider = provider or get_provider(cfg)
    payload_shots = []
    for shot in shots:
        audio = shot.get("audio") or {}
        if not _events(shot):
            continue
        visual = shot.get("visual") or {}
        payload_shots.append(
            {
                "shot_id": shot.get("shot_id"),
                "description": visual.get("description"),
                "dialogue": [item.get("text") for item in audio.get("dialogue") or [] if item.get("text")],
                "music": [item.get("type") or item.get("description") for item in audio.get("music") or []],
                "sound_effects": [item.get("type") for item in audio.get("sound_effects") or []],
                "ambience": [item.get("type") for item in audio.get("ambience") or []],
            }
        )

    shot_by_id = {shot.get("shot_id"): shot for shot in shots}
    results: List[Dict[str, Any]] = [
        {
            "shot_id": item["shot_id"],
            "status": "unavailable",
            "source": "text_model",
            "error": None,
        }
        for item in payload_shots
    ]
    if not payload_shots:
        return {
            "shots": results,
            "status": "unavailable",
            "disclaimer": "声画关系为分析推断，不代表创作事实",
        }

    # One model call for all shots: avoids N sequential LLM requests.
    try:
        parsed = provider.analyze_text(
            json.dumps({"shots": payload_shots}, ensure_ascii=False), PROMPT
        )
        from app.models import OpenAICompatibleProvider

        data = (
            OpenAICompatibleProvider._parse_json(parsed)
            if isinstance(parsed, str)
            else parsed
        )
        returned = data.get("shots") if isinstance(data, dict) else None
        if not isinstance(returned, list):
            raise ValueError("model returned no shots array")
        by_shot = {
            str(item.get("shot_id")): item for item in returned if isinstance(item, dict)
        }
        for item in results:
            found = by_shot.get(item["shot_id"])
            if not found:
                continue
            shot = shot_by_id[item["shot_id"]]
            item.update(
                {
                    "status": "inference",
                    "sound_source": found.get("source"),
                    "has_offscreen_dialogue": bool(found.get("has_offscreen_dialogue")),
                    "has_offscreen_music": bool(found.get("has_offscreen_music")),
                    "sync_with_action": found.get("sync_with_action"),
                    "carries_narrative_information": bool(found.get("narrative_information")),
                    "relations": [r for r in (found.get("relations") or []) if r in RELATION_KINDS],
                    "rationale": found.get("rationale"),
                    "evidence": [
                        {
                            "shot_id": item["shot_id"],
                            "timecode": (shot.get("timecode") or {}).get("start_tc"),
                        }
                    ],
                }
            )
    except Exception as exc:
        for item in results:
            item["error"] = f"{type(exc).__name__}: {exc}"
    return {
        "shots": results,
        "status": "inference" if any(r["status"] == "inference" for r in results) else "unavailable",
        "disclaimer": "声画关系为分析推断，不代表创作事实",
    }


def build_sound_relationship(
    storage, project_id: str, provider=None, config: Dict[str, Any] | None = None
) -> Dict[str, Any]:
    project_dir = storage.require_project(project_id)
    shots = storage.load_json(project_dir / "shots.json", [])
    measured = measure_time_relations(shots)
    interpreted = infer_relations(shots, provider, config)
    report = {
        "schema_version": "0.2",
        "project_id": project_id,
        "measured": measured,
        "interpreted": interpreted,
        "summary": {
            "crossing_cuts": len(measured["crossing_cuts"]),
            "sound_leading": len(measured["sound_leading_image"]),
            "continuation": len(measured["continuation"]),
            "interpreted_shots": len(interpreted["shots"]),
        },
    }
    storage.save_json(project_dir / "sound_relationship.json", report)
    return report

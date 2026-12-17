"""Cross-shot character linking and character profiles."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from app.config import CONFIG
from app.models import OpenAICompatibleProvider, get_provider
from app.storage import ProjectStorage

CHARACTER_PROMPT = """你是电影视听分析助手。下面给出一部影片各镜头中视觉模型识别到的人物指称、镜头描述和时间码。
请把指向同一人物的指称归并成一个人物档案。严禁编造输入中没有出现的人物或特征。
输出严格 JSON，只保留必要字段，不要 Markdown 代码块：
{"characters":[{"name":"主名称","aliases":["其他指称"],"appearance":"外观或 unknown","positions":["画面位置"],"expressions":["表情"],"states":["状态或变化"],"shot_ids":["shot_id"],"confidence":0.0,"rationale":"简短依据"}]}
positions/expressions/states 只填写输入中有依据的内容，无依据用空数组。
只输出 JSON，不要解释。"""

MAX_SHOTS = 300
MAX_DESCRIPTION_CHARS = 240


def _normalize(value: str) -> str:
    return re.sub(r"[\s,，。、|/（）()]+", "", str(value or "")).lower()


def _heuristic_profiles(entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[str, Dict[str, Any]] = {}
    for entry in entries:
        for mention in entry.get("mentions", []):
            key = _normalize(mention)
            if not key:
                continue
            group = grouped.setdefault(
                key,
                {"name": str(mention), "aliases": [], "shot_ids": [], "confidence": 0.4},
            )
            if str(mention) not in group["aliases"]:
                group["aliases"].append(str(mention))
            if entry["shot_id"] not in group["shot_ids"]:
                group["shot_ids"].append(entry["shot_id"])
    return list(grouped.values())


def _parse_json(text: str) -> Dict[str, Any]:
    return OpenAICompatibleProvider._parse_json(text)


def build_character_profiles(storage: ProjectStorage, project_id: str) -> Dict[str, Any]:
    project_dir = storage.require_project(project_id)
    shots = storage.load_json(project_dir / "shots.json", [])
    shot_by_id = {shot.get("shot_id"): shot for shot in shots}
    entries = []
    for shot in shots[:MAX_SHOTS]:
        mentions = (shot.get("narrative") or {}).get("characters", [])
        if not mentions:
            continue
        tc = shot.get("timecode", {})
        entries.append(
            {
                "shot_id": shot.get("shot_id"),
                "timecode": tc.get("start_tc") or tc.get("start"),
                "mentions": mentions,
                "description": str((shot.get("visual") or {}).get("description") or "")[
                    :MAX_DESCRIPTION_CHARS
                ],
            }
        )

    provider = get_provider(CONFIG)
    status = "unavailable"
    source = provider.name
    error = None
    profiles: List[Dict[str, Any]] = []
    if entries:
        try:
            raw = provider.analyze_text(json.dumps(entries, ensure_ascii=False), CHARACTER_PROMPT)
            parsed = _parse_json(raw)
            profiles = parsed.get("characters", [])
            if not isinstance(profiles, list) or not profiles:
                raise ValueError("model returned no characters")
            status = "estimated"
        except Exception as exc:
            profiles = _heuristic_profiles(entries)
            status = "heuristic" if profiles else "unavailable"
            source = "heuristic_alias_match"
            error = f"{type(exc).__name__}: {exc}"

    characters = []
    alias_to_id: Dict[str, str] = {}
    for index, profile in enumerate(profiles, start=1):
        if not isinstance(profile, dict):
            continue
        shot_ids = [
            shot_id for shot_id in profile.get("shot_ids", []) if shot_id in shot_by_id
        ]
        if not shot_ids:
            continue
        character_id = f"char_{index:03d}"
        names = [profile.get("name", "")] + list(profile.get("aliases", []) or [])
        for name in names:
            key = _normalize(name)
            if key:
                alias_to_id[key] = character_id
        first = shot_by_id[shot_ids[0]].get("timecode", {})
        last = shot_by_id[shot_ids[-1]].get("timecode", {})

        def details_for(alias: str, field: str) -> List[str]:
            key = _normalize(alias)
            values = []
            for shot_id in shot_ids:
                for detail in (shot_by_id[shot_id].get("narrative") or {}).get("character_details", []):
                    if not isinstance(detail, dict) or _normalize(detail.get("description")) != key:
                        continue
                    value = detail.get(field)
                    if value and str(value) not in values:
                        values.append(str(value))
            return values

        positions = [str(v) for v in (profile.get("positions", []) or [])]
        expressions = [str(v) for v in (profile.get("expressions", []) or [])]
        states = [str(v) for v in (profile.get("states", []) or [])]
        for alias in names:
            if not alias:
                continue
            for field, target in (
                ("position", positions),
                ("expression", expressions),
                ("state", states),
            ):
                for value in details_for(alias, field):
                    if value not in target:
                        target.append(value)
        characters.append(
            {
                "character_id": character_id,
                "name": str(profile.get("name") or names[0] or character_id),
                "aliases": [str(a) for a in (profile.get("aliases", []) or [])],
                "appearance": str(profile.get("appearance") or "unknown"),
                "positions": positions,
                "expressions": expressions,
                "states": states,
                "shot_ids": shot_ids,
                "shot_count": len(shot_ids),
                "first_seen": first.get("start"),
                "first_seen_tc": first.get("start_tc"),
                "last_seen": last.get("end"),
                "last_seen_tc": last.get("end_tc"),
                "confidence": profile.get("confidence"),
                "rationale": str(profile.get("rationale") or ""),
                "source": source,
                "status": status,
                "evidence": [
                    {
                        "shot_id": shot_id,
                        "timecode": shot_by_id[shot_id].get("timecode", {}).get("start_tc")
                        or shot_by_id[shot_id].get("timecode", {}).get("start"),
                    }
                    for shot_id in shot_ids
                ],
            }
        )

    changed = False
    for shot in shots:
        narrative = shot.setdefault("narrative", {})
        linked = []
        for mention in narrative.get("characters", []):
            character_id = alias_to_id.get(_normalize(mention))
            if character_id and character_id not in linked:
                linked.append(character_id)
        if narrative.get("character_ids") != linked:
            narrative["character_ids"] = linked
            changed = True
    if changed:
        storage.save_json(project_dir / "shots.json", shots)

    result = {
        "schema_version": "0.2",
        "project_id": project_id,
        "characters": characters,
        "summary": {
            "character_count": len(characters),
            "linked_shots": sum(1 for shot in shots if (shot.get("narrative") or {}).get("character_ids")),
        },
        "source": source,
        "status": status,
        "error": error,
    }
    storage.save_json(project_dir / "characters.json", result)
    return result

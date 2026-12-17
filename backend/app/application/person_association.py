"""人物检测与跨 Shot 身份关联的提示词与聚合策略（PRD FR-024/FR-025）。

策略要点（吸收 CI-EVAL-002 TEST-C 教训）：
-   检测：每帧单独调用（单图，无索引错配问题），只产出**可见描述**（观察）；
-   关联：两帧成对比较，只凭面部/视觉证据判定 same/different/unknown；
-   聚合：保守——仅当 same 且 confidence ≥ MERGE_THRESHOLD 才合并；
    unknown / 低置信一律不合并，记录为 unknown/uncertain 观察。
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable
from uuid import UUID

from app.domain.modeling import ModelExecutionError

MERGE_THRESHOLD = 0.8

PERSON_DETECT_PROMPT = """List every person visible in this single image.
For each person give a precise VISUAL-ONLY description: hair, facial hair, apparent age,
clothing, position in frame, pose, what they are doing.
If only a body part is visible and the person cannot be identified (e.g. a hand), list it
with "identifiable": false. If no person is visible at all, return an empty list.
Do NOT infer identity, relationships, or mental states. Describe only what is visible.
Respond with a single JSON object only:
{"persons": [{"description": "...", "identifiable": true, "confidence": 0.0}]}"""

IDENTITY_COMPARE_PROMPT = """Image 1 (timestamp {t1}s) and Image 2 (timestamp {t2}s) are two frames
from the same video. Each image contains exactly one person to compare.
Decide whether the two images show the SAME person identity.
Rules:
- Base the decision ONLY on facial/visual evidence (facial features, distinguishing marks,
  visible skin/hair characteristics).
- Similar clothing, gender, age, location or role is NOT sufficient evidence for "same".
- If the evidence is insufficient (obscured face, low resolution, only partial view),
  answer "unknown" instead of guessing.
Respond with a single JSON object only:
{{"decision": "same"|"different"|"unknown", "confidence": 0.0, "basis": "..."}}"""

_COMPARE_RE = re.compile(r"\{.*\}", re.DOTALL)


@dataclass
class PersonMention:
    """单帧中检测到的人物（观察层）。"""

    shot_id: UUID
    shot_index: int
    timestamp_us: int
    description: str
    identifiable: bool
    confidence: float | None
    frame_uri: str
    evidence_id: UUID | None = None


@dataclass
class Cluster:
    entity_name: str
    members: list[PersonMention] = field(default_factory=list)
    exemplar: PersonMention | None = None


def extract_json(text: str) -> dict[str, Any]:
    m = _COMPARE_RE.search(text)
    if not m:
        raise ModelExecutionError(f"输出中找不到 JSON: {text[:200]}")
    return json.loads(m.group(0))


def parse_detections(text: str) -> list[dict[str, Any]]:
    payload = extract_json(text)
    persons = payload.get("persons")
    if not isinstance(persons, list):
        raise ModelExecutionError(f"persons 字段缺失或类型错误: {payload}")
    return persons


def parse_comparison(text: str) -> dict[str, Any]:
    payload = extract_json(text)
    decision = payload.get("decision")
    if decision not in ("same", "different", "unknown"):
        raise ModelExecutionError(f"非法 decision: {decision}")
    try:
        conf = float(payload.get("confidence", 0.0))
    except (TypeError, ValueError):
        conf = 0.0
    return {
        "decision": decision,
        "confidence": max(0.0, min(1.0, conf)),
        "basis": str(payload.get("basis", "")),
    }


def should_merge(comparison: dict[str, Any]) -> bool:
    return (
        comparison["decision"] == "same"
        and comparison["confidence"] >= MERGE_THRESHOLD
    )


def cluster_mentions(
    mentions: list[PersonMention],
    compare_fn,
    progress_fn: Callable[[int, int], None] | None = None,
) -> tuple[list[Cluster], list[dict[str, Any]]]:
    """在线保守聚合：每个新 mention 与既有簇的 exemplar 成对比较。

    compare_fn(m1, m2) -> {"decision", "confidence", "basis"}。
    返回 (clusters, comparisons)；comparisons 保留全部判定供观察记录。
    """
    clusters: list[Cluster] = []
    comparisons: list[dict[str, Any]] = []
    total = len(mentions)
    for position, mention in enumerate(mentions, start=1):
        if not mention.identifiable:
            if progress_fn is not None:
                progress_fn(position, total)
            continue
        placed = False
        for cluster in clusters:
            comparison = compare_fn(mention, cluster.exemplar)
            comparison["mention_shot_index"] = mention.shot_index
            comparison["exemplar_shot_index"] = cluster.exemplar.shot_index
            comparison["cluster"] = cluster.entity_name
            comparisons.append(comparison)
            if should_merge(comparison):
                cluster.members.append(mention)
                placed = True
                break
            # same 但低置信 / unknown：不合并，继续尝试其他簇
        if not placed:
            name = f"Person-{chr(ord('A') + len(clusters))}"
            clusters.append(Cluster(entity_name=name, members=[mention], exemplar=mention))
        if progress_fn is not None:
            progress_fn(position, total)
    return clusters, comparisons

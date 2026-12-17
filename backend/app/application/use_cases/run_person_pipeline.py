"""Visual-only 人物 Pipeline（PRD Phase 5）。

对既有 Shot 分析 Run 的代表帧执行：
1.  单帧人物检测（观察，observed）→ Evidence + Observation
2.  跨 Shot 成对身份比较（推断，inferred / unknown）
3.  保守聚合 → Entity + EntityOccurrence

纯视觉：输入仅为帧图片，不接触音频（PRD 验收"纯视觉分析不依赖音频"）。
身份判断可追溯：每个观察/推断都挂证据帧与 model_execution_id。
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from uuid import UUID

from app.application.person_association import (
    IDENTITY_COMPARE_PROMPT,
    PERSON_DETECT_PROMPT,
    Cluster,
    PersonMention,
    cluster_mentions,
    parse_comparison,
    parse_detections,
)
from app.application.ports import VideoUnderstandingPort
from app.application.use_cases.run_model_execution import run_image_analysis
from app.domain.entities import Entity, EntityOccurrence, EpistemicStatus, Evidence, Observation
from app.domain.modeling import ImageAnalysisConfig
from app.domain.timeline import Frame, Shot


@dataclass
class PersonPipelineResult:
    mentions: list[PersonMention] = field(default_factory=list)
    clusters: list[Cluster] = field(default_factory=list)
    comparisons: list[dict[str, Any]] = field(default_factory=list)
    entities: list[Entity] = field(default_factory=list)
    occurrences: list[EntityOccurrence] = field(default_factory=list)
    observations: list[Observation] = field(default_factory=list)
    detect_calls: int = 0
    compare_calls: int = 0
    cancelled: bool = False


def run_person_pipeline(
    *,
    run_id: UUID,
    project_id: UUID,
    media_asset_id: UUID,
    shots: list[Shot],
    frames_by_shot: dict[UUID, Frame],
    port: VideoUnderstandingPort,
    exec_repo: Any,
    evidence_repo: Any,
    observation_repo: Any,
    entity_repo: Any,
    occurrence_repo: Any,
    output_dir: Path,
    config: ImageAnalysisConfig | None = None,
    compare_fn: Callable[[PersonMention, PersonMention], dict] | None = None,
    cancel_event: Any | None = None,
    commit_fn: Any | None = None,
    progress_fn: Callable[[str, int, int], None] | None = None,
) -> PersonPipelineResult:
    cfg = config or ImageAnalysisConfig(max_new_tokens=512)
    result = PersonPipelineResult()

    def report(phase: str, completed: int, total: int) -> None:
        if progress_fn is not None:
            progress_fn(phase, completed, total)

    # ---- 阶段 1：单帧人物检测（观察） ----
    ordered = sorted(shots, key=lambda s: s.index)
    report("person_detection", 0, len(ordered))
    for shot_number, shot in enumerate(ordered, start=1):
        if cancel_event is not None and cancel_event.is_set():
            result.cancelled = True
            return result
        frame = frames_by_shot.get(shot.id)
        if frame is None:
            report("person_detection", shot_number, len(ordered))
            continue
        outcome = run_image_analysis(
            exec_repo=exec_repo,
            port=port,
            image_uris=[frame.image_uri],
            prompt=PERSON_DETECT_PROMPT,
            config=cfg,
            output_dir=output_dir,
            analysis_run_id=run_id,
        )
        result.detect_calls += 1
        evidence = evidence_repo.add(Evidence(
            media_asset_id=media_asset_id,
            evidence_type="frame",
            start_us=frame.timestamp_us,
            end_us=frame.timestamp_us,
            frame_uri=frame.image_uri,
            source_description=f"shot {shot.index} 代表帧",
        ))
        try:
            persons = parse_detections(outcome.raw_text)
        except Exception:
            persons = []

        for person in persons:
            description = str(person.get("description", "")).strip() or "person visible"
            identifiable = bool(person.get("identifiable", True))
            conf = person.get("confidence")
            mention = PersonMention(
                shot_id=shot.id,
                shot_index=shot.index,
                timestamp_us=frame.timestamp_us,
                description=description,
                identifiable=identifiable,
                confidence=float(conf) if isinstance(conf, (int, float)) else None,
                frame_uri=frame.image_uri,
                evidence_id=evidence.id,
            )
            result.mentions.append(mention)
            result.observations.append(observation_repo.add(Observation(
                analysis_run_id=run_id,
                target_type="shot",
                target_id=shot.id,
                category="person_appearance",
                content=description,
                confidence=mention.confidence,
                evidence_ids=[evidence.id],
                model_execution_id=outcome.execution.id,
                epistemic_status=EpistemicStatus.observed,
            )))
        if commit_fn:
            commit_fn()
        report("person_detection", shot_number, len(ordered))

    # ---- 阶段 2：成对身份比较 + 保守聚合 ----
    def _default_compare(m1: PersonMention, m2: PersonMention) -> dict:
        prompt = IDENTITY_COMPARE_PROMPT.format(
            t1=round(m1.timestamp_us / 1e6, 2), t2=round(m2.timestamp_us / 1e6, 2)
        )
        outcome = run_image_analysis(
            exec_repo=exec_repo,
            port=port,
            image_uris=[m1.frame_uri, m2.frame_uri],
            prompt=prompt,
            config=cfg,
            output_dir=output_dir,
            analysis_run_id=run_id,
        )
        result.compare_calls += 1
        comparison = parse_comparison(outcome.raw_text)
        comparison["model_execution_id"] = str(outcome.execution.id)
        return comparison

    comparator = compare_fn or _default_compare
    report("person_clustering", 0, len(result.mentions))
    clusters, comparisons = cluster_mentions(
        result.mentions,
        comparator,
        progress_fn=lambda completed, total: report("person_clustering", completed, total),
    )
    result.clusters = clusters
    result.comparisons = comparisons

    # ---- 阶段 3：持久化 Entity / Occurrence / 关联观察 ----
    report("person_persisting", 0, max(1, len(clusters)))
    for cluster_number, cluster in enumerate(clusters, start=1):
        entity = entity_repo.add(Entity(
            project_id=project_id,
            entity_type="person",
            canonical_name=cluster.entity_name,
            description=cluster.exemplar.description if cluster.exemplar else None,
            attributes_json={
                "detection_count": len(cluster.members),
                "shot_indexes": [m.shot_index for m in cluster.members],
            },
        ))
        result.entities.append(entity)
        for member in cluster.members:
            shot = next(s for s in shots if s.id == member.shot_id)
            result.occurrences.append(occurrence_repo.add(EntityOccurrence(
                entity_id=entity.id,
                analysis_run_id=run_id,
                start_us=shot.start_us,
                end_us=shot.end_us,
                shot_id=shot.id,
                confidence=member.confidence,
                evidence_ids=[member.evidence_id] if member.evidence_id else [],
            )))
            if member is cluster.exemplar:
                continue
            # 合并依据 = 与 exemplar 的比较结论（推断）
            match = next(
                (c for c in comparisons
                 if c.get("mention_shot_index") == member.shot_index
                 and c.get("exemplar_shot_index") == cluster.exemplar.shot_index
                 and c.get("cluster") == cluster.entity_name),
                None,
            )
            evidence_ids = [e for e in (member.evidence_id, cluster.exemplar.evidence_id) if e]
            result.observations.append(observation_repo.add(Observation(
                analysis_run_id=run_id,
                target_type="entity",
                target_id=entity.id,
                category="person_identity_link",
                content=(
                    f"shot {member.shot_index} 与 {cluster.entity_name} 原型"
                    f"（shot {cluster.exemplar.shot_index}）判定为同一人："
                    f"{(match or {}).get('basis', 'merged')}"
                ),
                confidence=(match or {}).get("confidence"),
                evidence_ids=evidence_ids,
                model_execution_id=UUID((match or {}).get("model_execution_id"))
                if (match or {}).get("model_execution_id") else None,
                epistemic_status=EpistemicStatus.inferred,
            )))
        report("person_persisting", cluster_number, max(1, len(clusters)))

    for comparison in comparisons:
        if comparison["decision"] == "unknown" or (
            comparison["decision"] == "same" and not (
                comparison["confidence"] >= 0.8
            )
        ):
            mention = next(
                m for m in result.mentions if m.shot_index == comparison["mention_shot_index"]
            )
            result.observations.append(observation_repo.add(Observation(
                analysis_run_id=run_id,
                target_type="shot",
                target_id=mention.shot_id,
                category="person_identity_link",
                content=(
                    f"与 shot {comparison['exemplar_shot_index']}（{comparison['cluster']}）"
                    f"身份比较 {comparison['decision']}（confidence={comparison['confidence']:.2f}）："
                    f"{comparison['basis']}"
                ),
                confidence=comparison.get("confidence"),
                evidence_ids=[e for e in (mention.evidence_id,) if e],
                epistemic_status=(
                    EpistemicStatus.unknown
                    if comparison["decision"] == "unknown"
                    else EpistemicStatus.uncertain
                ),
            )))

    return result

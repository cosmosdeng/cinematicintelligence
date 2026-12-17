"""导出服务（PRD FR-065/FR-066/FR-067，页面 D）。

导出内容与界面审阅状态一致：include_unreviewed=False 时过滤
review_status=unreviewed 的观察/推断；corrected 内容附带人工修订文本，
原始模型结果同时保留（标注 source=model/human）。
"""

import csv
import io
import json
from pathlib import Path
from typing import Any
from uuid import UUID
from app.naming import UNDERSTANDING_COMPONENT


def _obs_entry(obs, annotations_by_obs) -> dict[str, Any]:
    anns = annotations_by_obs.get(obs.id, [])
    latest = anns[-1] if anns else None
    return {
        "id": str(obs.id),
        "category": obs.category,
        "epistemic_status": obs.epistemic_status.value,
        "review_status": obs.review_status.value,
        "content_model": obs.content,
        "content_human": latest.corrected_content if latest and latest.corrected_content else None,
        "confidence": obs.confidence,
        "evidence_ids": [str(e) for e in obs.evidence_ids],
        "model_execution_id": str(obs.model_execution_id) if obs.model_execution_id else None,
        "annotations": [
            {
                "id": str(a.id), "action": a.action.value,
                "corrected_content": a.corrected_content,
                "note": a.note, "author": a.author,
                "created_at": a.created_at.isoformat(),
            }
            for a in anns
        ],
    }


def build_export_json(
    *,
    run,
    media,
    shots: list,
    scenes: list,
    sequences: list,
    observations: list,
    annotations: list,
    entities: list,
    occurrences: list,
    include_unreviewed: bool = True,
    transcription=None,
) -> dict[str, Any]:
    annotations_by_obs: dict[UUID, list] = {}
    for a in annotations:
        annotations_by_obs.setdefault(a.observation_id, []).append(a)

    filtered = [
        o for o in observations
        if include_unreviewed or o.review_status != "unreviewed"
    ]
    return {
        "exported_by": "cinematic-intelligence",
        "understanding_engine": UNDERSTANDING_COMPONENT,
        "include_unreviewed": include_unreviewed,
        "analysis_run": {
            "id": str(run.id),
            "status": run.status,
            "pipeline_version": run.pipeline_version,
            "model_manifest": run.model_manifest,
            "config_json": run.config_json,
        },
        "media": {
            "id": str(media.id),
            "filename": media.filename,
            "duration_us": media.duration_us,
            "width": media.width,
            "height": media.height,
            "video_codec": media.video_codec,
            "audio_codec": media.audio_codec,
        },
        "scenes": [
            {"id": str(s.id), "index": s.index, "start_us": s.start_us, "end_us": s.end_us}
            for s in scenes
        ],
        "shots": [
            {
                "id": str(s.id), "index": s.index,
                "start_us": s.start_us, "end_us": s.end_us,
                "duration_us": s.duration_us,
                "shot_type": s.shot_type, "camera_angle": s.camera_angle,
                "camera_movement": s.camera_movement,
                "composition": s.composition_json,
                "color_analysis": s.color_analysis_json,
                "review_status": s.review_status.value,
            }
            for s in sorted(shots, key=lambda x: x.index)
        ],
        "sequences": [
            {
                "index": s.index, "label": s.label,
                "start_us": s.start_us, "end_us": s.end_us,
                "shot_indexes": [
                    sh.index for sh in sorted(shots, key=lambda x: x.index)
                    if sh.start_us >= s.start_us and sh.start_us < s.end_us
                ],
            }
            for s in sequences
        ],
        "entities": [
            {"id": str(e.id), "canonical_name": e.canonical_name,
             "description": e.description, "entity_type": e.entity_type}
            for e in entities
        ],
        "entity_occurrences": [
            {"id": str(o.id), "entity_id": str(o.entity_id),
             "shot_id": str(o.shot_id) if o.shot_id else None,
             "start_us": o.start_us, "end_us": o.end_us,
             "confidence": o.confidence}
            for o in occurrences
        ],
        "observations": [_obs_entry(o, annotations_by_obs) for o in filtered],
        "annotation_count": len(annotations),
        "transcription": (
            transcription.model_dump(mode="json") if transcription is not None else None
        ),
    }


def build_export_csv(shots: list) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "shot_index", "start_us", "end_us", "duration_us",
        "shot_type", "camera_angle", "camera_movement", "review_status",
    ])
    for s in sorted(shots, key=lambda x: x.index):
        writer.writerow([
            s.index, s.start_us, s.end_us, s.duration_us,
            s.shot_type, s.camera_angle, s.camera_movement, s.review_status.value,
        ])
    return buf.getvalue()


def build_export_markdown(data: dict[str, Any]) -> str:
    """由导出 JSON 渲染 Markdown（与界面审阅状态一致）。"""
    run = data["analysis_run"]
    media = data["media"]
    lines = [
        f"# 分析导出：{media['filename']}",
        "",
        f"- Run：`{run['id']}`（{run['status']}，pipeline {run['pipeline_version']}）",
        f"- 模型清单：`{json.dumps(run['model_manifest'], ensure_ascii=False)}`",
        f"- 包含未审阅：{'是' if data['include_unreviewed'] else '否'}",
        f"- 时长：{media['duration_us']/1e6:.2f}s  {media['width']}×{media['height']}",
        "",
        "## Sequence",
        "",
    ]
    for seq in data["sequences"]:
        lines.append(f"- {seq['index'] + 1}. **{seq['label']}** shots {seq.get('shot_indexes', [])}")
    lines += ["", "## Shots", ""]
    for s in data["shots"]:
        lines.append(
            f"- Shot {s['index']}（{s['start_us']/1e6:.2f}–{s['end_us']/1e6:.2f}s）"
            f"：{s['shot_type'] or '?'}/{s['camera_angle'] or '?'}，运镜 {s['camera_movement'] or '?'}"
        )
    tx = data.get("transcription")
    lines += ["", "## 对白转写（上游证据，非视觉观察）", ""]
    if not tx:
        lines.append("- 无")
    else:
        lines.append(
            f"- 状态：{tx['status']}；语言：{tx.get('language') or '?'}；"
            f"模型：{tx.get('model') or '?'}；来源：{tx.get('source') or '?'}"
        )
        if not tx.get("segments"):
            lines.append("- 无对白片段")
        for seg in tx.get("segments", []):
            text = str(seg.get("text", "")).replace("\n", " ")
            lines.append(
                f"- [{seg['start_us']/1e6:.2f}–{seg['end_us']/1e6:.2f}s] {text}"
            )
    lines += ["", "## Entities", ""]
    for e in data["entities"]:
        lines.append(f"- {e['canonical_name']}：{e['description'] or ''}")
    lines += ["", "## 观察与推断", ""]
    for o in data["observations"]:
        mark = {"observed": "【观察】", "inferred": "【推断】",
                "unknown": "【未知】", "uncertain": "【不确定】"}.get(o["epistemic_status"], "")
        review = f"（审阅：{o['review_status']}）" if o["review_status"] != "unreviewed" else ""
        text = o["content_human"] or o["content_model"]
        src = "（人工修订）" if o["content_human"] else ""
        lines.append(f"- {mark} [{o['category']}] {text}{src}{review}")
        if o["content_human"]:
            lines.append(f"  - 原始模型内容：{o['content_model']}")
    lines += [
        "",
        "---",
        f"*导出自 run {run['id']}；原始模型结果完整保留。*",
    ]
    return "\n".join(lines)

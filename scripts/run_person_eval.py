"""Phase 5 人物关联评估：对既有 Shot 分析 Run 执行 Visual-only Pipeline，
对照人工真值统计误关联 / 漏关联 / 成对准确率。

真值（test.mov，2026-12-11 逐帧目视复核，见 docs/MODEL_EVALUATION.md）：
-   shot 3,5,7,9,11,13 = 络腮胡男子（GT-P1）
-   shot 4,6,8,10,12,14 = 金发圣职者（GT-P2）
-   其余 shot 无（可识别）人物

用法：
.venv/bin/python scripts/run_person_eval.py \
    --run-id 613f2e0c-5dec-4dee-8208-984e2e358d4e
"""

import argparse
import itertools
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from uuid import UUID  # noqa: E402

from app.application.use_cases.run_person_pipeline import run_person_pipeline  # noqa: E402
from app.domain.timeline import Frame  # noqa: E402
from app.infrastructure.database.base import get_session_factory  # noqa: E402
from app.infrastructure.database.models import FrameORM  # noqa: E402
from app.infrastructure.database.repositories import (  # noqa: E402
    SqlAlchemyAnalysisRunRepository,
    SqlAlchemyEntityRepository,
    SqlAlchemyEvidenceRepository,
    SqlAlchemyMediaRepository,
    SqlAlchemyModelExecutionRepository,
    SqlAlchemyObservationRepository,
    SqlAlchemyOccurrenceRepository,
    SqlAlchemyTimelineRepository,
)
from app.infrastructure.models.wemm_adapter import get_shared_adapter  # noqa: E402

GT = {
    3: "GT-P1", 5: "GT-P1", 7: "GT-P1", 9: "GT-P1", 11: "GT-P1", 13: "GT-P1",
    4: "GT-P2", 6: "GT-P2", 8: "GT-P2", 10: "GT-P2", 12: "GT-P2", 14: "GT-P2",
}

OUT = PROJECT_ROOT / "tests/evaluation/person_association_metrics.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    run_id = UUID(args.run_id)

    session = get_session_factory()()
    try:
        run = SqlAlchemyAnalysisRunRepository(session).get(run_id)
        if run is None:
            raise SystemExit(f"run 不存在: {run_id}")
        media = SqlAlchemyMediaRepository(session).get(run.media_asset_id)
        timeline = SqlAlchemyTimelineRepository(session)
        shots = timeline.list_shots(run_id)
        frames_by_shot = {}
        for shot in shots:
            if shot.representative_frame_id:
                row = session.get(FrameORM, shot.representative_frame_id)
                if row:
                    frames_by_shot[shot.id] = Frame(
                        id=row.id, shot_id=row.shot_id,
                        timestamp_us=row.timestamp_us, image_uri=row.image_uri,
                    )
        print(f"run={run_id}  shots={len(shots)}  project={media.project_id}")

        result = run_person_pipeline(
            run_id=run_id,
            project_id=media.project_id,
            media_asset_id=media.id,
            shots=shots,
            frames_by_shot=frames_by_shot,
            port=get_shared_adapter(),
            exec_repo=SqlAlchemyModelExecutionRepository(session),
            evidence_repo=SqlAlchemyEvidenceRepository(session),
            observation_repo=SqlAlchemyObservationRepository(session),
            entity_repo=SqlAlchemyEntityRepository(session),
            occurrence_repo=SqlAlchemyOccurrenceRepository(session),
            output_dir=PROJECT_ROOT / "data/model_outputs",
        )
        session.commit()
    finally:
        session.close()

    # ---- 汇总检测与聚类 ----
    shot_by_id = {s.id: s for s in shots}
    print(f"\n检测调用 {result.detect_calls} 次，比较调用 {result.compare_calls} 次")
    print(f"人物 mention {len(result.mentions)} 个，实体 {len(result.entities)} 个")
    for cluster in result.clusters:
        idxs = [m.shot_index for m in cluster.members]
        print(f"  {cluster.entity_name}: shots {idxs}")

    # ---- 成对评估（仅真值中有人物的 shot） ----
    mention_by_shot = {m.shot_index: m for m in result.mentions if m.identifiable}
    pred_of = {}
    for cluster in result.clusters:
        for m in cluster.members:
            pred_of[m.shot_index] = cluster.entity_name

    eval_shots = [i for i in sorted(set(list(GT) + list(pred_of)))]
    # 一对 shot 的真值/预测同一性；检测遗漏（pred 缺失）计为漏关联
    tp = tn = fp = fn = missed_detect = 0
    detail = []
    for a, b in itertools.combinations(eval_shots, 2):
        gt_same = GT.get(a) is not None and GT.get(a) == GT.get(b)
        if a not in pred_of or b not in pred_of:
            if a in GT and b in GT:
                missed_detect += 1
                detail.append({"pair": [a, b], "gt": "same" if gt_same else "different",
                               "pred": "missed_detection"})
            continue
        pred_same = pred_of[a] == pred_of[b]
        if gt_same and pred_same:
            tp += 1
        elif not gt_same and not pred_same:
            tn += 1
        elif not gt_same and pred_same:
            fp += 1  # 误关联
        else:
            fn += 1  # 漏关联
        detail.append({"pair": [a, b], "gt": "same" if gt_same else "different",
                       "pred": "same" if pred_same else "different"})

    total = tp + tn + fp + fn
    metrics = {
        "run_id": str(run_id),
        "detect_calls": result.detect_calls,
        "compare_calls": result.compare_calls,
        "mentions_identifiable": len(mention_by_shot),
        "clusters": {c.entity_name: [m.shot_index for m in c.members] for c in result.clusters},
        "pairwise": {"tp": tp, "tn": tn, "fp_mis_association": fp, "fn_missed_association": fn},
        "pairwise_accuracy": round((tp + tn) / total, 3) if total else None,
        "pairs_with_missed_detection": missed_detect,
        "unknown_comparisons": sum(1 for c in result.comparisons if c["decision"] == "unknown"),
        "comparisons": result.comparisons,
        "pair_detail": detail,
    }
    OUT.write_text(json.dumps(metrics, ensure_ascii=False, indent=1))
    print(f"\n成对: TP={tp} TN={tn} 误关联={fp} 漏关联={fn} "
          f"（另有 {missed_detect} 对因检测缺失跳过）")
    print(f"pairwise_accuracy = {metrics['pairwise_accuracy']}")
    print(f"unknown 比较 {metrics['unknown_comparisons']} 次")
    print(f"指标已写入 {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

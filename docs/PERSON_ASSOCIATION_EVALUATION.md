# PERSON_ASSOCIATION_EVALUATION — 人物关联评估报告（CI-EVAL-003）

-   对应：PRD Phase 5（纯视觉分析与人物关联）、FR-024/FR-025
-   日期：2026-12-11；素材 `tests/fixtures/media/test.mov`（run
    `613f2e0c-5dec-4dee-8208-984e2e358d4e`，16 shots）
-   复现：`.venv/bin/python scripts/run_person_eval.py --run-id <id>`
-   产物：`tests/evaluation/person_association_metrics.json`、DB 实体/出现/观察记录

> 严格区分 **[事实]** 与 **[推断]**。指标 n=1 素材单次运行。

------------------------------------------------------------------------

## 1. 策略设计（吸收 CI-EVAL-002 TEST-C 教训）

TEST-C（Sprint 4）中 2B 多图一次性聚类出现**帧索引互换**（pairwise 0.40）。
Phase 5 改为工程化三段式（`backend/app/application/person_association.py`）：

1.  **单帧检测**（观察）：每 Shot 代表帧单独调用，只输出可见人物描述，
    不做任何身份判断 → `Observation(epistemic_status=observed)` + 帧证据；
2.  **成对比较**（推断）：两帧一次调用，仅凭面部/视觉证据判定
    `same / different / unknown`，明确规则"衣着/性别/年龄/场景相似不构成
    same 证据"；
3.  **保守聚合**：仅当 `same` 且 `confidence ≥ 0.8` 才合并；`unknown` 与
    低置信一律不合并并落 `Observation(epistemic_status=unknown/uncertain)`。

观察与推断分开存储（PRD Phase 5 步骤 9）：人物外观=observed，
跨 Shot 身份=inferred，证据不足=unknown/uncertain，均挂证据帧与
model_execution_id（可追溯）。

## 2. 真值（2026-12-11 逐帧目视复核）

-   GT-P1（络腮胡男子）：shots 3,5,7,9,11,13
-   GT-P2（金发圣职者）：shots 4,6,8,10,12,14
-   shots 0/1/15 无可识别人物；shot 2 仅手部（干扰项）

## 3. [事实] 结果

-   检测 16 次 + 成对比较 16 次；可识别 mention 12 个，手部干扰 mention
    1 个（未建实体，观察保留）
-   **聚类结果与真值完全一致**：
    -   Person-A = shots [3,5,7,9,11,13]（=GT-P1）
    -   Person-B = shots [4,6,8,10,12,14]（=GT-P2）
-   成对指标（真值有人物的 shot 对）：**TP=30 TN=36 误关联=0 漏关联=0，
    pairwise accuracy = 1.000**
-   比较依据均为面部特征陈述（如 "identical facial features"、
    "blond hair vs grey beard"），置信度 0.9–0.95
-   unknown 比较 0 次（本片人物帧均清晰可判）
-   手部干扰帧：未被赋予实体 ✓（不把非人物证据当身份）

## 4. 与 TEST-C（多图直接聚类）对比 [事实]

| 方式 | 同素材 pairwise | 误关联 | 索引错配 |
| --- | --- | --- | --- |
| TEST-C 多图一次聚类（CI-EVAL-002） | 0.40 | 3 对 | 有（2↔3 互换） |
| Phase 5 单帧检测+成对比较+保守聚合 | **1.000** | **0** | 无 |

**[推断]** 工程化的"分而治之"（单帧检测避免索引混淆、成对比较聚焦面部
证据、阈值拒绝弱证据）在本素材上显著优于多图直接聚类。代价是调用次数
增多（本例 32 次 vs 3 次），换来了可追溯的证据链与可控的错误边界。

## 5. 验收核对（PRD Phase 5）

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| 纯视觉分析不依赖音频 | ✓ | 输入仅为代表帧图片（analyze_images），全程未接触音轨 |
| 人物身份判断可追溯 | ✓ | 每条观察/推断挂证据帧 + model_execution_id；成对比较保留 basis |
| 证据不足时可返回 unknown | ✓（机制） | 单元测试覆盖（unknown/低置信不合并并落 unknown 观察）；本片未触发 |
| 不把描述相似直接等同身份相同 | ✓ | 比较提示明文禁止；聚合阈值 0.8；本片 0 误关联 |

## 6. 局限 [推断]

-   n=1 素材、2 人、车内正反打场景；对遮挡脸、侧脸、远景、多人同框、
    换装等情形**未测**；
-   本片比较全部落在 0.9–0.95 高置信区间，**拒绝机制未经真实弱证据检验**
    （仅单元测试验证）；
-   调用成本随人数线性增长（在线聚合每人对每簇至多 1 次比较）；
-   canonical_name 为自动命名（Person-A/B），人工命名/修订在 Phase 7 审阅
    流程中处理。

## 7. 交付物索引

-   Visual-only Pipeline：`backend/app/application/use_cases/run_person_pipeline.py`
-   关联策略：`backend/app/application/person_association.py`
-   实体模型：`backend/app/domain/entities.py`（Entity / EntityOccurrence /
    Evidence / Observation，迁移 `c142ae723b96`）
-   API：`POST /api/analysis-runs/{id}/person-analysis`、
    `GET /api/analysis-runs/{id}/entities|entity-occurrences|observations`、
    `GET /api/shots/{id}/evidence`
-   测试：`backend/tests/test_person_association.py`、
    `test_person_pipeline.py`（12 项，无 GPU 即可跑）

# CINEMATIC_QUALITY — Phase 6 质量报告（CI-EVAL-004）

-   素材：`tests/fixtures/media/test.mov`（run `613f2e0c-…`，16 shots）
-   运行：2026-12-11，RTX 4090，18 次模型调用 + 确定性计算
-   产物：`data/model_outputs/cinematic/<run_id>/report.md`、`bundle.json`、
    Shot 字段回填、32 条 Observation、5 条 Sequence
-   评估标准：`docs/CINEMATIC_ANALYSIS.md` 各能力"人工评估标准"

> **[事实]** 为实测值/抽查结果；**[推断]** 为判断。n=1 素材单次运行。

------------------------------------------------------------------------

## 1. 能力覆盖与运行

| 能力 | 实现 | 本次输出 | 状态 |
| --- | --- | --- | --- |
| 构图/景别/视角 | 模型×16 | 16/16 镜头档案 | 完成 |
| 色彩 | 像素统计×16 + 模型印象 | 16/16 | 完成 |
| 摄影机/主体运动 | 模型×1（视频） | 4 个时间段 | 完成 |
| 剪辑节奏/时长 | 确定性 | accelerating（mean 4.02s） | 完成 |
| 转场分类 | 确定性（score 规则） | 13 硬切 + 2 软切候选 | 完成 |
| 声音事件 | 模型×1（音频） | 11 事件 | 完成 |
| 声画关系 | 确定性对齐 | 11 关系（source_visible=unknown） | 完成 |
| 行动/情绪时间线 | 双层情绪 | 16 条 | 完成 |
| Sequence 聚合 | setting 归一 + 连续性 | 5 段 | 完成 |
| 整片报告 | 模板渲染 | report.md | 完成 |

## 2. 抽查结果（对照目视真值）

### 景别/视角/动作 **[事实]**

| Shot | 模型输出 | 目视核对 | 判定 |
| --- | --- | --- | --- |
| 0 航拍公路 | extreme_wide / high；"vehicle traveling along winding road" | 航拍远景俯角、路上有车 | ✓ |
| 2 念珠特写 | close_up / eye_level；"hand holding beads" | 特写手部念珠 | ✓ |
| 3 司机 | medium / eye_level；"driving or looking out window" | 车内中景 | ✓ |
| 15 航拍海岸 | wide / high；action "none" | 远景俯角（有车入画后转海面） | ✓（动作描述偏弱） |

### 情绪双层（FR-052）**[事实]**

-   shot 2：observable="neutral posture, hand gripping beads"（无心理词）；
    inferred="possibly contemplative or focused"（带不确定措辞）✓
-   shot 3：observable="neutral, focused gaze"；inferred="possibly attentive
    or contemplative" ✓
-   抽查样本均符合"推断必带不确定措辞"规则。

### 色彩交叉验证 **[事实]**

| Shot | 模型印象 | 像素统计 | 判定 |
| --- | --- | --- | --- |
| 0 | 绿色山丘+蓝色海面 | lum 64.5, warmth +0.02 | 一致 |
| 2 | "warm tones on hand" | lum 84.2, **warmth +0.011（近中性）** | **分歧**：印象指局部暖色，统计为全帧均值 |
| 3 | "cool tones 对比 warm yellow" | warmth +0.065（微暖） | 大致一致（混合描述） |
| 15 | 蓝海+绿黄植被 | warmth −0.115（冷） | 一致 |

**[推断]** 数值统计可作为印象文字的校验锚；局部色彩印象与全局均值分歧
属预期，报告并列呈现两者供人工判断，不做自动纠错。

### 运动 **[事实]**

-   [0–15s] aerial_drift（车辆沿路移动）✓ 与开场航拍一致
-   [58–63s] aerial_drift ✓ 与结尾航拍一致
-   [15–25s] / [25–58s] **handheld**（车内）——目视多为车载固定机位，
    handheld 归类**存疑**（车辆震动导致晃动的解读）。

**[推断]** 航拍/运动段划分正确；车内 static vs handheld 区分不可靠，
应以低置信对待（Schema 已含 unknown，本次未使用）。

### 转场 **[事实]**

13 硬切（score ≥ 0.5）+ 2 软切候选（14.79s score 0.38、19.08s score 0.19）
= 15 个边界，与 CI-EVAL-001 人工标注的 15 切点**完全对应**（后两个恰为
当时标注的弱切/软切）。

### Sequence **[事实]**

归一化后 5 段：exterior_aerial[0] / vehicle_interior[1] / interior_unspecified[2] /
vehicle_interior[3–14] / exterior_aerial[15]。
对照目视：理想为 3 段（[0] / [1–14] / [15]）；shot 2 因模型 setting 文本
缺 vehicle 关键词被单独成段。相邻同场景未被错误切开 ✓。

## 3. 局限 **[推断]**

-   n=1 素材；构图/景别仅抽查 4/16 镜头；
-   运动类型（handheld/static）、主体运动细节未经逐段人工核对；
-   声画关系仅做时间重叠（source_visible 全部 unknown），语义声源定位未做；
-   情绪"推断"质量只核对了措辞规则，未评估推断内容的正确率；
-   Sequence 依赖 setting 文本质量（shot 2 案例）；
-   模型为 2B（CI-EVAL-002 判定辅助级）——输出全部带 unknown 选项与
    置信度字段，消费方应保留人工复核。

## 4. 质量门槛对照（PRD §11.4）

本次新增覆盖：输出 JSON Schema 测试（解析单测）、正常输入（test.mov 全片）。
超长/超短视频、不支持编码、OOM、超时取消等仍未跑（留 Phase 8）。

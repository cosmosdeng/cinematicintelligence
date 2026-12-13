# CINEMATIC_ANALYSIS — 能力清单与契约（CI-SPEC-001）

对应 PRD Phase 6 的 10 项能力。每项列出：输入契约 / 输出 Schema / 证据规则 /
置信度规则 / 测试样本 / 人工评估标准。实现拆分原则（D-12）：
**可确定性计算的绝不交给模型**。

| # | 能力 | 实现 | 输入 | 输出 Schema |
| --- | --- | --- | --- | --- |
| 1 | 摄影与构图 | 模型（单帧） | 代表帧 | `CompositionAnalysis`（domain/cinematic.py） |
| 2 | 镜头景别/视角 | 模型（单帧） | 代表帧 | `ShotProfile.shot_size / camera_angle`（枚举含 unknown） |
| 3 | 摄影机运动 | 模型（视频时序） | 无音轨视频 | `MovementSegment.camera_movement` |
| 4 | 主体运动 | 模型（视频时序） | 无音轨视频 | `MovementSegment.subject_movement` |
| 5 | 剪辑节奏 | **确定性** | Shot 时长 | `RhythmStats` |
| 6 | 色调与色彩 | **混合**：像素统计 + 模型印象 | 代表帧 | `ColorStats` + `color_impression` |
| 7 | 视听关系 | **确定性对齐** | AudioEvent × Shot | `AudiovisualRelation` |
| 8 | 人物行动/情绪 | 模型（单帧） | 代表帧 | `EmotionTimelineEntry`（双层情绪） |
| 9 | Scene/Sequence 聚合 | **确定性** | setting 归一化 | `SequenceGroup` |
| 10 | 整片分析 | **模板渲染** | 全部结构化结果 | `report.md`（非模型长文本） |

------------------------------------------------------------------------

## 1. 摄影与构图（FR-021）

-   **输入契约**：单张代表帧图片（`analyze_images`，无音频无上下文）。
-   **输出 Schema**：`CompositionAnalysis`（subject_position,
    visual_organization, notes）。
-   **证据规则**：只描述画面可见的线条、层次、主体位置；禁止解读主题含义。
-   **置信度规则**：随 `ShotProfile.confidence`；不确定位置用 "unclear"。
-   **测试样本**：test.mov shots 0/2/3/15（航拍/特写/中景/远景）。
-   **人工评估标准**：主体位置判断与目视一致；画面组织描述无幻觉。

## 2. 镜头景别与视角（FR-021）

-   **输入契约**：同上单帧。
-   **输出 Schema**：`ShotSize`、`CameraAngle` 枚举（含 `unknown`）。
-   **证据规则**：按主体占画幅比例判景别；按镜头相对地平线判视角。
-   **置信度规则**：判不出必须 `unknown`，不得猜。
-   **测试样本**：shots 0（航拍应为 wide/extreme_wide + high）、2（特写 +
    eye_level）、3/4（中景 + eye_level）。
-   **人工评估标准**：与目视景别一致或差一级以内；视角方向正确。

## 3–4. 摄影机运动 / 主体运动（FR-022/FR-023）

-   **输入契约**：无音轨视频（`include_audio=False`，fps/max_frames 同
    基线采样），按时间输出连续段。
-   **输出 Schema**：`MovementSegment`（start_s/end_s/camera_movement 枚举/
    camera_movement_note/subject_movement/confidence）。
-   **证据规则**：每段须给出运动证据（背景位移、视差、主体位移）；
    单帧无法判断的运动类型用 `unknown`。
-   **置信度规则**：段级 confidence；运动类型不确定时不硬归类。
-   **测试样本**：test.mov 全片（航拍漂移 0–15s、车内 15–58s、航拍 58–63s）。
-   **人工评估标准**：段边界与实际运动变化相符（±2s）；航拍/固定判断正确；
    handheld vs static 的区分标注为存疑时不得给高置信。

## 5. 剪辑节奏（FR-042/FR-043）

-   **输入契约**：Shot 列表（index, duration_us）。
-   **输出 Schema**：`RhythmStats`（min/max/mean/median/std + pacing_trend）。
-   **证据规则**：全部数值可复算；趋势按时间序前/后半均值比较（>15% 差异）。
-   **置信度规则**：无数值置信度（确定性）；n<4 不判趋势。
-   **测试样本**：单元测试（accelerating/steady 构造序列）+ test.mov 16 shots。
-   **人工评估标准**：数值与独立计算一致（脚本可复算）。

## 6. 色调与色彩（FR-027）

-   **输入契约**：代表帧像素（PIL/numpy，64×36 缩放） + 模型文字印象。
-   **输出 Schema**：`ColorStats`（mean RGB/luminance/warmth/saturation）+
    `color_impression` 文本。
-   **证据规则**：数值为事实；文字印象不得与数值矛盾而不说明（局部 vs 全局）。
-   **置信度规则**：数值无置信度；印象随 profile.confidence。
-   **测试样本**：合成纯色图单测 + test.mov 16 帧统计。
-   **人工评估标准**：warmth 正负与目视冷暖一致；亮度与目视一致。

## 7. 视听关系（FR-035）

-   **输入契约**：`AudioEvent` 列表（独立音轨分析）× Shot 时间区间。
-   **输出 Schema**：`AudiovisualRelation`（relation 分类、source_visible 允许
    `unknown`）。
-   **证据规则**：仅建立**时间重叠**关系（可复算）；声音来源是否入画默认
    `unknown`，不做无证据归因（PRD §9.4"声画独立分析后对齐"）。
-   **置信度规则**：无重叠不产出关系；语义来源判断留给人工/后续能力。
-   **测试样本**：单测（重叠/不重叠/分类）+ test.mov 11 事件 × 16 shots。
-   **人工评估标准**：重叠集合与人工核对一致；不得虚构来源可见性。

## 8. 人物行动与情绪（FR-051/FR-052）

-   **输入契约**：单帧。
-   **输出 Schema**：`EmotionTimelineEntry`；情绪双层：
    `emotion_observable`（可见表现，observed）与 `emotion_inferred`
    （心理推断，措辞必须含不确定性）。
-   **证据规则**：可观察=表情/姿态/动作描述；推断=可能性措辞（appears/
    possibly），存库时分两类 Observation（observed / inferred）。
-   **置信度规则**：推断不给数值置信度（无可靠评分，PRD §8.4-3）。
-   **测试样本**：shots 2/3（手部/司机）人工核对措辞。
-   **人工评估标准**：observed 无心理词汇；inferred 必带不确定措辞。

## 9. Sequence 聚合（FR-045）

-   **输入契约**：Shot 列表 + 各 Shot setting 文本。
-   **输出 Schema**：`SequenceGroup`（label 归一化 + shot_indexes + 时间）。
-   **证据规则**：确定性规则——`normalize_setting()` 关键词归一
    （vehicle_interior / exterior_aerial / …）后按**连续性**分组。
-   **置信度规则**：无（确定性）；归一失败用 `unknown`。
-   **测试样本**：单测（自由文本归一、连续分组）+ test.mov 16 shots。
-   **人工评估标准**：相邻同场景不被切开、异场景不被合并（允许 setting
    文本误判导致的拆分，如 rosary 镜头）。

## 10. 整片分析（FR-066 前置）

-   **输入契约**：全部结构化结果（Bundle）。
-   **输出 Schema**：`report.md` 模板渲染（Sequence/运镜/声画/逐镜）。
-   **证据规则**：报告只引用结构化字段，**不以模型长文本为唯一资产**
    （PRD §9.2）；每镜含确定性色彩数值。
-   **置信度规则**：沿用字段级置信度与 epistemic 标注。
-   **测试样本**：单测（渲染包含 Shot/Sequence 节）+ test.mov 报告。
-   **人工评估标准**：报告数字与数据库/bundle 一致；无来源不明论断。

------------------------------------------------------------------------

## 已知实现约定

-   Shot 级结果回填 PRD §8.3 Shot 字段（shot_type/camera_angle/
    camera_movement/composition_json/color_analysis_json）。
-   观察/推断分存 Observation（FR-052），挂证据帧与 model_execution_id。
-   每次模型调用落 `model_executions`（D-09/D-10 约定）。

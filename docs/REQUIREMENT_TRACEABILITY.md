# PRD 需求 → 实现 / 测试 / 评估追踪

- 建立/审计日期：2026-12-17
- 需求原文：[`PRD.md`](PRD.md) §4（FR-001…FR-067）与 §5（NFR-001…NFR-012）
- 状态口径：[`DEVELOPMENT_ROADMAP.md`](DEVELOPMENT_ROADMAP.md) §1
- 结论口径：下表是基于**源码、路由、迁移、现有测试与评估报告检查**的实现追踪；本次文档审计只重新运行了 `backend/tests`（116 passed），没有逐条重新执行每个功能或增加新质量评估。

**不要把“机制存在且测试通过”理解成“跨影片生产级准确率已验证”。** 质量证据主要来自
`SHOT_BOUNDARY_EVALUATION.md`、`MODEL_EVALUATION.md`、`PERSON_ASSOCIATION_EVALUATION.md`、
`CINEMATIC_QUALITY.md`，其单素材/小样本局限见 Roadmap §4。`DONE` 为功能/可测试性判断；
泛化质量整体仍 `NEEDS_REVALIDATION`。Test 名称省略 `backend/tests/` 前缀。

## 1. 功能需求（FR）

### 4.1 项目与媒体管理

| ID | 需求摘要 | 实现证据 | 测试/评估证据 | 状态 / 缺口 |
|---|---|---|---|---|
| FR-001 | 创建分析项目 | `projects.py` POST `/api/projects`；`create_project.py` | `test_api_flow.py`、`test_review_export.py` | `DONE` |
| FR-002 | 导入视频、保存路径/元信息 | `projects.py` POST `/{id}/media`；`import_media.py`；`MediaAsset` | `test_api_flow.py`、`test_filmsens_handoff.py` | `DONE` |
| FR-003 | 读取媒体元数据 | `ffprobe_adapter.py`；媒体 probe API | `test_ffprobe_adapter.py`、`test_media_errors.py` | `DONE` |
| FR-004 | 无效/缺失音视频明确错误 | `probe_media.py`、媒体 errors；`test_media_errors.py` | 无音轨/无视频/不支持编码错误用例 | `DONE`（错误机制；编码覆盖有限） |
| FR-005 | 分析任务状态可追踪 | `timeline.py`、`task_runner.py`、Run 状态 | `test_timeline_api.py`、`test_task_lifecycle.py` | `DONE` |
| FR-006 | 记录模型、参数、任务配置 | `config_json`、`model_manifest`、`ModelExecution`；导入/运行用例 | `test_model_execution.py`、`test_filmsens_handoff.py` | `DONE` |
| FR-007 | 单文件重新分析并保留旧结果 | 每次 POST 新建 AnalysisRun；retry 同 Run 阶段缓存 | `test_api_flow.py`、`test_task_lifecycle.py`、`test_stage_cache.py` | `DONE`（实现机制；未做大规模版本管理评估） |
| FR-008 | 批量导入/排队/进度 | 未找到批量导入队列 API；当前为单项目/单媒体及 FilmSens 手动发送 | — | `PROPOSED`：无批量产品队列，需另行批准 |

### 4.2 视频预处理

| ID | 需求摘要 | 实现证据 | 测试/评估证据 | 状态 / 缺口 |
|---|---|---|---|---|
| FR-010 | FFprobe 结构化元数据 | `FFprobeAdapter`；probe use case；`MediaAsset` 字段 | `test_ffprobe_adapter.py` | `DONE` |
| FR-011 | 按 FPS、时间点或镜头边界抽帧 | `frame_extraction.py`（按时间点/FPS）；导入时间轴按镜头代表帧 | `test_shot_pipeline.py`、`test_filmsens_handoff.py` | `DONE` |
| FR-012 | 代理文件分辨率/编码/质量控制 | FilmSens 有 `/project/{id}/proxy`；CI 平台未找到通用代理管线 | 仅有 FilmSens 组件路由，无平台端到端评估 | `NEEDS_REVALIDATION`：Product P1，平台范围未确认 |
| FR-013 | 场景切换检测与起止时间 | `scene_detection.py`；`shot_detector.py`（FilmSens OmniShotCut）；导入时间轴 | `test_shot_pipeline.py`、`SHOT_BOUNDARY_EVALUATION.md`（单 64s 素材） | `DONE`（机制；边界泛化 NEEDS_REVALIDATION） |
| FR-014 | 每 Shot 代表帧/关键帧时间码 | `Frame`/`Shot.representative_frame_id`；FilmSens `keyframes` | `test_shot_pipeline.py`、`test_filmsens_console.py`、`test_filmsens_component.py` | `DONE` |
| FR-015 | 并发、分辨率、帧数、GPU 资源控制 | `config.py` 超时/信号量；`task_runner.py`；采样配置 | `test_oom_cancel.py`、`test_task_lifecycle.py`、`test_wemm_adapter.py` | `DONE`（控制机制；真实 GPU OOM 见 OPS-001） |

### 4.3 视觉理解

| ID | 需求摘要 | 实现证据 | 测试/评估证据 | 状态 / 缺口 |
|---|---|---|---|---|
| FR-020 | Shot 可见人物/物体/环境/动作描述 | FilmMind `run_person_pipeline`/`run_cinematic_analysis` 写 Observation/Shot；FilmSens 语义由 FilmMind 提供 | `test_person_pipeline.py`、`test_cinematic_deterministic.py`；`MODEL_EVALUATION.md`、`CINEMATIC_QUALITY.md` | `DONE`（机制；质量泛化 `NEEDS_REVALIDATION`，单素材） |
| FR-021 | 构图、景别、视角、画面组织 | `cinematic_analysis.SHOT_PROFILE_PROMPT`、`ShotProfile`、`CompositionAnalysis`；`shot_repo.save_profile` | `test_cinematic_deterministic.py`、`CINEMATIC_QUALITY.md` 人工抽查 | `DONE`（机制；质量仅小样本） |
| FR-022 | 摄影机运动与证据时间段 | `run_cinematic_analysis` 第二段 `MOVEMENT_PROMPT`、`MovementSegment`；“无音轨视频”输入 | `CINEMATIC_ANALYSIS.md`；`CINEMATIC_QUALITY.md` 明确不确定/局限 | `DONE`（机制；运动分类质量 `NEEDS_REVALIDATION`） |
| FR-023 | 主体运动时间描述 | 同一 `MovementSegment.subject_movement`，回填 `camera_movement`；ShotProfile `visible_action` | `CINEMATIC_ANALYSIS.md`、`CINEMATIC_QUALITY.md` | `DONE`（机制；泛化待评） |
| FR-024 | 人物检测/描述/出现时间 | `run_person_pipeline.py`；Entity/EntityOccurrence、`person_appearance` Observation | `test_person_pipeline.py`、`PERSON_ASSOCIATION_EVALUATION.md` | `DONE`（机制；人物/遮挡/多人泛化待评） |
| FR-025 | 跨镜头人物关联与不确定状态 | `person_association.py` 单帧检测+成对比较+保守聚合；inferred/unknown | `test_person_association.py`、`test_person_pipeline.py`；Phase 5 报告 pairwise 1.00（小场景） | `DONE`（机制；泛化 NEEDS_REVALIDATION） |
| FR-026 | 物体与空间关系实体 | 当前平台核心语义是人物/影视字段；未找到通用 objects 实体关系建模与输出契约 | — | `PROPOSED`：专用对象/空间关系能力未实现或未验证 |
| FR-027 | 色彩主调/冷暖/亮度/变化 | `cinematic_deterministic.compute_color_stats`、ShotProfile `color_impression`、ColorStats | `test_cinematic_deterministic.py`、`CINEMATIC_QUALITY.md` 色彩抽查 | `DONE`（确定性像素统计；文本印象质量有限） |
| FR-028 | 视觉风格判断（P2） | 没有独立风格判断契约；风格/类型推断未列为当前输出 | — | `PROPOSED` |

### 4.4 音频理解

| ID | 需求摘要 | 实现证据 | 测试/评估证据 | 状态 / 缺口 |
|---|---|---|---|---|
| FR-030 | 音轨提取并保留时间基准 | `cinematic._extract_audio`；FilmSens librosa/Whisper 分镜解析；导入转写时间戳 | `test_filmsens_handoff.py`、`test_filmsens_component.py` | `DONE` |
| FR-031 | ASR 文本、起止、语言 | FilmSens Whisper 转写→handoff→CI Transcript；`transcription.py`、transcript API | FilmSens 真实验证记录；`MODEL_EVALUATION.md` TEST-A CER 3.64/WER 6.21（n=1 英语） | `DONE`（机制）；多语言/噪声音质质量 `NEEDS_REVALIDATION` |
| FR-032 | 说话人分段/speaker ID | Whisper 分段有文本/时间，但未找到 speaker diarization/speaker ID | — | `PROPOSED` |
| FR-033 | 声音事件识别（音乐/环境/效果等） | FilmMind `run_cinematic_analysis` 独立音轨 `AUDIO_EVENTS_PROMPT`；FilmSens librosa 启发式字段 | `test_cinematic_deterministic.py`；`MODEL_EVALUATION.md` 声音事件召回 2/3（小样本） | `DONE`（机制；准确率 NEEDS_REVALIDATION） |
| FR-034 | 音乐段落出现/变化/结束 | 通用音频事件含 music/silence 类别，但未找到独立音乐结构分析契约与评估 | — | `NEEDS_REVALIDATION`：P1 专用能力缺口 |
| FR-035 | 声画关系并允许 unknown | `cinematic_deterministic.align_audiovisual`；`AudiovisualRelation.source_visible` 默认 unknown | `test_cinematic_deterministic.py`、`CINEMATIC_QUALITY.md` | `DONE`（确定性重叠；来源归因有限，见 PROD-004） |
| FR-036 | 纯音频模式不读帧 | `WeMMTransformersAdapter.analyze_audio`；`VideoUnderstandingPort`；TEST-A | `test_model_execution.py`、`test_wemm_adapter.py`、`MODEL_EVALUATION.md` TEST-A | `DONE`（机制与单素材评估） |

### 4.5 剪辑与时间结构

| ID | 需求摘要 | 实现证据 | 测试/评估证据 | 状态 / 缺口 |
|---|---|---|---|---|
| FR-040 | Shot 有明确 start/end | CI `shot_detect`/Scene/Shot；FilmSens OmniShotCut Shot timecode | `test_shot_pipeline.py`、`test_timeline_api.py`、`SHOT_BOUNDARY_EVALUATION.md` | `DONE`（切点质量单素材，泛化待评） |
| FR-041 | 多 Shot 可组成 Scene | Scene/Shot FK；`scene_grouping=one_to_one` 默认；导入 timeline | `test_timeline_api.py`、`test_shot_pipeline.py` | `DONE`（默认 one_to_one；复杂场景聚合未验证） |
| FR-042 | Shot 时长统计 | `cinematic_deterministic.compute_rhythm`；duration_us | `test_cinematic_deterministic.py` | `DONE` |
| FR-043 | 剪辑节奏/时长分布变化 | `RhythmStats`、`compute_rhythm`、报告 | `test_cinematic_deterministic.py`、`CINEMATIC_ANALYSIS.md` | `DONE`（确定性与单测） |
| FR-044 | 转场分类 | `classify_transitions`、`scene_detection.py`；FilmSens OmniShotCut 时间轴导入时跳过重复 FFmpeg 切点 | `test_shot_pipeline.py`、`test_cinematic_deterministic.py`、边界评估 | `DONE`（机制）；软切/渐变/复杂转场质量 `NEEDS_REVALIDATION` |
| FR-045 | Sequence 组织 | `group_sequences`、SequenceORM/API/UI；FilmSens/AI报告 | `test_cinematic_deterministic.py`、`CINEMATIC_QUALITY.md`（分组局限） | `DONE`（启发式机制；质量 NEEDS_REVALIDATION，见 PROD-003） |

### 4.6 叙事与情绪分析

| ID | 需求摘要 | 实现证据 | 测试/评估证据 | 状态 / 缺口 |
|---|---|---|---|---|
| FR-050 | 通用事件提取（时间段、参与实体、证据） | 已有音频事件/人物出现/镜头语义等专门 Observation；未找到通用 Event 实体及“参与实体”关联输出 | — | `NEEDS_REVALIDATION`：当前专用事件覆盖不等于通用事件模型 |
| FR-051 | 人物行动时间线 | ShotProfile.visible_action、MovementSegment.subject_movement 可提供逐镜头/段信息；未找到独立行动事件时间线契约 | `CINEMATIC_ANALYSIS.md`；评估仅人工抽查 | `NEEDS_REVALIDATION` |
| FR-052 | 情绪变化，区分可观察与推断 | ShotProfile emotion_observable/emotion_inferred；Observation observed/inferred；EmotionTimeline | `test_cinematic_deterministic.py`、`CINEMATIC_QUALITY.md` 情绪双层抽查 | `DONE`（机制；逐片质量待评） |
| FR-053 | 从 Scene 聚合到 Sequence/整片叙事结构 | Sequence 分组、节奏/情绪时间线、模板化整片报告；FilmMind 不等同自由叙事生成 | `test_cinematic_deterministic.py`、`CINEMATIC_QUALITY.md` | `NEEDS_REVALIDATION`：高层叙事归纳未独立评估 |
| FR-054 | 主题与象征分析（P2，高层推断） | 当前核心契约无主题/象征分析字段或专门评估 | — | `PROPOSED` |

### 4.7 审阅、修订与导出

| ID | 需求摘要 | 实现证据 | 测试/评估证据 | 状态 / 缺口 |
|---|---|---|---|---|
| FR-060 | 时间轴浏览 Shot/Scene/事件 | React `Workspace.tsx` 时间轴/片段；FilmSens 镜头列表与播放器；`archive`/timeline API | `test_timeline_api.py`、`test_binary_endpoints.py`；前端 `tsc` 历史记录；FilmSens Chrome 验证记录 | `DONE`（实现；无系统 UI 可用性评估） |
| FR-061 | 证据帧查看、时间码 | `review.py` evidence image、`/shots/{id}/evidence`；Workspace evidence-strip | `test_binary_endpoints.py`、`test_review_export.py`、`test_filmsens_console.py` | `DONE` |
| FR-062 | 审阅事实/推断/置信度/来源 | Observation epistemic_status/confidence/model_execution_id；UI 分色、review API | `test_review_export.py`、`test_person_pipeline.py` | `DONE` |
| FR-063 | 修订镜头边界、实体、描述 | 平台 Observation 接受/修正/拒绝；FilmSens 有 PATCH shot 字段（非权威）；未找到平台通用边界/实体结构编辑完整闭环 | `test_review_export.py` 覆盖 observation 修订 | `NEEDS_REVALIDATION`：覆盖范围小于 PRD 原文，需产品确认 |
| FR-064 | 修订历史、原模型结果不覆盖 | Annotation 追加表、`review_observation.py`、UI 修订历史 | `test_review_export.py`、`test_api_flow.py`；D-13 | `DONE` |
| FR-065 | JSON 导出 | `review.py` export、`export_service.py`、理解引擎标识 | `test_review_export.py` | `DONE` |
| FR-066 | Markdown 报告/整片分析 | `cinematic_deterministic.render_film_report`、`/cinematic-report`、export markdown；FilmSens 旧语义报告已隐藏不权威 | `test_cinematic_deterministic.py`、`test_review_export.py`、`CINEMATIC_QUALITY.md` | `DONE`（模板化机制）；报告实用性见 PROD-005 |
| FR-067 | CSV Shot/Scene 导出 | `export_service.py` CSV 分支、export API | `test_review_export.py`；FilmSens CSV 仍可见 | `DONE` |

## 2. 非功能需求（NFR）

| ID | 类别 | 实现证据 | 测试/评估证据 | 状态 / 缺口 |
|---|---|---|---|---|
| NFR-001 | 可追溯性 | Evidence、evidence_ids、target/timestamp、model_execution_id、Annotation | `test_person_pipeline.py`、`test_review_export.py`、`test_model_execution.py` | `DONE`（机制）；并非每条自由文本都已逐句定位 |
| NFR-002 | 不确定性 | unknown/uncertain、epistemic_status、情绪推断措辞约束 | `test_person_association.py`、`test_person_pipeline.py`、`CINEMATIC_QUALITY.md` | `DONE` |
| NFR-003 | 可复现性 | 模型 ID/revision、参数、起止/耗时、资源 JSON、pipeline_version、阶段缓存 key | `test_model_execution.py`、`test_filmsens_handoff.py` | `NEEDS_REVALIDATION`：未确认每次 Run 都持久化代码 git commit；模型/prompt/输入记录已具备 |
| NFR-004 | 可扩展性 | `VideoUnderstandingPort`、`WeMMTransformersAdapter`、仓库接口、Use Cases/Domain | `test_wemm_adapter.py`、`test_filmsens_component.py` 等接口/假 Port 测试 | `DONE` |
| NFR-005 | 容错 | per-stage commit、error_json stage/traceback、失败不缓存、取消/重试/孤儿回收 | `test_task_lifecycle.py`、`test_stage_cache.py`、`test_oom_cancel.py` | `DONE`（机制）；真实 GPU OOM 复验见 OPS-001 |
| NFR-006 | 资源管理 | 模型/CPU 信号量、超时配置、GPU 串行锁、idle TTL、OOM 分类 | `test_task_lifecycle.py`、`test_oom_cancel.py`、`test_wemm_adapter.py` | `DONE`（控制机制）；实际长片资源包络待 OPS-002/OPS-006 |
| NFR-007 | 本地优先 | 本地 PostgreSQL/文件/原生 WeMM、本地 FFmpeg/FilmSens；无必需云服务 | 当前 Windows 服务健康检查；`INSTALL_WINDOWS.md` | `DONE`（本机环境）；洁净机安装待 OPS-004 |
| NFR-008 | 数据安全，默认不上传 | 默认 localhost、本地模型与缓存；来源可配置但未发现云上传默认开启 | 源码/config 检查；未做渗透或隐私评估 | `DONE`（默认架构）；生产隐私治理仍属产品决策 |
| NFR-009 | 日志 | 结构化日志配置、model_executions、任务阶段/耗时/异常/资源；FilmSens Console/`/logs` ring | 任务/模型测试、FilmSens Console 测试、当前运行日志 | `DONE`（实现）；脱敏/支持诊断体验见 OPS-003 |
| NFR-010 | 可测试性 | 单元/集成/合同/API/随机/质量门槛测试、纯端口 Fake | 本地 `116 passed, 2 warnings`（2026-12-17 Windows） | `DONE`（本地）；Actions 状态未验证 |
| NFR-011 | 时间精度 | 平台整数微秒时间；FilmSens 秒/帧时间码；交接保留区间 | `test_timeline_api.py`、`test_filmsens_handoff.py`、`test_filmsens_component.py` | `DONE` |
| NFR-012 | 版本管理 | 新 AnalysisRun/ID、模型 revision、导入 export_id 幂等、阶段缓存与旧结果保留 | `test_filmsens_handoff.py`、`test_api_flow.py`、`test_task_lifecycle.py` | `DONE`（Run 机制）；新代码发布签核见 REL-001 |

## 3. 汇总与解释

- 本表覆盖 PRD §4 全部 49 个功能 ID 与 §5 全部 12 个非功能 ID。
- `DONE` 指当前代码中有对应机制且至少存在自动化/评估或可复核运行证据；功能存在不代表所有影片、语言、类型或复杂光线/多人环境下达到生产准确率。
- `PROPOSED` 表示当前没有对应完整实现或尚未获批准执行；`NEEDS_REVALIDATION` 表示已有部分机制/历史证据但产品的完整验收或泛化质量未被本次审计证明。
- 单素材评估原值均保留在各自报告，不在此改写。新评估应先建立可复现样本清单（Roadmap `EVAL-001…005`），再更新此追踪表。

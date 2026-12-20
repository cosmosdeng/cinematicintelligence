# Cinematic Intelligence

## 产品需求文档（PRD）与开发实施计划

-   文档编号：CI-PRD-001
-   版本：0.1（开发交接基线）
-   状态：可进入 Phase 0 / 技术验证与工程化
-   日期：2026-12-11
-   目标执行环境：MimoCode
-   项目工作目录：`/home/dengyu/CinematicIntelligence`
-   当前验证模型：`tencent/WeMM-Video-2B`

> **2026-12-17 文档审计注：** 这是 2026-12-11 的产品需求与开发交接基线。§4–§5 的需求原文保留不动；
> 需求实现/测试/缺口以 [`REQUIREMENT_TRACEABILITY.md`](REQUIREMENT_TRACEABILITY.md) 为准。
> §6–§7 的环境、路径（原 WSL `/home/...`）与依赖版本是当时验证快照，不是当前原生 Windows 环境；
> 当前状态/优先级见 [`DEVELOPMENT_ROADMAP.md`](DEVELOPMENT_ROADMAP.md)，当前架构见
> [`ARCHITECTURE.md`](ARCHITECTURE.md) 与 [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md)。

> 本文用于将 Cinematic Intelligence
> 的产品目标、已确认约束、当前技术验证结果和后续开发步骤交接给
> MimoCode。\
> 文档明确区分"已确认事实""当前验证结果"和"待决策方案"。MimoCode
> 不得把建议性技术选型误认为已实施或已获用户批准的事实。

------------------------------------------------------------------------

# 1. 产品概述

## 1.1 产品定位

Cinematic Intelligence（以下简称
CI）是一套面向影视内容的多模态理解与分析系统。系统以完整电影/剧集、序列、场景和镜头为分析对象，结合视觉、音频、时间结构及叙事上下文，形成可追溯、可校验的影视分析结果。

CI
的核心不是生成一段泛化的视频摘要，而是把影视内容转化为结构化的、带时间定位和证据依据的知识：

-   影片、剧集、Sequence、Scene、Shot 的层级结构；
-   镜头中的人物、物体、动作、空间关系和事件；
-   摄影机运动、主体运动、构图和视觉连续性；
-   剪辑节奏、镜头衔接和场景转换；
-   对白、声音事件、音乐及其与画面的关系；
-   色调、光线、影调和情绪氛围；
-   叙事信息、人物关系、情绪变化和主题线索；
-   每项判断对应的时间范围、证据、置信度和人工校订状态。

## 1.2 产品愿景

建立一个可扩展的 Cinematic Understanding
Engine，使用户能够导入影视素材，自动获得从镜头级到整片级的多层次分析，并在人工审阅和修订后形成可靠的影视知识资产。

长期方向可以连接剧本分析、分镜、Previs、VFX、剪辑、调色、声音及制作管理系统，但这些制作流程编排能力不属于当前
MVP 的交付范围。

## 1.3 核心设计原则

1.  **证据优先**：模型输出必须尽可能绑定时间码、帧、音频片段或其他可复核证据。
2.  **事实与推断分离**：可直接观察的事实、模型推断和未知信息必须分开表达。
3.  **时间轴统一**：视频、音频、镜头、事件和字幕使用统一时间基准。
4.  **分层分析**：先建立媒体与时间结构，再进行镜头、场景和叙事层分析。
5.  **多模型协作**：视频、图像、ASR、音频事件、跟踪和语义推理可由不同模型或算法负责。
6.  **本地优先**：优先利用本地 GPU
    和本地模型；云端模型作为可选能力，不作为系统运行的硬依赖。
7.  **人机协作**：系统可以自动分析和提出修订建议，但不能未经用户确认就覆盖人工标注或正式分析结果。
8.  **可替换性**：模型、推理后端和媒体处理工具通过适配层接入，避免业务逻辑绑定单一模型。
9.  **可重复评估**：每次分析记录模型、版本、参数、输入媒体和处理过程，保证结果可比较。

------------------------------------------------------------------------

# 2. 目标用户与主要使用场景

## 2.1 目标用户

-   导演、编剧：理解叙事结构、人物行动、情绪和主题表达。
-   摄影指导、摄影师：分析构图、镜头运动、景别、光线和视觉风格。
-   剪辑师：分析镜头边界、剪辑节奏、连续性和视听关系。
-   调色师：分析色调、影调、色彩变化和场景视觉基调。
-   声音设计师：分析对白、环境声、拟音、音乐和声画关系。
-   VFX Supervisor / VFX
    Artist：分析镜头内容、主体运动、场景元素及潜在视觉效果需求。
-   影视研究与内容分析人员：对完整电影、剧集和片段进行结构化研究。

## 2.2 核心使用场景

### UC-01：导入影视素材并建立媒体项目

用户导入视频或音频文件。系统读取媒体元数据、建立代理/抽帧任务、生成媒体资产记录，并保留源文件引用。

### UC-02：自动镜头与场景分析

系统检测镜头边界，按时间组织 Shot 和
Scene，并为镜头生成视觉、音频及运动分析。

### UC-03：镜头级摄影分析

系统分析景别、机位、构图、主体位置、镜头运动、主体运动、光线和色彩。

### UC-04：视听关系分析

系统识别对白、音乐、环境声和声音事件，分析其与画面内容、人物动作及剪辑点的关系。

### UC-05：叙事与人物分析

系统在有足够证据的前提下，分析人物出现、动作、对话、人物关系、情绪变化和叙事事件。

### UC-06：整片/整集分析

系统将镜头和场景级结果聚合为 Sequence、完整影片或剧集层面的结构与分析。

### UC-07：人工审阅和修订

用户查看证据帧、时间范围和模型分析，修正人物、事件、镜头边界及模型推断，并保留修订历史。

### UC-08：导出分析结果

用户导出 JSON、Markdown 或 CSV
等结构化结果，供研究、制作或后续系统使用。

------------------------------------------------------------------------

# 3. 产品范围

## 3.1 已确认的分析对象

产品分析范围覆盖：

-   完整电影和剧集；
-   Sequence / 段落；
-   Scene / 场景；
-   Shot / 镜头；
-   Shot 内部的事件、人物、物体、动作及视听元素。

## 3.2 已确认的分析重点

按当前优先级关注：

1.  摄影与构图；
2.  剪辑与节奏；
3.  视听关系；
4.  色调与色彩；
5.  摄影机运动与主体运动；
6.  叙事与情绪。

以上是产品分析维度，不代表每项能力都已实现或通过准确性验证。

## 3.3 MVP 范围

MVP 应完成从媒体导入到结构化分析结果审阅的闭环：

-   单个视频文件导入；
-   媒体元数据读取；
-   代理媒体或抽帧预处理；
-   视频镜头边界检测；
-   镜头级视觉分析；
-   音频转录和基础声音事件分析；
-   视频与音频时间线对齐；
-   Scene / Shot 结构化组织；
-   结果证据、置信度和状态记录；
-   基础审阅界面；
-   JSON / Markdown 导出；
-   可重复运行的评估集和测试报告。

## 3.4 暂不纳入 MVP

以下能力不应在基础分析闭环完成前扩张：

-   完整影视制作项目管理系统；
-   ShotGrid、CGTeamworks 等制作管理系统的双向同步；
-   Resolve、Nuke、ComfyUI 等软件的深度控制；
-   自动生成剪辑、自动调色或自动修改源媒体；
-   自动修改用户知识库或外部制作数据库；
-   多人实时协作与复杂权限体系；
-   云端多租户 SaaS；
-   自动生成完整 VFX 方案或自动执行制作任务。

这些可作为后续集成方向，不得阻塞 MVP。

------------------------------------------------------------------------

# 4. 功能需求

优先级定义：

-   **P0**：MVP 必须具备；
-   **P1**：MVP 后优先实现；
-   **P2**：长期增强。

## 4.1 项目与媒体管理

  ----------------------------------------------------------------------------------------------------------
  ID               需求                                优先级 验收标准
  ---------------- -------------------- --------------------- ----------------------------------------------
  FR-001           创建分析项目                            P0 可创建、查看、归档项目

  FR-002           导入视频文件                            P0 保存源文件路径/URI、文件名、大小、校验信息

  FR-003           读取媒体元数据                          P0 获取时长、分辨率、帧率、视频编码、音频轨道等

  FR-004           媒体完整性检查                          P0 无效文件、缺失音轨、无法解码等情况有明确错误

  FR-005           管理分析任务状态                        P0 queued/running/succeeded/failed/cancelled
                                                              等状态可追踪

  FR-006           记录分析配置                            P0 保存模型、版本、采样参数和任务配置

  FR-007           支持单文件重新分析                      P0 可保留旧结果并创建新分析版本

  FR-008           批量导入                                P1 可批量排队和查看进度
  ----------------------------------------------------------------------------------------------------------

## 4.2 视频预处理

  ID       需求                   优先级 验收标准
  -------- -------------------- -------- -------------------------------------
  FR-010   FFprobe 元数据探测         P0 结果结构化保存
  FR-011   视频抽帧                   P0 支持按 FPS、时间点或镜头边界抽帧
  FR-012   代理文件生成               P1 可配置分辨率、编码和质量
  FR-013   场景切换检测               P0 输出起止时间和边界候选
  FR-014   关键帧提取                 P0 每个 Shot 有代表帧及其时间码
  FR-015   预处理资源控制             P0 可限制并发、分辨率、帧数和 GPU 使用

## 4.3 视觉理解

  ------------------------------------------------------------------------------------------------
  ID               需求                            优先级 验收标准
  ---------------- ---------------- --------------------- ----------------------------------------
  FR-020           Shot 视觉描述                       P0 输出可见人物、物体、环境和动作

  FR-021           构图分析                            P0 描述主体位置、景别、视角和画面组织

  FR-022           摄影机运动分析                      P1 输出运动类型及证据时间段

  FR-023           主体运动分析                        P1 对主体位置变化进行时间描述

  FR-024           人物检测与描述                      P0 输出人物实体及出现时间

  FR-025           人物跨镜头关联                      P1 给出关联依据、置信度和不确定状态

  FR-026           物体与空间关系                      P1 输出实体及实体关系

  FR-027           色彩与影调分析                      P0 输出主色、冷暖、对比度、亮度及变化描述

  FR-028           视觉风格分析                        P2 输出风格判断并明确其推断属性
  ------------------------------------------------------------------------------------------------

## 4.4 音频理解

  ID       需求               优先级 验收标准
  -------- ---------------- -------- ----------------------------------------
  FR-030   音轨提取               P0 保留源时间基准和采样率信息
  FR-031   ASR 转录               P0 输出文本、起止时间和语言信息
  FR-032   说话人分段             P1 输出 speaker ID、时间段和置信度
  FR-033   声音事件识别           P1 识别音乐、环境声、效果声等类别
  FR-034   音乐段落分析           P1 输出音乐出现、变化和结束时间
  FR-035   声画关系分析           P0 关联音频事件与画面事件，并允许标记未知
  FR-036   纯音频分析模式         P0 可在不读取视频帧的情况下分析音轨

## 4.5 剪辑与时间结构

  ID       需求              优先级 验收标准
  -------- --------------- -------- -------------------------------
  FR-040   Shot 边界             P0 每个 Shot 有明确 start/end
  FR-041   Scene 分组            P0 多个 Shot 可组成 Scene
  FR-042   镜头时长统计          P0 输出 shot duration 和统计信息
  FR-043   剪辑节奏分析          P1 可计算镜头时长分布和节奏变化
  FR-044   转场分类              P1 区分硬切及可识别的其他转场
  FR-045   Sequence 组织         P1 Scene 可组成更高层级段落

## 4.6 叙事与情绪分析

  ------------------------------------------------------------------------------------------------
  ID               需求                            优先级 验收标准
  ---------------- ---------------- --------------------- ----------------------------------------
  FR-050           事件提取                            P0 事件有时间范围、参与实体和证据

  FR-051           人物行动时间线                      P1 按时间组织人物行动

  FR-052           情绪变化分析                        P1 明确区分可观察表现和心理推断

  FR-053           叙事结构归纳                        P1 可从 Scene 聚合到 Sequence/Film

  FR-054           主题与象征分析                      P2 必须标记为高层推断，不得伪装为客观事实
  ------------------------------------------------------------------------------------------------

## 4.7 审阅、修订与导出

  ID       需求              优先级 验收标准
  -------- --------------- -------- ------------------------------------
  FR-060   时间轴浏览            P0 可按时间查看 Shot、Scene 和事件
  FR-061   证据帧查看            P0 可打开对应帧及时间码
  FR-062   分析结果审阅          P0 可查看事实、推断、置信度和来源
  FR-063   人工修订              P0 可修订镜头边界、实体和描述
  FR-064   修订历史              P0 原始模型结果不被覆盖，修订可追踪
  FR-065   JSON 导出             P0 输出符合定义的数据结构
  FR-066   Markdown 报告         P0 输出可阅读的影片/场景/镜头分析报告
  FR-067   CSV 导出              P1 可导出 Shot/Scene 表格

------------------------------------------------------------------------

# 5. 非功能需求

  ----------------------------------------------------------------------------------------------------------
  ID                      类别                    要求
  ----------------------- ----------------------- ----------------------------------------------------------
  NFR-001                 可追溯性                每项模型结论尽可能关联媒体 ID、时间范围、帧或音频片段

  NFR-002                 不确定性                不确定时允许输出 unknown / uncertain，不得强制生成肯定答案

  NFR-003                 可复现性                保存模型 ID、revision、参数、代码版本和任务时间

  NFR-004                 可扩展性                模型和处理后端通过接口适配，不与领域逻辑耦合

  NFR-005                 容错                    单个模型或媒体处理步骤失败时，任务应保留错误上下文

  NFR-006                 资源管理                支持 GPU 显存、CPU、内存、并发和任务队列控制

  NFR-007                 本地优先                核心分析流程可在本地环境运行

  NFR-008                 数据安全                默认不上传源媒体；任何云端处理必须显式配置

  NFR-009                 日志                    记录任务阶段、耗时、模型调用、异常和资源使用

  NFR-010                 可测试性                领域逻辑、媒体适配器、模型适配器和 API 均可独立测试

  NFR-011                 时间精度                内部使用统一时间单位，建议整数微秒或纳秒；显示时可转换为
                                                  timecode

  NFR-012                 版本管理                每次分析生成独立 run/version，不覆盖历史结果
  ----------------------------------------------------------------------------------------------------------

------------------------------------------------------------------------

# 6. 当前环境与已验证技术基线

## 6.1 硬件环境

-   工作站：Dell Precision 7865
-   CPU：AMD Threadripper PRO 5955WX，16 核 / 32 线程
-   GPU：NVIDIA RTX 4090 24GB
-   辅助 GPU：NVIDIA T400 4GB
-   RAM：128GB
-   主机系统：Windows 11 25H2
-   AI / Backend 环境：WSL2 Ubuntu 26.04.1 LTS

## 6.2 环境职责

  环境          职责
  ------------- -----------------------------------------------------
  Windows 11    用户媒体文件、桌面软件、文件管理和浏览器
  WSL2 Ubuntu   Python 环境、模型推理、后端服务、任务调度和开发工具
  RTX 4090      当前主要模型推理 GPU
  T400          暂不纳入当前模型推理任务

## 6.3 当前项目路径

``` text
/home/dengyu/CinematicIntelligence
```

Python 虚拟环境：

``` text
/home/dengyu/CinematicIntelligence/.venv
```

当前 Python 版本：3.12.16。\
当前 FFmpeg：`/usr/bin/ffmpeg` 8.0.1。\
当前 CUDA 可见设备设置：

``` bash
export CUDA_VISIBLE_DEVICES=0
```

项目仓库内的 WeMM 代码：

``` text
vendor/WeMM-Video
```

已记录仓库 commit：

``` text
c076ad2b6b58d5233e5d103f5b0d504755898d1c
```

## 6.4 已验证组件

  组件                        状态         说明
  --------------------------- ------------ ---------------------------------
  PyTorch 2.10.0+cu129        已验证       CUDA 推理可用
  torchvision 0.25.0+cu129    已安装       与当前 PyTorch 环境匹配
  torchcodec 0.10.0+cu129     已验证导入   视频解码相关
  Transformers 5.2.0          已验证       WeMM 模型加载和推理
  Accelerate 1.16.0           已安装       `device_map` 支持
  FFmpeg 8.0.1                已验证       系统版支持 CUDA/NVDEC/NVENC
  NVENC                       已验证       编码测试成功
  nvidia-npp-cu12 12.4.1.87   已安装       运行时通过 LD_LIBRARY_PATH 暴露
  uv 0.13.14                  已安装       Python 环境管理

不要为了消除非致命警告而盲目安装额外依赖。`liger_kernel`、Flash Linear
Attention、`causal-conv1d` 缺失时，当前模型可回退到 PyTorch
实现；它们属于性能优化路径，不是当前已证实的功能阻断原因。

## 6.5 WeMM-Video 2B 验证结果

模型：

``` text
tencent/WeMM-Video-2B
```

官方示例：

``` text
vendor/WeMM-Video/examples/transformers_video.py
```

已完成验证：

1.  模型权重可加载；
2.  静态图片输入可用；
3.  静态图像能够识别 Apollo 11 地球照片；
4.  清晰人物帧能够识别人物外观、服装和车内环境；
5.  视频输入与音频联合推理成功；
6.  对 `/tmp/test.mov` 的原生视频推理成功；
7.  生成长度由官方脚本硬编码的 128 tokens 修改为 768 tokens
    后，完整输出了视频时间线。

`/tmp/test.mov` 测试中，模型描述了：

-   00:00--00:15：蜿蜒山路、绿色山地和水体；
-   00:15--00:26：切换至车内，识别驾驶员；
-   00:26--00:58：人物近景、说话和对白；
-   00:58--01:04：返回山路与海岸远景，并提及音乐。

### 重要限制

上述测试证明推理链路可运行，并显示出初步场景分段、人物描述和音视频联合叙述能力；它不等于已验证模型的事实准确率。

尚未验证：

-   对白是否来自音轨而非画面字幕；
-   纯音频识别准确率；
-   纯视觉视频理解能力；
-   不同场景下的人物身份持续追踪；
-   长片、多段落及复杂叙事分析的稳定性；
-   镜头边界检测准确率；
-   摄影、剪辑和色彩分析的定量准确率。

### 当前官方脚本修改

已将：

``` python
output = model.generate(**inputs, max_new_tokens=128, do_sample=False)
```

改为：

``` python
output = model.generate(**inputs, max_new_tokens=768, do_sample=False)
```

修改前应保留备份。MimoCode
接手时必须检查当前文件实际状态，不得假定代码与本文完全一致。

------------------------------------------------------------------------

# 7. 技术架构建议

本章是建议架构，不代表所有组件已经安装或已经实施。MimoCode
应先检查仓库现状，再按阶段落地。

## 7.1 架构总览

建议采用模块化单体起步，保留清晰的领域边界。不要在 MVP
阶段过早拆分微服务。

``` text
                    ┌──────────────────────────┐
                    │       Web UI             │
                    │ React / TypeScript       │
                    │ Project / Timeline       │
                    │ Review / Evidence        │
                    └────────────┬─────────────┘
                                 │ HTTP / WebSocket
                    ┌────────────▼─────────────┐
                    │       API Layer          │
                    │ FastAPI                  │
                    │ Projects / Media / Runs  │
                    └────────────┬─────────────┘
                                 │
                    ┌────────────▼─────────────┐
                    │   Application Layer      │
                    │ Use Cases / Orchestration│
                    │ Analysis Pipeline        │
                    └────────────┬─────────────┘
                                 │
       ┌─────────────────────────┼─────────────────────────┐
       │                         │                         │
┌──────▼─────────┐      ┌────────▼────────┐       ┌────────▼────────┐
│ Media Pipeline │      │ Model Adapters  │       │ Domain Services │
│ FFmpeg         │      │ WeMM            │       │ Timeline        │
│ FFprobe        │      │ ASR             │       │ Shot / Scene    │
│ Scene Detect   │      │ Audio Models    │       │ Entity / Event  │
└──────┬─────────┘      └────────┬────────┘       └────────┬────────┘
       │                         │                         │
       └─────────────────────────┼─────────────────────────┘
                                 │
                    ┌────────────▼─────────────┐
                    │ Persistence Layer       │
                    │ PostgreSQL / JSONB       │
                    │ File Storage             │
                    │ Optional pgvector        │
                    └──────────────────────────┘
```

## 7.2 分层职责

### Domain

只包含业务概念、实体、值对象、领域规则和领域服务。

核心领域对象建议包括：

-   Project
-   MediaAsset
-   AnalysisRun
-   Film
-   Sequence
-   Scene
-   Shot
-   Frame
-   AudioSegment
-   TranscriptSegment
-   Person
-   Entity
-   Event
-   Observation
-   Inference
-   Evidence
-   Annotation
-   ModelExecution

Domain 不得直接依赖 FastAPI、数据库 ORM、FFmpeg、Transformers
或具体模型。

### Application

负责用例编排：

-   CreateProject
-   ImportMedia
-   ProbeMedia
-   CreateAnalysisRun
-   DetectShots
-   AnalyzeShotVisuals
-   TranscribeAudio
-   AnalyzeAudioEvents
-   BuildSceneStructure
-   AnalyzeAudiovisualRelations
-   ReviewAnalysis
-   ExportAnalysis

Application 通过接口调用 Infrastructure，不直接绑定具体工具。

### Infrastructure

实现外部依赖适配器：

-   FFmpeg / FFprobe Adapter
-   WeMM Transformers Adapter
-   ASR Adapter
-   Audio Event Adapter
-   Scene Detection Adapter
-   Database Repository
-   File Storage Adapter
-   Task Queue Adapter

### Presentation

包括 API 和 Web UI。UI
负责呈现数据、发起操作和提交人工修订，不承担模型推理或领域规则。

## 7.3 建议技术栈

  层                建议                          状态
  ----------------- ----------------------------- ----------------
  Backend API       Python + FastAPI              待实施
  数据模型          Pydantic                      待实施
  ORM / Migration   SQLAlchemy + Alembic          待决策
  Database          PostgreSQL + JSONB            待实施
  向量检索          pgvector                      非 MVP 必需
  Task Queue        Redis + Celery / RQ           待决策
  Media             FFmpeg / FFprobe              已验证系统工具
  Video VLM         Transformers + WeMM Adapter   已验证 2B 基线
  Scene Detection   PySceneDetect 或自研适配器    待验证
  ASR               独立 ASR Adapter              待选型
  Frontend          React + TypeScript            待实施
  Timeline          自定义组件或成熟时间轴组件    待选型
  UI Styling        由项目统一设计系统决定        待决策

不要因为建议表中出现某个技术就立即安装。先检查现有依赖和仓库结构，提交依赖变更理由。

------------------------------------------------------------------------

# 8. 核心数据模型

## 8.1 时间基准

所有媒体相关时间必须统一。建议数据库内部保存整数微秒：

``` text
start_us: int
end_us: int
```

时间码只作为展示层格式。不得用浮点秒作为唯一持久化时间字段。

需要处理：

-   视频帧率；
-   可变帧率视频；
-   音频采样率；
-   音视频起始偏移；
-   视频时间戳；
-   时间码显示格式；
-   转码代理与源媒体之间的时间映射。

## 8.2 核心实体关系

``` text
Project
  └── MediaAsset
        └── AnalysisRun
              └── Film
                    └── Sequence
                          └── Scene
                                └── Shot
                                      ├── Frame
                                      ├── Observation
                                      ├── Inference
                                      ├── Event
                                      ├── EntityOccurrence
                                      └── AudioVisualRelation
```

一个 AnalysisRun 对应一次分析配置和一次分析结果。重新分析应创建新
Run，不覆盖旧结果。

## 8.3 建议字段

### Project

-   id
-   name
-   description
-   created_at
-   updated_at
-   status

### MediaAsset

-   id
-   project_id
-   source_uri
-   filename
-   file_size
-   checksum
-   duration_us
-   width
-   height
-   video_codec
-   audio_codec
-   frame_rate_num
-   frame_rate_den
-   has_video
-   has_audio
-   probe_json
-   created_at

### AnalysisRun

-   id
-   media_asset_id
-   status
-   pipeline_version
-   model_manifest
-   config_json
-   started_at
-   completed_at
-   error_json

### Scene

-   id
-   analysis_run_id
-   index
-   start_us
-   end_us
-   boundary_confidence
-   summary
-   review_status

### Shot

-   id
-   scene_id
-   index
-   start_us
-   end_us
-   duration_us
-   representative_frame_id
-   shot_type
-   camera_angle
-   camera_movement
-   composition_json
-   color_analysis_json
-   review_status

### Frame

-   id
-   shot_id
-   timestamp_us
-   image_uri
-   width
-   height
-   extraction_config

### Entity

-   id
-   project_id
-   entity_type
-   canonical_name
-   description
-   attributes_json

### EntityOccurrence

-   id
-   entity_id
-   analysis_run_id
-   start_us
-   end_us
-   shot_id
-   confidence
-   evidence_ids

### Event

-   id
-   analysis_run_id
-   scene_id
-   shot_id
-   start_us
-   end_us
-   event_type
-   description
-   participant_entity_ids
-   confidence
-   evidence_ids

### AudioSegment

-   id
-   media_asset_id
-   start_us
-   end_us
-   audio_uri
-   sample_rate
-   channels

### TranscriptSegment

-   id
-   audio_segment_id
-   start_us
-   end_us
-   text
-   speaker_id
-   language
-   confidence
-   source_model

### Observation / Inference

必须区分：

-   Observation：模型或算法直接从媒体观察到的内容；
-   Inference：基于观察内容形成的推断；
-   Unknown：证据不足，无法可靠判断。

每条记录建议包含：

-   id
-   analysis_run_id
-   target_type
-   target_id
-   category
-   content
-   confidence
-   evidence_ids
-   model_execution_id
-   epistemic_status
-   review_status

`epistemic_status` 建议枚举：

-   `observed`
-   `inferred`
-   `uncertain`
-   `unknown`

`review_status` 建议枚举：

-   `unreviewed`
-   `accepted`
-   `corrected`
-   `rejected`

### Evidence

-   id
-   media_asset_id
-   evidence_type
-   start_us
-   end_us
-   frame_uri
-   audio_uri
-   text_excerpt
-   source_description

### ModelExecution

-   id
-   analysis_run_id
-   provider
-   model_id
-   model_revision
-   runtime
-   parameters_json
-   input_manifest
-   output_uri
-   started_at
-   completed_at
-   duration_ms
-   status
-   error_json

## 8.4 数据建模约束

1.  所有时间区间采用左闭右开 `[start_us, end_us)`。
2.  每个 Observation / Inference 必须尽可能指向 Evidence。
3.  置信度必须允许为空；没有可靠评分时不得伪造数值。
4.  人物身份关联必须记录关联依据和置信度。
5.  原始模型结果不可被人工修改覆盖；人工修订作为 Annotation
    或新版本保存。
6.  JSONB 用于模型特定的扩展属性，不应把全部核心业务关系塞进一个 JSON
    字段。
7.  外部媒体文件不应直接存入关系数据库。

------------------------------------------------------------------------

# 9. 分析 Pipeline

## 9.1 标准流程

``` text
Import
  ↓
Probe Media
  ↓
Validate Media
  ↓
Extract / Normalize Audio and Video References
  ↓
Detect Shot Boundaries
  ↓
Extract Representative Frames
  ↓
Visual Analysis per Shot
  ↓
Audio Transcription and Audio Event Analysis
  ↓
Entity / Person Association
  ↓
Audiovisual Alignment
  ↓
Scene and Sequence Aggregation
  ↓
Narrative / Cinematic Analysis
  ↓
Persist Results
  ↓
Human Review
  ↓
Export
```

## 9.2 Pipeline 原则

-   每个阶段独立、有输入输出契约；
-   阶段结果可缓存；
-   失败可重试；
-   重新执行某一阶段不必重复整个 Pipeline；
-   任务必须可取消；
-   记录每阶段耗时和资源使用；
-   不得把模型生成的长文本直接作为唯一数据资产；
-   尽量把长文本拆分为结构化事实、推断、事件和证据。

## 9.3 视频分析策略

MVP 建议分两级：

**第一级：Shot 级分析**

-   使用场景检测算法产生镜头候选；
-   每个 Shot 选择代表帧或多帧；
-   对单镜头进行视觉描述；
-   对长镜头按时间间隔抽样；
-   保存每帧的精确时间码。

**第二级：跨 Shot 分析**

-   将 Shot 级结果按时间组织；
-   关联重复出现的人物和实体；
-   聚合 Scene；
-   进行跨镜头动作、情绪和叙事分析。

WeMM-Video
原生视频模式可作为独立分析路径或交叉验证路径，不应在没有评估之前取代基础
Shot 级 Pipeline。

## 9.4 音频分析策略

音频处理应独立于视频处理：

-   提取原始音轨；
-   保留时间偏移和采样率；
-   ASR 输出带时间戳的片段；
-   声音事件检测输出时间段；
-   音乐检测输出时间段；
-   说话人分离作为独立可选模块；
-   最后再与视觉事件进行时间对齐。

必须能单独运行 Audio-only 分析，以验证对白识别不是由画面字幕带来的。

## 9.5 模型输出规范

模型提示词和输出 Schema 必须约束模型：

-   只描述证据支持的内容；
-   将可见事实与推断分开；
-   不确定时输出 unknown；
-   不推测人物心理，除非明确标记为 interpretation；
-   不把字幕内容自动当成音频转录；
-   不把相邻镜头中的人物自动判定为同一身份；
-   输出时间范围或关联到输入片段；
-   使用结构化 JSON 输出，并进行 Schema 校验；
-   校验失败时允许一次修复重试，之后保存错误而不是静默丢弃。

------------------------------------------------------------------------

# 10. 用户界面需求

## 10.1 MVP 页面

### 页面 A：项目列表

-   项目名称；
-   媒体数量；
-   最近分析时间；
-   分析状态；
-   创建项目入口。

### 页面 B：媒体详情 / 分析任务

-   视频元数据；
-   源媒体位置；
-   分析配置；
-   Pipeline 阶段状态；
-   GPU / CPU / 内存使用信息（可选）；
-   开始、取消、重试分析。

### 页面 C：分析工作区

建议布局：

``` text
┌─────────────────────────────────────────────────────────┐
│ Project / Film / Analysis Run                            │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  Video Viewer                  Analysis Inspector       │
│  ┌─────────────────────┐       ┌──────────────────────┐  │
│  │                     │       │ Scene / Shot        │  │
│  │    Video Frame      │       │ Observations        │  │
│  │                     │       │ Inferences          │  │
│  └─────────────────────┘       │ Entities / Events   │  │
│                                │ Evidence / Review   │  │
│                                └──────────────────────┘  │
├─────────────────────────────────────────────────────────┤
│ Timeline: Scenes / Shots / Events / Audio / Transcript   │
└─────────────────────────────────────────────────────────┘
```

### 页面 D：导出

-   导出完整报告；
-   导出 Scene / Shot JSON；
-   导出 CSV；
-   选择是否包含未经审阅的推断；
-   导出分析配置和模型清单。

## 10.2 UI 原则

-   时间轴是主要导航结构；
-   选择 Shot 时，视频画面、证据和分析面板同步；
-   Observation 与 Inference 使用不同视觉标记；
-   未审阅内容与已确认内容必须可区分；
-   不用单一"AI 总结"覆盖结构化数据；
-   人工修改必须明确保存和显示修订状态。

------------------------------------------------------------------------

# 11. 评估与质量体系

## 11.1 评估目标

建立人工标注的小型测试集，先验证核心能力，再扩充模型和数据规模。

已有讨论提出至少 20
段人工标注测试片段作为初始评估集。该数量是建议的起点，不应被视为已完成的数据集。

## 11.2 三个立即执行的模型隔离实验

### TEST-A：纯音频测试

目的：验证对白和声音识别是否真正来自音轨。

要求：

-   输入 `/tmp/test.mov` 的音频轨道；
-   不向模型提供视频帧或字幕；
-   输出逐段转录、时间戳和声音事件；
-   与人工听写结果比较；
-   记录漏词、错词、时间偏差和声音事件误判。

验收：

-   可以独立完成 Audio-only 推理；
-   输出带时间戳；
-   结果可与人工参考文本逐段比较；
-   不允许把视觉字幕作为音频证据。

### TEST-B：无音频视频测试

目的：验证视觉理解是否受音频和字幕影响。

要求：

-   生成无音轨视频副本或只提供视频帧；
-   保持与原视频相同的视觉内容；
-   使用相同采样策略；
-   输出场景、人物、动作和镜头变化；
-   与原生音视频结果比较。

验收：

-   视觉描述能够独立生成；
-   不应出现由音频内容引入的视觉事实；
-   对不确定的细节明确标注 uncertain。

### TEST-C：跨场景人物关联测试

目的：评估人物跨镜头、跨场景身份关联。

要求：

-   选择至少两次出现同一人物的镜头；
-   同时选择外观相似但身份不同的人物作为干扰；
-   输出人物实体 ID、出现时间、关联依据和置信度；
-   人工核对身份关联。

验收：

-   可以拒绝证据不足的身份关联；
-   不得仅因性别、年龄或服装相似就断言同一人；
-   结果可追溯到具体帧和时间段。

## 11.3 指标建议

  能力         指标
  ------------ ---------------------------------------
  镜头边界     Precision / Recall / F1，边界时间容差
  ASR          WER / CER
  人物检测     Precision / Recall
  人物关联     IDF1 / ID switches（适用时）
  事件识别     Precision / Recall / F1
  时间定位     平均时间偏差
  结构化输出   Schema pass rate
  证据支持     人工评审支持率
  幻觉         Unsupported claim rate
  任务运行     成功率、耗时、峰值显存

不得在没有标注数据时宣称准确率达到某个百分比。

## 11.4 质量门槛

每个模型适配器必须通过：

-   正常输入测试；
-   无音轨或无视频轨测试；
-   超短视频测试；
-   长视频或超出上下文测试；
-   不支持编码格式测试；
-   GPU OOM 或推理失败测试；
-   输出 JSON Schema 测试；
-   超时、取消和重试测试。

------------------------------------------------------------------------

# 12. 安全、隐私与数据治理

1.  默认本地处理媒体，不自动上传到第三方。
2.  云模型必须显式启用，并在任务记录中标记。
3.  API Key 通过环境变量或安全配置管理，不得写入仓库。
4.  不得将源媒体、转录文本或人物信息写入公开日志。
5.  日志默认记录文件 ID 和路径引用，不复制媒体内容。
6.  删除项目时明确区分数据库记录、代理文件、抽帧和源媒体。
7.  默认不删除用户源文件。
8.  模型仓库的 `trust_remote_code=True`
    会执行仓库提供的自定义代码；模型代码升级必须固定 revision
    并审查变更。
9.  所有模型执行结果应记录模型版本和代码版本。

------------------------------------------------------------------------

# 13. 开发阶段与实施步骤

## Phase 0：仓库审计与开发基线

目标：确认现有代码、环境和测试结果，避免重复建设或破坏已验证环境。

步骤：

1.  检查 Git 状态、分支和最近提交；
2.  检查目录结构；
3.  检查 Python 版本和 `.venv`；
4.  检查已安装依赖；
5.  检查 FFmpeg / FFprobe；
6.  检查 WeMM 仓库 commit 和本地修改；
7.  检查官方视频示例的 `max_new_tokens` 是否已改为 768；
8.  将当前已验证命令和测试输出归档；
9.  建立 `docs/` 下的架构、数据模型和测试文档；
10. 输出审计报告，列出已存在、缺失和有风险的部分。

交付物：

-   `docs/BASELINE_AUDIT.md`
-   `docs/TECHNICAL_DECISIONS.md`
-   环境检查脚本
-   可重复运行的 WeMM 2B smoke test

通过标准：

-   不修改系统 Python；
-   不破坏现有 venv；
-   不覆盖用户数据；
-   不擅自升级 PyTorch / Transformers；
-   记录所有发现的环境差异。

## Phase 1：工程骨架与媒体导入

目标：建立可运行的最小应用骨架。

步骤：

1.  创建 backend 包结构；
2.  创建配置管理；
3.  创建 FastAPI 应用；
4.  创建数据库连接与迁移；
5.  实现 Project / MediaAsset 模型；
6.  实现 FFprobe Adapter；
7.  实现媒体导入与校验；
8.  实现任务状态；
9.  创建基础 API；
10. 编写单元和集成测试。

交付物：

-   项目创建 API；
-   媒体导入 API；
-   媒体元数据查询 API；
-   数据库 migration；
-   媒体导入测试。

验收：

-   可创建项目；
-   可导入视频；
-   可获得正确的媒体元数据；
-   文件错误能返回明确原因；
-   数据库中保留可追踪记录。

## Phase 2：视频预处理与 Shot / Scene 结构

目标：建立时间结构。

步骤：

1.  实现 FFmpeg / FFprobe Adapter；
2.  实现抽帧服务；
3.  实现场景切换检测 Adapter；
4.  定义 Shot / Scene 数据模型；
5.  将检测结果转换为 Shot；
6.  生成代表帧；
7.  实现时间轴查询 API；
8.  建立测试视频和人工标注边界；
9.  计算边界 Precision / Recall / F1。

交付物：

-   视频预处理 Pipeline；
-   Shot / Scene 数据结构；
-   代表帧索引；
-   镜头检测报告。

验收：

-   时间区间不重叠或重叠时有明确解释；
-   每个 Shot 有起止时间；
-   代表帧与时间码对应；
-   可重复运行并得到可比较结果。

## Phase 3：WeMM-Video 模型适配器

目标：把当前成功的模型实验转化为稳定的应用能力。

步骤：

1.  阅读并记录官方示例的输入、预处理和生成流程；
2.  建立 `VideoUnderstandingPort` 接口；
3.  实现 `WeMMTransformersAdapter`；
4.  模型加载与推理配置分离；
5.  支持模型 revision 固定；
6.  支持 `max_new_tokens`、FPS、最大帧数、像素预算等参数；
7.  结构化模型输出；
8.  对 JSON 结果进行 Pydantic 校验；
9.  记录 GPU 显存、耗时和失败原因；
10. 编写静态图像、短视频和异常输入测试。

建议接口：

``` python
class VideoUnderstandingPort(Protocol):
    def analyze_video(
        self,
        media_uri: str,
        prompt: str,
        config: VideoAnalysisConfig,
    ) -> VideoAnalysisResult:
        ...

    def analyze_images(
        self,
        image_uris: list[str],
        prompt: str,
        config: ImageAnalysisConfig,
    ) -> ImageAnalysisResult:
        ...
```

注意：

-   实际接口可采用 async，但必须统一约定；
-   不得在 API 请求线程中直接执行长时间模型推理；
-   模型加载应复用，不应每个 Shot 重新加载；
-   对模型输出保存原始文本和解析后的结构化结果；
-   模型错误不得静默转换成空结果。

交付物：

-   WeMM Adapter；
-   模型清单；
-   推理配置；
-   Smoke test；
-   结构化输出 Schema。

验收：

-   能通过统一接口调用 WeMM；
-   可复现 `/tmp/test.mov` 的原生视频测试；
-   模型运行配置可追踪；
-   结构化输出可校验；
-   错误和资源使用可记录。

## Phase 4：音频独立分析与声画关系

目标：拆分音频能力并建立统一时间轴。

步骤：

1.  提取音频轨道；
2.  实现 Audio Adapter 接口；
3.  选定并验证 ASR 模型；
4.  输出带时间戳的 TranscriptSegment；
5.  实现纯音频测试；
6.  实现声音事件检测接口；
7.  实现音频和视频时间偏移处理；
8.  建立 AudiovisualRelation；
9.  执行 TEST-A；
10. 输出音频评估报告。

交付物：

-   Audio Pipeline；
-   ASR Adapter；
-   Transcript Schema；
-   Audio-only 测试报告；
-   视听关系数据结构。

验收：

-   无视频输入也能完成音频分析；
-   转录有时间戳；
-   音频结论有音频证据；
-   不把画面字幕混入 ASR 结果。

## Phase 5：纯视觉分析与人物关联

目标：验证视觉能力并建立跨镜头实体。

步骤：

1.  实现视频无音轨输入；
2.  执行 TEST-B；
3.  设计 Person / Entity / EntityOccurrence；
4.  建立人物出现片段；
5.  设计跨 Shot 关联策略；
6.  为关联结果保存证据帧；
7.  执行 TEST-C；
8.  评估误关联和漏关联；
9.  将观察和推断分开存储。

交付物：

-   Visual-only Pipeline；
-   人物实体模型；
-   人物关联结果；
-   评估报告。

验收：

-   纯视觉分析不依赖音频；
-   人物身份判断可追溯；
-   证据不足时可返回 unknown；
-   不把人物描述相似直接等同于身份相同。

## Phase 6：Cinematic Analysis Engine

目标：形成专业影视分析能力。

按以下顺序实现：

1.  摄影与构图；
2.  镜头景别和视角；
3.  摄影机运动；
4.  主体运动；
5.  剪辑节奏；
6.  色调与色彩；
7.  视听关系；
8.  人物行动和情绪变化；
9.  Scene / Sequence 聚合；
10. 整片分析。

每项能力必须有：

-   输入数据契约；
-   输出 Schema；
-   证据规则；
-   置信度或不确定性规则；
-   测试样本；
-   人工评估标准。

交付物：

-   Cinematic Analysis Services；
-   Scene / Sequence 聚合；
-   整片报告；
-   评估集和质量报告。

## Phase 7：Web 审阅界面

目标：将结构化分析结果转化为可审阅工作区。

步骤：

1.  创建 React / TypeScript 前端；
2.  实现项目列表；
3.  实现媒体详情；
4.  实现视频播放器；
5.  实现 Scene / Shot 时间轴；
6.  实现分析 Inspector；
7.  实现证据帧浏览；
8.  实现 Observation / Inference 区分；
9.  实现人工修订；
10. 实现修订历史；
11. 实现 JSON / Markdown 导出。

验收：

-   时间轴与播放器同步；
-   选择 Shot 可定位对应帧；
-   用户可接受、修正或拒绝模型结论；
-   原始模型结果保留；
-   导出内容与界面审阅状态一致。

## Phase 8：稳定性、性能与发布

步骤：

1.  对长视频进行压力测试；
2.  测试显存不足和任务取消；
3.  测试断点续跑；
4.  测试阶段缓存；
5.  测试并发任务；
6.  优化模型常驻和资源调度；
7.  完善日志和诊断；
8.  完成安装与启动文档；
9.  完成备份与恢复说明；
10. 建立版本发布检查清单。

验收：

-   长任务不会阻塞 API；
-   失败任务保留上下文；
-   可重试、可取消；
-   不重复执行已成功且输入未变的阶段；
-   发布环境可按文档重建。

------------------------------------------------------------------------

# 14. 建议仓库结构

以下为目标结构建议。Phase 0
必须先检查现有仓库，采用增量调整，不得直接删除或覆盖现有文件。

``` text
CinematicIntelligence/
├── docs/
│   ├── PRD.md
│   ├── BASELINE_AUDIT.md
│   ├── ARCHITECTURE.md
│   ├── DATA_MODEL.md
│   ├── PIPELINE.md
│   ├── MODEL_EVALUATION.md
│   ├── DEVELOPMENT_PLAN.md
│   └── TECHNICAL_DECISIONS.md
├── backend/
│   ├── app/
│   │   ├── domain/
│   │   │   ├── projects/
│   │   │   ├── media/
│   │   │   ├── timeline/
│   │   │   ├── analysis/
│   │   │   ├── entities/
│   │   │   └── evidence/
│   │   ├── application/
│   │   │   ├── use_cases/
│   │   │   └── ports/
│   │   ├── infrastructure/
│   │   │   ├── database/
│   │   │   ├── media/
│   │   │   ├── models/
│   │   │   ├── storage/
│   │   │   └── tasks/
│   │   ├── presentation/
│   │   │   └── api/
│   │   └── main.py
│   ├── tests/
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   └── package.json
├── scripts/
│   ├── environment_check.py
│   ├── test_wemm_smoke.py
│   ├── test_audio_only.py
│   ├── test_video_only.py
│   └── evaluate_results.py
├── tests/
│   ├── fixtures/
│   ├── annotations/
│   └── evaluation/
├── vendor/
│   └── WeMM-Video/
├── data/
│   ├── projects/
│   ├── proxies/
│   ├── frames/
│   ├── audio/
│   └── exports/
├── .env.example
├── .gitignore
└── README.md
```

不要将真实媒体素材、模型权重、API
Key、私人转录文本或大体积测试输出提交到 Git。

------------------------------------------------------------------------

# 15. API 初步设计

API 具体命名可在实现时调整，但必须保持资源边界清晰。

  Method   Endpoint                           用途
  -------- ---------------------------------- --------------
  POST     `/api/projects`                    创建项目
  GET      `/api/projects`                    项目列表
  GET      `/api/projects/{id}`               项目详情
  POST     `/api/projects/{id}/media`         导入媒体
  GET      `/api/media/{id}`                  媒体详情
  POST     `/api/media/{id}/probe`            探测媒体
  POST     `/api/media/{id}/analysis-runs`    创建分析任务
  GET      `/api/analysis-runs/{id}`          查询分析任务
  POST     `/api/analysis-runs/{id}/cancel`   取消任务
  POST     `/api/analysis-runs/{id}/retry`    重试任务
  GET      `/api/analysis-runs/{id}/scenes`   查询场景
  GET      `/api/scenes/{id}/shots`           查询镜头
  GET      `/api/shots/{id}`                  镜头详情
  GET      `/api/shots/{id}/evidence`         镜头证据
  PATCH    `/api/annotations/{id}`            修订人工标注
  GET      `/api/analysis-runs/{id}/export`   导出分析结果

长时间分析必须通过后台任务执行。API 返回 task/run ID，前端通过轮询或
WebSocket 获取进度。

------------------------------------------------------------------------

# 16. MimoCode 执行规则

MimoCode 是本项目的开发执行代理。必须遵守以下规则：

## 16.1 工作方式

1.  先读取本文及仓库现状；
2.  先审计，再实施；
3.  每个 Phase 单独提交可验证成果；
4.  每个任务先说明修改范围，再执行；
5.  完成后运行相关测试；
6.  报告实际结果，不得把计划描述成已完成；
7.  对架构或依赖作重大变更前先说明理由；
8.  不得擅自扩大产品范围；
9.  不得在没有证据时声称模型能力已验证；
10. 所有关键技术选择写入 `docs/TECHNICAL_DECISIONS.md`。

## 16.2 环境保护

-   不修改系统 Python；
-   不删除或重建 `.venv`；
-   不擅自升级 PyTorch、CUDA 相关包或 Transformers；
-   不替换系统 FFmpeg；
-   不将 T400 加入当前推理设备；
-   默认使用 `CUDA_VISIBLE_DEVICES=0`；
-   不覆盖用户已有脚本、测试素材和实验日志；
-   新增依赖前先检查是否已有等价依赖；
-   所有模型加载和代码执行必须固定版本；
-   不在未获授权时上传媒体或调用云端模型。

## 16.3 运行环境初始化参考

在 WSL2 Ubuntu 项目目录中：

``` bash
cd ~/CinematicIntelligence
source .venv/bin/activate

NPP_LIB=$(python -c 'from importlib.metadata import distribution; print(distribution("nvidia-npp-cu12").locate_file("nvidia/npp/lib"))')

export LD_LIBRARY_PATH="$NPP_LIB${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PATH="/usr/bin:/bin:$HOME/.local/bin:$PATH"
export CUDA_VISIBLE_DEVICES=0
```

FFmpeg / FFprobe 使用：

``` text
/usr/bin/ffmpeg
/usr/bin/ffprobe
```

------------------------------------------------------------------------

# 17. 首轮开发任务清单

MimoCode 第一次接手时，只执行以下任务，不要直接开始大规模编码。

## Sprint 0：交接与审计

-   [ ] 阅读本 PRD；
-   [ ] 检查 Git 状态、分支和提交；
-   [ ] 检查项目目录结构；
-   [ ] 检查 `.venv` 和依赖版本；
-   [ ] 检查 FFmpeg / FFprobe；
-   [ ] 检查 WeMM 仓库 commit；
-   [ ] 检查 `transformers_video.py` 当前生成长度；
-   [ ] 确认现有测试脚本和日志；
-   [ ] 生成 `docs/BASELINE_AUDIT.md`；
-   [ ] 列出 PRD 与现状的差异；
-   [ ] 提出 Phase 1 的最小实施计划。

Sprint 0 结束时必须向用户报告：

1.  当前已存在的功能；
2.  已验证的功能；
3.  未验证的功能；
4.  当前依赖和环境风险；
5.  需要用户决策的事项；
6.  Phase 1 的文件修改计划。

未经用户确认，不得执行大规模重构或删除旧实验代码。

## Sprint 1：最小工程骨架

只有 Sprint 0 审计完成后才开始：

-   [ ] 配置管理；
-   [ ] FastAPI 启动；
-   [ ] Project 数据模型；
-   [ ] MediaAsset 数据模型；
-   [ ] FFprobe Adapter；
-   [ ] 媒体导入用例；
-   [ ] 数据库迁移；
-   [ ] API 测试；
-   [ ] README 启动说明。

Sprint 1
的完成标准是：可以创建项目、导入媒体、探测元数据、查询媒体详情。

## Sprint 2：视频结构化

-   [ ] 抽帧服务；
-   [ ] Scene Detection Adapter；
-   [ ] Shot / Scene 模型；
-   [ ] 代表帧生成；
-   [ ] 时间轴 API；
-   [ ] 镜头边界评估。

## Sprint 3：模型能力工程化

-   [ ] VideoUnderstandingPort；
-   [ ] WeMM Adapter；
-   [ ] 模型配置；
-   [ ] 模型执行记录；
-   [ ] 结构化输出；
-   [ ] 视频 Smoke Test；
-   [ ] 资源监控。

## Sprint 4：模态隔离评估

-   [ ] TEST-A 纯音频；
-   [ ] TEST-B 无音频视频；
-   [ ] TEST-C 跨场景人物关联；
-   [ ] 形成模型能力评估报告。

------------------------------------------------------------------------

# 18. 风险与待决策事项

  ------------------------------------------------------------------------------------------------
  事项                     当前状态                处理原则
  ------------------------ ----------------------- -----------------------------------------------
  2B                       未验证                  先建立基准，不预先认定
  是否足以承担生产级分析                           

  9B / 35B 模型部署        未验证                  不能仅根据参数量推断显存可行性

  ASR 模型选择             待决策                  以中文/英文影视对白、时间戳和本地推理表现评估

  场景检测算法             待决策                  用人工标注片段比较

  人物身份关联             未验证                  先实现证据和人工复核

  PostgreSQL               建议采用，尚待确认      Phase 0 检查现状后决策
  是否作为最终数据库                               

  Redis / Celery 是否必要  待决策                  根据任务并发和运行方式决定

  前端时间轴组件           待决策                  先明确交互和数据契约

  云端模型                 可选                    默认关闭，不作为 MVP 依赖

  完整制作系统集成         后续方向                不阻塞当前 MVP
  ------------------------------------------------------------------------------------------------

------------------------------------------------------------------------

# 19. MVP 最终验收标准

MVP 只有在以下条件全部满足时才算完成：

1.  用户能够创建项目并导入视频；
2.  系统能读取并保存媒体元数据；
3.  系统能提取视频帧并检测镜头边界；
4.  系统能生成 Shot 级视觉分析；
5.  系统能独立分析音频并输出带时间戳的转录；
6.  系统能建立 Scene / Shot / Event 的时间结构；
7.  系统能把模型输出拆分为 Observation 与 Inference；
8.  关键结论可以关联 Evidence；
9.  用户能在时间轴上审阅镜头和分析结果；
10. 用户能接受、修订或拒绝模型结论；
11. 系统保留原始模型结果和人工修订历史；
12. 系统能够导出 JSON 和 Markdown；
13. 分析任务可记录、重试、取消并追踪失败；
14. 具备至少一套可重复运行的人工评估集；
15. 不会未经授权上传媒体或修改源文件。

------------------------------------------------------------------------

# 20. 给 MimoCode 的启动指令

请将以下内容作为 MimoCode 的首条任务指令：

> 你将接手 Cinematic Intelligence 项目。首先完整阅读
> `docs/PRD.md`，并将其作为当前产品需求和开发边界。
>
> 当前项目运行于 Windows 11 + WSL2 Ubuntu 26.04.1，AI 和 Backend 在 WSL2
> 中运行。项目路径为 `/home/dengyu/CinematicIntelligence`，Python 环境为
> `.venv`。主要推理 GPU 为 RTX 4090，使用
> `CUDA_VISIBLE_DEVICES=0`；不要将 T400 纳入当前推理任务。
>
> 当前已验证 Tencent WeMM-Video-2B
> 能够执行静态图片推理和原生视频音频联合推理。对 `/tmp/test.mov`
> 的测试已完成，官方示例生成长度已从 128 tokens 调整为 768
> tokens。该结果仅证明当前推理链路可运行，不代表各项影视理解能力已经通过准确性验证。
>
> **你的第一项任务是 Sprint
> 0：仓库和环境审计。不要立即编码，不要重建环境，不要升级 PyTorch /
> Transformers / CUDA 相关依赖，不要覆盖现有脚本和实验数据。**
>
> 请检查 Git 状态、目录结构、依赖版本、FFmpeg、WeMM
> 仓库版本、测试脚本和日志，核实 PRD 中的环境信息是否仍然准确。
>
> 输出
> `docs/BASELINE_AUDIT.md`，列出已存在功能、已验证能力、未验证能力、环境风险、PRD
> 与实际代码的差异，以及 Sprint 1 的最小实施计划。
>
> 如果发现必须改变现有技术选型、依赖或目录结构，先给出理由和影响，不要擅自实施。
>
> 完成 Sprint 0 后暂停并汇报，等待用户确认 Sprint
> 1。所有报告必须区分事实、推断和建议，不得虚构测试结果或宣称未执行的任务已经完成。

------------------------------------------------------------------------

# 附录 A：当前 WeMM-Video 运行参考

``` bash
cd ~/CinematicIntelligence
source .venv/bin/activate

NPP_LIB=$(python -c 'from importlib.metadata import distribution; print(distribution("nvidia-npp-cu12").locate_file("nvidia/npp/lib"))')

export LD_LIBRARY_PATH="$NPP_LIB${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PATH="/usr/bin:/bin:$HOME/.local/bin:$PATH"
export CUDA_VISIBLE_DEVICES=0

python vendor/WeMM-Video/examples/transformers_video.py \
  --model tencent/WeMM-Video-2B \
  --video /tmp/test.mov \
  --fps 1 \
  --max-frames 64 \
  --total-pixels 1048576 \
  --prompt "Analyze this video chronologically. Describe every distinct scene in order, identify scene transitions, describe the visible people and objects, and explain what actions or events occur. Track whether the same person appears across different moments. Distinguish direct visual evidence from uncertain interpretations. Also describe relevant audio, speech, and sounds, and explain how they relate to the visuals. Do not invent details."
```

注意：该脚本当前生成长度取决于本地代码中的 `max_new_tokens`
设置。运行前应检查实际值，不要仅凭本文假设它仍为 768。

# 附录 B：术语

  术语                   含义
  ---------------------- ----------------------------------
  Film                   完整电影或剧集单集
  Sequence               由多个场景构成的叙事段落
  Scene                  在相对连续的时空条件下组织的场景
  Shot                   两个剪辑边界之间的连续镜头
  Frame                  单帧画面
  Observation            直接观察到的内容
  Inference              根据观察和上下文形成的推断
  Evidence               支持某条分析结论的媒体证据
  Entity                 人物、物体、地点等可关联实体
  Event                  在特定时间范围发生的动作或事件
  AnalysisRun            一次具有独立配置和结果的分析执行
  Audiovisual Relation   音频事件与视觉事件之间的关系

------------------------------------------------------------------------

**文档结束**

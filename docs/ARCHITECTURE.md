# Cinematic Intelligence（CI）当前架构

> 状态快照：2026-12-17。本文描述**已经落地并有代码对应**的架构，不把规划当成现状。
>
> 一句话：**FilmSens parses the film; FilmMind understands it.**
> FilmSens 拆解电影，FilmMind 理解电影。
>
> 当前进度、Backlog、优先级与里程碑只看 [`DEVELOPMENT_ROADMAP.md`](DEVELOPMENT_ROADMAP.md)；
> 文档职责与更新规则见 [`DOCUMENTATION_INDEX.md`](DOCUMENTATION_INDEX.md)。架构不替代
> PRD、技术决策或评估报告；本次文档审计发现见 [`DOCUMENTATION_AUDIT.md`](DOCUMENTATION_AUDIT.md)。

## 1. 总览

**CI（Cinematic Intelligence）是大平台**，包含解析组件 **FilmSens**、理解组件
**FilmMind**，以及平台公共能力：项目/媒体/分析任务、编排、统一证据模型、人工审阅、导出与 Web 工作台。

```mermaid
flowchart LR
    V[原始视频 / 音频] --> FS

    subgraph FSBOX["FilmSens · 视觉/听觉解析 · :8001"]
        FS[OmniShotCut 镜头切分] --> KF[关键帧 + 光流测量]
        FS --> AU[librosa 声学特征 + Whisper 转写]
        KF --> PARSE[Shot 解析记录<br/>parse_status / keyframes / transcription]
        AU --> PARSE
    end

    PARSE -->|用户点击「发送给 FilmMind」<br/>POST /send-to-filmind| IMP

    subgraph CIBOX["CI 平台 · 后端 :8000 / 前端 :5173 / PostgreSQL :5432"]
        IMP[FilmSens 交接导入<br/>只读合同 filmsens-to-ci/1.0] --> RUN[AnalysisRun<br/>审核触发器 · 分片 · 证据]
        RUN -->|用户发送后，若 auto_downstream=true| P[FilmMind 人物关联]
        RUN --> C[FilmMind 影视分析]
        P --> W[WeMM-Video-2B<br/>RTX 4090 · 原生 Windows GPU]
        C --> W
        P --> O[Observations / Entities / 证据]
        C --> O
        O --> UI[CI 工作台<br/>进度、审阅、导出]
    end

    W -->|模型执行记录 / 失败原因| DB[(PostgreSQL)]
    P --> DB
    C --> DB
```

核心边界：

| 层 | 负责 | 不负责 |
|---|---|---|
| **FilmSens** | 镜头侦测/切分、时间码、关键帧、低层光流、声学特征、Whisper 转写 | 不调用语义视觉大模型；不生成权威镜头描述/情绪/叙事 |
| **FilmMind** | 镜头语义、人物关联、运动/声音事件理解、情绪/叙事与证据化解释 | 不做帧级镜头切点检测；不把采样帧间的猜测当精确剪辑点 |
| **CI 平台** | 导入、校验、持久化、任务编排、模型执行审计、证据/审阅/导出 | 不是某个单独模型；它同时承载 FilmMind 的后端实现 |

## 2. FilmSens：只做视觉层与听觉层解析

### 2.1 运行形态

- 独立 FastAPI 服务：`components/filmsens/app/main.py`，默认 <http://127.0.0.1:8001>。
- 独立虚拟环境：`components/filmsens/.venv`；独立数据目录（本机为 `data/filmsens/projects/`、`data/filmsens/config.json`）。
- 前端是单文件工作台 `components/filmsens/frontend/index.html`，不使用 CI 前端构建链。
- 可独立运行，也可由 `scripts/filmsens_up.ps1` 管理；CI 管理脚本为 `scripts/dev_up.ps1`。

### 2.2 解析管线

主入口是 `POST /project/{id}/detect`，前端按钮为「解析视频」。

1. **视觉结构**：OmniShotCut v1.5（CUDA 检测模型）给出镜头边界，转换为帧区间、时间码和 Shot。
2. **关键帧**：OpenCV 按镜头抽关键帧；代表帧用于 FilmSens 工作台证据展示。
3. **低层视觉测量**：OpenCV Farneback 光流给出 `static / slow_motion / fast_motion` 低置信度测量。
4. **听觉解析**：librosa 声学特征/启发式声音事件；配置启用 Whisper 时逐镜头转写，保留语言、分段、时间戳和来源。
5. **落盘**：`shots.json`、`keyframes/`、任务和项目状态；任务完成后项目状态为 `parsed`。

当前解析器是 `app/shot_parser.py` 的 `build_parsed_shots()`。它**不读取 `model.provider` 来选择视觉大模型**，也不调用 `analyze_shot_visual()`。

### 2.3 Shot 的解析状态与语义归属

```json
{
  "shot_id": "shot_010",
  "parse_status": "completed",
  "semantic_status": "delegated_to_filmind",
  "analysis_status": "completed",
  "timecode": {"start": 104.375, "end": 147.25},
  "keyframes": ["keyframes/..."],
  "transcription": {"text": "...", "status": "estimated", "source": "whisper_small"},
  "annotations": {
    "description": {"status": "delegated_to_filmind", "source": "FilmMind"},
    "camera_motion_measurement": {"source": "heuristic_cv2_optical_flow", "status": "estimated"}
  }
}
```

- `parse_status=completed` 表示结构、关键帧、转写等**解析**成功；`partial` 表示部分解析失败。
- 镜头描述、景别、角度、构图、运镜、人物、情绪等字段由 FilmSens 明确标为
  `delegated_to_filmind`，不再因为没配语义模型把解析任务标 failed。
- 旧的全家桶解析器 `shot_builder.py`、`visual_analysis.analyze_shot_visual()`、
  `character_analysis` 等只作为历史实验代码保留，默认流程不引用。
- `/analyze`、`/reanalyze` 旧语义入口停用，调用会返回明确提示。界面也隐藏了
  「叙事分析」等旧语义按钮。
- 已有旧项目读取时会兼容归一化：123 镜头 `cat.mp4` 的旧记录已迁移为新状态；
  重跑解析时可复用已完整的解析镜头。

### 2.4 手动发送，不自动推送

顶栏「发送给 FilmMind」调用 `POST /project/{id}/send-to-filmind`；旧的
`/send-to-ci` 保留为兼容别名。发送时：

- 校验没有正在运行的解析任务；
- 生成 `filmsens-to-ci/1.0` 只读交接包（镜头时间轴与带时间戳转写）并记录
  `ci_handoff.json`；
- 以 `X-Filmsens-Token` 鉴权调用 CI 平台导入接口；
- 记录发送结果，返回 `target_engine: FilmMind`。

**FilmSens 不会自动推送，也不会直接启动理解。** 当前交接包不搬运源媒体或关键帧文件：
FilmSens 的关键帧用于自身工作台；CI 按镜头时间码从已登记的源媒体抽代表帧，用于证据与 FilmMind 输入。

### 2.5 工作台交互

- 顶栏 Console：前端 API 调用、任务阶段、浏览器 console、服务端 `/logs` 环形缓冲日志；
- 镜头列表单击：选中镜头并把播放器定位到该镜头**起始时间码**；若元数据未就绪，
  等待 `loadedmetadata` 后落到目标；不改变播放/暂停状态；
- 媒体接口支持 `Accept-Ranges` / HTTP `206 Partial Content` / `Content-Range`，
  浏览器可真正 seek；`Range` 越界返回 `416`；
- 导出镜头表 CSV 可用；旧的语义 Markdown/HTML/剧本导出已从主界面隐藏。

## 3. 交接与 CI 平台编排

### 3.1 导入

- 平台接口：`POST /api/integrations/filmsens/imports`（`backend/app/presentation/api/filmsens.py`）。
- 同一 `export_id` 幂等；不同内容复用 ID 会被拒绝；保存合同版本、payload SHA-256 与不可变 payload 副本。
- 建/复用平台 Project、MediaAsset，创建 AnalysisRun，并把 FilmSens 时间轴保存为
  `imported_timeline`（`source_key` / `source_detector` 保留）。
- 基础流水线完成 `shot_detect` / `frame_extract`（导入时间轴时不重复用 FFmpeg 造切点，代表帧按时间码抽）。
- 响应与 Run 清单记录 `understanding_engine: FilmMind`、`auto_understanding`。

### 3.2 何时运行 FilmMind

`FILMSENS_AUTO_DOWNSTREAM` 的实际语义是：

> **不是 FilmSens 自动推送；而是用户手动点击「发送给 FilmMind」后，CI 导入成功是否自动继续运行 FilmMind 的人物关联与影视分析。**

- 本机已安装 GPU 模型栈并设置 `.env` 中 `FILMSENS_AUTO_DOWNSTREAM=true`：
  手动发送 → CI 导入 → 自动运行 FilmMind。
- 无 GPU 的环境可设 `false`：只完成导入、镜头时间轴与代表帧，不运行理解。
- `.env` 不入 Git；`.env.windows.example` 保持 `false` 作为无 GPU 基础模板。

编排实现在 `backend/app/presentation/api/filmsens.py::_run_import_workflow`：

```text
导入请求返回 202
  └─ BackgroundTasks: 基础流水线（时间轴、代表帧）
       └─ 若 auto_downstream=true
            ├─ 人物关联（person）
            └─ 影视分析（cinematic）
```

模型任务由 `task_runner` 信号量串行化（`max_concurrent_model_tasks=1`），避免同一张 RTX 4090 并发 OOM/互相覆盖。

## 4. FilmMind：语义理解在 CI 后端内

FilmMind **当前不是独立服务/独立端口**，而是 CI 后端中的理解组件，统一通过
`VideoUnderstandingPort` 调用模型适配器。权威语义结论进入平台 Observation 与证据体系。

### 4.1 人物关联（person）

`backend/app/application/use_cases/run_person_pipeline.py`：

1. 逐镜头用代表帧调用 WeMM 做人物检测（观察：可见描述、是否可识别、置信度）。
2. 对人物提及做跨镜头成对身份比较，与既有簇 exemplar 比较；保守合并（相同且高置信度才合并）。
3. 持久化 Entity、EntityOccurrence、人物外观观察与身份关联推断。
4. 证据帧、`model_execution_id`、epistemic status（observed/inferred/unknown）可追溯。

### 4.2 影视分析（cinematic）

`backend/app/application/use_cases/run_cinematic_analysis.py`：

1. **逐镜头静态档案**：代表帧 → 景别/角度/构图/动作/可见情绪/色彩印象/场景；
   写回 Shot 字段并生成 `cinematic_shot_profile` 观察与情绪推断。
2. **镜头运动分析**：对整段（无音频）采样分析摄影机/主体运动，回填 `camera_movement`。
3. **声音事件分析**：独立抽出的音轨上分析 speech/music/ambient/noise/silence 等事件。
4. **确定性聚合**：节奏、转场、声画关系、情绪时间线、Sequence 分组、模板化整片报告。

模型生成的是语义观察/推断，必须挂证据与模型执行；不会用模型去覆盖原始时间轴事实。

### 4.3 WeMM 适配器与原生 Windows GPU

`backend/app/infrastructure/models/wemm_adapter.py`：

- 模型：`tencent/WeMM-Video-2B`，revision 固定为 `f569414674a7452f60352c2981ee68f7c548e7f8`；
- 懒加载、进程内单例、GPU 串行锁、idle TTL；加载/推理失败抛出 `ModelExecutionError`，
  失败执行记录写入 `model_executions.error_json`，不伪造空成功；
- 支持 `analyze_images` / `analyze_video` / `analyze_audio`，输出文本，结构化解析由 FilmMind 完成。

本机（原生 Windows 11，RTX 4090）已落地：

| 项 | 当前配置 |
|---|---|
| PyTorch | `2.9.1+cu128`（官方 Windows 可用 CUDA wheel；原生无 torch 2.10+cu129 Windows 包） |
| torchvision | `0.24.1+cu128` |
| TorchCodec | `0.9.1` |
| Transformers / Accelerate | `5.2.0` / `1.16.0` |
| FFmpeg CLI | PATH 中 Gyan FFmpeg 9.0.2，用于平台抽帧/音轨 |
| TorchCodec shared FFmpeg | `tools/ffmpeg-shared/...8.1/bin`（Git 忽略），`dev_up.ps1` 自动前置到后端子进程 PATH |
| WeMM 权重 | 约 6.2GB，位于用户 HuggingFace 缓存；`dev_up.ps1` 检测到 snapshot 后设置本地离线加载 |
| 远程代码缓存 | `HF_MODULES_CACHE=<workspace>/data/hf-modules`，避免沙箱写入用户目录被拒 |

已实际验证 `torch.cuda.is_available()==True`，并完成真实 WeMM GPU 推理
（`model_executions.status=succeeded`，输出 `{"persons": []}`，约 167 秒，峰值显存约 6.9GB）。

**已知性能边界**：尚未安装 `flash-linear-attention` / `causal-conv1d`，WeMM 远程代码走
torch 回退路径，单镜头推理约需分钟级。短项目先验证；长片全量理解是长任务，不代表架构自动推送。

## 5. 任务状态、进度与前端展示

### 5.1 阶段状态

Run 的 `config_json.stages` 保存阶段（如 `person`、`cinematic`、`shot_detect`、`frame_extract`）：

```json
{
  "status": "running",
  "progress": {
    "phase": "person_detection",
    "completed": 10,
    "total": 123,
    "percent": 8.1,
    "updated_at": "2026-12-17T07:53:14.015107+00:00"
  }
}
```

进度是**当前阶段内**的进度，不是整条流水线的全局百分比：

- 影视分析：`preparing → shot_profiles → movement → audio_events → finalizing`；
- 人物关联：`person_detection → person_clustering → person_persisting`。

阶段状态：`queued` / `running` / `succeeded` / `failed` / `cancelled`。新一轮 queued 会清除上一轮残留进度。
每次昂贵步骤前后，后端调用 `task_runner.report_stage_progress()` 并保存/commit Run，因此页面刷新后仍可看到进度。

### 5.2 CI 工作台（frontend/src/pages/Workspace.tsx + components/RunProgress.tsx）

- 每 1.5 秒轮询 `GET /api/analysis-runs/{id}`；
- `cinematic` / `person` 的 queued 或 running 各显示一条进度条；
- 有测量值显示百分比、当前阶段中文标签、已完成/总数、更新时间；queued 或尚未回报时显示动态不确定进度条；
- 有任务进行时「运行影视分析」「运行人物关联」都禁用，避免并发；后端也互斥校验；
- 阶段从进行中变为结束后自动重新加载镜头、观察、人物等结果；不再停留在“409 已在进行中”的报错。

### 5.3 持久化与证据

- **PostgreSQL**：项目、媒体、Run、Shot/Scene、转录、导入 payload、Observation、推断、审阅、证据、
  模型执行记录等；
- **模型输出/证据帧**：`data/model_outputs/`、`data/` 下运行产物（Git 忽略）；
- **FilmSens**：独立 `data/filmsens/` 项目、解析结果、关键帧、日志（Git 忽略）；
- 所有生成语义必须能追到模型执行、证据帧/时间区间和 epistemic/review 状态；人工审阅不覆盖原始模型结果。

## 6. 关键设计决策

1. **结构事实与语义推断分开**：切点/时间码由 OmniShotCut 等专用检测器产生；WeMM 只理解内容，
   不把自由文本里猜出的时间码当精确剪辑点。
2. **WeMM 不是镜头边界检测器**：其采样帧带时间戳，可做粗粒度时序理解/事件时间定位提示；
   但采样密度有限、输出非确定性，不能替代帧级 shot boundary detection，也不直接写 EDL。
   若未来用 WeMM 给剪辑建议，只能把粗时间吸附到 OmniShotCut 切点或最近关键帧并人工确认。
3. **语义单一权威**：FilmMind 是唯一权威语义输出者；FilmSens 旧语义分析不参与交接，不写平台 Observation。
4. **手动交接原则**：FilmSens 不自动推送；用户点击发送是显式动作；之后平台是否自动运行 FilmMind 由
   `FILMSENS_AUTO_DOWNSTREAM` 决定。
5. **独立运行与独立数据**：FilmSens 用独立 venv、端口、存储；不会导入 CI 的 Python 包或数据库。
6. **不提交运行产物**：`.venv`、`tools/`、`data/`、模型权重、HF 缓存、日志、测试媒体、`.env` 均不入 Git。

## 7. 主要入口与目录

| 入口 | 位置 |
|---|---|
| FilmSens 解析器/API/Console | `components/filmsens/app/shot_parser.py`、`main.py`、`frontend/index.html` |
| FilmSens 独立运行说明 | [`components/filmsens/README.md`](../components/filmsens/README.md) |
| 交接合同/接口 | [`docs/FILMSENS_INTEGRATION.md`](FILMSENS_INTEGRATION.md) |
| 组件命名与边界 | [`docs/COMPONENTS.md`](COMPONENTS.md) |
| 平台导入/自动下游 | `backend/app/presentation/api/filmsens.py` |
| WeMM 适配器 | `backend/app/infrastructure/models/wemm_adapter.py` |
| 人物关联/影视分析管线 | `backend/app/application/use_cases/run_person_pipeline.py`、`run_cinematic_analysis.py` |
| 任务状态/进度工具 | `backend/app/application/task_runner.py` |
| CI 工作台/进度条 | `frontend/src/pages/Workspace.tsx`、`frontend/src/components/RunProgress.tsx` |
| 进度条样式 | `frontend/src/styles.css` |
| Windows 运行与 GPU 安装 | [`docs/INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md) |

## 8. 当前用户流程

1. 浏览器打开 <http://127.0.0.1:8001/>，创建/选择项目。
2. 点「解析视频」：等待 OmniShotCut、关键帧、librosa、Whisper 完成；解析状态为 `parsed/completed`。
3. 点镜头列表任意镜头：播放器跳到该镜头起始位置；查看解析结果和证据。
4. 打开顶栏 Console 查看浏览器 API、任务和 `SERVER` 日志。
5. 用户点「发送给 FilmMind」：FilmSens 生成只读交接包并发送到 CI 平台。
6. CI 导入后（`auto_understanding=true`）自动运行 FilmMind：
   - 工作区显示人物关联/影视分析进度条和百分比；
   - 一个阶段结束后自动加载观察、人物档案、镜头语义字段；
   - 用户可复核观察、修正/接受/拒绝，并导出。

更短的组件边界见 [`docs/COMPONENTS.md`](COMPONENTS.md)；具体运行命令、环境安装与
Windows 适配细节见 [`docs/INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md)。

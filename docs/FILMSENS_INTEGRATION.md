# FILMSENS_INTEGRATION — FilmSens 解析组件与 CI 平台/FilmMind 交接（CI-INT-001）

## 1. 定位

FilmSens 是 CI 平台内可独立运行的**视频解析组件**：`components/filmsens/`。
理解组件 **FilmMind** 是解析结果的下游消费者（当前运行在 CI 平台后端内，
不单独启动进程）。FilmSens 与平台使用各自的虚拟环境、进程、存储和端口，
通过版本化只读交接包连接：

```text
视频 → FilmSens
        视觉层：OmniShotCut 镜头侦测/切分、人工切点、关键帧、低层光流测量
        听觉层：声学特征、Whisper 转写
     → filmsens-to-ci/1.0 只读交接包
     → 用户手动点击「发送给 FilmMind」
     → CI 平台幂等导入（Project / MediaAsset / AnalysisRun）
     → CI 抽取代表帧
     → FilmMind（理解引擎）：人物分析 → 影视分析 → 证据化 Observation
     → 人工审阅 → 导出
```

**只接收镜头时间轴与对白转写**。FilmSens 的叙事、人物、因果、情感等语义分析
不进入 CI 的权威 Observation。FilmSens 的默认解析路径不再调用视觉语义模型，
语义视觉字段标为 `delegated_to_filmind`；`/analyze` 与 `/reanalyze` 旧语义入口
已停用。遗留的 `visual_analysis.analyze_shot_visual`、`shot_builder.py`、
`character_analysis` 等仅作历史实验代码保留，不参与本工作流。

## 2. 边界与不变量

- **媒体身份**：交接包带源文件绝对路径、SHA-256 和大小；CI 重新计算校验，
  不一致则 422 拒绝。两个服务应看到同一份只读源文件（同一主机共享卷）。
- **时间基准**：权威值是整数帧区间 `[start_frame, end_frame)`，必须从 0
  连续、无重叠、无空洞地铺满 `[0, frame_count)`；随后由 CI 用
  `fps_num/fps_den` 统一转换为整数微秒。禁止用四舍五入的秒数拼接时间轴。
- **来源**：每个 Shot 保存 `source_key`（FilmSens shot_id）与 `source_detector`
  （如 `omnishotcut_v1.5`）；`AnalysisRun.model_manifest` 记录
  `timeline_source=filmsens_import`、export_id、合同版本与 detector。
- **对白转写**：独立存储为 `transcriptions` / `transcript_segments`，通过
  `/api/analysis-runs/{id}/transcript` 读取，并在 JSON / Markdown 导出带出。
  它是上游估计证据，不是视频观察；Whisper 的 confidence 是
  `1 - no_speech_prob` 派生值，不等同于校准准确率。FilmSens 按镜头分段转写，
  Whisper 的段末时间可能略越过切点（本项目真实样本 19 段中有 11 段越界
  数十毫秒到数秒），合同保留原样、按 `shot_index` 归属，不把它伪装成
  帧级精确对齐；后续可评估改为整轨转写再对齐切点。
- **不可变与幂等**：同一 `export_id` + 同一内容重复发送返回原导入记录，不新建
  Project/Media/Run、不重复排队；同 `export_id` 不同内容拒绝覆盖。
  在 FilmSens 修改切点后再发送会生成新的 export_id/导出包，从而在 CI 新建 Run。
- **跳过重复侦测**：导入 Run 不调用 `FFmpegSceneDetector`，直接采用上游时间轴
  并交给 CI 自己的 `FFmpegFrameExtractor` 抽代表帧。后续人物/影视阶段继续
  走 CI 原有实现与证据链。导入 Run 的影视分析跳过 FFmpeg 转场打分类（避免
  用另一套切点分数冒充 OmniShotCut 结果；能力保留给原生 Run）。
- **一键后续分析**：默认 `FILMSENS_AUTO_DOWNSTREAM=true` 时，CI 的后台工作流
  在导入抽帧成功后自动串行运行人物关联、再运行影视分析；两个阶段预置为
  `queued`，期间手动触发接口会拒绝重复启动。导入接口的 `workflow_status`
  汇总三阶段终态（`succeeded/failed/cancelled`），`run_status` 仍保持 CI
  原始 Run 状态语义。某下游阶段失败不抹掉已成时间轴/代表帧，可沿用 CI 的
  阶段重试；设为 `false` 则只导入时间轴与抽帧，由用户稍后手动触发两阶段。
- **Scene 语义**：当前导入 Run 的 Scene 仍按 CI `one_to_one` 策略生成；
  FilmSens 的叙事场景分组不直接写入 CI Scene/Sequence。

## 3. 交接合同 `filmsens-to-ci/1.0`

生产者：`components/filmsens/app/ci_handoff.py::build_handoff()`；CI 严格用
Pydantic 校验 `backend/app/domain/filmsens.py::FilmsensHandoff`（`extra=forbid`）。

```json
{
  "contract_version": "filmsens-to-ci/1.0",
  "export_id": "uuid",
  "source": {"system": "filmsens", "project_id": "film_xxx", "project_name": "xxx", "exported_at": "ISO-8601"},
  "media": {
    "uri": "/shared/path/video.mov", "sha256": "64-hex", "size_bytes": 123,
    "duration_us": 64333333, "width": 1920, "height": 1080,
    "video_codec": "h264", "audio_codec": "pcm_s24le",
    "fps_num": 24, "fps_den": 1, "frame_count": 1544, "has_audio": true
  },
  "shots": [
    {"index": 0, "shot_id": "shot_001", "start_frame": 0, "end_frame": 355,
     "detector": "omnishotcut_v1.5", "raw_boundaries": [12, 255, 355],
     "accepted_boundaries": [355], "manual_edited": false}
  ],
  "transcription": {
    "status": "estimated|partial|unavailable|disabled",
    "language": "en", "model": "small", "source": "whisper_small", "error": null,
    "segments": [{"shot_index": 0, "start_us": 0, "end_us": 8000000,
                  "text": "...", "confidence": 0.4081}]
  }
}
```

说明：`manual_edited` 在 FilmSens 识别到当前切点与 detector 后处理产物不一致时
置真；当前示例的 `raw_boundaries`/`accepted_boundaries` 是原始/过滤后的全局
边界记录，最终权威仍是 `shots` 的帧区间（人工调整后以 shots 为准）。

## 4. HTTP API

前缀 `/api`（`app.presentation.api.filmsens`）：

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/integrations/filmsens/imports` | 接收 `FilmsensHandoff`（202）；同步校验、落库并提交后，后台执行导入 Run 的抽帧及默认自动的后续两阶段；返回 `created/project_id/media_id/analysis_run_id/run_status/workflow_status/status_url/transcript_url` |
| GET | `/api/integrations/filmsens/imports/{export_id}` | 查询导入/Run 当前状态（同一响应结构，无 created） |
| GET | `/api/analysis-runs/{run_id}/transcript` | 转写摘要+分段；不存在转写返回 404 |

可选鉴权：CI `.env` 设置 `FILMSENS_IMPORT_TOKEN` 后，请求必须带
`X-Filmsens-Token`；FilmSens 的 `integration.ci_token` 或 `FILMSENS_CI_TOKEN`
提供同值。可设置 `FILMSENS_IMPORT_ALLOWED_ROOT` 限定可导入的媒体根目录。
未设置 token 时只应监听 localhost，不应暴露公网。

FilmSens 自己的接口（独立进程，默认 `:8001`）：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/project/{id}/handoff` | 只读构造/检查当前交接包（不发送） |
| POST | `/project/{id}/send-to-filmind` | 用户手动触发：发送解析结果并保存 `ci_handoff.json`；旧 `/send-to-ci` 为兼容别名 |
| GET | `/project/{id}/ci-status` | 从 CI 查询最近一次导入/Run 状态 |

FilmSens 前端顶栏「发送给 FilmMind」按钮调用以上接口并轮询工作流状态。

## 5. 存储变更

Alembic revision `b7c1d9e2f4a6`（依赖 `39aa69918808`）：

- `shots.source_key`、`shots.source_detector`（可空；原生 Run 保持 NULL）。
- `filmsens_imports`：export_id 主键、合同版本、上游项目、payload SHA-256、
  payload_json 不可变审计副本，以及对应的 CI Project/Media/Run 外键。
- `transcriptions`：每 Run 一条，状态/语言/模型/来源/错误。
- `transcript_segments`：按 sequence_index 排序的分段（微秒区间、文本、置信度）。

导入 Run 的 pipeline_version 为 `0.4.0`；导入后 Run 的 `model_manifest.imported_timeline`
是服务端专有快照字段（普通 `POST /api/media/{id}/analysis-runs` 不接受伪造，
不会经过该分支）。

## 6. 启动、配置与依赖

**Windows 原生（当前本机）：**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\filmsens_up.ps1 setup
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\filmsens_up.ps1 start
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\filmsens_up.ps1 status
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\filmsens_up.ps1 logs
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\filmsens_up.ps1 stop
```

Windows 使用独立 `components\filmsens\.venv`（requirements 含 CPU torch/Whisper），
`data\filmsens\config.json`、`data\uv-cache` 以及 `tools\uv\uv.exe`（本地放置，Git 忽略）。
原生 Windows 验证与适配细节见 [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md)。

**WSL2（原有）：**

```bash
# CI（原有，不变）
source .venv/bin/activate
scripts/dev_db.sh start
python -m alembic -c backend/alembic.ini upgrade head
scripts/dev_up.sh start

# FilmSens 独立组件（在 repo root；独立 .venv / 独立日志 / 默认 :8001）
scripts/filmsens_up.sh setup     # 需 uv + Python 3.12；安装 components/filmsens/requirements.txt
scripts/filmsens_up.sh start
scripts/filmsens_up.sh status
scripts/filmsens_up.sh logs
scripts/filmsens_up.sh stop
```

首次 `start` 会把 [config.example.json](../components/filmsens/config.example.json)
复制到 `data/filmsens/config.json`（data/ 已被 Git 忽略）。默认：

- `model.provider`：历史实验字段，默认解析流程不使用。FilmSens 只做视觉/听觉解析，
  语义字段标记为 `delegated_to_filmind`；语义理解统一由用户手动发送后启动的 FilmMind 完成。
- `analysis.transcription_enabled=true`，model=small：需安装 requirements 中的
  `openai-whisper`，首次会下载模型。若要关闭可改 false。
- `shot_detection.provider=omnishotcut`，权重路径为
  `data/filmsens/models/OmniShotCut_v1.5/OmniShotCut_ckpt.pth`（权重不入 Git）。
  从上游 HuggingFace `uva-cv-lab/OmniShotCut_v1.5` 或你已有的 FilmSens 目录复制。
  依赖 `uv` 在 PATH 中；脚本用 `uv run --no-project --python 3.10.22 --with ...` 独立环境
  （`--no-project` 避免嵌套在 CI 仓库后被根 `pyproject.toml` 的 Python>=3.12 约束捕获）。
  上游 Git 依赖已钉到 commit `4f8033cbf352e3ce183d32567b51b41250105b74`。
  无权重/GPU 时可把 provider 改为 `frame_diff`，先跑通整链路。

跨 Windows/WSL 部署时，两个进程的源媒体路径必须映射到同一文件：FilmSens 配置
`integration.media_uri`（或 `send_to_ci.py --media-uri`）为 CI 可见的 POSIX
路径；CI 设置 `FILMSENS_IMPORT_ALLOWED_ROOT` 限制目录。两者最好在同一个 WSL2/
容器内运行，共享只读媒体卷；端口分离（CI API 8000、FilmSens 8001、CI 前端 5173）。

OmniShotCut 与 Whisper 均可能占 GPU，CI WeMM 与 FilmSens 的任务不要无约束并发；
当前推荐顺序执行各阶段，生产化时增加共享 GPU 准入控制。

## 7. 离线 CLI 与排障

```bash
cd components/filmsens
.venv/bin/python tools/send_to_ci.py ../../data/filmsens/projects/film_xxx --export-only /tmp/handoff.json
.venv/bin/python tools/send_to_ci.py ../../data/filmsens/projects/film_xxx \
  --ci-url http://127.0.0.1:8000 --token "$FILMSENS_CI_TOKEN"
.venv/bin/python tools/send_to_ci.py ignored --status <export_id>
```

常见拒绝：镜头时间轴不连续（先修切点使首尾相接）、源文件 SHA/大小变化、
export_id 被不同内容复用、媒体不在允许根目录、CI token 错。

## 8. 验证

- 新增合同/组件测试：`backend/tests/test_filmsens_component.py`（标准库，无 GPU/模型）。
- 新增导入集成测试：`backend/tests/test_filmsens_handoff.py`（需要测试 PostgreSQL 与
  `tests/fixtures/media/test.mov`；用 ExplodingDetector 证明导入不会重跑 FFmpeg 侦测）。
- CI 原有 pytest/shellcheck/tsc 门禁继续运行；`scripts/filmsens_up.sh` 会被
  shellcheck 检查。组件自己的 venv 与原 `.venv` 分离，避免 Pydantic/FastAPI 版本冲突。

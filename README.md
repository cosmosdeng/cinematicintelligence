# Cinematic Intelligence

[![CI](https://github.com/cosmosdeng/cinematicintelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/cosmosdeng/cinematicintelligence/actions/workflows/ci.yml)

影视素材理解与分析系统。快速定位：**当前状态、Backlog 与优先级只看
[`docs/DEVELOPMENT_ROADMAP.md`](docs/DEVELOPMENT_ROADMAP.md)**；本 README 只做简介、状态摘要和入口导航。

## 当前状态摘要（2026-12-17 仓库审计）

- **FilmSens（解析）**：`components/filmsens/`，独立 FastAPI :8001；OmniShotCut 视觉层
  结构解析、关键帧/低层光流、librosa 声学特征、Whisper 转写；不调用语义视觉大模型。
- **FilmMind（理解）**：内嵌 CI 后端 `backend/app` 的 WeMM-Video-2B 人物关联/影视语义；
  只在用户点击 FilmSens「发送给 FilmMind」后运行，不做帧级镜头切点检测。
- **当前 `main`（`dc8ce28`）本机 Windows 回归：** `116 passed, 2 warnings`（本地 pytest；
  GitHub Actions 状态未在本次审计中核实）。历史 `v0.8.0`（2026-12-15）签核记录为当时 WSL/Linux
  环境 93 passed，属于历史发布证据，不是当前环境重复执行结果。
- **质量边界：** 功能实现与自动化测试存在，不等于跨影片生产准确率已证明；现有评估多为单素材/
  小样本，泛化仍 `NEEDS_REVALIDATION`。Native Windows WeMM 已实测单次 GPU 推理，但当前约分钟级/
  镜头，长片为长任务。详见 Roadmap、审计报告和架构文档。

### 文档入口

| 文档 | 用途 |
|---|---|
| [`docs/DEVELOPMENT_ROADMAP.md`](docs/DEVELOPMENT_ROADMAP.md) | **当前进度、Backlog、优先级、里程碑唯一总入口** |
| [`docs/DOCUMENTATION_INDEX.md`](docs/DOCUMENTATION_INDEX.md) | 全部文档职责、权威、更新触发与维护规则 |
| [`docs/DOCUMENTATION_AUDIT.md`](docs/DOCUMENTATION_AUDIT.md) | 2026-12-17 仓库审计证据、冲突与未决事项 |
| [`docs/REQUIREMENT_TRACEABILITY.md`](docs/REQUIREMENT_TRACEABILITY.md) | PRD 每条 FR/NFR → 实现/测试/评估/缺口 |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | 当前架构、模块、数据流、进度与证据 |
| [`docs/COMPONENTS.md`](docs/COMPONENTS.md) · [`docs/FILMSENS_INTEGRATION.md`](docs/FILMSENS_INTEGRATION.md) | 组件职责边界 · 手动交接合同 |
| [`docs/TECHNICAL_DECISIONS.md`](docs/TECHNICAL_DECISIONS.md) · [`docs/CINEMATIC_ANALYSIS.md`](docs/CINEMATIC_ANALYSIS.md) | 已批准决策历史 · 分析能力契约 |
| [`docs/PRD.md`](docs/PRD.md) | 产品范围与原始需求（保留开发交接基线，不代表当前实现状态） |
| [`docs/INSTALL_WINDOWS.md`](docs/INSTALL_WINDOWS.md) · [`docs/INSTALL.md`](docs/INSTALL.md) | **当前原生 Windows 安装** · WSL2/Linux 历史安装 |
| [`docs/BACKUP.md`](docs/BACKUP.md) · [`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md) | 备份/恢复（WSL 基线） · 历史 v0.8.0 发布签核 |

## Windows 原生本机启动（当前）

在普通 Windows PowerShell 中（不需要 WSL，不需要管理员）：

```powershell
cd C:\Users\dengyu\project\ci
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\windows_up.ps1 start
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\windows_up.ps1 status
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\windows_up.ps1 stop
```

- CI 前端：<http://127.0.0.1:5173/>，API 文档：<http://127.0.0.1:8000/docs>
- FilmSens 独立组件：<http://127.0.0.1:8001/>
- 管理组件：`scripts\dev_db.ps1`（便携 PostgreSQL）、`scripts\dev_up.ps1`（CI）、
  `scripts\filmsens_up.ps1`（FilmSens）
- 完整环境准备、适配点与已知边界：[`docs/INSTALL_WINDOWS.md`](docs/INSTALL_WINDOWS.md)

## WSL2 环境要求（原有）

-   WSL2 Ubuntu，Python 3.12（`.venv/`，uv 管理）
-   便携版 PostgreSQL 18（`tools/pg-root/`，用户空间运行，不需 root）
-   `/usr/bin/ffmpeg`、`/usr/bin/ffprobe` 8.x（系统工具，勿用 PATH 里的静态构建）

## WSL2/Linux 启动步骤（原有环境；当前原生 Windows 用上面的 `INSTALL_WINDOWS.md`）

```bash
cd ~/CinematicIntelligence

# 一键启动：数据库 + 迁移 + API(:8000) + 前端(:5173)，并做健康检查
scripts/dev_up.sh            # 等价 scripts/dev_up.sh start
scripts/dev_up.sh status     # 查看各组件状态
scripts/dev_up.sh logs       # 跟踪 API/前端日志
scripts/dev_up.sh open       # 浏览器打开前端（open api 开 API 文档）
scripts/dev_up.sh stop       # 全部停止
```

首次运行前按 `docs/INSTALL.md` 准备 `.venv`、便携 PG 与前端依赖。

### dev_up.sh 子命令

| 子命令 | 行为 |
| --- | --- |
| `start`（默认） | 数据库 → alembic 迁移 → API → 前端，健康检查通过后输出访问地址。幂等（已在运行则跳过）；健康检查失败会回滚本次拉起的进程（数据库保留运行） |
| `stop` | 停 API/前端/数据库。按进程组停止，防止 vite 等子进程残留占端口 |
| `status` | 各组件运行状态 + 健康码（pid 文件在 `data/run/`） |
| `restart` | `stop` 后 `start` |
| `logs` | 跟踪 API 与前端日志（Ctrl-C 退出跟踪，不影响服务）；日志目录/文件缺失自动补空文件，不报错 |
| `open` | 浏览器打开页面：`open`（默认前端）或 `open api`（API 文档 `/docs`） |
| `help` | 显示用法（`--help` / `-h` 同义） |

`scripts/test_dev_up.sh`  # dev_up.sh 冒烟测试（本地跑，会接管并复原环境，
                           # 含数据库；之后跑 pytest 先 scripts/dev_db.sh start）

### 组件与端口

| 组件 | 端口 | 说明 |
| --- | --- | --- |
| 便携 PostgreSQL | 5432 | 数据目录 `data/db/`；可单独 `scripts/dev_db.sh start\|stop\|status\|psql` |
| API | 8000 | 文档 `/docs`；健康检查 `GET /api/projects` |
| 前端 | 5173 | `/api` 代理到 :8000（`frontend/vite.config.ts`） |

API/前端端口可用环境变量覆盖（默认 8000/5173），`frontend/vite.config.ts`
同读这两个变量，`/api` 代理随 `API_PORT` 走：

```bash
API_PORT=8100 FRONTEND_PORT=5273 scripts/dev_up.sh start
```

日志：`data/logs/{backend,frontend}.log`；PG 日志 `data/db/server.log`。

### 常见问题

-   **「端口被非本脚本进程占用」**：启动会拒绝执行（防止 vite 偷偷换端口）。
    纯 TCP 占坑（无 HTTP 响应）也拦，且瞬时判定、不等健康检查超时。
    用 `scripts/dev_up.sh status` 和 `ss -tlnp | grep -E '8000|5173'` 找到残留
    进程后结束，再启动。
-   **健康检查超时**：看对应日志末尾定位（通常依赖缺失或配置错误）。
    被拉起的进程若已崩溃会立即中止健康检查并回滚（不空等超时）；
    回滚已覆盖本次拉起的服务，排因后重跑即可。
-   **前端 node_modules 缺失**：`start` 自动 `npm install`（首次较慢）。
-   **本地 curl 调试无响应**：环境有 `http_proxy`，本地请求要加
    `--noproxy '*'`（见 `docs/INSTALL.md` §8）。

以下为脚本内部逐步等价命令（手动排障用）：

```bash
# 1. 激活环境（D-03：一律用 .venv 的 python，禁用 python3）
source .venv/bin/activate

# 2. 安装依赖（新增依赖时）
uv pip install -e ".[dev]"    # 或 uv pip install --python .venv/bin/python <pkg>

# 3. 启动数据库（D-05 便携版 PostgreSQL，数据目录 data/db/）
scripts/dev_db.sh start

# 4. 首次运行：创建配置（可选，均有默认值）
cp .env.example .env

# 5. 执行数据库迁移
python -m alembic -c backend/alembic.ini upgrade head

# 6. 启动 API（http://127.0.0.1:8000 ，文档 /docs）
cd backend && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 7. 另开终端启动前端（http://127.0.0.1:5173 ，/api 代理到 :8000）
cd frontend && npm install && npm run dev
```

## 运行测试

```bash
# 须先启动数据库（scripts/dev_db.sh start）
python -m pytest
```

测试自动使用 `cinematic_intelligence_test` 库（见 `.env.example` 的
`TEST_DATABASE_URL`），与开发库隔离。

## 环境自检

```bash
python scripts/environment_check.py
```

该脚本当前硬编码 `/usr/bin/ffmpeg`、`/usr/bin/ffprobe` 与 torch 2.10 期望，是原 WSL/Linux
基线工具，**不是原生 Windows（torch 2.9.1+cu128）的当前检查器**；平台化改造列入 Roadmap
`OPS-005`，本次文档审计未修改代码。

## 前端（Web 审阅界面）

```bash
cd frontend
npm install          # 首次
npm run dev          # http://127.0.0.1:5173 （/api 代理到 :8000）
npm run build        # 产出 frontend/dist
```

页面：项目列表（A）→ 媒体详情/分析任务（B）→ 分析工作区（C：播放器 +
时间轴 + Inspector + 证据帧 + 审阅）→ 导出（D）。
观察/推断分色标记；接受/修正/拒绝均可；原始模型结果永不覆盖（D-13）。

## API（PRD §15 子集）

| Method | Endpoint | 用途 |
| --- | --- | --- |
| POST | `/api/projects` | 创建项目 |
| GET | `/api/projects` | 项目列表 |
| GET | `/api/projects/{id}` | 项目详情 |
| POST | `/api/projects/{id}/media` | 导入媒体（登记本地文件路径） |
| GET | `/api/media/{id}` | 媒体详情 |
| POST | `/api/media/{id}/probe` | FFprobe 探测元数据 |
| POST | `/api/media/{id}/analysis-runs` | 创建分析任务（后台执行，202 返回） |
| GET | `/api/analysis-runs/{id}` | 查询分析任务状态 |
| POST | `/api/analysis-runs/{id}/cancel` | 取消任务（幂等；含 person/cinematic 阶段） |
| POST | `/api/analysis-runs/{id}/retry` | 重试（failed/cancelled；跳过已成阶段） |
| GET | `/api/analysis-runs/{id}/scenes` | 查询时间轴 Scene 列表 |
| GET | `/api/scenes/{id}/shots` | 查询 Scene 内 Shot 列表 |
| GET | `/api/shots/{id}` | 镜头详情（含代表帧 id） |
| GET | `/api/shots/{id}/evidence` | 镜头证据（PRD FR-061） |
| POST | `/api/analysis-runs/{id}/person-analysis` | 触发人物检测与关联（后台） |
| GET | `/api/analysis-runs/{id}/entities` | 人物实体列表 |
| GET | `/api/analysis-runs/{id}/entity-occurrences` | 实体出现（时间段+证据） |
| GET | `/api/analysis-runs/{id}/observations` | 观察/推断（observed/inferred/unknown） |
| POST | `/api/analysis-runs/{id}/cinematic-analysis` | 触发影视分析（后台） |
| GET | `/api/analysis-runs/{id}/cinematic-report` | 整片报告（Markdown） |
| GET | `/api/analysis-runs/{id}/sequences` | Sequence 段落 |
| POST | `/api/observations/{id}/review` | 人工审阅（accept/correct/reject） |
| GET | `/api/observations/{id}/annotations` | 修订历史 |
| PATCH | `/api/annotations/{id}` | 修订标注 |
| GET | `/api/analysis-runs/{id}/export` | 导出（json/markdown/csv） |
| GET | `/api/media/{id}/stream` | 媒体流（播放器） |
| GET | `/api/evidence/{id}/image` | 证据帧图片 |
| GET | `/healthz` | 健康检查 |

Sprint 2 示例（分析任务）：

```bash
curl -X POST http://127.0.0.1:8000/api/media/<MEDIA_ID>/analysis-runs \
  -H 'Content-Type: application/json' \
  -d '{"config": {"scene_threshold": 0.15}}'
# → 202 {"id": "<RUN_ID>", "status": "queued", ...}

curl http://127.0.0.1:8000/api/analysis-runs/<RUN_ID>          # 轮询至 succeeded
curl http://127.0.0.1:8000/api/analysis-runs/<RUN_ID>/scenes   # 时间轴
```

## 镜头边界评估

人工标注：`tests/annotations/test_mov_shots.json`（test.mov，16 镜头/15 切点）。
评估脚本：

```bash
python scripts/evaluate_shot_boundaries.py --thresholds 0.1 0.15 0.2 0.3 \
  --report docs/SHOT_BOUNDARY_EVALUATION.md
```

结论见 `docs/SHOT_BOUNDARY_EVALUATION.md`：阈值 0.15 在 test.mov 上
F1=1.000（默认配置已采用；单素材结论，泛化需扩充标注集）。

## 模型能力（Sprint 3）

WeMM-Video 2B 通过 `VideoUnderstandingPort` 统一调用
（`backend/app/infrastructure/models/wemm_adapter.py`），revision 固定
（D-04），模型进程内复用，GPU 推理串行化。每次执行写入
`model_executions`（配置/耗时/显存/错误可追踪），原始输出与结构化结果
归档到 `data/model_outputs/`。

Smoke Test（静态图片 + 原生视频 raw + 结构化输出）：

```bash
source .venv/bin/activate
export CUDA_VISIBLE_DEVICES=0
NPP_LIB=$(python -c 'from importlib.metadata import distribution; \
  print(distribution("nvidia-npp-cu12").locate_file("nvidia/npp/lib"))')
export LD_LIBRARY_PATH="$NPP_LIB${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

python scripts/test_wemm_smoke.py
```

示例：

```bash
curl -X POST http://127.0.0.1:8000/api/projects \
  -H 'Content-Type: application/json' \
  -d '{"name": "示例项目"}'

curl -X POST http://127.0.0.1:8000/api/projects/<PROJECT_ID>/media \
  -H 'Content-Type: application/json' \
  -d '{"source_uri": "/home/dengyu/CinematicIntelligence/tests/fixtures/media/test.mov"}'

curl -X POST http://127.0.0.1:8000/api/media/<MEDIA_ID>/probe
```

## 代码结构

``` text
backend/
├── app/
│   ├── config.py              # 配置（pydantic-settings，.env）
│   ├── domain/                # 领域模型（projects/media/timeline）
│   ├── application/           # 用例与端口（含 run_shot_pipeline）
│   ├── infrastructure/
│   │   ├── database/          # SQLAlchemy ORM + 仓库 + Alembic
│   │   └── media/             # FFprobe / 抽帧 / 场景检测 Adapter
│   └── presentation/api/      # FastAPI 路由（projects/media/timeline）
├── alembic/                   # 数据库迁移
└── tests/                     # pytest（单元 + 集成）
tests/
├── annotations/               # 人工标注（镜头边界）
├── evaluation/                # 实验产物存档
└── fixtures/MANIFEST.md       # 测试素材清单
```

## 运维文档

-   `docs/INSTALL.md` —— 环境安装与重建（含便携 PG 初始化、ML 栈、陷阱表）
-   `docs/BACKUP.md` —— 备份/恢复（`scripts/backup.sh`）
-   `docs/RELEASE_CHECKLIST.md` —— 发布签核清单
-   `scripts/dev_env.sh` —— 统一 CUDA/LD_LIBRARY_PATH 环境
-   `scripts/stress_long_video.py` —— 长任务不阻塞 API 压测

## 开发流程（分支与 PR）

自 v0.8.0 后改动走 Pull Request，不再直推 `main`：

1.  从 `main` 拉分支，命名：`feat/<简述>`、`fix/<简述>`、`docs/<简述>`、
    `ci/<简述>`
2.  本地自测：`python -m pytest` 全绿；改启动/脚本相关时跑
    `scripts/dev_up.sh start / stop` 确认行为
3.  推分支并开 PR（模板见 `.github/pull_request_template.md`）；
    命令行：`gh pr create --fill`（或网页）
4.  CI（GitHub Actions）绿后评审合并（squash 或 merge commit 均可），
    删除特性分支

## 约定

-   原生 Windows 请使用 `docs/INSTALL_WINDOWS.md` 的 PowerShell/`.venv\Scripts\python.exe` 口径。
-   **以下为 WSL/Linux 历史约定**：`.venv/bin/python` 或激活后的 `python`；**禁用 `python3`**
    （会被系统 3.14 遮蔽，见 TECHNICAL_DECISIONS D-03）。
-   **FFmpeg/FFprobe**：一律用 `/usr/bin/ffmpeg`、`/usr/bin/ffprobe`；
    PATH 中 `~/.local/bin` 的 6.0-static 遮蔽系统 8.0.1。
-   **时间**：数据库内部一律整数微秒（PRD §8.1）。
-   **模型调用**：必须固定 revision（D-04），见 `docs/TECHNICAL_DECISIONS.md`。

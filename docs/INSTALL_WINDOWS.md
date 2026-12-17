# INSTALL_WINDOWS — 在原生 Windows 上运行 CI（FilmSens + FilmMind）

本文对应 **Windows 原生本机运行**（PowerShell，不经过 WSL）。原有 WSL2 脚本仍然保留；
两边不要共用同一个 `data/db`（Linux/Windows 数据目录不互换）。
CI 是大平台，包含解析组件 FilmSens 与内嵌在平台后端中的理解组件 FilmMind；
命名与职责见 [`COMPONENTS.md`](COMPONENTS.md)。

## 1. 已验证环境

| 组件 | 本机实现 |
|---|---|
| 系统 / Shell | Windows 11，Windows PowerShell 5.1（脚本只用 PS5 兼容语法） |
| Python（CI） | 3.12.16，根目录 `.venv\Scripts\python.exe` |
| Python（FilmSens） | 3.12.16，独立 `components\filmsens\.venv\Scripts\python.exe` |
| Node / npm | v26.13.0 / 12.2.3（`frontend\node_modules` 已安装） |
| FFmpeg / FFprobe | PATH 中的 Gyan FFmpeg 9.0.2 full build（Windows 默认自动发现） |
| PostgreSQL | 18.2 Windows 便携版，`tools\pg-win\dist\pgsql\bin`，数据 `data\db`，127.0.0.1:5432 |
| GPU | RTX 4090 已可见；CI 的 WeMM GPU 栈未纳入本次 Windows 基础启动 |

## 2. 一次准备

以下运行依赖都在 Git 忽略目录（`.venv` / `tools` / `data` / `components/filmsens/.venv`），
源码仓库仍保持轻量。

### 2.1 CI Python 环境

准备 Python 3.12 与 `uv`（本机可用 `tools\uv\uv.exe`，它不是提交物），然后：

```powershell
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe fastapi "uvicorn[standard]" sqlalchemy alembic "psycopg[binary]" pydantic pydantic-settings python-multipart pillow pytest httpx
```

也可按原 `pyproject.toml` 用 `uv pip install --python .venv\Scripts\python.exe -e ".[dev]"`。
本次为避开受限沙箱的 editable build 临时目录问题，本机 `.venv` 采用上面等价的逐项安装；
pytest 的 `pythonpath = ["backend"]` 与 `dev_up.ps1 --app-dir backend` 不依赖 editable 安装。

原生 Windows 测试还安装了 `torch`（CPU wheel，用于原本 `importorskip("torch")` 的 OOM 适配器单测）。
它只是测试依赖；CI WeMM 的 GPU 推理栈见 §7。

### 2.2 PostgreSQL 18 Windows 便携版

从 EnterpriseDB 下载官方 Windows x64 binaries zip，例如：

```
https://get.enterprisedb.com/postgresql/postgresql-18.2-1-windows-x64-binaries.zip
```

解压结果要求为 `tools\pg-win\dist\pgsql\bin\initdb.exe`、`pg_ctl.exe`、`postgres.exe`。
`scripts\dev_db.ps1 start` 首次会：

- 在 `data\db` 执行 `initdb --encoding=UTF8 --locale=C --auth=trust -U <Windows用户>`；
- 以 `pg_ctl ... -o "-p 5432"` 启动用户态实例并写 `data\logs\postgres.log`；
- 创建 `cinematic_intelligence` 与 `cinematic_intelligence_test` 两个库。

只监听本机回环，`trust` 仅用于本机开发；不要用于联网环境。脚本用 `Start-Process` 启动
`pg_ctl` 并等待 `pg_isready`，避免长驻 postgres 继承管道或让调用方挂起。

### 2.3 FFmpeg / FFprobe

本机已通过 `winget install Gyan.FFmpeg` 安装 9.0.2。`backend/app/config.py` 在 win32 上默认
`shutil.which("ffmpeg")` / `shutil.which("ffprobe")`；POSIX 仍保持 `/usr/bin` 约定，避免
WSL 的 PATH 旧版遮蔽。`FFMPEG_PATH` / `FFPROBE_PATH` 环境变量可覆盖。

### 2.4 FilmSens 独立环境

```powershell
# 在仓库根；需要 tools\uv\uv.exe 或 PATH 中的 uv.exe
scripts\filmsens_up.ps1 setup
```

等价于 `uv venv components\filmsens\.venv` + `uv pip install -r components\filmsens\requirements.txt`，
使用工作区 `data\uv-cache`，不污染 CI `.venv`（FilmSens 仍用其原来的较旧 FastAPI/Pydantic 版本）。
本机 setup 已成功安装：FastAPI 0.115、Pydantic 2.8.2、OpenCV 4.11、librosa、openai-whisper、torch 2.15.0+cpu 等。

模型资产（不入 Git）：

- OmniShotCut v1.5：`data\filmsens\models\OmniShotCut_v1.5\OmniShotCut_ckpt.pth`（约 201 MiB）。
  可下载自 HuggingFace `uva-cv-lab/OmniShotCut_v1.5`，或从已有 FilmSens 安装复制。
- Whisper small：本机 `~\.cache\whisper\small.pt`。首次需要时会自动下载。
- OmniShotCut 的 Python 3.10 + CUDA PyTorch 2.5.1 环境由配置的 `uv run --no-project --with ...`
  首次自动创建/缓存到 `data\uv-cache`。`--no-project` 是关键适配：组件位于 CI 仓库内，若不传，
  uv 会向上发现 CI 的 `pyproject.toml`（要求 Python>=3.12）而拒绝 3.10。

## 3. 启动 / 停止

在普通 Windows PowerShell（不需要管理员）：

```powershell
cd C:\Users\dengyu\project\ci

# 一键：PostgreSQL + 迁移 + CI API(:8000) + CI 前端(:5173) + FilmSens(:8001)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\windows_up.ps1 start
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\windows_up.ps1 status
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\windows_up.ps1 stop
```

也可分别管理：

```powershell
scripts\dev_db.ps1 start          # 仅数据库；status/stop/restart/psql
scripts\dev_up.ps1 start          # CI 栈；stop/status/restart/logs/open
scripts\filmsens_up.ps1 start      # FilmSens 独立进程；stop/status/logs/setup
```

首次 `filmsens_up.ps1 start` 会把 `components\filmsens\config.example.json` 复制到
`data\filmsens\config.json`。访问地址：

- CI 前端：<http://127.0.0.1:5173/>
- CI API 文档：<http://127.0.0.1:8000/docs>；健康检查 `/healthz`
- FilmSens 前端：<http://127.0.0.1:8001/>；健康检查 `/health`

日志在 `data\logs\`：`backend.out.log` / `backend.err.log`、`frontend.out.log` /
`frontend.err.log`、`filmsens.out.log` / `filmsens.err.log`、`postgres.log`。
Windows venv 的 `python.exe` 是启动器，真正服务在子进程；停止脚本用 `taskkill /T /F`
终止整个进程树，避免端口残留。

端口可覆盖：`$env:API_PORT=8100; $env:FRONTEND_PORT=5273; $env:FILMSENS_PORT=8101`。

## 4. 本地 `.env` 与默认关闭自动下游

```powershell
Copy-Item .env.windows.example .env
```

`.env` 已被 Git 忽略；`scripts\dev_up.ps1` 本身也会为子进程推导数据库/FFmpeg 路径，不要求
手工复制才能启动。Windows 示例模板中 `FILMSENS_AUTO_DOWNSTREAM=false`：核心 CI 的
torch/transformers/WeMM 权重不是本机基础启动的必需依赖，先把 FilmSens 交接、时间轴、转写、
代表帧跑通；安装齐 GPU 模型栈后改为 `true`（默认代码仍为 true）即可自动串行人物与影视分析。

## 5. FilmSens → CI 原生 Windows 实测

本机已通过 FilmSens API `POST /project/film_3aa07316/send-to-ci` 发送真实样本，CI 返回：
`run_status=succeeded`、`workflow_status=succeeded`（此本地 `.env` 关闭了自动下游）。
CI 中 16 个 OmniShotCut 镜头区间保持不变、16 张代表帧全部由 Windows FFmpeg 抽出，
19 段 Whisper 转写可经 `/api/analysis-runs/{id}/transcript` 与导出读取。
测试后该样本显示在本地 CI 项目列表，可在工作区查看（`film_3aa07316` 的副本在 `data\filmsens\projects`）。

原生 Windows 上另外直接验证了 FilmSens 的两个重模型能力：

- OmniShotCut v1.5：16 镜头、帧区间 0–1544；首次冷启动含环境准备约 219 秒，缓存后约 14 秒。
- Whisper small（CPU）：第一个镜头 0–14.79s 成功返回英语文本与 2 段带时间戳分段，约 8.5 秒。

## 6. 测试

`tests\fixtures\media\test.mov` 不随仓库分发。本机从已有 FilmSens 的 `test.mov` 建了硬链接
（仅本机工作区、被 Git 忽略；也可复制或运行 `scripts\make_ci_fixture.sh` 的等价 Windows FFmpeg 命令）。

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://dengyu@127.0.0.1:5432/cinematic_intelligence_test"
.venv\Scripts\python.exe -m pytest backend\tests -o addopts="" -q
```

原生 Windows 全量结果：**109 passed**（含新增的合同、幂等导入、自动下游调度、组件纯标准库测试）。
`npx tsc -b`、FilmSens 内联 JS `node --check`、PowerShell 语法解析与 Git whitespace 检查均通过。

## 7. 本次 Windows 适配点与已知边界

已修的真实 Windows 差异：

1. FFmpeg 默认路径改为平台感知；原生 Windows 不再引用不存在的 `/usr/bin/ffmpeg`。
2. 文本文件统一显式 UTF-8。Windows 默认 `locale` 为 GBK：无 encoding 的 `Path.read_text()` 读取
   含中文的标注会 `UnicodeDecodeError`；无 encoding 的模型输出 JSON `write_text()` 会写出 GBK 字节，
   另一处 UTF-8 读取就会失败。已覆盖 backend 与相关 scripts。
3. `subprocess.run(... text=True)` 显式 `encoding="utf-8", errors="replace"`。`uv` 的 UTF-8 日志
   曾在 FilmSens 的 GBK 解码读取线程中抛 `UnicodeDecodeError`，掩盖真实检测错误。
4. FilmSens OmniShotCut 的 `uv run` 增加 `--no-project`，避免被父级 CI `pyproject.toml` 捕获。
5. PowerShell 进程/管道：`Start-Process -Wait` 会等待 postgres 长驻子孙而卡住；`pg_ctl` 仅等待
   自身，postgres 用日志文件输出；venv python 的启动器子进程用 `taskkill /T` 一起结束。
6. 所有 PowerShell 脚本对 pid 检查命令行的 workspace 路径，避免 pid 复用误杀；端口占用明确报错。

尚未在本次 Windows 基础启动中启用：

- CI 的 WeMM GPU 推理栈（`torch==2.10.0+cu129`、`torchvision`、`torchcodec`、`transformers==5.2.0`、
  `accelerate`、`nvidia-npp-cu12`）及 WeMM 的 HF 缓存未安装/复制到 Windows；原 WSL 的 13GB HF 缓存
  可通过 HuggingFace 下载或迁移到 `%USERPROFILE%\.cache\huggingface\hub`。在安装前请保持
  `FILMSENS_AUTO_DOWNSTREAM=false`，或只把 FilmSens 当镜头/转写上游使用核心 CI。GPU 栈的 Windows
  实际推理仍需单独验证，尤其是 torchcodec/vendor 自定义代码的平台行为。
- FilmSens 自己的语义分析默认 `model.provider=heuristic`（不调用外部 LLM）；需要时按组件 README
  配置本地 OpenAI 兼容服务。OmniShotCut 与 Whisper 已验证可用。

原有 WSL2 说明见 [`INSTALL.md`](INSTALL.md)；Windows 下仍可继续用 Git Bash 调旧 `.sh` 脚本，但
它们使用 WSL 路径/venv，不是本次原生 Windows 启动路径。

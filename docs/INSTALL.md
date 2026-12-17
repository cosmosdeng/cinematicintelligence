# INSTALL — 环境安装与重建（CI-DOC-001）

> Windows 原生本机运行见 [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md)（PowerShell + 便携
> PostgreSQL Windows 18.2）。本文保留原有 WSL2 Ubuntu 安装/发布复建口径。

目标：在全新 WSL2 Ubuntu + NVIDIA 环境按本文重建开发/审阅环境。
配套：`docs/BACKUP.md`（备份恢复）、`docs/RELEASE_CHECKLIST.md`（发布签核）。

## 1. 系统前置

-   WSL2 Ubuntu（实测 Ubuntu 26.04）、NVIDIA 驱动 + CUDA（RTX 4090，
    `CUDA_VISIBLE_DEVICES=0`；**不把 T400 纳入推理**，PRD §16.2）
-   系统 FFmpeg/FFprobe 8.x：`/usr/bin/ffmpeg`、`/usr/bin/ffprobe`
-   Node.js 20+（前端）
-   检查 PATH 遮蔽：`which ffmpeg python3`——若指向 `~/.local/bin`（旧版
    6.0-static / 系统 3.14），**必须用绝对路径**（TECHNICAL_DECISIONS D-03
    与 README 约定）

## 2. Python 环境（D-03：禁用 `python3`，一律 `.venv/bin/python`）

```bash
cd ~/CinematicIntelligence
uv venv .venv --python 3.12
uv pip install -e ".[dev]"            # backend 依赖（pyproject.toml）
# ML 栈按 PRD §6.4 版本表显式安装（不入 pyproject，避免污染非 GPU 场景）：
uv pip install torch==2.10.0 torchvision torchcodec \
    "transformers==5.2.0" accelerate nvidia-npp-cu12
```

版本核对：`python scripts/environment_check.py`（应全部通过）。

## 3. 便携 PostgreSQL（D-05，免 root；注意实际目录是 `tools/pg-root/`）

```bash
# 3.1 获取可重定位包并解包（一次性）
mkdir -p tools/pg-root /tmp/pg-debs && cd /tmp/pg-debs
apt-get download postgresql-18 postgresql-client-18 libpq5 liburing2
for d in *.deb; do dpkg -x "$d" ~/CinematicIntelligence/tools/pg-root; done
cd ~/CinematicIntelligence
ln -sfn ../../../share/postgresql/18 tools/pg-root/usr/lib/postgresql/18/share

# 3.2 初始化集群并建库（仅首次）
export LD_LIBRARY_PATH="$PWD/tools/pg-root/usr/lib/x86_64-linux-gnu"
tools/pg-root/usr/lib/postgresql/18/bin/initdb -D data/db -U "$USER" \
  --no-locale --encoding=UTF8
tools/pg-root/usr/lib/postgresql/18/bin/pg_ctl -D data/db -l data/db/server.log start
tools/pg-root/usr/lib/postgresql/18/bin/psql -h data/db -p 5432 -U "$USER" -d postgres \
  -c "CREATE DATABASE cinematic_intelligence;" \
  -c "CREATE DATABASE cinematic_intelligence_test;"
```

日常启停：`scripts/dev_db.sh start|stop|status|psql`（已含 LD_LIBRARY_PATH）。

## 4. 模型与 vendor（D-01/D-04）

-   WeMM-Video-2B 权重：HF 缓存 `tencent/WeMM-Video-2B`
    @ revision `f569414674a7452f60352c2981ee68f7c548e7f8`（首次推理自动下载；
    `trust_remote_code=True` 必需，升级 revision 前审查代码）
-   `vendor/WeMM-Video` @ commit `c076ad2b…`，本地含 `max_new_tokens=128→768`
    补丁（`.bak` 留存）；以 commit-hash 清单管理（.gitignore 排除 vendor/）
-   测试素材按 `tests/fixtures/MANIFEST.md` 的 SHA-256 获取（test.mov 等不入 Git）

## 5. 配置与迁移

```bash
cp .env.example .env                 # DATABASE_URL / FFPROBE_PATH / 超时等
python -m alembic -c backend/alembic.ini upgrade head
```

## 6. 统一运行环境（`scripts/dev_env.sh`）

```bash
source scripts/dev_env.sh            # CUDA_VISIBLE_DEVICES + 两个 LD_LIBRARY_PATH
source .venv/bin/activate
python -m uvicorn --app-dir backend app.main:app --host 127.0.0.1 --port 8000
```

前端（另开终端）：`cd frontend && npm install && npm run dev`
（http://127.0.0.1:5173 ，/api 代理到 :8000）。

## 7. 验证清单（重建后逐项）

```bash
python scripts/environment_check.py   # 全绿
python -m pytest                      # 全绿（需 dev_db.sh start）
python scripts/test_wemm_smoke.py     # 可选：模型冒烟（GPU）
python scripts/stress_long_video.py   # 可选：长任务不阻塞 API（需 uvicorn）
```

## 8. 已知环境陷阱

| 陷阱 | 对策 |
| --- | --- |
| `python3` 被系统 3.14 遮蔽 | 用 `.venv/bin/python`（D-03） |
| `~/.local/bin/ffmpeg` 6.0 遮蔽 8.0.1 | 用 `/usr/bin/ffmpeg` 绝对路径 |
| PG 起不来 | `LD_LIBRARY_PATH=tools/pg-root/usr/lib/x86_64-linux-gnu`（dev_db.sh 已设） |
| torch 推理缺库 | NPP：`LD_LIBRARY_PATH=$NPP_LIB:...`（dev_env.sh 已设） |
| 本机 http_proxy | 本地 curl 加 `--noproxy '*'` |

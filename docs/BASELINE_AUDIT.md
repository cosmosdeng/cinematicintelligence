# BASELINE_AUDIT — Sprint 0 仓库与环境审计

-   文档编号：CI-AUDIT-001
-   对应文档：`Cinematic_Intelligence_PRD_and_Development_Plan.md`（CI-PRD-001 v0.1）
-   执行者：MimoCode
-   日期：2026-12-11
-   状态：Sprint 0 完成，等待用户确认后进入 Sprint 1

> 本文严格区分：**[事实]** = 本次实际检查到的现状；**[推断]** =
> 基于现状的判断；**[建议]** = 待用户批准的处理方案。\
> 本次审计未修改任何环境、依赖、现有脚本或实验数据。仅新增本文件。

------------------------------------------------------------------------

# 1. 审计范围与方法

按 PRD §17 Sprint 0 清单逐项检查：

| 检查项                          | 方法                                  | 状态 |
| ------------------------------- | ------------------------------------- | ---- |
| 阅读 PRD                        | 完整读取 1795 行                      | 完成 |
| Git 状态、分支、提交            | `git status/log` 于项目根与 vendor    | 完成 |
| 项目目录结构                    | 遍历（排除 .venv / vendor 内部）      | 完成 |
| `.venv` 与依赖版本              | `uv pip list`、`python --version`     | 完成 |
| FFmpeg / FFprobe                | `ffmpeg -version`、`ffprobe`          | 完成 |
| WeMM 仓库 commit                | `git rev-parse HEAD`                  | 完成 |
| `transformers_video.py` 生成长度 | `grep max_new_tokens` + diff 备份     | 完成 |
| 现有测试脚本和日志              | 读取 scripts/、检查 /tmp 产物         | 完成 |
| GPU / CUDA / 系统               | `nvidia-smi`、`uname`、os-release     | 完成 |
| 模型缓存                        | `~/.cache/huggingface`                | 完成 |

------------------------------------------------------------------------

# 2. 环境核实结果（对照 PRD §6）

## 2.1 硬件与系统

| 项目          | PRD 记载                | 实测 **[事实]**                             | 一致 |
| ------------- | ----------------------- | ------------------------------------------- | ---- |
| GPU 主力      | RTX 4090 24GB           | RTX 4090，23028 MiB，当前占用 4655 MiB      | 是   |
| GPU 辅助      | T400 4GB                | T400 4GB，4096 MiB，占用 9 MiB              | 是   |
| 主机系统      | Windows 11 25H2         | WSL2 内核 6.18.58.1-microsoft-standard-WSL2 | 是（WSL2 侧） |
| WSL2 发行版   | Ubuntu 26.04.1 LTS      | Ubuntu 26.04.1 LTS                          | 是   |
| 项目路径      | `/home/dengyu/CinematicIntelligence` | 同左                               | 是   |
| Python        | 3.12.16                 | 3.12.16（`.venv/bin/python`）               | 是   |
| FFmpeg        | `/usr/bin/ffmpeg` 8.0.1 | 8.0.1-3ubuntu2（含 NVENC/NVDEC 相关配置）   | 是   |
| uv            | 0.13.14                 | 0.13.14                                     | 是   |

## 2.2 已安装关键依赖 **[事实]**

`uv pip list` 共 86 个包。关键项与 PRD §6.4 对照：

| 组件                     | PRD 记载          | 实测            | 一致 |
| ------------------------ | ----------------- | --------------- | ---- |
| torch                    | 2.10.0+cu129      | 2.10.0+cu129    | 是   |
| torchvision              | 0.25.0+cu129      | 0.25.0+cu129    | 是   |
| torchcodec               | 0.10.0+cu129      | 0.10.0+cu129    | 是   |
| transformers             | 5.2.0             | 5.2.0           | 是   |
| accelerate               | 1.16.0            | 1.16.0          | 是   |
| nvidia-npp-cu12          | 12.4.1.87         | 12.4.1.87       | 是   |

其他值得注意的已装包：`pydantic 2.14.4`、`librosa 1.0.1`、`soundfile 0.14.0`、`scikit-learn 1.10.0`、`scipy 1.18.1`、`numpy 2.5.4`。

**[事实]** 未安装（与 PRD 一致，非缺陷）：
`liger_kernel`、Flash Linear Attention、`causal-conv1d`（PRD §6.4
明确为性能优化路径，非功能阻断）；FastAPI、SQLAlchemy、Alembic、Celery/Redis、pgvector（PRD
标注为"待实施/待决策"，属 Phase 1+ 引入项）。

## 2.3 WeMM-Video 仓库 **[事实]**

-   路径：`vendor/WeMM-Video/`
-   HEAD：`c076ad2b6b58d5233e5d103f5b0d504755898d1c`
    （"Merge pull request #3 from Tencent/fix/native-video-rotation-clang"）
    —— 与 PRD §6.3 记载完全一致
-   本地修改：仅 `examples/transformers_video.py` 一处
    -   第 75 行 `max_new_tokens` 由 128 改为 768
    -   `diff .bak` 确认**仅此一行差异**，PRD 描述准确
-   备份存在：`examples/transformers_video.py.bak`（PRD 要求"修改前应保留备份"已满足）
-   该脚本支持 `--revision` 参数（默认 `"main"`），并使用
    `trust_remote_code=True`

## 2.4 模型与测试素材 **[事实]**

-   HF 缓存：`~/.cache/huggingface` 共 13GB，含
    `models--tencent--WeMM-Video-2B`（权重已本地缓存）
-   `/tmp/test.mov`：存在，147MB，64.33 秒，1920×1080，24fps，h264 视频轨
    \+ pcm_s24le 音频轨（与 PRD §6.5 描述的 00:00–01:04 时间线测试对应）
-   vendor 自带示例素材：`examples/media/`（apollo-11 图/视频/音频）
-   磁盘：根分区 1007G，已用 124G（13%），余量充足

------------------------------------------------------------------------

# 3. 当前已存在的功能 **[事实]**

项目目录结构（完整清单）：

``` text
CinematicIntelligence/
├── .mimocode/            # MiMoCode 会话配置
├── .venv/                # uv 管理的 Python 3.12.16 虚拟环境（86 包）
├── scripts/
│   ├── test_wemm_image.py        # 静态图片推理测试（apollo-11-earth.jpg）
│   ├── test_wemm_image_ab.py     # 图像 A/B 测试（/tmp/wemm-ab-frames）
│   ├── test_wemm_people.py       # 人物描述测试（输出到 /tmp/wemm-test）
│   └── test_wemm_video_frames.py # 视频抽帧描述测试（时间点 5/25/45/55s）
├── vendor/WeMM-Video/    # 官方仓库 @ c076ad2，含 1 行本地修改
└── docs/
    └── BASELINE_AUDIT.md # 本文件（Sprint 0 新增）
```

已存在的实验产物（均在 `/tmp`，**非**项目目录内）：

-   `/tmp/wemm-test/`：帧图片 + `frame-32.txt`、`frame-45.txt`
    等模型输出文本
-   `/tmp/wemm-ab-frames/`：7 个抽帧（5–55s）+ contact-sheet
-   `/tmp/wemm-ab-enhanced/`：8 个增强/放大帧
-   `/tmp/wemm-frame-0*.jpg`、`/tmp/wemm-contact-sheet.jpg`

**[事实]** 尚不存在（PRD §14 建议结构中的缺失项）：
`docs/` 下其余文档（PRD.md、ARCHITECTURE.md、DATA_MODEL.md、PIPELINE.md、MODEL_EVALUATION.md、DEVELOPMENT_PLAN.md、TECHNICAL_DECISIONS.md）、`backend/`、`frontend/`、`tests/`、`data/`、`README.md`、`.env.example`、`.gitignore`、`pyproject.toml`。即：**工程骨架完全未建立，当前仓库只包含模型实验代码**。

**[事实]** 项目根目录**不是 Git 仓库**（`git status` 返回 "not a git
repository"）。唯一带版本控制的是 `vendor/WeMM-Video/`。

------------------------------------------------------------------------

# 4. 已验证的能力（有证据支持）

以下为 PRD §6.5 记载且本次审计找到对应证据的能力：

| 能力                             | 证据 **[事实]**                                          | 备注 |
| -------------------------------- | -------------------------------------------------------- | ---- |
| 模型权重可加载                   | 4 个测试脚本均已产生输出                                 |      |
| 静态图片输入可用                 | `test_wemm_image.py` + `/tmp/wemm-test/` 图片             |      |
| Apollo 11 地球照片识别           | `test_wemm_image.py` 针对该图的专用提示词                |      |
| 人物外观/服装/环境描述           | `frame-32.txt`、`frame-45.txt` 内容（人物、发型、表情）  |      |
| 视频抽帧 + 帧级描述              | `test_wemm_video_frames.py` + `/tmp/wemm-ab-frames/`      |      |
| 原生视频+音频联合推理链路可运行  | PRD §6.5 记载对 `/tmp/test.mov` 测试成功（时间线叙述）    | 输出文本未在 /tmp 找到留存文件，以 PRD 记录为准 |
| 生成长度 768 tokens 生效         | `transformers_video.py:75` 实际值 = 768                  |      |

**[推断]** 从 `frame-32.txt`、`frame-45.txt` 的输出质量看，2B
模型对单帧人物的可见特征描述具体、结构化程度尚可，且能响应"区分可见与不确定"类提示词约束。

------------------------------------------------------------------------

# 5. 未验证的能力（PRD §6.5 + §18 明确列出）

以下均**无**本次审计可核实的证据，不得视为已实现：

1.  对白是否来自音轨而非画面字幕（TEST-A 未执行）
2.  纯音频识别准确率
3.  纯视觉视频理解能力（TEST-B 未执行）
4.  跨场景人物身份持续追踪（TEST-C 未执行）
5.  长片、多段落、复杂叙事分析的稳定性
6.  镜头边界检测准确率
7.  摄影、剪辑、色彩分析的定量准确率
8.  2B 模型是否足以承担生产级分析（PRD §18 首条风险）
9.  9B / 35B 部署可行性
10. ASR 模型选型（未开始）
11. 场景检测算法选型（未开始）

------------------------------------------------------------------------

# 6. 环境风险与差异清单

## 6.1 PRD 与现状的差异 **[事实]**

| #   | 差异                                                                 | 影响 **[推断]** |
| --- | -------------------------------------------------------------------- | ---------------- |
| D1  | 项目根**不是 Git 仓库**；PRD Phase 0 第 1 步假定可查 Git 状态        | 无版本控制，实验改动无历史；审计无法核对"最近提交" |
| D2  | PRD §14 建议结构中的 `docs/`、`backend/`、`tests/`、`README.md`、`.gitignore`、`pyproject.toml` 等均不存在 | Sprint 1 需从零创建工程骨架 |
| D3  | `.venv` 由 uv 创建，**无 pip 可执行文件**（`pip` command not found） | PRD/文档中若写 `pip install` 命令会失败；须用 `uv pip` |
| D4  | 测试输出与实验产物全部在 `/tmp`（易失），项目目录内无实验日志        | 重启/清理后证据丢失；PRD §16.2 要求"不覆盖实验日志"，但目前无处归档 |
| D5  | 4 个测试脚本调用模型时**未固定 revision**；vendor 示例 `--revision` 默认 `"main"` | 与 PRD §12.8"模型代码升级必须固定 revision"不符 |

## 6.2 环境风险 **[事实] + [推断]**

| #   | 风险                                                                 | 严重度 **[推断]** |
| --- | -------------------------------------------------------------------- | ---------------- |
| R1  | PRD §16.3 的初始化脚本在 `source .venv/bin/activate` 后执行 `export PATH="/usr/bin:/bin:$HOME/.local/bin:$PATH"`。实测该顺序下 `python` 仍指向 venv（因 `/usr/bin/python` 不存在），但 **`python3` 被 `/usr/bin/python3`（→ 系统 Python 3.14）遮蔽** | 中：任何脚本/命令用 `python3` 将脱离 venv 3.12.16，导致依赖缺失或版本混乱 |
| R2  | `trust_remote_code=True` 在全部脚本中启用（WeMM 自定义建模代码）     | 中：符合 WeMM 运行要求，但须按 PRD §12.8 固定 revision 并审查代码变更 |
| R3  | `/tmp/test.mov` 与全部实验产物位于易失目录                          | 低-中：建议尽快归档到 `data/` 或 `tests/fixtures/` |
| R4  | 项目无 Git 版本控制                                                  | 中：Sprint 1 起每次提交要求（PRD §16.1"每个 Phase 单独提交可验证成果"）无法满足 |
| R5  | `liger_kernel` 等优化路径缺失                                        | 低：PRD 已声明非阻断，推理走 PyTorch 回退路径 |
| R6  | 4090 当前已有 4.6GB 显存被占用（非本项目进程）                       | 低：2B 推理可用，但大模型/并发场景需预留评估 |

------------------------------------------------------------------------

# 7. 需要用户决策的事项

> **状态更新（2026-12-11）**：以下 6 项已全部获用户批准，结论记录于
> `docs/TECHNICAL_DECISIONS.md`（D-01～D-06）。Sprint 1 经用户指示暂缓，
> 待用户返回后再启动。

1.  **是否初始化 Git 仓库？** **[建议]** 在项目根执行 `git init` 并建立首次提交（排除
    `.venv/`、`vendor/`（或以 submodule/清单方式管理）、`data/`、模型权重、`/tmp`
    产物）。没有版本控制，PRD 要求的"每个 Phase 单独提交"无法执行。**未经确认不执行。**
2.  **实验产物归档策略。** **[建议]** 将 `/tmp/test.mov`（147MB）与
    `/tmp/wemm-test/`、`/tmp/wemm-ab-frames/` 等关键测试输出复制到
    `tests/fixtures/` 与 `tests/evaluation/` 下留存（不提交大媒体入
    Git）。**未经确认不执行。**
3.  **Python 调用约定。** **[建议]** 项目内所有脚本统一用
    `.venv/bin/python` 或先激活再用 `python`（不用 `python3`）；依赖安装统一用
    `uv pip`。是否同意将此写入 `TECHNICAL_DECISIONS.md`？
4.  **模型 revision 固定。** **[建议]** 为测试脚本与后续 Adapter 增加
    `revision=<commit>` 参数，取当前 HF 缓存中实际使用的 revision。是否同意？
5.  **PostgreSQL 确认。** PRD §18 将"是否采用 PostgreSQL"列为待确认项。
    Phase 1 建库前需要决定：PostgreSQL（PRD 建议）还是先用 SQLite
    起步、后迁 PostgreSQL？**[建议]** 按 PRD 走 PostgreSQL + JSONB，但需用户确认。
6.  **任务队列选型。** Redis + Celery / RQ / 进程内队列 —— PRD
    标注待决策。Sprint 1 骨架阶段可先不引入（同步 API +
    后台任务占位），是否同意？

------------------------------------------------------------------------

# 8. Phase 1（Sprint 1）最小实施计划 **[建议]**

> 前置条件：第 7 节决策 1、3、5 得到用户答复后开始。本节仅为计划，尚未实施。

目标（对应 PRD §13 Phase 1 / §17 Sprint 1）：可创建项目、导入媒体、探测元数据、查询媒体详情。

拟新增文件（全部为**新建**，不改动 `scripts/`、`vendor/` 现有内容）：

``` text
docs/TECHNICAL_DECISIONS.md      # 决策记录（含第 7 节各项结论）
docs/PRD.md                      # PRD 副本归档（自 Downloads 移入）
pyproject.toml                   # backend 包定义与依赖（fastapi, uvicorn,
                                 #   sqlalchemy, alembic, pydantic）
.gitignore                       # .venv/ data/ *.log 模型权重等
.env.example                     # 配置模板（无密钥）
backend/app/main.py              # FastAPI 入口
backend/app/config.py            # 配置管理
backend/app/domain/projects.py   # Project / MediaAsset 领域模型（Pydantic）
backend/app/domain/media.py
backend/app/infrastructure/
│   ├── database/                # SQLAlchemy 连接 + Alembic migration
│   └── media/ffprobe_adapter.py # FFprobe 封装
backend/app/application/
│   ├── use_cases/               # CreateProject / ImportMedia / ProbeMedia
│   └── ports/                   # MediaProbePort 等接口
backend/app/presentation/api/    # /api/projects /api/media 路由
backend/tests/                   # pytest 单元 + 集成测试
scripts/environment_check.py     # 环境自检（Phase 0 交付物补全）
scripts/test_wemm_smoke.py       # 可重复 smoke test（Phase 0 交付物补全）
```

API 范围（PRD §15 子集）：`POST/GET /api/projects`、`POST
/api/projects/{id}/media`、`GET /api/media/{id}`、`POST
/api/media/{id}/probe`。

验收（PRD §17 Sprint 1 标准）：

-   可创建项目；
-   可导入视频并保存源路径/校验信息；
-   FFprobe 元数据结构化入库（时长、分辨率、帧率、编解码、音轨）；
-   无效文件返回明确错误；
-   测试可重复运行通过。

环境安全约束（沿用 PRD §16.2）：不改系统 Python、不重建 `.venv`、不升级
PyTorch/Transformers/CUDA 包、不动 `vendor/WeMM-Video/`、不覆盖
`scripts/` 现有脚本。

------------------------------------------------------------------------

# 9. Phase 0 尚未完成的交付物（Sprint 0 之外）

PRD §13 Phase 0 完整交付物中，本次 Sprint 0 只覆盖审计部分。剩余：

-   [x] `docs/BASELINE_AUDIT.md`（本文件）
-   [ ] `docs/TECHNICAL_DECISIONS.md`（待第 7 节决策后填写）
-   [ ] `scripts/environment_check.py`（环境检查脚本）
-   [ ] `scripts/test_wemm_smoke.py`（可重复 WeMM 2B smoke test）
-   [ ] 已验证命令与测试输出归档（待决策 2）

------------------------------------------------------------------------

# 10. 结论

**[事实]** PRD §6
记载的硬件、系统、依赖版本、WeMM commit 与脚本修改**全部与实测一致**，交接基线可信。

**[事实]** 当前仓库处于"模型实验已验证、工程骨架为零"状态：无 Git、无
backend/frontend/docs（除本文件）、无数据库、无 API、无测试框架。

**[推断]** Sprint 1（最小工程骨架）不依赖任何未验证的模型能力，可安全先行；模型相关风险（2B
是否够用、ASR 选型等）应在 Sprint 3–4 的评估中解决，不阻塞骨架搭建。

**Sprint 0 到此暂停。等待用户对第 7 节 6 项决策的答复后，再开始 Sprint 1。**

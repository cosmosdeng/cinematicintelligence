# TECHNICAL_DECISIONS — 技术决策记录

-   文档编号：CI-DEC-001
-   对应文档：CI-PRD-001 v0.1、CI-AUDIT-001（`docs/BASELINE_AUDIT.md`）
-   记录者：MimoCode
-   日期：2026-12-11（Phase 8 签核更新 2026-12-15）
-   状态：Sprint 0 决策已获用户批准；Sprint 1–4、Phase 5–7 **已完成**；
    Phase 8 稳定性/性能/发布 **已签核**（2026-12-15，见
    `docs/RELEASE_CHECKLIST.md`）

> 本文记录用户确认的技术决策。所有后续实施必须与本文一致；如需变更，
> 先说明理由并经用户确认，再更新本文。

------------------------------------------------------------------------

# 1. Sprint 0 决策（用户于 2026-12-11 全部批准）

对应 `docs/BASELINE_AUDIT.md` §7 的 6 项待决策事项：

## D-01：初始化 Git 仓库 —— **已批准（yes）**

-   在项目根 `/home/dengyu/CinematicIntelligence` 执行 `git init` 并建立首次提交。
-   首次提交须排除：`.venv/`、`data/`、模型权重、大体积媒体、`/tmp` 产物、
    日志文件、`.mimocode/` 会话内部文件。
-   `vendor/WeMM-Video/` 自身是 Git 仓库（commit
    `c076ad2b6b58d5233e5d103f5b0d504755898d1c`，remote
    `https://github.com/Tencent/WeMM-Video.git`）。
-   **执行确认（2026-12-11）**：采用 **commit-hash 清单方式**——`.gitignore`
    整体排除 `vendor/`，其 commit 与本地修改记录于本文档。理由：该仓库存在
    本地改动（`examples/transformers_video.py` max_new_tokens 128→768，
    `.bak` 备份留存），submodule 会遮蔽本地修改；且 PRD 要求不动 vendor
    脚本与实验数据。
-   对应 PRD §16.1「每个 Phase 单独提交可验证成果」。

## D-02：归档实验产物 —— **已批准（yes）**

-   将 `/tmp/test.mov`（约 147MB）与 `/tmp/wemm-test/`、`/tmp/wemm-ab-frames/`
    等关键测试输出复制到 `tests/fixtures/` 与 `tests/evaluation/` 留存。
-   大体积媒体**不**提交进 Git（由 .gitignore 排除），仅保留于工作区并在
    fixtures 清单中登记路径与校验信息。
-   对应 PRD §16.2「不覆盖用户已有脚本、测试素材和实验日志」的补全措施
    （原产物在易失的 `/tmp`）。

## D-03：Python 调用约定 —— **已批准（yes）**

-   项目内一切 Python 调用统一使用 `.venv/bin/python` 或激活 venv 后的 `python`。
-   **禁止使用 `python3`**：实测 PRD §16.3 的 PATH 初始化顺序下，
    `python3` 被 `/usr/bin/python3`（系统 Python 3.14）遮蔽，脱离 venv 3.12.16。
-   依赖安装统一使用 `uv pip`（venv 由 uv 管理，无 pip 可执行文件）。
-   此约定适用于：脚本、文档中的命令示例、后续 backend 测试与运行命令。

## D-04：固定模型 revision —— **已批准（yes）**

-   所有模型调用（测试脚本、后续 Adapter）必须传 `revision=<固定值>`，
    不得依赖默认 `"main"`。
-   `trust_remote_code=True` 为 WeMM 运行所必需，保留启用，但须按 PRD §12.8
    固定 revision 并在升级时审查代码变更。
-   实施时以 HF 缓存 `models--tencent--WeMM-Video-2B` 中实际使用的 revision 为准，
    在此登记具体值后再写入代码。

-   实际 revision 值：`f569414674a7452f60352c2981ee68f7c548e7f8`
    （2026-12-11 查证：HF 缓存 `models--tencent--WeMM-Video-2B` 的 `main`
    ref 指向该 commit）

## D-05：数据库选型 —— **PostgreSQL（用户决策）**

-   采用 PostgreSQL（含 JSONB），与 PRD §7.3 建议一致。
-   ORM / Migration 按 PRD 建议使用 SQLAlchemy + Alembic。
-   pgvector 非 MVP 必需，暂不引入。
-   **落地方式补充（用户决策 2026-12-11）**：当前 WSL2 环境无任何
    PostgreSQL，系统安装需 sudo。经用户确认，采用**用户空间便携版
    PostgreSQL**：官方可重定位二进制置于 `tools/postgresql/`，
    数据目录 `data/db/`，以当前用户运行，不需 root。（实施目录为 `tools/pg-root/`，早期行文 `tools/postgresql/` 为笔误，以 INSTALL.md 为准。）连接串由
    `DATABASE_URL` 配置，日后可无缝切换到系统 PostgreSQL。

## D-06：任务队列 —— **Sprint 1 不引入 Redis/Celery（yes）**

-   Sprint 1 骨架阶段不引入 Redis / Celery / RQ。
-   长任务执行在后续 Sprint 以进程内后台任务占位，队列选型到需要并发调度时再决策并更新本文。

------------------------------------------------------------------------

# 2. 待决事项（沿用 PRD §18，尚未决策）

| 事项                | 状态     | 处理原则（PRD）                     |
| ------------------- | -------- | ----------------------------------- |
| 2B 是否胜任生产分析 | 未验证   | Sprint 4 模态隔离评估后判定         |
| 9B / 35B 部署       | 未验证   | 不凭参数量推断显存可行性            |
| ASR 模型选型        | 待决策   | 中英影视对白、时间戳、本地推理评估  |
| 场景检测算法        | 待决策   | 人工标注片段比较（Sprint 2）        |
| 人物身份关联        | 未验证   | 先证据 + 人工复核（TEST-C）         |
| 前端时间轴组件      | 待决策   | 先明确交互与数据契约（Phase 7 前）  |
| 云端模型            | 可选     | 默认关闭，不作为 MVP 依赖           |

------------------------------------------------------------------------

# 3. 变更记录

| 日期       | 内容                                       |
| ---------- | ------------------------------------------ |
| 2026-12-11 | D-01～D-06 经用户批准；Sprint 0 关闭       |
| 2026-12-11 | D-01 vendor 执行方式确认（commit-hash 清单）；D-04 填入实际 revision；D-05 补充用户空间便携版 PostgreSQL；Sprint 1 启动 |
| 2026-12-11 | Sprint 1 完成：便携版 PostgreSQL 18.7（tools/pg-root）、backend 骨架、Alembic 迁移、API 测试 14 项通过、README。新发现：PATH 中 `~/.local/bin/ffmpeg`（6.0-static）遮蔽 `/usr/bin/ffmpeg`（8.0.1），调用须用绝对路径（同类问题见 D-03）。按用户指示暂不 git 提交，仅本地开发。 |
| 2026-12-11 | Sprint 2 完成：Shot/Scene/Frame/AnalysisRun 模型与迁移（6335df2fe344）、抽帧与场景检测 Adapter（D-07）、分析 Pipeline、时间轴 API、镜头边界评估（CI-EVAL-001，阈值 0.15 F1=1.000 @test.mov）、标注集 tests/annotations/。测试 31 项通过。 |
| 2026-12-11 | Sprint 3 完成：VideoUnderstandingPort、WeMMTransformersAdapter（D-04 revision 固定）、ModelExecution 迁移（ea43339a56c8，D-09）、结构化输出（JSON+Pydantic+一次修复重试）、scripts/test_wemm_smoke.py 三项冒烟全部通过、资源监控入库。测试 44 项通过。 |
| 2026-12-11 | Sprint 4 完成：TEST-A/B/C 模态隔离评估（CI-EVAL-002）、人工听写基准 v2、量化脚本、`docs/MODEL_EVALUATION.md`；Adapter 扩展 analyze_audio / include_audio。2B 胜任力判定：辅助/交叉验证路径。 |
| 2026-12-11 | Phase 5 完成：Entity/EntityOccurrence/Evidence/Observation 模型（迁移 c142ae723b96）、单帧检测+成对比较+保守聚合（D-11）、Visual-only Pipeline、人物关联评估 CI-EVAL-003（pairwise 1.0，0 误/漏关联）。测试 57 项通过。 |
| 2026-12-11 | Phase 6 完成：Cinematic Analysis Engine（CI-SPEC-001 能力清单、CI-EVAL-004 质量报告）、Shot 字段回填、Sequence 表（迁移 c4d379a5d73e）、整片报告模板渲染。test.mov 实跑 18 次模型调用。 |
| 2026-12-11 | Phase 7 完成：Annotation 修订模型（迁移 138dc06140c5）、审阅/导出/媒体流 API、React+TS 前端（Vite）四页面、Playwright 走查验收通过。测试 76 项通过。 |
| 2026-12-15 | Phase 8 完成并签核：D-15 任务生命周期/阶段缓存/per-stage 提交/进程内取消/OOM 注入、超时收编 Settings、logging_config 结构化日志、长视频压测 PASS（POST 8ms / GET max 12ms @20min）、INSTALL/BACKUP/RELEASE_CHECKLIST 交付、恢复演练 11 表对账一致。测试 93 项通过。 |

# 4. Sprint 2 技术决策

## D-07：场景检测算法 —— **FFmpeg scene filter（Sprint 2 暂定）**

-   依据 TECHNICAL_DECISIONS §2 待决事项"场景检测算法：用人工标注片段比较"。
-   实施：`FFmpegSceneDetector`（`select='gt(scene,T)'`），零新增依赖
    （opencv/scenedetect 未安装，符合"新增依赖前先查等价依赖"）。
-   评估（`docs/SHOT_BOUNDARY_EVALUATION.md`，test.mov 16 镜头/15 切点人工
    标注）：阈值 0.15 时 P=R=F1=1.000；0.3 会漏检 score≈0.19 的软切。
    默认阈值定为 **0.15**。
-   **边界**：单素材结论，未在多题材素材上验证；渐变转场（叠化）未做分类
    （FR-044 属 P1）。若后续素材误报增多，再对比 PySceneDetect
    ContentDetector（需引入 opencv）并更新本决策。

## D-08：Scene 分组策略 —— **Sprint 2 为 one_to_one（暂定）**

-   镜头检测输出的是 Shot（摄影机切换），叙事级 Scene 分组（FR-041）需要
    跨镜头内容理解（Sprint 5/6 视觉分析）。
-   Sprint 2 策略 `one_to_one`：每个 Shot 独占一个 Scene，数据模型与 API
    已支持一个 Scene 含多个 Shot（有测试覆盖），分组接口 `group_shots_into_scenes`
    可扩展新策略。
-   不在无证据时用时间/时长启发式硬凑"场景"，避免产出不可解释的结构。

# 5. Sprint 3 技术决策

## D-09：ModelExecution 模型扩展 —— **（实施确认 2026-12-11）**

-   按 PRD §8.3 字段建表（迁移 `ea43339a56c8`），两处扩展：
    1.  `analysis_run_id` **可空**：模型能力测试（Sprint 3 冒烟、Sprint 4
        TEST-A/B/C）独立于时间轴 AnalysisRun；挂接分析流水线时再填。
    2.  新增 `resource_json`（JSONB）：PRD Phase 3 步骤 9 要求记录 GPU 显存，
        §8.3 无对应字段，按 §8.4 约束 6 用 JSONB 扩展字段承载。
-   `output_uri` 指向 JSON 归档文件
    `data/model_outputs/<exec_id>.json`，内容含
    `raw_text` / `structured` / `parse_error` / `resources`
    （对应"原始文本和解析后的结构化结果"要求；文件为不可变归档，
    满足 §8.4 约束 5）。

## D-10：VideoUnderstandingPort 同步约定 —— **（实施确认 2026-12-11）**

-   接口为**同步**（与既有各 Port 一致）；长推理在后台线程执行
    （复用 Sprint 2 的 BackgroundTasks 模式），不在 API 请求线程调用。
-   WeMM 模型懒加载 + 进程内单例复用；GPU 推理以锁串行化。
-   失败抛 `ModelExecutionError`，不返回空结果；结构化输出校验失败
    允许一次修复重试，仍失败保存错误（PRD §9.5）。

## 冒烟实测（2026-12-11，RTX 4090）

-   静态图片（Apollo 11 地球）：成功，10.6–11.8s，峰值显存 ~6.4GB
-   原生视频 test.mov raw（复现 §6.5）：成功，36.3s，峰值显存 ~6.6GB，
    时间线描述与基线一致（航拍公路→车内→念珠→对话）
-   结构化输出：成功，32.6s，4 timeline 段 / 1 person / 2 audio_notes /
    3 uncertainties，Pydantic 校验一次通过
-   **[事实]** 以上仅证明链路可运行且可追踪，不构成模型准确率验证
    （TEST-A/B/C 为 Sprint 4）。
| 2026-12-11 | Sprint 4 完成：TEST-A/B/C 模态隔离评估（CI-EVAL-002）、人工听写基准 v2、量化脚本、`docs/MODEL_EVALUATION.md`；Adapter 扩展 analyze_audio / include_audio。2B 胜任力判定：辅助/交叉验证路径。 |
| 2026-12-11 | Phase 5 完成：Entity/EntityOccurrence/Evidence/Observation 模型（迁移 c142ae723b96）、单帧检测+成对比较+保守聚合（D-11）、Visual-only Pipeline、人物关联评估 CI-EVAL-003（pairwise 1.0，0 误/漏关联）。测试 57 项通过。 |

# 6. Phase 5 技术决策

## D-11：跨 Shot 人物关联策略 —— **单帧检测 + 成对比较 + 保守聚合**

-   动机：CI-EVAL-002 TEST-C 中 2B 多图一次聚类出现帧索引互换
    （pairwise 0.40、高置信误合并）。
-   策略：①每 Shot 代表帧单独检测（只出可见描述，观察层）；②两帧成对
    比较，仅凭面部证据判 same/different/unknown；③仅 same 且
    confidence ≥ 0.8 合并，unknown/低置信拒绝并落 unknown 观察。
-   结果：同一素材 pairwise 1.000、0 误关联 0 漏关联（CI-EVAL-003）；
    代价为调用次数增多（32 vs 3）。
-   观察与推断分表存储：外观描述=observed，身份链接=inferred，
    证据不足=unknown/uncertain，均挂证据帧与 model_execution_id。
| 2026-12-11 | Phase 6 完成：Cinematic Analysis Engine（CI-SPEC-001 能力清单、CI-EVAL-004 质量报告）、Shot 字段回填、Sequence 表（迁移 c4d379a5d73e）、整片报告模板渲染。test.mov 实跑 18 次模型调用。 |

# 7. Phase 6 技术决策

## D-12：影视分析实现拆分 —— **确定性优先，模型只做主观项**

-   确定性：剪辑节奏/时长统计（Shot 时长）、转场分类（场景检测 score
    规则：≥0.5 硬切 / 0.15–0.5 软切候选）、色彩像素统计、声画时间重叠
    对齐、Sequence 聚合（setting 关键词归一 + 连续性）、整片报告（模板
    渲染，PRD §9.2 不以模型长文本为唯一资产）。
-   模型：构图/景别/视角/可见动作/情绪双层（单帧）、摄影机与主体运动
    （无音轨视频时序）、声音事件（独立音轨）。
-   Shot 级结果回填 PRD §8.3 Shot 字段；观察/推断分存 Observation
    （emotion_inferred 必带不确定措辞，FR-052）。
-   setting 归一化规则 `normalize_setting()` 关键词映射（vehicle_interior/
    exterior_aerial/…），修复自由文本精确匹配导致的 Sequence 碎片化。
| 2026-12-11 | Phase 7 完成：Annotation 修订模型（迁移 138dc06140c5）、审阅/导出/媒体流 API、React+TS 前端（Vite）四页面、Playwright 走查验收通过。测试 76 项通过。 |

# 8. Phase 7 技术决策

## D-13：人工修订存取 —— **Annotation 追加，Observation 原文永不覆盖**

-   FR-064/PRD §8.4-5：每次审阅（accept/correct/reject）追加一条
    Annotation，Observation.review_status 同步最新状态，content 字段
    不被修改。导出同时给 content_model 与 content_human。
-   PATCH /api/annotations/{id} 仅可改 corrected_content/note。

## D-14：前端形态 —— **React 18 + TypeScript + Vite（本地 dev/prod 同源代理）**

-   与 PRD §7.3/§14 一致；无路由库（页面状态切换）；/api 代理到 :8000。
-   媒体播放走 GET /api/media/{id}/stream（FileResponse，本地源文件不复制）；
    证据帧走 GET /api/evidence/{id}/image。
-   补齐 PRD 页面 A 需求的 GET /api/projects/{id}/media 与
    GET /api/media/{id}/analysis-runs（Run 列表，废弃 localStorage 记账）。

# 9. Phase 8 技术决策

## D-15：稳定性策略 —— **阶段缓存 + per-stage 提交 + 进程内取消**

-   缓存 key：`sha256(输入指纹 | prompt | 参数 | 版本)`；模型阶段指纹取
    图片内容 sha256 / 大文件 path+size+mtime。命中复用 model_executions
    归档（新记一行 `runtime=cache-hit, reused_from=<id>`，完整可追溯）。
-   阶段状态存 `AnalysisRun.config_json["stages"]`（零迁移）；retry/resume
    跳过 succeeded 且 key 未变的阶段。帧产物目录含 run_id 防跨 run 覆盖。
-   per-stage commit：失败保留已成阶段产物 + error_json{stage,traceback}；
    person/cinematic 不再整事务吞错。
-   取消：进程内协作式（task_runner 注册表）；进程重启孤儿 run 标 failed
    可 retry（本地单机语义，D-06 无持久化队列）。
-   超时收编 Settings（ffprobe/frame/scene/model）；torch.generate 不可强杀，
    模型超时为"标记+丢弃结果"语义（如实记录）。
-   OOM：ModelOOMError + 释放模型 + error_json 标注，可 retry（真 OOM
    未跑，注入模拟，用户定口径）。

| 2026-12-15 | Phase 8 完成：task_runner 生命周期统一（cancel/retry/孤儿回收）、阶段缓存+断点续跑（D-15）、超时/并发/OOM 配置化、`logging_config.py` 结构化日志、长视频压测（stress_long_video.py PASS）、INSTALL/BACKUP/RELEASE_CHECKLIST 交付、§11.4 八项门槛全过。测试 93 项通过。 |

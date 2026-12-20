# Cinematic Intelligence 文档索引与治理规则

- 文档编号：CI-DOC-INDEX-001
- 首次建立：2026-12-17
- 适用仓库：`cosmosdeng/cinematicintelligence`
- 状态入口：[`DEVELOPMENT_ROADMAP.md`](DEVELOPMENT_ROADMAP.md)（当前进度、Backlog、优先级、里程碑的**唯一总入口**）

本文件回答“每份文档负责什么、谁是权威、什么时候必须更新”。它不重复产品需求、架构细节或评估结论。

## 1. 阅读与权威顺序

1. 代码、迁移、测试、脚本、CI 与发布产物：判断“是否真的实现/通过”的最终事实。
2. [`DEVELOPMENT_ROADMAP.md`](DEVELOPMENT_ROADMAP.md)：当前状态摘要、Backlog、优先级、里程碑。
3. [`TECHNICAL_DECISIONS.md`](TECHNICAL_DECISIONS.md)：用户已批准的技术决策及历史；追加，不重写旧决定。
4. [`ARCHITECTURE.md`](ARCHITECTURE.md)、[`COMPONENTS.md`](COMPONENTS.md)、[`FILMSENS_INTEGRATION.md`](FILMSENS_INTEGRATION.md)：当前架构、职责边界、交接合同。
5. [`PRD.md`](PRD.md)：产品愿景、范围、原始需求；需求是否实现看追踪表，不改需求来迁就实现。
6. Evaluation/quality 报告：特定日期、样本、方法下的实测结论与局限；不是当前泛化能力保证。
7. 历史快照：保持原样；当前状态只看 Roadmap 与当前架构文档。

使用状态词：`DONE`（实现+验收证据）、`IN_PROGRESS`、`PLANNED`（已批准待做）、`PROPOSED`（建议，待用户批准）、`BLOCKED`、`DEFERRED`、`NEEDS_REVALIDATION`。**`PROPOSED` 不因写进文档就变成已批准。**

## 2. 全部 Markdown 文档清单

盘点日期：2026-12-17。共 24 份 Markdown（含新建的 INDEX/AUDIT/REQUIREMENT_TRACEABILITY 三份治理文档）；另有非 Markdown 的 `.github/workflows/ci.yml` 作为实际 CI 闸门单独登记。未发现 `CODEOWNERS`；维护责任写为“仓库维护者”。

| 文档 | 唯一职责 / 权威范围 | 维护责任 | 何时更新 |
|---|---|---|---|
| [`README.md`](../README.md) | 项目简介、经审计的当前状态摘要、Windows 快速启动、文档入口 | 仓库维护者 | 能力、入口、状态摘要变化；Backlog 只在 Roadmap |
| [`DEVELOPMENT_ROADMAP.md`](DEVELOPMENT_ROADMAP.md) | 当前进度、已完成阶段、Backlog、优先级、里程碑、验收标准；唯一状态总入口 | 仓库维护者 | 任务被接受/状态变化、审计完成、里程碑调整 |
| [`PRD.md`](PRD.md) | 产品愿景、范围、MVP/非目标、原始 FR/NFR、需求验收意图 | 产品负责人（当前用户） | 产品范围/需求变更；旧环境基线只加注，不改原始需求 |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | 当前组件、部署、数据流、进度、证据与设计边界 | 架构/维护者 | 组件、部署、接口、数据流、运行行为变化 |
| [`COMPONENTS.md`](COMPONENTS.md) | FilmSens / FilmMind / CI 三个名称的职责与边界 | 架构/维护者 | 解析/理解/平台职责边界变化 |
| [`FILMSENS_INTEGRATION.md`](FILMSENS_INTEGRATION.md) | FilmSens→CI/FilmMind 的只读交接合同、版本、鉴权、幂等、导入行为 | FilmSens + 平台维护者 | 交接 schema、协议版本、接口或导入语义变化 |
| [`TECHNICAL_DECISIONS.md`](TECHNICAL_DECISIONS.md) | 已批准技术决策及历史变更记录（D-01…D-15 原样保留） | 架构/用户批准 | 新决定获批后追加；不覆盖旧决定；待批准项见审计报告 |
| [`CINEMATIC_ANALYSIS.md`](CINEMATIC_ANALYSIS.md) | 影视分析十项能力契约：输入、输出 Schema、证据/置信度、评估标准 | FilmMind 维护者 | 分析行为、Schema、证据规则变化 |
| [`CINEMATIC_QUALITY.md`](CINEMATIC_QUALITY.md) | Phase 6 质量报告：单素材人工抽查结果、局限（历史实验） | 评估执行者 | 不改旧结果；新实验另加日期 addendum/新报告 |
| [`MODEL_EVALUATION.md`](MODEL_EVALUATION.md) | 模态隔离评估 TEST-A/B/C：CER/WER、人物聚类、资源与局限 | 评估执行者 | 同上；保留原指标和样本量 |
| [`PERSON_ASSOCIATION_EVALUATION.md`](PERSON_ASSOCIATION_EVALUATION.md) | 人物关联策略与真值评估（与 TEST-C 对比，单素材小场景） | 评估执行者 | 同上；不得把 1.00 泛化为稳定准确率 |
| [`SHOT_BOUNDARY_EVALUATION.md`](SHOT_BOUNDARY_EVALUATION.md) | test.mov 64s/16 镜头的边界 threshold/F1 实测 | 评估执行者 | 同上；新素材新增报告 |
| [`INSTALL.md`](INSTALL.md) | **WSL2/Linux 历史安装与重建手册**（/usr/bin FFmpeg、torch 2.10 基线） | 环境维护者 | 仅 WSL 环境变化；当前原生 Windows 不以此为准 |
| [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md) | **当前原生 Windows 11** 安装、端口、GPU/FFmpeg/HF 缓存、验证与边界 | Windows 环境维护者 | 依赖、脚本、GPU 栈、Windows 命令变化 |
| [`BACKUP.md`](BACKUP.md) | 备份对象、备份/恢复命令、删除四类对象；WSL 基线 | 运维维护者 | 数据布局/备份实现变化；执行证据记录日期 |
| [`RELEASE_CHECKLIST.md`](RELEASE_CHECKLIST.md) | **历史 v0.8.0（2026-12-15）** 发布签核与发布记录；不改写旧签字 | 发布负责人 | 新版本另建日期/签核；旧记录只加审计注 |
| [`BASELINE_AUDIT.md`](BASELINE_AUDIT.md) | Sprint 0 历史基线审计（WSL/旧环境），不可当当前状态 | 历史记录 | 默认不可变；仅可加日期 addendum |
| [`DOCUMENTATION_INDEX.md`](DOCUMENTATION_INDEX.md)（本文件） | 文档地图、唯一权威、维护责任、更新规则 | 文档维护者 | 新增/废弃文档或职责变化 |
| [`DOCUMENTATION_AUDIT.md`](DOCUMENTATION_AUDIT.md) | 2026-12-17 文档一致性审计：方法、证据、冲突、修正、未决项 | 审计执行者 | 新审计追加；历史发现保留 |
| [`REQUIREMENT_TRACEABILITY.md`](REQUIREMENT_TRACEABILITY.md) | PRD 全部 FR/NFR → 实现/测试/评估/缺口映射 | 架构/QA + 用户验收 | 需求状态或证据变化 |
| [`components/filmsens/README.md`](../components/filmsens/README.md) | FilmSens 组件定位、命令、Console、解析字段与当前边界 | FilmSens 维护者 | FilmSens 行为/配置/命令变化 |
| [`components/filmsens/progress.md`](../components/filmsens/progress.md) | 原独立 FilmSens/Film Reverse Engineering 的历史工程日志（2026-11）；只作沿革 | 历史记录 | 不改旧内容；当前职责以 COMPONENTS/ARCHITECTURE 为准 |
| [`tests/fixtures/MANIFEST.md`](../tests/fixtures/MANIFEST.md) | 历史 fixtures/evaluation 产物清单、哈希、校验方法 | 测试数据维护者 | 样本清单真实变化；不是当前质量结论 |
| [`.github/pull_request_template.md`](../.github/pull_request_template.md) | PR 验证清单模板 | 仓库维护者 | 开发流程/验证要求变化 |

非 Markdown 但属于开发流程：

| 文件 | 职责 | 备注 |
|---|---|---|
| [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | Ubuntu CI：shellcheck、前端 `tsc -b`、pytest（合成 fixture；不跑真实模型评估） | 当前审计未获得 Actions 运行结果；不要将本地 Windows 116 passed 等同于 Actions 已绿 |

## 3. 更新触发与同步矩阵

| 发生什么变化 | 最低需要同步的文档 |
|---|---|
| 功能/缺陷实现或状态变化 | 对应代码+测试；Roadmap 状态；README 摘要仅当用户入口变化；架构若结构变化 |
| 切换 FilmSens/FilmMind 职责、模型、部署形态 | ARCHITECTURE、COMPONENTS、必要时 FILMSENS_INTEGRATION、TECHNICAL_DECISIONS（先获批）、Roadmap |
| 交接字段/版本/接口变化 | FILMSENS_INTEGRATION、ARCHITECTURE、测试/合同验证、Roadmap |
| 新评估结果或新样本 | 新日期报告或明确 addendum；Roadmap 局限性摘要；保留旧指标；必要时 Traceability 质量证据 |
| 安装命令、端口、路径、依赖版本变化 | INSTALL_WINDOWS（或 WSL INSTALL）、ARCHITECTURE（若运行架构）、README 快速启动、Roadmap 状态 |
| 新释放签核 | RELEASE_CHECKLIST 新日期记录/tag、Roadmap 当前状态；不改旧签字 |
| 新文档/文档职责变化 | DOCUMENTATION_INDEX、README 入口；审计历史不改写 |

## 4. 文档维护规则

1. **一个事实一个权威来源**；README、Roadmap 与其他文档优先链接，不复制长篇实现细节。
2. Roadmap 只记状态/优先级/验收/证据；产品需求在 PRD，架构在 ARCHITECTURE，决策在 TECHNICAL_DECISIONS。
3. `DONE` 必须有代码/迁移/测试/脚本/CI/发布产物的可追踪证据；质量型 `DONE` 还须有明确样本的 Evaluation；否则 `NEEDS_REVALIDATION`。
4. `PROPOSED`/待用户批准不得写成 `PLANNED` 或已批准；新决策追加日期和理由，不覆盖 D-01…D-15。
5. Evaluation 报告、BASELINE_AUDIT、历史 Release Checklist 不改写旧结果；新结论用日期明确 addendum。
6. 纯文档审计只修改文档；不得顺手修代码/迁移/测试/依赖/媒体/env/运行状态，发现的问题进入 Backlog 或待用户决策。
7. 不把 `.env`、密钥、媒体、模型权重、`.venv`、`data/`、`tools/`、日志或本地缓存提交 Git。
8. 每次审计记录日期、branch、commit、工作树、真实执行的命令与未验证项；不把未执行写成通过。
9. 文档修改走约定流程：用户授权后从合适基线创建 `docs/<简述>` 分支、评审、CI、PR 合并；本次因用户提供的未提交 Roadmap 留在 `main` 且未 commit/push/PR，不能声称已发布。
10. 定期审计至少检查：全部 Markdown 相对链接、版本/日期/端口/路径/模型 revision、是否把 proposal 写成已批准、历史是否丢失、每个 DONE 的证据。

## 5. 本次治理导航

- 当前状态/Backlog：[`DEVELOPMENT_ROADMAP.md`](DEVELOPMENT_ROADMAP.md)
- 本次审计证据与冲突：[`DOCUMENTATION_AUDIT.md`](DOCUMENTATION_AUDIT.md)
- 全需求实现/证据映射：[`REQUIREMENT_TRACEABILITY.md`](REQUIREMENT_TRACEABILITY.md)
- 当前架构：[`ARCHITECTURE.md`](ARCHITECTURE.md)

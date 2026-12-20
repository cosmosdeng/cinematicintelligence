# 文档一致性审计报告

- Document ID: CI-DOC-AUDIT-001
- 审计日期：2026-12-17（Asia/Shanghai）
- 状态入口：[`DEVELOPMENT_ROADMAP.md`](DEVELOPMENT_ROADMAP.md)
- 文档地图：[`DOCUMENTATION_INDEX.md`](DOCUMENTATION_INDEX.md)
- 需求追踪：[`REQUIREMENT_TRACEABILITY.md`](REQUIREMENT_TRACEABILITY.md)
- 性质：**事实核对 + 文档治理；不是新版本发布签核，不构成新产品/技术决策批准**

## 1. 审计基线

| 项 | 事实 |
|---|---|
| 项目根 | `C:\Users\dengyu\project\ci` |
| Branch | `main`（`git branch --show-current`） |
| HEAD at audit start | `dc8ce28fd995ce8401ec32eb7d967a99ebaca8dd` — `docs: add current Cinematic Intelligence architecture` |
| `origin/main` at audit start | 与 HEAD 同一 commit |
| Working tree at audit start | `?? docs/DEVELOPMENT_ROADMAP.md` only |
| 输入 Roadmap | 18296 bytes，mtime 2026-12-17 18:44；用户随任务提供的 v0.1 Draft，明确要求“以它为起点重新核实”；不是与目标无关的冲突修改 |
| Branch decision | 按“存在用户未提交修改则停止、不切换 branch”的指令：**未创建/切换分支、未 stash/reset/checkout/clean、未 commit/push/PR**；所有变更留在 `main` 工作树，等待用户审阅和后续授权 |
| Recent history | `dc8ce28` ← `860e388` ← `4d50f22` ← `6bcc37f` ← `9c6090a`；均晚于 `v0.8.0` tag 的历史 commit `af53dc6...` |
| Docs inventoried | 20 tracked Markdown + 1 user-supplied untracked Roadmap = 21 份输入；新建 INDEX/AUDIT/REQUIREMENT_TRACEABILITY 后总数 24 份 Markdown。另检查 `.github/workflows/ci.yml` 与 PR 模板 |

### GitHub / 外部可用性

- `gh` CLI：未安装。
- 未认证 GitHub REST API（issues / pulls / actions runs）：均返回 **HTTP 403 rate-limit**。
- 因此 Issues、开放 PR、Actions 当前状态均为 **未验证**；不声称它们为空或为绿。
- 本地 Git tag 可读：annotated tag `v0.8.0` → commit `af53dc6f5bdb32dccc386c56bbf777bc6de6fb35`，2026-12-15。

## 2. 实际实现与当前状态核对

### 2.1 本地命令得到的事实

| 检查 | 真实结果 |
|---|---|
| `git status --short --branch`（开始） | `## main...origin/main`；`?? docs/DEVELOPMENT_ROADMAP.md` |
| `git rev-parse HEAD` | `dc8ce28fd995ce8401ec32eb7d967a99ebaca8dd` |
| pytest（Windows `.venv`，测试库） | **116 passed, 2 warnings in 123.55s**，exit 0 |
| warnings | Starlette/httpx deprecation、Pillow `Image.getdata` deprecation；不是测试失败 |
| `alembic heads`（只读） | 单一 head `b7c1d9e2f4a6`；**未执行 migration/upgrade** |
| Git tags | `v0.8.0` |
| Runtime status | backend :8000、frontend :5173、FilmSens :8001、PostgreSQL :5432 均响应；只读观察，不改环境 |
| Main env versions | Python 3.12.16；torch 2.9.1+cu128；torchvision 0.24.1+cu128；torchcodec 0.9.1；transformers 5.2.0；accelerate 1.16.0；fastapi 0.168.1；sqlalchemy 2.1.10；alembic 1.20.1；pytest 9.2.0 |
| Migrations files | 8 个 version 文件，head `b7c1d9e2f4a6`；`39aa69918808`、`b7c1...` 等历史 ID 仍存在 |
| CI workflow | `.github/workflows/ci.yml`：Ubuntu 24.04；shellcheck、Node 20 + `npm ci` + `npx tsc -b`、Python 3.12 + `uv pip install -e ".[dev]"`、合成 fixture、`pytest backend/tests/`；不安装 ML 栈、不跑真实模型评估 |
| 独立组件测试 | `components/filmsens` 的 Console/解析边界/点击跳转测试部分放在 `backend/tests/test_filmsens_console.py`，当前 116 passed 包含它们；本次没有重跑真实 GPU 长任务 |

### 2.2 经检查的当前代码边界

- `components/filmsens/app/shot_parser.py` 默认使用 OmniShotCut 结构、关键帧、光流、
  librosa/Whisper，不调用 `analyze_shot_visual`；语义标 `delegated_to_filmind`。
- `/send-to-filmind`（兼容 `/send-to-ci`）需用户点击；CI `/api/integrations/filmsens/imports`
  保存只读交接并创建/复用 Run；`auto_downstream=true` 只表示**手动发送之后**自动跑 FilmMind。
- FilmMind 内嵌在 `backend/app`：`run_person_pipeline.py`、`run_cinematic_analysis.py`、
  `wemm_adapter.py`；WeMM revision `f569414674a7452f60352c2981ee68f7c548e7f8`。
- `task_runner.report_stage_progress()` 写 `config_json.stages.*.progress`；`RunProgress.tsx`
  每 1.5 秒轮询显示进度条；有任务时前后端禁并发运行。对应 commit `4d50f22`。
- FilmSens 媒体 `/project/{id}/media` 支持 `Range`/206；点击镜头调用 `seek(tc.start)`；
  commit `860e388`。本次审计没有改代码，只读取并把这些事实写入文档。

### 2.3 经检查的质量边界

- `SHOT_BOUNDARY_EVALUATION.md`：1 条 64s/16 镜头素材，threshold 0.10–0.15 时 TP=15 FP=0 FN=0，F1=1.000；不是跨类型泛化证据。
- `MODEL_EVALUATION.md`：单素材 n=1；TEST-A 英语 CER 3.64% / WER 6.21%；TEST-C 多图人物聚类 pairwise 0.40，存在索引互换/过置信错误合并。
- `PERSON_ASSOCIATION_EVALUATION.md`：后续保守单帧检测+成对比较在相同小场景 pairwise 1.000、无错误合并；不能泛化为任意人物/遮挡/多人。
- `CINEMATIC_QUALITY.md`：覆盖十项能力但有运动、Sequence、声源归因等不确定项，人工抽查有限。
- `RELEASE_CHECKLIST.md` 的 20min 合成压力测试、模拟 OOM、恢复演练属于 2026-12-15 历史记录；本次未重跑。

## 3. 冲突与处理

分类：`STALE`=过期状态/计数，`SCOPE`=环境/职责范围歧义，`GAP`=声明无足够证据，`HISTORICAL`=历史记录与当前混淆。处理在本任务仅限文档。

| # | 文件/位置 | 原说法 | 代码/仓库/测试证据 | 类型 | 处理 / 权威来源 |
|---|---|---|---|---|---|
| C-01 | README 顶部 | “当前进度 Phase 8…八个 Phase 至此完成”作为当前状态；未链接 Roadmap | `git log v0.8.0..HEAD` 有 16 个 commit，包含 PR 脚本收尾及后续 Windows/FilmSens/FilmMind 改动；本地 116 tests。`v0.8.0` tag 历史为 af53、93 tests | STALE | **已改 README**：当前状态摘要标注审计日期、区分历史发布/当前本地；状态细节与 Backlog 链接 Roadmap |
| C-02 | Roadmap 全文 | v0.1 Draft 仅称 README/决策“reported”，明确要重新核实；Backlog 初始全 PLANNED/PROPOSED | 本地 pytest/迁移/tag/源码检查见上；GitHub 不可读 | STALE (draft) | **已更新 Roadmap v0.2 audited draft**；PROPOSED 不自动升级（DOC 任务按实际完成证据 DONE；其余保持 PROPOSED） |
| C-03 | README / 根目录导航 | 无 `DEVELOPMENT_ROADMAP.md`、`DOCUMENTATION_INDEX/AUDIT` 入口；唯一导航集中在架构 | 新文档实际存在后需权威入口 | GAP | **已加 README 文档入口表**；架构/组件/PRD 链接到 Roadmap/Index |
| C-04 | INSTALL_WINDOWS §6 | 原生 Windows 结果 `112 passed` | 本次实际 Windows pytest `116 passed, 2 warnings in 123.55s` | STALE | **已更新为 116 passed + 日期/基线**；GitHub Actions 不声称绿；先前前端检查注明未在本次重跑 |
| C-05 | RELEASE_CHECKLIST / TECHNICAL_DECISIONS 历史记录 | v0.8.0：93 tests、torch 2.10.0+cu129、alembic head 39aa…、原 WSL 环境；签核表称 tag 待用户执行 | 当前 tag v0.8.0 已存在；当前 main 116 tests、torch 2.9.1+cu128 head b7c…；历史时间 2026-12-15 | HISTORICAL / STALE（若当当前） | **保留原文/旧指标，不改写决策**；RELEASE_CHECKLIST 顶部加历史范围注、底部加 2026-12-17 addendum；Roadmap 当前状态单独记录；历史发布 ≠ 新 Windows 发布 |
| C-06 | README “环境自检” + `scripts/environment_check.py` | 文档让运行 `environment_check.py`；脚本文档/代码固定 `/usr/bin/ffmpeg` 8、torch 2.10、WSL路径 | 当前原生 Windows：Python3.12.16、torch2.9.1+cu128、FFmpeg PATH9 / shared8；脚本硬编码与平台不符 | SCOPE / GAP | **未改脚本（禁止代码修改）**；README 标注脚本是 WSL 历史检查器；Roadmap `OPS-005` PROPOSED 做平台化；审计不声称它当前通过 |
| C-07 | README WSL 启动/约定；INSTALL.md；PRD §6–§7 | README 主标题下有 Windows 当前，也有 `/usr/bin`、`tools/pg-root` 等 WSL步骤；PRD dated 2026-12-11 的 /home 路径/torch 2.10 作为“当前”基线 | 当前原生 Windows 实测 docs/INSTALL_WINDOWS；`docs/INSTALL.md` 开头已声明保留 WSL；PRD 是原始开发交接基线 | SCOPE | **保留原始需求/历史环境不改写**；README 明确 WSL小节为历史；PRD 顶部加审计注；当前安装权威=INSTALL_WINDOWS，当前架构=ARCHITECTURE |
| C-08 | README/PRD 环境基线相对当前 | PRD 验证表/README Smoke 示例为 torch2.10+cu129、nvidia-npp LD_LIBRARY_PATH | 当前原生 Windows 使用 torch2.9.1+cu128/torchcodec0.9.1；未验证旧 WSL 命令在本机；审计只读版本 | SCOPE / NEEDS_REVALIDATION | 不改 PRD 原文；审计记录；Roadmap 当前 Windows runtime facts；OPS-006 重新验证运行证据；不要把旧基线当当前 |
| C-09 | `components/filmsens/progress.md` 顶部 | 产品名 Film Reverse Engineering；含旧语义/人物/因果/情感分析“已完成” | 当前 FilmSens 仅解析；`shot_parser.py` 不调用旧语义；旧 UI按钮/接口停用；历史 commit | HISTORICAL | **原文保留**，顶部加日期审计注+当前文档链接；Index 标为历史日志；不删/不重写旧日志 |
| C-10 | `docs/TECHNICAL_DECISIONS.md` | D-01…D-15 最后签核 2026-12-15；无记录 post-v0.8.0 的 FilmSens/FilmMind 边界、Windows GPU栈等新决定 | 代码/commit `6bcc37f`、`860e388`、`4d50f22` 与架构文档已落地；未找到用户批准的新 D-16 | GAP (governance) | **未改写/未追加已批准决定**（新决定需用户批准）；Roadmap `DOC-006` PROPOSED；待用户决策列于本报告 |
| C-11 | RELEASE_CHECKLIST E 行 “git tag 待用户执行” | 签核时 tag 未执行 | 当前 Git 存在 annotated tag `v0.8.0` at af53… | HISTORICAL | 保留签字日期语境；底部 addendum 记当前 tag 事实；不补改历史勾选 |
| C-12 | BACKUP.md / `scripts/backup.sh` 等 | 路径 `tools/pg-root`、`/usr/bin`、默认 WSL；历史恢复演练 3218 frames 等 | 当前原生 Windows 使用 `tools/pg-win` / `data/db` 与独立脚本链；本次未在 Windows 重跑恢复 | SCOPE / GAP | BACKUP 顶部注明原文是 WSL 基线、Windows复验 OPS-006；历史演练数字保留 |
| C-13 | README 开发流程“自 v0.8.0 后改动走 PR，不再直推 main” | 流程声明 | git 可见 tag 后 16 个后续 commit（部分消息带 PR #1…#7；末端若干为本地直接集成提交形态），GitHub PR/保护/CI API 因 403 不可读；不能单凭线性历史判断是否经 PR | NEEDS_REVALIDATION | 不改流程文字；Roadmap 记录 GitHub unavailable；不声称已违反，也不声称已验证 PR |
| C-14 | Roadmap 自身文档 map/状态表 | map 为“expected paths”，status 为 reported；Audit metadata 空白；无 INDEX/AUDIT/TRACEABILITY | 实际 docs 已核对；新建 3 份治理文档 | DRAFT | 已填审计 metadata；map 指向真实存在文件；见新 Index；M0 user acceptance recorded 2026-12-20（Roadmap v0.3）；proposed backlog / DOC-006 approval still pending |
| C-15 | `.github/pull_request_template.md` | pytest 前提只写 `scripts/dev_db.sh start` | 当前原生 Windows 用 PowerShell/`dev_db.ps1`，但也保留 WSL | SCOPE | 模板加 WSL/Windows 口径注；未改 workflow/代码 |

**未发现需要停止修改的冲突用户修改**：唯一未提交项就是用户提供并要求更新的 Roadmap 本身。
没有 stash/reset/checkout/clean；没有覆盖其他用户工作。

## 4. 本次文档变更

### 新增

- `docs/DEVELOPMENT_ROADMAP.md` 本身：**用户输入的 untracked v0.1 → 原地更新为 v0.2 audited draft**（不是新增的 tracked 文件；保留原章节/ID/Backlog 语义，补证据与未决项）。
- `docs/DOCUMENTATION_INDEX.md`：唯一权威表、全部 24 Markdown 映射、维护责任/更新触发、更新规则。
- `docs/DOCUMENTATION_AUDIT.md`：本报告。
- `docs/REQUIREMENT_TRACEABILITY.md`：49 FR + 12 NFR 逐条映射与缺口。

### 修改（事实/范围/入口整理，无业务或历史指标重写）

- `README.md`：顶部改为审计日期状态摘要与文档入口；明确本地 116 vs 历史93/Actions未核实；WSL 区/环境自检标注历史范围。
- `docs/ARCHITECTURE.md`、`docs/COMPONENTS.md`：加 Roadmap/Index/Audit 导航；架构正文与当前实现已经一致（本次无功能架构改写）。
- `docs/PRD.md`：仅顶部加 2026-12-17 审计定位注（需求原文、版本0.1、开发日期保留）。
- `docs/INSTALL_WINDOWS.md`：当前 Windows 测试结果112→本次实际116并注明日期/范围；加上次前端检查未本次重跑。
- `docs/INSTALL.md`：检查后确认已有 Windows 分流说明，未改其 WSL 内容。
- `docs/RELEASE_CHECKLIST.md`：加历史范围说明与 tag 审计 addendum；不改 A–E 历史签核/指标。
- `docs/BACKUP.md`：加 WSL 基线范围注、未重跑 Windows 恢复的说明。
- `components/filmsens/progress.md`：仅顶部加历史日志/旧产品名/停用语义说明与当前链接；旧内容不删。
- `.github/pull_request_template.md`：pytest 前提注明 Windows/WSL 口径。
- `docs/TECHNICAL_DECISIONS.md`、`docs/BASELINE_AUDIT.md`、`docs/CINEMATIC_ANALYSIS.md`、`docs/CINEMATIC_QUALITY.md`、`docs/MODEL_EVALUATION.md`、`docs/PERSON_ASSOCIATION_EVALUATION.md`、`docs/SHOT_BOUNDARY_EVALUATION.md`、`components/filmsens/README.md`、`tests/fixtures/MANIFEST.md`：**本次未改**（内容经核对；历史指标/决定/评测保持原样）。目录/权威映射在 INDEX。

## 5. 明确保留的历史

- `BASELINE_AUDIT.md` 未改：Sprint 0 的旧环境/未验证清单仍是历史。
- `TECHNICAL_DECISIONS.md` D-01…D-15 未改；历史 Release 的 torch/93/日期均在原处。
- Evaluation 报告的样本量、指标（0.40、1.00、F1 1.000、CER/WER 等）、日期、局限未改；Roadmap 仅摘要并强调样本限制。
- `components/filmsens/progress.md`、`tests/fixtures/MANIFEST.md` 旧数据保留。
- 未删除任何既有文件、测试、决策、评估或历史签字；只追加治理/范围说明与新建文档。

## 6. 未验证、缺口与待用户决策

### 未验证（不声称通过）

1. GitHub Actions 当前结论、开放 PR/Issues/评审状态：API 不可读/gh 不在。
2. 本次没有重新运行前端 `tsc`/build/浏览器 e2e；前次 Windows 记录在 INSTALL_WINDOWS/commit资料，不等于本次重新验收。
3. 没有在本次重跑 WSL `environment_check.py`；源码显示它对当前 Windows/torch 2.9.1 基线会错误，保留为缺口。
4. 没有重跑 20min stress、真实 GPU OOM、备份恢复演练、长片全量 FilmMind 质量/性能；这些仍为历史或后续。
5. 没有做跨影片质量泛化、批量导入、一般 Event 实体、说话人 diarization、独立主题/象征等未实现能力的验证。

### 待用户决策（均 `PROPOSED`，未被本任务批准）

| 决策 | 说明 | Roadmap |
|---|---|---|
| 接受本次 Roadmap v0.2 与文档审计 | **已于 2026-12-20 接受（M0，Roadmap v0.3）**；不自动代表批准新功能 | M0 / DOC-001…005 completion acknowledgement |
| 追认 post-v0.8.0 技术决策 | FilmSens parse-only、手动发送后 FilmMind、原生 Windows GPU 栈；需要新的 dated decision（不改旧 D） | `DOC-006`（建议新 D 编号，待批准） |
| WeMM Windows 性能优化/依赖方案 | fast-path kernels 或替代 serving 都会可能增依赖/改行为，须先批准并做基准 | `MODEL-005` |
| environment_check 平台化 | 是否改代码使其正确支持 Windows/WSL/版本探测 | `OPS-005` |
| 新发布 | v0.8.0 是历史签字；是否为 post-tag Windows/FilmSens/FilmMind 新版本重新验收/tag | `REL-001` |
| 泛化/质量投入 | 扩展 shot/person/cinematic/multilingual benchmark 的优先级/样本范围/预算 | `EVAL-001…005` |

## 7. 验证记录

### 已真实执行（本次审计）

```powershell
pwd
git status --short --branch
git branch --show-current
git log -5 --oneline --decorate
git rev-parse HEAD
git tag --list
git branch -vv
git ls-files '*.md'
git ls-files --others --exclude-standard '*.md'
git remote -v
git log --graph --oneline --decorate -12
git show -s --format='%H%n%D%n%ad%n%s' --date=iso-strict v0.8.0
Get-ChildItem docs -Recurse -File
Get-ChildItem backend\app -Recurse -File -Filter *.py
Get-ChildItem backend\alembic -Recurse -File
Select-String ... # 路由/测试/文档过期词扫描（只读）
gh ... # gh CLI 未安装，未执行 API 查询
web_fetch https://api.github.com/repos/cosmosdeng/cinematicintelligence/{issues,pulls,actions/runs}
# → HTTP 403 API rate limit，三路均不可用
.venv\Scripts\python.exe -m alembic -c backend\alembic.ini heads
# → b7c1d9e2f4a6 (head)
.venv\Scripts\python.exe -X utf8 - # 版本查询
# → Python 3.12.16 / torch 2.9.1+cu128 / torchcodec0.9.1 / transformers5.2.0 等见 §2.1
$env:TEST_DATABASE_URL='postgresql+psycopg://dengyu@127.0.0.1:5432/cinematic_intelligence_test'
.venv\Scripts\python.exe -m pytest backend\tests -o addopts='' -q
# → 116 passed, 2 warnings in 123.55s; exit 0
scripts\windows_up.ps1 status
# → backend/front/PG/FilmSens running HTTP 200/accepting
```

### 未执行及原因

- `alembic upgrade` / 安装 / 依赖升级 / DB 初始化 / 模型下载：本任务只允许文档；禁止改环境/迁移。只读 `heads`。
- `scripts\environment_check.py`：脚本面向 WSL 的 `/usr/bin` 与 torch2.10，当前原生 Windows 环境已被源码比对识别；不把预期平台错误当当前通过证据，亦不改代码。
- 全量真实 GPU 长任务/前端 build：非文档审计范围；既有历史记录保留但不当本次新执行。
- commit/push/PR/tag：用户明确禁止未经授权；当前工作树 dirty 也不允许创建/切换分支。

### 文档自检（完成文档后执行）

2026-12-17 最终自检真实输出：

- Markdown 总数：**24**（含本报告及 INDEX/REQUIREMENT_TRACEABILITY；不含 `data/`、依赖缓存等忽略目录）。
- Python 只读检查：相对 Markdown links 检查 **104** 条，缺失 **0**；代码围栏不平衡 **0**；PRD 标识符 **61**（49 FR + 12 NFR），追踪表匹配 61，缺失 0，多余 0。
- `git diff --check`：exit 0（仅 CRLF 转换提示，无 whitespace error）。
- `git status --short --branch`：`## main...origin/main`；9 个 tracked 文件为 `M`，4 个未跟踪文件为 `docs/DEVELOPMENT_ROADMAP.md`、`docs/DOCUMENTATION_AUDIT.md`、`docs/DOCUMENTATION_INDEX.md`、`docs/REQUIREMENT_TRACEABILITY.md`；没有代码/迁移/测试逻辑/依赖/媒体/env 路径。
- `git diff --stat`（仅 tracked）：9 files changed，85 insertions(+)，28 deletions(-)；用户输入的 Roadmap 及 3 个新治理文档仍是 untracked，所以不在 `git diff --stat` 中，但文件实际存在/已检查。
- 本报告写完后再次执行同组检查，链接、围栏、ID 与 scope 应保持上述结果。

本次 `git diff --name-only` 只包含 Markdown 文档（README、`.github/pull_request_template.md`、`components/filmsens/progress.md`、`docs/*.md`），未出现业务代码、migration、测试逻辑、依赖、模型、prompt、媒体或 `.env` 变更。

## 8. 结论

- 结论 1（事实）：当前 main 已有原生 Windows FilmSens/FilmMind 实现与本地 116 passed；v0.8.0 的 93 测试/环境/发布记录是历史，不互相改写。
- 结论 2（事实）：Roadmap 已从“仅有 reported 的草案”更新为 repository-audited draft，所有未验证/未批准项明确标注，未把 `PROPOSED` 升级。
- 结论 3（建议）：按用户批准后才执行 `DOC-006` 新决策记录、`OPS-005` 环境检查平台化、`MODEL-005` 性能、`REL-001` 新发布验收。
- 结论 4（边界）：本任务只改文档；未 commit/push/PR/合并/发布。当前留在 `main` dirty 是用户未提交输入 + 审计文档，`docs/roadmap-documentation-alignment` 分支**未创建**（按 Stage 9 dirty 约束）。

## 9. 验收 addendum（2026-12-20）

- 用户已接受 M0（文档治理与 backlog 对齐，Roadmap v0.3）；本次验收仅覆盖 M0 文档交付物。
- DOC-006、其余 proposed backlog 项及 M1–M3 仍为 `PROPOSED`、未批准；§6 待决策表及 §7–§8 的审计时记录保持原样，仅由本 addendum 补记验收事实。

## 10. GitHub 状态复验 addendum（2026-12-20）

本节补记审计时（§1、§6.1 第 1 项）无法验证的 GitHub 状态；审计原文保持不变。

- 方法：`gh` 仍未安装；未认证 GitHub API（`api.github.com/repos/cosmosdeng/cinematicintelligence/{actions/runs,issues,pulls}`）仍返回 **HTTP 403**，`x-ratelimit-remaining: 0`。改用 GitHub 网页版未登录页面核对。
- Actions：共 24 次运行；最新 **CI #24（`62fe7c4`，M0 提交）`completed successfully`，1m 53s**；#23（`dc8ce28`）起至 #2 均成功；仅历史 #1（2026-12-15）失败。
- Pull requests：Open **0**，Closed **7**（#1–#7）。
- Issues：Open **0**；Closed 查询无结果（无 Issue）。
- 结论：审计时“GitHub 状态未验证”的缺口已由网页证据补上；未认证 API / `gh` 仍不可用，故不声称 API 层已验证。未因此升级任何 `PROPOSED` 任务状态。

# RELEASE_CHECKLIST — 版本发布检查清单（CI-DOC-003）

对应 PRD Phase 8 步骤 10；每项签核（日期/执行人）后方可发布。
配套：`docs/INSTALL.md`（环境重建）、`docs/BACKUP.md`（备份恢复，§4 恢复演练）、`README.md`。

> **2026-12-17 文档审计说明 — 历史记录，不是当前 Windows 发布签核：** 本页 A–E 的签核、
> 93 passed、torch 2.10.0+cu129、alembic head `39aa69918808`、压力/OOM/恢复数值均属于
> 2026-12-15 的 `v0.8.0` WSL/Linux 发布。当前 `main` 已有后续原生 Windows/FilmSens/FilmMind
> 改动；本次审计只复跑了本地 pytest（116 passed），没有重跑压力/OOM/恢复，也没有新版本签核。
> 当前状态入口见 [`DEVELOPMENT_ROADMAP.md`](DEVELOPMENT_ROADMAP.md)，审计见
> [`DOCUMENTATION_AUDIT.md`](DOCUMENTATION_AUDIT.md)。A–E 原文与历史数值保留，不回写为当前事实。

## A. 代码与依赖

-   [x] `python -m pytest` 全绿（≥91 项）——2026-12-15 实测 93 项全绿（exit=0）
-   [x] `python scripts/environment_check.py` 全绿——2026-12-15「结果：全部通过」
      （2 条 PATH ffmpeg/ffprobe WARN 为已知预期，调用一律绝对路径）
-   [x] 模型 revision 核对 = `f569414674a7452f60352c2981ee68f7c548e7f8`（D-04）
      ——cache `refs/main` 与 `wemm_adapter.DEFAULT_REVISION` 一致
-   [x] vendor/WeMM-Video commit = `c076ad2b6b58d5233e5d103f5b0d504755898d1c`，
      `max_new_tokens=768` 补丁在位（`examples/transformers_video.py:75`）
-   [x] 未升级 torch/transformers/CUDA；未重建 .venv
      ——torch 2.10.0+cu129 / transformers 5.2.0（环境检查基线一致）
-   [x] `.env` 无密钥入库；`git status` 无大媒体/权重/`data/`
      ——`.env`/`data/`/`vendor/`/`.venv` 均在 `.gitignore`，工作树干净

## B. PRD §11.4 质量门槛（八项）

-   [x] 正常输入（Smoke + 全量测试）
-   [x] 无音轨 / 无视频轨（TEST-A / TEST-B，CI-EVAL-002）
-   [x] 超短视频（`test_quality_gates.test_super_short_video_full_flow`）
-   [x] 长视频/超上下文（`scripts/stress_long_video.py` PASS；模型长片未跑——机制验证口径）
-   [x] 不支持编码（`test_media_errors.test_probe_unusable_media`：明确报错）
-   [x] GPU OOM / 推理失败（`test_oom_cancel.py` 注入模拟；真 OOM 未跑——用户定口径）
-   [x] 输出 JSON Schema（结构化输出单测 + Smoke）
-   [x] 超时、取消、重试（`test_task_lifecycle.py` + `test_oom_cancel.py` + cancel 幂等）

## C. Phase 8 验收五条

-   [x] **长任务不阻塞 API**：2026-12-15 `stress_long_video.py` PASS（20min
      合成素材，Shot 分析 48.9s / 304 scenes）：POST analysis-runs = 8ms，
      在跑期间 GET mean=4ms / max=12ms（236 次轮询，均 <1s）
-   [x] **失败任务保留上下文**：`test_task_lifecycle.test_failed_run_keeps_context_and_partial_artifacts`
      PASS（error_json 含 stage+traceback；per-stage 产物保留）
-   [x] **可重试、可取消**：`test_task_lifecycle` PASS（`test_retry_endpoint`
      409/202 矩阵、`test_cancel_idempotent` 幂等、`test_orphan_run_recovery`）
-   [x] **不重复执行已成功且输入未变的阶段**：`test_stage_cache` PASS（5 项：
      命中跳过、输入变更失效、prompt 变更失效、结构化读取、失败不缓存）
-   [x] **发布环境可按文档重建**：2026-12-15 INSTALL 命令面走查（§3/§5/§7
      路径与脚本齐全、alembic head `39aa69918808`、Node 22.14/Py 3.12.16）
      + BACKUP §4 恢复演练（scratch 集群灌 dump：11 张表行数全一致；
      产物归档 3218 frames + 58 model_outputs 一致；export 双轨修订抽查 OK）

## D. 文档

-   [x] README 与 INSTALL/BACKUP/RELEASE_CHECKLIST 链接互通
      （README §文档链接 ↔ 三份文档"配套"行互指，2026-12-15 补齐）
-   [x] TECHNICAL_DECISIONS 变更记录已更新（§3 主表补齐 Sprint 4～Phase 8；
      §9 增 Phase 8 完成行；文档头状态同步 2026-12-15）
-   [x] 各 CI-EVAL 报告结论与实现一致（抽查 2026-12-15）：CI-EVAL-001
      阈值 0.15=`DEFAULT_CONFIG.scene_threshold`；CI-EVAL-003
      `MERGE_THRESHOLD=0.8`=`person_association.py:18`；CI-EVAL-002/004
      判定（2B 辅助级、确定性优先）与 D-10/D-12 实现拆分一致；
      报告引用的 tests/evaluation/、tests/annotations/ 产物均在

## E. 发布记录

| 项 | 值 |
| --- | --- |
| 版本 | 0.8.0（Phase 8） |
| 日期 | 2026-12-15 |
| 执行人 | dengyu（MimoCode 辅助核对） |
| pytest 数 | 93 passed（exit=0，含 §11.4 门槛相关 10 项专项） |
| stress 结果 | PASS：POST 8ms；在跑 GET mean=4ms / max=12ms（236 轮询）；20min 素材 Shot 分析 48.9s / 304 scenes |
| 签核 | A–D 全部签核（2026-12-15）；发布动作（git tag/交付）待用户执行 |

### 2026-12-17 audit addendum (does not alter v0.8.0 sign-off)

- Repository tag check: annotated tag `v0.8.0` now exists at commit
  `af53dc6f5bdb32dccc386c56bbf777bc6de6fb35`; the sign-off row above records the earlier state,
  not the current tag fact.
- Current audit baseline commit `dc8ce28` has later Windows/FilmSens/FilmMind changes; the local
  suite on this tree reports 116 passed. That is not a new signed release.
- A new release remains proposed as `REL-001` in the roadmap; no version bump/tag/PR was made.

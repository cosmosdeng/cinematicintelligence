# RELEASE_CHECKLIST — 版本发布检查清单（CI-DOC-003）

对应 PRD Phase 8 步骤 10；每项签核（日期/执行人）后方可发布。

## A. 代码与依赖

-   [ ] `python -m pytest` 全绿（≥91 项）
-   [ ] `python scripts/environment_check.py` 全绿
-   [ ] 模型 revision 核对 = `f569414674a7452f60352c2981ee68f7c548e7f8`（D-04）
-   [ ] vendor/WeMM-Video commit = `c076ad2b…`，`max_new_tokens=768` 补丁在位
-   [ ] 未升级 torch/transformers/CUDA；未重建 .venv
-   [ ] `.env` 无密钥入库；`git status` 无大媒体/权重/`data/`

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

-   [ ] **长任务不阻塞 API**：`stress_long_video.py` 输出 POST<1s、
      在跑 GET max<1s（最近记录：POST 12ms / max 15ms）
-   [ ] **失败任务保留上下文**：`test_task_lifecycle.test_failed_run_keeps_context`
      （error_json 含 stage+traceback；per-stage 产物保留）
-   [ ] **可重试、可取消**：`test_task_lifecycle`（retry 409/202 矩阵、cancel 幂等）
-   [ ] **不重复执行已成功且输入未变的阶段**：`test_stage_cache`（Port 计数断言）
-   [ ] **发布环境可按文档重建**：`docs/INSTALL.md` 走查 + 恢复演练（BACKUP §4）

## D. 文档

-   [ ] README 与 INSTALL/BACKUP/RELEASE_CHECKLIST 链接互通
-   [ ] TECHNICAL_DECISIONS 变更记录已更新
-   [ ] 各 CI-EVAL 报告结论与实现一致

## E. 发布记录

| 项 | 值 |
| --- | --- |
| 版本 | 0.8.0（Phase 8） |
| 日期 | |
| 执行人 | |
| pytest 数 | |
| stress 结果 | |
| 签核 | |

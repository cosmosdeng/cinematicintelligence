# BACKUP — 备份与恢复（CI-DOC-002）

对应 PRD Phase 8 步骤 9；删除语义对应 PRD §12 条 6-7。
配套：`docs/INSTALL.md`（环境重建）、`docs/RELEASE_CHECKLIST.md`（发布签核）、`README.md`。

> **2026-12-17 文档审计注：** 本文与 `scripts/backup.sh`/`dev_db.sh` 是原 WSL/Linux
> 发布基线（`tools/pg-root/...`）。2026-12-17 审计没有在原生 Windows 上重跑备份/恢复演练；
> Windows 新 GPU 栈的操作性复验列入 Roadmap `OPS-006`。不能把 2026-12-15 的历史演练说成
> 当前 Windows 已重新通过。当前状态见 [`DEVELOPMENT_ROADMAP.md`](DEVELOPMENT_ROADMAP.md)。

## 1. 备份对象

| 对象 | 路径 | 方式 | 可再生 |
| --- | --- | --- | --- |
| 业务数据库 | `data/db/`（PGDATA） | `scripts/backup.sh`（pg_dumpall） | 否（**核心**） |
| 抽帧产物 | `data/frames/` | 文件归档 | 是（重跑管线） |
| 模型输出归档 | `data/model_outputs/` | 文件归档 | 是（缓存命中可复用） |
| 配置 | `.env` | **手工保管**（含连接串，不入 Git） | 否 |
| 人工修订 | `annotations` 表（在 DB dump 内） | 随库 | 否 |
| 标注/评估 | `tests/annotations/`、`tests/evaluation/` | 已在工作区/清单 | 部分 |
| 模型权重 | `~/.cache/huggingface` | 重新下载（revision 固定） | 是 |
| 便携 PG 二进制 | `tools/pg-root/` | 重新获取（INSTALL §3） | 是 |
| vendor 补丁 | `vendor/WeMM-Video` 本地修改 | `diff` 记录 + `.bak` | 是 |
| 合成压测素材 | `data/stress/` | 脚本可再生 | 是 |

## 2. 备份

```bash
scripts/backup.sh [输出目录，默认 backups/]
# 产出：db_<ts>.sql.gz + data_artifacts_<ts>.tar.gz（frames/model_outputs）
# .env 不进压缩包——单独安全保管
```

## 3. 恢复

```bash
scripts/dev_db.sh start
gunzip -c backups/db_<ts>.sql.gz | \
  tools/pg-root/usr/lib/postgresql/18/bin/psql -h data/db -p 5432 -U "$USER" -d postgres
tar xzf backups/data_artifacts_<ts>.tar.gz -C .
```

恢复后验证：`python scripts/environment_check.py`、
`python -m pytest`、抽查 `GET /api/analysis-runs/{id}/export`。

## 4. 恢复演练建议

每发布一次做一次：空 `data/` 上按 INSTALL 重建 → 按本节恢复 →
跑 pytest + 抽查导出内容与修订状态一致。

## 5. 删除项目时的四类对象区分（PRD §12 条 6-7）

删除项目须**分别处理**并默认保留源文件：

1. 数据库记录（projects/media/runs/shots/entities/observations/annotations…）
2. 代理/抽帧产物（`data/frames/{media_id}/…`）
3. 模型输出归档（`data/model_outputs/…`）
4. **源媒体**（`source_uri` 指向的用户文件——**默认不删除**）

当前未提供一键删除 API；如需删除，按上述顺序手工执行并在操作记录中登记。

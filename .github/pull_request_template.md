## 变更内容

<!-- 改了什么、为什么改；关联 PRD/决策编号（如 D-xx / FR-xxx）请注明 -->

## 验证

-   [ ] `python -m pytest` 全绿（WSL：先 `scripts/dev_db.sh start`；原生 Windows 用 PowerShell 对应脚本/环境）
-   [ ] 涉及启动/脚本：`scripts/dev_up.sh start / stop` 实测过
-   [ ] 相关文档已同步（README / docs/）
-   [ ] 无密钥、大媒体、`data/` 内容入库

## 影响面

<!-- 破坏性变更、迁移、依赖增减、环境要求变化；无则写「无」 -->

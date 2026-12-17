# 平台与组件命名

**CI（Cinematic Intelligence）是大平台**，包含解析组件 **FilmSens** 与理解组件
**FilmMind**。CI 不是单指后端进程，也不只是一个分析算法库。

| 名称 | 角色 | 当前载体 |
|---|---|---|
| **CI / Cinematic Intelligence** | 大平台：项目与媒体、编排、统一数据模型、证据与审计、人工审阅、导出 | 仓库整体；`backend/app` 内平台公共层 + `frontend`（Web 工作台） |
| **FilmSens** | 解析/拆解组件：视觉层（镜头侦测、切分时间轴、关键帧、低层光流测量）与听觉层（声学特征、Whisper 转写），以及切点修订 | `components/filmsens`，独立进程、独立 `.venv`、默认 :8001；不调用语义视觉模型 |
| **FilmMind** | 理解组件：在 FilmSens 解析结果上做影视语义、人物、情绪、叙事与证据化解释 | 当前内嵌在 CI 平台后端 `backend/app`（WeMM 适配器、人物关联、影视分析、Observation/证据与审阅），无需单独启动进程；后续可按需抽成独立 worker |

核心口号：

> **FilmSens parses the film; FilmMind understands it.**
> FilmSens 拆解电影，FilmMind 理解电影。

## 数据流

```text
原始视频
  ↓
FilmSens（解析组件）
  视觉层：镜头侦测/切分 → 关键帧 → 低层光流测量
  听觉层：声学特征 → Whisper 转写 → 人工调整切点
  ↓  filmsens-to-ci/1.0（只读、版本化交接包）
  用户手动点击「发送给 FilmMind」
CI 平台（导入、校验、持久化、编排）
  ↓  原始媒体 + 镜头时间轴 + 关键帧/转写证据
FilmMind（理解组件，内嵌在平台后端）
  人物/实体 → 构图/景别/运镜/色彩/剪辑/声画 → 情绪/叙事/整片报告
  ↓
Observation / Inference / 证据 → 人工审阅 → 导出
```

## 命名约定

- 平台名一律写作 **CI（Cinematic Intelligence）**，避免在中文语境中与 Continuous Integration 混淆时补全英文。
- 解析组件写作 **FilmSens**（组件代码/标识符小写为 `filmsens`）。
- 理解组件写作 **FilmMind**；平台后端的 Run `model_manifest.understanding_engine` 与导出 JSON 的 `understanding_engine` 字段记录该名称。
- FilmSens 的 `parse_status` 只表示视觉/听觉解析是否完成；语义视觉字段状态为
  `delegated_to_filmind`，不再用“无语义模型”把解析判为失败。
- 发送给 FilmMind 必须由用户手动触发；CI 收到只读交接包后由 `FILMSENS_AUTO_DOWNSTREAM=true`
  驱动 FilmMind 理解（人物、影视语义、叙事），不会由 FilmSens 自动推送或代替理解。
- 历史名称已全局停用；FilmSens 中遗留的人物/因果/情绪等语义实验模块不是 FilmMind 的权威输出，也不进入平台的权威 Observation。

部署与交接细节见 [`FILMSENS_INTEGRATION.md`](FILMSENS_INTEGRATION.md)，Windows 运行见
[`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md)。

# FilmSens 进度记录

> **2026-12-17 文档审计注 — 历史工程日志，不是当前状态：** 本文记录原独立
> Film Reverse Engineering/FilmSens 的开发过程（包括旧的产品名与已停用的语义/人物/叙事分析）。
> 当前 FilmSens 仅做视觉/听觉解析，语义由 FilmMind 负责；现状只看
> [`../../docs/DEVELOPMENT_ROADMAP.md`](../../docs/DEVELOPMENT_ROADMAP.md)、
> [`../../docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md) 与
> [`README.md`](README.md)。原日志原文保留，不据其旧结论声明当前能力。

## 项目概况
- 产品：Film Reverse Engineering，本地运行 AI 电影视听结构化反写系统
- 运行环境：Windows 11 / Linux
- 核心输入：已完成剪辑的电影/片段
- 核心输出：结构化电影剧本、镜头表、叙事分析

## 已完成

### 1. 项目脚手架
- FastAPI 服务 `app/main.py`，CORS 开放
- 项目结构：`projects/{id}/` 存放 meta.json / shots.json / narrative.json / editing.json / emotion.json / keyframes / report.md
- 统一 UTF-8 编码写入，避免 Windows GBK 错误

### 2. 媒体流水线
- `app/media_pipeline.py`
  - `get_media_info`：文件大小、SHA256 部分哈希
  - `detect_shots_cv2`：OpenCV 直方图相关性检测，采样每 1s，阈值 0.8
  - `extract_keyframes_for_shot`：每个镜头从 start 到 end 每 0.5s 截一帧，命名 `{shot_id}_{t}s.jpg`
  - `export_markdown`：生成含 Summary、Scenes、Shots 的报告，含景别/摄影机运动/音频/张力

### 3. Shot Schema
- `app/shot_schema.py` Pydantic 0.1：Timecode / Visual / Audio / Narrative / Evidence / Shot
- 统一中间数据格式

### 4. 镜头构建与分析
- `app/shot_builder.py`
  - 调用视觉分析与音频分析
  - 生成 Shot 实例并写入 visual_analysis / audio_analysis 元数据

### 5. 视觉分析
- `app/visual_analysis.py`
  - 启发式景别估计、光流相机运动估计
  - 输出 shot_size / camera_motion / camera_angle / confidence

### 6. 音频分析
- `app/audio_analysis.py`
  - ffmpeg 抽取音频段 → librosa 计算 RMS/ZCR/频谱质心
  - 启发式分类 dialogue/music/sound_effects/ambience
  - 已安装 librosa / soundfile

### 7. 叙事与场景
- `app/agent.py`
  - `group_scenes` 基于时间间隙分组
  - `build_narrative_graph` 生成 scenes/events/narrative.json

### 8. 编辑关系
- `app/editing_analysis.py`
  - 邻接图、视觉连续性评分、节奏统计
  - 生成 editing.json

### 9. 情感与张力
- `app/emotion_analysis.py`
  - 启发式张力 0-5 分，基于时长、运动、音频
  - 生成 emotion.json

### 10. Evidence Validator & Agent Q&A
- `POST /project/{id}/validate`：证据完整性评分
- `POST /project/{id}/agent/search`：关键词检索镜头
- `GET /project/{id}/agent/shot/{id}/evidence`：返回证据链

### 11. API 闭环验证
- 测试视频 `C:\Users\dengyu\Videos\test.mov`
- 创建项目 → 检测 10 镜头 → 关键帧 138 张 → 分析 → 导出
- 项目示例 `film_876a920f`，报告已生成

### 12. 工具
- ffmpeg 便携版已下载，PATH 配置
- scenedetect 已安装
- 服务运行 http://127.0.0.1:8000

### 13. 架构与代码质量修复（2026-11-25）
- 消除静默降级：检测/模型/音频失败不再伪造镜头或“待分析”占位，统一进入任务 failed 状态与字段 unavailable 状态
- 新增 `app/config.py`、`app/models.py`、`app/ffmpeg_utils.py`、`app/errors.py`：配置集中化、ModelProvider 抽象（OpenAI 兼容 / unavailable）、跨平台 ffmpeg 探测、类型化错误
- `app/visual_analysis.py` 改为调用视觉模型生成真实语义描述；光流测量作为独立低置信度字段保留
- Shot Schema 升级到 0.2：字段级 value/source/confidence/status/evidence，人工修订保留 original_value
- `app/storage.py`：SQLite 项目/任务/修订表 + JSON 原子写入 + 任务进度/失败状态/已完成镜头复用
- `app/validation.py`：真实校验证据时间码范围、关键帧文件、字段来源与状态
- `app/agent.py`：场景分组回写 scene_id；检索覆盖语义/动作/人物/对白；Agent 问答基于检索上下文
- 剪辑关系与张力分析补充依据、状态和推断声明
- `frontend/index.html`：四区联动界面（镜头列表/播放器/字段面板可修订/Agent 问答），FastAPI 同源托管
- `requirements.txt` 补齐 httpx/librosa/soundfile/numpy；`config.json` 提供模型配置样例；`.gitignore` 忽略产物

## 进行中
- 已接入并实测通过本地 Ollama 模型 qwen3.5:9b-q8_0（视觉+文本），视觉分析返回具体画面描述、景别、运动与情感张力
- 新增模型 JSON 解析容错（平衡括号提取 + 失败重试）与 `/reanalyze` 单镜头重试接口
- 修复中文整句检索，Agent 问答可返回带 shot_id/时间码的证据
- Whisper 对白转写已启用并实测通过（见第 17 节）；新安装默认关闭，避免无模型时静默下载

## 下一步计划
1. 配置并验证本地视觉模型，形成真实可核验的逐镜头剧本（已完成）
2. 人物跨镜头关联与事件因果关系（已完成，见第 18 节）
3. 基于标注集量化镜头检测准确率（已完成，见第 19 节）；语义分析字段准确率仍待标注

## 验收现状
- 本地启动 ✓
- 导入本地视频 ✓（完整 SHA-256、时长/帧率/分辨率/音轨）
- 自动镜头检测 ✓（失败可见，无假镜头）
- 关键帧生成 ✓
- 结构化 JSON/Markdown 导出 ✓
- 字段级溯源与人工修订 ✓
- 任务进度/失败状态/中断复用 ✓
- 证据校验真实生效 ✓
- 四区联动前端 ✓
- 真实语义描述 ✓（qwen3.5:9b-q8_0 实测，含景别/运动/光线/色彩/情感）
- Agent 带证据问答 ✓（中文检索 + shot_id/时间码引用）
- Whisper 对白转写 ✓（small 模型，逐镜头英文对白 + 绝对秒时间戳）

端到端冒烟测试：项目 `film_6ec2ce33`，10 镜头检测 + 分析任务完成，校验明确报告 10 个镜头因未配置模型而 unavailable，人工修订与修订记录写入成功。

模型接入实测：项目 `film_415d315a`，使用 qwen3.5:9b-q8_0 完成 10 镜头真实语义分析；首次校验 9/10 通过（shot_002 模型返回非法 JSON，被明确标记失败），修复解析容错并单镜头重试后 10/10 通过；Agent 中文问答返回 3 个相关镜头及 shot_001/002/003 时间码引用。

通过重启后的 HTTP 服务完整复跑：项目 `film_28333d7a`，task_15c6e0c70b34（检测 10/10）、task_5d3716b00101（分析 3/3）均完成，校验 10/10 通过，Markdown 报告 5636 字符；Agent 回答区分画面事实与分析推断并引用 shot_001/002/003 时间码。

前端补上项目列表：新增 `GET /projects` 与顶部项目下拉框，页面加载时自动打开最近项目，解决"API 已生成但网页看不到"的问题。

### 14. 镜头检测精度与时码（2026-11-25）
- 用逐帧归一化帧差 + 局部峰值 + 持续运动过滤替代 1 秒采样的直方图相关性检测；粗采样时二分精修切点
- `test.mov` 上原先误切的 shot_001/002/003（0-1s、1-2s、2-15s）已合并为单个 0-14.79s 镜头；全片重新检测为 16 镜头，边界定位到帧
- 全链路输出 `HH:MM:SS:FF` 帧时码：Shot Schema、Markdown、Agent 引用、前端列表与播放器信息
- 前端：双击镜头跳转起点；播放器下方新增时间轴 markers，悬停显示镜头号与起始帧时码，播放时高亮当前镜头
- 端到端复跑项目 `film_8bcc3ab2`：16/16 镜头检测完成、叙事分析完成、校验 16/16 通过、报告 9266 字符；Agent 引用返回帧时码区间

### 15. 接入 OmniShotCut v1.5（2026-11-25）
- 独立环境：`.tools/uv` 管理 Python 3.10 + CUDA PyTorch 2.5.1+cu121 + 官方 v1.5 权重（52.8M），RTX 4090 推理 3.25 秒/64 秒视频
- `tools/omnishotcut_infer.py` 包含 ffmpeg 9 兼容补丁（`-vsync` → `-fps_mode passthrough`）
- `app/shot_detector.py` 可插拔检测器：`provider=omnishotcut`（默认）或 `frame_diff`；输出帧区间转 Shot Schema 并带 `detector_source`
- 后处理过滤字幕换行误切：帧差小于阈值且前一帧非黑场时丢弃；黑场引导帧默认并入后续镜头（`merge_black_lead_in=true`），不单独成镜
- A/B 实测：内置帧差 16 镜头；OmniShotCut 原始 18 镜头（多出黑场引导 12 帧与字幕误切 255 帧）；过滤后 16 镜头，与原算法 15 个切点完全一致，且开头黑场并入首镜头 00:00:00:00–00:00:14:19
- 端到端复跑项目 `film_1ba15adf`：16/16 镜头检测、叙事分析完成、校验 16/16 通过、报告 9266 字符
- 注意：旧 8000 端口被遗留监听占用，当前服务运行于 http://127.0.0.1:8001

### 16. 播放器叠加与工作状态保存（2026-11-25）
- 播放器画面下边缘中间叠加镜头号 + `HH:MM:SS:FF` 播放时码，绿色粗体/浅灰描边，播放与跳转实时更新
- 新建项目时自动保存当前项目工作状态并提示；切换项目、关闭页面也会保存，下次打开恢复选中镜头与播放位置（localStorage）

### 17. 启用并验证 Whisper 对白转写（2026-11-26）
- `config.json`：`analysis.transcription_enabled=true`，新增 `analysis.transcription`（model/language/task）；当前 model=small、language=null（自动检测）、task=transcribe。`app/config.py` 默认值保持关闭，避免新安装无模型时静默下载
- 模型获取：`openaipublic.azureedge.net` 对 Python urllib 报 SSL EOF，改用 curl 下载 `small.pt`（约 484MB）到 `~/.cache/whisper`，`whisper.load_model` 直接命中缓存
- `app/transcription.py`：支持配置模型/语言/任务；Whisper 段落时间戳加上镜头起点转成视频绝对秒；返回 text + segments + language + 置信度；失败统一 status=unavailable 与明确错误
- `app/shot_builder.py`：接线转写配置；Whisper 成功时以带文本和绝对时间戳的段落替换 `audio.dialogue`（失败时保留 librosa 启发式事件）；annotations 记录 dialogue 来源/状态；证据链增加 transcription 项
- 前端：对白转写卡片显示来源及各段时间戳，点击时间码可跳转播放
- 修复 OmniShotCut 检测环境：`uv run --python 3.10` 命中损坏的符号链接（Windows os error 448），改为显式固定 `--python 3.10.22`
- 端到端复跑项目 `film_3aa07316`：16/16 镜头检测完成，14 个镜头产出真实对白，校验 16/16 通过，报告 7221 字符；Agent 以 "priests" 检索命中 shot_013/015，问答返回带 shot_id 与帧时码的引用

### 18. CSV/HTML 导出与人物/因果分析（2026-11-27）
- P0：实现 `export_csv` 与 `export_html`，新增 `GET /export/csv`（UTF-8 BOM，Excel 可直接打开）和 `GET /export/html`（带关键帧的分析报告）；前端增加对应按钮
- P0：服务重启到最新代码，运行于 http://127.0.0.1:8001（8000 仍为无法清理的遗留监听）
- P1：`app/character_analysis.py` 通过本地文本模型归并跨镜头人物指称，生成人物档案（ID/别名/外观/镜头列表/首末时码），回写 `narrative.character_ids`；模型失败时回退别名匹配并明确标记 heuristic
- P1：`app/causality_analysis.py` 基于事件描述生成因果关系，带 shot_id/帧时码证据并标注 inference；修正提示词字段不一致导致的空输出，并增加一次重试
- 分析任务扩展为 5 阶段（narrative/editing/emotion/characters/causality）
- 前端镜头详情新增人物关联与因果推断卡片；Markdown/HTML 报告加入人物档案与因果章节
- 端到端复跑项目 `film_3aa07316`：5/5 分析阶段完成，校验 16/16 通过；人物 2 个档案覆盖 12 镜头；因果 3 条关系；CSV 18 行、HTML 含 16 张关键帧

### 19. 镜头切点量化评测工具（2026-11-27）
- 新增 `tools/evaluate_shot_detection.py`：读取人工标注切点（帧号 `boundaries`、秒 `cuts_seconds` 或帧时码 `cuts_timecode`），与 `shots.json` 或 OmniShotCut `ranges` 结果按可配置帧容差一对一匹配
- 输出 TP/FP/FN、precision/recall/F1、匹配切点平均/中位/最大误差；`--agreement` 模式明确标为检测器互校一致度，不冒充对标注的准确率
- 已验证三种标注输入格式；帧差项目 `film_8bcc3ab2` 与 OmniShotCut 项目 `film_3aa07316` 互校 15/15 切点完全一致（F1=1.0，误差 0 帧）
- 原始 OmniShotCut 结果（18 镜头）与后处理结果（16 镜头）互校：15 个切点匹配、0 误差，2 个漏切（帧 12/255）正是黑场引导帧与字幕误切的后处理过滤目标
- 新增 `tools/annotate_shots.py`：OpenCV 逐帧标注窗口，方向键逐帧/跳秒、空格播放、`s` 切换切点、`a`/`n` 跳转、`d` 撤销；每次变更原子写入 JSON 并支持续标，输出格式直接供评测脚本使用；时码、存取、逐帧读取已验证，窗口交互需用户本地运行
- 已用 `tools/annotate_shots.py` 完成 `test.mov` 人工标注 14 个切点（`annotations/test.mov.json`），首次得到对标注的真实准确率：检测 15 切点、14 命中、0 漏切、1 误报（帧 952），precision 0.9333、recall 1.0、F1 0.9655，匹配切点误差 0 帧；报告 `results/eval_human_vs_omnishotcut.json`
- 帧 952 待人工复核：检测器认为是切点、标注未包含，需确认是真实切点还是后处理未滤净的误切
- 新增 `tools/generate_semantic_template.py`：从项目输出生成语义标注模板，`prefilled` 预填模型输出供校对，`blank` 空白供独立盲标；模板内嵌 13 个分类字段的枚举取值，人物预填 ID/别名/镜头列表，因果预填三元组
- 新增 `tools/evaluate_semantic_analysis.py`：分类字段 accuracy + macro 平均、情绪类别 micro-F1、张力 MAE、人物按镜头集合 Jaccard 对齐、因果三元组 P/R/F1、三类自由文本字符二元组 Jaccard（仅词汇重合基线）；未标注字段自动跳过支持部分标注
- 自检：预填模板自比对各项 1.0；空白模板各项正确显示为跳过；报告 `results/semantic_eval_prefilled_selfcheck.json`
- 语义字段仍无严格盲标集，需在 `annotations/film_3aa07316.semantic.blank.json` 上由未看过模型输出的人独立填写后才能得到无偏准确率

### 20. 帧 952 复核与语义字段首轮量化（2026-11-27）
- 逐帧复核帧 951/952/953：951 是金发神职人员正面特写，952 切到光头灰白胡须男子侧脸，主体/景别/光线全变，是真实对话正反打切点；人工标注漏标，已补入 `annotations/test.mov.json`
- 修正后切点评测：15/15 命中、0 FP/FN、误差 0 帧，precision/recall/F1 全为 1.0；报告 `results/eval_human_vs_omnishotcut.json`
- 基于 16 张代表关键帧独立填写 `annotations/film_3aa07316.semantic.blank.json`（mode=`blind_with_prior_exposure`，标注者此前读过模型输出，非严格盲标）
- 语义评测 `results/semantic_eval_human.json`：分类字段 macro accuracy 0.7933；情绪 micro-F1 0.381、张力 MAE 0.7333；自由文本二元组 Jaccard 仅 0.07–0.29（词汇基线，不等于语义错误）；人物 2 个档案均对齐（Jaccard 0.86/1.0）
- 因果三元组 F1=0，但镜头对级 F1=1.0：标注用"对话接续"、模型用"促使"，三组镜头连接完全一致，属关系标签词表不统一；评测工具新增 `pair_level_f1` 指标避免结构正确被标签口径掩盖
- 分类字段主要分歧：lighting.quality 0.4375、color.dominant_tone 0.5625、lighting.contrast 0.6875、background_motion 0.5，集中在光线/色彩等主观维度

### 21. 按 PRD 逐项补齐（2026-11-27）
- 视觉层：Shot Schema 0.2 新增 focus_shift / guiding_line / 光线 5 项 / 色温 2 项 / motion_trend / objects(道具/视觉元素/空间关系) / narrative.character_details；`VISUAL_PROMPT` 同步扩展，`actual_luminaire_temperature` 默认 unavailable 明确不推测灯具
- 声音层：新增 `app/sound_relationship.py`，时间码可测量项（跨切点/先行/延续）+ 文本模型推断项（画内画外/7 种声画关系），分析任务扩展为 6 阶段
- 剪辑层：12 种组接关系确定性信号（其中形状匹配/空间跳跃/平行剪辑无可靠信号，明确恒为未命中不伪造）、皮尔逊相关、5 个剪辑逻辑问答
- 情感层：镜头/场景/全片三层曲线，张力依据关联构图、音乐、剪辑密度、叙事揭示
- Agent 层：事件补 participants/preconditions/result，新增 character_motivation 与 scene_connections；`app/agent_tools.py` 实现 PRD 第 8 章 9 个工具接口，通过 `/agent/tools/{tool_name}` 暴露
- 核心 API：FR-002 手动调整切点（重生成关键帧+重建场景+索引+修订记录）、FR-003 时间段分析、代理视频、时间码索引、`ModelProvider.analyze_audio` 显式不可用、可编辑字段 7→34、分析分辨率/采样率配置化
- 剧本与 Schema：`app/script_export.py` 生成幕/场景/镜头剧本（三等分标注为约定）、`schemas/shot.schema.json` + `app/schema_validation.py` 标准库 draft-07 子集校验并接入 /validate
- 验证：全量 py_compile 通过；16 镜头 Schema 校验 0 错误；API 实测 script/export/script/agent tools/timecode-index 均 200；修复 script_export 字典访问 bug 与 FastAPI **kwargs 不支持问题
- 性能修复：初版剪辑逻辑逐镜头调用（15 次）+ 声画关系逐镜头调用（16 次）导致 Ollama 堵塞超 10 分钟；改为各一次批量调用（31→2 次），并改剪辑问答为纯文本 `===` 分隔格式规避模型非法 JSON；容错 `_parse_json` 无法修复中文引号语法错误
- 六阶段分析任务 `task_9a5e75565c12` 完整通过：15/15 剪辑逻辑问答 inference（含 5 问完整回答）、16/16 声画关系 inference、8 个跨切点/8 个延续、相关系数 duration_vs_dialogue 0.4172 / duration_vs_tension -0.4308、16 镜头情绪曲线、事件 15/16 带前置条件、人物动机 9 条、人物 positions/expressions/states 已填充
- 全量验证：所有 app/tools 模块 py_compile 通过；9 个产物 JSON 可解析；script/export/script/sound-relationship/timecode-index/agent tools 等 API 实测 200；Schema 16 镜头 0 错误
- 仍未达标：shape matching / spatial jump / parallel editing 三项无可靠自动信号，明确恒为未命中；主题与视觉意象需人工归纳；语义字段准确率仍无严格盲标集

更新时间：2026-11-27

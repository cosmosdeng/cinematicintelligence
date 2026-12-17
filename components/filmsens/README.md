# FilmSens 独立组件

这是从原独立项目迁入的可独立运行源目录（app / tools /
frontend / schemas / requirements），不是 CI 的 Python 包，也不使用 CI 的数据库。
原目录的样本项目、权重、FFmpeg 便携包、虚拟环境、日志和 `test.mov` 未迁入版本库。

FilmSens 在 CI 平台中只负责**视觉层与听觉层的解析**：

- 视觉层：OmniShotCut 镜头侦测/切分、帧级时间轴、关键帧、低层光流测量；
- 听觉层：librosa 低层声学特征、Whisper 带时间戳对白转写；
- **不调用视觉语义模型**：镜头描述、景别、构图、运镜、人物、情绪、叙事等字段标为
  `delegated_to_filmind`。`parse_status=completed` 表示解析成功，与语义是否存在无关。
- 解析完成后由用户手动点击「发送给 FilmMind」，由 CI 平台导入后触发平台后端中的
  FilmMind 理解组件；FilmSens 不会自动推送，也不保存权威语义结论。
- 旧的 `叙事分析`、`证据校验` 及语义报告/剧本按钮已从主界面隐藏；`/analyze`、
  `/reanalyze` 语义入口停用。`shot_builder.py`、`character_analysis.py` 等仅作为
  历史实验代码保留，默认解析路径不引用它们。

## 运行

Windows 原生（PowerShell，当前本机）：

```powershell
scripts\filmsens_up.ps1 setup    # 创建 components\filmsens\.venv（需 uv + Python 3.12）
scripts\filmsens_up.ps1 start    # http://127.0.0.1:8001
scripts\filmsens_up.ps1 status
scripts\filmsens_up.ps1 logs
scripts\filmsens_up.ps1 stop
```

PowerShell 脚本会把 `tools\uv` 加入子进程 PATH，并使用工作区 `data\uv-cache` 与
`data\filmsens\config.json`。首次启动自动复制配置；详细前提和模型权重位置见根目录
[`docs/INSTALL_WINDOWS.md`](../../docs/INSTALL_WINDOWS.md)。

WSL2 / Linux（原有）：

在仓库根目录：

```bash
scripts/filmsens_up.sh setup    # uv + Python 3.12 创建 components/filmsens/.venv
scripts/filmsens_up.sh start    # http://127.0.0.1:8001
scripts/filmsens_up.sh status
scripts/filmsens_up.sh logs
scripts/filmsens_up.sh stop
```

首次 start 自动把 `config.example.json` 复制到 `data/filmsens/config.json`。
`model.provider` 是历史实验字段，默认解析不使用。检测默认 OmniShotCut v1.5，权重
放 `data/filmsens/models/OmniShotCut_v1.5/OmniShotCut_ckpt.pth`（GPU + `uv` 可用时），
或把 config 的 `shot_detection.provider` 改成 `frame_diff` 用内置 OpenCV。
对白转写由 `openai-whisper`（requirements 已列）完成，首次会下载模型。

## 网页运行日志 Console

页面顶栏右侧的 **Console** 按钮打开底部运行日志面板（出错时自动弹出）：

- `API`：每次请求的方法、路径、耗时、HTTP 状态和服务端错误详情；
- `TASK` / `CI`：镜头检测、叙事分析任务阶段变化与发送到 CI 的工作流状态；
- `BROWSER`：`console.log/info/warn/error`、未捕获异常与 Promise 拒绝；
- `SERVER`：轮询 `GET /logs?after=<seq>` 获取的服务端最近日志（任务开始/结束、
  OmniShotCut/Whisper 失败堆栈、multipart 等警告、uvicorn 错误/启动日志）。
  日志为进程内环形缓冲（最多 800 条，重启清空）；`/logs` 不记录访问日志本身，避免轮询刷屏。

无参数动作（镜头检测、叙事分析、证据校验）使用无请求体的 POST；`python-multipart`
已从 0.0.9 升至 0.0.20，兼容浏览器发送的空 multipart 关闭边界。若服务重启时仍有
运行中的任务，启动时会标记该任务 failed（错误写明中断），已完成的逐镜头结果保留，
重新检测时会复用。

## 与 CI 的一键闭环

- 顶栏「发送到 CI」→ `POST /project/{id}/send-to-ci`。
- 顶栏「发送给 FilmMind」→ `POST /project/{id}/send-to-filmind`（旧路径
  `/send-to-ci` 仍作为兼容别名）；此操作用户手动触发，表示解析结果交接给 FilmMind。
- CI 端 `FILMSENS_AUTO_DOWNSTREAM=true` 表示收到用户发送后自动运行 FilmMind 的
  人物关联与影视分析；它不是 FilmSens 自动推送。
- `GET /project/{id}/handoff` 可先查看只读交接包（不发送）。
- `GET /project/{id}/ci-status` 查询最近一次导入 Run 状态。
- 离线：`python tools/send_to_ci.py <project_dir> --export-only out.json` 或省略该参数直发。

配置中的 `integration.ci_url` 默认 `http://127.0.0.1:8000`；`ci_token` 与 CI 的
`FILMSENS_IMPORT_TOKEN` 对应；`media_uri` 可把 Windows 上的源路径映射成 CI 可见路径。
环境变量 `FILMSENS_CI_URL` / `FILMSENS_CI_TOKEN` 可覆盖配置。

交接合同、接口、不可变量、迁移和限制见仓库根
[`docs/FILMSENS_INTEGRATION.md`](../../docs/FILMSENS_INTEGRATION.md)。

历史实现说明保留在 `progress.md`，其中写的是原始独立工程（例如
`.tools/uv/uv.exe`、`projects/`）；在本组件中路径以 `config.example.json` 为准。

作为 CI 仓库的子目录运行时，`uv run` 需带 `--no-project`（示例已带），否则 uv 会
向上发现 CI 的 `pyproject.toml`（Python >=3.12）并拒绝 OmniShotCut 的 Python 3.10 环境。

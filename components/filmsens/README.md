# FilmSens 独立组件

这是从原 `C:\Users\dengyu\project\filmsens` 迁入的可独立运行源目录（app / tools /
frontend / schemas / requirements），不是 CI 的 Python 包，也不使用 CI 的数据库。
原目录的样本项目、权重、FFmpeg 便携包、虚拟环境、日志和 `test.mov` 未迁入版本库。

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
默认 `model.provider=heuristic` 不依赖外部模型；检测默认 OmniShotCut v1.5，权重
放 `data/filmsens/models/OmniShotCut_v1.5/OmniShotCut_ckpt.pth`（GPU + `uv` 可用时），
或把 config 的 `shot_detection.provider` 改成 `frame_diff` 用内置 OpenCV。
对白转写由 `openai-whisper`（requirements 已列）完成，首次会下载模型。

## 与 CI 的一键闭环

- 顶栏「发送到 CI」→ `POST /project/{id}/send-to-ci`。
- `GET /project/{id}/handoff` 可先查看只读交接包（不发送）。
- `GET /project/{id}/ci-status` 查询最近一次导入 Run 状态。
- 离线：`python tools/send_to_ci.py <project_dir> --export-only out.json` 或省略该参数直发。

配置中的 `integration.ci_url` 默认 `http://127.0.0.1:8000`；`ci_token` 与 CI 的
`FILMSENS_IMPORT_TOKEN` 对应；`media_uri` 可把 Windows 上的源路径映射成 CI 可见路径。
环境变量 `FILMSENS_CI_URL` / `FILMSENS_CI_TOKEN` 可覆盖配置。

交接合同、接口、不可变量、迁移和限制见仓库根
[`docs/FILMSENS_INTEGRATION.md`](../../docs/FILMSENS_INTEGRATION.md)。

历史实现说明保留在 `progress.md`，其中写的是原始 Windows FilmSens 目录（例如
`.tools/uv/uv.exe`、`projects/`）；在本组件中路径以 `config.example.json` 为准。

作为 CI 仓库的子目录运行时，`uv run` 需带 `--no-project`（示例已带），否则 uv 会
向上发现 CI 的 `pyproject.toml`（Python >=3.12）并拒绝 OmniShotCut 的 Python 3.10 环境。

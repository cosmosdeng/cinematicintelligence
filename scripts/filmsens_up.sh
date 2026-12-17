#!/usr/bin/env bash
# FilmSens 独立组件进程管理（与 CI API/前端分离；默认 :8001，CI 默认 :8000）。
#
# 用法: scripts/filmsens_up.sh {setup|start|stop|status|restart|logs|help}
#   setup   创建 components/filmsens/.venv 并安装 FilmSens 依赖（需 uv 与 Python 3.12）
#   start   （默认）启动 FilmSens API + 静态前端，健康检查 /health
#   stop    停止 FilmSens（不动 CI API/前端/数据库）
#   status  查看 FilmSens 运行状态与 HTTP 健康码
#   restart stop 后 start
#   logs    跟踪 data/logs/filmsens.log
#
# 配置：首次 start 会把 components/filmsens/config.example.json 复制为
# data/filmsens/config.json；可用 FILMSENS_CONFIG 指向已有配置。
# 环境变量：FILMSENS_PORT(8001), API_PORT(8000), FILMSENS_CI_URL, FILMSENS_CI_TOKEN。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPONENT="$ROOT/components/filmsens"
LOG_DIR="$ROOT/data/logs"
RUN_DIR="$ROOT/data/run"
PID_FILE="$RUN_DIR/filmsens.pid"
LOG_FILE="$LOG_DIR/filmsens.log"
FILMSENS_PORT="${FILMSENS_PORT:-8001}"
API_PORT="${API_PORT:-8000}"
CI_URL="${FILMSENS_CI_URL:-http://127.0.0.1:$API_PORT}"
CONFIG="${FILMSENS_CONFIG:-$ROOT/data/filmsens/config.json}"
HEALTH_URL="http://127.0.0.1:$FILMSENS_PORT/health"
WEB_URL="http://127.0.0.1:$FILMSENS_PORT/"
PY="$COMPONENT/.venv/bin/python"

usage() {
  cat <<EOF
用法: $0 {setup|start|stop|status|restart|logs|help}
  setup   创建组件独立 .venv 并安装 requirements.txt
  start   （默认）启动 FilmSens API/前端（:$FILMSENS_PORT）
  stop    停止 FilmSens，不影响 CI
  status  组件进程与健康状态
  restart 先 stop 再 start
  logs    跟踪 data/logs/filmsens.log
  help    显示本帮助
EOF
}

curl_() { curl -s --noproxy '*' -o /dev/null -w '%{http_code}' -m 3 "$@"; }

pid_owned() {
  local pid="$1" cmd
  kill -0 "$pid" 2>/dev/null || return 1
  cmd="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null)" || return 1
  [[ "$cmd" == *"$COMPONENT"* ]]
}

is_running() { [ -f "$PID_FILE" ] && pid_owned "$(cat "$PID_FILE")"; }

do_setup() {
  local uv_bin="${UV_BIN:-}"
  if [ -z "$uv_bin" ]; then
    uv_bin="$(command -v uv 2>/dev/null || true)"
  fi
  if [ -z "$uv_bin" ] || [ ! -x "$uv_bin" ]; then
    echo "未找到 uv；请安装 uv 或设置 UV_BIN 指向可执行文件（如 .tools/uv/uv）" >&2
    exit 1
  fi
  "$uv_bin" venv "$COMPONENT/.venv" --python 3.12
  "$uv_bin" pip install --python "$PY" -r "$COMPONENT/requirements.txt"
  echo "FilmSens 独立环境已安装：$COMPONENT/.venv"
  echo "提示：首次对白转写会由 Whisper 下载模型（small 约 484MB）；OmniShotCut 见组件 README。"
}

stop_one() {
  if [ ! -f "$PID_FILE" ]; then
    echo "[filmsens] 未在运行"
    return 0
  fi
  local pid
  pid="$(cat "$PID_FILE")"
  if ! kill -0 "$pid" 2>/dev/null; then
    echo "[filmsens] 未在运行"
    rm -f "$PID_FILE"
    return 0
  fi
  if ! pid_owned "$pid"; then
    echo "[filmsens] pid $pid 已被无关进程复用，跳过并清理 pid 文件"
    rm -f "$PID_FILE"
    return 0
  fi
  kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  for _ in $(seq 1 20); do
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.25
  done
  kill -KILL -- "-$pid" 2>/dev/null || kill -9 "$pid" 2>/dev/null || true
  rm -f "$PID_FILE"
  echo "[filmsens] 已停止（pid $pid）"
}

do_start() {
  if [ ! -x "$PY" ]; then
    echo "缺少 FilmSens 独立环境 $PY；请先运行: scripts/filmsens_up.sh setup" >&2
    exit 1
  fi
  mkdir -p "$LOG_DIR" "$RUN_DIR" "$(dirname "$CONFIG")"
  if [ ! -f "$CONFIG" ]; then
    cp "$COMPONENT/config.example.json" "$CONFIG"
    echo "[filmsens] 已生成默认配置：$CONFIG（可按需修改模型/转写/CI 地址）"
  fi
  if is_running; then
    echo "[filmsens] 已在运行（pid $(cat "$PID_FILE")）"
    return 0
  fi
  if command -v ss >/dev/null 2>&1 \
     && grep -qE ":$FILMSENS_PORT([^0-9]|$)" < <(ss -tln 2>/dev/null); then
    echo "[filmsens] 端口 :$FILMSENS_PORT 已被占用，请先排查或设置 FILMSENS_PORT" >&2
    exit 1
  fi
  # shellcheck disable=SC2016  # $$ 须在子 shell 展开
  setsid bash -c 'echo $$ > "$1"; shift; exec "$@"' bash "$PID_FILE" \
    env FILMSENS_CONFIG="$CONFIG" FILMSENS_CI_URL="$CI_URL" \
    FILMSENS_CI_TOKEN="${FILMSENS_CI_TOKEN:-}" \
    "$PY" -m uvicorn --app-dir "$COMPONENT" app.main:app \
    --host 127.0.0.1 --port "$FILMSENS_PORT" \
    > "$LOG_FILE" 2>&1 < /dev/null &
  disown || true
  for _ in $(seq 1 30); do
    if [ "$(curl_ "$HEALTH_URL")" = "200" ]; then
      echo "[filmsens] 就绪: $WEB_URL（pid $(cat "$PID_FILE")，日志 $LOG_FILE）"
      return 0
    fi
    if [ -s "$PID_FILE" ] && ! pid_owned "$(cat "$PID_FILE")"; then
      echo "[filmsens] 进程已退出，日志见 $LOG_FILE" >&2
      return 1
    fi
    sleep 1
  done
  echo "[filmsens] 健康检查超时: $HEALTH_URL（日志 $LOG_FILE）" >&2
  stop_one
  return 1
}

do_status() {
  if is_running; then
    echo "[filmsens] 运行中（pid $(cat "$PID_FILE")，HTTP $(curl_ "$HEALTH_URL")，$WEB_URL）"
  else
    echo "[filmsens] 未运行"
  fi
}

case "${1:-start}" in
  setup)   do_setup ;;
  start)   do_start ;;
  stop)    stop_one ;;
  restart) stop_one; do_start ;;
  status)  do_status ;;
  logs)
    mkdir -p "$LOG_DIR"
    touch "$LOG_FILE"
    tail -n 80 -F "$LOG_FILE"
    ;;
  help|-h|--help) usage ;;
  *)
    echo "未知子命令: $1" >&2
    usage >&2
    exit 1
    ;;
esac

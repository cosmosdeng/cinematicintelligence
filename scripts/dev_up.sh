#!/usr/bin/env bash
# 一键启动/停止 Cinematic Intelligence 开发环境（README §启动步骤 的脚本化）。
#
# 用法: scripts/dev_up.sh [start|stop|status|restart|logs|open|help]
#   start   （默认）起数据库 + 迁移 + API(:$API_PORT) + 前端(:$FRONTEND_PORT)，后台运行并健康检查
#   stop    停 API/前端/数据库
#   status  查看各组件运行状态
#   restart 先 stop 再 start
#   logs    跟踪 API 与前端日志（Ctrl-C 退出跟踪，不影响服务）
#   open    浏览器打开页面（open [web|api]，默认 web）
#   help    显示用法（--help / -h 同义）
#
# 端口可配置：API_PORT / FRONTEND_PORT 环境变量覆盖默认 8000 / 5173，例如
#   API_PORT=8100 FRONTEND_PORT=5273 scripts/dev_up.sh start
# 前端 vite.config.ts 同读这两个变量（/api 代理随 API_PORT 走）。
#
# 约定（TECHNICAL_DECISIONS D-03/D-05）：.venv 的 python、便携版 PG、
# 本地 curl 须绕过 http_proxy（--noproxy '*'，见 docs/INSTALL.md §8）。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT/data/logs"
RUN_DIR="$ROOT/data/run"
BACKEND_PID="$RUN_DIR/backend.pid"
FRONTEND_PID="$RUN_DIR/frontend.pid"
API_PORT="${API_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
API_URL="http://127.0.0.1:$API_PORT/api/projects"
API_DOCS_URL="http://127.0.0.1:$API_PORT/docs"
WEB_URL="http://127.0.0.1:$FRONTEND_PORT/"
PY="$ROOT/.venv/bin/python"

curl_() { curl -s --noproxy '*' -o /dev/null -w '%{http_code}' -m 3 "$@"; }

usage() {
  cat <<EOF
用法: $0 {start|stop|status|restart|logs|open|help}
  start   （默认）起数据库 + 迁移 + API(:$API_PORT) + 前端(:$FRONTEND_PORT)，后台运行并健康检查
  stop    停 API/前端/数据库
  status  查看各组件运行状态
  restart 先 stop 再 start
  logs    跟踪 API 与前端日志（Ctrl-C 退出跟踪，不影响服务）
  open    浏览器打开页面（open [web|api]，默认 web）
  help    显示本帮助（--help / -h 同义）

端口：API_PORT / FRONTEND_PORT 环境变量覆盖默认 8000 / 5173
EOF
}

# pid 复用防护：存活还须 cmdline 含项目路径才算本脚本进程，
# 避免 stale pid 文件在 pid 被系统复用后误杀无关进程
pid_owned() {
  local pid="$1" cmd
  kill -0 "$pid" 2>/dev/null || return 1
  cmd="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null)" || return 1
  [[ "$cmd" == *"$ROOT"* ]]
}

is_running() { [ -f "$1" ] && pid_owned "$(cat "$1")"; }

# 后台启动并自写 pid（setsid 脱离终端；bash -c 内 echo $$ 再 exec，pid 即最终进程）
spawn() {
  local name="$1" pidfile="$2" logfile="$3"; shift 3
  if is_running "$pidfile"; then
    echo "[$name] 已在运行（pid $(cat "$pidfile")）"
    return 0
  fi
  mkdir -p "$(dirname "$pidfile")" "$(dirname "$logfile")"
  # shellcheck disable=SC2016  # $$ 须在子 shell 展开，此处单引号是有意的
  setsid bash -c 'echo $$ > "$1"; shift; exec "$@"' bash "$pidfile" "$@" \
    > "$logfile" 2>&1 < /dev/null &
  disown || true
  # 等 pid 文件落盘（正常毫秒级），避免紧接着的 stop/status 查不到进程
  for _ in $(seq 1 20); do
    [ -s "$pidfile" ] && break
    sleep 0.1
  done
  echo "[$name] 启动中 → $logfile"
}

stop_one() {
  local name="$1" pidfile="$2"
  if [ ! -f "$pidfile" ]; then
    echo "[$name] 未在运行"
    return 0
  fi
  local pid; pid="$(cat "$pidfile")"
  if ! kill -0 "$pid" 2>/dev/null; then
    echo "[$name] 未在运行"
    rm -f "$pidfile"
    return 0
  fi
  if ! pid_owned "$pid"; then
    # stale pid 文件：该 pid 已被无关进程复用，绝不能连进程组一起杀
    echo "[$name] pid $pid 已被无关进程复用，跳过并清理 pid 文件"
    rm -f "$pidfile"
    return 0
  fi
  # spawn 用 setsid → pid 即会话首进程；负号向整进程组发信号，
  # 防止 npm/vite 等子进程残留占端口
  kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  for _ in $(seq 1 20); do
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.25
  done
  kill -KILL -- "-$pid" 2>/dev/null || kill -9 "$pid" 2>/dev/null || true
  rm -f "$pidfile"
  echo "[$name] 已停止（pid $pid）"
}

wait_http() {
  local name="$1" url="$2" tries="$3" pidfile="$4"
  for _ in $(seq 1 "$tries"); do
    if [ "$(curl_ "$url")" = "200" ]; then
      echo "[$name] 就绪: $url"
      return 0
    fi
    # 进程已死（启动即崩/端口非法等）→ 不再空等健康检查超时，快进到回滚
    # pid 文件尚未落盘时（spawn 刚起）继续等，不误判
    if [ -s "$pidfile" ] && ! pid_owned "$(cat "$pidfile")"; then
      echo "[$name] 进程已退出（pid $(cat "$pidfile")，日志见 $LOG_DIR）" >&2
      return 1
    fi
    sleep 1
  done
  echo "[$name] 健康检查超时: $url（日志见 $LOG_DIR）" >&2
  return 1
}

# 端口被任何非本脚本进程占用（含纯 TCP 占坑、无 HTTP 响应的）→ 拒绝启动，
# 避免 vite 偷偷换端口或等到健康检查超时才回滚。
# 先 ss 看 LISTEN（快拒），再 HTTP 探测兜底（!= 000 判占用：目录路径可 301）。
guard_port() {
  local name="$1" port="$2" url="$3" pidfile="$4"
  is_running "$pidfile" && return 0
  if command -v ss >/dev/null 2>&1 && ss -tln 2>/dev/null | grep -qE ":$port([^0-9]|$)"; then
    echo "[$name] 端口被非本脚本进程占用（:$port 已有 LISTEN），请先排查后再启动" >&2
    exit 1
  fi
  if [ "$(curl_ "$url")" != "000" ]; then
    echo "[$name] 端口被非本脚本进程占用（$url 有响应），请先排查后再启动" >&2
    exit 1
  fi
}

do_start() {
  if [ ! -x "$PY" ]; then
    echo "缺少 .venv，请先按 docs/INSTALL.md §2 创建（uv venv + uv pip install -e \".[dev]\"）" >&2
    exit 1
  fi

  echo "== 1/5 数据库 =="
  bash "$ROOT/scripts/dev_db.sh" start

  echo "== 2/5 配置与迁移 =="
  [ -f "$ROOT/.env" ] || cp "$ROOT/.env.example" "$ROOT/.env"
  (cd "$ROOT" && "$PY" -m alembic -q -c backend/alembic.ini upgrade head)

  echo "== 3/5 API（:$API_PORT）=="
  guard_port API "$API_PORT" "$API_DOCS_URL" "$BACKEND_PID"
  # dev_env.sh：CUDA_VISIBLE_DEVICES + PG/NPP 的 LD_LIBRARY_PATH
  # shellcheck disable=SC1091
  source "$ROOT/scripts/dev_env.sh" >/dev/null
  spawn backend "$BACKEND_PID" "$LOG_DIR/backend.log" \
    "$PY" -m uvicorn --app-dir "$ROOT/backend" app.main:app --host 127.0.0.1 --port "$API_PORT"

  echo "== 4/5 前端（:$FRONTEND_PORT）=="
  guard_port 前端 "$FRONTEND_PORT" "$WEB_URL" "$FRONTEND_PID"
  if [ ! -d "$ROOT/frontend/node_modules" ]; then
    echo "[frontend] node_modules 缺失，先 npm install（首次较慢）"
    (cd "$ROOT/frontend" && npm install --no-audit --no-fund)
  fi
  # 直接 exec vite 二进制（npm run dev 会多包一层 npm，TERM 后子进程易残留）；
  # API_PORT/FRONTEND_PORT 传给 vite.config.ts（端口 + /api 代理目标），
  # --strictPort：端口被占直接失败，不自动换端口（guard 已先拒，双保险）
  export API_PORT FRONTEND_PORT
  spawn frontend "$FRONTEND_PID" "$LOG_DIR/frontend.log" \
    "$ROOT/frontend/node_modules/.bin/vite" "$ROOT/frontend" --strictPort

  echo "== 5/5 健康检查 =="
  if ! wait_http API "$API_URL" 30 "$BACKEND_PID" \
     || ! wait_http 前端 "$WEB_URL" 60 "$FRONTEND_PID"; then
    echo "启动失败，回滚已拉起的服务（数据库保留运行）" >&2
    stop_one frontend "$FRONTEND_PID"
    stop_one backend "$BACKEND_PID"
    exit 1
  fi

  echo
  echo "启动完成："
  echo "  前端  $WEB_URL"
  echo "  API   $API_DOCS_URL"
  echo "  日志  $LOG_DIR/{backend,frontend}.log（scripts/dev_up.sh logs 可跟踪）"
}

do_stop() {
  stop_one frontend "$FRONTEND_PID"
  stop_one backend "$BACKEND_PID"
  bash "$ROOT/scripts/dev_db.sh" stop || echo "[db] 未在运行"
}

do_status() {
  for pair in "backend:$BACKEND_PID:$API_DOCS_URL" \
              "frontend:$FRONTEND_PID:$WEB_URL"; do
    local name rest pidfile url
    name="${pair%%:*}"; rest="${pair#*:}"
    pidfile="${rest%%:*}"; url="${rest#*:}"
    if is_running "$pidfile"; then
      echo "[$name] 运行中（pid $(cat "$pidfile")，HTTP $(curl_ "$url")）"
    else
      echo "[$name] 未运行"
    fi
  done
  bash "$ROOT/scripts/dev_db.sh" status 2>&1 | tail -1 | sed 's/^/[db] /' || echo "[db] 未运行"
}

# 浏览器打开 URL：DEV_UP_OPEN_CMD 可覆盖打开命令（测试用 echo，不真开浏览器）；
# 否则按 wslview / xdg-open / open(macOS) / cmd.exe(WSL) 顺序探测
open_url() {
  local url="$1"
  if [ -n "${DEV_UP_OPEN_CMD:-}" ]; then
    # shellcheck disable=SC2086
    $DEV_UP_OPEN_CMD "$url"
  elif command -v wslview >/dev/null 2>&1; then
    wslview "$url"
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$url"
  elif command -v open >/dev/null 2>&1; then
    open "$url"
  elif command -v cmd.exe >/dev/null 2>&1; then
    cmd.exe /c start "" "$url" >/dev/null 2>&1
  else
    echo "未找到可用的浏览器打开命令（wslview/xdg-open/open），请手动访问: $url" >&2
    return 1
  fi
  echo "已打开: $url"
}

do_open() {
  local url
  case "${1:-web}" in
    web) url="$WEB_URL" ;;
    api) url="$API_DOCS_URL" ;;
    *)
      echo "未知 open 目标: $1（支持 web|api）" >&2
      usage >&2
      exit 1
      ;;
  esac
  open_url "$url"
}

case "${1:-start}" in
  start)   do_start ;;
  stop)    do_stop ;;
  restart) do_stop; do_start ;;
  status)  do_status ;;
  open)    do_open "${2:-web}" ;;
  logs)
    # 缺目录/空文件不报错：先补齐再跟随；-F 对日志被删重建自动重试
    mkdir -p "$LOG_DIR"
    touch "$LOG_DIR/backend.log" "$LOG_DIR/frontend.log"
    exec tail -F "$LOG_DIR/backend.log" "$LOG_DIR/frontend.log"
    ;;
  help|-h|--help)
    usage
    ;;
  *)
    echo "未知子命令: $1" >&2
    usage >&2
    exit 1
    ;;
esac

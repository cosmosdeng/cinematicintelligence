#!/usr/bin/env bash
# 一键启动/停止 Cinematic Intelligence 开发环境（README §启动步骤 的脚本化）。
#
# 用法: scripts/dev_up.sh [start|stop|status|restart|logs|help]
#   start   （默认）起数据库 + 迁移 + API(:8000) + 前端(:5173)，后台运行并健康检查
#   stop    停 API/前端/数据库
#   status  查看各组件运行状态
#   restart 先 stop 再 start
#   logs    跟踪 API 与前端日志（Ctrl-C 退出跟踪，不影响服务）
#   help    显示用法（--help / -h 同义）
#
# 约定（TECHNICAL_DECISIONS D-03/D-05）：.venv 的 python、便携版 PG、
# 本地 curl 须绕过 http_proxy（--noproxy '*'，见 docs/INSTALL.md §8）。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$ROOT/data/logs"
RUN_DIR="$ROOT/data/run"
BACKEND_PID="$RUN_DIR/backend.pid"
FRONTEND_PID="$RUN_DIR/frontend.pid"
API_URL="http://127.0.0.1:8000/api/projects"
WEB_URL="http://127.0.0.1:5173/"
PY="$ROOT/.venv/bin/python"

curl_() { curl -s --noproxy '*' -o /dev/null -w '%{http_code}' -m 3 "$@"; }

usage() {
  cat <<EOF
用法: $0 {start|stop|status|restart|logs|help}
  start   （默认）起数据库 + 迁移 + API(:8000) + 前端(:5173)，后台运行并健康检查
  stop    停 API/前端/数据库
  status  查看各组件运行状态
  restart 先 stop 再 start
  logs    跟踪 API 与前端日志（Ctrl-C 退出跟踪，不影响服务）
  help    显示本帮助（--help / -h 同义）
EOF
}

is_running() { [ -f "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null; }

# 后台启动并自写 pid（setsid 脱离终端；bash -c 内 echo $$ 再 exec，pid 即最终进程）
spawn() {
  local name="$1" pidfile="$2" logfile="$3"; shift 3
  if is_running "$pidfile"; then
    echo "[$name] 已在运行（pid $(cat "$pidfile")）"
    return 0
  fi
  mkdir -p "$(dirname "$pidfile")" "$(dirname "$logfile")"
  setsid bash -c 'echo $$ > "$1"; shift; exec "$@"' bash "$pidfile" "$@" \
    > "$logfile" 2>&1 < /dev/null &
  disown || true
  echo "[$name] 启动中 → $logfile"
}

stop_one() {
  local name="$1" pidfile="$2"
  if ! is_running "$pidfile"; then
    echo "[$name] 未在运行"
    rm -f "$pidfile"
    return 0
  fi
  local pid; pid="$(cat "$pidfile")"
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
  local name="$1" url="$2" tries="$3"
  for _ in $(seq 1 "$tries"); do
    if [ "$(curl_ "$url")" = "200" ]; then
      echo "[$name] 就绪: $url"
      return 0
    fi
    sleep 1
  done
  echo "[$name] 健康检查超时: $url（日志见 $LOG_DIR）" >&2
  return 1
}

# 端口有任何 HTTP 响应但不是本脚本起的进程（如残留）→ 拒绝启动，避免 vite 偷偷换端口
# 注意用 != 000 判定占用：目录路径可被 301 重定向，精确判 200 会漏
guard_port() {
  local name="$1" url="$2" pidfile="$3"
  if ! is_running "$pidfile" && [ "$(curl_ "$url")" != "000" ]; then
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

  echo "== 3/5 API（:8000）=="
  guard_port API "http://127.0.0.1:8000/docs" "$BACKEND_PID"
  # dev_env.sh：CUDA_VISIBLE_DEVICES + PG/NPP 的 LD_LIBRARY_PATH
  # shellcheck disable=SC1091
  source "$ROOT/scripts/dev_env.sh" >/dev/null
  spawn backend "$BACKEND_PID" "$LOG_DIR/backend.log" \
    "$PY" -m uvicorn --app-dir "$ROOT/backend" app.main:app --host 127.0.0.1 --port 8000

  echo "== 4/5 前端（:5173）=="
  guard_port 前端 "$WEB_URL" "$FRONTEND_PID"
  if [ ! -d "$ROOT/frontend/node_modules" ]; then
    echo "[frontend] node_modules 缺失，先 npm install（首次较慢）"
    (cd "$ROOT/frontend" && npm install --no-audit --no-fund)
  fi
  # 直接 exec vite 二进制（npm run dev 会多包一层 npm，TERM 后子进程易残留）
  spawn frontend "$FRONTEND_PID" "$LOG_DIR/frontend.log" \
    "$ROOT/frontend/node_modules/.bin/vite" "$ROOT/frontend"

  echo "== 5/5 健康检查 =="
  if ! wait_http API "$API_URL" 30 || ! wait_http 前端 "$WEB_URL" 60; then
    echo "启动失败，回滚已拉起的服务（数据库保留运行）" >&2
    stop_one frontend "$FRONTEND_PID"
    stop_one backend "$BACKEND_PID"
    exit 1
  fi

  echo
  echo "启动完成："
  echo "  前端  $WEB_URL"
  echo "  API   http://127.0.0.1:8000/docs"
  echo "  日志  $LOG_DIR/{backend,frontend}.log（scripts/dev_up.sh logs 可跟踪）"
}

do_stop() {
  stop_one frontend "$FRONTEND_PID"
  stop_one backend "$BACKEND_PID"
  bash "$ROOT/scripts/dev_db.sh" stop || echo "[db] 未在运行"
}

do_status() {
  for pair in "backend:$BACKEND_PID:http://127.0.0.1:8000/docs" \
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

case "${1:-start}" in
  start)   do_start ;;
  stop)    do_stop ;;
  restart) do_stop; do_start ;;
  status)  do_status ;;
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

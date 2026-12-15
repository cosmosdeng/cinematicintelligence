#!/usr/bin/env bash
# dev_up.sh 自动化冒烟测试：把手工验证矩阵固化为可重复执行的一键脚本。
#
# 用法: scripts/test_dev_up.sh
#   依次执行 13 个 case（start 全链路 / 幂等 / status / restart / stop 无残留 /
#   端口防护 / 失败回滚 / help / logs 空缺文件 / 未知子命令 / open 子命令 /
#   端口可配置 / stale pid 不误杀），每项打 PASS/FAIL，
#   结尾汇总 N/M，任一失败 exit 1。结束（含失败/中断）自动清理：杀测试哑进程 +
#   dev_up.sh stop、还原日志目录备份，不留任何残留服务与占端口进程。
#
# 约定：
# - 黑盒调用 scripts/dev_up.sh，不改其本体；仅本地跑，不进 CI
#   （CI 无 tools/pg-root 便携 PG 与前端依赖）。
# - 运行前置：环境已停止（8000/5173/8100/5273 无监听）、.venv 与
#   frontend/node_modules 就绪；不满足则前置检查报错退出（先 scripts/dev_up.sh
#   stop / 按 docs/INSTALL.md 准备）。
# - 断言 grep 固定中文串与 dev_up.sh 输出耦合：改 dev_up.sh 提示语需同步本测试。
# - case 7 的回滚靠「前端进程秒退」触发（FRONTEND_PORT 非法值），
#   wait_http 夭折快检使其秒级完成；不依赖健康检查耐心值。
# - 端口判定用 ss -tln（只看 LISTEN）；HTTP 探测必须 --noproxy '*'（环境有 http_proxy）。
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEV_UP="$ROOT/scripts/dev_up.sh"
PY="$ROOT/.venv/bin/python"
RUN_DIR="$ROOT/data/run"
LOG_DIR="$ROOT/data/logs"
PASS=0
FAIL=0
DUMMY_PID=""
HTTP_PID=""
LOGBAK=""

# ---- 断言与探测工具 ----------------------------------------------------------

http_code() { curl -s --noproxy '*' -o /dev/null -w '%{http_code}' -m 3 "$1"; }
port_listening() { ss -tln 2>/dev/null | grep -qE ":$1([^0-9]|$)"; }

pass() { echo "PASS: $1"; PASS=$((PASS + 1)); }
fail() { echo "FAIL: $1（$2）"; FAIL=$((FAIL + 1)); }

# ---- 清理（trap）：任何退出路径都不留垃圾 ------------------------------------

cleanup() {
  set +e
  [ -n "$HTTP_PID" ] && kill "$HTTP_PID" 2>/dev/null
  [ -n "$DUMMY_PID" ] && kill "$DUMMY_PID" 2>/dev/null
  # case 9 移走的日志目录若中断未还原则还原
  if [ -n "$LOGBAK" ] && [ -e "$LOGBAK" ] && [ ! -e "$LOG_DIR" ]; then
    mv "$LOGBAK" "$LOG_DIR"
  fi
  bash "$DEV_UP" stop >/dev/null 2>&1
}
trap cleanup EXIT
trap 'cleanup; exit 130' INT TERM

# ---- 前置检查 ---------------------------------------------------------------

precheck() {
  local ok=1
  [ -x "$PY" ] || { echo "前置检查失败：缺少 $PY，请按 docs/INSTALL.md §2 创建 .venv" >&2; ok=0; }
  [ -x "$ROOT/frontend/node_modules/.bin/vite" ] || {
    echo "前置检查失败：缺少 frontend/node_modules/.bin/vite，请先 npm install" >&2; ok=0; }
  if port_listening 8000 || port_listening 5173 || port_listening 8100 || port_listening 5273; then
    echo "前置检查失败：8000/5173/8100/5273 已有监听，请先 scripts/dev_up.sh stop 或排查残留" >&2
    ok=0
  fi
  [ "$ok" = 1 ] || exit 1
}

# ---- 各 case ----------------------------------------------------------------

case1_start() {
  local name="1 全链路启动" out rc
  out="$(bash "$DEV_UP" start 2>&1)"; rc=$?
  if [ "$rc" != 0 ]; then fail "$name" "start exit=$rc"; return; fi
  grep -q "启动完成" <<<"$out" || { fail "$name" "输出缺「启动完成」"; return; }
  [ "$(http_code http://127.0.0.1:8000/api/projects)" = 200 ] \
    || { fail "$name" "API /api/projects 非 200"; return; }
  [ "$(http_code http://127.0.0.1:5173/)" = 200 ] \
    || { fail "$name" "前端 / 非 200"; return; }
  [ "$(http_code http://127.0.0.1:5173/api/projects)" = 200 ] \
    || { fail "$name" "5173 代理 /api 非 200"; return; }
  pass "$name"
}

case2_idempotent() {
  local name="2 幂等 start" out rc
  out="$(bash "$DEV_UP" start 2>&1)"; rc=$?
  if [ "$rc" != 0 ]; then fail "$name" "start exit=$rc"; return; fi
  grep -q "已在运行" <<<"$out" || { fail "$name" "输出缺「已在运行」"; return; }
  pass "$name"
}

case3_status() {
  local name="3 status" out
  out="$(bash "$DEV_UP" status 2>&1)"
  grep -q "\[backend\] 运行中" <<<"$out" || { fail "$name" "缺「[backend] 运行中」"; return; }
  grep -q "\[frontend\] 运行中" <<<"$out" || { fail "$name" "缺「[frontend] 运行中」"; return; }
  pass "$name"
}

case4_restart() {
  local name="4 restart 后健康" out rc
  out="$(bash "$DEV_UP" restart 2>&1)"; rc=$?
  if [ "$rc" != 0 ]; then fail "$name" "restart exit=$rc"; return; fi
  grep -q "启动完成" <<<"$out" || { fail "$name" "输出缺「启动完成」"; return; }
  [ "$(http_code http://127.0.0.1:8000/api/projects)" = 200 ] \
    || { fail "$name" "API 非 200"; return; }
  [ "$(http_code http://127.0.0.1:5173/)" = 200 ] \
    || { fail "$name" "前端非 200"; return; }
  pass "$name"
}

case5_stop() {
  local name="5 stop 无残留" out rc
  out="$(bash "$DEV_UP" stop 2>&1)"; rc=$?
  if [ "$rc" != 0 ]; then fail "$name" "stop exit=$rc"; return; fi
  if port_listening 8000 || port_listening 5173; then
    fail "$name" "stop 后 8000/5173 仍有监听"; return
  fi
  out="$(bash "$DEV_UP" status 2>&1)"
  grep -q "未运行" <<<"$out" || { fail "$name" "status 缺「未运行」"; return; }
  pass "$name"
}

case6_port_guard() {
  local name="6 端口防护" out rc
  # 6a 占用者响应 HTTP（200/404 皆可）：guard 判 curl != 000 即拦截
  "$PY" -m http.server 8000 --bind 127.0.0.1 >/dev/null 2>&1 &
  HTTP_PID=$!
  sleep 1
  out="$(bash "$DEV_UP" start 2>&1)"; rc=$?
  kill "$HTTP_PID" 2>/dev/null; wait "$HTTP_PID" 2>/dev/null; HTTP_PID=""
  if [ "$rc" = 0 ]; then fail "$name" "HTTP 占用时 start 未拒绝（exit 0）"; return; fi
  grep -q "端口被非本脚本进程占用" <<<"$out" \
    || { fail "$name" "HTTP 占用输出缺「端口被非本脚本进程占用」"; return; }
  # 6b 纯 TCP 占坑（accept 后立即 close，不回数据 → curl 得 000）：
  # guard 的 ss LISTEN 探测应快拒，不再走健康检查超时
  "$PY" - <<'EOF' &
import socket
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", 8000))
s.listen(5)
while True:
    c, _ = s.accept()
    c.close()
EOF
  DUMMY_PID=$!
  sleep 1
  out="$(bash "$DEV_UP" start 2>&1)"; rc=$?
  kill "$DUMMY_PID" 2>/dev/null; wait "$DUMMY_PID" 2>/dev/null; DUMMY_PID=""
  if [ "$rc" = 0 ]; then fail "$name" "纯 TCP 占用时 start 未拒绝（exit 0）"; return; fi
  grep -q "端口被非本脚本进程占用" <<<"$out" \
    || { fail "$name" "纯 TCP 占用输出缺「端口被非本脚本进程占用」"; return; }
  if port_listening 5173; then fail "$name" "拒绝后前端 5173 残留"; return; fi
  pass "$name"
}

case7_rollback() {
  local name="7 失败回滚" out rc
  # 前端端口取非法值（>65535）：guard 放行（无监听），vite 启动即崩，
  # wait_http 夭折快检发现进程已退出 → 回滚已拉起的 API。
  # 此用例同时验证：健康组件在同伴失败时也被回收（8000 无残留）。
  out="$(FRONTEND_PORT=99999 bash "$DEV_UP" start 2>&1)"; rc=$?
  if [ "$rc" = 0 ]; then fail "$name" "start 未失败（exit 0）"; return; fi
  grep -q "进程已退出" <<<"$out" || { fail "$name" "输出缺「进程已退出」（夭折快检未生效）"; return; }
  grep -q "回滚" <<<"$out" || { fail "$name" "输出缺「回滚」"; return; }
  if port_listening 8000; then fail "$name" "回滚后 API 8000 残留"; return; fi
  if [ -f "$RUN_DIR/backend.pid" ] && kill -0 "$(cat "$RUN_DIR/backend.pid")" 2>/dev/null; then
    fail "$name" "回滚后 API pid 存活"; return
  fi
  pass "$name"
}

case8_help() {
  local name="8 help 与 --help" out rc
  out="$(bash "$DEV_UP" help 2>&1)"; rc=$?
  if [ "$rc" != 0 ]; then fail "$name" "help exit=$rc"; return; fi
  grep -q "用法" <<<"$out" || { fail "$name" "help 缺「用法」"; return; }
  grep -q "logs" <<<"$out" || { fail "$name" "help 缺子命令列表"; return; }
  grep -q "open" <<<"$out" || { fail "$name" "help 缺 open 子命令"; return; }
  out="$(bash "$DEV_UP" --help 2>&1)"; rc=$?
  if [ "$rc" != 0 ]; then fail "$name" "--help exit=$rc"; return; fi
  grep -q "用法" <<<"$out" || { fail "$name" "--help 缺「用法」"; return; }
  pass "$name"
}

case9_logs_robust() {
  local name="9 logs 空/缺文件不报错" out rc
  # 把 data/logs 整个移开，模拟从未启动（无目录/无文件）；
  # LOGBAK 是全局的，中断时 cleanup trap 会代为还原
  LOGBAK="$ROOT/data/logs.test_bak.$$"
  rm -rf "$LOGBAK"
  [ -e "$LOG_DIR" ] && mv "$LOG_DIR" "$LOGBAK"
  out="$(timeout 2 bash "$DEV_UP" logs 2>&1)"; rc=$?
  rm -rf "$LOG_DIR"
  [ -e "$LOGBAK" ] && mv "$LOGBAK" "$LOG_DIR"
  LOGBAK=""
  # tail -F 会一直挂着等新数据 → 被 timeout 杀掉得 124；
  # 若缺文件直接报错退出则是 1（tail -f）或虽 124 但 stderr 带 cannot open
  if [ "$rc" != 124 ]; then fail "$name" "exit=$rc（期望 124=被 timeout 终止）"; return; fi
  if grep -qi "no such file\|cannot open" <<<"$out"; then
    fail "$name" "输出含缺文件报错"; return
  fi
  pass "$name"
}

case10_unknown() {
  local name="10 未知子命令提示" out rc
  out="$(bash "$DEV_UP" foo 2>&1)"; rc=$?
  if [ "$rc" = 0 ]; then fail "$name" "未知子命令 exit 0"; return; fi
  grep -q "未知子命令" <<<"$out" || { fail "$name" "输出缺「未知子命令」"; return; }
  grep -q "用法" <<<"$out" || { fail "$name" "输出缺「用法」"; return; }
  grep -q "start" <<<"$out" || { fail "$name" "输出缺子命令列表"; return; }
  pass "$name"
}

case11_open() {
  local name="11 open 子命令" out rc
  # DEV_UP_OPEN_CMD=echo：只断言要打开的 URL，不真开浏览器
  out="$(DEV_UP_OPEN_CMD="echo" bash "$DEV_UP" open 2>&1)"; rc=$?
  if [ "$rc" != 0 ]; then fail "$name" "open exit=$rc"; return; fi
  grep -q "http://127.0.0.1:5173/" <<<"$out" \
    || { fail "$name" "open 默认目标非前端 URL"; return; }
  out="$(DEV_UP_OPEN_CMD="echo" bash "$DEV_UP" open api 2>&1)"; rc=$?
  if [ "$rc" != 0 ]; then fail "$name" "open api exit=$rc"; return; fi
  grep -q "http://127.0.0.1:8000/docs" <<<"$out" \
    || { fail "$name" "open api 非 /docs URL"; return; }
  out="$(DEV_UP_OPEN_CMD="echo" bash "$DEV_UP" open foo 2>&1)"; rc=$?
  if [ "$rc" = 0 ]; then fail "$name" "open foo exit 0"; return; fi
  grep -q "未知 open 目标" <<<"$out" || { fail "$name" "输出缺「未知 open 目标」"; return; }
  pass "$name"
}

case12_custom_ports() {
  local name="12 端口可配置" out rc
  out="$(API_PORT=8100 FRONTEND_PORT=5273 bash "$DEV_UP" start 2>&1)"; rc=$?
  if [ "$rc" != 0 ]; then fail "$name" "自定义端口 start exit=$rc"; return; fi
  grep -q "启动完成" <<<"$out" || { fail "$name" "输出缺「启动完成」"; return; }
  grep -q ":8100" <<<"$out" || { fail "$name" "输出未反映自定义 API 端口"; return; }
  [ "$(http_code http://127.0.0.1:8100/api/projects)" = 200 ] \
    || { fail "$name" "API :8100 非 200"; return; }
  [ "$(http_code http://127.0.0.1:5273/)" = 200 ] \
    || { fail "$name" "前端 :5273 非 200"; return; }
  # vite /api 代理跟随 API_PORT —— 端口可配置的关键断言
  [ "$(http_code http://127.0.0.1:5273/api/projects)" = 200 ] \
    || { fail "$name" ":5273 代理 /api 非 200（代理未跟随 API_PORT）"; return; }
  if port_listening 8000 || port_listening 5173; then
    fail "$name" "自定义端口启动后默认端口 8000/5173 仍被监听"; return
  fi
  bash "$DEV_UP" stop >/dev/null 2>&1
  if port_listening 8100 || port_listening 5273; then
    fail "$name" "stop 后 8100/5273 仍有监听"; return
  fi
  pass "$name"
}

case13_stale_pidfile() {
  local name="13 stale pid 复用不误杀" out rc
  # 用无关进程（sleep）占住 pid 号并伪造 backend.pid：
  # stop 须识别 cmdline 不含项目路径 → 跳过不杀、清理 pid 文件
  sleep 300 &
  DUMMY_PID=$!
  mkdir -p "$RUN_DIR"
  echo "$DUMMY_PID" > "$RUN_DIR/backend.pid"
  out="$(bash "$DEV_UP" stop 2>&1)"; rc=$?
  if [ "$rc" != 0 ]; then fail "$name" "stop exit=$rc"; return; fi
  if ! kill -0 "$DUMMY_PID" 2>/dev/null; then
    fail "$name" "无关进程被误杀"; DUMMY_PID=""; return
  fi
  kill "$DUMMY_PID" 2>/dev/null; wait "$DUMMY_PID" 2>/dev/null; DUMMY_PID=""
  if [ -f "$RUN_DIR/backend.pid" ]; then
    fail "$name" "stale pid 文件未清理"; return
  fi
  grep -q "复用" <<<"$out" || { fail "$name" "输出缺「复用」提示"; return; }
  pass "$name"
}

# ---- 主流程 -----------------------------------------------------------------

precheck
echo "== dev_up.sh 冒烟测试（结束自动 stop 复原环境）=="
case1_start
case2_idempotent
case3_status
case4_restart
case5_stop
case6_port_guard
case7_rollback
case8_help
case9_logs_robust
case10_unknown
case11_open
case12_custom_ports
case13_stale_pidfile

echo
echo "通过 $PASS/$((PASS + FAIL))"
[ "$FAIL" = 0 ] || exit 1

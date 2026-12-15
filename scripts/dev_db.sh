#!/usr/bin/env bash
# 便携版 PostgreSQL 生命周期管理（D-05：用户空间，不需 root）
# 用法: scripts/dev_db.sh {start|stop|status|restart|psql}
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PGROOT="$ROOT/tools/pg-root"
PGBIN="$PGROOT/usr/lib/postgresql/18/bin"
PGDATA="$ROOT/data/db"
PORT="${PGPORT:-5432}"
PGUSER="${PGUSER:-${USER:-dengyu}}"

export LD_LIBRARY_PATH="$PGROOT/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

case "${1:-status}" in
  start)
    if "$PGBIN/pg_ctl" -D "$PGDATA" status >/dev/null 2>&1; then
      echo "PostgreSQL 已在运行（port $PORT）"
    else
      "$PGBIN/pg_ctl" -D "$PGDATA" -l "$PGDATA/server.log" -o "-p $PORT" start
    fi
    ;;
  stop)
    "$PGBIN/pg_ctl" -D "$PGDATA" stop
    ;;
  restart)
    "$PGBIN/pg_ctl" -D "$PGDATA" -o "-p $PORT" restart
    ;;
  status)
    "$PGBIN/pg_ctl" -D "$PGDATA" status
    ;;
  psql)
    exec "$PGBIN/psql" -h "$PGDATA" -p "$PORT" -U "$PGUSER" -d "${2:-cinematic_intelligence}"
    ;;
  *)
    echo "用法: $0 {start|stop|restart|status|psql [dbname]}" >&2
    exit 1
    ;;
esac

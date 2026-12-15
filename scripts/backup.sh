#!/usr/bin/env bash
# 备份（docs/BACKUP.md）：pg_dumpall + data 产物归档。用法: scripts/backup.sh [out_dir]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/backups}"
TS="$(date +%Y%m%d-%H%M%S)"
PGROOT="$ROOT/tools/pg-root"
PSQL="$PGROOT/usr/lib/postgresql/18/bin/pg_dumpall"
PORT="${PGPORT:-5432}"
PGUSER="${PGUSER:-${USER:-dengyu}}"
export LD_LIBRARY_PATH="$PGROOT/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

mkdir -p "$OUT"

echo "[1/2] pg_dumpall → $OUT/db_$TS.sql.gz"
"$PSQL" -h "$ROOT/data/db" -p "$PORT" -U "$PGUSER" | gzip > "$OUT/db_$TS.sql.gz"

echo "[2/2] 归档 data/frames + data/model_outputs"
tar czf "$OUT/data_artifacts_$TS.tar.gz" \
  -C "$ROOT" \
  --ignore-failed-read \
  data/frames data/model_outputs 2>/dev/null || \
tar czf "$OUT/data_artifacts_$TS.tar.gz" -C "$ROOT" data/frames

echo "完成（.env 不入包，单独保管）:"
ls -lh "$OUT"/*"$TS"*

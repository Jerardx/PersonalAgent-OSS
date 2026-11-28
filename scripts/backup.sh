#!/usr/bin/env bash
# Back up the SQLite databases (config, memory, scheduler) safely (online
# .backup handles WAL). Keeps the last 14 daily backups. Schedule via cron or
# the admin if you want it automatic.
set -euo pipefail
cd "$(dirname "$0")/.."

STAMP="$(date +%Y%m%d-%H%M%S)"
DEST="shared/backups/$STAMP"
mkdir -p "$DEST"
chmod 700 shared/backups "$DEST" 2>/dev/null || true

for db in config memory scheduler; do
  src="shared/$db.db"
  [ -f "$src" ] || continue
  if command -v sqlite3 >/dev/null 2>&1; then
    sqlite3 "$src" ".backup '$DEST/$db.db'"
  else
    cp "$src" "$DEST/$db.db"   # fallback (may miss un-checkpointed WAL)
  fi
  chmod 600 "$DEST/$db.db" 2>/dev/null || true
done

echo "[*] backed up to $DEST"

# Prune: keep the newest 14 backup dirs.
ls -1dt shared/backups/*/ 2>/dev/null | tail -n +15 | xargs -I{} rm -rf "{}" 2>/dev/null || true

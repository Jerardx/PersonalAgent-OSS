#!/usr/bin/env bash
# PersonalAgent — start the admin/orchestrator (FastAPI on 127.0.0.1:8765).
# It owns the scheduler (M6) and supervises agent tmux sessions, so it should be
# always-on (run via the launchd plist, or leave this running in a terminal).
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
  echo "[!] .venv missing. Run ./scripts/setup.sh first."
  exit 1
fi

export PA_HOST="${PA_HOST:-127.0.0.1}"
export PA_PORT="${PA_PORT:-8765}"

# Fail fast if the port is already bound (e.g. another instance is running), so
# the cause is logged once instead of launchd crash-looping uvicorn on the error.
if command -v lsof >/dev/null 2>&1 && lsof -nP -iTCP:"$PA_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "[!] Port $PA_PORT already in use — is the orchestrator already running? Aborting."
  exit 1
fi

echo "=== PersonalAgent admin → http://$PA_HOST:$PA_PORT ==="
exec .venv/bin/python -m orchestrator

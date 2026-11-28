#!/usr/bin/env bash
# PersonalAgent — INSTANT start of the admin web UI + orchestrator (no delay).
# Use this for a manual, immediate start. The auto-start Login Item uses
# launch-admin.command instead, which waits 20s first.
#
# This ONE process serves the dashboard at http://127.0.0.1:8765, the JSON API,
# the scheduler, and bot supervision. It runs in the FOREGROUND: keep this
# window open. Press Ctrl-C (or just close the window) to stop it.
#
# The Telegram bots run as their own tmux sessions and keep answering even when
# this is stopped — stopping this only pauses the dashboard + scheduling.
set -euo pipefail
cd "$(dirname "$0")"

pause() { read -n 1 -s -r -p "Press any key to close this window…"; echo; }

if [ ! -x ".venv/bin/python" ]; then
  echo "[!] .venv is missing — run ./scripts/setup.sh first."
  pause; exit 1
fi

export PA_HOST="${PA_HOST:-127.0.0.1}"
export PA_PORT="${PA_PORT:-8765}"
URL="http://$PA_HOST:$PA_PORT"

# Already running? Don't double-start (that would crash on the bound port) —
# just open the dashboard and exit. Check it's really OUR admin answering: a
# stray server on the same port (e.g. a leftover `python -m http.server 8765`)
# used to pass a bare "port is listening" check and the admin never started.
if curl -s --max-time 2 "$URL/api/health" 2>/dev/null | grep -q '"personalagent-admin"'; then
  echo "[*] Admin is already running — opening $URL"
  open "$URL" 2>/dev/null || true
  pause; exit 0
fi
if command -v lsof >/dev/null 2>&1 && lsof -nP -iTCP:"$PA_PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "[!] Port $PA_PORT is held by another program (not the PersonalAgent admin):"
  lsof -nP -iTCP:"$PA_PORT" -sTCP:LISTEN | tail -n +2 | awk '{print "    pid " $2 ": " $1}'
  echo "    Trying to start anyway (works if it listens on a different address)…"
fi

echo "=== PersonalAgent admin → $URL ==="
echo "    Keep this window open. Ctrl-C (or close it) to stop."
echo

# Open the dashboard in the browser once the server is listening.
( for _ in $(seq 1 40); do
    curl -s --max-time 1 "$URL/api/health" >/dev/null 2>&1 && { open "$URL" 2>/dev/null || true; break; }
    sleep 0.5
  done ) &

exec .venv/bin/python -m orchestrator

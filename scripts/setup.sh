#!/usr/bin/env bash
# PersonalAgent — one-time host setup for macOS.
# Idempotent: safe to re-run. Run from the repo root: ./scripts/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

echo "=== PersonalAgent setup ($ROOT) ==="

# --- 1. External tools (Homebrew) ---
need_brew=()
command -v tmux   >/dev/null 2>&1 || need_brew+=(tmux)
command -v yt-dlp >/dev/null 2>&1 || need_brew+=(yt-dlp)
command -v ffmpeg >/dev/null 2>&1 || need_brew+=(ffmpeg)
if [ "${#need_brew[@]}" -gt 0 ]; then
  echo "[*] Installing via brew: ${need_brew[*]}"
  brew install "${need_brew[@]}"
else
  echo "[*] tmux / yt-dlp / ffmpeg already present."
fi

# --- 2. Python venv (uv, 3.12) ---
if [ ! -x ".venv/bin/python" ]; then
  echo "[*] Creating .venv (python 3.12)..."
  uv venv --python 3.12
fi
echo "[*] Installing orchestrator deps..."
uv pip install -e .

# --- 3. Shared dirs + permissions ---
mkdir -p shared/sessions
chmod 700 shared shared/sessions 2>/dev/null || true
if [ ! -f .env ]; then
  cp .env.example .env
  chmod 600 .env
  echo "[*] Wrote .env from .env.example (edit it, chmod 600)."
fi

# --- 4. Admin web UI (React) ---
if command -v npm >/dev/null 2>&1; then
  echo "[*] Building admin UI..."
  ( cd web && npm install --silent && npm run build )
else
  echo "[!] npm not found — skipping web build. The admin API works without it;"
  echo "    install Node and run 'cd web && npm install && npm run build' to get the UI."
fi

# --- 5. Telegram channel plugin (local marketplace "personalagent") ---
if ! command -v bun >/dev/null 2>&1; then
  echo "[!] bun not found — the Telegram plugin needs it: brew install oven-sh/bun/bun"
fi
if command -v claude >/dev/null 2>&1; then
  if ! claude plugin marketplace list 2>/dev/null | grep -q "personalagent"; then
    echo "[*] Registering the local plugin marketplace ($ROOT/plugin)..."
    claude plugin marketplace add "$ROOT/plugin"
  fi
  echo "[*] Installing telegram@personalagent..."
  claude plugin install telegram@personalagent >/dev/null 2>&1 \
    || echo "    (already installed, or install it manually: claude plugin install telegram@personalagent)"
else
  echo "[!] claude (Claude Code) not found — install it, log in, then re-run this script."
fi

# --- 6. Git pre-commit hook (block committing secrets) ---
if [ -d .git ]; then
  cp scripts/git-hooks/pre-commit .git/hooks/pre-commit
  chmod +x .git/hooks/pre-commit
  echo "[*] Installed git pre-commit secret guard."
fi

# --- 7. Preflight ---
echo "[*] Running preflight..."
.venv/bin/python -m orchestrator.preflight

echo "=== setup complete ==="
echo "Next: ./set-admin-password.command, then ./launch-admin-instant.command → http://127.0.0.1:8765"

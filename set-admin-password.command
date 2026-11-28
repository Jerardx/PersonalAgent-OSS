#!/usr/bin/env bash
# Double-click to set / reset the PersonalAgent admin-panel password.
# Forgot it? Just run this again — it overwrites the old one. Stored only as a
# scrypt hash in config.db; nothing is kept in plaintext.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
  echo "[!] .venv missing — run ./scripts/setup.sh first."
  read -n 1 -s -r -p "Press any key to close…"; echo; exit 1
fi

.venv/bin/python -m orchestrator.adminpw
echo
read -n 1 -s -r -p "Done. Press any key to close…"; echo

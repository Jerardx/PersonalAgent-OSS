#!/usr/bin/env bash
# PersonalAgent — AUTO-START launcher (this is the one in Login Items).
# Waits 20s for the Mac to settle after login, then hands off to
# launch-admin-instant.command. For an immediate manual start, run
# launch-admin-instant.command directly.
set -euo pipefail
cd "$(dirname "$0")"

echo "=== PersonalAgent admin — auto-start ==="
echo "Giving the system 20s to settle before starting the admin…"
echo "(For an instant start: close this and run launch-admin-instant.command)"
for i in $(seq 20 -1 1); do printf "\r  starting in %2ds…  " "$i"; sleep 1; done
printf "\r                          \n"

exec ./launch-admin-instant.command

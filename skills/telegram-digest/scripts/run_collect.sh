#!/usr/bin/env bash
# Thin wrapper: runs the t.me/s collector with this skill's paths baked in.
# Pass extra flags through, e.g.:  run_collect.sh --mark-seen   (real run)
#                                  run_collect.sh                (preview, won't touch seen.json)
set -euo pipefail
SKILL="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec python3 "$SKILL/scripts/telegram_ai_digest_collect.py" \
  --config "$SKILL/channels.json" \
  --output "$SKILL/outputs/latest_posts.json" \
  --state  "$SKILL/state/seen.json" \
  --log    "$SKILL/logs/collect.log" \
  --window-hours 36 \
  --max-posts-per-channel 8 \
  "$@"

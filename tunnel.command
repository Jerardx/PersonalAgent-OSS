#!/usr/bin/env bash
# Start the public OAuth tunnel (ngrok) so users can self-connect their Google/WHOOP
# accounts from Telegram. The public callback is /oauth/{google,whoop}/callback on the
# orchestrator (127.0.0.1:8765). Double-click to run; Ctrl-C to stop.
#
# One-time: create a free ngrok account, grab your 1 free STATIC domain, run
# `ngrok config add-authtoken <token>`, then in the admin (Settings → WHOOP / the
# Google card) set the OAuth redirect base to https://<your-static-domain> and Save.
# This script reads that domain back and pins the tunnel to it (stable URL).
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v ngrok >/dev/null 2>&1; then
  echo "✖ ngrok not found. Install it: brew install ngrok  (then: ngrok config add-authtoken <token>)"
  exit 1
fi

DOMAIN="$(.venv/bin/python - <<'PY'
from urllib.parse import urlparse
try:
    from orchestrator import config_db
except Exception:
    raise SystemExit(0)
for k in ("whoop_oauth_redirect_base", "google_oauth_redirect_base"):
    v = config_db.get_setting(k, "")
    if v and not (v.startswith("http://127.") or v.startswith("http://localhost")):
        h = urlparse(v).hostname or ""
        if h:
            print(h)
            break
PY
)"

if [ -z "$DOMAIN" ]; then
  echo "✖ No public redirect base set."
  echo "  In the admin → Settings → WHOOP (or the Google card), set the OAuth redirect base"
  echo "  to your ngrok static domain URL (e.g. https://your-name.ngrok-free.app), Save, then re-run."
  exit 1
fi

echo "→ Tunnel: https://$DOMAIN  →  127.0.0.1:8765"
echo "  Register these redirect URIs in the WHOOP / Google OAuth apps:"
echo "    https://$DOMAIN/oauth/whoop/callback"
echo "    https://$DOMAIN/oauth/google/callback"
echo
exec ngrok http "--url=https://$DOMAIN" 8765

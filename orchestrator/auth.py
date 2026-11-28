"""Admin auth: password hash + signed session tokens + the agent API token.

The scrypt password hash, the session-signing secret, and the agent API token all
live in config.db settings (0600, git-ignored). No plaintext password is stored.
Sessions are stateless HMAC-signed tokens with an expiry; "remember me" only makes
them last longer. Recover a forgotten password with `python -m orchestrator.adminpw`.

Two credentials guard the API (enforced by the middleware in app.py):
- the admin session token (issued on password login) → the whole admin API;
- the agent API token (read from config.db by each agent's MCP) → only the
  agent-callable endpoints (/api/tasks, /api/schedules, restart-self).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from . import config_db

REMEMBER_TTL = 30 * 24 * 3600   # "remember me" → 30 days
SESSION_TTL = 24 * 3600         # plain login → 1 day (client also clears on tab close)
_SCRYPT = dict(n=16384, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)


def _ensure_secret(key: str) -> str:
    v = config_db.get_setting(key, "")
    if not v:
        v = secrets.token_urlsafe(32)
        config_db.set_setting(key, v)
    return v


def ensure_secrets() -> None:
    """Generate the session-signing secret + agent API token if missing (startup)."""
    _ensure_secret("admin_session_secret")
    _ensure_secret("agent_api_token")
    config_db.ensure_agent_tokens()  # backfill per-agent tokens


# ---- password --------------------------------------------------------------

def password_set() -> bool:
    return bool(config_db.get_setting("admin_password_hash", ""))


def set_password(pw: str) -> None:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, **_SCRYPT)
    config_db.set_setting("admin_password_hash", f"scrypt${salt.hex()}${dk.hex()}")
    # Rotate the session secret so changing the password kills old sessions.
    config_db.set_setting("admin_session_secret", secrets.token_urlsafe(32))


def clear_password() -> None:
    config_db.set_setting("admin_password_hash", "")


def verify_password(pw: str) -> bool:
    stored = config_db.get_setting("admin_password_hash", "")
    if stored.count("$") != 2:
        return False
    _, salt_hex, hash_hex = stored.split("$")
    try:
        dk = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    except Exception:
        return False
    return hmac.compare_digest(dk.hex(), hash_hex)


# ---- session tokens (stateless, HMAC-signed) -------------------------------

def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _sign(payload: str) -> str:
    secret = _ensure_secret("admin_session_secret").encode()
    return _b64(hmac.new(secret, payload.encode(), hashlib.sha256).digest())


def issue_session(remember: bool) -> tuple[str, int]:
    exp = int(time.time()) + (REMEMBER_TTL if remember else SESSION_TTL)
    payload = _b64(json.dumps({"exp": exp}).encode())
    return f"{payload}.{_sign(payload)}", exp


def verify_session(token: str) -> bool:
    if not token or "." not in token:
        return False
    payload, sig = token.rsplit(".", 1)
    if not hmac.compare_digest(sig, _sign(payload)):
        return False
    try:
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except Exception:
        return False
    return int(data.get("exp", 0)) > time.time()


# ---- agent token -----------------------------------------------------------

def agent_token() -> str:
    return _ensure_secret("agent_api_token")


def verify_agent_token(token: str) -> bool:
    """The shared (legacy/operator) agent token — grants the agent-callable API
    with NO per-agent binding. Per-agent tokens (agent_for_token) are preferred."""
    expected = config_db.get_setting("agent_api_token", "")
    return bool(expected) and bool(token) and hmac.compare_digest(token, expected)


def agent_for_token(token: str) -> str | None:
    """If `token` is some agent's per-agent token, return that agent's name. The
    middleware uses this to bind a request to the agent it claims to act as, so a
    bug (or a compromised bot) can't schedule/inject/delegate as another agent
    just by putting a different name in the request body."""
    return config_db.get_agent_by_token(token) if token else None

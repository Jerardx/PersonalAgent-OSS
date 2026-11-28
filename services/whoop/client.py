"""WHOOP OAuth + token client (official developer API v2), read-only.

Shared by the orchestrator (admin OAuth dance + account management) and the
per-agent CLI (services/whoop/cli.py). Plain OAuth 2.0 authorization-code flow
over httpx — no vendor SDK.

Design / security (mirrors services/google/client.py):
- The redirect lands on the orchestrator's own /oauth/whoop/callback. For the
  admin flow that's a loopback (http://127.0.0.1:8765), behind the host guard.
- WHOOP rotates refresh tokens: every refresh returns a NEW refresh token, so we
  always persist the freshest one or the account silently dies.
- The token JSON (access + refresh + client id/secret) lives in
  shared/whoop/<account_id>.token.json (0600, git-ignored). It is a SECRET:
  never logged, never returned by the CLI.
- Read-only: only GET endpoints are wrapped. No write scopes are requested.

NOTE on isolation: the per-agent gate (agents.whoop_access) is a SOFT control —
a bypassPermissions bot with shell access can read the token file directly. Real
isolation needs an OS-level boundary. Same caveat as memory_scope/userbot_access.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
SHARED_DIR = Path(os.environ.get("PA_SHARED_DIR") or REPO_ROOT / "shared")
WHOOP_DIR = SHARED_DIR / "whoop"
CONFIG_DB = SHARED_DIR / "config.db"

API_BASE = "https://api.prod.whoop.com/developer"
AUTH_URI = "https://api.prod.whoop.com/oauth/oauth2/auth"
TOKEN_URI = "https://api.prod.whoop.com/oauth/oauth2/token"
DEFAULT_REDIRECT_BASE = "http://127.0.0.1:8765"
CALLBACK_PATH = "/oauth/whoop/callback"

# Read-only scopes + offline (required to receive a refresh token at all).
SCOPES = [
    "read:recovery",
    "read:sleep",
    "read:workout",
    "read:cycles",
    "read:profile",
    "read:body_measurement",
    "offline",
]


# ---- config.db reads (read-only, no lock contention) -----------------------

def _get_setting(key: str, default: str = "") -> str:
    try:
        c = sqlite3.connect(f"file:{CONFIG_DB}?mode=ro", uri=True)
        r = c.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        c.close()
        return r[0] if r and r[0] else default
    except sqlite3.Error:
        return default


def _client_id() -> str:
    return _get_setting("whoop_oauth_client_id")


def _client_secret() -> str:
    return _get_setting("whoop_oauth_client_secret")


def configured() -> bool:
    return bool(_client_id() and _client_secret())


def redirect_base() -> str:
    return (_get_setting("whoop_oauth_redirect_base") or DEFAULT_REDIRECT_BASE).rstrip("/")


def redirect_uri() -> str:
    return redirect_base() + CALLBACK_PATH


def scope_str() -> str:
    return " ".join(SCOPES)


# ---- token files -----------------------------------------------------------

def _safe_id(account_id: str) -> str:
    return "".join(ch for ch in account_id if ch.isalnum() or ch in "-_") or "unknown"


def token_path(account_id: str) -> Path:
    return WHOOP_DIR / f"{_safe_id(account_id)}.token.json"


def _ensure_dir() -> None:
    WHOOP_DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(WHOOP_DIR, 0o700)
    except OSError:
        pass


def _store_token(account_id: str, tok: dict[str, Any]) -> None:
    """Persist the token bundle (with client creds for self-refresh). Atomic + 0600."""
    _ensure_dir()
    p = token_path(account_id)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(tok))
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)
    os.chmod(p, 0o600)


def _read_token(account_id: str) -> Optional[dict[str, Any]]:
    try:
        return json.loads(token_path(account_id).read_text())
    except (OSError, ValueError):
        return None


def _bundle(token_resp: dict[str, Any]) -> dict[str, Any]:
    """Normalize a WHOOP token response into our stored bundle. expires_at is an
    absolute epoch (the response gives relative expires_in)."""
    return {
        "access_token": token_resp.get("access_token", ""),
        "refresh_token": token_resp.get("refresh_token", ""),
        "expires_at": int(time.time()) + int(token_resp.get("expires_in", 3600)) - 60,
        "scope": token_resp.get("scope", scope_str()),
        "token_type": token_resp.get("token_type", "bearer"),
        "client_id": _client_id(),
        "client_secret": _client_secret(),
    }


# ---- orchestrator side: the auth-code dance --------------------------------

class ReconnectNeeded(Exception):
    """Raised when a token can't be refreshed (revoked / refresh expired)."""


def authorize_url(state: str) -> str:
    from urllib.parse import urlencode
    q = {
        "response_type": "code",
        "client_id": _client_id(),
        "redirect_uri": redirect_uri(),
        "scope": scope_str(),
        "state": state,
    }
    return f"{AUTH_URI}?{urlencode(q)}"


def exchange_code(code: str) -> dict[str, Any]:
    """Exchange an auth code for tokens, fetch the profile for identity, store the
    bundle, and return account metadata."""
    if not configured():
        raise RuntimeError("WHOOP OAuth client not configured (set client id/secret in admin Settings)")
    r = httpx.post(TOKEN_URI, data={
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri(),
        "client_id": _client_id(),
        "client_secret": _client_secret(),
    }, headers={"content-type": "application/x-www-form-urlencoded"}, timeout=20)
    r.raise_for_status()
    bundle = _bundle(r.json())
    if not bundle["refresh_token"]:
        raise RuntimeError("WHOOP did not return a refresh token — ensure the 'offline' scope is granted")
    # Resolve identity from the basic profile.
    prof = httpx.get(f"{API_BASE}/v2/user/profile/basic",
                     headers={"Authorization": f"Bearer {bundle['access_token']}"}, timeout=20)
    prof.raise_for_status()
    p = prof.json()
    account_id = str(p.get("user_id") or "")
    if not account_id:
        raise RuntimeError("could not resolve the WHOOP user id from the profile")
    name = " ".join(x for x in (p.get("first_name"), p.get("last_name")) if x).strip()
    _store_token(account_id, bundle)
    return {
        "account_id": account_id,
        "email": p.get("email", ""),
        "display_name": name,
        "scopes": bundle["scope"],
    }


def disconnect(account_id: str) -> None:
    """Delete the local token file (WHOOP has no documented public revoke endpoint)."""
    try:
        token_path(account_id).unlink()
    except OSError:
        pass


# ---- runtime: valid access token + API GET ---------------------------------

def _refresh(account_id: str, bundle: dict[str, Any]) -> dict[str, Any]:
    cid = bundle.get("client_id") or _client_id()
    sec = bundle.get("client_secret") or _client_secret()
    try:
        r = httpx.post(TOKEN_URI, data={
            "grant_type": "refresh_token",
            "refresh_token": bundle["refresh_token"],
            "client_id": cid,
            "client_secret": sec,
            "scope": "offline",
        }, headers={"content-type": "application/x-www-form-urlencoded"}, timeout=20)
    except httpx.HTTPError as e:
        raise ReconnectNeeded(f"token refresh failed ({e}) — needs reconnect")
    if r.status_code >= 400:
        mark_unauthorized(account_id)
        raise ReconnectNeeded(f"token refresh rejected ({r.status_code}) — reconnect WHOOP in the admin")
    new = _bundle(r.json())
    # WHOOP rotates refresh tokens; keep the new one (fall back to the old if absent).
    if not new["refresh_token"]:
        new["refresh_token"] = bundle["refresh_token"]
    _store_token(account_id, new)
    return new


def _access_token(account_id: str) -> str:
    bundle = _read_token(account_id)
    if not bundle or not bundle.get("refresh_token"):
        raise ReconnectNeeded(f"no stored WHOOP token for {account_id} — needs (re)connect")
    if int(bundle.get("expires_at", 0)) <= int(time.time()):
        bundle = _refresh(account_id, bundle)
    return bundle["access_token"]


def api_get(account_id: str, path: str, params: Optional[dict[str, Any]] = None) -> Any:
    """GET a WHOOP v2 endpoint (path relative to /developer, e.g. 'v2/recovery').
    Auto-refreshes once on 401. Returns parsed JSON."""
    url = f"{API_BASE}/{path.lstrip('/')}"
    tok = _access_token(account_id)
    r = httpx.get(url, headers={"Authorization": f"Bearer {tok}"}, params=params or {}, timeout=30)
    if r.status_code == 401:  # token died early — force one refresh + retry
        bundle = _read_token(account_id) or {}
        if bundle.get("refresh_token"):
            tok = _refresh(account_id, bundle)["access_token"]
            r = httpx.get(url, headers={"Authorization": f"Bearer {tok}"}, params=params or {}, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"WHOOP API {path} → {r.status_code}: {r.text[:200]}")
    return r.json()


# ---- per-agent gate + account registry (read live from config.db) ----------

def list_accounts() -> list[dict[str, Any]]:
    try:
        c = sqlite3.connect(f"file:{CONFIG_DB}?mode=ro", uri=True)
        c.row_factory = sqlite3.Row
        rows = c.execute("SELECT * FROM whoop_accounts ORDER BY created_at").fetchall()
        c.close()
        return [dict(r) for r in rows]
    except sqlite3.Error:
        return []


def _assigned_ids(agent_id: str) -> list[str]:
    try:
        c = sqlite3.connect(f"file:{CONFIG_DB}?mode=ro", uri=True)
        a = c.execute("SELECT whoop_accounts FROM agents WHERE name = ?", (agent_id,)).fetchone()
        c.close()
    except sqlite3.Error:
        return []
    return [x.strip() for x in ((a[0] if a else "") or "").split(",") if x.strip()]


def agent_account(agent_id: str) -> str:
    """The WHOOP account this agent reads: the first account assigned to it that is
    still authorized. '' if none (gate denied)."""
    if not agent_id:
        return ""
    assigned = set(_assigned_ids(agent_id))
    for a in list_accounts():
        if a["account_id"] in assigned and a.get("authorized"):
            return a["account_id"]
    return ""


def agent_allowed(agent_id: str) -> bool:
    """May this agent read WHOOP? True iff it has an assigned, authorized account."""
    return bool(agent_account(agent_id))


def mark_unauthorized(account_id: str) -> None:
    try:
        c = sqlite3.connect(CONFIG_DB)
        c.execute("PRAGMA busy_timeout=5000")
        c.execute("UPDATE whoop_accounts SET authorized = 0, updated_at = ? WHERE account_id = ?",
                  (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), account_id))
        c.commit()
        c.close()
    except sqlite3.Error:
        pass

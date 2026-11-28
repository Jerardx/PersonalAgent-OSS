"""Google OAuth + token client (Gmail + Calendar), multi-account.

Shared by the orchestrator (admin OAuth dance, account management) and the
per-agent MCP (runtime tools + standalone token refresh).

Design / security:
- OAuth is the standard installed/web **authorization-code** flow (the device
  flow does NOT grant Gmail/Calendar scopes). The redirect lands on the
  orchestrator's own /oauth/google/callback. For the admin flow that's a loopback
  (http://127.0.0.1:8765); a future agent-driven-from-Telegram flow points the
  same callback at a public tunnel host (then state-binding + hardening matter).
- Per-account refresh tokens are stored as authorized-user JSON in
  shared/google/<account_id>.token.json (0600, git-ignored). They are SECRETS:
  never logged, never returned through any MCP tool. account_id = the Google
  `sub` (stable id); the email is a human label.
- The token JSON embeds client_id/secret, so the MCP can refresh tokens on its
  own without re-reading settings.
- Tokens are read straight from config.db (settings + the per-agent
  google_accounts gate), mirroring services/userbot/client.py.

NOTE on isolation: the per-agent gate is a SOFT control over which accounts a
bot's TOOLS may use. It is NOT a hard boundary — a bypassPermissions bot with
shell access can read any token file directly. Real isolation needs an OS-level
boundary (separate user per agent). Same caveat as memory_scope / userbot_access.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

# requests-oauthlib raises if Google returns scopes in a different order / adds
# `openid` — relax that check (the token still came directly from Google's TLS
# endpoint). Must be set before google_auth_oauthlib imports oauthlib.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

REPO_ROOT = Path(__file__).resolve().parents[2]
SHARED_DIR = Path(os.environ.get("PA_SHARED_DIR") or REPO_ROOT / "shared")
GOOGLE_DIR = SHARED_DIR / "google"
CONFIG_DB = SHARED_DIR / "config.db"

AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"
REVOKE_URI = "https://oauth2.googleapis.com/revoke"
DEFAULT_REDIRECT_BASE = "http://127.0.0.1:8765"
CALLBACK_PATH = "/oauth/google/callback"

# Identity scopes (non-sensitive) — always requested so we can resolve the
# account's stable id + email regardless of which data preset is chosen.
_BASE = ["openid", "https://www.googleapis.com/auth/userinfo.email"]
SCOPE_PRESETS: dict[str, list[str]] = {
    # default: read + triage mail (modify) + send + labels/filters (settings.basic)
    # + manage calendar events. gmail.settings.basic is required for Gmail filters
    # (labels need only gmail.modify) — accounts connected before it was added must
    # reconnect to gain the filter tools.
    "full": _BASE + [
        "https://www.googleapis.com/auth/gmail.modify",
        "https://www.googleapis.com/auth/gmail.send",
        "https://www.googleapis.com/auth/gmail.settings.basic",
        "https://www.googleapis.com/auth/calendar.events",
    ],
    # read-only everything (gmail.readonly is a RESTRICTED scope)
    "readonly": _BASE + [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/calendar.readonly",
    ],
    # calendar only, no Gmail at all (smallest consent)
    "calendar_only": _BASE + [
        "https://www.googleapis.com/auth/calendar.events",
    ],
}
DEFAULT_PRESET = "full"


# ---- config.db reads (read-only, no lock contention) -----------------------

def _get_setting(key: str, default: str = "") -> str:
    try:
        c = sqlite3.connect(f"file:{CONFIG_DB}?mode=ro", uri=True)
        r = c.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        c.close()
        return r[0] if r and r[0] else default
    except sqlite3.Error:
        return default


def configured() -> bool:
    return bool(_get_setting("google_oauth_client_id") and _get_setting("google_oauth_client_secret"))


def redirect_base() -> str:
    return (_get_setting("google_oauth_redirect_base") or DEFAULT_REDIRECT_BASE).rstrip("/")


def redirect_uri() -> str:
    return redirect_base() + CALLBACK_PATH


def _client_config() -> dict:
    cid = _get_setting("google_oauth_client_id")
    sec = _get_setting("google_oauth_client_secret")
    if not (cid and sec):
        raise RuntimeError("Google OAuth client not configured (set client id/secret in admin Settings)")
    return {
        "web": {
            "client_id": cid,
            "client_secret": sec,
            "auth_uri": AUTH_URI,
            "token_uri": TOKEN_URI,
            "redirect_uris": [redirect_uri()],
        }
    }


def scopes_for(preset: Optional[str]) -> list[str]:
    return list(SCOPE_PRESETS.get(preset or DEFAULT_PRESET, SCOPE_PRESETS[DEFAULT_PRESET]))


# ---- token files -----------------------------------------------------------

def _safe_id(account_id: str) -> str:
    return "".join(ch for ch in account_id if ch.isalnum() or ch in "-_") or "unknown"


def token_path(account_id: str) -> Path:
    # A short hash of the RAW id makes the filename collision-free even when
    # _safe_id strips chars (e.g. on the rare email-fallback identity path) — two
    # distinct account_ids can never share a token file.
    h = hashlib.sha256(account_id.encode()).hexdigest()[:8]
    return GOOGLE_DIR / f"{_safe_id(account_id)}-{h}.token.json"


def _ensure_dir() -> None:
    GOOGLE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(GOOGLE_DIR, 0o700)
    except OSError:
        pass


def _store_creds(account_id: str, creds) -> None:
    _ensure_dir()
    p = token_path(account_id)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(creds.to_json())
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)
    os.chmod(p, 0o600)


def _b64url_json(seg: str) -> dict:
    pad = "=" * (-len(seg) % 4)
    return json.loads(base64.urlsafe_b64decode(seg + pad))


def _identity_from_creds(creds) -> tuple[str, str, str]:
    """(account_id=sub, email, display_name) from the id_token (decoded, not
    re-verified — it came straight from Google's TLS token endpoint)."""
    idt = getattr(creds, "id_token", None)
    if idt:
        try:
            payload = _b64url_json(idt.split(".")[1])
            return (str(payload.get("sub") or payload.get("email") or ""),
                    payload.get("email", ""), payload.get("name", ""))
        except Exception:
            pass
    return ("", "", "")


# ---- orchestrator side: the auth-code dance --------------------------------

def _flow(scopes: list[str]):
    from google_auth_oauthlib.flow import Flow
    # Disable PKCE: authorize_url and exchange_code build SEPARATE Flow objects
    # (different requests), so an auto-generated code_verifier can't survive between
    # them → Google rejects the exchange with "Missing code verifier". This is a Web
    # client (has a client_secret), so PKCE is optional; turning it off keeps the
    # auth-code flow stateless across the two calls.
    flow = Flow.from_client_config(_client_config(), scopes=scopes,
                                   autogenerate_code_verifier=False)
    flow.redirect_uri = redirect_uri()
    return flow


def authorize_url(scopes: list[str], state: str) -> str:
    flow = _flow(scopes)
    url, _ = flow.authorization_url(
        access_type="offline", include_granted_scopes="true",
        prompt="consent", state=state,
    )
    return url


def exchange_code(scopes: list[str], code: str) -> dict[str, Any]:
    """Exchange an auth code for tokens, store them, return account metadata."""
    flow = _flow(scopes)
    flow.fetch_token(code=code)
    creds = flow.credentials
    account_id, email, name = _identity_from_creds(creds)
    if not account_id:
        # last-resort identity: Gmail profile (works if a gmail scope is present)
        try:
            from googleapiclient.discovery import build
            prof = build("gmail", "v1", credentials=creds, cache_discovery=False) \
                .users().getProfile(userId="me").execute()
            email = prof.get("emailAddress", email)
            account_id = email
        except Exception:
            raise RuntimeError("could not resolve the Google account identity from the token")
    _store_creds(account_id, creds)
    return {
        "account_id": account_id,
        "email": email or account_id,
        "display_name": name or "",
        "scopes": ",".join(creds.scopes or scopes),
    }


def revoke(account_id: str) -> None:
    """Revoke the token at Google (best-effort) and delete the local token file."""
    p = token_path(account_id)
    tok = ""
    try:
        data = json.loads(p.read_text())
        tok = data.get("refresh_token") or data.get("token") or ""
    except (OSError, ValueError):
        pass
    if tok:
        try:
            import httpx
            httpx.post(REVOKE_URI, data={"token": tok},
                       headers={"content-type": "application/x-www-form-urlencoded"}, timeout=10)
        except Exception:
            pass
    try:
        p.unlink()
    except OSError:
        pass


# ---- MCP side: runtime creds + service clients -----------------------------

class ReconnectNeeded(Exception):
    """Raised when a token can't be refreshed (revoked / expired in Testing mode)."""


def load_creds(account_id: str):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from google.auth.exceptions import RefreshError

    p = token_path(account_id)
    if not p.exists():
        raise ReconnectNeeded(f"no stored token for {account_id} — needs (re)connect")
    try:
        creds = Credentials.from_authorized_user_file(str(p))
    except (ValueError, OSError) as e:
        # corrupt / incomplete / unreadable token file → join the self-healing
        # reconnect path (mark unauthorized) instead of an opaque hard failure.
        mark_unauthorized(account_id)
        raise ReconnectNeeded(f"stored token unreadable ({e}) — needs reconnect")
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError as e:
                mark_unauthorized(account_id)
                raise ReconnectNeeded(f"token refresh failed ({e}) — needs reconnect")
            _store_creds(account_id, creds)
        else:
            raise ReconnectNeeded(f"token invalid for {account_id} — needs reconnect")
    return creds


def gmail_service(account_id: str):
    from googleapiclient.discovery import build
    return build("gmail", "v1", credentials=load_creds(account_id), cache_discovery=False)


def calendar_service(account_id: str):
    from googleapiclient.discovery import build
    return build("calendar", "v3", credentials=load_creds(account_id), cache_discovery=False)


# ---- per-agent gate + account flags (read live from config.db) -------------

def agent_allowed(agent_id: str, account_id: str) -> bool:
    """Is this account assigned to this agent AND still authorized?"""
    try:
        c = sqlite3.connect(f"file:{CONFIG_DB}?mode=ro", uri=True)
        a = c.execute("SELECT google_accounts FROM agents WHERE name = ?", (agent_id,)).fetchone()
        acc = c.execute("SELECT authorized FROM google_accounts WHERE account_id = ?", (account_id,)).fetchone()
        c.close()
    except sqlite3.Error:
        return False
    if not a or not acc or not acc[0]:
        return False
    ids = {x.strip() for x in (a[0] or "").split(",") if x.strip()}
    return account_id in ids


def agent_account_ids(agent_id: str) -> list[str]:
    try:
        c = sqlite3.connect(f"file:{CONFIG_DB}?mode=ro", uri=True)
        a = c.execute("SELECT google_accounts FROM agents WHERE name = ?", (agent_id,)).fetchone()
        c.close()
    except sqlite3.Error:
        return []
    return [x.strip() for x in ((a[0] if a else "") or "").split(",") if x.strip()]


def account_meta(account_id: str) -> dict[str, Any]:
    try:
        c = sqlite3.connect(f"file:{CONFIG_DB}?mode=ro", uri=True)
        c.row_factory = sqlite3.Row
        r = c.execute("SELECT * FROM google_accounts WHERE account_id = ?", (account_id,)).fetchone()
        c.close()
        return dict(r) if r else {}
    except sqlite3.Error:
        return {}


def write_enabled(account_id: str) -> bool:
    m = account_meta(account_id)
    return bool(m.get("write_enabled"))


def mark_unauthorized(account_id: str) -> None:
    try:
        c = sqlite3.connect(CONFIG_DB)
        c.execute("PRAGMA busy_timeout=5000")
        c.execute("UPDATE google_accounts SET authorized = 0, updated_at = ? WHERE account_id = ?",
                  (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), account_id))
        c.commit()
        c.close()
    except sqlite3.Error:
        pass

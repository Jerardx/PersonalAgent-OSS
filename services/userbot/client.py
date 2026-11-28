"""Telethon client: auth flow + read-only account operations.

Credentials (api_id/api_hash/phone) come from config.db. The session lives in
shared/sessions/userbot.session (0600, git-ignored) — it grants full account
access, so it is never logged or returned through any tool. Auth is a 2-step
flow (send code → sign in, with optional 2FA), driven from the admin or a script.
Read operations are strictly read-only (no send/delete).
"""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
SHARED_DIR = Path(os.environ.get("PA_SHARED_DIR") or REPO_ROOT / "shared")
SESSIONS_DIR = SHARED_DIR / "sessions"
SESSION_PATH = SESSIONS_DIR / "userbot"  # Telethon appends .session
SESSION_FILE = SESSIONS_DIR / "userbot.session"
PENDING_FILE = SESSIONS_DIR / ".login.json"
CONFIG_DB = SHARED_DIR / "config.db"


def _get_setting(key: str, default: str = "") -> str:
    try:
        c = sqlite3.connect(f"file:{CONFIG_DB}?mode=ro", uri=True)
        r = c.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        c.close()
        return r[0] if r else default
    except sqlite3.Error:
        return default


def creds() -> tuple[int, str, str]:
    api_id = _get_setting("telegram_api_id")
    return (int(api_id) if api_id.isdigit() else 0,
            _get_setting("telegram_api_hash"),
            _get_setting("telegram_phone"))


def _set_setting(key: str, value: str) -> None:
    """Write a flag into config.db.settings (read-write)."""
    try:
        c = sqlite3.connect(CONFIG_DB)
        c.execute("PRAGMA busy_timeout=5000")  # config.db is also written by the orchestrator
        c.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )
        c.commit()
        c.close()
    except sqlite3.Error:
        pass


def _mark_authorized(me) -> None:
    _set_setting("userbot_authorized", "1")
    _set_setting("userbot_user", getattr(me, "first_name", "") or "")
    _set_setting("userbot_username", getattr(me, "username", "") or "")


def _clear_authorized() -> None:
    for k in ("userbot_authorized", "userbot_user", "userbot_username"):
        _set_setting(k, "")


def agent_allowed(agent_id: str) -> bool:
    try:
        c = sqlite3.connect(f"file:{CONFIG_DB}?mode=ro", uri=True)
        r = c.execute("SELECT userbot_access FROM agents WHERE name = ?", (agent_id,)).fetchone()
        c.close()
        return bool(r and r[0])
    except sqlite3.Error:
        return False


def _client():
    from telethon import TelegramClient

    api_id, api_hash, _ = creds()
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(SESSIONS_DIR, 0o700)
    except OSError:
        pass
    return TelegramClient(str(SESSION_PATH), api_id, api_hash)


def _secure() -> None:
    for p in (SESSION_FILE,):
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass


# ---- auth flow -------------------------------------------------------------

async def send_code() -> dict[str, Any]:
    api_id, api_hash, phone = creds()
    if not (api_id and api_hash and phone):
        return {"ok": False, "error": "set telegram_api_id, telegram_api_hash, telegram_phone first"}
    client = _client()
    await client.connect()
    try:
        if await client.is_user_authorized():
            return {"ok": True, "already_authorized": True}
        sent = await client.send_code_request(phone)
        SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
        PENDING_FILE.write_text(json.dumps({"phone": phone, "hash": sent.phone_code_hash}))
        os.chmod(PENDING_FILE, 0o600)
        _secure()
        return {"ok": True, "code_sent": True}
    finally:
        await client.disconnect()


async def sign_in_code(code: str) -> dict[str, Any]:
    from telethon.errors import SessionPasswordNeededError

    try:
        pend = json.loads(PENDING_FILE.read_text())
    except FileNotFoundError:
        return {"ok": False, "error": "no pending login — request a code first"}
    client = _client()
    await client.connect()
    try:
        try:
            await client.sign_in(phone=pend["phone"], code=str(code), phone_code_hash=pend["hash"])
        except SessionPasswordNeededError:
            return {"ok": True, "need_2fa": True}
        me = await client.get_me()
        _secure()
        _mark_authorized(me)
        try:
            PENDING_FILE.unlink()
        except OSError:
            pass
        return {"ok": True, "authorized": True, "user": getattr(me, "first_name", None)}
    finally:
        await client.disconnect()


async def sign_in_password(password: str) -> dict[str, Any]:
    client = _client()
    await client.connect()
    try:
        await client.sign_in(password=password)
        me = await client.get_me()
        _secure()
        _mark_authorized(me)
        try:
            PENDING_FILE.unlink()
        except OSError:
            pass
        return {"ok": True, "authorized": True, "user": getattr(me, "first_name", None)}
    finally:
        await client.disconnect()


def status() -> dict[str, Any]:
    """Connection-free status for the admin. Does NOT open the session file or
    connect to Telegram (the agent's userbot MCP holds the session), so it stays
    fast and never contends for the SQLite session lock. Authorized state is a
    flag set on successful login; the live session is verified by the MCP."""
    api_id, api_hash, phone = creds()
    configured = bool(api_id and api_hash and phone)
    authorized = _get_setting("userbot_authorized") == "1" and SESSION_FILE.exists()
    return {
        "configured": configured,
        "authorized": authorized,
        "user": _get_setting("userbot_user") or None,
        "username": _get_setting("userbot_username") or None,
    }


async def logout() -> dict[str, Any]:
    client = _client()
    try:
        await client.connect()
        if await client.is_user_authorized():
            await client.log_out()
    finally:
        await client.disconnect()
    for p in (SESSION_FILE, PENDING_FILE):
        try:
            p.unlink()
        except OSError:
            pass
    _clear_authorized()
    return {"ok": True, "logged_out": True}

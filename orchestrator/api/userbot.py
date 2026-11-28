"""Userbot (Telethon) auth + status API.

Async endpoints run in the app's event loop. Each call creates a short-lived
Telethon client against the shared session file. Read operations are exposed to
agents via the userbot MCP, not here; this router is just auth/status for the
admin. Per-agent access is toggled via the agents API (userbot_access).
"""

from __future__ import annotations

from fastapi import APIRouter

from ..models import CodeReq, PasswordReq

try:
    from services.userbot import client as uc
    _AVAILABLE = True
except Exception:  # telethon missing, etc.
    _AVAILABLE = False

router = APIRouter(prefix="/api/userbot", tags=["userbot"])


@router.get("/status")
def status():
    if not _AVAILABLE:
        return {"configured": False, "authorized": False, "error": "telethon not installed"}
    return uc.status()  # connection-free (no session-lock contention, instant)


@router.post("/login/start")
async def login_start():
    return await uc.send_code()


@router.post("/login/code")
async def login_code(req: CodeReq):
    return await uc.sign_in_code(req.code)


@router.post("/login/password")
async def login_password(req: PasswordReq):
    return await uc.sign_in_password(req.password)


@router.post("/logout")
async def logout():
    return await uc.logout()

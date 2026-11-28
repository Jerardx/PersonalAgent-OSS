"""Google connector API (operator-only).

Admin OAuth dance + account management for the Gmail/Calendar connector. The
public OAuth callback (/oauth/google/callback) lives on the app itself (app.py),
not this router, because Google's redirect carries no admin auth.

All endpoints here require the operator session token (this prefix is NOT in the
agent-token allowlist), so only the admin can connect/assign/disconnect. The
agent-driven connect flow (a bot starting an OAuth for its user from Telegram) is
a separate, later milestone with its own per-agent identity binding.
"""

from __future__ import annotations

import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from .. import config_db
from ..guard import bound_agent
from ..models import GoogleConnectStart, GoogleWriteToggle

try:
    from services.google import client as gc
    _AVAILABLE = True
except Exception:  # google libs missing
    _AVAILABLE = False

router = APIRouter(prefix="/api/google", tags=["google"])


def _assigned_map() -> dict[str, list[str]]:
    """account_id -> [agent names assigned]."""
    out: dict[str, list[str]] = {}
    for a in config_db.list_agents():
        for aid in (a.get("google_accounts") or "").split(","):
            aid = aid.strip()
            if aid:
                out.setdefault(aid, []).append(a["name"])
    return out


def _account_view(acc: dict, assigned: dict[str, list[str]]) -> dict:
    return {
        "account_id": acc["account_id"],
        "email": acc["email"],
        "display_name": acc["display_name"],
        "scopes": [s for s in (acc["scopes"] or "").split(",") if s],
        "write_enabled": bool(acc["write_enabled"]),
        "authorized": bool(acc["authorized"]),
        "connected_via": acc["connected_via"],
        "connected_by": acc["connected_by"],
        "assigned_to": sorted(assigned.get(acc["account_id"], [])),
        "updated_at": acc["updated_at"],
    }


@router.get("/status")
def status():
    return {
        "available": _AVAILABLE,
        "configured": _AVAILABLE and gc.configured(),
        "redirect_uri": gc.redirect_uri() if _AVAILABLE else "",
        "redirect_base": gc.redirect_base() if _AVAILABLE else "",
    }


@router.get("/accounts")
def list_accounts():
    assigned = _assigned_map()
    return [_account_view(a, assigned) for a in config_db.list_google_accounts()]


@router.patch("/accounts/{account_id}")
def set_write(account_id: str, req: GoogleWriteToggle):
    if not config_db.get_google_account(account_id):
        raise HTTPException(404, "unknown account")
    acc = config_db.set_google_write(account_id, req.write_enabled)
    return _account_view(acc, _assigned_map())


@router.post("/admin/connect/start")
def admin_connect_start(req: GoogleConnectStart):
    if not _AVAILABLE:
        raise HTTPException(503, "google libraries not installed")
    if not gc.configured():
        raise HTTPException(400, "set google_oauth_client_id + client_secret in Settings first")
    scopes = gc.scopes_for(req.preset)
    state = secrets.token_urlsafe(32)
    config_db.prune_google_pending()
    config_db.create_google_pending(state, gc.redirect_uri(), ",".join(scopes), agent_id="", chat_id="")
    return {"authorize_url": gc.authorize_url(scopes, state), "redirect_uri": gc.redirect_uri()}


@router.post("/agent/connect/start")
def agent_connect_start(req: GoogleConnectStart, request: Request):
    """Agent-driven: a bot starts a Google OAuth for its user from Telegram. Bound to
    the calling agent (per-agent token); the account auto-assigns to it in the
    callback. Gated by the operator's per-agent self_connect_allow flag."""
    if not _AVAILABLE:
        raise HTTPException(503, "google libraries not installed")
    if not gc.configured():
        raise HTTPException(400, "set google_oauth_client_id + client_secret in Settings first")
    who = bound_agent(request)
    if not who:
        raise HTTPException(400, "agent context required (call with a per-agent token)")
    a = config_db.get_agent(who)
    if not a or not a.get("self_connect_allow"):
        raise HTTPException(403, f"{who} is not allowed to connect accounts from chat "
                                 "(operator enables it per bot in the admin)")
    scopes = gc.scopes_for(req.preset)
    state = secrets.token_urlsafe(32)
    config_db.prune_google_pending()
    config_db.create_google_pending(state, gc.redirect_uri(), ",".join(scopes), agent_id=who, chat_id="")
    return {"authorize_url": gc.authorize_url(scopes, state), "redirect_uri": gc.redirect_uri()}


@router.post("/admin/{account_id}/disconnect")
async def admin_disconnect(account_id: str):
    if not config_db.get_google_account(account_id):
        raise HTTPException(404, "unknown account")
    if _AVAILABLE:
        await run_in_threadpool(gc.revoke, account_id)
    config_db.delete_google_account(account_id)
    return {"ok": True, "disconnected": account_id}

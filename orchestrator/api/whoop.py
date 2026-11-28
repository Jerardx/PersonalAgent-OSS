"""WHOOP connector API (operator-only).

Admin OAuth dance + account management for the read-only WHOOP fitness connector.
The public OAuth callback (/oauth/whoop/callback) lives on the app itself
(app.py), not this router, because WHOOP's redirect carries no admin auth.

All endpoints here require the operator session token (this prefix is NOT in the
agent-token allowlist), so only the admin can connect/disconnect. WHOOP is a
single personal band; bots are gated by the boolean agents.whoop_access flag.
"""

from __future__ import annotations

import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from .. import config_db
from ..guard import bound_agent

try:
    from services.whoop import client as wc
    _AVAILABLE = True
except Exception:  # httpx missing (shouldn't happen — it's a core dep)
    _AVAILABLE = False

router = APIRouter(prefix="/api/whoop", tags=["whoop"])


def _assigned_map() -> dict[str, list[str]]:
    """account_id -> [agent names it's assigned to]."""
    out: dict[str, list[str]] = {}
    for a in config_db.list_agents():
        for aid in (a.get("whoop_accounts") or "").split(","):
            aid = aid.strip()
            if aid:
                out.setdefault(aid, []).append(a["name"])
    return out


def _account_view(acc: dict, assigned: dict[str, list[str]]) -> dict:
    return {
        "account_id": acc["account_id"],
        "email": acc["email"],
        "display_name": acc["display_name"],
        "scopes": [s for s in (acc["scopes"] or "").split(" ") if s],
        "authorized": bool(acc["authorized"]),
        "assigned_to": sorted(assigned.get(acc["account_id"], [])),
        "updated_at": acc["updated_at"],
    }


def _start(agent_id: str) -> dict:
    """Build an authorize URL + one-shot pending row (agent_id='' for admin)."""
    if not _AVAILABLE:
        raise HTTPException(503, "whoop client unavailable")
    if not wc.configured():
        raise HTTPException(400, "set whoop_oauth_client_id + client_secret in Settings first")
    state = secrets.token_urlsafe(32)
    config_db.prune_whoop_pending()
    config_db.create_whoop_pending(state, wc.redirect_uri(), agent_id=agent_id)
    return {"authorize_url": wc.authorize_url(state), "redirect_uri": wc.redirect_uri()}


@router.get("/status")
def status():
    assigned = _assigned_map()
    return {
        "available": _AVAILABLE,
        "configured": _AVAILABLE and wc.configured(),
        "redirect_uri": wc.redirect_uri() if _AVAILABLE else "",
        "redirect_base": wc.redirect_base() if _AVAILABLE else "",
        "accounts": [_account_view(a, assigned) for a in config_db.list_whoop_accounts()],
        "enabled_for": sorted({x for v in assigned.values() for x in v}),
    }


@router.post("/connect/start")
def connect_start():
    return _start(agent_id="")  # operator (loopback or tunnel) — assign in admin after


@router.post("/agent/connect/start")
def agent_connect_start(request: Request):
    """Agent-driven: a bot starts an OAuth for its user from Telegram. Bound to the
    calling agent (per-agent token); the account auto-assigns to it in the callback.
    Gated by the operator's per-agent self_connect_allow flag."""
    who = bound_agent(request)
    if not who:
        raise HTTPException(400, "agent context required (call with a per-agent token)")
    a = config_db.get_agent(who)
    if not a or not a.get("self_connect_allow"):
        raise HTTPException(403, f"{who} is not allowed to connect accounts from chat "
                                 "(operator enables it per bot in the admin)")
    return _start(agent_id=who)


@router.post("/{account_id}/disconnect")
async def disconnect(account_id: str):
    if _AVAILABLE:
        await run_in_threadpool(wc.disconnect, account_id)
    config_db.delete_whoop_account(account_id)
    return {"ok": True, "disconnected": account_id}

"""Agent-admin API: lets ONE trusted bot create and manage OTHER bots from chat.

Called by the `agentadmin` MCP (services/agentadmin_mcp) with the calling bot's
per-agent token. Every endpoint requires:
  - a per-agent token (the legacy shared token is NOT accepted here), and
  - that bot's `agent_admin_allow` flag, which only the operator can switch on in
    the admin (Agents → Config). It is never exposed for change through this API.

Guard rails (defense against prompt injection through chat):
  - New bots are only ever allowlisted for Telegram user ids that are ALREADY on the
    calling bot's allowlist — chat can't grant access to new people.
  - Privileged flags (userbot / Google / WHOOP / self-connect / agent-admin /
    delegation teams) are not settable here — admin-only.
  - A bot can't delete or stop itself; deleting requires `confirm` == the bot name.
  - Deleting removes the bot from config + stops it; the workspace folder is kept.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .. import channel_env, config_db, provision, tmux_manager
from ..guard import bound_agent
from ..models import Model
from ..paths import agent_claude_md, agent_dir

router = APIRouter(prefix="/api/agentadmin", tags=["agentadmin"])


def _caller(request: Request) -> str:
    who = bound_agent(request)
    if not who:
        raise HTTPException(403, "agentadmin needs a per-agent token")
    a = config_db.get_agent(who)
    if not a or not a.get("agent_admin_allow"):
        raise HTTPException(403, f"{who} is not allowed to manage agents "
                                 "(operator enables it per bot in the admin)")
    return who


def _need(name: str) -> dict:
    if not provision.valid_name(name):
        raise HTTPException(400, "invalid agent name")
    a = config_db.get_agent(name)
    if not a:
        raise HTTPException(404, "agent not found")
    return a


def _summary(name: str) -> dict:
    a = config_db.get_agent(name) or {}
    st = tmux_manager.status(name)
    access = channel_env.read_access(name)
    return {
        "name": name,
        "running": st["running"],
        "state": st["state"],
        "enabled": bool(a.get("enabled")),
        "model": a.get("model"),
        "permission_mode": a.get("permission_mode"),
        "bot_token_set": bool(a.get("bot_token")),
        "mcps": sorted(provision.read_agent_mcp(name).keys()),
        "skills": [s for s in (a.get("enabled_skills") or "").split(",") if s],
        "allow_from": access.get("allowFrom", []),
        "dm_policy": access.get("dmPolicy"),
        "notes": a.get("notes", ""),
    }


class CreateReq(BaseModel):
    name: str = Field(..., description="lowercase, [a-z0-9_-], unique")
    bot_token: str
    model: Model = "sonnet"
    notes: str = ""
    claude_md: str = ""                    # persona; empty → default template
    mcps: Optional[list[str]] = None       # catalog MCPs; None → template default
    skills: Optional[list[str]] = None     # shared skills; None → default
    allow_user_ids: list[str] = []         # must be on the CALLER's allowlist
    start: bool = True


class ClaudeMdReq(BaseModel):
    content: str


class McpReq(BaseModel):
    mcps: list[str]


class SkillsReq(BaseModel):
    skills: list[str]


class ConfigReq(BaseModel):
    model: Optional[Model] = None
    notes: Optional[str] = None


@router.get("/catalog")
def catalog(request: Request):
    _caller(request)
    return {
        "mcps": {k: {"weight": v["weight"], "desc": v.get("desc", "")}
                 for k, v in provision.MCP_CATALOG.items()},
        "skills": provision.available_skills(),
    }


@router.get("/agents")
def list_agents(request: Request):
    _caller(request)
    return [_summary(a["name"]) for a in config_db.list_agents()]


@router.get("/agents/{name}")
def get_agent(name: str, request: Request):
    _caller(request)
    _need(name)
    out = _summary(name)
    try:
        out["claude_md"] = agent_claude_md(name).read_text()
    except FileNotFoundError:
        out["claude_md"] = ""
    out["tail"] = tmux_manager.pane_text(name, 40)
    return out


@router.post("/agents", status_code=201)
async def create_agent(req: CreateReq, request: Request):
    who = _caller(request)
    if not provision.valid_name(req.name):
        raise HTTPException(400, "name must match ^[a-z0-9][a-z0-9_-]{0,30}$")
    if config_db.get_agent(req.name):
        raise HTTPException(409, "agent already exists")
    if not req.bot_token.strip():
        raise HTTPException(400, "bot_token is required (get it from @BotFather)")
    caller_allow = set(channel_env.read_access(who).get("allowFrom", []))
    bad = [u for u in req.allow_user_ids if u not in caller_allow]
    if bad:
        raise HTTPException(403, f"can only allowlist users already allowed on {who}: {bad}")
    if req.mcps is not None:
        unknown = [m for m in req.mcps if m not in provision.MCP_CATALOG]
        if unknown:
            raise HTTPException(400, f"unknown MCP: {unknown}")

    provision.create_agent_workspace(req.name)
    config_db.create_agent(req.name, req.bot_token.strip(), model=req.model,
                           notes=req.notes or f"created from chat by {who}")
    channel_env.write_channel_env(req.name)
    if req.claude_md.strip():
        agent_claude_md(req.name).write_text(req.claude_md)
    if req.mcps is not None:
        provision.set_agent_mcp(req.name, req.mcps)
    if req.skills is not None:
        config_db.update_agent(req.name, enabled_skills=",".join(req.skills))
        provision.sync_skills(req.name, req.skills)
    for uid in req.allow_user_ids:
        channel_env.add_allow(req.name, uid)
    if req.allow_user_ids:
        channel_env.set_policy(req.name, "allowlist")
    started = None
    if req.start:
        started = await run_in_threadpool(tmux_manager.spawn, req.name)
    return {"created": req.name, "by": who, "started": started, **_summary(req.name)}


@router.post("/agents/{name}/start")
async def start(name: str, request: Request):
    _caller(request)
    _need(name)
    config_db.update_agent(name, enabled=True)
    return await run_in_threadpool(tmux_manager.spawn, name)


@router.post("/agents/{name}/stop")
async def stop(name: str, request: Request):
    who = _caller(request)
    _need(name)
    if name == who:
        raise HTTPException(400, "a bot can't stop itself")
    config_db.update_agent(name, enabled=False)
    await run_in_threadpool(tmux_manager.stop, name)
    return {"stopped": name}


@router.post("/agents/{name}/restart")
async def restart(name: str, request: Request, fresh: bool = False):
    who = _caller(request)
    _need(name)
    if name == who:
        raise HTTPException(400, "use restart_self to restart yourself")
    config_db.update_agent(name, enabled=True)
    return await run_in_threadpool(tmux_manager.restart, name, True, fresh)


@router.put("/agents/{name}/claude_md")
def set_claude_md(name: str, req: ClaudeMdReq, request: Request):
    _caller(request)
    _need(name)
    if not agent_dir(name).exists():
        raise HTTPException(404, "workspace missing")
    agent_claude_md(name).write_text(req.content)
    return {"saved": True, "note": "restart the bot to apply"}


@router.put("/agents/{name}/mcp")
def set_mcp(name: str, req: McpReq, request: Request):
    _caller(request)
    _need(name)
    unknown = [m for m in req.mcps if m not in provision.MCP_CATALOG]
    if unknown:
        raise HTTPException(400, f"unknown MCP: {unknown}")
    provision.set_agent_mcp(name, req.mcps)
    return {"ok": True, "mcps": req.mcps, "note": "restart the bot to apply"}


@router.put("/agents/{name}/skills")
def set_skills(name: str, req: SkillsReq, request: Request):
    _caller(request)
    _need(name)
    config_db.update_agent(name, enabled_skills=",".join(req.skills))
    provision.sync_skills(name, req.skills)
    return {"ok": True, "skills": req.skills, "note": "restart the bot to apply"}


@router.patch("/agents/{name}")
def set_config(name: str, req: ConfigReq, request: Request):
    _caller(request)
    _need(name)
    fields = req.model_dump(exclude_none=True)
    if fields:
        config_db.update_agent(name, **fields)
    return _summary(name)


@router.delete("/agents/{name}")
async def delete(name: str, request: Request, confirm: str = ""):
    who = _caller(request)
    _need(name)
    if name == who:
        raise HTTPException(400, "a bot can't delete itself")
    if confirm != name:
        raise HTTPException(400, "pass confirm=<agent name> to delete")
    await run_in_threadpool(tmux_manager.stop, name)
    config_db.delete_agent(name)
    return {"deleted": name, "workspace_kept": str(agent_dir(name))}

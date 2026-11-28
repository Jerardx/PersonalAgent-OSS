"""Agent CRUD + lifecycle + CLAUDE.md + allowlist API."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from .. import channel_env, config_db, provision, tmux_manager
from ..guard import enforce_agent
from ..models import (
    AgentCreate,
    AgentUpdate,
    AllowReq,
    ApproveReq,
    ClaudeMd,
    GroupReq,
    InjectReq,
    KeyReq,
    McpSet,
    PolicyReq,
)
from ..paths import agent_claude_md, agent_dir

router = APIRouter(prefix="/api/agents", tags=["agents"])


def _valid(name: str) -> None:
    """Reject malformed agent names before they reach the filesystem (agent_dir /
    .channel paths are built from `name`) — defense-in-depth against path traversal."""
    if not provision.valid_name(name):
        raise HTTPException(400, "invalid agent name")


def _read_claude_md(name: str) -> str:
    try:
        return agent_claude_md(name).read_text()
    except FileNotFoundError:
        return ""


def _view(name: str, full: bool = False) -> dict | None:
    cfg = config_db.get_agent(name)
    if not cfg:
        return None
    cfg = dict(cfg)
    token = cfg.pop("bot_token", "") or ""
    cfg["bot_token_set"] = bool(token)
    cfg["bot_token_hint"] = (token[:8] + "…") if token else ""
    cfg["workspace_exists"] = agent_dir(name).exists()
    cfg["available_skills"] = provision.available_skills()
    st = tmux_manager.status(name)
    out: dict = {"config": cfg, "running": st["running"], "state": st["state"]}
    if full:
        out["tail"] = st.get("tail", "")
        out["claude_md"] = _read_claude_md(name)
        out["access"] = channel_env.read_access(name)
    return out


@router.get("")
def list_agents():
    return [_view(a["name"]) for a in config_db.list_agents()]


@router.post("", status_code=201)
def create_agent(req: AgentCreate):
    if not provision.valid_name(req.name):
        raise HTTPException(400, "name must match ^[a-z0-9][a-z0-9_-]{0,30}$")
    if config_db.get_agent(req.name):
        raise HTTPException(409, "agent already exists")
    provision.create_agent_workspace(req.name)
    config_db.create_agent(
        req.name,
        req.bot_token,
        model=req.model,
        permission_mode=req.permission_mode,
        memory_scope=req.memory_scope,
        notes=req.notes,
    )
    if req.bot_token:
        channel_env.write_channel_env(req.name)
    return _view(req.name, full=True)


@router.get("/{name}")
def get_agent(name: str):
    v = _view(name, full=True)
    if not v:
        raise HTTPException(404, "agent not found")
    return v


@router.patch("/{name}")
def update_agent(name: str, req: AgentUpdate):
    if not config_db.get_agent(name):
        raise HTTPException(404, "agent not found")
    fields = req.model_dump(exclude_none=True)
    config_db.update_agent(name, **fields)
    if "bot_token" in fields:
        channel_env.write_channel_env(name)
    if "enabled_skills" in fields:
        provision.sync_skills(name, fields["enabled_skills"].split(","))
    return _view(name, full=True)


@router.delete("/{name}")
def delete_agent(name: str):
    if not config_db.get_agent(name):
        raise HTTPException(404, "agent not found")
    tmux_manager.stop(name)
    config_db.delete_agent(name)
    return {"deleted": name}


# ---- lifecycle -------------------------------------------------------------

@router.post("/{name}/start")
async def start_agent(name: str):
    if not config_db.get_agent(name):
        raise HTTPException(404, "agent not found")
    config_db.update_agent(name, enabled=True)  # desired-running (monitor keeps it up)
    st = await run_in_threadpool(tmux_manager.spawn, name)
    return st


@router.post("/{name}/stop")
async def stop_agent(name: str):
    config_db.update_agent(name, enabled=False)  # stop monitor from respawning it
    await run_in_threadpool(tmux_manager.stop, name)
    return {"stopped": name}


@router.post("/{name}/restart")
async def restart_agent(name: str, fresh: bool = False):
    """Restart the agent. Resumes the previous conversation by default (`claude -c`);
    ?fresh=true starts with a clean context instead."""
    if not config_db.get_agent(name):
        raise HTTPException(404, "agent not found")
    config_db.update_agent(name, enabled=True)
    st = await run_in_threadpool(tmux_manager.restart, name, True, fresh)
    return st


@router.post("/{name}/restart-self")
def restart_self(name: str, request: Request, fresh: bool = False):
    """Deferred restart — returns immediately, restarts ~3s later. Lets an agent
    reply before its session is replaced (used by the restart_self MCP tool).
    Resumes the conversation by default; ?fresh=true for a clean context."""
    enforce_agent(request, name)  # a per-agent token may only restart its own session
    if not config_db.get_agent(name):
        raise HTTPException(404, "agent not found")
    config_db.update_agent(name, enabled=True)
    tmux_manager.schedule_restart(name, 3.0, fresh=fresh)
    return {"restarting_in": 3, "fresh": fresh}


@router.get("/{name}/tail")
def tail_agent(name: str, lines: int = 80):
    _valid(name)
    return {"tail": tmux_manager.pane_text(name, lines)}


@router.post("/{name}/inject")
def inject_agent(name: str, req: InjectReq):
    _valid(name)
    ok = tmux_manager.inject(name, req.text)
    if not ok:
        raise HTTPException(409, "agent not running or empty prompt")
    return {"injected": True}


@router.post("/{name}/key")
def key_agent(name: str, req: KeyReq):
    """Send a single navigation key (Up/Down/Enter/Escape/…) into the agent's
    session — lets the admin Logs panel drive an interactive TUI prompt that the
    literal-text inject can't answer."""
    _valid(name)
    ok = tmux_manager.send_key(name, req.key)
    if not ok:
        raise HTTPException(409, "agent not running or unsupported key")
    return {"sent": req.key}


@router.put("/{name}/mcp")
def set_mcp(name: str, req: McpSet):
    """Set which catalog MCP servers this agent has (rewrites .mcp.json). Applies
    on the agent's next restart."""
    if not config_db.get_agent(name):
        raise HTTPException(404, "agent not found")
    provision.set_agent_mcp(name, req.mcps)
    return {"ok": True, "mcps": req.mcps}


# ---- CLAUDE.md -------------------------------------------------------------

@router.get("/{name}/claude_md")
def get_claude_md(name: str):
    _valid(name)
    if not agent_dir(name).exists():
        raise HTTPException(404, "agent not found")
    return {"content": _read_claude_md(name)}


@router.put("/{name}/claude_md")
def put_claude_md(name: str, req: ClaudeMd):
    _valid(name)
    if not agent_dir(name).exists():
        raise HTTPException(404, "agent not found")
    agent_claude_md(name).write_text(req.content)
    return {"saved": True}


# ---- allowlist / access ----------------------------------------------------

@router.get("/{name}/access")
def get_access(name: str):
    _valid(name)
    return channel_env.read_access(name)


@router.post("/{name}/allow")
def add_allow(name: str, req: AllowReq):
    _valid(name)
    return channel_env.add_allow(name, req.user_id)


@router.delete("/{name}/allow/{user_id}")
def remove_allow(name: str, user_id: str):
    _valid(name)
    return channel_env.remove_allow(name, user_id)


@router.post("/{name}/policy")
def set_policy(name: str, req: PolicyReq):
    _valid(name)
    return channel_env.set_policy(name, req.policy)


@router.post("/{name}/approve")
def approve(name: str, req: ApproveReq):
    _valid(name)
    try:
        return channel_env.approve_pending(name, req.code)
    except KeyError as e:
        raise HTTPException(404, str(e))


@router.post("/{name}/group")
def add_group(name: str, req: GroupReq):
    _valid(name)
    return channel_env.add_group(name, req.group_id, req.require_mention, req.allow_from)


@router.delete("/{name}/group/{group_id}")
def remove_group(name: str, group_id: str):
    _valid(name)
    return channel_env.remove_group(name, group_id)

"""Agent-admin MCP (FastMCP, stdio). Talks to the orchestrator's /api/agentadmin.

Lets a trusted bot create and manage OTHER bots on the operator's request from
Telegram: create a bot (token from @BotFather + persona), list, start/stop/restart,
edit its CLAUDE.md / MCP servers / skills, delete. Works only if the operator has
switched on "Can manage agents" for this bot in the admin. Logs only to stderr.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Optional

import httpx
from mcp.server.fastmcp import FastMCP

from services import agent_token

AGENT_ID = os.environ.get("PA_AGENT_ID", "default")
ADMIN_URL = os.environ.get("PA_ADMIN_URL", "http://127.0.0.1:8765")
BASE = f"{ADMIN_URL}/api/agentadmin"

mcp = FastMCP("agentadmin")


def _call(method: str, path: str, *, json_body: Optional[dict] = None,
          params: Optional[dict] = None, timeout: float = 30) -> str:
    try:
        r = httpx.request(method, f"{BASE}{path}", json=json_body, params=params,
                          headers=agent_token.headers(), timeout=timeout)
        if r.status_code >= 400:
            return f"failed: {r.status_code} {r.text[:400]}"
        return json.dumps(r.json(), ensure_ascii=False, indent=1)
    except Exception as e:
        return f"failed: {e}"


@mcp.tool()
def agent_list() -> str:
    """List all bots: name, running/state, model, MCP servers, skills, allowlist."""
    return _call("GET", "/agents")


@mcp.tool()
def agent_get(name: str) -> str:
    """One bot in detail, incl. its CLAUDE.md and the last lines of its session."""
    return _call("GET", f"/agents/{name}")


@mcp.tool()
def agent_catalog() -> str:
    """Available MCP servers (with token weight) and shared skills you can give a bot."""
    return _call("GET", "/catalog")


@mcp.tool()
def agent_create(name: str, bot_token: str, claude_md: str = "", model: str = "sonnet",
                 mcps: Optional[list[str]] = None, skills: Optional[list[str]] = None,
                 allow_user_ids: Optional[list[str]] = None, notes: str = "",
                 start: bool = True) -> str:
    """Create a new bot and (by default) start it.
    - name: folder/id, lowercase [a-z0-9_-], e.g. "fin_helper".
    - bot_token: the token from @BotFather (the operator creates the bot there first).
    - claude_md: the bot's persona/instructions (Russian, same structure as yours: role,
      how to reply via `reply`, security). Empty → default template.
    - model: "sonnet" | "opus".
    - mcps: catalog MCP servers (see agent_catalog), e.g. ["memory","scheduler","tasks"].
      None → default set.
    - skills: shared skills; None → default.
    - allow_user_ids: Telegram user ids allowed to talk to the bot — only ids that are
      already on YOUR allowlist (normally the operator's own id).
    Never echo the bot token back in chat."""
    return _call("POST", "/agents", json_body={
        "name": name, "bot_token": bot_token, "claude_md": claude_md, "model": model,
        "mcps": mcps, "skills": skills, "allow_user_ids": allow_user_ids or [],
        "notes": notes, "start": start,
    }, timeout=90)


@mcp.tool()
def agent_start(name: str) -> str:
    """Start a bot (and keep it supervised)."""
    return _call("POST", f"/agents/{name}/start", timeout=90)


@mcp.tool()
def agent_stop(name: str) -> str:
    """Stop a bot (it stays stopped until started again)."""
    return _call("POST", f"/agents/{name}/stop", timeout=60)


@mcp.tool()
def agent_restart(name: str, fresh: bool = False) -> str:
    """Restart a bot so config changes apply. fresh=True starts a clean conversation."""
    return _call("POST", f"/agents/{name}/restart", params={"fresh": fresh}, timeout=90)


@mcp.tool()
def agent_set_claude_md(name: str, content: str) -> str:
    """Replace a bot's CLAUDE.md (persona/instructions). Restart the bot to apply.
    Read the current one with agent_get first and edit it, don't blindly overwrite."""
    return _call("PUT", f"/agents/{name}/claude_md", json_body={"content": content})


@mcp.tool()
def agent_set_mcps(name: str, mcps: list[str]) -> str:
    """Set which catalog MCP servers a bot has (full list). Restart to apply."""
    return _call("PUT", f"/agents/{name}/mcp", json_body={"mcps": mcps})


@mcp.tool()
def agent_set_skills(name: str, skills: list[str]) -> str:
    """Set which shared skills a bot has (full list). Restart to apply."""
    return _call("PUT", f"/agents/{name}/skills", json_body={"skills": skills})


@mcp.tool()
def agent_set_config(name: str, model: Optional[str] = None,
                     notes: Optional[str] = None) -> str:
    """Change a bot's model ("sonnet" | "opus") and/or admin notes. Restart to apply model."""
    body = {k: v for k, v in {"model": model, "notes": notes}.items() if v is not None}
    return _call("PATCH", f"/agents/{name}", json_body=body)


@mcp.tool()
def agent_delete(name: str, confirm: str) -> str:
    """Delete a bot: stops it and removes it from the config (its workspace folder is
    kept on disk). Only after the operator explicitly confirmed in chat; pass
    confirm=<the bot's name>."""
    return _call("DELETE", f"/agents/{name}", params={"confirm": confirm}, timeout=60)


def main() -> None:
    sys.stderr.write(f"agentadmin MCP: agent={AGENT_ID} admin={ADMIN_URL}\n")
    mcp.run()

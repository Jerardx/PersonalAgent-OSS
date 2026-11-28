"""Delegation MCP (FastMCP, stdio). Talks to the orchestrator's /api/delegate.

Lets one bot hand a sub-task to another bot and receive the result back. The
orchestrator injects the sub-prompt into the target; the target works on it in its
own session and calls report_back; the result is then injected into the delegator's
session as a `[delegation result …]` message. Delegating requires the operator to
have enabled it for this bot. Logs only to stderr.
"""

from __future__ import annotations

import os
import sys

import httpx
from mcp.server.fastmcp import FastMCP

from services import agent_token

AGENT_ID = os.environ.get("PA_AGENT_ID", "default")
ADMIN_URL = os.environ.get("PA_ADMIN_URL", "http://127.0.0.1:8765")

mcp = FastMCP("delegate")


@mcp.tool()
def delegate(target: str, prompt: str) -> str:
    """Hand a sub-task to another bot and have its result delivered back to you.
    `target` is the other bot's name (agent id). It works on `prompt` in its own
    session, then its answer is injected into your session as a `[delegation result
    …]` message — watch for that and fold it into your reply to the user. Use this to
    pull in a specialised bot. Only works if the operator enabled delegation for you."""
    try:
        r = httpx.post(
            f"{ADMIN_URL}/api/delegate",
            json={"agent": AGENT_ID, "target": target, "prompt": prompt},
            headers=agent_token.headers(), timeout=15,
        )
        if r.status_code >= 400:
            return f"failed: {r.status_code} {r.text[:200]}"
        j = r.json()
        return (f"delegated to {target} (id={j['delegation_id']}); its result will arrive "
                f"in your session shortly as a [delegation result] message.")
    except Exception as e:
        return f"failed: {e}"


@mcp.tool()
def report_back(delegation_id: str, result: str) -> str:
    """Return the result of a task that was delegated TO you. Use the delegation_id
    from the `[delegation id=… from …]` message you received, and put your full
    answer in `result`. It is delivered back to the bot that delegated to you."""
    try:
        r = httpx.post(
            f"{ADMIN_URL}/api/delegate/report",
            json={"delegation_id": delegation_id, "result": result},
            headers=agent_token.headers(), timeout=15,
        )
        if r.status_code >= 400:
            return f"failed: {r.status_code} {r.text[:200]}"
        return f"reported back to {r.json().get('delivered_to')}."
    except Exception as e:
        return f"failed: {e}"


def main() -> None:
    sys.stderr.write(f"delegate MCP: agent={AGENT_ID} admin={ADMIN_URL}\n")
    mcp.run()

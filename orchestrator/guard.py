"""Per-agent identity binding for the agent-callable API.

The auth middleware (app.py) resolves an agent-token caller to its agent name and
stashes it on `request.state.bound_agent`. Endpoints that take an `agent`/target
in the body call `enforce_agent` so the claimed identity must match the token's
agent. Admin-session callers and the legacy shared token leave bound_agent None
(operator acting on any agent) and are unrestricted.
"""

from __future__ import annotations

from fastapi import HTTPException, Request


def bound_agent(request: Request) -> str | None:
    return getattr(request.state, "bound_agent", None)


def enforce_agent(request: Request, claimed: str) -> None:
    bound = bound_agent(request)
    if bound is not None and claimed != bound:
        raise HTTPException(403, f"token is bound to agent '{bound}', cannot act as '{claimed}'")

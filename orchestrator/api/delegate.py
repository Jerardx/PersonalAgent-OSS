"""Agent-to-agent delegation API (agent-callable).

POST /api/delegate        delegator → inject the sub-prompt into the target.
POST /api/delegate/report target → inject the result back into the delegator.

Gated by the delegator's `delegate_allow` flag. Reuses tmux_manager.inject (the
same path the scheduler uses), spawning the target if it isn't running.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from .. import config_db, delegate, tmux_manager
from ..guard import enforce_agent
from ..models import DelegateReq, ReportBackReq

router = APIRouter(prefix="/api/delegate", tags=["delegate"])


def _teams(a: dict) -> set[str]:
    return {g.strip() for g in (a.get("delegate_groups") or "").split(",") if g.strip()}


async def _inject(agent: str, text: str) -> None:
    if not tmux_manager.is_running(agent):
        await run_in_threadpool(tmux_manager.spawn, agent, True)
    await run_in_threadpool(tmux_manager.inject, agent, text)


@router.post("")
async def create_delegation(req: DelegateReq, request: Request):
    enforce_agent(request, req.agent)
    src = config_db.get_agent(req.agent)
    if not src:
        raise HTTPException(404, f"unknown agent: {req.agent}")
    src_teams = _teams(src)
    if not src_teams:
        raise HTTPException(403, f"{req.agent} is in no delegation team — add it to a team in the admin")
    if req.target == req.agent:
        raise HTTPException(400, "cannot delegate to yourself")
    tgt = config_db.get_agent(req.target)
    # bots that share a delegation team with the delegator (and are enabled) = valid targets
    reachable = sorted(
        a["name"] for a in config_db.list_agents()
        if a["name"] != req.agent and a.get("enabled") and (_teams(a) & src_teams)
    )
    if not tgt:
        raise HTTPException(404, f"unknown target: {req.target}. You can delegate to: {', '.join(reachable) or '(none)'}")
    if not (_teams(tgt) & src_teams):
        raise HTTPException(403, f"{req.agent} and {req.target} share no delegation team — put them in the same team "
                                 f"in the admin. You can delegate to: {', '.join(reachable) or '(none)'}")
    if not tgt.get("enabled"):
        raise HTTPException(409, f"target {req.target} is disabled")

    did = delegate.create(req.agent, req.target)
    msg = (
        f"[delegation id={did} from {req.agent}] {req.prompt} "
        f'— when done, call report_back(delegation_id="{did}", result="…") '
        f"to send your answer back to {req.agent}."
    )
    await _inject(req.target, msg)
    return {"delegation_id": did, "target": req.target}


@router.post("/report")
async def report_back(req: ReportBackReq, request: Request):
    d = delegate.resolve(req.delegation_id)
    if not d:
        raise HTTPException(400, "invalid or expired delegation_id")
    enforce_agent(request, d["target"])  # only the delegated-to agent may report back
    from_agent = d["from"]
    if not config_db.get_agent(from_agent):
        raise HTTPException(404, "the original delegator no longer exists")
    msg = f"[delegation result id={req.delegation_id} from {d['target']}] {req.result}"
    await _inject(from_agent, msg)
    return {"delivered_to": from_agent}

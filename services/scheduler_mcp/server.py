"""Scheduling MCP (FastMCP, stdio). Talks to the orchestrator's /api/schedules.

Launched per-agent with PA_AGENT_ID. Lets the agent put a prompt on a schedule
(cron / interval / one-shot date); the orchestrator delivers it back to this
agent when it fires. Logs only to stderr.
"""

from __future__ import annotations

import os
import sys

import httpx
from mcp.server.fastmcp import FastMCP

from services import agent_token

AGENT_ID = os.environ.get("PA_AGENT_ID", "default")
ADMIN_URL = os.environ.get("PA_ADMIN_URL", "http://127.0.0.1:8765")

mcp = FastMCP("scheduler")


@mcp.tool()
def schedule_add(
    prompt: str,
    cron: str = "",
    interval_seconds: int = 0,
    run_at: str = "",
    description: str = "",
) -> str:
    """Schedule a NEW prompt to be delivered to you later. Provide exactly one of:
    cron (5-field crontab, e.g. '0 9 * * *' for 09:00 daily), interval_seconds
    (repeat every N seconds), or run_at (ISO datetime for a one-shot). When it
    fires, `prompt` is injected into your session as if the user sent it. If the
    prompt must deliver somewhere (a Telegram reply), put the chat_id/thread_id in
    the prompt — that becomes the delivery target. To CHANGE an existing schedule,
    use schedule_update (do NOT add a duplicate)."""
    if cron:
        body = {"trigger": "cron", "cron": cron}
    elif interval_seconds:
        body = {"trigger": "interval", "seconds": int(interval_seconds)}
    elif run_at:
        body = {"trigger": "date", "date": run_at}
    else:
        return "specify exactly one of: cron, interval_seconds, run_at"
    body.update({"agent": AGENT_ID, "prompt": prompt, "description": description})
    try:
        r = httpx.post(f"{ADMIN_URL}/api/schedules", json=body, headers=agent_token.headers(), timeout=10)
        if r.status_code >= 400:
            return f"failed: {r.status_code} {r.text[:200]}"
        j = r.json()
        return f"scheduled (id={j['id']}, next={j.get('next_run')})"
    except Exception as e:
        return f"failed: {e}"


@mcp.tool()
def schedule_update(
    job_id: str,
    prompt: str = "",
    cron: str = "",
    interval_seconds: int = 0,
    run_at: str = "",
    description: str = "",
) -> str:
    """Edit an EXISTING scheduled job in place (id from schedule_list) — change its
    prompt, time, or description without recreating it. Pass only what changes;
    omitted fields keep their current value (e.g. pass just `prompt` to change what
    fires while keeping the time).

    ⚠️ Where a scheduled message gets DELIVERED can be baked into TWO places: the
    schedule's `prompt` here (often a hardcoded chat_id/thread_id), AND the skill
    that prompt runs (its files/config). When the user asks to change or verify a
    scheduled delivery/behaviour, check BOTH — read this job's prompt AND the skill,
    and fix wherever the target is set. After editing, call schedule_list to confirm
    the change took before you report 'done'."""
    try:
        r = httpx.get(f"{ADMIN_URL}/api/schedules", headers=agent_token.headers(), timeout=10)
        if r.status_code >= 400:
            return f"failed: {r.status_code} {r.text[:160]}"
        job = next((j for j in r.json() if j.get("id") == job_id and j.get("agent") == AGENT_ID), None)
        if not job:
            return f"no schedule with id={job_id} for you — use schedule_list"
        # New trigger if given; otherwise keep the current one.
        if cron:
            body = {"trigger": "cron", "cron": cron}
        elif interval_seconds:
            body = {"trigger": "interval", "seconds": int(interval_seconds)}
        elif run_at:
            body = {"trigger": "date", "date": run_at}
        else:
            kind, det = job.get("trigger_kind"), (job.get("trigger_detail") or {})
            if kind == "cron":
                body = {"trigger": "cron", "cron": " ".join(str(det.get(f, "*")) for f in
                        ("minute", "hour", "day", "month", "day_of_week"))}
            elif kind == "interval":
                body = {"trigger": "interval", "seconds": int(det.get("seconds", 0) or 0)}
            elif kind == "date":
                body = {"trigger": "date", "date": det.get("run_date")}
            else:
                return "couldn't read the current time — pass cron / interval_seconds / run_at"
        body.update({
            "agent": AGENT_ID,
            "prompt": prompt or job.get("prompt", ""),
            "description": description or job.get("name", ""),
        })
        u = httpx.put(f"{ADMIN_URL}/api/schedules/{job_id}", json=body, headers=agent_token.headers(), timeout=10)
        if u.status_code >= 400:
            return f"failed: {u.status_code} {u.text[:200]}"
        j = u.json()
        return f"updated (id={j['id']}, next={j.get('next_run')}) — confirm with schedule_list"
    except Exception as e:
        return f"failed: {e}"


@mcp.tool()
def schedule_list() -> str:
    """List your scheduled jobs (id, trigger, next run, and the start of each prompt).
    Read the prompt: a scheduled message's delivery target (chat_id/thread_id) is
    often hardcoded there. When asked where a scheduled message goes or to change it,
    check BOTH the prompt here AND the skill it runs — the target can live in either."""
    try:
        r = httpx.get(f"{ADMIN_URL}/api/schedules", headers=agent_token.headers(), timeout=10)
        jobs = [j for j in r.json() if j.get("agent") == AGENT_ID]
        if not jobs:
            return "no schedules"
        return "\n".join(
            f"- {j['id']} {j['trigger']} next={j.get('next_run')} :: {j['prompt'][:60]}"
            for j in jobs
        )
    except Exception as e:
        return f"failed: {e}"


@mcp.tool()
def schedule_remove(job_id: str) -> str:
    """Delete a scheduled job by id (get ids from schedule_list)."""
    try:
        r = httpx.delete(f"{ADMIN_URL}/api/schedules/{job_id}", headers=agent_token.headers(), timeout=10)
        if r.status_code >= 400:
            return f"failed: {r.status_code} {r.text[:160]}"
        return f"deleted {job_id}"
    except Exception as e:
        return f"failed: {e}"


@mcp.tool()
def restart_self(fresh: bool = False) -> str:
    """Restart yourself (this agent) ~3 seconds from now. Use after a change that
    only takes effect in a new session — e.g. you added a new MCP server to
    .mcp.json, or edited .claude/settings.json. IMPORTANT: reply to the user FIRST
    (send your Telegram message), then call this — your session is replaced shortly
    and you cannot continue this turn. By default the new session RESUMES this
    conversation (with the change loaded), so you keep your context. Pass
    fresh=True ONLY when the user explicitly asks for a clean context / fresh
    start — that discards the current conversation."""
    try:
        r = httpx.post(f"{ADMIN_URL}/api/agents/{AGENT_ID}/restart-self",
                       params={"fresh": fresh}, headers=agent_token.headers(), timeout=10)
        if r.status_code >= 400:
            return f"failed: {r.status_code} {r.text[:160]}"
        mode = "a FRESH session (clean context)" if fresh else "a resumed session (context kept)"
        return f"restart scheduled in ~3s into {mode} — your reply should already be sent"
    except Exception as e:
        return f"failed: {e}"


def main() -> None:
    sys.stderr.write(f"scheduler MCP: agent={AGENT_ID} admin={ADMIN_URL}\n")
    mcp.run()

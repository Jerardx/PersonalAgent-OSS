"""Tasks MCP (FastMCP, stdio). Talks to the orchestrator's /api/tasks.

Durable per-agent task list with a note journal. The same tasks appear on the
operator's admin Kanban board (both write through the orchestrator). Use tasks
for multi-step / multi-day work that must survive across sessions — unlike a
scheduled prompt (a one-off line) or memory (fuzzy recall), a task carries an
explicit status and a progress journal. Logs only to stderr.
"""

from __future__ import annotations

import os
import sys

import httpx
from mcp.server.fastmcp import FastMCP

from services import agent_token

AGENT_ID = os.environ.get("PA_AGENT_ID", "default")
ADMIN_URL = os.environ.get("PA_ADMIN_URL", "http://127.0.0.1:8765")

mcp = FastMCP("tasks")


@mcp.tool()
def task_create(title: str, detail: str = "", due: str = "") -> str:
    """Create a durable task you can return to across sessions (it also appears on
    the operator's Kanban board). Status starts 'open'. `due` is an optional ISO
    date. Use this for anything multi-step or with a deadline."""
    try:
        r = httpx.post(
            f"{ADMIN_URL}/api/tasks",
            json={"agent": AGENT_ID, "title": title, "detail": detail, "due": due},
            headers=agent_token.headers(),
            timeout=10,
        )
        if r.status_code >= 400:
            return f"failed: {r.status_code} {r.text[:160]}"
        j = r.json()
        return f"created task id={j['id']}: {j['title']}"
    except Exception as e:
        return f"failed: {e}"


@mcp.tool()
def task_list(include_done: bool = False) -> str:
    """List your tasks (open ones by default; pass include_done=true for all).
    Use task_get(id) for a task's full detail + note journal."""
    try:
        r = httpx.get(
            f"{ADMIN_URL}/api/tasks",
            params={"agent": AGENT_ID, "include_done": str(include_done).lower()},
            headers=agent_token.headers(),
            timeout=10,
        )
        if r.status_code >= 400:
            return f"failed: {r.status_code} {r.text[:160]}"
        items = r.json()
        if not items:
            return "no tasks"
        return "\n".join(f"- [{t['id']}] ({t['status']}) {t['title']}" for t in items)
    except Exception as e:
        return f"failed: {e}"


@mcp.tool()
def task_get(task_id: int) -> str:
    """Full task: fields + the note journal (what happened on prior runs). Read
    this when resuming a recurring or multi-day task before doing more work."""
    try:
        r = httpx.get(f"{ADMIN_URL}/api/tasks/{task_id}", headers=agent_token.headers(), timeout=10)
        if r.status_code >= 400:
            return f"failed: {r.status_code} {r.text[:160]}"
        t = r.json()
        notes = "\n".join(f"  · {n['ts']}: {n['note']}" for n in t.get("notes", [])) or "  (no notes)"
        return (
            f"[{t['id']}] {t['title']}\n"
            f"status: {t['status']}   due: {t['due'] or '-'}   agent: {t['agent_id']}\n"
            f"detail: {t['detail'] or '-'}\n"
            f"notes:\n{notes}"
        )
    except Exception as e:
        return f"failed: {e}"


@mcp.tool()
def task_update(task_id: int, status: str = "", detail: str = "", due: str = "", title: str = "") -> str:
    """Update a task. `status` is one of: open, in_progress, blocked, review, done.
    When YOU finish a task, set status='review' (NOT 'done') so the operator can
    verify it — the operator moves it to 'done'. Only the fields you pass change."""
    body = {k: v for k, v in {"status": status, "detail": detail, "due": due, "title": title}.items() if v}
    if not body:
        return "nothing to update (pass status / detail / due / title)"
    try:
        r = httpx.patch(f"{ADMIN_URL}/api/tasks/{task_id}", json=body, headers=agent_token.headers(), timeout=10)
        if r.status_code >= 400:
            return f"failed: {r.status_code} {r.text[:160]}"
        return f"updated task {task_id}"
    except Exception as e:
        return f"failed: {e}"


@mcp.tool()
def task_note(task_id: int, note: str) -> str:
    """Append a progress note to a task's journal (what you did, what's left, any
    blockers). This is the continuity a recurring task relies on."""
    try:
        r = httpx.post(f"{ADMIN_URL}/api/tasks/{task_id}/note", json={"note": note}, headers=agent_token.headers(), timeout=10)
        if r.status_code >= 400:
            return f"failed: {r.status_code} {r.text[:160]}"
        return f"noted on task {task_id}"
    except Exception as e:
        return f"failed: {e}"


def main() -> None:
    sys.stderr.write(f"tasks MCP: agent={AGENT_ID} admin={ADMIN_URL}\n")
    mcp.run()

"""Tasks API — durable per-agent task store behind the admin Kanban board and the
agents' tasks MCP. Both write through here, so the board and the bots share state.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from .. import config_db, tasks_db
from ..guard import enforce_agent
from ..models import TaskCreate, TaskNoteReq, TaskUpdate

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def _owned_task(task_id: int, request: Request) -> dict:
    """Fetch a task or 404; if the caller is a per-agent token, require it own the
    task (the board operator, bound_agent=None, may touch any task)."""
    t = tasks_db.get_task(task_id)
    if not t:
        raise HTTPException(404, "task not found")
    enforce_agent(request, t["agent_id"])
    return t


@router.get("")
def list_tasks(agent: Optional[str] = None, include_done: bool = True):
    return tasks_db.list_tasks(agent, include_done)


@router.post("", status_code=201)
def create_task(req: TaskCreate, request: Request):
    enforce_agent(request, req.agent)
    if not req.title.strip():
        raise HTTPException(400, "title required")
    if not config_db.get_agent(req.agent):
        raise HTTPException(404, f"unknown agent: {req.agent}")
    return tasks_db.create_task(
        req.agent, req.title.strip(), detail=req.detail, due=req.due,
        status=req.status, chat_id=req.chat_id, thread_id=req.thread_id,
    )


@router.get("/{task_id}")
def get_task(task_id: int):
    t = tasks_db.get_task(task_id)
    if not t:
        raise HTTPException(404, "task not found")
    return t


@router.patch("/{task_id}")
def update_task(task_id: int, req: TaskUpdate, request: Request):
    _owned_task(task_id, request)
    t = tasks_db.update_task(task_id, **req.model_dump(exclude_none=True))
    if not t:
        raise HTTPException(404, "task not found")
    return t


@router.post("/{task_id}/note")
def add_note(task_id: int, req: TaskNoteReq, request: Request):
    _owned_task(task_id, request)
    if not req.note.strip():
        raise HTTPException(400, "note required")
    t = tasks_db.add_note(task_id, req.note.strip())
    if not t:
        raise HTTPException(404, "task not found")
    return t


@router.delete("/{task_id}")
def delete_task(task_id: int, request: Request):
    _owned_task(task_id, request)
    if not tasks_db.delete_task(task_id):
        raise HTTPException(404, "task not found")
    return {"deleted": task_id}

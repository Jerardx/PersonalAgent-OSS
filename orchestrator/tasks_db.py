"""SQLite task store: durable per-agent tasks + an append-only note journal.

Owned by the orchestrator (shared/tasks.db). Both the admin Kanban board and the
agents' tasks MCP read/write through the orchestrator's /api/tasks, so the data
is shared. Plain sqlite3, mirrors config_db (0600, WAL, busy_timeout).
"""

from __future__ import annotations

import os
import sqlite3
import time
from typing import Any, Optional

from .paths import SHARED_DIR, TASKS_DB

STATUSES = ("open", "in_progress", "blocked", "review", "done")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def connect() -> sqlite3.Connection:
    SHARED_DIR.mkdir(parents=True, exist_ok=True)
    fresh = not TASKS_DB.exists()
    conn = sqlite3.connect(TASKS_DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    if fresh:
        try:
            os.chmod(TASKS_DB, 0o600)
        except OSError:
            pass
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id         INTEGER PRIMARY KEY,
                agent_id   TEXT NOT NULL,
                title      TEXT NOT NULL,
                status     TEXT NOT NULL DEFAULT 'open',
                detail     TEXT NOT NULL DEFAULT '',
                due        TEXT NOT NULL DEFAULT '',
                chat_id    TEXT NOT NULL DEFAULT '',
                thread_id  TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_tasks_agent ON tasks(agent_id, status);
            CREATE TABLE IF NOT EXISTS task_notes (
                id      INTEGER PRIMARY KEY,
                task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
                ts      TEXT NOT NULL,
                note    TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_notes_task ON task_notes(task_id, ts);
            """
        )
    try:
        os.chmod(TASKS_DB, 0o600)
    except OSError:
        pass


def _norm_status(s: Optional[str]) -> str:
    return s if s in STATUSES else "open"


def create_task(agent_id: str, title: str, *, detail: str = "", due: str = "",
                status: str = "open", chat_id: str = "", thread_id: str = "") -> dict:
    now = _now()
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO tasks(agent_id, title, status, detail, due, chat_id, thread_id, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (agent_id, title, _norm_status(status), detail, due, chat_id, thread_id, now, now),
        )
        tid = int(cur.lastrowid)
    return get_task(tid)  # type: ignore[return-value]


def list_tasks(agent: Optional[str] = None, include_done: bool = True) -> list[dict]:
    q = "SELECT * FROM tasks"
    cond: list[str] = []
    params: list[Any] = []
    if agent:
        cond.append("agent_id = ?")
        params.append(agent)
    if not include_done:
        cond.append("status != 'done'")
    if cond:
        q += " WHERE " + " AND ".join(cond)
    q += " ORDER BY updated_at DESC"
    with connect() as conn:
        rows = conn.execute(q, params).fetchall()
    return [dict(r) for r in rows]


def get_task(task_id: int) -> Optional[dict]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return None
        notes = conn.execute(
            "SELECT id, ts, note FROM task_notes WHERE task_id = ? ORDER BY ts", (task_id,)
        ).fetchall()
    out = dict(row)
    out["notes"] = [dict(n) for n in notes]
    return out


def update_task(task_id: int, **fields: Any) -> Optional[dict]:
    allowed = {"title", "status", "detail", "due", "chat_id", "thread_id"}
    sets = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if "status" in sets:
        sets["status"] = _norm_status(sets["status"])
    if not sets:
        return get_task(task_id)
    cols = ", ".join(f"{k} = ?" for k in sets)
    with connect() as conn:
        cur = conn.execute(
            f"UPDATE tasks SET {cols}, updated_at = ? WHERE id = ?",
            (*sets.values(), _now(), task_id),
        )
        if cur.rowcount == 0:
            return None
    return get_task(task_id)


def add_note(task_id: int, note: str) -> Optional[dict]:
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,)).fetchone():
            return None
        conn.execute("INSERT INTO task_notes(task_id, ts, note) VALUES (?, ?, ?)",
                     (task_id, _now(), note))
        conn.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (_now(), task_id))
    return get_task(task_id)


def delete_task(task_id: int) -> bool:
    with connect() as conn:
        cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return cur.rowcount > 0

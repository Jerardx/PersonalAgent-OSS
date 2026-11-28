"""Shared helper: the agent API token used by per-agent MCP servers to authenticate
to the orchestrator's agent-callable endpoints (/api/tasks, /api/schedules,
restart-self). Read straight from config.db (the orchestrator owns it); never put
it in a tracked file. Returns {} when unset so a pre-auth orchestrator still works.

Prefers this agent's per-agent token (agents.agent_token, keyed by PA_AGENT_ID) so
the orchestrator can bind the request to this agent; falls back to the legacy
shared settings token for an un-migrated DB.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

_SHARED = Path(os.environ.get("PA_SHARED_DIR") or Path(__file__).resolve().parents[1] / "shared")
_CONFIG_DB = _SHARED / "config.db"


def token() -> str:
    aid = os.environ.get("PA_AGENT_ID", "")
    try:
        c = sqlite3.connect(f"file:{_CONFIG_DB}?mode=ro", uri=True)
    except sqlite3.Error:
        return ""
    try:
        if aid:
            try:
                row = c.execute(
                    "SELECT agent_token FROM agents WHERE name = ?", (aid,)
                ).fetchone()
                if row and row[0]:
                    return row[0]
            except sqlite3.Error:
                pass  # agent_token column may not exist yet on an un-migrated DB
        row = c.execute("SELECT value FROM settings WHERE key = 'agent_api_token'").fetchone()
        return row[0] if row and row[0] else ""
    except sqlite3.Error:
        return ""
    finally:
        c.close()


def headers() -> dict[str, str]:
    t = token()
    return {"Authorization": f"Bearer {t}"} if t else {}

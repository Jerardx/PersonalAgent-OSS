"""Rename an agent, preserving ALL of its data.

The agent name is the primary key everywhere — workspace dir, tmux session,
config.db row, memory/tasks agent_id, scheduler job args, the per-agent token and
account assignments (which live on the agent row), and PA_AGENT_ID in .mcp.json.
This migrates every one of them so nothing is lost (chat history, tasks, schedules,
connectors, allowlist, token — all carry over).

Run with the orchestrator STOPPED (so its monitor doesn't spawn the half-renamed
agent and its scheduler doesn't touch scheduler.db mid-migration):

    python -m orchestrator.rename <old> <new>

The Telegram bot itself is unchanged — same token, @username, chats, allowlist.
Only the internal id/workspace move. Restart the orchestrator afterwards.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys

from . import provision, tmux_manager
from .paths import (
    AGENTS_DIR, CONFIG_DB, SCHEDULER_DB, SHARED_DIR, TASKS_DB, agent_dir,
)

MEMORY_DB = SHARED_DIR / "memory.db"


# ---- per-store migrations (each takes explicit paths so they're testable) ----

def migrate_config(old: str, new: str, db=CONFIG_DB) -> None:
    if not db.exists():
        return
    c = sqlite3.connect(db)
    c.execute("PRAGMA busy_timeout=5000")
    try:
        c.execute("UPDATE agents SET name = ? WHERE name = ?", (new, old))
        # transient OAuth pending rows may reference the agent
        for tbl in ("google_oauth_pending", "whoop_oauth_pending"):
            try:
                c.execute(f"UPDATE {tbl} SET agent_id = ? WHERE agent_id = ?", (new, old))
            except sqlite3.OperationalError:
                pass  # table may not exist on older DBs
        c.commit()
    finally:
        c.close()


def migrate_memory(old: str, new: str, db=MEMORY_DB) -> tuple[int, int]:
    """Re-key messages + vec_messages. vec_messages.agent_id is a vec0 PARTITION KEY
    (can't be UPDATEd in place), so we read the rows, delete them, and re-insert
    under the new agent — embeddings preserved byte-for-byte. Returns (msgs, vecs)."""
    if not db.exists():
        return (0, 0)
    import sqlite_vec
    c = sqlite3.connect(db)
    c.execute("PRAGMA busy_timeout=5000")
    c.enable_load_extension(True)
    sqlite_vec.load(c)
    c.enable_load_extension(False)
    try:
        n_msg = c.execute("UPDATE messages SET agent_id = ? WHERE agent_id = ?",
                          (new, old)).rowcount
        vec_rows = c.execute(
            "SELECT message_id, ts, embedding FROM vec_messages WHERE agent_id = ?",
            (old,)).fetchall()
        if vec_rows:
            c.execute("DELETE FROM vec_messages WHERE agent_id = ?", (old,))
            c.executemany(
                "INSERT INTO vec_messages(message_id, agent_id, ts, embedding) "
                "VALUES (?, ?, ?, ?)",
                [(mid, new, ts, emb) for (mid, ts, emb) in vec_rows])
        c.commit()
        return (n_msg, len(vec_rows))
    finally:
        c.close()


def migrate_tasks(old: str, new: str, db=TASKS_DB) -> int:
    if not db.exists():
        return 0
    c = sqlite3.connect(db)
    c.execute("PRAGMA busy_timeout=5000")
    try:
        n = c.execute("UPDATE tasks SET agent_id = ? WHERE agent_id = ?",
                      (new, old)).rowcount
        c.commit()
        return n
    finally:
        c.close()


def migrate_scheduler(old: str, new: str, db=SCHEDULER_DB) -> int:
    """Re-point each APScheduler job whose first arg is the old agent name."""
    if not db.exists():
        return 0
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
    sched = BackgroundScheduler(
        jobstores={"default": SQLAlchemyJobStore(url=f"sqlite:///{db}")})
    sched.start(paused=True)  # connect the jobstore without firing anything
    n = 0
    try:
        for job in sched.get_jobs():
            if job.args and job.args[0] == old:
                sched.modify_job(job.id, args=[new, *list(job.args[1:])])
                n += 1
    finally:
        sched.shutdown(wait=False)
    return n


def move_workspace(old: str, new: str) -> None:
    """Rename agents/<old> → agents/<new>, rewrite PA_AGENT_ID in .mcp.json, and fix
    any baked-in absolute paths (agents/<old>/ → agents/<new>/) in the workspace's
    config files (e.g. settings.json's GOOGLE_WORKSPACE_CLI_CONFIG_DIR). start.command
    derives AGENT_NAME from the dir basename, so the name itself needs no edit."""
    src, dst = agent_dir(old), agent_dir(new)
    if not src.exists():
        return
    shutil.move(str(src), str(dst))

    mcp = dst / ".mcp.json"
    if mcp.exists():
        data = json.loads(mcp.read_text())
        for spec in data.get("mcpServers", {}).values():
            env = spec.get("env")
            if isinstance(env, dict) and env.get("PA_AGENT_ID") == old:
                env["PA_AGENT_ID"] = new
        mcp.write_text(json.dumps(data, indent=2) + "\n")

    # Fix stale absolute workspace paths in config files (NOT runtime dirs).
    needle, repl = f"agents/{old}/", f"agents/{new}/"
    targets = [dst / ".claude" / "settings.json", dst / "CLAUDE.md", dst / "start.command"]
    scripts = dst / "scripts"
    if scripts.is_dir():
        targets += [p for p in scripts.rglob("*") if p.is_file()]
    for p in targets:
        if not p.exists():
            continue
        try:
            txt = p.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        if needle in txt:
            p.write_text(txt.replace(needle, repl))


# ---- orchestration ---------------------------------------------------------

def rename(old: str, new: str) -> dict:
    if not provision.valid_name(new):
        raise ValueError(f"invalid new name '{new}' (must match ^[a-z0-9][a-z0-9_-]{{0,30}}$)")
    from . import config_db
    if not config_db.get_agent(old):
        raise ValueError(f"agent '{old}' does not exist")
    if config_db.get_agent(new) or agent_dir(new).exists():
        raise ValueError(f"target name '{new}' already exists (config row or workspace)")

    tmux_manager.stop(old)  # ensure the old session isn't writing during the move

    report = {
        "memory": migrate_memory(old, new),
        "tasks": migrate_tasks(old, new),
        "schedules": migrate_scheduler(old, new),
    }
    # Move the workspace BEFORE flipping the config name, so the renamed config row
    # never points at a not-yet-existing workspace (the monitor spawns by config).
    move_workspace(old, new)
    migrate_config(old, new)   # commit point: the agent is now 'new' everywhere
    return report


def main(argv: list[str] | None = None) -> None:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) != 2:
        print("usage: python -m orchestrator.rename <old> <new>")
        raise SystemExit(2)
    old, new = args
    rep = rename(old, new)
    print(f"renamed '{old}' → '{new}'")
    print(f"  memory:    {rep['memory'][0]} messages, {rep['memory'][1]} embeddings")
    print(f"  tasks:     {rep['tasks']}")
    print(f"  schedules: {rep['schedules']}")
    print("  workspace: moved + PA_AGENT_ID rewritten")
    print("Now restart the orchestrator; the monitor will spawn the renamed agent.")


if __name__ == "__main__":
    main()

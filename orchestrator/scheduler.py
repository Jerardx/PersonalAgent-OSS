"""Scheduling via APScheduler (BackgroundScheduler + SQLite jobstore).

Jobs persist in shared/scheduler.db and survive orchestrator restarts. A job
fires `fire_prompt(agent, prompt)` which injects the prompt into the agent's
live session (restarting it first if needed). Agents add jobs through the
schedules API (via their schedule MCP tool); the operator can list/pause/
resume/delete them in the admin.
"""

from __future__ import annotations

import os
import time
from typing import Any, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger

from . import tmux_manager
from .paths import SCHEDULER_DB, SHARED_DIR

_scheduler: Optional[BackgroundScheduler] = None


def fire_prompt(agent: str, prompt: str) -> None:
    """Job action: deliver a scheduled prompt to an agent's session. Must stay a
    top-level importable function — the SQLAlchemy jobstore references it by path."""
    try:
        if not tmux_manager.is_running(agent):
            tmux_manager.spawn(agent, wait=True)
        ok = tmux_manager.inject(agent, prompt)
        print(f"[scheduler] fire agent={agent} ok={ok} prompt={prompt[:60]!r}", flush=True)
    except Exception as e:  # never let a job crash the scheduler thread
        print(f"[scheduler] fire failed agent={agent}: {e}", flush=True)


def start() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    SHARED_DIR.mkdir(parents=True, exist_ok=True)
    _scheduler = BackgroundScheduler(
        jobstores={"default": SQLAlchemyJobStore(url=f"sqlite:///{SCHEDULER_DB}")},
        job_defaults={"coalesce": True, "misfire_grace_time": 3600, "max_instances": 1},
    )
    _scheduler.start()
    # APScheduler's jobstore creates scheduler.db world-readable (0644); job rows
    # hold full prompt text. Tighten it to match config.db/memory.db (0600).
    try:
        os.chmod(SCHEDULER_DB, 0o600)
    except OSError:
        pass


def shutdown() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def _sched() -> BackgroundScheduler:
    if _scheduler is None:
        raise RuntimeError("scheduler not started")
    return _scheduler


def _build_trigger(trigger: str, args: dict[str, Any]):
    if trigger == "cron":
        return CronTrigger.from_crontab(args["cron"])
    if trigger == "interval":
        return IntervalTrigger(seconds=int(args["seconds"]))
    if trigger == "date":
        return DateTrigger(run_date=args["date"])
    raise ValueError(f"unknown trigger: {trigger}")


def _trigger_info(trig) -> tuple[str, dict[str, Any]]:
    """Structured trigger info so the UI can render human text + repopulate the
    edit form (no parsing of the trigger's repr string)."""
    if isinstance(trig, CronTrigger):
        return "cron", {f.name: str(f) for f in trig.fields}
    if isinstance(trig, IntervalTrigger):
        return "interval", {"seconds": int(trig.interval.total_seconds())}
    if isinstance(trig, DateTrigger):
        return "date", {"run_date": trig.run_date.isoformat() if trig.run_date else None}
    return "unknown", {}


def add_job(agent: str, prompt: str, trigger: str, trigger_args: dict[str, Any],
            description: str = "") -> dict[str, Any]:
    name = description or f"{trigger}: {prompt[:40]}"
    job = _sched().add_job(
        fire_prompt,
        _build_trigger(trigger, trigger_args),
        args=[agent, prompt],
        name=name,
        replace_existing=False,
    )
    return job_view(job)


def update_job(job_id: str, agent: str, prompt: str, trigger: str,
               trigger_args: dict[str, Any], description: str = "") -> dict[str, Any]:
    s = _sched()
    s.reschedule_job(job_id, trigger=_build_trigger(trigger, trigger_args))
    s.modify_job(job_id, args=[agent, prompt], name=description or f"{trigger}: {prompt[:40]}")
    return job_view(s.get_job(job_id))


def list_jobs() -> list[dict[str, Any]]:
    return [job_view(j) for j in _sched().get_jobs()]


def pause(job_id: str) -> None:
    _sched().pause_job(job_id)


def resume(job_id: str) -> None:
    _sched().resume_job(job_id)


def remove(job_id: str) -> None:
    _sched().remove_job(job_id)


def job_agent(job_id: str) -> str:
    """The agent a job belongs to (args[0]), or '' if the job is gone. Used to bind
    pause/resume/delete to a per-agent caller."""
    j = _sched().get_job(job_id)
    return (j.args[0] if j and j.args else "")


def job_view(job) -> dict[str, Any]:
    agent = job.args[0] if job.args else ""
    prompt = job.args[1] if len(job.args) > 1 else ""
    nrt = job.next_run_time
    kind, detail = _trigger_info(job.trigger)
    return {
        "id": job.id,
        "name": job.name,
        "agent": agent,
        "prompt": prompt,
        "trigger": str(job.trigger),
        "trigger_kind": kind,
        "trigger_detail": detail,
        "paused": nrt is None,
        "next_run": nrt.isoformat() if nrt else None,
    }

"""Schedules API (APScheduler). Used by the admin and by agents' schedule tool."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from .. import config_db, scheduler
from ..guard import enforce_agent
from ..models import ScheduleCreate

router = APIRouter(prefix="/api/schedules", tags=["schedules"])


@router.get("")
def list_schedules():
    return scheduler.list_jobs()


def _targs(req: ScheduleCreate) -> dict:
    if req.trigger == "cron":
        if not req.cron:
            raise HTTPException(400, "cron expression required")
        return {"cron": req.cron}
    if req.trigger == "interval":
        if not req.seconds or req.seconds < 1:
            raise HTTPException(400, "seconds (>=1) required")
        return {"seconds": req.seconds}
    if not req.date:
        raise HTTPException(400, "date (ISO) required")
    return {"date": req.date}


@router.post("", status_code=201)
def add_schedule(req: ScheduleCreate, request: Request):
    enforce_agent(request, req.agent)
    if not config_db.get_agent(req.agent):
        raise HTTPException(404, f"unknown agent: {req.agent}")
    try:
        return scheduler.add_job(req.agent, req.prompt, req.trigger, _targs(req), req.description)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, str(e))


@router.put("/{job_id}")
def update_schedule(job_id: str, req: ScheduleCreate, request: Request):
    enforce_agent(request, req.agent)
    if not config_db.get_agent(req.agent):
        raise HTTPException(404, f"unknown agent: {req.agent}")
    try:
        return scheduler.update_job(job_id, req.agent, req.prompt, req.trigger, _targs(req), req.description)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, str(e))


@router.post("/{job_id}/pause")
def pause(job_id: str, request: Request):
    enforce_agent(request, scheduler.job_agent(job_id))
    try:
        scheduler.pause(job_id)
        return {"paused": job_id}
    except Exception as e:
        raise HTTPException(404, str(e))


@router.post("/{job_id}/resume")
def resume(job_id: str, request: Request):
    enforce_agent(request, scheduler.job_agent(job_id))
    try:
        scheduler.resume(job_id)
        return {"resumed": job_id}
    except Exception as e:
        raise HTTPException(404, str(e))


@router.delete("/{job_id}")
def delete(job_id: str, request: Request):
    enforce_agent(request, scheduler.job_agent(job_id))
    try:
        scheduler.remove(job_id)
        return {"deleted": job_id}
    except Exception as e:
        raise HTTPException(404, str(e))

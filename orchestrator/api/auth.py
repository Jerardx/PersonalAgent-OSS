"""Auth API: login + status. The first password is set from the terminal
(`python -m orchestrator.adminpw`), so there is no open "create password"
endpoint to abuse. Logout is client-side (drop the token).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from .. import auth
from ..models import LoginReq

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _bearer(request: Request) -> str:
    h = request.headers.get("authorization", "")
    return h[7:].strip() if h.lower().startswith("bearer ") else ""


@router.get("/status")
def status(request: Request):
    return {"password_set": auth.password_set(), "authed": auth.verify_session(_bearer(request))}


@router.post("/login")
def login(req: LoginReq):
    if not auth.password_set():
        raise HTTPException(409, "no admin password set — run `python -m orchestrator.adminpw`")
    if not auth.verify_password(req.password):
        raise HTTPException(401, "wrong password")
    token, exp = auth.issue_session(req.remember)
    return {"token": token, "expires": exp}


@router.post("/logout")
def logout():
    return {"ok": True}

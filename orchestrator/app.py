"""PersonalAgent admin/orchestrator — FastAPI app.

Localhost-only control plane: manage Telegram bots/agents, allowlists, models,
permission modes, CLAUDE.md, and (later) schedules + memory + userbot. Serves
the React SPA build from web/dist when present.
"""

from __future__ import annotations

import html
import json
import time
from collections import deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.concurrency import run_in_threadpool

from . import auth, config_db, monitor, provision, scheduler, tasks_db
from .api import agents, schedules, settings, tasks, userbot
from .api import auth as auth_api, delegate as delegate_api, google as google_api, whoop as whoop_api
from .api import agentadmin as agentadmin_api
from .paths import REPO_ROOT, agent_dir


@asynccontextmanager
async def lifespan(app: FastAPI):
    config_db.init_db()
    tasks_db.init_db()
    auth.ensure_secrets()  # session-signing secret + agent API token
    scheduler.start()  # APScheduler (persistent SQLite jobstore)
    monitor.start()  # crash-recovery: keep enabled agents running
    yield
    monitor.stop()
    scheduler.shutdown()


app = FastAPI(title="PersonalAgent Admin", version="0.1.0", lifespan=lifespan)

# Allow the Vite dev server (npm run dev on :5173) to call the API in dev.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# Auth + host guard: every /api route except health and /api/auth/* needs a valid
# admin session token; the agent-callable endpoints (tasks/schedules/restart-self)
# also accept the agent token. The Host allowlist defeats DNS-rebinding.
@app.middleware("http")
async def _require_auth(request: Request, call_next):
    path = request.url.path
    if request.method == "OPTIONS" or not path.startswith("/api/"):
        return await call_next(request)
    host = (request.headers.get("host") or "").split(":")[0]
    if host and host not in ("127.0.0.1", "localhost"):
        return JSONResponse({"detail": "host not allowed"}, status_code=403)
    if path == "/api/health" or path.startswith("/api/auth/"):
        return await call_next(request)
    hdr = request.headers.get("authorization", "")
    tok = hdr[7:].strip() if hdr.lower().startswith("bearer ") else ""
    request.state.bound_agent = None  # operator/admin (or legacy shared token) by default
    ok = auth.verify_session(tok)
    if not ok and (path.startswith("/api/tasks") or path.startswith("/api/schedules")
                   or path.startswith("/api/delegate") or path.endswith("/restart-self")
                   or path == "/api/whoop/agent/connect/start"
                   or path == "/api/google/agent/connect/start"):
        # Prefer a per-agent token (binds the request to that agent); fall back to
        # the shared token (unbound) so the system keeps working pre-migration.
        who = auth.agent_for_token(tok)
        if who:
            ok = True
            request.state.bound_agent = who
        elif auth.verify_agent_token(tok):
            ok = True
    if not ok and path.startswith("/api/agentadmin"):
        # Agent-admin is per-agent-token ONLY (no shared-token fallback); the router
        # then checks that bot's operator-set agent_admin_allow flag.
        who = auth.agent_for_token(tok)
        if who:
            ok = True
            request.state.bound_agent = who
    if not ok:
        return JSONResponse({"detail": "authentication required"}, status_code=401)
    return await call_next(request)


app.include_router(auth_api.router)
app.include_router(agents.router)
app.include_router(settings.router)
app.include_router(schedules.router)
app.include_router(tasks.router)
app.include_router(delegate_api.router)
app.include_router(userbot.router)
app.include_router(google_api.router)
app.include_router(whoop_api.router)
app.include_router(agentadmin_api.router)


@app.get("/api/health")
def health():
    return {"ok": True, "service": "personalagent-admin"}


@app.get("/api/skills")
def list_skills():
    """Skill-pack catalog: each shared skill + which agents have it enabled."""
    agents = config_db.list_agents()
    out = []
    for s in provision.available_skills():
        on = [
            a["name"] for a in agents
            if s["name"] in [x.strip() for x in (a.get("enabled_skills") or "").split(",")]
        ]
        out.append({**s, "agents": on})
    return out


@app.get("/api/mcp")
def list_mcp():
    """Per-agent MCP servers + the installable catalog, with token-weight estimates."""
    out = []
    for a in config_db.list_agents():
        name = a["name"]
        current = provision.read_agent_mcp(name)
        servers = []
        total = 0
        for m, spec in provision.MCP_CATALOG.items():
            on = m in current
            if on:
                total += spec.get("weight", 0)
            servers.append({"name": m, "enabled": on, "known": True,
                            "weight": spec.get("weight", 0), "desc": spec.get("desc", "")})
        for m, cfg in current.items():
            if m not in provision.MCP_CATALOG:
                servers.append({"name": m, "enabled": True, "known": False, "weight": 0,
                                "desc": "(custom — edit .mcp.json directly)",
                                "command": cfg.get("command", ""), "args": cfg.get("args", [])})
        out.append({"agent": name, "servers": servers, "total_weight": total})
    return out


# Lightweight rate limit for the PUBLIC /oauth/* callbacks (exposed via the tunnel).
# The real security is the one-shot 32-byte `state`; this just caps abuse/DoS. Keyed
# on the real client IP (X-Forwarded-For first hop behind ngrok), plus a global cap.
_oauth_hits: dict[str, deque] = {}
_oauth_all: deque = deque()
_OAUTH_PER_KEY = 30      # hits per key per window
_OAUTH_GLOBAL = 300      # hits across all keys per window
_OAUTH_WINDOW = 300.0    # 5 minutes


def _oauth_rate_ok(request: Request) -> bool:
    xff = request.headers.get("x-forwarded-for", "")
    key = (xff.split(",")[0].strip() if xff else "") or (request.client.host if request.client else "?")
    now = time.time()
    for dq in (_oauth_all, _oauth_hits.setdefault(key, deque())):
        while dq and now - dq[0] > _OAUTH_WINDOW:
            dq.popleft()
    if len(_oauth_all) >= _OAUTH_GLOBAL or len(_oauth_hits[key]) >= _OAUTH_PER_KEY:
        return False
    _oauth_all.append(now)
    _oauth_hits[key].append(now)
    return True


def _callback_html(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(
        f"<!doctype html><meta charset=utf-8><title>{title}</title>"
        "<style>body{font-family:-apple-system,system-ui,sans-serif;max-width:34rem;margin:4rem auto;"
        "padding:0 1.5rem;color:#222}h2{margin:0 0 .5rem}.ok{color:#137333}.err{color:#c5221f}</style>"
        f"{body}<p style=color:#888>Можно закрыть эту вкладку.</p>"
    )


# Public Google OAuth callback. NOT under /api/ (so it bypasses the admin-auth
# middleware — Google's redirect carries no session token). Security is the
# one-shot, expiring `state` row consumed here. For the admin flow this is a
# loopback (127.0.0.1); a future tunnel-backed agent flow adds extra hardening.
@app.get("/oauth/google/callback")
async def google_oauth_callback(request: Request):
    if not _oauth_rate_ok(request):
        return _callback_html("Google", "<h2 class=err>Слишком много запросов</h2><p>Попробуй позже.</p>")
    params = request.query_params
    if params.get("error"):
        return _callback_html("Google — ошибка",
                              f"<h2 class=err>Доступ не выдан</h2><p>{html.escape(params.get('error', ''))}</p>")
    code = params.get("code", "")
    state = params.get("state", "")
    pend = config_db.consume_google_pending(state) if state else None
    if not code or not pend:
        return _callback_html("Google — ссылка устарела",
                              "<h2 class=err>Ссылка недействительна или истекла</h2>"
                              "<p>Начни подключение заново в админке.</p>")
    try:
        from services.google import client as gc
        scopes = [s for s in (pend["scopes"] or "").split(",") if s]
        meta = await run_in_threadpool(gc.exchange_code, scopes, code)
    except Exception as e:  # noqa: BLE001 — surface a friendly (escaped) page
        return _callback_html("Google — не удалось",
                              f"<h2 class=err>Не удалось завершить подключение</h2><p>{html.escape(str(e))}</p>")
    via = "agent" if pend["agent_id"] else "admin"
    # write capability tracks the granted scopes (a read-only preset → write off),
    # so a readonly account fails the write gate cleanly instead of a Google 403.
    granted = meta["scopes"] or ""
    can_write = any(s in granted for s in ("gmail.send", "gmail.modify", "calendar.events"))
    config_db.upsert_google_account(
        meta["account_id"], meta["email"], meta["display_name"], meta["scopes"],
        connected_via=via, connected_by=pend["agent_id"], write_enabled=int(can_write),
    )
    # agent-initiated connect auto-assigns to the initiating bot (dormant until
    # the agent flow ships; admin connects leave agent_id empty → operator assigns).
    if pend["agent_id"]:
        a = config_db.get_agent(pend["agent_id"])
        if a:
            ids = [x.strip() for x in (a.get("google_accounts") or "").split(",") if x.strip()]
            if meta["account_id"] not in ids:
                ids.append(meta["account_id"])
                config_db.update_agent(pend["agent_id"], google_accounts=",".join(ids))
    return _callback_html("Google подключён",
                          f"<h2 class=ok>Аккаунт подключён</h2><p>{html.escape(meta['email'])}</p>")


# Public WHOOP OAuth callback. Like the Google one: NOT under /api/ (Google/WHOOP
# redirects carry no session token); security is the one-shot, expiring `state`.
@app.get("/oauth/whoop/callback")
async def whoop_oauth_callback(request: Request):
    if not _oauth_rate_ok(request):
        return _callback_html("WHOOP", "<h2 class=err>Слишком много запросов</h2><p>Попробуй позже.</p>")
    params = request.query_params
    if params.get("error"):
        return _callback_html("WHOOP — ошибка",
                              f"<h2 class=err>Доступ не выдан</h2><p>{html.escape(params.get('error', ''))}</p>")
    code = params.get("code", "")
    state = params.get("state", "")
    pend = config_db.consume_whoop_pending(state) if state else None
    if not code or not pend:
        return _callback_html("WHOOP — ссылка устарела",
                              "<h2 class=err>Ссылка недействительна или истекла</h2>"
                              "<p>Начни подключение заново.</p>")
    try:
        from services.whoop import client as wc
        meta = await run_in_threadpool(wc.exchange_code, code)
    except Exception as e:  # noqa: BLE001 — surface a friendly (escaped) page
        return _callback_html("WHOOP — не удалось",
                              f"<h2 class=err>Не удалось завершить подключение</h2><p>{html.escape(str(e))}</p>")
    config_db.upsert_whoop_account(
        meta["account_id"], meta["email"], meta["display_name"], meta["scopes"],
    )
    # Agent-driven connect: bind the new band to the initiating bot (admin → empty).
    if pend["agent_id"] and config_db.get_agent(pend["agent_id"]):
        config_db.assign_whoop_account(pend["agent_id"], meta["account_id"])
    label = meta["display_name"] or meta["email"] or meta["account_id"]
    return _callback_html("WHOOP подключён",
                          f"<h2 class=ok>Браслет подключён</h2><p>{html.escape(label)}</p>")


# Serve the built SPA (production). In dev, use the Vite server instead.
_DIST = REPO_ROOT / "web" / "dist"
_DIST_RESOLVED = _DIST.resolve()
if (_DIST / "index.html").exists():
    if (_DIST / "assets").exists():
        app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        # Contain the path: never serve a file outside web/dist. Without this,
        # GET /../../shared/config.db would read secrets off disk.
        if full_path:
            candidate = (_DIST / full_path).resolve()
            if _DIST_RESOLVED in candidate.parents and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(_DIST / "index.html")

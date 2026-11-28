"""Thin WHOOP CLI — the surface the `whoop` skill calls via Bash.

Run as: ../../.venv/bin/python -m services.whoop.cli <command> [opts]
with PA_AGENT_ID set (the per-agent gate is checked against agents.whoop_access).

Read-only. Prints concise Markdown to stdout; errors go to stdout with a non-zero
exit. Never prints tokens. Designed to keep agent context small — one short
summary per call rather than raw JSON (use `raw` for the full payload).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

from . import client as wc


def _fail(msg: str) -> "NoReturn":  # type: ignore[name-defined]
    print(msg)
    sys.exit(1)


def _agent_id() -> str:
    """The calling agent: PA_AGENT_ID (exported by start.command) or, as a
    fallback, the workspace folder name (the CLI runs from agents/<name>/)."""
    aid = os.environ.get("PA_AGENT_ID") or ""
    if not aid:
        try:
            aid = Path.cwd().name
        except OSError:
            aid = ""
    return aid


def _account() -> str:
    # Gate is strict: the account must be assigned to THIS agent and authorized.
    aid = wc.agent_account(_agent_id())
    if not aid:
        _fail("⛔ К этому боту не привязан WHOOP-браслет. Подключи его командой "
              "`whoop connect`, или попроси оператора привязать в админке.")
    return aid


def _since(days: int) -> str:
    start = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    return start.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _records(payload) -> list:
    if isinstance(payload, dict):
        return payload.get("records", []) or []
    return payload if isinstance(payload, list) else []


def _get(aid: str, path: str, days: int | None = None, limit: int = 10) -> list:
    params: dict = {"limit": limit}
    if days:
        params["start"] = _since(days)
    try:
        return _records(wc.api_get(aid, path, params))
    except wc.ReconnectNeeded as e:
        _fail(f"🔌 {e}")
    except Exception as e:  # noqa: BLE001
        _fail(f"⚠️ {e}")


def _fmt_day(ts: str) -> str:
    return (ts or "")[:10]


# ---- command formatters ----------------------------------------------------

def cmd_recovery(aid: str, days: int) -> None:
    recs = _get(aid, "v2/recovery", days=days, limit=max(1, days))
    if not recs:
        print("Нет данных recovery за период.")
        return
    print(f"**Recovery (последние {len(recs)})**")
    for r in recs:
        s = r.get("score") or {}
        print(f"- {_fmt_day(r.get('created_at') or r.get('updated_at',''))}: "
              f"recovery {s.get('recovery_score','?')}% · "
              f"RHR {s.get('resting_heart_rate','?')} · "
              f"HRV {round(s.get('hrv_rmssd_milli')) if s.get('hrv_rmssd_milli') is not None else '?'}ms"
              + (" · ⚠️ калибровка" if s.get('user_calibrating') else ""))


def cmd_sleep(aid: str, days: int) -> None:
    recs = _get(aid, "v2/activity/sleep", days=days, limit=max(1, days))
    if not recs:
        print("Нет данных сна за период.")
        return
    print(f"**Сон (последние {len(recs)})**")
    for r in recs:
        s = r.get("score") or {}
        stage = (s.get("stage_summary") or {})
        total_ms = stage.get("total_in_bed_time_milli") or 0
        hrs = round(total_ms / 3_600_000, 1) if total_ms else "?"
        print(f"- {_fmt_day(r.get('start',''))}: "
              f"{hrs}ч в кровати · "
              f"perf {s.get('sleep_performance_percentage','?')}% · "
              f"эффективность {s.get('sleep_efficiency_percentage','?')}%")


def cmd_cycle(aid: str, days: int) -> None:
    recs = _get(aid, "v2/cycle", days=days, limit=max(1, days))
    if not recs:
        print("Нет данных циклов (strain) за период.")
        return
    print(f"**Strain / нагрузка (последние {len(recs)})**")
    for r in recs:
        s = r.get("score") or {}
        kj = s.get("kilojoule")
        kcal = round(kj / 4.184) if kj else "?"
        print(f"- {_fmt_day(r.get('start',''))}: "
              f"strain {round(s.get('strain'),1) if s.get('strain') is not None else '?'} · "
              f"ср.пульс {s.get('average_heart_rate','?')} · "
              f"~{kcal} ккал")


def cmd_workouts(aid: str, days: int) -> None:
    recs = _get(aid, "v2/activity/workout", days=days, limit=max(5, days))
    if not recs:
        print("Нет тренировок за период.")
        return
    print(f"**Тренировки (последние {len(recs)})**")
    for r in recs:
        s = r.get("score") or {}
        sport = r.get("sport_name") or r.get("sport_id") or "workout"
        dist = s.get("distance_meter")
        dist_s = f" · {round(dist/1000,2)}км" if dist else ""
        print(f"- {_fmt_day(r.get('start',''))}: {sport} · "
              f"strain {round(s.get('strain'),1) if s.get('strain') is not None else '?'} · "
              f"ср.пульс {s.get('average_heart_rate','?')}{dist_s}")


def cmd_profile(aid: str, days: int) -> None:
    try:
        p = wc.api_get(aid, "v2/user/profile/basic")
    except Exception as e:  # noqa: BLE001
        _fail(f"⚠️ {e}")
    name = " ".join(x for x in (p.get("first_name"), p.get("last_name")) if x)
    print(f"**WHOOP профиль**\n- {name or '(без имени)'} · {p.get('email','')}")


def cmd_today(aid: str, days: int) -> None:
    cmd_recovery(aid, 1)
    print()
    cmd_sleep(aid, 1)
    print()
    cmd_cycle(aid, 1)


def cmd_connect() -> None:
    """Start an agent-driven OAuth: ask the orchestrator for an authorize URL bound
    to THIS bot, then print it for the agent to relay to the user. No account needed
    yet — this is how you get one."""
    import httpx
    from .. import agent_token
    admin = os.environ.get("PA_ADMIN_URL", "http://127.0.0.1:8765")
    try:
        r = httpx.post(f"{admin}/api/whoop/agent/connect/start",
                       headers=agent_token.headers(), timeout=15)
    except Exception as e:  # noqa: BLE001
        _fail(f"⚠️ оркестратор недоступен: {e}")
    if r.status_code >= 400:
        _fail(f"⚠️ {r.status_code}: {r.text[:200]}")
    url = (r.json() or {}).get("authorize_url", "")
    if not url:
        _fail("⚠️ оркестратор не вернул ссылку.")
    print(
        "Перешли пользователю эту ссылку, чтобы подключить его WHOOP "
        "(открыть на телефоне, войти в свой аккаунт WHOOP, разрешить доступ):\n\n"
        f"{url}\n\n"
        "После подтверждения браслет привяжется к этому боту — затем спроси «whoop today»."
    )


def cmd_raw(aid: str, path: str, params: list[str]) -> None:
    p = {}
    for kv in params:
        if "=" in kv:
            k, v = kv.split("=", 1)
            p[k] = v
    try:
        print(json.dumps(wc.api_get(aid, path, p), ensure_ascii=False, indent=2)[:6000])
    except Exception as e:  # noqa: BLE001
        _fail(f"⚠️ {e}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="whoop", description="Read-only WHOOP data")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("today", "recovery", "sleep", "cycle", "workouts", "profile"):
        s = sub.add_parser(name)
        s.add_argument("--days", type=int, default=1 if name in ("today",) else 7)
    rp = sub.add_parser("raw")
    rp.add_argument("path", help="e.g. v2/recovery")
    rp.add_argument("--param", action="append", default=[], help="k=v (repeatable)")
    sub.add_parser("connect")
    args = ap.parse_args(argv)

    if args.cmd == "connect":  # no account yet — this is how you get one
        cmd_connect()
        return
    aid = _account()
    if args.cmd == "raw":
        cmd_raw(aid, args.path, args.param)
        return
    {
        "today": cmd_today, "recovery": cmd_recovery, "sleep": cmd_sleep,
        "cycle": cmd_cycle, "workouts": cmd_workouts, "profile": cmd_profile,
    }[args.cmd](aid, args.days)


if __name__ == "__main__":
    main()

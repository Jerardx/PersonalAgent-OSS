"""Crash-recovery monitor: keep enabled agents running.

Supervised agents run `claude` once (the orchestrator owns restart), so a crash
would otherwise leave them down. This daemon thread periodically respawns any
agent that is marked enabled (desired-running), has a token, and isn't running.
A simple per-agent backoff avoids hammering a broken agent.

It also catches the "process alive but bot deaf" failure: a tmux session can be
up while the telegram channel server has died OR hung on a half-open socket after
a network blip (no more polling), so the bot silently stops answering. Two signals:
- **bot.pid liveness** (`tmux_manager._channel_alive`) — the channel process is gone.
- **heartbeat staleness** — the plugin refreshes bot.pid's mtime every ~15s on a
  successful Telegram probe, so a stale mtime means the bot can't reach Telegram
  even though its process is alive (the case the in-plugin watchdog can't always
  self-heal, e.g. a hang during reconnect-init).
A deaf/stale bot is restarted — but only if the **orchestrator itself can reach
Telegram**. During a real internet outage the orchestrator is also offline, so we
wait (restarting would just thrash); the moment connectivity returns we restart any
still-stuck bot. This makes manual restarts after an outage unnecessary.
"""

from __future__ import annotations

import sys
import threading
import time

from . import config_db, tmux_manager
from .paths import agent_channel_dir

INTERVAL = 20.0
# A running session is given this long to bring its channel up (write a live
# bot.pid) before we treat it as deaf. Covers spawn (waits up to ~45s) plus the
# one-time dev-channels / trust auto-confirm.
DEAF_GRACE = 120.0
# The plugin refreshes bot.pid mtime every ~15s while polling; older than this = the
# bot isn't reaching Telegram (6 missed probes).
HEARTBEAT_STALE = 90.0
PENDING_PRUNE_EVERY = 600.0  # sweep abandoned Google OAuth state rows ~every 10 min
_TG_PROBE = "https://api.telegram.org"
_stop = threading.Event()
_thread: threading.Thread | None = None
_next_attempt: dict[str, float] = {}
_deaf_since: dict[str, float] = {}
_last_prune = 0.0
_tg_checked = 0.0
_tg_ok = True


def _heartbeat_age(name: str) -> float | None:
    """Seconds since the plugin last refreshed bot.pid (None if absent)."""
    try:
        return time.time() - (agent_channel_dir(name) / "bot.pid").stat().st_mtime
    except OSError:
        return None


def _telegram_reachable() -> bool:
    """Can the ORCHESTRATOR reach Telegram right now? Cached ~30s. Used to tell a
    genuinely-hung bot (net fine → restart) from a network outage (net down → wait)."""
    global _tg_checked, _tg_ok
    now = time.time()
    if now - _tg_checked < 30:
        return _tg_ok
    _tg_checked = now
    try:
        import httpx
        _tg_ok = httpx.get(_TG_PROBE, timeout=6).status_code < 500
    except Exception:
        _tg_ok = False
    return _tg_ok


def _healthy(name: str) -> bool:
    """A running bot is healthy iff its channel process is alive AND its heartbeat
    (bot.pid mtime) is fresh — i.e. it's actually reaching Telegram."""
    if not tmux_manager._channel_alive(name):
        return False
    age = _heartbeat_age(name)
    return age is not None and age < HEARTBEAT_STALE


def _loop() -> None:
    global _last_prune
    while not _stop.wait(INTERVAL):
        try:
            now = time.time()
            if now - _last_prune > PENDING_PRUNE_EVERY:
                _last_prune = now
                try:
                    config_db.prune_google_pending()
                    config_db.prune_whoop_pending()
                except Exception:
                    pass
            for a in config_db.list_agents():
                name = a["name"]
                if not a.get("enabled") or not a.get("bot_token"):
                    _next_attempt.pop(name, None)
                    _deaf_since.pop(name, None)
                    continue
                # Crashed (no session): respawn with backoff. Spawn is not net-gated —
                # the fresh process just waits in its own retry loop until net returns.
                if not tmux_manager.is_running(name):
                    _deaf_since.pop(name, None)
                    if now < _next_attempt.get(name, 0):
                        continue
                    _next_attempt[name] = now + 60.0
                    try:
                        tmux_manager.spawn(name, wait=True)
                    except Exception:
                        pass
                    continue
                # Session up + reaching Telegram → healthy.
                if _healthy(name):
                    _next_attempt.pop(name, None)
                    _deaf_since.pop(name, None)
                    continue
                # Deaf / hung / stale-heartbeat, or still starting. Give it a grace,
                # then restart — but ONLY if the orchestrator itself has connectivity
                # (else it's a network outage: wait, the bot recovers when net returns).
                first = _deaf_since.setdefault(name, now)
                if now - first < DEAF_GRACE:
                    continue
                if not _telegram_reachable():
                    continue  # outage — don't thrash; act once connectivity is back
                if now < _next_attempt.get(name, 0):
                    continue
                _next_attempt[name] = now + 60.0
                _deaf_since.pop(name, None)
                sys.stderr.write(
                    f"monitor: {name} unhealthy >{int(DEAF_GRACE)}s while Telegram is "
                    f"reachable — restarting\n"
                )
                try:
                    tmux_manager.restart(name, wait=True)
                except Exception:
                    pass
        except Exception:
            pass


def start() -> None:
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="pa-monitor", daemon=True)
    _thread.start()


def stop() -> None:
    _stop.set()

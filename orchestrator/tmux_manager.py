"""Agent lifecycle via tmux (libtmux).

One detached tmux session per agent (`pa-<name>`), each running a single
supervised `claude` process. The orchestrator owns the lifecycle: it launches,
auto-confirms the one-time "development channels" prompt (which Claude does not
persist), tails output, injects prompts, and restarts.
"""

from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path
from typing import Optional

import libtmux

from . import channel_env, codex_runtime, config_db
from .paths import agent_channel_dir, agent_dir, agent_inbox_dir, agent_logs_dir, session_name

# Pane substrings that identify Claude's runtime states.
DEV_PROMPT_MARK = "using this for local development"
READY_MARK = "inject directly in this session"
TRUST_PROMPT_MARK = "Do you trust the files"
CODEX_TRUST_MARK = codex_runtime.TRUST_PROMPT_MARK

_server: Optional[libtmux.Server] = None


def server() -> libtmux.Server:
    global _server
    if _server is None:
        _server = libtmux.Server()
    return _server


def _find(name: str):
    sname = session_name(name)
    try:
        sessions = server().sessions.filter(session_name=sname)
    except Exception:
        return None
    return sessions[0] if sessions else None


def is_running(name: str) -> bool:
    return _find(name) is not None


def _channel_alive(name: str) -> bool:
    """The telegram plugin writes bot.pid once its channel server is polling, so
    a live bot.pid means the agent is up and the channel is connected. This is a
    scroll-independent 'ready' signal — the startup banner scrolls out of the
    visible pane on a busy session, but bot.pid stays accurate."""
    try:
        pid = int((agent_channel_dir(name) / "bot.pid").read_text().strip())
        os.kill(pid, 0)
        return True
    except (OSError, ValueError, FileNotFoundError):
        return False


def pane_text(name: str, lines: int = 60) -> str:
    s = _find(name)
    if not s:
        return ""
    try:
        out = s.active_pane.capture_pane()
    except Exception:
        return ""
    text = "\n".join(out) if isinstance(out, list) else str(out)
    tail = [ln for ln in text.splitlines()]
    return "\n".join(tail[-lines:])


def _flat(text: str) -> str:
    """Collapse the pane to a single line for reliable marker matching: drop
    Claude's wrapped-line gutter (▎) and box borders, then collapse whitespace."""
    for ch in ("▎", "│", "▏", "┃"):
        text = text.replace(ch, " ")
    return " ".join(text.split())


def status(name: str) -> dict:
    """Coarse runtime state for the admin UI."""
    if not is_running(name):
        return {"running": False, "state": "stopped", "tail": ""}
    text = pane_text(name, 120)
    flat = _flat(text)
    if _channel_alive(name) or READY_MARK in flat:
        state = "ready"  # channel server polling (scroll-independent) or banner visible
    elif DEV_PROMPT_MARK in flat or TRUST_PROMPT_MARK in flat or CODEX_TRUST_MARK in flat:
        state = "confirming"
    elif "claude exited" in flat or "codex exited" in flat or text.rstrip().endswith(("$", "%")):
        state = "exited"
    else:
        state = "starting"
    return {"running": True, "state": state, "tail": text[-4000:]}


def _has_prior_session(name: str) -> bool:
    """True if the agent workspace has at least one recorded Claude conversation
    to resume. Claude Code stores sessions per-project in
    ~/.claude/projects/<munged-cwd>/*.jsonl, where the cwd is munged by replacing
    every non-alphanumeric char with '-'. A brand-new agent has no session yet,
    and `claude -c` with nothing to continue refuses to start — so the first
    launch must skip `-c`."""
    munged = re.sub(r"[^A-Za-z0-9]", "-", str(agent_dir(name)))
    project_dir = Path.home() / ".claude" / "projects" / munged
    try:
        return any(project_dir.glob("*.jsonl"))
    except OSError:
        return False


def _is_codex(agent: Optional[dict]) -> bool:
    return bool(agent) and agent.get("runtime") == "codex"


def _send_enter(pane) -> None:
    pane.send_keys("", enter=True)


def spawn(name: str, wait: bool = True, timeout: float = 45.0, fresh: bool = False) -> dict:
    """Materialise channel env, create the session, launch the supervised agent,
    and auto-confirm Claude's startup prompts. Idempotent: returns status if
    already running.

    By default the agent RESUMES its previous conversation (`claude -c`) — so a
    restart to apply a new MCP / settings / persona keeps the chat context, and a
    crash-respawn doesn't wake up with amnesia. `-c` is only added when a prior
    session actually exists (`_has_prior_session`): `claude -c` with nothing to
    continue refuses to start, so a brand-new agent's first launch must go
    without it. fresh=True skips `-c` for an explicit clean-context restart."""
    if is_running(name):
        return status(name)

    agent = config_db.get_agent(name)
    if not agent:
        raise KeyError(f"unknown agent: {name}")

    # Make sure the on-disk env + dirs exist before launch.
    channel_env.write_channel_env(name)
    agent_inbox_dir(name).mkdir(parents=True, exist_ok=True)
    agent_logs_dir(name).mkdir(parents=True, exist_ok=True)

    sess = server().new_session(
        session_name=session_name(name),
        start_directory=str(agent_dir(name)),
        window_name="claude",
        attach=False,
        kill_session=False,
    )
    # Widen the detached pane so banners/markers don't wrap (and the tail reads
    # nicely in the admin).
    try:
        sess.cmd("resize-window", "-x", "200", "-y", "50")
    except Exception:
        pass
    pane = sess.active_pane
    if _is_codex(agent):
        # Codex runtime: generated project config + inbound via `codex queue`
        # (see codex_runtime). Resume = `codex resume --last` (cwd-filtered).
        codex_runtime.prepare(name)
        resume = not fresh and codex_runtime.has_prior_session(name)
        launch = codex_runtime.launch_command(agent, resume=resume)
    else:
        launch = (
            f"PA_SUPERVISED=1 PA_MODEL={agent['model']} "
            f"PA_PERMISSION_MODE={agent['permission_mode']} ./start.command"
        )
        if not fresh and _has_prior_session(name):
            launch += " -c"  # start.command passes extra args through to `claude`
    pane.send_keys(launch, enter=True)

    if not wait:
        return status(name)

    deadline = time.time() + timeout
    confirmed = set()
    while time.time() < deadline:
        text = pane_text(name, 80)
        flat = _flat(text)
        if READY_MARK in flat or _channel_alive(name):
            return {"running": True, "state": "ready", "tail": text[-4000:]}
        # Auto-confirm one-time prompts (dev channels, trust). Send Enter once
        # each — option 1 / "proceed" is the default selection.
        for mark in (DEV_PROMPT_MARK, TRUST_PROMPT_MARK, CODEX_TRUST_MARK):
            if mark in flat and mark not in confirmed:
                _send_enter(pane)
                confirmed.add(mark)
                time.sleep(1.0)
        time.sleep(1.0)
    return status(name)


def stop(name: str) -> None:
    s = _find(name)
    if s:
        try:
            s.kill()
        except Exception:
            try:
                s.kill_session()
            except Exception:
                pass


def restart(name: str, wait: bool = True, fresh: bool = False) -> dict:
    stop(name)
    time.sleep(2.0)  # let the plugin release the getUpdates slot
    return spawn(name, wait=wait, fresh=fresh)


def schedule_restart(name: str, delay: float = 3.0, fresh: bool = False) -> None:
    """Restart the agent after `delay` seconds, in a background thread. This lets
    an agent finish its turn (e.g. send a Telegram reply) before its session is
    replaced — used by the agent-facing restart_self tool."""
    threading.Timer(max(0.5, delay), lambda: restart(name, wait=True, fresh=fresh)).start()


def inject(name: str, text: str) -> bool:
    """Type a prompt into the agent's TUI and submit.

    Two robustness measures, both learned from a real failure where long
    scheduled prompts silently stuck in the composer:

    1. Newlines are flattened — tmux send-keys is line-oriented, so an embedded
       newline would submit the prompt prematurely (truncated).
    2. The body is sent LITERALLY and the submit Enter is a SEPARATE keystroke
       after a settle delay. A long prompt is detected by the Claude TUI as a
       bracketed paste and collapsed to a "[Pasted text #N]" placeholder; if the
       Enter rides in the same send-keys burst it is swallowed into the paste as
       a newline instead of submitting, leaving the prompt unsent. Sending the
       text first (literal, no Enter), letting the paste settle, then pressing
       Enter on its own submits reliably regardless of length."""
    s = _find(name)
    if not s:
        return False
    if _is_codex(config_db.get_agent(name)):
        # Codex: queue into the live thread — no TUI typing, newlines preserved.
        if text.strip() and codex_runtime.queue(name, text.strip()):
            return True
        # no thread yet (still booting) → fall through to typing into the TUI
    one_line = " ".join(text.splitlines()).strip()
    if not one_line:
        return False
    try:
        pane = s.active_pane
        # -l: literal, so prompt characters (; * [ ] ` etc.) aren't interpreted
        # as tmux key names. No Enter here.
        pane.cmd("send-keys", "-l", one_line)
        # Let the TUI's paste-burst detector settle into its placeholder before
        # the standalone submit. 0.5s is comfortably above the detection window.
        time.sleep(0.5)
        pane.cmd("send-keys", "Enter")
        return True
    except Exception:
        return False


# Named keys the admin Logs panel may send into a session to drive an
# interactive TUI prompt (arrow-key menus, confirms). Allowlisted so the
# endpoint can only emit tmux key NAMES, never arbitrary literal text.
ALLOWED_KEYS = {
    "Up": "Up",
    "Down": "Down",
    "Left": "Left",
    "Right": "Right",
    "Enter": "Enter",
    "Escape": "Escape",
    "Space": "Space",
    "Tab": "Tab",
    "BSpace": "BSpace",
    "BTab": "BTab",  # Shift+Tab
}


def send_key(name: str, key: str) -> bool:
    """Send a single named navigation key (Up/Down/Enter/Escape/…) to the
    agent's pane. Used by the admin Logs panel to answer an interactive TUI
    prompt that the literal-text `inject` can't drive. Restricted to
    ALLOWED_KEYS so only tmux key names — never arbitrary input — are sent."""
    s = _find(name)
    if not s:
        return False
    mapped = ALLOWED_KEYS.get(key)
    if not mapped:
        return False
    try:
        s.active_pane.cmd("send-keys", mapped)
        return True
    except Exception:
        return False


def list_sessions() -> list[str]:
    try:
        return [s.name for s in server().sessions if s.name and s.name.startswith("pa-")]
    except Exception:
        return []

"""Agent-to-agent delegation bookkeeping.

A delegator hands a sub-task to a target agent; the orchestrator injects the
sub-prompt into the target and, when the target calls report_back, injects the
result back into the delegator. Pending delegations are kept in memory keyed by a
short id (easy for the target to echo back); they are one-shot and expire after an
hour. An orchestrator restart drops in-flight delegations — acceptable, they are
short-lived.
"""

from __future__ import annotations

import secrets
import threading
import time
from typing import Optional

TTL = 3600        # a delegation id is valid for at most 1 hour
MAX_PENDING = 1000

_lock = threading.Lock()
_pending: dict[str, dict] = {}  # id -> {"from": str, "target": str, "ts": float}


def _gc(now: float) -> None:
    for k in [k for k, v in _pending.items() if v["ts"] + TTL < now]:
        _pending.pop(k, None)


def create(from_agent: str, target: str) -> str:
    did = secrets.token_hex(4)  # 8 hex chars — short enough for the agent to echo
    with _lock:
        now = time.time()
        _gc(now)
        if len(_pending) >= MAX_PENDING:
            _pending.clear()
        _pending[did] = {"from": from_agent, "target": target, "ts": now}
    return did


def resolve(did: str) -> Optional[dict]:
    """Return + consume the delegation (one-shot, prevents replay). None if unknown/expired."""
    with _lock:
        v = _pending.pop(did, None)
        if not v or v["ts"] + TTL < time.time():
            return None
        return v

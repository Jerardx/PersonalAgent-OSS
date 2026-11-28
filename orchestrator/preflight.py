"""Preflight checks for the PersonalAgent host.

Run before starting the orchestrator or spawning agents:

    python -m orchestrator.preflight

Verifies the external tools and minimum versions the system depends on.
Pure stdlib so it can run with any interpreter (even before the venv exists).
Exit code 0 = all hard requirements satisfied; 1 = something is missing.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional, Tuple

# Files that must NEVER be tracked or staged in git (secrets / local state).
SECRET_RE = re.compile(
    r"(\.session(-journal)?$|\.login\.json$|\.db$"
    r"|(^|/)\.channel/|(^|/)sessions/|(^|/)\.env$"
    r"|(^|/)\.gws-config|client_secret.*\.json$|credentials\.enc$|token_cache\.json$"
    r"|\.token\.json$|(^|/)shared/google/|(^|/)shared/whoop/)"
)


def _scan_secrets(root: Path, args: list[str]) -> list[str]:
    out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=15)
    if out.returncode != 0:
        return []
    return [
        f for f in out.stdout.splitlines()
        if SECRET_RE.search(f) and not f.endswith(".env.example")
    ]


def check_git_secrets() -> Tuple[bool, str]:
    """Hard fail if any secret/state file is tracked by — or staged in — git."""
    root = Path(__file__).resolve().parents[1]
    if shutil.which("git") is None or not (root / ".git").exists():
        return (True, "git secrets: skipped (not a git repo)")
    try:
        tracked = _scan_secrets(root, ["ls-files"])
        staged = _scan_secrets(root, ["diff", "--cached", "--name-only"])
    except Exception as e:
        return (True, f"git secrets: skipped ({e})")
    if tracked:
        return (False, "git secrets: TRACKED SECRETS — " + ", ".join(tracked[:6]))
    if staged:
        return (False, "git secrets: STAGED SECRETS (unstage before commit) — " + ", ".join(staged[:6]))
    n = len(subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True).stdout.splitlines())
    return (True, f"git secrets: clean ({n} tracked files, none sensitive)")


def check_db_perms() -> Tuple[bool, str]:
    """All shared/*.db must be 0600. config.db/memory.db already are, but
    APScheduler creates scheduler.db 0644 — tighten any that drifted (idempotent,
    so this also guards against future regressions)."""
    shared = Path(__file__).resolve().parents[1] / "shared"
    if not shared.exists():
        return (True, "db perms: skipped (no shared/ yet)")
    fixed = []
    for db in sorted(shared.glob("*.db")):
        mode = db.stat().st_mode & 0o777
        if mode & 0o077:  # any group/other access bit set
            try:
                os.chmod(db, 0o600)
                fixed.append(db.name)
            except OSError as e:
                return (False, f"db perms: {db.name} is {oct(mode)} and chmod failed ({e})")
    if fixed:
        return (True, "db perms: tightened to 0600 — " + ", ".join(fixed))
    return (True, "db perms: all shared/*.db are 0600")

# (name, command, version_arg, min_version_or_None, hard_requirement)
CHECKS = [
    ("claude", "claude", "--version", (2, 1, 80), True),
    ("tmux", "tmux", "-V", (3, 0), True),
    ("yt-dlp", "yt-dlp", "--version", None, True),
    ("uv", "uv", "--version", None, True),
    ("bun", "bun", "--version", (1, 0), True),
    ("node", "node", "--version", (20, 0), True),
    ("git", "git", "--version", None, True),
    ("gh", "gh", "--version", None, False),
    ("ffmpeg", "ffmpeg", "-version", None, False),
]

MIN_PYTHON = (3, 11)


def _parse_version(text: str) -> Optional[Tuple[int, ...]]:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    if not m:
        return None
    return tuple(int(g) for g in m.groups() if g is not None)


def _run_version(cmd: str, arg: str) -> Optional[str]:
    try:
        out = subprocess.run(
            [cmd, arg], capture_output=True, text=True, timeout=15
        )
        return (out.stdout or out.stderr).strip().splitlines()[0] if (out.stdout or out.stderr) else ""
    except Exception:
        return None


def _ge(found: Tuple[int, ...], minimum: Tuple[int, ...]) -> bool:
    return tuple(found[: len(minimum)]) >= minimum


def check_tool(name, cmd, arg, minimum, hard) -> Tuple[bool, str]:
    if shutil.which(cmd) is None:
        return (not hard, f"{name}: NOT FOUND" + ("" if hard else " (optional)"))
    raw = _run_version(cmd, arg)
    if raw is None:
        return (not hard, f"{name}: present but version check failed")
    ver = _parse_version(raw)
    if minimum and ver and not _ge(ver, minimum):
        want = ".".join(map(str, minimum))
        return (False, f"{name}: {raw} — TOO OLD (need >= {want})")
    return (True, f"{name}: {raw or 'present'}")


def check_python() -> Tuple[bool, str]:
    v = sys.version_info[:3]
    ok = v[:2] >= MIN_PYTHON
    want = ".".join(map(str, MIN_PYTHON))
    note = "" if ok else f" — TOO OLD (need >= {want}); use `uv venv --python 3.12`"
    return (ok, f"python: {'.'.join(map(str, v))}{note}")


def run() -> int:
    print("=== PersonalAgent preflight ===")
    results = [check_python()]
    for name, cmd, arg, minimum, hard in CHECKS:
        results.append(check_tool(name, cmd, arg, minimum, hard))
    results.append(check_git_secrets())
    results.append(check_db_perms())

    all_ok = True
    for ok, msg in results:
        print(f"  [{'OK' if ok else 'XX'}] {msg}")
        all_ok = all_ok and ok

    print("=== " + ("all good" if all_ok else "MISSING REQUIREMENTS") + " ===")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(run())

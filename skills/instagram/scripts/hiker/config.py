"""Configuration for the HikerAPI wrapper (PersonalAgent integration).

The HikerAPI key lives in PersonalAgent's shared/config.db (admin → Settings),
like the other API keys — we read it from there (read-only). For standalone use it
also falls back to a HIKERAPI_KEY env var or a .env file. Findings are saved under
the agent workspace at data/instagram/ (cwd-relative; override with PA_IG_ROOT).
"""
import os
import sqlite3
from pathlib import Path

# Where findings are saved — the agent workspace (its cwd). The skill is run from
# agents/<name>/, so data/instagram lands inside that bot's workspace.
INSTAGRAM_ROOT = Path(os.environ.get("PA_IG_ROOT") or (Path.cwd() / "data" / "instagram"))
BLOGGERS_DIR = INSTAGRAM_ROOT / "bloggers"
POSTS_DIR = INSTAGRAM_ROOT / "posts"
SEARCHES_DIR = INSTAGRAM_ROOT / "searches"
CACHE_DIR = INSTAGRAM_ROOT / "cache"

# HikerAPI
HIKER_BASE = "https://api.hikerapi.com"

# Ensure dirs exist (best-effort).
for d in (BLOGGERS_DIR, POSTS_DIR, SEARCHES_DIR, CACHE_DIR):
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass


def _find_config_db() -> "Path | None":
    """Locate PersonalAgent's shared/config.db — PA_SHARED_DIR, else walk up from
    cwd and from this file looking for shared/config.db."""
    base = os.environ.get("PA_SHARED_DIR")
    if base:
        p = Path(base) / "config.db"
        if p.exists():
            return p
    for start in (Path.cwd().resolve(), Path(__file__).resolve()):
        for parent in [start, *start.parents]:
            cand = parent / "shared" / "config.db"
            if cand.exists():
                return cand
    return None


def _key_from_db() -> str:
    db = _find_config_db()
    if not db:
        return ""
    try:
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        r = c.execute("SELECT value FROM settings WHERE key = 'hikerapi_key'").fetchone()
        c.close()
        return (r[0] if r and r[0] else "").strip()
    except sqlite3.Error:
        return ""


def load_env() -> None:
    """Fallback: load a .env (near cwd or this file) into os.environ (idempotent)."""
    for start in (Path.cwd(), Path(__file__).resolve().parent):
        env_path = start / ".env"
        if not env_path.exists():
            continue
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
        return


def get_api_key() -> str:
    # 1) explicit env, 2) config.db (admin Settings), 3) .env fallback.
    key = os.environ.get("HIKERAPI_KEY", "").strip()
    if key:
        return key
    key = _key_from_db()
    if key:
        return key
    load_env()
    key = os.environ.get("HIKERAPI_KEY", "").strip()
    if key:
        return key
    raise RuntimeError(
        "HIKERAPI_KEY не задан — добавь ключ HikerAPI в админке (Settings → HikerAPI key)."
    )

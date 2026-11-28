"""SQLite config store: agents + global settings (API keys).

Single source of truth for per-agent config (bot token, model, permission mode,
memory scope) and global secrets. The file is chmod 0600 and git-ignored. Plain
sqlite3 (no ORM) — the schema is tiny.

Allowlists are NOT stored here; they live in each agent's
.channel/access.json (where the plugin reads them) and are edited via the
allowlist API.
"""

from __future__ import annotations

import hmac
import os
import secrets
import sqlite3
import time
from typing import Any, Optional

from .paths import CONFIG_DB, SHARED_DIR

SETTING_KEYS = (
    "openai_api_key",
    "elevenlabs_api_key",
    "telegram_api_id",
    "telegram_api_hash",
    "telegram_phone",
    "google_oauth_client_id",
    "google_oauth_client_secret",
    "google_oauth_redirect_base",
    "whoop_oauth_client_id",
    "whoop_oauth_client_secret",
    "whoop_oauth_redirect_base",
    "hikerapi_key",
)

DEFAULT_AGENT = {
    "runtime": "claude",                # claude | codex — which CLI runs the agent
    "model": "sonnet",                  # sonnet | opus (Claude runtime)
    "codex_model": "",                  # Codex runtime model ('' = Codex default)
    "permission_mode": "bypassPermissions",  # bypassPermissions | default
    "memory_scope": "own",              # own | team | all
    "userbot_access": 0,                # may this agent use the Telegram userbot?
    "delegate_allow": 0,                # legacy boolean (superseded by delegate_groups)
    "delegate_groups": "",              # csv of delegation teams; bots sharing a team can delegate
    "google_accounts": "",              # csv of Google account ids (sub) this bot may use
    "whoop_accounts": "",               # csv of WHOOP account ids assigned to this bot
    "self_connect_allow": 0,            # may this bot let its user connect Google/WHOOP from chat?
    "agent_admin_allow": 0,             # may this bot create/manage OTHER bots from chat (agentadmin MCP)?
    "enabled": 1,
    "enabled_skills": "karpathy-llm-wiki",  # csv of shared skills installed for this bot
    "notes": "",
}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def connect() -> sqlite3.Connection:
    SHARED_DIR.mkdir(parents=True, exist_ok=True)
    fresh = not CONFIG_DB.exists()
    conn = sqlite3.connect(CONFIG_DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")  # wait (not fail) when another writer holds the lock
    conn.execute("PRAGMA foreign_keys=ON")
    if fresh:
        try:
            os.chmod(CONFIG_DB, 0o600)
        except OSError:
            pass
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS agents (
                name            TEXT PRIMARY KEY,
                bot_token       TEXT NOT NULL DEFAULT '',
                model           TEXT NOT NULL DEFAULT 'sonnet',
                permission_mode TEXT NOT NULL DEFAULT 'bypassPermissions',
                memory_scope    TEXT NOT NULL DEFAULT 'own',
                enabled         INTEGER NOT NULL DEFAULT 1,
                notes           TEXT NOT NULL DEFAULT '',
                created_at      TEXT NOT NULL,
                updated_at      TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS google_accounts (
                account_id    TEXT PRIMARY KEY,   -- Google 'sub' (stable id)
                email         TEXT NOT NULL DEFAULT '',
                display_name  TEXT NOT NULL DEFAULT '',
                scopes        TEXT NOT NULL DEFAULT '',  -- csv of granted scopes
                write_enabled INTEGER NOT NULL DEFAULT 1,
                authorized    INTEGER NOT NULL DEFAULT 1,
                connected_via TEXT NOT NULL DEFAULT 'admin',  -- admin | agent
                connected_by  TEXT NOT NULL DEFAULT '',       -- agent name if via agent
                created_at    TEXT NOT NULL DEFAULT '',
                updated_at    TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS google_oauth_pending (
                state         TEXT PRIMARY KEY,
                agent_id      TEXT NOT NULL DEFAULT '',  -- '' for admin-initiated
                chat_id       TEXT NOT NULL DEFAULT '',
                scopes        TEXT NOT NULL DEFAULT '',
                redirect_uri  TEXT NOT NULL DEFAULT '',
                created_at    TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS whoop_accounts (
                account_id    TEXT PRIMARY KEY,   -- WHOOP user_id (stable)
                email         TEXT NOT NULL DEFAULT '',
                display_name  TEXT NOT NULL DEFAULT '',
                scopes        TEXT NOT NULL DEFAULT '',
                authorized    INTEGER NOT NULL DEFAULT 1,
                created_at    TEXT NOT NULL DEFAULT '',
                updated_at    TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS whoop_oauth_pending (
                state         TEXT PRIMARY KEY,
                agent_id      TEXT NOT NULL DEFAULT '',  -- '' for admin-initiated
                redirect_uri  TEXT NOT NULL DEFAULT '',
                created_at    TEXT NOT NULL DEFAULT ''
            );
            """
        )
        # Lightweight migrations (add columns to an existing agents table).
        cols = [r[1] for r in conn.execute("PRAGMA table_info(agents)").fetchall()]
        if "userbot_access" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN userbot_access INTEGER NOT NULL DEFAULT 0")
        if "enabled_skills" not in cols:
            conn.execute(
                "ALTER TABLE agents ADD COLUMN enabled_skills TEXT NOT NULL DEFAULT 'karpathy-llm-wiki'"
            )
        if "delegate_allow" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN delegate_allow INTEGER NOT NULL DEFAULT 0")
        if "delegate_groups" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN delegate_groups TEXT NOT NULL DEFAULT ''")
            # carry the old boolean over: a bot that could delegate joins a 'default' team
            conn.execute("UPDATE agents SET delegate_groups = 'default' "
                         "WHERE delegate_allow = 1 AND delegate_groups = ''")
        if "google_accounts" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN google_accounts TEXT NOT NULL DEFAULT ''")
        if "agent_token" not in cols:
            # Per-agent credential for the agent-callable API: lets the orchestrator
            # bind a request to the agent it claims to act as (see auth.agent_for_token).
            conn.execute("ALTER TABLE agents ADD COLUMN agent_token TEXT NOT NULL DEFAULT ''")
        if "whoop_access" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN whoop_access INTEGER NOT NULL DEFAULT 0")
        if "whoop_accounts" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN whoop_accounts TEXT NOT NULL DEFAULT ''")
        if "self_connect_allow" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN self_connect_allow INTEGER NOT NULL DEFAULT 0")
        if "agent_admin_allow" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN agent_admin_allow INTEGER NOT NULL DEFAULT 0")
        if "runtime" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN runtime TEXT NOT NULL DEFAULT 'claude'")
        if "codex_model" not in cols:
            conn.execute("ALTER TABLE agents ADD COLUMN codex_model TEXT NOT NULL DEFAULT ''")
        # whoop_oauth_pending gained an agent_id column (agent-driven connect).
        pcols = [r[1] for r in conn.execute("PRAGMA table_info(whoop_oauth_pending)").fetchall()]
        if pcols and "agent_id" not in pcols:
            conn.execute("ALTER TABLE whoop_oauth_pending ADD COLUMN agent_id TEXT NOT NULL DEFAULT ''")
    try:
        os.chmod(CONFIG_DB, 0o600)
    except OSError:
        pass


# ---- agents ----------------------------------------------------------------

def list_agents() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM agents ORDER BY name").fetchall()
    return [dict(r) for r in rows]


def get_agent(name: str) -> Optional[dict[str, Any]]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM agents WHERE name = ?", (name,)).fetchone()
    return dict(row) if row else None


def create_agent(name: str, bot_token: str, **fields: Any) -> dict[str, Any]:
    data = {**DEFAULT_AGENT, **fields}
    now = _now()
    with connect() as conn:
        conn.execute(
            """INSERT INTO agents
               (name, bot_token, model, permission_mode, memory_scope, enabled, notes,
                agent_token, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                name,
                bot_token,
                data["model"],
                data["permission_mode"],
                data["memory_scope"],
                int(data["enabled"]),
                data["notes"],
                secrets.token_urlsafe(24),
                now,
                now,
            ),
        )
    return get_agent(name)  # type: ignore[return-value]


def update_agent(name: str, **fields: Any) -> Optional[dict[str, Any]]:
    allowed = {"bot_token", "runtime", "model", "codex_model", "permission_mode", "memory_scope",
               "userbot_access", "delegate_allow", "delegate_groups", "google_accounts",
               "whoop_accounts", "self_connect_allow", "agent_admin_allow", "enabled",
               "enabled_skills", "notes"}
    sets = {k: v for k, v in fields.items() if k in allowed}
    if not sets:
        return get_agent(name)
    for flag in ("enabled", "userbot_access", "delegate_allow", "self_connect_allow",
                 "agent_admin_allow"):
        if flag in sets:
            sets[flag] = int(sets[flag])
    cols = ", ".join(f"{k} = ?" for k in sets)
    with connect() as conn:
        conn.execute(
            f"UPDATE agents SET {cols}, updated_at = ? WHERE name = ?",
            (*sets.values(), _now(), name),
        )
    return get_agent(name)


def delete_agent(name: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM agents WHERE name = ?", (name,))


# ---- per-agent API token ----------------------------------------------------

def ensure_agent_tokens() -> None:
    """Give every agent a distinct API token (backfill rows created before the
    column existed). Idempotent — only fills empties."""
    with connect() as conn:
        rows = conn.execute("SELECT name FROM agents WHERE agent_token = ''").fetchall()
        for r in rows:
            conn.execute("UPDATE agents SET agent_token = ? WHERE name = ?",
                         (secrets.token_urlsafe(24), r["name"]))


def get_agent_by_token(tok: str) -> Optional[str]:
    """Return the agent name whose per-agent token matches, else None. Constant-time
    comparison against every agent's token (no early-out by name)."""
    if not tok:
        return None
    with connect() as conn:
        rows = conn.execute("SELECT name, agent_token FROM agents").fetchall()
    match = None
    for r in rows:
        if r["agent_token"] and hmac.compare_digest(tok, r["agent_token"]):
            match = r["name"]
    return match


# ---- settings (global API keys) --------------------------------------------

def get_setting(key: str, default: str = "") -> str:
    with connect() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def all_settings() -> dict[str, str]:
    return {k: get_setting(k) for k in SETTING_KEYS}


# ---- google accounts -------------------------------------------------------

def list_google_accounts() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM google_accounts ORDER BY email").fetchall()
    return [dict(r) for r in rows]


def get_google_account(account_id: str) -> Optional[dict[str, Any]]:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM google_accounts WHERE account_id = ?", (account_id,)
        ).fetchone()
    return dict(row) if row else None


def upsert_google_account(account_id: str, email: str, display_name: str, scopes: str,
                          connected_via: str = "admin", connected_by: str = "",
                          write_enabled: int = 1) -> dict[str, Any]:
    now = _now()
    with connect() as conn:
        conn.execute(
            """INSERT INTO google_accounts
               (account_id, email, display_name, scopes, write_enabled, authorized,
                connected_via, connected_by, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
               ON CONFLICT(account_id) DO UPDATE SET
                 email=excluded.email, display_name=excluded.display_name,
                 scopes=excluded.scopes, authorized=1, updated_at=excluded.updated_at""",
            (account_id, email, display_name, scopes, int(write_enabled),
             connected_via, connected_by, now, now),
        )
    return get_google_account(account_id)  # type: ignore[return-value]


def set_google_write(account_id: str, write_enabled: bool) -> Optional[dict[str, Any]]:
    with connect() as conn:
        conn.execute(
            "UPDATE google_accounts SET write_enabled = ?, updated_at = ? WHERE account_id = ?",
            (int(write_enabled), _now(), account_id),
        )
    return get_google_account(account_id)


def delete_google_account(account_id: str) -> None:
    """Remove the account row and strip its id from every agent's google_accounts csv."""
    with connect() as conn:
        conn.execute("DELETE FROM google_accounts WHERE account_id = ?", (account_id,))
        for a in conn.execute("SELECT name, google_accounts FROM agents").fetchall():
            ids = [x.strip() for x in (a["google_accounts"] or "").split(",") if x.strip()]
            if account_id in ids:
                kept = ",".join(x for x in ids if x != account_id)
                conn.execute("UPDATE agents SET google_accounts = ?, updated_at = ? WHERE name = ?",
                             (kept, _now(), a["name"]))


def agent_google_accounts(agent_id: str) -> list[str]:
    """The account ids an agent is assigned (intersection with still-existing, authorized accounts)."""
    a = get_agent(agent_id)
    if not a:
        return []
    assigned = {x.strip() for x in (a.get("google_accounts") or "").split(",") if x.strip()}
    return [acc["account_id"] for acc in list_google_accounts()
            if acc["account_id"] in assigned and acc["authorized"]]


# ---- google oauth pending (one-shot state for the auth-code flow) ----------

def create_google_pending(state: str, redirect_uri: str, scopes: str,
                          agent_id: str = "", chat_id: str = "") -> None:
    with connect() as conn:
        conn.execute(
            """INSERT INTO google_oauth_pending (state, agent_id, chat_id, scopes, redirect_uri, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (state, agent_id, chat_id, scopes, redirect_uri, _now()),
        )


def consume_google_pending(state: str) -> Optional[dict[str, Any]]:
    """Atomically fetch + delete a pending row (one-shot). Returns None if absent.
    DELETE ... RETURNING is a single atomic statement, so concurrent callbacks can
    never both consume the same state (the loser gets None)."""
    with connect() as conn:
        row = conn.execute(
            "DELETE FROM google_oauth_pending WHERE state = ? RETURNING *", (state,)
        ).fetchone()
    return dict(row) if row else None


def prune_google_pending(older_than_seconds: int = 900) -> None:
    cutoff = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - older_than_seconds))
    with connect() as conn:
        conn.execute("DELETE FROM google_oauth_pending WHERE created_at < ?", (cutoff,))


# ---- whoop accounts + oauth pending ----------------------------------------

def list_whoop_accounts() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM whoop_accounts ORDER BY created_at").fetchall()
    return [dict(r) for r in rows]


def upsert_whoop_account(account_id: str, email: str, display_name: str, scopes: str) -> dict[str, Any]:
    now = _now()
    with connect() as conn:
        conn.execute(
            """INSERT INTO whoop_accounts
               (account_id, email, display_name, scopes, authorized, created_at, updated_at)
               VALUES (?, ?, ?, ?, 1, ?, ?)
               ON CONFLICT(account_id) DO UPDATE SET
                 email=excluded.email, display_name=excluded.display_name,
                 scopes=excluded.scopes, authorized=1, updated_at=excluded.updated_at""",
            (account_id, email, display_name, scopes, now, now),
        )
        row = conn.execute("SELECT * FROM whoop_accounts WHERE account_id = ?", (account_id,)).fetchone()
    return dict(row)


def delete_whoop_account(account_id: str) -> None:
    """Remove the account and strip its id from every agent's whoop_accounts csv."""
    with connect() as conn:
        conn.execute("DELETE FROM whoop_accounts WHERE account_id = ?", (account_id,))
        for a in conn.execute("SELECT name, whoop_accounts FROM agents").fetchall():
            ids = [x.strip() for x in (a["whoop_accounts"] or "").split(",") if x.strip()]
            if account_id in ids:
                kept = ",".join(x for x in ids if x != account_id)
                conn.execute("UPDATE agents SET whoop_accounts = ?, updated_at = ? WHERE name = ?",
                             (kept, _now(), a["name"]))


def assign_whoop_account(agent_id: str, account_id: str) -> None:
    """Add an account id to an agent's whoop_accounts csv (idempotent)."""
    a = get_agent(agent_id)
    if not a:
        return
    ids = [x.strip() for x in (a.get("whoop_accounts") or "").split(",") if x.strip()]
    if account_id not in ids:
        ids.append(account_id)
        update_agent(agent_id, whoop_accounts=",".join(ids))


def create_whoop_pending(state: str, redirect_uri: str, agent_id: str = "") -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO whoop_oauth_pending (state, agent_id, redirect_uri, created_at) "
            "VALUES (?, ?, ?, ?)",
            (state, agent_id, redirect_uri, _now()),
        )


def consume_whoop_pending(state: str) -> Optional[dict[str, Any]]:
    """Atomically fetch + delete a pending row (one-shot)."""
    with connect() as conn:
        row = conn.execute(
            "DELETE FROM whoop_oauth_pending WHERE state = ? RETURNING *", (state,)
        ).fetchone()
    return dict(row) if row else None


def prune_whoop_pending(older_than_seconds: int = 900) -> None:
    cutoff = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - older_than_seconds))
    with connect() as conn:
        conn.execute("DELETE FROM whoop_oauth_pending WHERE created_at < ?", (cutoff,))

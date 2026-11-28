"""Hybrid message store: SQLite + sqlite-vec (vec0) + FTS5.

- messages: canonical rows (source of truth).
- vec_messages: vec0 KNN over OpenAI embeddings (1024-dim, L2-normalized).
- fts_messages: FTS5 external-content mirror (unicode61 remove_diacritics 2,
  multilingual incl. Russian), kept in sync by triggers.

Retrieval is hybrid: vec KNN + FTS BM25 fused with Reciprocal Rank Fusion
(RRF, k=60). Scope is per-agent: 'own' = this agent's messages only, 'team' =
this agent + every agent sharing one of its delegation teams (delegate_groups),
'all' = every agent's messages. Without an OpenAI key the store still works in
FTS-only mode (keyword recall).
"""

from __future__ import annotations

import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

import sqlite_vec

DIM = 1024
RRF_K = 60

REPO_ROOT = Path(__file__).resolve().parents[2]
SHARED_DIR = Path(os.environ.get("PA_SHARED_DIR") or REPO_ROOT / "shared")
MEMORY_DB = SHARED_DIR / "memory.db"
CONFIG_DB = SHARED_DIR / "config.db"

_DDL = f"""
CREATE TABLE IF NOT EXISTS messages (
    id        INTEGER PRIMARY KEY,
    agent_id  TEXT NOT NULL,
    chat_id   TEXT NOT NULL DEFAULT '',
    direction TEXT NOT NULL DEFAULT '',
    role      TEXT NOT NULL DEFAULT '',
    content   TEXT NOT NULL,
    ts        INTEGER NOT NULL,
    embedded  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_messages_agent_ts ON messages(agent_id, ts);

CREATE VIRTUAL TABLE IF NOT EXISTS vec_messages USING vec0(
    message_id INTEGER PRIMARY KEY,
    agent_id   TEXT PARTITION KEY,
    ts         INTEGER,
    embedding  FLOAT[{DIM}]
);

CREATE VIRTUAL TABLE IF NOT EXISTS fts_messages USING fts5(
    content,
    content='messages',
    content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
    INSERT INTO fts_messages(rowid, content) VALUES (new.id, new.content);
END;
CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
    INSERT INTO fts_messages(fts_messages, rowid, content) VALUES('delete', old.id, old.content);
END;
CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE ON messages BEGIN
    INSERT INTO fts_messages(fts_messages, rowid, content) VALUES('delete', old.id, old.content);
    INSERT INTO fts_messages(rowid, content) VALUES (new.id, new.content);
END;

-- Keep the vec0 index in sync on delete. Separate (new-named) trigger so the
-- migration also lands on an existing memory.db via executescript(); without it
-- pruned/deleted messages would orphan their embeddings in vec_messages.
CREATE TRIGGER IF NOT EXISTS messages_ad_vec AFTER DELETE ON messages BEGIN
    DELETE FROM vec_messages WHERE message_id = old.id;
END;
"""


def connect() -> sqlite3.Connection:
    SHARED_DIR.mkdir(parents=True, exist_ok=True)
    fresh = not MEMORY_DB.exists()
    conn = sqlite3.connect(MEMORY_DB)
    conn.row_factory = sqlite3.Row
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")  # wait (not fail) when another writer holds the lock
    if fresh:
        try:
            os.chmod(MEMORY_DB, 0o600)
        except OSError:
            pass
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(_DDL)
    try:
        os.chmod(MEMORY_DB, 0o600)
    except OSError:
        pass


# ---- config.db reads (scope, keys) -----------------------------------------

def get_setting(key: str, default: str = "") -> str:
    try:
        c = sqlite3.connect(f"file:{CONFIG_DB}?mode=ro", uri=True)
        row = c.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        c.close()
        return row[0] if row else default
    except sqlite3.Error:
        return default


def get_agent_scope(agent_id: str) -> str:
    try:
        c = sqlite3.connect(f"file:{CONFIG_DB}?mode=ro", uri=True)
        row = c.execute("SELECT memory_scope FROM agents WHERE name = ?", (agent_id,)).fetchone()
        c.close()
        return (row[0] if row else "own") or "own"
    except sqlite3.Error:
        return "own"


def _csv_teams(raw: Optional[str]) -> set[str]:
    return {g.strip() for g in (raw or "").split(",") if g.strip()}


def get_team_agent_ids(agent_id: str) -> list[str]:
    """Agents whose memory the 'team' scope may read: this agent plus every
    enabled agent sharing at least one delegation team (delegate_groups). If the
    agent is in no team, returns just [agent_id] (degrades to 'own')."""
    try:
        c = sqlite3.connect(f"file:{CONFIG_DB}?mode=ro", uri=True)
        rows = c.execute("SELECT name, delegate_groups, enabled FROM agents").fetchall()
        c.close()
    except sqlite3.Error:
        return [agent_id]
    mine = next((_csv_teams(g) for n, g, _ in rows if n == agent_id), set())
    if not mine:
        return [agent_id]
    out = {agent_id}
    for name, groups, enabled in rows:
        if enabled and (_csv_teams(groups) & mine):
            out.add(name)
    return sorted(out)


# ---- writes ----------------------------------------------------------------

def add(
    agent_id: str,
    role: str,
    content: str,
    *,
    chat_id: str = "",
    direction: str = "",
    ts: Optional[int] = None,
    embedding: Optional[list[float]] = None,
) -> int:
    ts = ts if ts is not None else int(time.time())
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO messages(agent_id, chat_id, direction, role, content, ts, embedded) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (agent_id, chat_id, direction, role, content, ts, 1 if embedding else 0),
        )
        mid = int(cur.lastrowid)
        if embedding:
            conn.execute(
                "INSERT INTO vec_messages(message_id, agent_id, ts, embedding) VALUES (?, ?, ?, ?)",
                (mid, agent_id, ts, sqlite_vec.serialize_float32(embedding)),
            )
    return mid


# ---- prune -----------------------------------------------------------------

def prune(
    *,
    max_age_days: Optional[int] = None,
    max_per_agent: Optional[int] = None,
) -> int:
    """Delete old messages to bound growth. The vec0 + FTS5 rows follow via the
    AFTER DELETE triggers, so indexes stay in sync. Returns rows deleted.

    - max_age_days: drop messages older than N days (across all agents).
    - max_per_agent: keep only the newest N messages per agent.
    Either, both, or neither (a no-op) may be given.
    """
    deleted = 0
    with connect() as conn:
        if max_age_days is not None:
            cutoff = int(time.time()) - int(max_age_days) * 86400
            cur = conn.execute("DELETE FROM messages WHERE ts < ?", (cutoff,))
            deleted += cur.rowcount
        if max_per_agent is not None:
            agents = [r[0] for r in conn.execute(
                "SELECT DISTINCT agent_id FROM messages").fetchall()]
            for aid in agents:
                cur = conn.execute(
                    "DELETE FROM messages WHERE agent_id = ? AND id NOT IN "
                    "(SELECT id FROM messages WHERE agent_id = ? ORDER BY ts DESC, id DESC LIMIT ?)",
                    (aid, aid, int(max_per_agent)),
                )
                deleted += cur.rowcount
    return deleted


# ---- search ----------------------------------------------------------------

_WORD = re.compile(r"\w+", re.UNICODE)


def _fts_query(text: str) -> str:
    """OR-of-terms FTS5 query (any token matches). Avoids MATCH syntax errors
    from raw punctuation/quotes in user text."""
    terms = [t for t in _WORD.findall(text) if len(t) > 1]
    return " OR ".join(f'"{t}"' for t in terms[:32])


def search(
    agent_id: str,
    query_text: str,
    *,
    query_embedding: Optional[list[float]] = None,
    scope: str = "own",
    limit: int = 8,
) -> list[dict[str, Any]]:
    # allowed = None means no agent filter ('all'); otherwise the set of agent_ids
    # whose memory is visible ('own' = just self, 'team' = self + teammates).
    if scope == "all":
        allowed: Optional[set[str]] = None
    elif scope == "team":
        allowed = set(get_team_agent_ids(agent_id))
    else:
        allowed = {agent_id}
    fts_q = _fts_query(query_text)
    with connect() as conn:
        vec_rows: dict[int, int] = {}
        if query_embedding:
            qv = sqlite_vec.serialize_float32(query_embedding)
            if allowed is None:
                sql = ("SELECT message_id, distance FROM vec_messages "
                       "WHERE embedding MATCH ? AND k = ? ORDER BY distance")
                params: tuple = (qv, limit * 2)
                hits = [(int(r[0]), None) for r in conn.execute(sql, params).fetchall()]
            elif len(allowed) == 1:
                # single agent → partition-pruned KNN (vec0 supports '=' on the key)
                sql = ("SELECT message_id, distance FROM vec_messages "
                       "WHERE embedding MATCH ? AND k = ? AND agent_id = ? ORDER BY distance")
                params = (qv, limit * 2, next(iter(allowed)))
                hits = [(int(r[0]), None) for r in conn.execute(sql, params).fetchall()]
            else:
                # team → over-fetch unfiltered, then keep only teammates' rows
                # (avoids relying on vec0 IN-filtering of the partition key)
                sql = ("SELECT message_id, agent_id, distance FROM vec_messages "
                       "WHERE embedding MATCH ? AND k = ? ORDER BY distance")
                params = (qv, limit * 8)
                hits = [(int(r[0]), r[1]) for r in conn.execute(sql, params).fetchall()
                        if r[1] in allowed]
            for rank, (mid, _aid) in enumerate(hits):
                vec_rows[mid] = rank + 1

        fts_rows: dict[int, int] = {}
        if fts_q:
            if allowed is None:
                scope_clause, scope_params = "", ()
            else:
                qmarks = ",".join("?" for _ in allowed)
                scope_clause = f"AND m.agent_id IN ({qmarks})"
                scope_params = tuple(allowed)
            sql = (
                "SELECT f.rowid FROM fts_messages f JOIN messages m ON m.id = f.rowid "
                f"WHERE fts_messages MATCH ? {scope_clause} ORDER BY bm25(fts_messages) LIMIT ?"
            )
            params = (fts_q, *scope_params, limit * 2)
            for rank, r in enumerate(conn.execute(sql, params).fetchall()):
                fts_rows[int(r[0])] = rank + 1

        ids = set(vec_rows) | set(fts_rows)
        if not ids:
            return []
        scored = []
        for mid in ids:
            score = 0.0
            if mid in vec_rows:
                score += 1.0 / (RRF_K + vec_rows[mid])
            if mid in fts_rows:
                score += 1.0 / (RRF_K + fts_rows[mid])
            scored.append((score, mid))
        scored.sort(reverse=True)
        top = [mid for _, mid in scored[:limit]]
        qmarks = ",".join("?" for _ in top)
        rows = conn.execute(
            f"SELECT id, agent_id, role, content, ts FROM messages WHERE id IN ({qmarks})",
            top,
        ).fetchall()
        by_id = {int(r["id"]): dict(r) for r in rows}
        out = []
        for score, mid in scored[:limit]:
            r = by_id.get(mid)
            if r:
                r["score"] = round(score, 6)
                out.append(r)
        return out

"""Memory MCP server (FastMCP, stdio).

Launched per-agent from agents/<name>/.mcp.json with PA_AGENT_ID set. Exposes
two tools the agent calls: memory_add (persist a turn) and memory_search
(recall). Scope (own/all) and enabled-state are read from config.db at runtime,
so admin toggles apply without restarting the agent. Logs only to stderr.
"""

from __future__ import annotations

import os
import sys
import time

from mcp.server.fastmcp import FastMCP

from .. import embedder, store

AGENT_ID = os.environ.get("PA_AGENT_ID", "default")

mcp = FastMCP("memory")


def _enabled() -> bool:
    return store.get_setting("memory_enabled", "1") != "0"


@mcp.tool()
def memory_add(role: str, content: str, chat_id: str = "", direction: str = "") -> str:
    """Persist a message to long-term memory. Call once for the user's message
    and once for your reply each turn. role: 'user' or 'assistant'."""
    if not _enabled():
        return "memory is disabled"
    if not content.strip():
        return "empty content — not stored"
    emb = None
    try:
        if embedder.have_key():
            emb = embedder.embed_one(content)
    except Exception as e:  # embedding is best-effort; FTS still works
        sys.stderr.write(f"memory: embed failed: {e}\n")
    mid = store.add(AGENT_ID, role, content, chat_id=chat_id, direction=direction, embedding=emb)
    return f"stored (id={mid}, embedded={bool(emb)})"


@mcp.tool()
def memory_search(query: str, limit: int = 8) -> str:
    """Search long-term memory (hybrid semantic + keyword). Use when the user
    refers to something discussed earlier, or asks what they told you before."""
    if not _enabled():
        return "memory is disabled"
    scope = store.get_agent_scope(AGENT_ID)
    emb = None
    try:
        if embedder.have_key():
            emb = embedder.embed_one(query)
    except Exception as e:
        sys.stderr.write(f"memory: embed failed: {e}\n")
    rows = store.search(AGENT_ID, query, query_embedding=emb, scope=scope, limit=limit)
    if not rows:
        return "no relevant memories found"
    out = []
    for r in rows:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(r["ts"]))
        tag = "" if r["agent_id"] == AGENT_ID else f" [{r['agent_id']}]"
        out.append(f"- ({when}{tag} {r['role'] or '?'}) {r['content']}")
    return "\n".join(out)


def main() -> None:
    store.init_db()
    sys.stderr.write(f"memory MCP: agent={AGENT_ID} scope={store.get_agent_scope(AGENT_ID)} db={store.MEMORY_DB}\n")
    mcp.run()

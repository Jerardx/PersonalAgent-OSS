"""Read-only Telegram userbot MCP (FastMCP, stdio).

Loaded per-agent with PA_AGENT_ID. Every tool checks config.db userbot_access
for this agent, so access is granted/revoked from the admin at runtime. The
client connects lazily (no Telegram connection until a tool is actually used).
Strictly read-only — no send/delete tools are exposed, and the session string
is never returned. Logs only to stderr.
"""

from __future__ import annotations

import asyncio
import os
import sys

from mcp.server.fastmcp import FastMCP

from .. import client as uc

AGENT_ID = os.environ.get("PA_AGENT_ID", "default")

mcp = FastMCP("userbot")
_client = None
# Telethon isn't safe for concurrent operations on one connection. The MCP holds
# a single shared client, so serialize every tool call through this lock —
# otherwise two simultaneous reads can corrupt the connection state or hang.
_lock = asyncio.Lock()


def _check_access() -> None:
    if not uc.agent_allowed(AGENT_ID):
        raise PermissionError(f"agent '{AGENT_ID}' is not allowed to use the Telegram userbot")


async def _get():
    global _client
    if _client is None:
        _client = uc._client()
    if not _client.is_connected():
        await _client.connect()
    if not await _client.is_user_authorized():
        raise RuntimeError("userbot is not logged in — authorize it in the admin")
    return _client


def _coerce(chat: str):
    s = chat.strip()
    if s.lstrip("-").isdigit():
        return int(s)
    return s[1:] if s.startswith("@") else s


@mcp.tool()
async def search_contacts(query: str, limit: int = 20) -> str:
    """Search your Telegram contacts/users by name or @username (read-only)."""
    _check_access()
    from telethon.tl.functions.contacts import SearchRequest

    async with _lock:
        c = await _get()
        res = await c(SearchRequest(q=query, limit=limit))
        out = []
        for u in res.users:
            name = f"{u.first_name or ''} {u.last_name or ''}".strip()
            handle = f" @{u.username}" if u.username else ""
            out.append(f"- {name}{handle} (id {u.id})")
    return "\n".join(out) or "no contacts found"


@mcp.tool()
async def list_dialogs(limit: int = 30) -> str:
    """List your recent Telegram chats with their ids (read-only)."""
    _check_access()
    async with _lock:
        c = await _get()
        out = []
        async for d in c.iter_dialogs(limit=limit):
            kind = "group" if d.is_group else "channel" if d.is_channel else "user"
            out.append(f"- {d.name} ({kind}, id {d.id})")
    return "\n".join(out) or "no dialogs"


@mcp.tool()
async def read_recent_messages(chat: str, limit: int = 20, query: str = "") -> str:
    """Read recent messages from a chat by @username, numeric id, or exact name.
    Optional `query` does a server-side text search within that chat. Read-only."""
    _check_access()
    async with _lock:
        c = await _get()
        entity = await c.get_entity(_coerce(chat))
        out = []
        async for m in c.iter_messages(entity, limit=limit, search=query or None):
            when = m.date.strftime("%Y-%m-%d %H:%M") if m.date else "?"
            txt = (m.message or "").replace("\n", " ")
            out.append(f"[{when}] {m.sender_id}: {txt}")
    return "\n".join(reversed(out)) or "no messages"


@mcp.tool()
async def list_participants(chat: str, limit: int = 0) -> str:
    """List members of a group/channel by @username, numeric id, or exact name.
    `limit` 0 means everyone. One line per member: id, name, @username.
    Use it to compare membership between two chats. Read-only."""
    _check_access()
    async with _lock:
        c = await _get()
        entity = await c.get_entity(_coerce(chat))
        out = []
        async for u in c.iter_participants(entity, limit=limit or None):
            name = f"{u.first_name or ''} {u.last_name or ''}".strip() or "(без имени)"
            handle = f" @{u.username}" if u.username else ""
            tags = " [bot]" if getattr(u, "bot", False) else ""
            if getattr(u, "deleted", False):
                tags += " [удалённый аккаунт]"
            out.append(f"{u.id}\t{name}{handle}{tags}")
    return f"участников: {len(out)}\n" + "\n".join(out) if out else "no participants"


def main() -> None:
    sys.stderr.write(
        f"userbot MCP: agent={AGENT_ID} allowed={uc.agent_allowed(AGENT_ID)}\n"
    )
    mcp.run()

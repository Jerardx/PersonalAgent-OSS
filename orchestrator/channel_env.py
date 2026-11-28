"""Bridge config.db → per-agent on-disk channel state.

- write_channel_env(): materialise agents/<name>/.channel/.env from the DB
  (bot token + shared API keys the plugin needs) at launch.
- access.json helpers: read/write the plugin's allowlist + DM policy.

This keeps the canonical config in config.db while satisfying "all settings
inside the project folder" — the plugin reads .channel/ at runtime.
"""

from __future__ import annotations

import json
import os
from typing import Any

from . import config_db
from .paths import agent_access_json, agent_channel_dir, agent_env_file


def write_channel_env(name: str) -> None:
    """Write .channel/.env (0600) from the DB. Token + ElevenLabs key (for
    in-plugin voice transcription)."""
    agent = config_db.get_agent(name)
    if not agent:
        raise KeyError(f"unknown agent: {name}")
    channel = agent_channel_dir(name)
    channel.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(channel, 0o700)
    except OSError:
        pass
    lines = [f"TELEGRAM_BOT_TOKEN={agent['bot_token']}"]
    eleven = config_db.get_setting("elevenlabs_api_key")
    if eleven:
        lines.append(f"ELEVENLABS_API_KEY={eleven}")
    env_path = agent_env_file(name)
    tmp = env_path.with_suffix(".env.tmp")
    tmp.write_text("\n".join(lines) + "\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, env_path)


# ---- access.json (allowlist + policy) --------------------------------------

DEFAULT_ACCESS = {
    "dmPolicy": "pairing",
    "allowFrom": [],
    "groups": {},
    "pending": {},
}


def read_access(name: str) -> dict[str, Any]:
    path = agent_access_json(name)
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return dict(DEFAULT_ACCESS)


def write_access(name: str, data: dict[str, Any]) -> None:
    """Atomic 0600 write. The plugin re-reads access.json on every inbound
    message, so changes take effect without a restart."""
    path = agent_access_json(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def add_allow(name: str, user_id: str) -> dict[str, Any]:
    data = read_access(name)
    if user_id not in data.get("allowFrom", []):
        data.setdefault("allowFrom", []).append(user_id)
    write_access(name, data)
    return data


def remove_allow(name: str, user_id: str) -> dict[str, Any]:
    data = read_access(name)
    data["allowFrom"] = [u for u in data.get("allowFrom", []) if u != user_id]
    write_access(name, data)
    return data


def set_policy(name: str, policy: str) -> dict[str, Any]:
    if policy not in ("pairing", "allowlist", "disabled"):
        raise ValueError(f"invalid dmPolicy: {policy}")
    data = read_access(name)
    data["dmPolicy"] = policy
    write_access(name, data)
    return data


def add_group(name: str, group_id: str, require_mention: bool = True,
              allow_from: list[str] | None = None) -> dict[str, Any]:
    """Enable a group the bot may work in. group_id is the supergroup id
    (negative, -100… prefix). requireMention=True → respond only to @mentions
    and replies. allow_from restricts which members can trigger it (empty = any)."""
    data = read_access(name)
    data.setdefault("groups", {})[str(group_id)] = {
        "requireMention": bool(require_mention),
        "allowFrom": [str(u) for u in (allow_from or [])],
    }
    write_access(name, data)
    return data


def remove_group(name: str, group_id: str) -> dict[str, Any]:
    data = read_access(name)
    data.get("groups", {}).pop(str(group_id), None)
    write_access(name, data)
    return data


def approve_pending(name: str, code: str) -> dict[str, Any]:
    """Approve a pairing code: move sender to allowFrom, drop the pending entry,
    and drop the approved/<senderId> marker so the plugin sends the confirmation."""
    data = read_access(name)
    pending = data.get("pending", {})
    entry = pending.get(code)
    if not entry:
        raise KeyError(f"no pending pairing code {code!r}")
    sid = entry["senderId"]
    cid = entry.get("chatId", sid)
    if sid not in data.get("allowFrom", []):
        data.setdefault("allowFrom", []).append(sid)
    pending.pop(code, None)
    write_access(name, data)
    approved = agent_channel_dir(name) / "approved"
    approved.mkdir(parents=True, exist_ok=True)
    (approved / sid).write_text(cid)
    return data

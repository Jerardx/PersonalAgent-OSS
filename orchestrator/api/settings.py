"""Global settings API: API keys + feature flags.

Keys (OpenAI, ElevenLabs, Telegram api_id/hash) are returned masked — never in
full. memory_enabled is a non-secret boolean flag.
"""

from __future__ import annotations

from fastapi import APIRouter

from .. import channel_env, config_db
from ..models import SettingsUpdate

router = APIRouter(prefix="/api/settings", tags=["settings"])


# non-secret settings shown in full (the operator must verify them, e.g. against
# the registered OAuth redirect URI) rather than masked.
_PLAIN_KEYS = {"google_oauth_redirect_base", "whoop_oauth_redirect_base"}


def _resp() -> dict:
    keys = {}
    for k, v in config_db.all_settings().items():
        if k in _PLAIN_KEYS:
            keys[k] = {"set": bool(v), "hint": v, "value": v, "plain": True}
        else:
            keys[k] = {"set": bool(v), "hint": (v[:4] + "…") if v else ""}
    return {
        "keys": keys,
        "memory_enabled": config_db.get_setting("memory_enabled", "1") != "0",
    }


@router.get("")
def get_settings():
    return _resp()


@router.put("")
def put_settings(req: SettingsUpdate):
    fields = req.model_dump(exclude_none=True)
    mem = fields.pop("memory_enabled", None)
    for k, v in fields.items():
        config_db.set_setting(k, v)
    if mem is not None:
        config_db.set_setting("memory_enabled", "1" if mem else "0")
    # Propagate an ElevenLabs key change to agents' .channel/.env (next restart).
    if "elevenlabs_api_key" in fields:
        for a in config_db.list_agents():
            try:
                channel_env.write_channel_env(a["name"])
            except Exception:
                pass
    return _resp()

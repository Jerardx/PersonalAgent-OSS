"""Central path + constant helpers for the orchestrator.

Everything lives inside the project folder (the repo root = parent of this
package). Per-agent state is under agents/<name>/.
"""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = Path(os.environ.get("PA_AGENTS_DIR") or REPO_ROOT / "agents")
SHARED_DIR = Path(os.environ.get("PA_SHARED_DIR") or REPO_ROOT / "shared")

CONFIG_DB = SHARED_DIR / "config.db"
SCHEDULER_DB = SHARED_DIR / "scheduler.db"
TASKS_DB = SHARED_DIR / "tasks.db"
GOOGLE_DIR = SHARED_DIR / "google"  # per-account OAuth token files (0600, git-ignored)

# The forked channel plugin, loaded as a local-development channel.
PLUGIN_CHANNEL = "plugin:telegram@personalagent"

# tmux session name for an agent.
def session_name(agent_name: str) -> str:
    return f"pa-{agent_name}"


def agent_dir(name: str) -> Path:
    return AGENTS_DIR / name


def agent_channel_dir(name: str) -> Path:
    return agent_dir(name) / ".channel"


def agent_inbox_dir(name: str) -> Path:
    return agent_dir(name) / "data" / "inbox"


def agent_logs_dir(name: str) -> Path:
    return agent_dir(name) / "data" / "logs"


def agent_claude_md(name: str) -> Path:
    return agent_dir(name) / "CLAUDE.md"


def agent_settings_json(name: str) -> Path:
    return agent_dir(name) / ".claude" / "settings.json"


def agent_env_file(name: str) -> Path:
    return agent_channel_dir(name) / ".env"


def agent_access_json(name: str) -> Path:
    return agent_channel_dir(name) / "access.json"


def agent_start_command(name: str) -> Path:
    return agent_dir(name) / "start.command"

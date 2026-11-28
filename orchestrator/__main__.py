"""Run the admin/orchestrator: python -m orchestrator"""

from __future__ import annotations

import os

import uvicorn


def main() -> None:
    host = os.environ.get("PA_HOST", "127.0.0.1")
    port = int(os.environ.get("PA_PORT", "8765"))
    # No --reload in normal operation: the orchestrator is the long-lived
    # supervisor (and will own APScheduler in M6).
    uvicorn.run("orchestrator.app:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()

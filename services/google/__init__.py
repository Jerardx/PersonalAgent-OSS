"""Google connector: shared OAuth/token client + a per-agent Gmail/Calendar MCP.

`client.py` is imported by BOTH the orchestrator (orchestrator/api/google.py — the
admin OAuth dance + account management) and the per-agent MCP
(services/google/google_mcp — runtime Gmail/Calendar tools + token refresh).
"""

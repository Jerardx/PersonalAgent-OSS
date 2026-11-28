"""Pydantic request/response schemas for the admin API."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Model = Literal["sonnet", "opus"]
PermMode = Literal["bypassPermissions", "default"]
Runtime = Literal["claude", "codex"]
# Codex model id — goes onto the codex command line, so keep it to a safe charset.
CodexModel = Field(default=None, pattern=r"^[A-Za-z0-9._:-]{0,64}$")
MemScope = Literal["own", "team", "all"]
DmPolicy = Literal["pairing", "allowlist", "disabled"]


class AgentCreate(BaseModel):
    name: str = Field(..., description="lowercase, [a-z0-9_-], unique")
    bot_token: str = ""
    model: Model = "sonnet"
    permission_mode: PermMode = "bypassPermissions"
    memory_scope: MemScope = "own"
    notes: str = ""


class AgentUpdate(BaseModel):
    bot_token: Optional[str] = None
    runtime: Optional[Runtime] = None
    model: Optional[Model] = None
    codex_model: Optional[str] = CodexModel
    permission_mode: Optional[PermMode] = None
    memory_scope: Optional[MemScope] = None
    userbot_access: Optional[bool] = None
    delegate_allow: Optional[bool] = None
    delegate_groups: Optional[str] = None  # csv of delegation team names
    google_accounts: Optional[str] = None  # csv of assigned Google account ids
    whoop_accounts: Optional[str] = None   # csv of assigned WHOOP account ids
    self_connect_allow: Optional[bool] = None  # may the user connect Google/WHOOP from chat?
    agent_admin_allow: Optional[bool] = None   # may this bot create/manage other bots from chat?
    enabled: Optional[bool] = None
    enabled_skills: Optional[str] = None  # csv of shared skill names
    notes: Optional[str] = None


class ClaudeMd(BaseModel):
    content: str


class AllowReq(BaseModel):
    user_id: str


class PolicyReq(BaseModel):
    policy: DmPolicy


class GroupReq(BaseModel):
    group_id: str
    require_mention: bool = True
    allow_from: list[str] = []


class ApproveReq(BaseModel):
    code: str


class InjectReq(BaseModel):
    text: str


class KeyReq(BaseModel):
    key: str  # a named navigation key (Up/Down/Left/Right/Enter/Escape/Space/Tab/BSpace/BTab)


class McpSet(BaseModel):
    mcps: list[str]  # the catalog MCP servers this agent should have


class CodeReq(BaseModel):
    code: str


class PasswordReq(BaseModel):
    password: str


class ScheduleCreate(BaseModel):
    agent: str
    prompt: str
    trigger: Literal["cron", "interval", "date"]
    cron: Optional[str] = None       # "0 9 * * *" (cron)
    seconds: Optional[int] = None    # interval seconds
    date: Optional[str] = None       # ISO datetime (one-shot)
    description: str = ""


class SettingsUpdate(BaseModel):
    openai_api_key: Optional[str] = None
    elevenlabs_api_key: Optional[str] = None
    telegram_api_id: Optional[str] = None
    telegram_api_hash: Optional[str] = None
    google_oauth_client_id: Optional[str] = None
    google_oauth_client_secret: Optional[str] = None
    google_oauth_redirect_base: Optional[str] = None
    whoop_oauth_client_id: Optional[str] = None
    whoop_oauth_client_secret: Optional[str] = None
    whoop_oauth_redirect_base: Optional[str] = None
    hikerapi_key: Optional[str] = None
    memory_enabled: Optional[bool] = None


class GoogleConnectStart(BaseModel):
    # optional scope preset for the admin flow; defaults to the full configured set
    preset: Optional[Literal["full", "calendar_only", "readonly"]] = None


class GoogleWriteToggle(BaseModel):
    write_enabled: bool


TaskStatus = Literal["open", "in_progress", "blocked", "review", "done"]


class TaskCreate(BaseModel):
    agent: str
    title: str
    detail: str = ""
    due: str = ""
    status: TaskStatus = "open"
    chat_id: str = ""
    thread_id: str = ""


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    status: Optional[TaskStatus] = None
    detail: Optional[str] = None
    due: Optional[str] = None
    chat_id: Optional[str] = None
    thread_id: Optional[str] = None


class TaskNoteReq(BaseModel):
    note: str


class LoginReq(BaseModel):
    password: str
    remember: bool = False


class DelegateReq(BaseModel):
    agent: str       # the delegator (the calling agent)
    target: str      # the agent to hand the sub-task to
    prompt: str


class ReportBackReq(BaseModel):
    delegation_id: str
    result: str

export type Model = 'sonnet' | 'opus'
export type PermMode = 'bypassPermissions' | 'default'
export type Runtime = 'claude' | 'codex'
export type MemScope = 'own' | 'team' | 'all'
export type DmPolicy = 'pairing' | 'allowlist' | 'disabled'
export type AgentState =
  | 'ready'
  | 'confirming'
  | 'starting'
  | 'exited'
  | 'stopped'

export interface AgentConfig {
  name: string
  runtime: Runtime
  model: Model
  codex_model: string
  permission_mode: PermMode
  memory_scope: MemScope
  userbot_access: number
  delegate_allow: number
  delegate_groups: string
  google_accounts: string
  whoop_accounts: string
  self_connect_allow: number
  agent_admin_allow: number
  enabled: number
  enabled_skills: string
  notes: string
  created_at: string
  updated_at: string
  bot_token_set: boolean
  bot_token_hint: string
  workspace_exists: boolean
  available_skills?: { name: string; default_on: boolean }[]
}

export interface Pending {
  senderId: string
  chatId: string
  createdAt: number
  expiresAt: number
  replies?: number
}

export interface GroupPolicy {
  requireMention: boolean
  allowFrom: string[]
}

export interface Access {
  dmPolicy: DmPolicy
  allowFrom: string[]
  groups: Record<string, GroupPolicy>
  pending: Record<string, Pending>
}

export interface AgentView {
  config: AgentConfig
  running: boolean
  state: AgentState
  tail?: string
  claude_md?: string
  access?: Access
}

export interface SkillInfo {
  name: string
  default_on: boolean
  description: string
  agents: string[]
}

export interface McpServer {
  name: string
  enabled: boolean
  known: boolean
  weight: number
  desc: string
  command?: string
  args?: string[]
}

export interface McpAgent {
  agent: string
  servers: McpServer[]
  total_weight: number
}

export type SettingsMasked = Record<string, { set: boolean; hint: string; value?: string; plain?: boolean }>

export interface SettingsResponse {
  keys: SettingsMasked
  memory_enabled: boolean
}

export interface GoogleStatus {
  available: boolean
  configured: boolean
  redirect_uri: string
  redirect_base: string
}

export interface GoogleAccount {
  account_id: string
  email: string
  display_name: string
  scopes: string[]
  write_enabled: boolean
  authorized: boolean
  connected_via: string
  connected_by: string
  assigned_to: string[]
  updated_at: string
}

export interface WhoopAccount {
  account_id: string
  email: string
  display_name: string
  scopes: string[]
  authorized: boolean
  assigned_to: string[]
  updated_at: string
}

export interface WhoopStatus {
  available: boolean
  configured: boolean
  redirect_uri: string
  redirect_base: string
  accounts: WhoopAccount[]
  enabled_for: string[]
}

export interface UserbotStatus {
  configured: boolean
  authorized: boolean
  user?: string | null
  username?: string | null
  error?: string
}

export interface Schedule {
  id: string
  name: string
  agent: string
  prompt: string
  trigger: string
  trigger_kind?: string
  trigger_detail?: Record<string, string | number>
  paused: boolean
  next_run: string | null
}

export interface TaskNote {
  id: number
  ts: string
  note: string
}

export interface Task {
  id: number
  agent_id: string
  title: string
  status: string
  detail: string
  due: string
  chat_id: string
  thread_id: string
  created_at: string
  updated_at: string
  notes?: TaskNote[]
}

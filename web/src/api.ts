import type { AgentView, Access, SettingsResponse, Schedule, UserbotStatus, SkillInfo, Task, McpAgent, GoogleStatus, GoogleAccount, WhoopStatus } from './types'

const TOKEN_KEY = 'pa.token'
let _token = localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY) || ''
let _onUnauthorized: (() => void) | null = null

export function setToken(t: string, remember: boolean) {
  _token = t
  localStorage.removeItem(TOKEN_KEY)
  sessionStorage.removeItem(TOKEN_KEY)
  ;(remember ? localStorage : sessionStorage).setItem(TOKEN_KEY, t)
}
export function clearToken() {
  _token = ''
  localStorage.removeItem(TOKEN_KEY)
  sessionStorage.removeItem(TOKEN_KEY)
}
export function onUnauthorized(cb: () => void) {
  _onUnauthorized = cb
}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  if (body) headers['content-type'] = 'application/json'
  if (_token) headers['authorization'] = `Bearer ${_token}`
  const res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined })
  if (res.status === 401) {
    clearToken()
    _onUnauthorized?.()
    throw new Error('401: unauthorized')
  }
  if (!res.ok) {
    let detail = res.statusText
    try {
      const j = await res.json()
      detail = (j as any).detail ?? detail
    } catch {
      /* ignore */
    }
    throw new Error(`${res.status}: ${detail}`)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export const api = {
  listAgents: () => req<AgentView[]>('GET', '/api/agents'),
  getAgent: (n: string) => req<AgentView>('GET', `/api/agents/${n}`),
  createAgent: (b: Record<string, unknown>) => req<AgentView>('POST', '/api/agents', b),
  updateAgent: (n: string, b: Record<string, unknown>) =>
    req<AgentView>('PATCH', `/api/agents/${n}`, b),
  deleteAgent: (n: string) => req<{ deleted: string }>('DELETE', `/api/agents/${n}`),

  start: (n: string) => req('POST', `/api/agents/${n}/start`),
  stop: (n: string) => req('POST', `/api/agents/${n}/stop`),
  restart: (n: string, fresh = false) => req('POST', `/api/agents/${n}/restart${fresh ? '?fresh=true' : ''}`),
  tail: (n: string, lines = 120) =>
    req<{ tail: string }>('GET', `/api/agents/${n}/tail?lines=${lines}`),
  inject: (n: string, text: string) => req('POST', `/api/agents/${n}/inject`, { text }),
  key: (n: string, key: string) => req('POST', `/api/agents/${n}/key`, { key }),

  getClaudeMd: (n: string) => req<{ content: string }>('GET', `/api/agents/${n}/claude_md`),
  putClaudeMd: (n: string, content: string) =>
    req('PUT', `/api/agents/${n}/claude_md`, { content }),

  getAccess: (n: string) => req<Access>('GET', `/api/agents/${n}/access`),
  addAllow: (n: string, user_id: string) =>
    req<Access>('POST', `/api/agents/${n}/allow`, { user_id }),
  removeAllow: (n: string, user_id: string) =>
    req<Access>('DELETE', `/api/agents/${n}/allow/${user_id}`),
  setPolicy: (n: string, policy: string) =>
    req<Access>('POST', `/api/agents/${n}/policy`, { policy }),
  approve: (n: string, code: string) =>
    req<Access>('POST', `/api/agents/${n}/approve`, { code }),
  addGroup: (n: string, body: Record<string, unknown>) =>
    req<Access>('POST', `/api/agents/${n}/group`, body),
  removeGroup: (n: string, groupId: string) =>
    req<Access>('DELETE', `/api/agents/${n}/group/${encodeURIComponent(groupId)}`),

  listSkills: () => req<SkillInfo[]>('GET', '/api/skills'),
  listMcp: () => req<McpAgent[]>('GET', '/api/mcp'),
  setMcp: (n: string, mcps: string[]) => req<{ ok: boolean }>('PUT', `/api/agents/${n}/mcp`, { mcps }),

  getSettings: () => req<SettingsResponse>('GET', '/api/settings'),
  putSettings: (b: Record<string, unknown>) => req<SettingsResponse>('PUT', '/api/settings', b),

  userbotStatus: () => req<UserbotStatus>('GET', '/api/userbot/status'),
  userbotStart: () => req<Record<string, unknown>>('POST', '/api/userbot/login/start'),
  userbotCode: (code: string) => req<Record<string, unknown>>('POST', '/api/userbot/login/code', { code }),
  userbotPassword: (password: string) =>
    req<Record<string, unknown>>('POST', '/api/userbot/login/password', { password }),
  userbotLogout: () => req('POST', '/api/userbot/logout'),

  googleStatus: () => req<GoogleStatus>('GET', '/api/google/status'),
  googleAccounts: () => req<GoogleAccount[]>('GET', '/api/google/accounts'),
  googleConnectStart: (preset?: string) =>
    req<{ authorize_url: string; redirect_uri: string }>('POST', '/api/google/admin/connect/start', { preset }),
  googleSetWrite: (id: string, write_enabled: boolean) =>
    req<GoogleAccount>('PATCH', `/api/google/accounts/${id}`, { write_enabled }),
  googleDisconnect: (id: string) =>
    req<{ ok: boolean }>('POST', `/api/google/admin/${id}/disconnect`),

  whoopStatus: () => req<WhoopStatus>('GET', '/api/whoop/status'),
  whoopConnectStart: () =>
    req<{ authorize_url: string; redirect_uri: string }>('POST', '/api/whoop/connect/start'),
  whoopDisconnect: (id: string) =>
    req<{ ok: boolean }>('POST', `/api/whoop/${id}/disconnect`),

  listSchedules: () => req<Schedule[]>('GET', '/api/schedules'),
  addSchedule: (b: Record<string, unknown>) => req<Schedule>('POST', '/api/schedules', b),
  updateSchedule: (id: string, b: Record<string, unknown>) =>
    req<Schedule>('PUT', `/api/schedules/${id}`, b),
  pauseSchedule: (id: string) => req('POST', `/api/schedules/${id}/pause`),
  resumeSchedule: (id: string) => req('POST', `/api/schedules/${id}/resume`),
  deleteSchedule: (id: string) => req('DELETE', `/api/schedules/${id}`),

  listTasks: () => req<Task[]>('GET', '/api/tasks'),
  getTask: (id: number) => req<Task>('GET', `/api/tasks/${id}`),
  createTask: (b: Record<string, unknown>) => req<Task>('POST', '/api/tasks', b),
  updateTask: (id: number, b: Record<string, unknown>) => req<Task>('PATCH', `/api/tasks/${id}`, b),
  addTaskNote: (id: number, note: string) => req<Task>('POST', `/api/tasks/${id}/note`, { note }),
  deleteTask: (id: number) => req('DELETE', `/api/tasks/${id}`),

  authStatus: () => req<{ password_set: boolean; authed: boolean }>('GET', '/api/auth/status'),
  login: (password: string, remember: boolean) =>
    req<{ token: string; expires: number }>('POST', '/api/auth/login', { password, remember }),
  logout: () => req('POST', '/api/auth/logout'),
}

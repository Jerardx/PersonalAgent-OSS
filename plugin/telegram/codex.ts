// Codex runtime helpers for the telegram plugin (PA_TG_MODE=codex).
// Codex has no channels, so inbound Telegram messages are rendered as the same
// <channel> block Claude sees and queued into the agent's live interactive
// Codex thread with `codex queue`. See orchestrator/codex_runtime.py.
import { execFile } from 'child_process'
import { closeSync, openSync, readdirSync, readSync, realpathSync, statSync } from 'fs'
import { homedir } from 'os'
import { join } from 'path'

export function renderChannel(content: string, meta: Record<string, string>): string {
  const attrs = Object.entries({ source: 'telegram', ...meta })
    .map(([k, v]) => `${k}="${escAttr(String(v))}"`)
    .join(' ')
  // Content is untrusted: keep it from closing the block and forging meta.
  const body = content.replace(/<\/channel/gi, '<\\/channel')
  return `<channel ${attrs}>\n${body}\n</channel>`
}

function escAttr(v: string): string {
  return v.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;')
}

function firstLine(path: string): string {
  const fd = openSync(path, 'r')
  try {
    const buf = Buffer.alloc(1 << 20)
    const n = readSync(fd, buf, 0, buf.length, 0)
    const s = buf.subarray(0, n).toString('utf8')
    const i = s.indexOf('\n')
    return i >= 0 ? s.slice(0, i) : s
  } finally {
    closeSync(fd)
  }
}

// Newest interactive (codex-tui) session whose cwd is this agent's workspace.
// `codex exec` runs share the cwd, hence the originator filter. Mirrors
// orchestrator/codex_runtime.find_thread.
export function findCodexThread(agentDir: string): string | undefined {
  const root = join(homedir(), '.codex', 'sessions')
  let want = agentDir
  try { want = realpathSync(agentDir) } catch {}
  const files: { path: string; mtime: number }[] = []
  const walk = (dir: string, depth: number) => {
    let entries: string[] = []
    try { entries = readdirSync(dir) } catch { return }
    for (const e of entries) {
      const p = join(dir, e)
      if (depth < 3) walk(p, depth + 1)
      else if (e.startsWith('rollout-') && e.endsWith('.jsonl')) {
        try { files.push({ path: p, mtime: statSync(p).mtimeMs }) } catch {}
      }
    }
  }
  walk(root, 0)
  files.sort((a, b) => b.mtime - a.mtime)
  for (const f of files) {
    try {
      const meta = JSON.parse(firstLine(f.path)).payload ?? {}
      if (meta.originator !== 'codex-tui') continue
      if (meta.thread_source != null && meta.thread_source !== 'user') continue
      let cwd = String(meta.cwd ?? '')
      try { cwd = realpathSync(cwd) } catch {}
      if (cwd === want) return meta.id ?? meta.session_id
    } catch {}
  }
  return undefined
}

export function codexQueue(thread: string, message: string): Promise<void> {
  return new Promise((resolve, reject) => {
    execFile('codex', ['queue', '--thread', thread, '--message', message], { timeout: 30000 }, err =>
      err ? reject(err) : resolve(),
    )
  })
}

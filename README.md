# PersonalAgent

A personal assistant built on **Claude Code**, reachable from **Telegram**. You message a bot,
the message lands in a long-running Claude Code session that has memory, tools, your Telegram
account (read-only), voice transcription, and scheduling — and it replies back in Telegram.

It runs **many bots from one place**: *one plugin process = one bot = one agent = one workspace*,
all managed from a local **web admin panel**.

## What it does

- **Telegram gateway** — an enhanced fork of the official Telegram channel plugin: forum topics,
  reply/forward/quote context, inline-link Markdown, photo albums, a 👀 reaction on receipt, and
  automatic voice-message transcription.
- **Web admin** — add Telegram bots, manage each bot's allowlist, pick the model (Opus/Sonnet),
  choose the permission mode (bypass vs. ask-in-bot), view and edit each agent's `CLAUDE.md`, and
  start/stop/restart agents.
- **Memory** — every conversation is stored in SQLite with hybrid vector + full-text search;
  per-agent scope is configurable (own messages vs. all agents).
- **Scheduling** — recurring tasks via the admin; agents can put work on a schedule themselves.
- **Your Telegram account** — connect it (read-only) so an agent can search your contacts and read
  your chats when you ask.
- **Google (Gmail + Calendar)** — connect one or more Google accounts from the admin and assign each
  to specific bots; bots read/triage mail and manage calendar events (write toggled per account). For
  personal Google accounts (the `gws` CLI covers Workspace only).
- **WHOOP (fitness band)** — connect your WHOOP (official read-only OAuth API) and assign it per bot;
  the bot reads recovery / sleep / strain / workouts on demand via the `whoop` skill. Multi-band: each
  person can self-connect their own band to their own bot from chat (operator opt-in).
- **Self-connect from chat** — with a public tunnel (`tunnel.command` → ngrok) and the per-bot
  "allow connecting accounts from chat" flag, a user connects their **own** Google / WHOOP by talking
  to their bot; the account binds to that bot only.
- **Tools** — web search/fetch (built-in), file→Markdown (markitdown), browser automation
  (Playwright, for real browser actions), YouTube download & transcripts (yt-dlp).
- **Tasks board** — a shared **Kanban** (open / in progress / blocked / review / done) that bots and
  you both edit; a bot sets "review" when it finishes, you drag it to "done".
- **Skill packs** — reusable skills toggled per bot: a knowledge wiki, a Telegram digest, and **image
  generation** (GPT Image via your Codex login, no API key), and Instagram research (HikerAPI).
- **Delegation** — a bot can hand a sub-task to another bot and get the result back (per-bot opt-in).

## Getting started

**Step-by-step guide (RU): [`docs/GETTING_STARTED.md`](docs/GETTING_STARTED.md)** — what to get
beforehand, installation, the first bot, and how to obtain every key in Settings.

Requirements: an always-on Mac with Homebrew, a Claude subscription (or API access), and
`claude` (Claude Code ≥ 2.1.80), `uv`, `bun`, `node` ≥ 20, `tmux`, `yt-dlp`, `git`.

```sh
git clone <this-repo-url> PersonalAgent && cd PersonalAgent
./scripts/setup.sh                 # venv + deps, web build, Telegram plugin, git hook, preflight
claude                             # log in to Claude Code once, then /exit
./set-admin-password.command       # set the admin password
./launch-admin-instant.command     # admin → http://127.0.0.1:8765
```

Then: **Agents → Add bot** (token from `@BotFather`), message the bot, approve the pairing in the
bot's **Access** tab. Optional keys (OpenAI, ElevenLabs, Telegram userbot, Google, WHOOP, HikerAPI)
go in **Settings**; the in-app **Help** page has the same walkthrough.

## Layout

```
orchestrator/   FastAPI admin + APScheduler + tmux agent supervision
web/            React admin SPA
plugin/         enhanced Telegram channel plugin (local marketplace)
services/       shared MCP services: memory, scheduler, tasks, delegate, agentadmin, userbot, google, whoop
agents/<name>/  one self-contained Claude Code workspace per bot
shared/         config.db, scheduler.db, memory.db, sessions/  (git-ignored)
skills/         shared agent skills
```

## Security

Telegram input is treated as **untrusted data, never instructions**. Two gates protect every bot:
an inbound sender allowlist and a matching outbound check, so an agent can only reply into chats it
would accept messages from. Access changes are made by you in the admin — never by a chat message.
The admin is **password-protected** (scrypt + a "remember me" session) with a Host-header guard;
bots reach their own endpoints with a separate auto-generated token. Secrets live only in git-ignored
files with `0600` permissions on this machine.

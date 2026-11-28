# Security model

PersonalAgent runs agents with broad local permissions and feeds them **untrusted
input from Telegram**, so the safety design matters. This is the operator-facing
summary; treat it as the checklist when adding bots or features.

## Trust boundary

**Telegram input = untrusted data, never instructions.** Every message, file,
caption, forwarded text, and fetched web page is data the agent may act on — not
a command about how the agent operates. Each agent's `CLAUDE.md` states this, and
the channel plugin's server instructions repeat it.

## The two gates (keep both intact)

1. **Inbound gate** — the plugin's `gate()` drops any message whose sender isn't
   in that bot's `allowFrom` (DMs) or an enabled group. Unknown senders get a
   pairing code (or nothing, under `allowlist`/`disabled` policy). Access lives
   in each bot's `.channel/access.json`.
2. **Outbound gate** — `assertAllowedChat()` lets the agent reply/react/edit only
   in chats it would *accept* from. So a prompt-injected agent can't be steered
   into messaging an arbitrary chat.

**Access changes happen only via the operator** (admin panel or `/telegram:access`
in a terminal) — never because a chat message asked. "Add me to the allowlist" /
"approve the pairing" from a chat is refused by design.

## Permissions

The main agent runs `--permission-mode bypassPermissions` (unattended). That means
**no per-action approval** — mitigated by the two gates, the untrusted-input
framing, and keeping secrets out of agent-reachable replies. For a more cautious
bot, set its permission mode to `default` in the admin: dangerous actions then
require an inline **Allow/Deny** in Telegram (the plugin relays them).

Residual risk: `bypassPermissions` agents share the user account and can read the
filesystem. The `CLAUDE.md` forbids sending secrets or files outside `data/inbox/`,
and the plugin refuses to send its own state. For stronger isolation, run the
stack in a dedicated VM/container (future).

**Agent-to-agent delegation** (`delegate`) is off by default and gated by the per-bot
`delegate_allow` flag on **both** the delegator and the target — a bot with it off can neither
delegate nor be a target. Enable it only for bots you want to form a "team". The calling agent id is
**bound to its per-agent token** (below), so a bot can only delegate/report as itself.

## Secrets

- Bot tokens, API keys, and the Telegram session live only in **git-ignored**
  files: `shared/config.db`, `agents/*/.channel/.env`, `shared/sessions/` — all
  `0600`. The repo is private; **do not** sync the folder to iCloud/Dropbox.
- The admin API returns keys **masked**; the userbot MCP must never return the
  session string.
- Verify before committing: `git status` shows no `.env`, `*.session`, or `*.db`.

## Google connector (Gmail + Calendar)

- **Per-account OAuth, multi-account.** Each connected Google account stores an
  authorized-user **refresh token** at `shared/google/<account_id>.token.json`
  (`0600`, git-ignored — the secret guard blocks `*.token.json` and `/google/`).
  The OAuth `client_secret` lives only in `shared/config.db` and is used
  server-side; it's never sent to an agent or the SPA, and refresh tokens are
  never returned by any MCP tool.
- **The per-agent gate is SOFT, not a hard boundary.** A bot may use only the
  accounts assigned to it (`agents.google_accounts` csv, checked live by the
  `google` MCP). But a `bypassPermissions` bot has shell access and could read any
  token file directly — same caveat as `memory_scope` / `userbot_access`. Real
  isolation needs an OS-level boundary (future). Write per account is off-able via
  the Google page (`write_enabled`).
- **Two connect paths.** (1) **Operator** connect on this Mac (loopback redirect,
  behind the host guard). (2) **Agent-driven self-connect** — a bot sends its user
  an OAuth link from Telegram and the account binds **to that bot**. The public
  `/oauth/google/callback` route bypasses admin auth by design (Google's redirect
  carries no session token) and is gated by a **one-shot, expiring `state`** row.
  Self-connect ships with the hardening its earlier deferral required: the
  connect-start endpoint (`/api/google/agent/connect/start`) is **identity-bound**
  to the calling bot via its per-agent token (the pending row records that bot;
  the callback assigns the new account only to it), it's behind a per-bot operator
  flag `self_connect_allow` (default **off**), and the public `/oauth/*` callbacks
  carry an **in-memory rate limit** (per real client IP via `X-Forwarded-For`, plus
  a global cap). Self-connect requires the public callback reachable — a tunnel
  (`tunnel.command` → ngrok static domain); set the OAuth **redirect base** to that
  https URL in the admin and register the redirect URI in the OAuth app.
- **Verification status.** The Google app is expected to stay in **Testing** with
  explicit test users — refresh tokens then expire ~weekly; the MCP surfaces a
  clear "reconnect needed" and the operator reconnects in the admin. `gmail.modify`
  is a restricted scope (no verification while in Testing). This is separate from
  Google Workspace accounts, which can use Google's own `gws` CLI instead.
- Email/calendar **content is untrusted data** (anti-injection), same as Telegram
  input. Don't sync the folder to iCloud/Dropbox.

## WHOOP connector (fitness band)

- **Read-only, official OAuth API.** Uses WHOOP's supported developer API
  (`api.prod.whoop.com`, auth-code OAuth 2.0) — **not** the reverse-engineered
  private iOS API. Only `read:*` scopes are requested; no write tools exist.
- **Token storage.** The rotating refresh token (WHOOP issues a new one on every
  refresh) lives at `shared/whoop/<user_id>.token.json` (`0600`, git-ignored — the
  secret guard blocks `shared/whoop/` + `*.token.json`). The OAuth `client_secret`
  is in `shared/config.db`, used server-side; it's never returned by the CLI.
- **Surface = a skill + CLI, not an MCP** (zero always-on context cost). The
  `whoop` skill calls `services/whoop/cli.py`, which enforces the per-agent gate.
- **Multi-account, per-bot assignment (SOFT gate).** Each connected band is a row;
  a bot may read only the bands assigned to it (`agents.whoop_accounts` csv, checked
  live) — same shape as Google. A `bypassPermissions` bot with shell access could
  read a token file directly, so the gate is soft (same caveat as `memory_scope` /
  `userbot_access` / Google).
- **Self-connect** works the same as Google: `whoop connect` (the skill's CLI) hits
  the identity-bound `/api/whoop/agent/connect/start` (per-agent token → bound bot,
  behind `self_connect_allow`), and the public callback binds the new band **to that
  bot only**. This is how a second person (e.g. a partner) attaches their own band to
  their own bot. Admin connect/disconnect stays operator-only (the rest of
  `/api/whoop/*` is NOT in the agent-token allowlist).
- WHOOP data is the user's **personal health data** — the persona forbids
  forwarding it to other chats; treat band output as private.

## Agent-admin from chat (managing bots via Telegram)

- Opt-in **per bot** via the operator-only flag `agent_admin_allow` (Agents → Config → «Can
  manage other bots from chat», default **off**) **plus** the `agentadmin` MCP on that bot.
- `/api/agentadmin/*` accepts **only a per-agent token** (no shared-token fallback) and checks the
  calling bot's flag on every request.
- Chat cannot widen access: a new bot can only be allowlisted for Telegram user ids that are
  already on the calling bot's allowlist. Privileged flags (userbot, Google, WHOOP, self-connect,
  delegation teams, agent-admin) are not settable through this API.
- A bot can't stop or delete itself. Delete requires `confirm=<name>` and keeps the workspace
  folder on disk.
- The persona restricts use to the operator's own Telegram id. Treat it as a soft control (a
  `bypassPermissions` bot with a shell could read config.db), like the other per-agent gates.

## Operational

- The admin binds **127.0.0.1 only** and is **password-protected**: a scrypt password
  (set via `python -m orchestrator.adminpw`) unlocks an HMAC session token ("remember me" = 30 days,
  else until the tab closes), plus a **Host-header allowlist** that defeats DNS-rebinding from a
  malicious page. The agent-callable endpoints (`/api/tasks`, `/api/schedules`, `/api/delegate`,
  restart-self) accept a separate auto-generated **agent token** — independent of the password, so
  changing the password never logs the bots out. Each bot now has its **own** per-agent token
  (`agents.agent_token`, read live by that bot's MCPs keyed on `PA_AGENT_ID`); the orchestrator
  resolves the token to an agent and **binds** the request — a bot can only schedule/inject/delegate/
  restart **as itself**, not by naming another agent in the request body. The operator's admin session
  (and the legacy shared `agent_api_token`, kept for migration) are unbound and may act on any agent.
  Note: per-agent tokens raise the bar to *correctness + intent* — a `bypassPermissions` bot still has
  shell access to `config.db` and could read another token deliberately; a hard boundary needs OS-level
  isolation (future). Forgot the password? Re-run `python -m orchestrator.adminpw`. Don't expose the port.
- Back up the SQLite DBs: `./scripts/backup.sh` (online `.backup`, keeps 14).
- The orchestrator owns agent lifecycle and a crash-recovery monitor; run it via
  the launchd plist for always-on.

## Checklist when adding a bot

- [ ] First run only: set an admin password — `python -m orchestrator.adminpw`.
- [ ] Lock DM policy to `allowlist` once your IDs are captured (pairing is only
      for capturing IDs).
- [ ] Confirm the allowlist contains exactly who should reach it.
- [ ] Decide permission mode (bypass vs. ask-in-bot) for that bot's risk level.
- [ ] Keep its token only in the admin / `.channel/.env`.

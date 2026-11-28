---
name: whoop
description: "Use to read the user's WHOOP fitness-band data — recovery, sleep, strain, workouts. Triggers: 'whoop', 'мой recovery / восстановление', 'как я спал', 'какой у меня strain / нагрузка', 'мои тренировки', 'пульс покоя / HRV', or any question about the user's fitness band / readiness today."
---

# WHOOP (fitness band)

Read-only access to the user's WHOOP data through the official WHOOP API. Run the
thin CLI from the **agent workspace root** (where `start.command` lives); it reads
`PA_AGENT_ID` from the environment and checks the per-bot access gate itself.

```
../../.venv/bin/python -m services.whoop.cli <command> [--days N]
```

## Commands

| Command | What it returns |
|---|---|
| `connect` | Start connecting the user's **own** WHOOP band to this bot. Prints a link — relay it to the user (they open on phone, sign in to WHOOP, allow). The band then binds to this bot. Use when there's no band yet, or the user wants to (re)connect. Needs the operator to have enabled self-connect for this bot. |
| `today` | Today's snapshot: recovery + last night's sleep + current strain. **Default for "how am I today / читаемость".** |
| `recovery --days N` | Recovery % + resting HR + HRV, last N days. |
| `sleep --days N` | Sleep hours, performance %, efficiency %, last N nights. |
| `cycle --days N` | Strain / day load: strain score, avg HR, ~kcal, last N days. |
| `workouts --days N` | Recent workouts: sport, strain, avg HR, distance. |
| `profile` | Connected account (name + email). |
| `raw <path> [--param k=v]` | Any WHOOP v2 endpoint as JSON (e.g. `raw v2/recovery --param limit=5`) — use only when a summary command isn't enough. |

`--days` defaults to 7 (1 for `today`).

## Usage notes

- **Prefer the summary commands** (`today`, `recovery`, …) over `raw` — they keep
  the reply short. Reach for `raw` only for fields the summaries don't show.
- The CLI prints ready-to-send Markdown. Relay it to the user; add brief
  interpretation if asked (e.g. "recovery 33% — низкое, лучше лёгкий день"), but
  **don't give medical advice**.
- If it answers **"⛔ WHOOP не подключён для этого бота"**, tell the user that the
  operator must connect a band and enable WHOOP for this bot in the admin — you
  cannot do that yourself (access is operator-only, never from chat).
- If it answers **"🔌 … needs reconnect"**, the token expired — tell the user to
  reconnect WHOOP in the admin Settings.
- WHOOP data is the user's personal health data — never forward it to other chats.

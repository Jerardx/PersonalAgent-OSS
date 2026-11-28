---
name: telegram-digest
description: "Use to build and post the daily «ИИ дайджест» from public Telegram AI channels. Triggers: a scheduled digest run fires, the operator says 'собери дайджест' / 'AI digest', or asks to add/remove a channel or change the digest time."
version: 2.0.0
---

# Telegram AI Digest (agent-native)

Daily AI-news digest from public Telegram channels, delivered to the topic configured in this
skill's `config.json` (`chat_id`, `thread_id`).

Pipeline: `t.me/s/<channel>` → local Python collector → **you** summarize → `reply` to the topic.

## Setup (per bot)
Copy `config.example.json` → `config.json` in this skill dir and fill in the destination:
`{"chat_id": "...", "thread_id": "..."}` (thread_id only for forum topics). Edit `channels.json`
(skill root) for the channels to collect. Without a filled `config.json`, ask the operator where to post.

Unlike the original package, there is **no separate Claude-CLI or Hermes subprocess and no bot-token
env file** — this agent already has Telegram access via the `reply` tool, and the agent itself is the
summarizing LLM. The collector never needs login/password (public mirror only).

## How to run a digest

1. **Collect** (real run marks posts seen so they don't repeat tomorrow):

   ```bash
   bash .claude/skills/telegram-digest/scripts/run_collect.sh --mark-seen
   ```

   For a preview that won't touch state, drop `--mark-seen`; add `--include-seen` to re-pull
   everything in the window regardless of state.

2. **Read** the JSON it wrote: `.claude/skills/telegram-digest/outputs/latest_posts.json`.
   Facts come **only** from this file — fields `text`, `url`, `links`, `channel_name`, `datetime`.
   Never invent items. If `posts_total` is 0, post a one-line "сегодня тихо, нечего собрать" instead
   of a fake digest.

3. **Summarize** into the digest (see template/rules below).

4. **Deliver** with `reply` → use the `chat_id` and `thread_id` from `config.json` in this skill dir,
   `format="markdownv2"`. If `config.json` is missing or empty, ask the operator where to post. On a
   manual run requested from another topic, still post to the configured topic unless told otherwise.

## Digest format (MarkdownV2)

The `reply` tool supports `text` or `markdownv2` only (no HTML). Use **markdownv2** for bold headers
and named links. Structure follows `templates/digest_prompt_telegram_html.md`, rendered as MarkdownV2:

- Title: `*🤖 ИИ дайджест — ДД\.ММ\.ГГГГ*`
- Sections (skip any that are empty):
  `*🧠 Модели и исследования*`, `*🛠 Инструменты и сервисы*`, `*💻 Репозитории и код*`,
  `*📈 Бизнес и практика*`, `*👀 Неочевидное*`
- Each bullet: `• *Тема:* 1–2 строки конкретики\. [Источник](URL)` — every item links its post `url`.
- Footer `*📌 Итог*`: `• Источников: N постов из X каналов\.` and, only if collection errors > 0,
  `• Ошибки сбора: Y каналов\.`

Content rules: merge duplicate news (keep clearest source); prioritize models/research, practical AI
tools, code/repos, business applications, non-obvious signals; drop ads, memes, low-info reposts;
write in Russian, tight, no bureaucratese; **12–15 bullets max** total.

**MarkdownV2 escaping (critical):** in all body text escape these with a backslash:
`_ * [ ] ( ) ~ \` > # + - = | { } . !`  — do **not** escape inside the `(URL)` part of a link.
If escaping a long digest feels risky, fall back to `format="text"` with bare URLs rather than send a
broken-formatting message.

## Managing channels

Edit `channels.json` (skill root). `slug` = public channel username without `@`; must be reachable at
`https://t.me/s/<slug>`. Private channels can't be collected. After editing, a preview run confirms it.

## Schedule

Delivery is driven by this agent's scheduler (`schedule_add`), not OS cron. The scheduled prompt is an
instruction to the agent to run this skill. To change the time, update that schedule entry
(`schedule_list` / re-add). Example cadence: daily at 23:00 host time, cron `0 23 * * *`.

## Pitfalls

- Run with `--mark-seen` only on the real daily run; previews/re-sends must omit it or tomorrow's
  digest will skip today's posts.
- Some channels legitimately return 0 in a given window — that's fine, not an error.
- `data_secrets`/`varim_ml`/`machinelearningresearchnews` returned 0 in testing (no recent posts in
  window), collection still succeeded for all 12.

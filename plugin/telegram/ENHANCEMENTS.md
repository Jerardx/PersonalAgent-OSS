# Telegram plugin — PersonalAgent fork enhancements

This is a fork of `telegram@claude-plugins-official` (v0.0.6) with the changes
below. It is published through the local marketplace `personalagent` (see
`../.claude-plugin/marketplace.json`) and referenced as `telegram@personalagent`.
Everything from upstream (pairing, allowlists, double-gate `assertAllowedChat`,
permission relay, anti-injection instructions, orphan/shutdown handling) is
preserved; the items below are additive.

## Added in `server.ts`

1. **Forum topics (threads).** Inbound `message_thread_id` (only when
   `is_topic_message`) is surfaced as `thread_id` in the `<channel>` meta. The
   `reply` tool takes a `thread_id` arg and passes `message_thread_id` on every
   `sendMessage`/`sendPhoto`/`sendVideo`/`sendAudio`/`sendDocument`/`sendMediaGroup`
   so answers land in the same topic.

2. **Reply / forward / quote context.** Inbound content is prefixed with a
   clearly-delimited, untrusted preamble: `[forwarded from <origin>]` (modern
   `forward_origin` union — user/hidden_user/chat/channel), `[in reply to <who>]`
   plus the full `>`-quoted original message, and `[quoting selection: "…"]`
   (Bot API 7.0 `quote`).

3. **Inbox in the project.** `TELEGRAM_INBOX_DIR` env override (the orchestrator
   points it at `agents/<name>/data/inbox`).

4. **Inline links → Markdown.** `entitiesToMarkdown()` converts message/caption
   entities to lightweight Markdown so the agent sees inline-link URLs
   (`[text](url)`), code, bold/italic, etc. UTF-16 offset slicing (no
   `Array.from`); simple non-overlapping pass.

5. **Media albums.**
   - *Inbound:* updates sharing `media_group_id` are buffered (debounced
     `ALBUM_DEBOUNCE_MS = 400`) and delivered as ONE message. All photos are
     downloaded; `image_paths` (space-separated) + `album_size` go in meta;
     non-photo items are listed in content with their `download_attachment` ids.
   - *Outbound:* `reply` with 2+ `files` groups them via `sendMediaGroup`
     (photos+videos together; documents and audio each in their own group; ≤10
     per album; thread- and reply-aware).

6. **👀 on receipt (built-in).** `ackReaction` now defaults to `👀` (set it to
   `""` to disable). Reaction failures (e.g. group reaction restrictions) are
   swallowed.

7. **Voice transcription.** Inbound voice/audio is auto-transcribed via
   ElevenLabs Scribe (`POST /v1/speech-to-text`, `model_id` from
   `ELEVENLABS_STT_MODEL`, default `scribe_v1`; header `xi-api-key`; language
   auto-detected by omitting `language_code`; OGG/Opus sent through directly, no
   ffmpeg). The transcript is delivered inline in the message content as
   `[voice transcript] …` with meta `transcribed=true`; the original audio stays
   reachable via `attachment_file_id`. The key comes from `ELEVENLABS_API_KEY` in
   the channel `.env` (written by the admin). No key → falls back to the
   attachment path.

## Compatibility notes

- The `/telegram:access` and `/telegram:configure` skills still target the
  default `~/.claude/channels/telegram` path. PersonalAgent agents use a
  per-agent `TELEGRAM_STATE_DIR` (`agents/<name>/.channel`), so access is managed
  by the orchestrator/admin (writing `access.json` directly), not those skills.
- Telegram entity offsets are UTF-16 code units; the converter slices the JS
  string directly (already UTF-16). Do not introduce `Array.from`/spread on the
  message text.

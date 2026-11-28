#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Collect public Telegram channel posts from https://t.me/s/<channel> into JSON.

The script intentionally prepares structured JSON for an LLM instead of asking the LLM
itself to browse Telegram. It uses only the Python standard library.
"""
from __future__ import annotations

import argparse
import email.utils
import html
import json
import logging
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "channels.json"
DEFAULT_OUTPUT = ROOT / "outputs" / "latest_posts.json"
DEFAULT_STATE = ROOT / "state" / "seen.json"
DEFAULT_LOG = ROOT / "logs" / "ai_digest_collect.log"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 TelegramDigestBot/1.0"


def setup_logging(log_path: Path) -> logging.Logger:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("ai_digest_collect")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def fetch_url(url: str, timeout: int, retries: int, delay: float, logger: logging.Logger) -> str:
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "ru,en;q=0.9"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                charset = resp.headers.get_content_charset() or "utf-8"
                return raw.decode(charset, errors="replace")
        except (urllib.error.URLError, TimeoutError) as e:
            last_error = e
            logger.warning("fetch failed attempt %s/%s url=%s error=%s", attempt, retries, url, e)
            if attempt < retries:
                time.sleep(delay * attempt)
    raise RuntimeError(f"failed to fetch {url}: {last_error}")


def strip_tags(fragment: str) -> str:
    fragment = re.sub(r"<\s*br\s*/?>", "\n", fragment, flags=re.I)
    fragment = re.sub(r"</\s*p\s*>", "\n", fragment, flags=re.I)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    text = html.unescape(fragment)
    text = text.replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join([line for line in lines if line]).strip()


def extract_links(fragment: str) -> list[dict[str, str]]:
    links: list[dict[str, str]] = []
    for m in re.finditer(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', fragment, flags=re.I | re.S):
        href = html.unescape(m.group(1))
        text = strip_tags(m.group(2))
        if href.startswith("/s/"):
            href = "https://t.me" + href
        links.append({"text": text, "href": href})
    # Deduplicate preserving order.
    seen = set()
    out = []
    for link in links:
        key = link["href"]
        if key not in seen:
            seen.add(key)
            out.append(link)
    return out


def parse_iso(dt: str | None) -> datetime | None:
    if not dt:
        return None
    try:
        return datetime.fromisoformat(dt.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = email.utils.parsedate_to_datetime(dt)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except Exception:
            return None


def message_blocks(page_html: str) -> list[str]:
    starts = [m.start() for m in re.finditer(r'<div class="tgme_widget_message\b[^>]*\bdata-post="', page_html)]
    blocks: list[str] = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else page_html.find('<div class="tgme_footer', start)
        if end == -1:
            end = len(page_html)
        blocks.append(page_html[start:end])
    return blocks


def parse_message_block(block: str, channel_slug: str, channel_name: str) -> dict[str, Any] | None:
    m_post = re.search(r'data-post="([^"]+)"', block)
    if not m_post:
        return None
    data_post = html.unescape(m_post.group(1))
    post_id = data_post.split("/")[-1]
    canonical_url = f"https://t.me/{channel_slug}/{post_id}"

    m_time = re.search(r'<time\b[^>]*datetime="([^"]+)"', block, flags=re.I)
    dt_raw = html.unescape(m_time.group(1)) if m_time else None
    dt = parse_iso(dt_raw)

    m_text = re.search(r'<div class="tgme_widget_message_text[^>]*>(.*?)</div>', block, flags=re.I | re.S)
    text_html = m_text.group(1) if m_text else ""
    text = strip_tags(text_html)
    links = extract_links(text_html)

    if not text:
        # Some media-only or unsupported posts contain useful text in title/alt, but for digest
        # they are usually low-value. Keep metadata with empty text only if links exist.
        if not links:
            return None

    m_views = re.search(r'<span class="tgme_widget_message_views">(.*?)</span>', block, flags=re.I | re.S)
    views = strip_tags(m_views.group(1)) if m_views else ""

    has_media = bool(re.search(r'tgme_widget_message_photo|tgme_widget_message_video|tgme_widget_message_document', block))

    return {
        "id": data_post,
        "channel_slug": channel_slug,
        "channel_name": channel_name,
        "post_id": int(post_id) if post_id.isdigit() else post_id,
        "url": canonical_url,
        "datetime": dt.isoformat() if dt else dt_raw,
        "text": text,
        "links": links,
        "views": views,
        "has_media": has_media,
        "source_url": f"https://t.me/s/{channel_slug}",
    }


def normalize_public_url(slug: str, url: str | None = None, before: int | None = None) -> str:
    if url:
        base = url.strip().rstrip("/")
        if "/s/" not in base:
            parsed = urllib.parse.urlparse(base)
            slug = parsed.path.strip("/") or slug
            base = f"https://t.me/s/{slug}"
    else:
        base = f"https://t.me/s/{slug}"
    if before:
        return base + "?before=" + str(before)
    return base


def collect_channel(channel: dict[str, Any], cutoff: datetime, seen: set[str], args: argparse.Namespace, logger: logging.Logger) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    slug = channel["slug"].lstrip("@")
    name = channel.get("name") or slug
    posts: list[dict[str, Any]] = []
    fetched_ids: set[str] = set()
    before: int | None = None
    oldest_dt: datetime | None = None
    pages_fetched = 0

    for _page in range(args.max_pages_per_channel):
        url = normalize_public_url(slug, channel.get("url"), before=before)
        page = fetch_url(url, args.timeout, args.retries, args.retry_delay, logger)
        blocks = message_blocks(page)
        pages_fetched += 1
        if not blocks:
            break

        page_posts: list[dict[str, Any]] = []
        for block in blocks:
            post = parse_message_block(block, slug, name)
            if not post:
                continue
            pid = str(post["id"])
            if pid in fetched_ids:
                continue
            fetched_ids.add(pid)
            dt = parse_iso(post.get("datetime"))
            if dt and (oldest_dt is None or dt < oldest_dt):
                oldest_dt = dt
            if dt and dt < cutoff:
                continue
            if pid in seen and not args.include_seen:
                continue
            if len(post.get("text") or "") > args.max_text_chars:
                post["text"] = post["text"][:args.max_text_chars].rstrip() + "…"
            page_posts.append(post)

        posts.extend(page_posts)
        posts.sort(key=lambda p: str(p.get("datetime") or ""), reverse=True)
        posts = posts[: args.max_posts_per_channel]

        ids_int = [int(p["post_id"]) for p in [parse_message_block(b, slug, name) for b in blocks] if p and isinstance(p.get("post_id"), int)]
        if not ids_int:
            break
        before = min(ids_int)
        if oldest_dt and oldest_dt < cutoff:
            break
        if len(posts) >= args.max_posts_per_channel:
            break
        time.sleep(args.page_delay)

    meta = {"channel_slug": slug, "channel_name": name, "pages_fetched": pages_fetched, "posts_collected": len(posts), "oldest_datetime_seen": oldest_dt.isoformat() if oldest_dt else None}
    return posts, meta


def fingerprint(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\sа-яА-ЯёЁ]", "", text.lower())).strip()[:160]


def dedup_posts(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen_fp: set[str] = set()
    result: list[dict[str, Any]] = []
    for post in sorted(posts, key=lambda p: str(p.get("datetime") or ""), reverse=True):
        fp = fingerprint(post.get("text") or "")
        if not fp or fp not in seen_fp:
            if fp:
                seen_fp.add(fp)
            result.append(post)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect Telegram public channel posts into JSON for AI digest")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG)
    parser.add_argument("--window-hours", type=int, default=48)
    parser.add_argument("--max-posts-per-channel", type=int, default=12)
    parser.add_argument("--max-pages-per-channel", type=int, default=4)
    parser.add_argument("--max-text-chars", type=int, default=1800)
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--retry-delay", type=float, default=2.0)
    parser.add_argument("--page-delay", type=float, default=0.25)
    parser.add_argument("--include-seen", action="store_true", help="Include posts already recorded in state")
    parser.add_argument("--mark-seen", action="store_true", help="Record collected post IDs into state after writing output")
    parser.add_argument("--no-dedup", action="store_true")
    parser.add_argument("--stdout", action="store_true", help="Print JSON to stdout; default also prints a compact summary to stderr")
    args = parser.parse_args(argv)

    logger = setup_logging(args.log)
    config = load_json(args.config, {"channels": []})
    channels = config.get("channels", [])
    if not channels:
        raise SystemExit(f"No channels in {args.config}")

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=args.window_hours)
    state = load_json(args.state, {"seen": []})
    seen_list = state.get("seen", state if isinstance(state, list) else [])
    seen = set(str(x) for x in seen_list)

    all_posts: list[dict[str, Any]] = []
    channel_stats: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    logger.info("Collecting Telegram public mirror posts: channels=%s cutoff=%s", len(channels), cutoff.isoformat())
    for channel in channels:
        slug = channel.get("slug", "")
        try:
            posts, meta = collect_channel(channel, cutoff, seen, args, logger)
            all_posts.extend(posts)
            channel_stats.append({**meta, "status": "ok"})
            logger.info("%s: %s posts", slug, len(posts))
        except Exception as e:
            logger.warning("%s: ERROR %s", slug, e)
            errors.append({"channel_slug": slug, "error": str(e)})
            channel_stats.append({"channel_slug": slug, "channel_name": channel.get("name") or slug, "status": "error", "error": str(e)})

    before_dedup = len(all_posts)
    if not args.no_dedup:
        all_posts = dedup_posts(all_posts)

    payload = {
        "generated_at": now.isoformat(),
        "source": "telegram_public_mirror_t_me_s",
        "window_hours": args.window_hours,
        "cutoff": cutoff.isoformat(),
        "channels_total": len(channels),
        "channels_ok": sum(1 for s in channel_stats if s.get("status") == "ok"),
        "channels_failed": len(errors),
        "posts_total_before_dedup": before_dedup,
        "posts_total": len(all_posts),
        "channel_stats": channel_stats,
        "posts": all_posts,
        "errors": errors,
        "output_path": str(args.output.resolve()),
        "state_path": str(args.state.resolve()),
    }

    save_json(args.output, payload)

    if args.mark_seen:
        for post in all_posts:
            pid = str(post.get("id"))
            if pid and pid not in seen:
                seen_list.append(pid)
                seen.add(pid)
        save_json(args.state, {"updated_at": now.isoformat(), "seen": seen_list[-10000:]})

    if args.stdout:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        print(f"Collected {len(all_posts)} posts from {payload['channels_ok']}/{len(channels)} channels. JSON: {args.output.resolve()}", file=sys.stderr)
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())

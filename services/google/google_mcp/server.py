"""Google MCP (FastMCP, stdio): Gmail + Calendar for the accounts an operator
assigned to THIS agent (PA_AGENT_ID).

Access model (read live from config.db each call, so grant/revoke is instant):
- read tools require the account to be assigned to this agent (gc.agent_allowed).
- write tools additionally require the account's write_enabled flag.
Token refresh is automatic; a dead token surfaces as a clear "reconnect needed"
message (the operator reconnects in the admin). Refresh tokens are never returned
or logged. Logs only to stderr.
"""

from __future__ import annotations

import base64
import functools
import html as _html
import os
import re
import sys
from email.mime.text import MIMEText

from mcp.server.fastmcp import FastMCP

from services.google import client as gc

AGENT_ID = os.environ.get("PA_AGENT_ID", "default")


def _host_tz() -> str:
    """IANA name of this machine's timezone (from the /etc/localtime symlink), else UTC."""
    try:
        target = os.path.realpath("/etc/localtime")
        if "zoneinfo/" in target:
            return target.split("zoneinfo/", 1)[1]
    except OSError:
        pass
    return "UTC"


# default timezone for tz-naive calendar dateTimes (Google v3 requires a tz);
# override via PA_GOOGLE_TZ, otherwise the host's timezone.
DEFAULT_TZ = os.environ.get("PA_GOOGLE_TZ") or _host_tz()

mcp = FastMCP("google")


# ---- access helpers --------------------------------------------------------

class _Denied(Exception):
    pass


def _resolve(account_id: str) -> str:
    """Pick the account: explicit id, or the sole assigned one if omitted."""
    ids = gc.agent_account_ids(AGENT_ID)
    if account_id:
        if account_id not in ids:
            raise _Denied(f"account '{account_id}' is not assigned to you. Assigned: {ids or '(none)'}")
        return account_id
    if len(ids) == 1:
        return ids[0]
    if not ids:
        raise _Denied("no Google account is assigned to you — ask the operator to assign one in the admin")
    raise _Denied(f"specify account_id — you have several: {ids}")


def _need_read(account_id: str) -> str:
    aid = _resolve(account_id)
    if not gc.agent_allowed(AGENT_ID, aid):
        raise _Denied(f"account '{aid}' not available (unassigned or needs reconnect)")
    return aid


def _need_write(account_id: str) -> str:
    aid = _need_read(account_id)
    if not gc.write_enabled(aid):
        raise _Denied(f"write is disabled for {aid} — ask the operator to enable it in the admin")
    return aid


def _guard(fn):
    """Wrap a tool body: translate access/refresh/API errors into clear strings.
    functools.wraps keeps the signature + annotations so FastMCP still builds the
    correct tool schema (it introspects via inspect.signature → __wrapped__)."""
    @functools.wraps(fn)
    def wrapped(*a, **k):
        try:
            return fn(*a, **k)
        except _Denied as e:
            return f"⛔ {e}"
        except gc.ReconnectNeeded as e:
            return f"🔌 нужно переподключить Google-аккаунт: {e} (оператор переподключает в админке)"
        except Exception as e:  # noqa: BLE001
            s = str(e)
            if "insufficient" in s.lower() or "ACCESS_TOKEN_SCOPE_INSUFFICIENT" in s:
                return ("⛔ у аккаунта нет нужного доступа (scope) для этого действия — "
                        "переподключи Google-аккаунт в админке (пресет с почтой), чтобы выдать права")
            return f"failed: {e}"
    return wrapped


# ---- gmail body helpers ----------------------------------------------------

def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")


def _extract_text(payload: dict) -> str:
    """Best-effort plain-text body from a Gmail message payload."""
    if payload.get("mimeType", "").startswith("text/plain"):
        data = payload.get("body", {}).get("data")
        if data:
            return _decode(data)
    for part in payload.get("parts", []) or []:
        t = _extract_text(part)
        if t:
            return t
    # fall back to any text/html, stripped crudely to plain text
    if payload.get("mimeType", "").startswith("text/html"):
        data = payload.get("body", {}).get("data")
        if data:
            return _strip_html(_decode(data))
    return ""


def _strip_html(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    text = re.sub(r"(?s)<[^>]+>", " ", raw)
    return re.sub(r"[ \t]*\n[ \t]*", "\n", _html.unescape(text)).strip()


def _hdr(headers: list[dict], name: str) -> str:
    for h in headers:
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


# ---- account listing -------------------------------------------------------

@mcp.tool()
@_guard
def google_accounts() -> str:
    """List the Google accounts assigned to you (email, scopes, can-write). Use the
    returned account_id for the other tools; if you have exactly one, you can omit it."""
    ids = gc.agent_account_ids(AGENT_ID)
    if not ids:
        return "no Google account assigned — ask the operator to assign one in the admin"
    lines = []
    for aid in ids:
        m = gc.account_meta(aid)
        if not m:
            continue
        w = "read+write" if m.get("write_enabled") else "read-only"
        auth = "" if m.get("authorized") else " ⚠️needs reconnect"
        lines.append(f"- {m.get('email','?')} (id={aid}) [{w}]{auth}")
    return "\n".join(lines) or "no Google account assigned"


# ---- calendar (read) -------------------------------------------------------

@mcp.tool()
@_guard
def calendar_list_events(account_id: str = "", time_min: str = "", time_max: str = "",
                         calendar_id: str = "primary", query: str = "", max_results: int = 20) -> str:
    """List/search upcoming calendar events. time_min/time_max are RFC3339
    (e.g. 2026-06-10T00:00:00Z); default time_min = now. query searches event text."""
    aid = _need_read(account_id)
    import datetime as _dt
    params = {
        "calendarId": calendar_id,
        "maxResults": max(1, min(int(max_results), 100)),
        "singleEvents": True,
        "orderBy": "startTime",
        "timeMin": time_min or _dt.datetime.now(_dt.timezone.utc).isoformat(),
    }
    if time_max:
        params["timeMax"] = time_max
    if query:
        params["q"] = query
    events = gc.calendar_service(aid).events().list(**params).execute().get("items", [])
    if not events:
        return "no events"
    out = []
    for e in events:
        s = e.get("start", {})
        when = s.get("dateTime") or s.get("date") or "?"
        out.append(f"- [{e.get('id')}] {when}  {e.get('summary','(no title)')}"
                   + (f"  @{e['location']}" if e.get("location") else ""))
    return "\n".join(out)


@mcp.tool()
@_guard
def calendar_get_event(account_id: str = "", event_id: str = "", calendar_id: str = "primary") -> str:
    """Full detail of one calendar event."""
    aid = _need_read(account_id)
    if not event_id:
        return "pass event_id (from calendar_list_events)"
    e = gc.calendar_service(aid).events().get(calendarId=calendar_id, eventId=event_id).execute()
    s, en = e.get("start", {}), e.get("end", {})
    att = ", ".join(a.get("email", "") for a in e.get("attendees", []) or [])
    return (f"{e.get('summary','(no title)')}\n"
            f"start: {s.get('dateTime') or s.get('date')}\n"
            f"end:   {en.get('dateTime') or en.get('date')}\n"
            f"where: {e.get('location','-')}\n"
            f"attendees: {att or '-'}\n"
            f"description:\n{e.get('description','-')}")


# ---- calendar (write) ------------------------------------------------------

def _time_field(value: str) -> dict:
    """RFC3339 dateTime → {dateTime}; YYYY-MM-DD → {date} (all-day). A tz-naive
    dateTime (no Z / offset) gets DEFAULT_TZ so Google v3 doesn't reject it with 400."""
    if not value or "T" not in value:
        return {"date": value}
    tp = value.split("T", 1)[1]
    if tp.endswith("Z") or "+" in tp or "-" in tp:
        return {"dateTime": value}
    return {"dateTime": value, "timeZone": DEFAULT_TZ}


@mcp.tool()
@_guard
def calendar_create_event(account_id: str = "", summary: str = "", start: str = "", end: str = "",
                          description: str = "", location: str = "", attendees: str = "",
                          calendar_id: str = "primary") -> str:
    """Create a calendar event. start/end are RFC3339 datetimes
    (2026-06-10T15:00:00+03:00) or YYYY-MM-DD for all-day. attendees = csv of emails.
    Requires write access for the account."""
    aid = _need_write(account_id)
    if not (summary and start and end):
        return "need summary, start, end"
    body: dict = {"summary": summary, "start": _time_field(start), "end": _time_field(end)}
    if description:
        body["description"] = description
    if location:
        body["location"] = location
    if attendees:
        body["attendees"] = [{"email": e.strip()} for e in attendees.split(",") if e.strip()]
    e = gc.calendar_service(aid).events().insert(calendarId=calendar_id, body=body).execute()
    return f"created event {e.get('id')}: {e.get('htmlLink','')}"


@mcp.tool()
@_guard
def calendar_update_event(account_id: str = "", event_id: str = "", summary: str = "", start: str = "",
                          end: str = "", description: str = "", location: str = "", attendees: str = "",
                          calendar_id: str = "primary") -> str:
    """Patch fields of an existing event (only non-empty fields change). attendees =
    csv of emails (replaces the attendee list). Requires write access."""
    aid = _need_write(account_id)
    if not event_id:
        return "pass event_id"
    patch: dict = {}
    if summary:
        patch["summary"] = summary
    if start:
        patch["start"] = _time_field(start)
    if end:
        patch["end"] = _time_field(end)
    if description:
        patch["description"] = description
    if location:
        patch["location"] = location
    if attendees:
        patch["attendees"] = [{"email": e.strip()} for e in attendees.split(",") if e.strip()]
    if not patch:
        return "nothing to update"
    e = gc.calendar_service(aid).events().patch(calendarId=calendar_id, eventId=event_id, body=patch).execute()
    return f"updated event {e.get('id')}"


@mcp.tool()
@_guard
def calendar_delete_event(account_id: str = "", event_id: str = "", calendar_id: str = "primary") -> str:
    """Delete a calendar event. Requires write access."""
    aid = _need_write(account_id)
    if not event_id:
        return "pass event_id"
    gc.calendar_service(aid).events().delete(calendarId=calendar_id, eventId=event_id).execute()
    return f"deleted event {event_id}"


# ---- gmail (read) ----------------------------------------------------------

@mcp.tool()
@_guard
def gmail_list_messages(account_id: str = "", query: str = "", limit: int = 15) -> str:
    """List recent messages (Gmail search syntax in `query`, e.g. 'is:unread from:boss',
    'newer_than:2d'). Returns id + From + Subject + Date for triage."""
    aid = _need_read(account_id)
    svc = gc.gmail_service(aid)
    ids = svc.users().messages().list(
        userId="me", q=query, maxResults=max(1, min(int(limit), 50))).execute().get("messages", [])
    if not ids:
        return "no messages"
    out = []
    for m in ids:
        full = svc.users().messages().get(
            userId="me", id=m["id"], format="metadata",
            metadataHeaders=["From", "Subject", "Date"]).execute()
        h = full.get("payload", {}).get("headers", [])
        out.append(f"- [{m['id']}] {_hdr(h,'Date')} | {_hdr(h,'From')} | {_hdr(h,'Subject') or '(no subject)'}")
    return "\n".join(out)


@mcp.tool()
@_guard
def gmail_get_message(account_id: str = "", message_id: str = "") -> str:
    """Full message: headers + plain-text body (for reading/triaging one email)."""
    aid = _need_read(account_id)
    if not message_id:
        return "pass message_id (from gmail_list_messages)"
    msg = gc.gmail_service(aid).users().messages().get(
        userId="me", id=message_id, format="full").execute()
    payload = msg.get("payload", {})
    h = payload.get("headers", [])
    body = _extract_text(payload) or msg.get("snippet", "")
    return (f"From: {_hdr(h,'From')}\nTo: {_hdr(h,'To')}\nDate: {_hdr(h,'Date')}\n"
            f"Subject: {_hdr(h,'Subject')}\n\n{body[:6000]}")


# ---- gmail (write) ---------------------------------------------------------

def _raw_message(to: str, subject: str, body: str, cc: str = "", bcc: str = "") -> str:
    msg = MIMEText(body, _charset="utf-8")
    msg["To"] = to
    msg["Subject"] = subject
    if cc:
        msg["Cc"] = cc
    if bcc:
        msg["Bcc"] = bcc
    return base64.urlsafe_b64encode(msg.as_bytes()).decode()


@mcp.tool()
@_guard
def gmail_send(account_id: str = "", to: str = "", subject: str = "", body: str = "",
               cc: str = "", bcc: str = "") -> str:
    """Send an email from the account. Requires write access. Double-check the
    recipient/content with the user before sending anything consequential."""
    aid = _need_write(account_id)
    if not (to and (subject or body)):
        return "need at least `to` and a subject or body"
    sent = gc.gmail_service(aid).users().messages().send(
        userId="me", body={"raw": _raw_message(to, subject, body, cc, bcc)}).execute()
    return f"sent message {sent.get('id')}"


@mcp.tool()
@_guard
def gmail_create_draft(account_id: str = "", to: str = "", subject: str = "", body: str = "",
                       cc: str = "", bcc: str = "") -> str:
    """Create a draft (safer than sending — the user reviews/sends it in Gmail).
    Requires write access."""
    aid = _need_write(account_id)
    d = gc.gmail_service(aid).users().drafts().create(
        userId="me", body={"message": {"raw": _raw_message(to, subject, body, cc, bcc)}}).execute()
    return f"created draft {d.get('id')}"


# ---- gmail labels (gmail.modify) -------------------------------------------

def _to_label_ids(svc, names: str) -> list[str]:
    """Resolve a comma-separated list of label names/ids to label ids. A token that
    matches a label name → its id; otherwise it's passed through (so system ids like
    INBOX / UNREAD / STARRED, or raw ids, work directly)."""
    if not names.strip():
        return []
    labels = svc.users().labels().list(userId="me").execute().get("labels", [])
    idx = {l["name"].lower(): l["id"] for l in labels}
    out = []
    for tok in names.split(","):
        tok = tok.strip()
        if tok:
            out.append(idx.get(tok.lower(), tok))
    return out


@mcp.tool()
@_guard
def gmail_labels_list(account_id: str = "") -> str:
    """List this account's Gmail labels (your own + system), with their ids."""
    aid = _need_read(account_id)
    labels = gc.gmail_service(aid).users().labels().list(userId="me").execute().get("labels", [])
    user = [l for l in labels if l.get("type") == "user"]
    sysl = [l for l in labels if l.get("type") != "user"]
    out = ["Свои ярлыки:"] + ([f"- {l['name']}  ({l['id']})" for l in user] or ["  (нет)"])
    out.append("Системные: " + ", ".join(l["name"] for l in sysl))
    return "\n".join(out)


@mcp.tool()
@_guard
def gmail_label_create(account_id: str = "", name: str = "") -> str:
    """Create a Gmail label. Use '/' for nesting (e.g. 'Счета/Свет'). Requires write."""
    aid = _need_write(account_id)
    if not name.strip():
        return "pass a label name"
    lbl = gc.gmail_service(aid).users().labels().create(
        userId="me", body={"name": name.strip(),
                            "labelListVisibility": "labelShow",
                            "messageListVisibility": "show"}).execute()
    return f"created label '{lbl['name']}' ({lbl['id']})"


@mcp.tool()
@_guard
def gmail_label_delete(account_id: str = "", label_id: str = "") -> str:
    """Delete a Gmail label by id (from gmail_labels_list). Requires write."""
    aid = _need_write(account_id)
    if not label_id.strip():
        return "pass a label_id (from gmail_labels_list)"
    gc.gmail_service(aid).users().labels().delete(userId="me", id=label_id.strip()).execute()
    return f"deleted label {label_id}"


@mcp.tool()
@_guard
def gmail_message_labels(account_id: str = "", message_id: str = "",
                         add: str = "", remove: str = "") -> str:
    """Add/remove labels on one message. `add`/`remove` = comma-separated label names
    or ids. System ids work: remove='INBOX' archives, remove='UNREAD' marks read,
    add='STARRED' stars. Requires write."""
    aid = _need_write(account_id)
    if not message_id.strip():
        return "pass message_id (from gmail_list_messages)"
    svc = gc.gmail_service(aid)
    body = {"addLabelIds": _to_label_ids(svc, add), "removeLabelIds": _to_label_ids(svc, remove)}
    svc.users().messages().modify(userId="me", id=message_id.strip(), body=body).execute()
    return f"updated labels on {message_id}"


# ---- gmail filters (needs gmail.settings.basic — reconnect to grant) --------

@mcp.tool()
@_guard
def gmail_filters_list(account_id: str = "") -> str:
    """List this account's Gmail filters (id + match + action). Needs the account
    reconnected with the mail-settings scope."""
    aid = _need_read(account_id)
    fs = gc.gmail_service(aid).users().settings().filters().list(
        userId="me").execute().get("filter", [])
    if not fs:
        return "нет фильтров"
    out = []
    for f in fs:
        crit = ", ".join(f"{k}={v}" for k, v in (f.get("criteria") or {}).items())
        a = f.get("action") or {}
        acts = []
        if a.get("addLabelIds"):
            acts.append("навесить " + ",".join(a["addLabelIds"]))
        if a.get("removeLabelIds"):
            acts.append("снять " + ",".join(a["removeLabelIds"]))
        out.append(f"- [{f['id']}] если ({crit}) → {', '.join(acts) or '—'}")
    return "\n".join(out)


@mcp.tool()
@_guard
def gmail_filter_create(account_id: str = "", from_addr: str = "", to_addr: str = "",
                        subject: str = "", query: str = "", add_label: str = "",
                        archive: bool = False, mark_read: bool = False,
                        star: bool = False) -> str:
    """Create a Gmail filter. Match by from_addr / to_addr / subject / query (Gmail
    search syntax, e.g. 'has:attachment'). Actions: add_label (name or id), archive
    (skip Inbox), mark_read, star. At least one match + one action. Needs the account
    reconnected with the mail-settings scope. Requires write."""
    aid = _need_write(account_id)
    crit = {k: v.strip() for k, v in (("from", from_addr), ("to", to_addr),
                                      ("subject", subject), ("query", query)) if v.strip()}
    if not crit:
        return "specify at least one of from_addr / to_addr / subject / query"
    svc = gc.gmail_service(aid)
    add_ids = _to_label_ids(svc, add_label)
    if star:
        add_ids.append("STARRED")
    rem_ids = []
    if archive:
        rem_ids.append("INBOX")
    if mark_read:
        rem_ids.append("UNREAD")
    action = {}
    if add_ids:
        action["addLabelIds"] = add_ids
    if rem_ids:
        action["removeLabelIds"] = rem_ids
    if not action:
        return "specify at least one action (add_label / archive / mark_read / star)"
    f = svc.users().settings().filters().create(
        userId="me", body={"criteria": crit, "action": action}).execute()
    return f"created filter {f['id']}"


@mcp.tool()
@_guard
def gmail_filter_delete(account_id: str = "", filter_id: str = "") -> str:
    """Delete a Gmail filter by id (from gmail_filters_list). Requires write."""
    aid = _need_write(account_id)
    if not filter_id.strip():
        return "pass a filter_id (from gmail_filters_list)"
    gc.gmail_service(aid).users().settings().filters().delete(
        userId="me", id=filter_id.strip()).execute()
    return f"deleted filter {filter_id}"


@mcp.tool()
def google_connect(preset: str = "full") -> str:
    """Start connecting the USER's own Google account to this bot. Returns a link to
    send the user — they open it, sign in to their Google account, and grant access;
    the account then binds to THIS bot. Use when the user asks to connect their Gmail/
    Calendar. `preset`: full (mail+calendar) | readonly | calendar_only. Requires the
    operator to have enabled self-connect for this bot."""
    import httpx
    from services import agent_token
    admin = os.environ.get("PA_ADMIN_URL", "http://127.0.0.1:8765")
    try:
        r = httpx.post(f"{admin}/api/google/agent/connect/start",
                       json={"preset": preset}, headers=agent_token.headers(), timeout=15)
    except Exception as e:  # noqa: BLE001
        return f"⚠️ orchestrator unavailable: {e}"
    if r.status_code >= 400:
        return f"⚠️ {r.status_code}: {r.text[:200]}"
    url = (r.json() or {}).get("authorize_url", "")
    if not url:
        return "⚠️ no authorize url returned"
    return ("Send the user this link to connect their Google account (open on phone, "
            "sign in, allow access). It binds to this bot:\n\n" + url)


def main() -> None:
    sys.stderr.write(f"google MCP: agent={AGENT_ID}\n")
    mcp.run()

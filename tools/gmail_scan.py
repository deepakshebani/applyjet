"""Read-only Gmail scan for employer replies over IMAP. Never sends, deletes or marks anything.

Two ways in, same rules:
  1. IMAP (needs GMAIL_ADDRESS and GMAIL_APP_PASSWORD, a Google app password):
       python tools/gmail_scan.py --days 3 [--json] [--apply]
  2. Messages a model already read with its own Gmail connector (Claude Gmail MCP, ChatGPT/Gemini Gmail apps),
     saved as JSON [{date, from|sender, subject, body|snippet, url?}]:
       python tools/gmail_scan.py --messages inbox.json [--json] [--apply]

--client <id>: the replies of that client (tools/ws.py). Their mail is read with --messages; the IMAP way works only when
GMAIL_ADDRESS is the client's own address, so the owner's inbox is never searched for somebody else.

Classifies each message: interview | assessment | rejection | offer | acknowledgement | action | other,
and matches it to a tracker application by company name (data/applications.json).
--apply writes email_summary, email_tone, email_date (and email_url) on the matched application and moves the
status along allowed transitions only (interview/assessment -> interview, rejection -> rejected, offer -> offer)
through tools/tracker.py. It never sends, deletes, labels or marks mail. One-time codes are never printed.
"""
import argparse, contextlib, datetime as dt, email, imaplib, json, os, re, sys
from email.header import decode_header
from email.utils import parsedate_to_datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ws
ws.use(ws.client())  # before tracker, which reads its path when it is imported
import tracker

RULES = [  # order matters: a rejection often says "not move forward with your application", so it is checked before interview
    ("offer", r"\b(offer letter|pleased to offer|job offer|offer of employment)\b"),
    ("rejection", r"\b(unfortunately|not (be )?moving forward|not to move forward|decided not to|other candidates|regret to inform|not been successful|unsuccessful|position has been filled)\b"),
    ("interview", r"\b(interview|schedule a call|book a time|calendly|phone screen|meet the team|next stage|move forward with your application|shortlisted)\b"),
    ("assessment", r"\b(assessment|hackerrank|codility|test link|online test|case study|video interview|hirevue|pre-?screen(ing)? questions)\b"),
    ("action", r"\b(please (complete|provide|confirm|reply)|action required|missing information|right to work|documents? needed)\b"),
    ("acknowledgement", r"\b(thank you for (your )?appl|application (has been )?received|we have received your application|application submitted)\b"),
]
SKIP_FROM = re.compile(r"(jobalerts|job-alerts|newsletter|digest|noreply@(glassdoor|indeed)\.com|gradireland|update@)", re.I)
OTP = re.compile(r"\b\d{4,8}\b(?=[^\n]{0,40}(code|otp|verification))|"
                 r"(?<=code)(?:\W{0,3}(?:is|:)?\W{0,3})\d{4,8}\b|\b(?:otp|passcode|pin)\W{0,3}(?:is\W{0,3})?\d{4,8}\b", re.I)


def dec(s):
    out = ""
    for part, enc in decode_header(s or ""):
        out += part.decode(enc or "utf-8", "ignore") if isinstance(part, bytes) else part
    return out


def body_of(msg):
    if msg.is_multipart():
        for p in msg.walk():
            if p.get_content_type() == "text/plain":
                return p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "ignore")
        for p in msg.walk():
            if p.get_content_type() == "text/html":
                return re.sub(r"<[^>]+>", " ", p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "ignore"))
        return ""
    return (msg.get_payload(decode=True) or b"").decode(msg.get_content_charset() or "utf-8", "ignore")


def classify(subject, body):
    text = f"{subject}\n{body}".lower()
    for label, rx in RULES:
        if re.search(rx, text):
            return label
    return "other"


def match_app(sender, subject, body, apps):
    text = f"{sender} {subject} {body[:1500]}".lower()
    best = None
    for doc_id, a in apps.items():
        co = (a.get("company") or "").lower().split(" (")[0].strip()
        if len(co) >= 3 and re.search(r"\b" + re.escape(co) + r"\b", text):
            if best is None or a.get("status") in ("applied", "interview"):
                best = doc_id
    return best


def iso_date(s):
    """RFC 2822 or ISO date -> YYYY-MM-DD (today when unreadable)."""
    s = (s or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    try:
        return parsedate_to_datetime(s).date().isoformat()
    except (TypeError, ValueError, IndexError):
        return ws.today()


def process(messages, apps):
    """messages: iterable of dicts {date, sender, subject, body, url?} -> classified rows (label != other)."""
    rows = []
    for msg in messages:
        sender = msg.get("sender") or msg.get("from") or ""
        subject = msg.get("subject") or ""
        body = msg.get("body") or msg.get("snippet") or ""
        if SKIP_FROM.search(sender):
            continue
        label = classify(subject, body)
        if label == "other":
            continue
        snippet = OTP.sub("[code hidden]", re.sub(r"\s+", " ", body).strip()[:240])
        rows.append(dict(date=msg.get("date") or "", sender=sender, subject=OTP.sub("[code hidden]", subject), label=label,
                         application=match_app(sender, subject, body, apps), snippet=snippet, url=msg.get("url")))
    return rows


def summary_of(r):
    return f"{r['label'].capitalize()}: {r['subject'][:120]}".strip()


def apply_rows(rows, apps):
    """Write matched rows into the tracker (oldest first, so the newest email wins). Returns messages."""
    out = []
    for r in sorted((r for r in rows if r.get("application")), key=lambda r: iso_date(r["date"])):
        ok, msg = tracker.set_email(apps, r["application"], summary=summary_of(r), tone=tracker.TONE_OF[r["label"]],
                                    date=iso_date(r["date"]), url=r.get("url"), status=tracker.STATUS_OF.get(r["label"]))
        out.append(msg)
    return out


def imap_messages(days):
    user, pw = os.environ.get("GMAIL_ADDRESS"), os.environ.get("GMAIL_APP_PASSWORD")
    if not (user and pw):
        raise SystemExit("No IMAP login set (GMAIL_ADDRESS, GMAIL_APP_PASSWORD). With a Gmail connector instead: read "
                         "the inbox read-only, save the messages as JSON and run with --messages <file>.")
    if ws.client() != ws.ME and user.strip().lower() != str(ws.record().get("email") or "").strip().lower():
        raise SystemExit(f"GMAIL_ADDRESS is not the address of {ws.client()}. Read their inbox with their own mail connector, "
                         "save the messages as JSON and run with --messages <file>.")
    since = (tracker.today() - dt.timedelta(days=days)).strftime("%d-%b-%Y")
    m = imaplib.IMAP4_SSL("imap.gmail.com", timeout=30); m.login(user, pw); m.select("INBOX", readonly=True)
    _, ids = m.search(None, f'(SINCE "{since}")')
    for i in ids[0].split()[::-1]:
        _, data = m.fetch(i, "(BODY.PEEK[])")  # PEEK: does not mark as read
        msg = email.message_from_bytes(data[0][1])
        yield dict(date=dec(msg.get("Date")), sender=dec(msg.get("From")), subject=dec(msg.get("Subject")), body=body_of(msg))
    m.logout()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--days", type=int, default=3); ap.add_argument("--json", action="store_true")
    ap.add_argument("--messages", help="JSON list of messages read with a Gmail connector")
    ap.add_argument("--apply", action="store_true", help="write matched replies into data/applications.json")
    ws.add_arg(ap)
    a = ap.parse_args()
    msgs = tracker.C.read_rows(a.messages) if a.messages else list(imap_messages(a.days))
    with tracker.locked() if a.apply else contextlib.nullcontext():  # the mails are here: from now on nobody else changes the list
        apps = tracker.load()
        rows = process(msgs, apps)
        if a.apply:
            for line in apply_rows(rows, apps):
                print(line, file=sys.stderr)
            tracker.save(apps)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        for r in rows:
            print(f"[{r['label']:>15}] {r['date'][:16]} | {r['sender'][:40]} | {r['subject'][:70]} -> {r['application'] or '?'}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    main()

"""Read-only Gmail scan for employer replies over IMAP. Never sends, deletes or marks anything.

Two ways in, same rules:
  1. IMAP (needs GMAIL_ADDRESS and GMAIL_APP_PASSWORD, a Google app password):
       python tools/gmail_scan.py --days 3 [--json] [--apply]
  2. Messages a model already read with its own Gmail connector (Claude Gmail MCP, ChatGPT/Gemini Gmail apps),
     saved as JSON [{date, from|sender, subject, body|snippet, url?}] (tests/fixtures/inbox.json), or the answers of the connector
     just as they are, one or several in a file ({"threads": [{"messages": [...]}]}):
       python tools/gmail_scan.py --messages inbox.json [--json] [--apply]
It always says how many messages it has read: 0 can also mean that the file has something else.

--client <id>: the replies of that client (tools/ws.py). Their mail is read with --messages; the IMAP way works only when
GMAIL_ADDRESS is the client's own address, so the owner's inbox is never searched for somebody else.

Classifies each message: interview | assessment | rejection | offer | acknowledgement | action | other,
and matches it to a tracker application by company name, and of several jobs at one company by the job title in the email
(data/applications.json). "-> ?" at the end of a line: the tracker has no such job, or cannot tell which one it is.
--apply writes email_summary, email_tone, email_date (and email_url) on the matched application and moves the
status along allowed transitions only (interview/assessment -> interview, rejection -> rejected, offer -> offer)
through tools/tracker.py. It never sends, deletes, labels or marks mail. One-time codes are never printed.
"""
import argparse, contextlib, datetime as dt, email, html, imaplib, json, os, re, sys
from email.header import decode_header
from email.utils import parsedate_to_datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ws
ws.use(ws.client())  # before tracker, which reads its path when it is imported
import db, tracker

RULES = [  # order matters: a rejection often says "not move forward with your application", so it is checked before interview
    ("offer", r"\b(offer letter|pleased to offer|job offer|offer of employment)\b"),
    ("rejection", r"\b(unfortunately|not (be )?(moving|progressing|proceeding|taking)( \w+){0,4} (forward|further|application|candidacy)|not to move forward|decided not to"
                  r"|(other|another) candidates?|regret to inform|unable to (progress|proceed|offer you|take (you|your|this))|you(r application)?( \w+){0,3} not (been |be )?(selected|shortlisted|chosen|successful|progressed)"
                  r"|not been successful|unsuccessful|(position|role|vacancy) (has been|is|was)( now)? (filled|cancelled|withdrawn))\b"),
    ("interview", r"\b(interview|schedule a call|book a time|calendly|phone screen|meet the team|next stage|move forward with your application|shortlisted)\b"),
    ("assessment", r"\b(assessment|hackerrank|codility|test link|online test|case study|video interview|hirevue|pre-?screen(ing)? questions)\b"),
    ("action", r"\b(please (complete|provide|confirm|reply)|action required|missing information|right to work|documents? needed)\b"),
    ("acknowledgement", r"\b(thank(s| you)( so much| again)? for (your appl\w+|appl\w+|submitting your application|your interest and for submitting your application)"
                        r"|application (has been )?received|(have|we've) received your application|reviewing your application"
                        r"|application submitted|submitted successfully)\b"),
]
# What an automatic receipt says, and what is no answer yet: "if you are shortlisted, we will be in touch", "if you do not hear from us, your
# application was unsuccessful", "successful applicants will be invited to an interview", "this is not an offer of employment"
NO_ANSWER = re.compile(r"\b(if|should) (you|we|your application)\b[^.!?]*?\b(shortlisted|selected|successful|unsuccessful)\b"
                       r"|\b(if|should) you( \w+)? (not|don't|haven't) (hear|heard|receive|received)\b[^.!?]*"
                       r"|\b(if|should) your (profile|experience|skills|background|qualifications|cv|resume|details)\b[^.!?]*"
                       r"|\b(shortlisted|selected|successful|suitable) (candidates|applicants) (will|may|can)\b[^.!?]*"
                       r"|\b(until|once|when|if|after) (the|this) (position|role|vacancy) (has been|is|was)( now)? (filled|closed|cancelled|withdrawn)\b"
                       r"|\b(not|unable|cannot|can't)\b[^.!?]*?\b(job offer|offer of employment|offer letter)\b")
# "Unfortunately, due to the large number of applications we can only contact those who are shortlisted" is a receipt too. It is none when the
# same sentence says no: before it comes to the answers (NO_BEFORE), or about this person after it (NO_AFTER)
SORRY = re.compile(r"\bunfortunately\b([^.!?]*)([.!?]|$)")
ONLY_SOME = re.compile(r"\b(only|unable|not able|not possible|cannot|can't|can not)((?: [\w-]+){0,5}?) (contact\w*|respond\w*|reply|replied|write|get back|in touch)\b")
NO_BEFORE = re.compile(r"\b(not|unable|cannot|can't|decided|chosen?|chose|other|another|proceed\w*|progress\w*|further|forward|closed|filled|hold|freeze|no longer|unsuccessful)\b")
NO_AFTER = re.compile(r"\b(decided|(other|another) (candidate|applicant)s?|not (be )?(moving|progressing|proceeding|taking)|you(r application)?( \w+){0,2} (not|unsuccessful))\b")
SKIP_FROM = re.compile(r"(jobalerts|job-alerts|newsletter|digest|noreply@(glassdoor|indeed)\.com|gradireland|update@)", re.I)
OTP = re.compile(r"\b\d{4,8}\b(?=[^\n]{0,40}(code|otp|verification))|"
                 r"(?<=code)(?:\W{0,3}(?:is|:)?\W{0,3})\d{4,8}\b|\b(?:otp|passcode|pin)\W{0,3}(?:is\W{0,3})?\d{4,8}\b", re.I)


def dec(s):
    out = ""
    for part, enc in decode_header(s or ""):
        out += part.decode(enc or "utf-8", "ignore") if isinstance(part, bytes) else part
    return out


def words_of(page):
    """The text of a mail that came as HTML."""
    return html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(style|script|head)\b.*?</\1>", " ", page)))


def body_of(msg):
    if msg.is_multipart():
        for p in msg.walk():
            if p.get_content_type() == "text/plain":
                return p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "ignore")
        for p in msg.walk():
            if p.get_content_type() == "text/html":
                return words_of(p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "ignore"))
        return ""
    return (msg.get_payload(decode=True) or b"").decode(msg.get_content_charset() or "utf-8", "ignore")


def letters(v):
    """Every message in what a mail connector answered: a list, one message, one thread, or all of them inside an answer."""
    if isinstance(v, list):
        return [m for x in v for m in letters(x)]
    if not isinstance(v, dict):
        raise SystemExit(f"This is not a message: {str(v)[:60]}. Save the messages as the mail tool gives them.")
    if said := ws.refusal(v):
        raise SystemExit(f"This is an error and not the mail: {said}")
    inner = [v[k] for k in ("threads", "messages", "emails", "results", "items", "data") if isinstance(v.get(k), (list, dict))]
    if inner:
        return [m for x in inner for m in letters(x)]
    v = {k: x for k, x in v.items() if k not in ("resultCountEstimate", "resultSizeEstimate", "nextPageToken", "notice", "historyId")}
    if not v or v.get("messageCount") == 0:                       # {} or {"resultCountEstimate": 0}: nothing was found
        return []
    if {"SENT", "DRAFT"} & {str(x).upper() for x in v.get("labelIds") or v.get("labels") or []}:
        return []
    page = str(v.get("htmlBody") or v.get("html") or "")
    m = dict(date=v.get("date"), sender=v.get("sender") or v.get("from"), subject=v.get("subject"), url=v.get("url") or v.get("viewUrl"),
             body=v.get("body") or v.get("plaintextBody") or v.get("text") or page and words_of(page))
    if not m["body"] and v.get("snippet"):                        # a search gives only the beginning of a message
        m.update(body=html.unescape(str(v["snippet"])), cut=v.get("threadId") or v.get("id") or "?")
    if not (m["subject"] or m["body"]):
        if {"subject", "body", "plaintextBody", "text", "htmlBody", "html", "snippet"} & set(v):     # they are there and empty: only a file was sent
            return []
        raise SystemExit(f"A message has no subject and no text, only {', '.join(sorted(map(str, v))[:6]) or 'nothing'}. Read it with the mail "
                         "tool and save it as the tool gives it.")
    return [{k: str(x or "") for k, x in m.items()}]


def saved_messages(name):
    """The messages in a file that a model saved."""
    text = tracker.C.read_file(name)
    try:
        found = ws.unwrapped(ws.saved(text))
    except ValueError as e:
        raise SystemExit(f"{name} is not whole JSON: {e}. Save the messages again.") from None
    if not found:
        raise SystemExit(f"{name} has no messages in it. When the mail tool found nothing, save its answer or [].")
    last = found[-1] if isinstance(found, list) else found
    if isinstance(last, dict) and last.get("nextPageToken"):
        print("NOTE: the last answer in this file has a nextPageToken, so there are more messages than these. Save the next page too, in the same "
              "file or in another one, and read it the same way.", file=sys.stderr)
    return letters(found)


def sorry(m):
    """The sentence behind "unfortunately", without this word when it only says whom they answer, or when the text breaks off before it says more."""
    said, end = m.group(1), m.group(2)
    if some := ONLY_SOME.search(said):
        after = re.sub(r"\b(who|whose|which)\b[^,;]*", " ", NO_ANSWER.sub(" ", said[some.end():]))  # "those who were not selected" are others
        return m.group() if NO_BEFORE.search(said[:some.start()] + some.group(2)) or NO_AFTER.search(after) else " "
    begun = not end and re.match(r",? (due to|because of|given)\b", said) and not NO_BEFORE.search(said)
    return said if begun else m.group()


def classify(subject, body):
    text = " ".join(f"{subject}\n{body}".lower().replace("\u2019", "'").split())
    text = NO_ANSWER.sub(" ", SORRY.sub(sorry, text))
    for label, rx in RULES:
        if re.search(rx, text):
            return label
    return "other"


def title_of(role):
    """A job title to look for in an email: its words (C++ and C# too), without what stands in brackets."""
    return " ".join(re.findall(r"[^\W_][^\W_+#]*[+#]*", re.sub(r"\(.*?\)|\[.*?\]", " ", role or "").lower()))


def match_app(sender, subject, body, apps):
    """The job that an email is about: its company is in the email. Of several jobs at this company it is the one whose title the email names,
    also when that one has its answer already. No title in it: the only one that still waits for an answer. When more than one waits, also with
    the same title, nobody can say which it is: None, and the one who runs this reads the email."""
    text = f"{sender} {subject} {body[:1500]}".lower()
    at = []
    for doc_id, a in apps.items():
        co = (a.get("company") or "").lower().split(" (")[0].strip()
        if len(co) >= 3 and re.search(r"\b" + re.escape(co) + r"\b", text):
            at.append(doc_id)
    if len(at) < 2:
        return at[0] if at else None
    waits = [i for i in at if apps[i].get("status") in ("applied", "interview")]
    words = f" {title_of(subject)} {title_of(body[:1500])} "
    named = [(len(t), i in waits, apps[i].get("date") or "", i) for i in at for t in [title_of(apps[i].get("role"))] if t and f" {t} " in words]
    if named:
        best = max(named)
        return None if sum(x[:2] == best[:2] and x[1] for x in named) > 1 else best[-1]
    return waits[0] if len(waits) == 1 else None


def iso_date(s):
    """RFC 2822 or ISO date -> YYYY-MM-DD (today when unreadable)."""
    s = (s or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    try:
        return parsedate_to_datetime(s).date().isoformat()
    except (TypeError, ValueError, IndexError):
        return ws.today()


def when(s):
    """The time of an email in UTC, to sort by. The day only: its beginning."""
    t = db.moment((s or "").strip())
    if t is None:
        try:
            t = parsedate_to_datetime(s.strip())
        except (AttributeError, TypeError, ValueError, IndexError):
            t = db.moment(iso_date(s))
    return (t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)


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


def only_begun(messages):
    """The messages about applications of which the file has only the beginning, when that does not say yes or no.
    A rejection often stands behind a friendly first sentence."""
    return [m for m in messages if m.get("cut") and not SKIP_FROM.search(m["sender"]) and "@linkedin.com" not in m["sender"]
            and classify(m["subject"], m["body"]) in ("acknowledgement", "other")
            and re.search(r"\b(application|applying|applied|candida\w+|your interest in)\b", f"{m['subject']} {m['body']}", re.I)]


def summary_of(r):
    return f"{r['label'].capitalize()}: {r['subject'][:120]}".strip()


def apply_rows(rows, apps):
    """Write matched rows into the tracker (oldest first, so the newest email wins). Returns messages.
    Every run reads the last days again. The email on file and those before it change nothing: the status may have been put right by hand since."""
    out, mails = [], {}
    for r in sorted((r for r in rows if r.get("application")), key=lambda r: when(r["date"])):
        mails.setdefault(r["application"], []).append(r)
    for id, some in mails.items():
        x = apps[id]
        known = [n for n, r in enumerate(some, 1) if (iso_date(r["date"]), summary_of(r)) == (x.get("email_date"), x.get("email_summary"))]
        if known:
            out.append(f"{id}: the email of {x['email_date']} is on file already")
        for r in some[known[-1] if known else 0:]:
            out.append(tracker.set_email(apps, id, summary=summary_of(r), tone=tracker.TONE_OF[r["label"]], date=iso_date(r["date"]),
                                         url=r.get("url"), status=tracker.STATUS_OF.get(r["label"]))[1])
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
    msgs = saved_messages(a.messages) if a.messages else list(imap_messages(a.days))
    with tracker.locked() if a.apply else contextlib.nullcontext():  # the mails are here: from now on nobody else changes the list
        apps = tracker.load()
        rows = process(msgs, apps)
        if a.apply:
            for line in apply_rows(rows, apps):
                print(line, file=sys.stderr)
            tracker.save(apps)
    print(f"{len(msgs)} message{'' if len(msgs) == 1 else 's'} read, {len(rows)} about applications, {sum(bool(r['application']) for r in rows)} of a job "
          "in the tracker.", file=sys.stderr if a.json else sys.stdout)
    if begun := only_begun(msgs):
        print(f"READ WHOLE: the file has only the beginning of {len(begun)} message{'' if len(begun) == 1 else 's'} about applications. Get each one with the mail tool "
              "(get_thread), save the answers in a file and run this again with it:", file=sys.stderr if a.json else sys.stdout)
        for m in begun:
            print(f"  {m['cut']} | {m['sender'][:40]} | {OTP.sub('[code hidden]', m['subject'])[:90]}", file=sys.stderr if a.json else sys.stdout)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        for r in rows:
            print(f"[{r['label']:>15}] {r['date'][:16]} | {r['sender'][:40]} | {r['subject'][:70]} -> {r['application'] or '?'}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    main()

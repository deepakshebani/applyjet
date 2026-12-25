"""Portable application tracker over data/applications.json (same schema as the dashboard, docs/data_model.md).

  python tools/tracker.py list [--status applied]
  python tools/tracker.py dup "<Company>" "<Role>"            # exit 1 if a similar application exists
  python tools/tracker.py add --company X --role Y --link URL --status tailored --fit 80 [--resume F] [--notes N]
  python tools/tracker.py update <doc_id> --status applied     # raw field update; 'applied' sets date=today and follow_up
                                                               # (mode prepare: only with --self, the person applied)
  python tools/tracker.py log <doc_id> <status> [--note N] [--score 4.2] [--force] [--self]
                                                               # guarded status transition (state machine)
  python tools/tracker.py email <doc_id> --summary S --tone positive|negative|neutral --date YYYY-MM-DD
                                       [--url U] [--status interview|rejected|offer]
  python tools/tracker.py set <doc_id> key=value [key=value ...] [--force]     # an own field of the board: custom.<key>=value
  python tools/tracker.py stage <doc_id>                       # derived stage + next step
  python tools/tracker.py due                                  # follow-ups due today or earlier
  python tools/tracker.py validate                             # schema check of data/applications.json, exit 1 on errors

The state machine (stage and next step) lives here so every tool and every model reads it the same way:
  shortlisted -> evaluated -> tailored -> gated -> applied -> followup
Steps before a resume is written: open-check, jd, evaluate, keywords (25 JD keywords recorded), write (a *_v8.md file).
Status values stay the dashboard enum; stage is derived from the evidence fields (open_check, jd_file, eval_score,
resume_md, resume, gates_passed, letter, follow_up) and stored in `stage` on every write.
Three words for "where is this job": status = the main stage, one of STATUSES, changed by the candidate, the inbox and the
tools; stage = how far the tools are, worked out here, never set by hand; board_stage = an own column that the person added
on the dashboard's board, inside a main stage (docs/data_model.md). `log <doc_id> <own stage>` sets status and board_stage.
The days until a follow-up are a setting (python tools/config.py get pipeline.follow_days, usually 7).
Two fields are only for sending. approved = what the gates have passed: the form's address and the fingerprints of the resume and
the letter; when one of them changes, the gates must run again. With `forced` a person let the job through although the gates did not
pass (log <id> gated --force): then a person sends it, never ApplyJet. sending = Submit was pressed and nobody has seen a confirmation
yet: such a job is never offered again, a person must look.
Several programs may work at once: `with locked():` makes reading, changing and saving one step, and save() keeps what others saved.
Set APPLYJET_DATA to use another applications.json (tests do this). --client <id> works for a client (docs/clients.md).
"""
import argparse, contextlib, datetime as dt, hashlib, json, os, random, re, sys, threading, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import config as C  # noqa: E402  first: with --client it points APPLYJET_DATA to the client's file
import ws  # noqa: E402
from db import CHECKED  # noqa: E402

PATH = os.environ.get("APPLYJET_DATA") or os.path.join(ROOT, "data", "applications.json")

# Fields the add/update CLI exposes (legacy list, kept for agents that call add/update).
FIELDS = ["company", "role", "location", "status", "source", "date", "link", "resume", "fit", "priority", "follow_up", "notes"]

# Every field used anywhere (docs/data_model.md; the list for all tools is db/schema.json, collection applications).
# type: str|int|float|bool|dict|list|date (YYYY-MM-DD)|time (a date or an ISO time)|done (the date it was done; the dashboard writes true)
SCHEMA = {
    "company": "str", "role": "str", "location": "str", "status": "str", "source": "str", "date": "date",
    "link": "str", "resume": "str", "fit": "int", "priority": "str", "follow_up": "date", "notes": "str",
    "email_summary": "str", "email_tone": "str", "email_date": "date", "email_url": "str",
    "contact_name": "str", "contact_email": "str", "warning": "str", "iv_format": "str",
    "offer_location": "str", "offer_notes": "str", "ats_score": "int",
    # written by the dashboard
    "board_stage": "str", "custom": "dict", "activity": "list", "created": "time", "followed_up_at": "time",
    "contact_id": "str", "resume_id": "str", "iv_when": "str", "iv_with": "str", "offer_salary": "str",
    "offer_deadline": "date", "jd": "str", "md": "str",
    # stage fields (state machine)
    "stage": "str", "updated": "time", "keywords": "str",
    "open_check": "str", "open_checked": "date", "open_reason": "str",
    "jd_file": "str", "eval_score": "float", "eval_verdict": "str", "eval_file": "str", "eval_reason": "str",
    "resume_md": "str", "resume_code": "str",
    "gates": "dict", "gates_passed": "bool", "gated_at": "str",
    "letter_needed": "bool", "letter": "str",
    "applied_via": "str", "applied_at": "str", "confirmation": "str", "followed_up": "done", "self_applied": "bool",
    "handoff": "str", "approved": "dict", "sending": "dict",
    "way": "str", "remote_in": "str", "marks": "list",  # tools/world.py, for showing and counting only
}
_CHECKED = "`python tools/applyjet.py gates <md> <jd> <docx> --id <id>`"
_LOOKED = "`python tools/applyjet.py open-check <url> --id <id>` (or `python tools/applyjet.py log <id> open` after a look in the browser)"
# never written by hand: a check that did not run must not look as if it had. The list is in tools/db.py; `sending` has its own rule here
BY_TOOL = {k: _LOOKED if k.startswith("open_") else _CHECKED for k in CHECKED if k != "sending"}
STATUSES = ["shortlisted", "tailored", "applied", "interview", "offer", "rejected", "dropped", "closed", "skipped"]
TERMINAL = {"rejected", "dropped", "closed", "skipped"}
PRIORITIES = ["high", "med", "low"]
TONES = ["positive", "negative", "neutral"]
OPEN_VALUES = ["open", "closed", "unknown"]
YES, NO = {"1", "true", "yes", "y"}, {"0", "false", "no", "n"}
STAGES = ["shortlisted", "evaluated", "tailored", "gated", "applied", "followup", "interview", "done"]

# Allowed status transitions without --force.
TRANSITIONS = {
    None: {"shortlisted", "tailored", "skipped", "closed"},
    "shortlisted": {"tailored", "applied", "skipped", "closed", "dropped"},
    "tailored": {"applied", "skipped", "closed", "dropped", "tailored"},
    "applied": {"interview", "rejected", "offer", "dropped", "closed"},
    "interview": {"interview", "offer", "rejected", "dropped"},
    "offer": {"dropped"},
}
# Pseudo statuses for `log`: they record a stage fact and do not change status.
PSEUDO = {"open", "unknown", "evaluated", "gated", "followup"}

OPEN_TTL_DAYS = 3        # an open-check older than this is re-done before more work or a submit
FOLLOWUP_WINDOW_DAYS = 14  # a follow-up is drafted from follow_up until 14 days later; older ones are left alone
EVAL_PASS, EVAL_MAYBE = 4.0, 3.5
DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RX = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}.*)?$")


def today():
    import run_schedule
    return run_schedule.today()  # the day of the plan, as the daily target counts it, not the day of the computer


# ---------------------------------------------------------------- the file --
LOCK_WAIT = 30  # seconds that a program waits for another one
_threads, _held = threading.RLock(), set()


class Apps(dict):
    """The applications as load() has read them. save() compares with `read`, so it writes only what was changed here."""
    read = path = None


def _lock(f):
    """The lock file, open and only for us. None: another program has it now."""
    fd = None
    try:
        fd = os.open(f, os.O_CREAT | os.O_RDWR)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if os.fstat(fd).st_ino != os.stat(f).st_ino:
                raise OSError("the program before us has just removed this file")
        return fd
    except OSError:
        if fd is not None:
            os.close(fd)
        return None


@contextlib.contextmanager
def locked(path=None):
    """Reading, changing and saving the applications as one step: the other programs wait until the block ends. It may stand inside
    another one. The lock is a file beside the applications; it is gone afterwards, and a program that crashes lets go of it."""
    p = os.path.abspath(path or PATH)
    with _threads:
        if p in _held:
            yield
            return
        os.makedirs(os.path.dirname(p), exist_ok=True)
        f, end = p + ".lock", time.monotonic() + LOCK_WAIT
        while (fd := _lock(f)) is None:
            if time.monotonic() > end:
                raise ws.WsError(f"Another program has been working on {p} for {LOCK_WAIT} seconds. Nothing was changed. Try again.")
            time.sleep(.02)
        _held.add(p)
        try:
            yield
        finally:
            _held.discard(p)
            if os.name == "nt":
                os.close(fd)  # Windows removes no open file. When the next program has it open already, that one removes it
            with contextlib.suppress(OSError):
                os.remove(f)
            if os.name != "nt":
                os.close(fd)


def _patient(step, *args):
    """Do it again when Windows refuses for a moment: another program is reading the file or puts a new one there."""
    end = time.monotonic() + 10
    while True:
        try:
            return step(*args)
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(random.uniform(.005, .05))


def _read(p):
    """The text of the file, None without one."""
    try:
        with _patient(lambda: open(p, encoding="utf-8")) as f:
            return f.read()
    except FileNotFoundError:
        return None


def load(path=None):
    p = os.path.abspath(path or PATH)
    text = _read(p) or "{}"
    d = json.loads(text)
    if isinstance(d, dict):
        d = Apps(d)
        d.read, d.path = text, p
    return d


def _merge(mine, was, now, jobs=True):
    """What other programs have saved since we read (was -> now) goes into mine, except where we have changed the same field."""
    for k in {*was, *now}:
        a, b, c = mine.get(k), was.get(k), now.get(k)
        if b == c:
            continue
        both = jobs and isinstance(a, dict) and isinstance(c, dict)
        if a != b:
            if both:
                _merge(a, b or {}, c, False)
        elif c is None:
            mine.pop(k, None)
        elif both:
            a.clear()
            a.update(c)  # the same object: the caller may still hold it
        else:
            mine[k] = c


def save(d, path=None):
    """Save the applications. When they come from load(), only what was changed since then is written, and what other programs have
    saved meanwhile stays. Any other dict is the whole new content."""
    p = os.path.abspath(path or PATH)
    with locked(p):
        now = _read(p) if getattr(d, "path", None) == p else None
        if now and now != d.read:
            _merge(d, json.loads(d.read), json.loads(now))
        text = json.dumps(d, ensure_ascii=False, indent=1, sort_keys=True)
        tmp = f"{p}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        _patient(os.replace, tmp, p)
        if isinstance(d, Apps):
            d.read, d.path = text, p


def slug(*parts):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", " ".join(parts).lower())).strip("-")[:60]


def words(s):
    return set(w for w in re.findall(r"[a-z]{3,}", (s or "").lower()) if w not in {"and", "the", "for", "with"})


def find_dup(d, company, role):
    co = (company or "").lower().split(" (")[0].strip()
    for k, a in d.items():
        if (a.get("company") or "").lower().split(" (")[0].strip() == co:
            rw, aw = words(role), words(a.get("role"))
            if rw and aw and len(rw & aw) / len(rw | aw) >= 0.5:
                return k, a
    return None


# ------------------------------------------------------------------ values --
def coerce(key, value):
    """CLI string -> typed value following SCHEMA."""
    t = SCHEMA.get(key, "str")
    if value is None or value == "":
        return None
    if key == "priority":  # as db/schema.json has it: "normal" is kept as empty
        return {"medium": "med", "normal": None}.get(str(value).lower(), str(value).lower())
    if t == "int":
        return int(float(value))
    if t == "float":
        return float(value)
    if t == "bool":
        return str(value).lower() in YES
    if t in ("dict", "list"):
        return value if isinstance(value, (dict, list)) else json.loads(value)
    return str(value)


def check_value(key, v):
    """Return an error string or None."""
    t = SCHEMA.get(key)
    if t is None or v is None or v == "":  # the dashboard writes "" for "not set"
        return None
    if t == "done" and isinstance(v, bool):
        return None
    if t in ("date", "done") and not (isinstance(v, str) and DATE_RX.match(v)):
        return f"{key} must be YYYY-MM-DD, got {v!r}"
    if t == "time" and not (isinstance(v, str) and TIME_RX.match(v)):
        return f"{key} must be YYYY-MM-DD or an ISO time, got {v!r}"
    if t == "int" and not (isinstance(v, int) and not isinstance(v, bool)):
        return f"{key} must be an integer"
    if t == "float" and not isinstance(v, (int, float)):
        return f"{key} must be a number"
    if t == "bool" and not isinstance(v, bool):
        return f"{key} must be true or false"
    if t == "dict" and not isinstance(v, dict):
        return f"{key} must be an object"
    if t == "list" and not isinstance(v, list):
        return f"{key} must be a list"
    if key == "status" and v not in STATUSES:
        return f"status {v!r} is not one of {STATUSES}"
    if key == "email_tone" and v not in TONES:
        return f"email_tone {v!r} is not one of {TONES}"
    if key == "open_check" and v not in OPEN_VALUES:
        return f"open_check {v!r} is not one of {OPEN_VALUES}"
    if key == "fit" and not 0 <= v <= 100:
        return "fit must be 0-100"
    if key == "eval_score" and not 1 <= v <= 5:
        return "eval_score must be 1-5"
    return None


def set_field(x, key, text, force=False):
    """One key=value from the command line on a row; an empty value removes the field. custom.<key> is an own field of the
    board (Customize > Fields). Returns what is wrong, or None."""
    if key.startswith("custom."):
        own = {f["k"]: f for f in C.cfg("pipeline").get("fields") or [] if isinstance(f, dict) and f.get("k")}
        f = own.get(key[7:])
        if not f and not force:
            return f"there is no own field {key[7:]!r}" + (f" (there are: {', '.join(own)})" if own else " (add it in the dashboard: Customize > Fields)")
        val, kind, name = text.strip() or None, (f or {}).get("type"), (f or {}).get("l") or key[7:]
        if val and kind == "number":
            if not re.fullmatch(r"[+-]?(\d+(\.\d*)?|\.\d+)", val):
                return f"{name} must be a number"
            val = float(val) if float(val) % 1 else int(float(val))
        elif val and kind == "yesno":
            if val.lower() not in YES | NO:
                return f"{name} is yes or no"
            val = val.lower() in YES
        elif val and kind == "date" and not DATE_RX.match(val):
            return f"{name} must be YYYY-MM-DD"
        elif val and kind == "choice" and f.get("opts") and val not in f["opts"]:
            return f"{name} is one of: {', '.join(map(str, f['opts']))}"
        rest = {**(x.get("custom") or {}), key[7:]: val}
        x["custom"] = {k: v for k, v in rest.items() if v is not None}
        return None
    if key in BY_TOOL:
        return f"{key} is never set by hand, it comes from {BY_TOOL[key]}"
    if key == "sending" and text:
        return "sending is written when Submit is pressed. It can only be emptied (sending=), after a person has seen that nothing arrived"
    if key not in SCHEMA and not force:
        return f"unknown field {key!r} (see docs/data_model.md)"
    try:
        val = coerce(key, text)
    except ValueError:
        val = text  # check_value says what it should be
    err = check_value(key, val)
    if err and not force:
        return err
    if key in ("link", "resume", "letter") and val != x.get(key):
        unapprove(x)
    if val is None:
        x.pop(key, None)
    else:
        x[key] = val
    return None


def fingerprint(x):
    """What is approved when the gates pass, and nothing else may be sent: the form's address and exactly these files."""
    out = {"link": x.get("link") or ""}
    for k in ("resume", "letter"):
        if x.get(k):
            try:
                with open(_full(x[k]), "rb") as f:
                    out[k] = hashlib.sha256(f.read()).hexdigest()
            except OSError:
                out[k] = "no such file"
    return out


def unapprove(x):
    """Another address or another file: the gates must run again."""
    for k in ("gates_passed", "gated_at", "approved"):
        x.pop(k, None)


def validate(d):
    """Schema check. Returns (errors, warnings)."""
    errors, warns = [], []
    if not isinstance(d, dict):
        return ["applications.json must be an object {doc_id: fields}"], []
    for k, a in d.items():
        if not isinstance(a, dict):
            errors.append(f"{k}: not an object"); continue
        for req in ("company", "role", "status"):
            if not a.get(req):
                errors.append(f"{k}: missing {req}")
        for key, v in a.items():
            if key not in SCHEMA:
                warns.append(f"{k}: unknown field {key!r}")
                continue
            if key == "priority" and v not in (*PRIORITIES, "", None):
                (warns if v in ("medium", "normal") else errors).append(f"{k}: priority {v!r} (use high, med or low)")
                continue
            err = check_value(key, v)
            if err:
                errors.append(f"{k}: {err}")
        r = a.get("resume") or ""
        if a.get("status") in ("shortlisted", "tailored") and (re.match(r"https?://", r) or re.search(r"\)\s*$", r) or r.endswith(".md")):
            warns.append(f"{k}: resume {r[:60]!r} is not a repo path (run tools/migrate_tracker.py)")
    return errors, warns


# ------------------------------------------------------------- transitions --
def _add_days(iso, n):
    return (dt.date.fromisoformat(iso) + dt.timedelta(days=n)).isoformat()


def main_status(status):
    """The main stage of an own stage of the board ("phone_screen" -> "interview"); every other word stays as it is."""
    own = None if status in STATUSES or status in PSEUDO else C.own_stage(status)
    return own["base"] if own else status


def transition(d, doc_id, status, note=None, force=False, self_applied=False, score=None, date=None, fields=None):
    """Guarded status change. Returns (ok, message). Mutates d in place; caller saves."""
    x = d.get(doc_id)
    if x is None:
        return False, f"no such doc: {doc_id}"
    t = today().isoformat()
    cur, board, status = x.get("status"), status, main_status(status)
    for k, v in (fields or {}).items():
        x[k] = v
    if status in PSEUDO:
        if status in ("open", "unknown"):
            x["open_check"], x["open_checked"] = status, t
        elif status == "evaluated":
            s = score if score is not None else x.get("eval_score")
            if s is None:
                return False, "evaluated needs --score (1-5) from the job-eval report"
            x["eval_score"] = float(s)
            x["fit"] = int(round(float(s) * 20))
            if not x.get("eval_verdict"):
                x["eval_verdict"] = "build" if float(s) >= EVAL_PASS or (float(s) >= EVAL_MAYBE and x.get("eval_reason")) else "skip"
        elif status == "gated":
            g = x.get("gates") or {}
            if not force and not (g and all(v in ("PASS", "SKIP", "WARN") for v in g.values()) and x.get("gates_passed")):
                return False, "gated needs a passing `python tools/applyjet.py gates ... --id` run. When the candidate decides to use it as it is: --force with the reason in --note; then a person sends it, never ApplyJet"
            if force and not note:
                return False, "gated with --force needs the reason in --note"
            if force:  # a person decides, for exactly these files, and so a person sends it: see stage_of
                x.update(gates_passed=True, gated_at=dt.datetime.now().astimezone().replace(microsecond=0).isoformat(), approved={**fingerprint(x), "forced": True})
        elif status == "followup":
            x["followed_up"] = t
        if note:
            x["notes"] = ((x.get("notes") or "") + f" | {t}: {note}").strip(" |")
        x["stage"] = stage_of(x)[0]; x["updated"] = t
        return True, f"{doc_id}: recorded {status}"
    if status not in STATUSES:
        own = [c["k"] for c in C.columns() if c.get("base")]
        return False, f"unknown status {status!r}; use one of {STATUSES + own + sorted(PSEUDO)}"
    allowed = TRANSITIONS.get(cur, set())
    if cur != status and status not in allowed and not force:
        return False, f"{doc_id}: {cur} -> {status} is not allowed (allowed: {sorted(allowed) or 'none, terminal'}); use --force to override"
    if status == "applied" and cur != "applied":
        if not (x.get("gates_passed") or self_applied or force):
            return False, (f"{doc_id}: gates have not passed. Run `python tools/applyjet.py gates ... --id {doc_id}` first. "
                           "If the candidate applied on their own, add --self.")
        x["date"] = date or t
        x["applied_at"] = dt.datetime.now().astimezone().replace(microsecond=0).isoformat()
        x["follow_up"] = _add_days(x["date"], C.follow_days())
        if self_applied:
            x["self_applied"] = True
    if status == "applied":
        x.pop("handoff", None)
        x.pop("sending", None)
    if status == "closed":
        x["open_check"], x["open_checked"] = "closed", t
    x["status"] = status
    if board != status:
        x["board_stage"] = board
    elif cur != status:
        x.pop("board_stage", None)  # an own stage belongs to the main stage the job has just left
    if note:
        x["notes"] = ((x.get("notes") or "") + f" | {t}: {note}").strip(" |")
    x["stage"] = stage_of(x)[0]; x["updated"] = t
    return True, f"{doc_id}: {cur} -> {status}" + (f" ({C.own_stage(board).get('l') or board})" if board != status else "")


def needs_self(d, doc_id, status):
    """In the mode prepare ApplyJet never submits, so only the person can have applied: what to say when --self is missing, else ""."""
    x = d.get(doc_id) or {}
    if main_status(status) != "applied" or x.get("status") == "applied" or x.get("sending"):
        return ""  # this change does not say that something was sent, or it was ApplyJet's own sending, which has arrived after all
    try:
        import run_schedule as RS
        if RS.effective()[0].get("mode") == "auto_submit":
            return ""
    except Exception as e:  # fail closed when the schedule cannot be read
        print(f"warning: schedule not read ({e})", file=sys.stderr)
    return (f"{doc_id}: the schedule is in prepare mode (or could not be read), so ApplyJet never submits. Hand it to the candidate: "
            f"`python tools/applyjet.py set {doc_id} \"handoff=READY_TO_SUBMIT: prepare mode\"`. If the candidate submitted it: "
            f"`python tools/applyjet.py log {doc_id} applied --self`")


TONE_OF = {"offer": "positive", "interview": "positive", "assessment": "positive",
           "rejection": "negative", "acknowledgement": "neutral", "action": "neutral", "other": "neutral"}
STATUS_OF = {"offer": "offer", "interview": "interview", "assessment": "interview", "rejection": "rejected"}


def set_email(d, doc_id, summary=None, tone=None, date=None, url=None, status=None):
    """Record the latest employer email. Status changes only along allowed transitions. Returns (ok, message)."""
    x = d.get(doc_id)
    if x is None:
        return False, f"no such doc: {doc_id}"
    if tone and tone not in TONES:
        return False, f"tone must be one of {TONES}"
    if date and not DATE_RX.match(date):
        return False, "date must be YYYY-MM-DD"
    old = x.get("email_date")
    if old and date and date < old:
        return True, f"{doc_id}: older email ({date}) than the one on file ({old}); kept"
    for k, v in (("email_summary", summary), ("email_tone", tone), ("email_date", date), ("email_url", url)):
        if v is not None:
            x[k] = v
    msg = f"{doc_id}: email recorded"
    if status and status != x.get("status"):
        if status in TRANSITIONS.get(x.get("status"), set()):
            msg += f", {x.get('status')} -> {status}"
            x["status"] = status
            x.pop("board_stage", None)
        else:
            msg += f" (status stays {x.get('status')}: {status} not allowed from it)"
    x["stage"] = stage_of(x)[0]; x["updated"] = today().isoformat()
    return True, msg


# ------------------------------------------------------------ state machine --
def _full(p):
    return p if os.path.isabs(p) else os.path.join(C.root(), p)


def _file_ok(p):
    return bool(p) and os.path.exists(_full(p))


def _mtime(p):
    try:
        return os.path.getmtime(_full(p)) if p else None
    except OSError:
        return None


def _stale(date_str, days):
    if not date_str:
        return True
    try:
        return (today() - dt.date.fromisoformat(date_str)).days > days
    except ValueError:
        return True


STEP_RANK = {"close": 0, "skip": 0, "apply": 1, "ready_to_submit": 1, "letter": 2, "fix-resume": 3, "gates": 4, "build": 5, "write": 6,
             "keywords": 6.5, "evaluate": 7, "jd": 8, "open-check": 9, "open-check-manual": 10, "followup": 11}


def is_v8(p):
    """Only resumes_md/*_v8.md files follow the final prompt; older ones are history (resumes_md/README.md)."""
    return bool(p) and os.path.basename(p).lower().endswith("_v8.md")


def names_for(company):
    """(md name, company code) for the hints: tools/profile.py md_name() and company_code()."""
    try:
        import profile as P  # tools/profile.py (tools/ is first on sys.path)
        return P.md_name(company or ""), P.company_code(company or "")
    except Exception:
        return "<Company>_v8", "<Code>"


def for_client(text):
    """The text with --client <id> behind every command in it, when we work for a client: without it the command would change the
    application of the owner that has the same id. (batch.py and clients.py name the client in their own way.)"""
    if C.client() == "me":
        return text
    return re.sub(r"`(python tools/(?!batch\.py|clients\.py)\w+\.py(?:(?!--client)[^`])*)`", rf"`\1 --client {C.client()}`", text)


def stage_of(x, doc_id="<id>", follow=None):
    """-> (stage, step or None, hint). step None = nothing for an agent to do now (waiting or finished). follow: the setting
    follow_days, when the caller asks for many jobs and has read it already."""
    st = x.get("status")
    if st in TERMINAL:
        return "done", None, f"status {st}"
    if st == "offer":
        return "done", None, "offer: the candidate decides"
    if st == "interview":
        return "interview", None, "interview: prep with the interview-coach agent; the candidate attends"
    if st == "applied":
        if x.get("email_tone") in ("positive", "negative"):
            return "applied", None, "employer replied; see email_summary"
        fu = x.get("follow_up") or (_add_days(x["date"], follow or C.follow_days()) if x.get("date") else None)
        now = today().isoformat()
        late = fu and _add_days(fu, FOLLOWUP_WINDOW_DAYS) < now
        if fu and fu <= now and not x.get("followed_up") and not late:
            return "followup", "followup", (f"draft a follow-up (drafts only, never send), then "
                                            f"`python tools/applyjet.py log {doc_id} followup`")
        return "applied", None, "waiting for a reply; run `python tools/applyjet.py gmail` to scan"
    # pre-apply: shortlisted or tailored
    if x.get("sending"):
        return "gated", None, (f"{unsure(x['sending'])}. It arrived: `python tools/applyjet.py log {doc_id} applied`. It did not: "
                               f"`python tools/applyjet.py set {doc_id} sending= handoff=`, then it is offered again")
    if x.get("handoff"):
        # the model could not finish this job's step (no browser, a wall still there after 5 min, an unknown
        # required question): a human takes it over and `next` moves on to other jobs
        stage = "gated" if x.get("gates_passed") else ("tailored" if x.get("resume") else "shortlisted")
        return stage, None, (f"handed to the human: {x['handoff']} (when done: `python tools/applyjet.py log {doc_id} applied --self`, "
                             f"or `python tools/applyjet.py set {doc_id} handoff=` to give it back to the model)")
    oc = x.get("open_check")
    if oc == "closed":
        return "shortlisted", "close", f"posting closed: `python tools/applyjet.py log {doc_id} closed`"
    if oc == "unknown" and not _stale(x.get("open_checked"), 0):
        return "shortlisted", "open-check-manual", (f"open {x.get('link')} in a browser; then "
                                                    f"`python tools/applyjet.py log {doc_id} open` or `python tools/applyjet.py log {doc_id} closed`")
    if oc != "open" or _stale(x.get("open_checked"), OPEN_TTL_DAYS):
        return "shortlisted", "open-check", f"`python tools/applyjet.py open-check \"{x.get('link') or ''}\" --id {doc_id}`"
    if not _file_ok(x.get("jd_file")):
        return "shortlisted", "jd", f"`python tools/applyjet.py jd \"{x.get('link') or ''}\" --id {doc_id}`"
    s = x.get("eval_score")
    if s is None:
        return "shortlisted", "evaluate", (f"run the job-eval skill on {x.get('jd_file')}, then "
                                           f"`python tools/applyjet.py log {doc_id} evaluated --score <1-5>`")
    if x.get("eval_verdict") == "skip" or s < EVAL_MAYBE or (s < EVAL_PASS and not x.get("eval_reason")):
        return "evaluated", "skip", f"eval {s} is below the gate: `python tools/applyjet.py log {doc_id} skipped --note \"eval {s}\"`"
    md_name, code = names_for(x.get("company"))
    if not (x.get("keywords") or "").strip():
        return "evaluated", "keywords", (f"pick the 25 JD keywords: `python tools/keyword_score.py extract {x.get('jd_file')}`, "
                                         f"edit them, then `python tools/applyjet.py set {doc_id} \"keywords=k1,k2,...\"`")
    if not _file_ok(x.get("resume_md")) or not is_v8(x.get("resume_md")):
        old = (f" ({x.get('resume_md')} is a pre-v8 file, history only)" if x.get("resume_md") and not is_v8(x.get("resume_md")) else "")
        return "evaluated", "write", (f"write resumes_md/{md_name}.md with CV Forge and `python tools/config.py prompt resume`{old} "
                                      f"(`python tools/applyjet.py projects {x.get('jd_file')}` for projects), then "
                                      f"`python tools/applyjet.py set {doc_id} resume_md=resumes_md/{md_name}.md`")
    md_t, docx_t = _mtime(x.get("resume_md")), _mtime(x.get("resume"))
    if not x.get("resume") or docx_t is None or (md_t and md_t > docx_t + 1):
        built_md = os.path.splitext(os.path.basename(x.get("resume_md")))[0]
        return "evaluated", "build", f"`python tools/applyjet.py build {built_md} {x.get('resume_code') or code} --id {doc_id}`"
    gates = x.get("gates") or {}
    try:
        ts = dt.datetime.fromisoformat(x.get("gated_at") or "").timestamp()
        fresh = docx_t <= ts + 1 and (md_t or 0) <= ts + 1
    except ValueError:
        fresh = False
    seen = dict(x.get("approved") or {})
    forced = seen.pop("forced", False)
    if not x.get("gates_passed") or not fresh or seen != fingerprint(x):
        failed = [k for k, v in gates.items() if v == "FAIL" and k not in OPTIONAL_GATES and k != "where"]  # the place is no fault of the resume
        if failed and not x.get("gates_passed") and fresh:
            return "tailored", "fix-resume", ("fix " + ", ".join(failed) + " in the .md (true facts only), rebuild, "
                                              f"re-run gates; below {C.limits()['ats']:g} at the honest ceiling the candidate decides")
        first = "the pages could not be counted: install or repair LibreOffice first, the resume is not the fault. Then " if fresh and gates.get("pages") == "SKIP" else ""
        return "tailored", "gates", f"{first}`python tools/applyjet.py gates {x.get('resume_md')} {x.get('jd_file')} {x.get('resume')} --id {doc_id}`"
    if x.get("letter_needed") and not _file_ok(x.get("letter")):
        return "gated", "letter", (f"write the cover letter .md (`python tools/config.py prompt cover_letter`), then "
                                   f"`python tools/applyjet.py letter <md> <Code> --id {doc_id}`")
    if forced:
        return "gated", "ready_to_submit", (f"{LET_THROUGH}. Check the files and answers, then hand it over: "
                                            f"`python tools/applyjet.py set {doc_id} \"handoff=READY_TO_SUBMIT: let through by a person, <portal and answers>\"`")
    return "gated", "apply", (f"`python tools/applyjet.py apply {doc_id}` (dry run) then `python tools/applyjet.py apply {doc_id} --submit{as_worker()}`; "
                              f"other portals by hand per docs/portal_playbook.md, only when `python tools/world.py check --id {doc_id} --send` says that it fits, then `python tools/applyjet.py log {doc_id} applied`")


LET_THROUGH = "a person let this one through without a passing gate run, so a person sends it"


def as_worker():
    """For a client an application is only sent under the name of a claim (tools/apply_form.py), so the command that we print has it."""
    if C.client() == "me":
        return ""
    name = os.environ.get("APPLYJET_WORKER")
    if not name:
        return " --worker <your worker name>"
    plain = re.fullmatch(r"[\w.:-]+", name)  # not inside the f-string: before Python 3.12 a backslash there stops every tool
    return f" --worker {name if plain else json.dumps(name, ensure_ascii=False)}"


def unsure(mark):
    """One sentence for a person about the mark `sending`."""
    return (f"UNSURE: Submit was pressed on {str(mark.get('at'))[:16].replace('T', ' at ')} and no confirmation was seen, "
            "so look in the mailbox and on the employer's page whether the application arrived")


OPTIONAL_GATES = {"page_fill", "audit"}  # AGENTS.md section 7: shown as WARN, never block a submit
PRI_RANK = {"high": 0, "med": 1, "medium": 1, "low": 2}


def actionable(d):
    """All jobs with a step, best first: closest to submission, then priority, then fit."""
    rows, follow = [], C.follow_days()
    for k, x in d.items():
        stage, step, hint = stage_of(x, k, follow)
        if step:
            rows.append(dict(id=k, company=x.get("company"), role=x.get("role"), status=x.get("status"),
                             stage=stage, step=step, hint=hint, link=x.get("link"), priority=x.get("priority"),
                             fit=x.get("fit")))
    rows.sort(key=lambda r: (STEP_RANK.get(r["step"], 99), PRI_RANK.get(r["priority"] or "med", 1), -(r["fit"] or 0), r["id"]))
    return rows


# --------------------------------------------------------------------- CLI --
def main():
    ap = C.add_client(argparse.ArgumentParser(description="The application tracker, data/applications.json (docs/data_model.md)."))
    sub = ap.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("list"); l.add_argument("--status")
    u = sub.add_parser("dup"); u.add_argument("company"); u.add_argument("role")
    a = sub.add_parser("add")
    for f in FIELDS:
        a.add_argument("--" + f, type=int if f == "fit" else str)
    up = sub.add_parser("update"); up.add_argument("doc_id")
    for f in FIELDS:
        up.add_argument("--" + f, type=int if f == "fit" else str)
    up.add_argument("--self", dest="self_applied", action="store_true", help="the person applied on their own")
    lg = sub.add_parser("log"); lg.add_argument("doc_id"); lg.add_argument("status")
    lg.add_argument("--note"); lg.add_argument("--score", type=float); lg.add_argument("--date")
    lg.add_argument("--force", action="store_true"); lg.add_argument("--self", dest="self_applied", action="store_true")
    em = sub.add_parser("email"); em.add_argument("doc_id")
    em.add_argument("--summary"); em.add_argument("--tone", choices=TONES); em.add_argument("--date")
    em.add_argument("--url"); em.add_argument("--status", choices=["interview", "rejected", "offer"])
    se = sub.add_parser("set"); se.add_argument("doc_id"); se.add_argument("pairs", nargs="+")
    se.add_argument("--force", action="store_true")
    sg = sub.add_parser("stage"); sg.add_argument("doc_id")
    sub.add_parser("due")
    sub.add_parser("validate")
    for p in sub.choices.values():
        C.add_client(p)
    args = ap.parse_args()
    with locked() if args.cmd in ("add", "update", "log", "email", "set") else contextlib.nullcontext():
        run(args)


def run(args):
    d = load(); t = today()
    if args.cmd in ("log", "update") and args.status and not (args.self_applied or getattr(args, "force", False)):
        stop = needs_self(d, args.doc_id, args.status)
        if stop:
            sys.exit(for_client(stop))
    if args.cmd == "list":
        for k, x in sorted(d.items(), key=lambda kv: kv[1].get("date") or ""):
            if not args.status or x.get("status") == args.status:
                print(f"{k:40} {(x.get('status') or ''):11} {(x.get('date') or ''):10} {x.get('company') or ''} | {x.get('role') or ''}")
    elif args.cmd == "dup":
        hit = find_dup(d, args.company, args.role)
        print(f"DUPLICATE: {hit[0]} ({hit[1].get('status')})" if hit else "new")
        sys.exit(1 if hit else 0)
    elif args.cmd == "add":
        if find_dup(d, args.company, args.role):
            raise SystemExit("already tracked: " + find_dup(d, args.company, args.role)[0])
        doc = {f: getattr(args, f) for f in FIELDS if getattr(args, f) is not None}
        doc.setdefault("status", "shortlisted")
        err = check_value("status", doc["status"])
        if err:
            raise SystemExit(err)
        k = slug(args.company or "", args.role or "")
        doc["stage"] = stage_of(doc, k)[0]; doc["updated"] = t.isoformat()
        d[k] = doc; save(d); print("added", k)
    elif args.cmd == "update":
        x = d.get(args.doc_id) or sys.exit("no such doc: " + args.doc_id)
        for f in FIELDS:
            if getattr(args, f) is not None:
                err = check_value(f, getattr(args, f))
                if err:
                    raise SystemExit(err)
                if f == "status" and x.get("status") != args.status:
                    x.pop("board_stage", None)
                if f in ("link", "resume") and x.get(f) != getattr(args, f):
                    unapprove(x)
                x[f] = getattr(args, f)
        if args.status == "applied":
            if not x.get("gates_passed"):
                print("warning: no passing gate run recorded for this job (applyjet gates --id)", file=sys.stderr)
            if not args.date:
                x["date"] = t.isoformat()
            x["follow_up"] = _add_days(x["date"], C.follow_days())
            x.pop("handoff", None); x.pop("sending", None)
            if args.self_applied:
                x["self_applied"] = True
        x["stage"] = stage_of(x, args.doc_id)[0]; x["updated"] = t.isoformat()
        save(d); print("updated", args.doc_id)
    elif args.cmd == "log":
        ok, msg = transition(d, args.doc_id, args.status, note=args.note, force=args.force,
                             self_applied=args.self_applied, score=args.score, date=args.date)
        if ok:
            save(d)
        print(for_client(msg)); sys.exit(0 if ok else 1)
    elif args.cmd == "email":
        ok, msg = set_email(d, args.doc_id, args.summary, args.tone, args.date, args.url, args.status)
        if ok:
            save(d)
        print(for_client(msg)); sys.exit(0 if ok else 1)
    elif args.cmd == "set":
        x = d.get(args.doc_id) or sys.exit("no such doc: " + args.doc_id)
        for pair in args.pairs:
            if "=" not in pair:
                sys.exit(f"expected key=value, got {pair!r}")
            k, v = pair.split("=", 1)
            if k == "status" and not args.force:
                sys.exit("change status with `log` (guarded transitions), not `set`")
            err = set_field(x, k, v, args.force)
            if err:
                sys.exit(for_client(err) + ("" if k in BY_TOOL or k == "sending" else "; --force to save it anyway"))
        x["stage"] = stage_of(x, args.doc_id)[0]; x["updated"] = t.isoformat()
        save(d); print("set", args.doc_id)
    elif args.cmd == "stage":
        x = d.get(args.doc_id) or sys.exit("no such doc: " + args.doc_id)
        stage, step, hint = stage_of(x, args.doc_id)
        print(for_client(json.dumps({"id": args.doc_id, "stage": stage, "step": step, "hint": hint}, ensure_ascii=False)))
    elif args.cmd == "due":
        for k, x in d.items():
            if x.get("status") == "applied" and x.get("follow_up") and x["follow_up"] <= t.isoformat():
                print(f"{x['follow_up']}  {x.get('company')} | {x.get('role')}  ({k})")
    elif args.cmd == "validate":
        errors, warns = validate(d)
        for w in warns[:50]:
            print("WARN ", w)
        for e in errors:
            print("ERROR", e)
        print(f"{len(d)} docs, {len(errors)} error(s), {len(warns)} warning(s)")
        sys.exit(1 if errors else 0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    main()

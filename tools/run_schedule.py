"""run_schedule.py: when ApplyJet may run, how many applications are left, and which jobs fit the candidate's settings.

The phone dashboard stores the doc settings/schedule:
  {enabled, timezone "Europe/Dublin", days ["mon".."sun"], slots [{start "HH:MM", end "HH:MM"}], daily_target,
   weekly_target, max_per_run, mode "prepare"|"auto_submit", job_families [], min_fit, pause_until, updated,
   places [], way "any"|"onsite"|"remote", remote_from [], visa "all"|"may_work"|"sponsor", languages [], min_pay}
What places to pay mean is in tools/world.py. locations, remote_ok and old_was are for older pages and tools; each saved copy is
read with world.settle, so a plan that has only those still counts.

Effective schedule = built-in defaults (tools/profile.py SCHEDULE_DEFAULT), then the "schedule" block in
profile/candidate.json, then the dashboard copy in data/settings/schedule.json (gitignored; the cloud bridge writes
it every run, or `python tools/applyjet.py schedule --from-json export.json`). The local file wins.

The cloud runner starts every hour. What it does at one start is decided by its switches, the doc settings/cloud_control
(kept beside the schedule as cloud_control.json by the same --from-json), see cloud_plan():
  {paused, daily_hour_utc, check_every, notify "important"|"off", run_now {mode "full"|"requests"} or null}
What it writes there is ready-made in cloud_writes(): a run that begins says so (settings/cloud running_since), so that the next start
neither begins the same again nor works at the same time.

Library (tools/applyjet.py uses these):
  effective()                 -> (schedule dict, list of sources used)
  now_local(sch)              -> aware datetime in the schedule's time zone (APPLYJET_NOW / APPLYJET_TODAY in tests); without sch: of the open plan
  today(cid)                  -> the date on the clock of a person's plan, for every tool that writes or compares a day (default: whose data is open)
  counts(d, sch, now)         -> applied today / this week / this run
  decide(d, sch, now)         -> dict(should_run_now, reason, left_today, left_week, run_limit, ...)
  cloud_plan(ctl, now, sch=sch, own=own_now(now, run)) -> dict(do "full"|"requests"|"nothing", reason, clear_run_now, daily) for one start of the cloud task
  cloud_writes(plan, docs, utc) -> {"before": [...], "idle": [...]}: what such a start sends to the dashboard, as its database tool takes it
  job_ok(x, sch, me)          -> (True, "") or (False, why): what world.fits says of place, way, right to work, language and
                                 pay, then job_families and min_fit
  where_line(sch), place_words(x)  -> the places of a plan and of a job, for people and for counting

Times: the zone of the plan through zoneinfo. Without the tz database (Windows with no tzdata package) Europe/Dublin and Europe/London
still work, by their own rule: UTC+0 in winter, UTC+1 from the last Sunday of March to the last Sunday of October (01:00 UTC). Every
other zone then counts in UTC, and tz() says so on stderr, decide() in local_time and doctor with FAIL.
"""
import copy, datetime as dt, json, os, re, sys, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import db  # noqa: E402
import profile as P  # noqa: E402  tools/profile.py
import world  # noqa: E402
import ws  # noqa: E402

PATH = os.environ.get("APPLYJET_SCHEDULE") or os.path.join(ROOT, "data", "settings", "schedule.json")
RUN_STATE = os.path.join(os.path.dirname(PATH), "run_state.json")
DAYS = P.DAYS
APPLIED_STATUSES = {"applied", "interview", "offer", "rejected"}  # what counts as sent, the same in every tool and on the dashboard


def _path():
    return os.environ.get("APPLYJET_SCHEDULE") or PATH


def _run_state_path():
    return os.path.join(os.path.dirname(_path()), "run_state.json")


# ------------------------------------------------------------------ load --
def normalise(s):
    """Dashboard doc -> clean dict (days lower-case 3 letters, numbers as int, keys starting with _ dropped)."""
    out = {}
    for k, v in (s or {}).items():
        if k.startswith("_") or k not in P.SCHEDULE_DEFAULT:
            continue
        if k == "days" and isinstance(v, list):
            v = [str(x).lower()[:3] for x in v if str(x).lower()[:3] in DAYS]
        if k in ("daily_target", "weekly_target", "max_per_run", "min_fit") and isinstance(v, str) and v.strip():
            try:
                v = int(float(v))
            except ValueError:
                pass  # kept as given: schedule_problems reports it
        if k in ("enabled", "remote_ok") and isinstance(v, str):
            v = v.strip().lower() in ("1", "true", "yes", "on")
        if k == "pause_until" and v in ("", None):
            v = None
        out[k] = v
    return out


def read_local():
    p = _path()
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f"run_schedule: cannot read {p} ({e}); ignoring it", file=sys.stderr)
        return None


def settings_docs(raw):
    """{"schedule": {...}, "cloud_control": {...}, "cloud": {...}, "connect_state": {...}} from the dashboard's collection
    "settings" in any shape: a list of documents, an object of documents, a full backup file, or the schedule document alone."""
    for k in ("data", "settings", "docs", "documents", "items", "results"):  # a file or an answer around the documents
        if isinstance(raw, dict) and "schedule" not in raw and isinstance(raw.get(k), (dict, list)):
            raw = raw[k]
    if isinstance(raw, list):
        docs = {}
        for d in raw:
            did = next((d[k] for k in ("id", "_id", "doc_id", "docId", "name", "path") if isinstance(d.get(k), str)), "") if isinstance(d, dict) else ""
            body = next((d[k] for k in ("data", "fields", "value") if isinstance(d.get(k), dict)), d) if did else None
            if did:
                docs[did.split("/")[-1]] = body
        return docs
    if isinstance(raw, dict) and raw and not any(k in raw for k in ("schedule", "cloud_control", "cloud", "connect_state")):
        return {"schedule": raw}
    return raw if isinstance(raw, dict) else {"schedule": raw}


def _write(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
    ws.replace(tmp, p)  # waits while another program reads the old file (Windows)


def misread(docs):
    """[problem] for a document that is not empty and has none of its own fields. Then the file was read in a wrong way, and without a word
    neither the pause nor the plan from the phone would count. The same for switches with run_now but without paused: the page always
    writes both, so a run that took back run_now wrote over the others, and nobody knows whether the runner is paused."""
    known = db.load_schema()["collections"]["settings"]["documents"]
    out = [f"settings/{k} has none of its fields, only {', '.join(sorted(map(str, docs[k]))[:5])}. Save the list again as the database tool "
           "gives it. Nothing was changed" for k in ("schedule", "cloud_control") if isinstance(docs.get(k), dict)
           and set(docs[k]) - {"updated", "created", "rev"} and not set(docs[k]) & set(known[k]["fields"])]
    ctl = docs.get("cloud_control")
    if isinstance(ctl, dict) and "run_now" in ctl and not isinstance(ctl.get("paused"), bool):
        out.append("settings/cloud_control does not say whether the runner is paused: its other switches were written over. A person must set them "
                   "once in the dashboard (Schedule, the cloud runner). Nothing was changed")
    return out


def save_local(raw):
    """Write the dashboard export to data/settings/schedule.json. When the whole collection "settings" came: the runner's
    switches beside it, and what tools/connect.py has sent before (else a cloud run would make doubles in a CRM).
    Returns (path, problems)."""
    docs = settings_docs(raw)
    wrong = misread(docs)
    if wrong:
        return None, wrong
    s = docs.get("schedule") if "schedule" in docs else read_local() or {}  # only the others came: keep the schedule
    if not isinstance(s, dict):
        return None, ["the schedule doc is not a JSON object"]
    s = normalise(s)  # numbers sent as text ("4") and day names ("Mon") are accepted, then checked
    probs = P.schedule_problems(s)
    if probs:
        return None, probs
    p = _path()
    if docs.get("schedule") is not None:
        s.setdefault("updated", dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat())
        _write(p, s)
    if isinstance(docs.get("cloud_control"), dict):
        seen = docs.get("cloud") if isinstance(docs.get("cloud"), dict) else {}
        _write(control_path(), {**docs["cloud_control"], **{k: seen.get(k) or "" for k in SEEN}})
    elif getattr(raw, "whole", False) and "cloud_control" not in docs and "schedule" in docs and ws.client() == ws.ME and os.path.exists(control_path()):
        os.remove(control_path())                          # the whole list has no switches: those of an earlier run do not count any more. A list
        #                                                    without the plan can be one document alone, and then nothing is known about them
    if isinstance(docs.get("connect_state"), dict):
        import connect
        connect.keep_state(docs["connect_state"])
    return p, []


SEEN = ("last_full_run", "running_since", "last_check")  # what the last runs wrote in settings/cloud and the next start must know


def control_path():
    """The runner's switches. One runner works for everybody, so with many clients this is the owner's file."""
    return os.environ.get("APPLYJET_CLOUD_CONTROL") or os.path.join(ROOT, "data", "settings", "cloud_control.json")


def cloud_control():
    """The saved switches, or None when no copy of settings/cloud_control is here (a run on a computer needs none)."""
    try:
        with open(control_path(), encoding="utf-8") as f:
            c = json.load(f)
        return c if isinstance(c, dict) else None
    except (OSError, ValueError):
        return None


def effective():
    home = world.home_of()
    sch = world.settle(P.schedule(), home)
    src = ["defaults"] + (["profile/candidate.json"] if P.load().get("schedule") else [])
    local = read_local()
    if isinstance(local, dict):
        sch = {**sch, **world.settle(normalise(local), home)}
        src.append(os.path.relpath(_path(), ROOT).replace("\\", "/") if not os.path.relpath(_path(), ROOT).startswith("..") else _path())
    return sch, src


# ------------------------------------------------------------------ time --
def _last_sunday(year, month):
    d = dt.date(year, month + 1, 1) - dt.timedelta(days=1) if month < 12 else dt.date(year, 12, 31)
    return d - dt.timedelta(days=(d.weekday() + 1) % 7)


class _IrishTime(dt.tzinfo):
    """Europe/Dublin without the tz database: GMT in winter, IST (UTC+1) in summer."""

    def _summer(self, utc_naive):
        y = utc_naive.year
        start = dt.datetime.combine(_last_sunday(y, 3), dt.time(1))
        end = dt.datetime.combine(_last_sunday(y, 10), dt.time(1))
        return start <= utc_naive < end

    def utcoffset(self, d):
        if d is None:
            return dt.timedelta(0)
        guess = d.replace(tzinfo=None) - dt.timedelta(hours=1)
        return dt.timedelta(hours=1 if self._summer(guess) else 0)

    def dst(self, d):
        return self.utcoffset(d)

    def tzname(self, d):
        return "IST" if self.utcoffset(d) else "GMT"

    def fromutc(self, d):
        u = d.replace(tzinfo=None)
        return (u + dt.timedelta(hours=1 if self._summer(u) else 0)).replace(tzinfo=self)


def _open(name):
    from zoneinfo import ZoneInfo
    try:
        return ZoneInfo(name)
    except Exception:  # not only ZoneInfoNotFoundError: "America" is a folder, "../x" a ValueError
        return _IrishTime() if name in P.OWN_RULE else dt.timezone.utc if name in ("UTC", "Etc/UTC") else None


def zone_lost(name):
    """Why the time zone of a plan cannot be opened here and how to repair that, "" when it can."""
    name = str(name or "Europe/Dublin")
    return "" if _open(name) else P.zone_problem(name) or P.NO_ZONES


_said = set()


def tz(name="Europe/Dublin"):
    name = str(name or "Europe/Dublin")
    z = _open(name)
    if not z and name not in _said:  # once in each run
        _said.add(name)
        print(f"run_schedule: the time zone {name} cannot be opened, so times and days are in UTC. {zone_lost(name)}", file=sys.stderr)
    return z or dt.timezone.utc


_zones = {}  # {file: (its state, the zone in it)}: today() is asked for each row of a list


def _zone_in(p, pick):
    """The time zone that a file names, None when it names none. It is read again only when it has changed."""
    try:
        st = os.stat(p)
        mark = (st.st_mtime_ns, st.st_size, st.st_ino)
        if _zones.get(p, ("",))[0] != mark:
            with open(p, encoding="utf-8-sig") as f:
                _zones[p] = mark, pick(json.load(f))
        return _zones[p][1]
    except (OSError, ValueError, AttributeError):  # no file, or a broken one: the tools that need it say so
        return None


def zone_name(cid=None):
    """The time zone of a person's plan (default: whose data is open): data/settings/schedule.json, else the schedule in the profile."""
    try:
        p = _path() if cid in (None, ws.client()) else ws.path("data", "settings", "schedule.json", cid=cid)
        name = _zone_in(p, lambda d: d.get("timezone")) or _zone_in(ws.path("profile", "candidate.json", cid=cid),
                                                                    lambda d: (d.get("schedule") or {}).get("timezone"))
    except ws.WsError:
        name = None
    return name or P.SCHEDULE_DEFAULT["timezone"]


def today(cid=None):
    """Today on the clock of a person's plan: the day that the daily target counts. Default: the person whose data is open."""
    return now_local({"timezone": zone_name(cid)}).date()


def now_local(sch=None):
    """Now in the schedule's zone, without a schedule in that of the person whose data is open. Tests: APPLYJET_NOW (ISO, local time, or
    with its own offset) or APPLYJET_TODAY (that day at 12:00)."""
    z = tz(zone_name() if sch is None else sch.get("timezone"))
    env = os.environ.get("APPLYJET_NOW", "").strip()
    if env:
        t = db.moment(env) or dt.datetime.fromisoformat(env)
        return t.astimezone(z) if t.tzinfo else t.replace(tzinfo=z)
    day = os.environ.get("APPLYJET_TODAY", "").strip()
    if day:
        return dt.datetime.combine(dt.date.fromisoformat(day), dt.time(12)).replace(tzinfo=z)
    return dt.datetime.now(z)


def _hm(s):
    h, m = str(s).split(":")
    return int(h) * 60 + int(m)


def in_slot(now, slots):
    """-> (inside, slot or None). Slots are [start, end) in local time; end 24:00 = midnight; start > end wraps."""
    if not slots:
        return True, None
    m = now.hour * 60 + now.minute
    for sl in slots:
        a, b = _hm(sl.get("start", "00:00")), _hm(sl.get("end", "24:00"))
        if (a <= m < b) if a <= b else (m >= a or m < b):
            return True, sl
    return False, None


def next_slot(now, sch):
    """The next slot start on an allowed day, as 'ddd HH:MM', within 8 days."""
    days = sch.get("days") or DAYS
    slots = sorted(sch.get("slots") or [{"start": "00:00", "end": "24:00"}], key=lambda s: _hm(s["start"]))
    for add in range(0, 8):
        day = now + dt.timedelta(days=add)
        if DAYS[day.weekday()] not in days:
            continue
        for sl in slots:
            start = day.replace(hour=_hm(sl["start"]) // 60 % 24, minute=_hm(sl["start"]) % 60, second=0, microsecond=0)
            if start > now:
                return start.strftime("%a %Y-%m-%d %H:%M")
    return None


def _pause_end(v, z):
    if not v:
        return None
    try:
        t = dt.datetime.fromisoformat(str(v))
    except ValueError:
        return None
    if len(str(v)) == 10:  # a date: paused through the end of that day
        t = t + dt.timedelta(days=1)
    return t.astimezone(z) if t.tzinfo else t.replace(tzinfo=z)


# ---------------------------------------------------------------- counts --
def _applied_on(x):
    return x.get("date") if x.get("status") in APPLIED_STATUSES and x.get("date") else None


def run_started():
    p = _run_state_path()
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f).get("started")
    except (OSError, ValueError):
        return None


def start_run(now):
    p = _run_state_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"started": now.replace(microsecond=0).isoformat()}, f)
    return p


def counts(d, sch, now):
    today = now.date().isoformat()
    monday = (now.date() - dt.timedelta(days=now.weekday())).isoformat()
    started = run_started()
    t_start = None
    if started:
        try:
            t_start = dt.datetime.fromisoformat(started)
            t_start = t_start if t_start.tzinfo else t_start.replace(tzinfo=now.tzinfo)
        except ValueError:
            t_start = None
    if t_start and (now - t_start) > dt.timedelta(hours=12):
        t_start = None  # an old run marker does not count
    n_today = n_week = n_run = 0
    for x in d.values():
        day = _applied_on(x)
        if not day:
            continue
        n_today += day == today
        n_week += monday <= day <= today
        if t_start and x.get("applied_at"):
            at = db.moment(x["applied_at"])  # also a time that ends in Z, which Python 3.10 cannot read by itself
            n_run += bool(at) and (at if at.tzinfo else at.replace(tzinfo=now.tzinfo)) >= t_start
    return dict(applied_today=n_today, applied_this_week=n_week, applied_this_run=n_run,
                run_started=t_start.isoformat() if t_start else None)


def decide(d, sch=None, now=None):
    """Should a run go ahead now, and how many submissions it may make."""
    if sch is None:
        sch = effective()[0]
    now = now or now_local(sch)
    c = counts(d, sch, now)
    daily = int(sch.get("daily_target") or 0)
    weekly = int(sch.get("weekly_target") or 0)
    per_run = int(sch.get("max_per_run") or 0)
    left_today = max(0, daily - c["applied_today"]) if daily else None
    left_week = max(0, weekly - c["applied_this_week"]) if weekly else None
    left_run = max(0, per_run - c["applied_this_run"]) if per_run else None
    limits = [v for v in (left_today, left_week, left_run) if v is not None]
    run_limit = min(limits) if limits else None
    zone = sch.get("timezone") or "Europe/Dublin"
    r = dict(should_run_now=True, reason="inside a run slot", timezone=zone,
             local_time=now.strftime("%a %Y-%m-%d %H:%M %Z") + (f" (NOT the time of {zone}, see python tools/applyjet.py doctor)" if zone_lost(zone) else ""), mode=sch.get("mode") or "prepare",
             daily_target=daily or None, weekly_target=weekly or None, max_per_run=per_run or None,
             left_today=left_today, left_this_week=left_week, left_this_run=left_run, run_limit=run_limit,
             next_slot=None, **c)
    pe = _pause_end(sch.get("pause_until"), now.tzinfo)
    inside, _ = in_slot(now, sch.get("slots") or [])
    if not sch.get("enabled", True):
        r.update(should_run_now=False, reason="schedule disabled on the dashboard")
    elif pe and now < pe:
        r.update(should_run_now=False, reason=f"paused until {sch.get('pause_until')}")
    elif DAYS[now.weekday()] not in (sch.get("days") or DAYS):
        r.update(should_run_now=False, reason=f"{DAYS[now.weekday()]} is not a run day")
    elif not inside:
        r.update(should_run_now=False, reason="outside the run slots " +
                 ", ".join(f"{s.get('start')}-{s.get('end')}" for s in sch.get("slots") or []))
    elif left_today == 0:
        r.update(should_run_now=False, reason=f"daily target reached ({c['applied_today']}/{daily} today)")
    elif left_week == 0:
        r.update(should_run_now=False, reason=f"weekly target reached ({c['applied_this_week']}/{weekly} this week)")
    elif left_run == 0:
        r.update(should_run_now=False, reason=f"run limit reached ({c['applied_this_run']}/{per_run} this run)")
    if not r["should_run_now"]:
        r["next_slot"] = next_slot(now if not (pe and now < pe) else pe, sch)
    return r


# ---------------------------------------------------------- cloud runner --
def daily_hour(ctl):
    """The hour (UTC) of the daily full run as it is saved: 7 when it is not set. None = no daily run: it is -1 or not an hour of the day. The first
    time slot of the plan goes before it, see cloud_plan()."""
    h = (ctl or {}).get("daily_hour_utc")
    h = 7 if h is None else h
    h = int(h) if isinstance(h, (int, float)) and not isinstance(h, bool) and h == int(h) else None
    return h if h is not None and 0 <= h <= 23 else None


def plan_hour(sch, now):
    """The UTC hour of the first full hour in the first time slot of a plan, on the day of now in its zone, None without a slot. The page saves
    the same hour as daily_hour_utc (daily() in web/src/js/70_schedule.js), but only with the plan: after the clocks change that one is wrong."""
    slots = sorted((_hm(s.get("start") or "00:00"), _hm(s.get("end") or "24:00")) for s in sch.get("slots") or [])
    if not slots:
        return None
    first = next((h for a, b in slots for h in range(max(8, -(-a // 60)), 23) if h * 60 < b), slots[0][0] // 60 % 24)
    return now.replace(hour=first, minute=0, second=0, microsecond=0).astimezone(dt.timezone.utc).hour


RUN_HOURS = 3  # a run that said it began and never said it ended was stopped: after this time it does not count any more
OWN_MINUTES = 45  # a start in the same new folder is taken for the same run for so long: the next one by the clock comes after an hour


def own_starts(add=None):
    """The times that the starts by the clock in this folder got for running_since, the last ten. add: one more time."""
    p = os.path.join(os.path.dirname(control_path()), "cloud_start.json")
    try:
        with open(p, encoding="utf-8") as f:
            seen = json.load(f)
    except (OSError, ValueError):
        seen = []
    seen = seen if isinstance(seen, list) else []
    if add and add not in seen:
        seen = [*seen, add][-10:]
        _write(p, seen)
    return seen


def new_folder():
    """Was this folder cloned in the last RUN_HOURS? Each start in the cloud gets a fresh clone, so all start marks in it are its own. On a computer
    that stays, every start works in the same old folder. .git/description is written by the clone and by nothing else. A folder without its own .git
    (a copy, a worktree) counts as old."""
    for name in ("description", "HEAD"):
        try:
            return time.time() - os.path.getmtime(os.path.join(ROOT, ".git", name)) < RUN_HOURS * 3600
        except OSError:
            pass
    return False


def own_now(now, run=None):
    """The times that are this run itself. So a run that saves the lists a second time does not stop because "another run" is at work. run: the
    time that it names (--run). Without one a start in this folder counts for OWN_MINUTES, and only in a new folder: on a computer that stays, the
    next start comes to the same folder, 35 minutes after one that came late, and two runs would work at once."""
    if not new_folder():
        return [run] if run else []
    lately = lambda t: (at := db.moment(t)) and abs(now - (at if at.tzinfo else at.replace(tzinfo=dt.timezone.utc))) < dt.timedelta(minutes=OWN_MINUTES)  # noqa: E731
    return [t for t in own_starts() if lately(t)] + ([run] if run else [])


def cloud_plan(ctl, now=None, last_full=None, sch=None, own=()):
    """What the cloud task does at this start. It starts at each full hour from 8:00 to 22:00, the clock of the cloud task.

    0. Another run is still at work (running_since, at most RUN_HOURS ago): nothing. Run now waits for the next start. When it is this run
       itself (own: the times of own_now()): "go on".
    1. run_now wins over everything else: do its mode ("full" or "requests") now, then set run_now back to null.
    2. The daily full run: the first start at or after the first time slot of the plan (sch), once a day (in UTC, like the hour), not while
       paused. Only without a slot the hour is daily_hour_utc, which the dashboard saves with the plan: not set = 7.
       -1 (the plan is off) or a wrong value = NO daily run.
    3. Else the waiting requests, when it is time to look: check_every 1 = every hour, 2 = every even hour,
       0 = only together with the daily run, without one at the first start of the day. Paused = only what the candidate asks for.
    Paused: by the button (ctl) or until a day (pause_until of the plan).
    settings/schedule still decides whether job work is allowed at all (decide()); a full run on a day off does no job work.
    is_daily: it is the daily run of this day (also when Run now asked for a full run while that one was due). stopped: when the last run
    began that never said it ended."""
    ctl = ctl if isinstance(ctl, dict) else {}
    now = now or now_local()
    utc = now.astimezone(dt.timezone.utc)
    today = utc.date().isoformat()                         # far from Europe the local day changes while the UTC day goes on
    last = str(last_full or ctl.get("last_full_run") or "")[:10]
    sch, hour, ask = sch or {}, daily_hour(ctl), ctl.get("run_now")
    if hour is not None and sch:                          # also when nobody has saved an hour: outside its slots a run does no job work
        first = plan_hour(sch, now)
        hour = None if not sch.get("enabled", True) else hour if first is None else first
    until = _pause_end(sch.get("pause_until"), now.tzinfo)
    until = str(sch["pause_until"])[:10] if until and now < until else ""
    paused = ctl.get("paused") is True or bool(until)
    out = dict(do="requests", clear_run_now=False, daily=None if hour is None else f"{hour:02d}:00 UTC", paused=paused,
               notify=ctl.get("notify") != "off", last_full_run=last or None, is_daily=False, busy=False, stopped=None)
    began = db.moment(ctl.get("running_since"))
    if began:
        ago, at = utc - (began if began.tzinfo else began.replace(tzinfo=dt.timezone.utc)), began.strftime("%H:%M UTC")
        if ctl["running_since"] in own:
            out.update(do="go on", busy=True, reason=f"this run itself is at work since {at}")
            return out
        if dt.timedelta(minutes=-5) < ago < dt.timedelta(hours=RUN_HOURS):
            out.update(do="nothing", busy=True, reason=f"the run that began at {at} is still at work")
            return out
        out["stopped"] = began.strftime("%Y-%m-%d %H:%M UTC")
    due = hour is not None and utc.hour >= hour and last != today
    if ask:
        mode = ask.get("mode") if isinstance(ask, dict) else ask
        out.update(do="full" if mode == "full" else "requests", clear_run_now=True, is_daily=mode == "full" and due and not paused,
                   reason="the candidate pressed Run now")
        return out
    if due and not paused:
        out.update(do="full", is_daily=True, reason=f"the daily run is due ({hour:02d}:00 UTC, last one {last or 'never'})")
        return out
    every = ctl.get("check_every", 1)
    look = {2: now.hour % 2 == 0, 0: utc.hour == hour if hour is not None else str(ctl.get("last_check") or "")[:10] != today}.get(every, True)
    why = f"paused{' until ' + until if until else ''}: only what the candidate asks for" if paused else "no daily run is set" if hour is None else \
        "today's daily run is done" if last == today else f"the daily run is at {hour:02d}:00 UTC"
    out.update(reason=why) if look else out.update(do="nothing", reason=why + "; requests are read " + (
        "every second hour" if every == 2 else "once a day"))
    return out


def cloud_writes(plan, docs, utc):
    """What a start by the clock sends to the dashboard, as its database tool (db_write) takes it. docs: config.documents() of the
    collection settings; utc: the time now, 2026-12-28T08:00:12Z.
    before: at once when there is work, so that the next start does not begin the same again. idle: all that a start without work writes.
    Each write names the version that was read: when another start was faster, or the candidate changed a switch, the tool refuses both.
    Only single fields are written, never a whole document: the other switches of the candidate stay as they are."""
    def op(id, data):
        if id not in docs:
            return {"op": "set", "path": f"settings/{id}", "data": {k: v for k, v in data.items() if v is not None}}
        n = getattr(docs, "version", {}).get(id)
        return {"op": "update", "path": f"settings/{id}", **({"ifVersion": n} if n else {}), "data": data}
    if plan["busy"]:
        return {"before": [], "idle": []}
    asked = [op("cloud_control", {"run_now": None})] if plan["clear_run_now"] else []
    broken = {"running_since": None, "ok": False, "summary": f"The run that began on {plan['stopped']} was stopped before its end."} if plan["stopped"] else {}
    before = [op("cloud", {"last_check": utc, "running_since": utc, **({"last_full_run": utc[:10]} if plan["is_daily"] else {})}), *asked]
    return {"before": before if plan["do"] != "nothing" else [], "idle": [op("cloud", {"last_check": utc, **broken}), *asked]}


def mail_from(docs, now):
    """The day from which a start by the clock reads the mail: the day before the mail was read last (settings/cloud last_mail). So no reply
    is lost after days without a run. At least 3 days back, at most 30: also when nobody knows when it was read."""
    last, today = db.moment((docs.get("cloud") or {}).get("last_mail")), now.astimezone(dt.timezone.utc).date()
    back = (today - last.date()).days + 1 if last else 30
    return today - dt.timedelta(days=min(max(back, 3), 30))


def brief_lines(d=None):
    """The schedule in a few lines, for `python tools/config.py brief`."""
    sch, _ = effective()
    if d is None:
        import tracker
        d = tracker.load()
    r, days = decide(d, sch), sch.get("days") or DAYS
    slots = ", ".join(f"{x.get('start')}-{x.get('end')}" for x in sch.get("slots") or []) or "any time"
    L = [f"Mode {r['mode']}: " + ("submit after every gate has passed." if r["mode"] == "auto_submit" else "prepare everything, never submit."),
         ("Off." if not sch.get("enabled", True) else f"{'Every day' if len(days) == 7 else ', '.join(days)}, {slots} ({r['timezone']})."),
         f"Now ({r['local_time']}): " + ("RUN" if r["should_run_now"] else "DO NOT RUN") + f", {r['reason']}."
         + (f" Next: {r['next_slot']}." if r.get("next_slot") else ""),
         f"Goal {r['daily_target'] or '-'} a day, {r['weekly_target'] or '-'} a week, {r['max_per_run'] or '-'} per run. "
         f"Applied: {r['applied_today']} today, {r['applied_this_week']} this week.",
         f"{where_line(sch)}. Types: {', '.join(sch.get('job_families') or []) or 'any'}. Fit: {sch.get('min_fit') or 'any'}."]
    ctl = cloud_control()
    if ctl:
        c = cloud_plan(ctl, sch=sch, own=own_now(now_local(sch)))
        L.append(f"Cloud runner: daily run {c['daily'] or 'off'}{', PAUSED' if c['paused'] else ''}. A cloud start now does: {c['do']} ({c['reason']}).")
    return L


# --------------------------------------------------------------- filters --
def land_name(code):
    """Germany for DE, EMEA for EMEA, "" for nothing."""
    return (world.LANDS.get(code) or world.AREAS.get(code) or {}).get("n", "")


def where_line(sch):
    """The places and the way of a plan for people: Jobs in: Dublin, Berlin (Germany), Austria; remote only."""
    m = world.me(plan=sch)
    home, names = next(iter(world.place_of(m["home"])), {}).get("cc"), []
    for x in m["places"]:
        p = next(iter(world.place_of(x)), {})
        land = land_name(p.get("cc"))
        names.append(x if not p.get("city") else p["city"] if p["cc"] == home else f"{p['city']} ({land})")
    return f"Jobs in: {', '.join(names) or 'no place yet, and it is not noted where they live'}" + {
        "onsite": "; no remote jobs", "remote": "; remote only"}.get(m["way"], "")


WAYS = {"onsite": "On-site", "hybrid": "Hybrid", "remote": "Remote"}


def place_words(x):
    """(country, way of working) of an application for reports: ("Germany", "Hybrid"); "" = not stated."""
    way = x.get("way")
    if way not in WAYS:
        said = world.way_of_working({"title": str(x.get("role") or ""), "location": str(x.get("location") or ""), "text": ""})
        way = next((w for w in ("remote", "hybrid", "onsite") if w in said["ways"]), "") if said["said"] else ""
    return land_name(world.land_code(x.get("location"))), WAYS.get(way, "")


_SYN = {"sdr": "sales development", "bdr": "business development", "ae": "account executive", "am": "account manager",
        "csm": "customer success", "isr": "inside sales", "ppc": "paid search", "crm": "crm"}


def _words(s):
    return re.findall(r"[a-z0-9]+", (s or "").lower())


def location_ok(loc, locations, remote_ok=True):
    """Does a place fit an old list of places ("Dublin", "Remote (Ireland)", "Hybrid")? Only place and way of working, world.fits_place.
    An empty place is kept: nobody knows yet. An empty list means every place."""
    home = world.home_of()
    plan = world.settle({"locations": list(locations or ["Anywhere"]), "remote_ok": remote_ok}, home)
    return world.fits_place({"title": "", "location": loc or "", "text": ""}, {"home": home, **plan})["ok"]


def family_ok(role, families):
    """A role fits when it matches one family: 'SDR / BDR' has alternatives SDR and BDR; abbreviations expand."""
    if not families:
        return True
    text = " ".join(_words(role))
    text_exp = " " + text + " " + " ".join(_SYN.get(t, "") for t in text.split()) + " "
    for fam in families:
        for alt in re.split(r"[/,|]| or ", str(fam)):
            aw = [_SYN.get(t, t) for t in _words(alt)]
            if aw and all(f" {a} " in text_exp or a in text_exp.split() for a in aw):
                return True
    return False


def job_ok(x, sch, me=None):
    """(fits, why) for a tracker row: the rules of tools/world.py for this plan, then its job_families and min_fit. me: world.me(plan=sch),
    when the caller asks for many jobs. That a job fits does not mean that a program may send it: world.fits(...)["send"]."""
    r = world.fits(x, me or world.me(plan=sch))
    if not r["ok"]:
        return False, r["why"]
    if not family_ok(x.get("role"), sch.get("job_families") or []):
        return False, f"role '{x.get('role')}' not in the schedule job families"
    mf = sch.get("min_fit") or 0
    if mf and isinstance(x.get("fit"), (int, float)) and x["fit"] < mf:
        return False, f"fit {x['fit']} below min_fit {mf}"
    return True, ""


def copy_of(sch):
    return copy.deepcopy(sch)

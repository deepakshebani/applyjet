"""clients.py: the people we apply for. Add them, see how they are doing, stop, export and delete (docs/clients.md).

  python tools/clients.py list [--status active]           one line for each client
  python tools/clients.py show nora-byrne                  record, plan, numbers and what is open for one client
  python tools/clients.py add nora-byrne --name "Nora Byrne" --email nora@example.com --from-cv nora.docx
                          [--phone --city --start --end --plan --permission --consent-on 2026-12-01]
  python tools/clients.py check nora-byrne                 what is still missing before work can start; also makes the folder of a
                                                           client who was added in the dashboard, and takes over what was typed there
  python tools/clients.py resume nora-byrne                start, or go on after a pause; only when check finds nothing missing
  python tools/clients.py pause nora-byrne                 no new work until resume
  python tools/clients.py end nora-byrne                   the service is over: no new work, results are still tracked
  python tools/clients.py set nora-byrne phone="+353 20 915 0147" schedule.daily_target=3 schedule.days=mon,wed,fri
  python tools/clients.py set nora-byrne schedule.places="Berlin, Germany; Austria" schedule.way=remote     where to look (any, onsite, remote)
  python tools/clients.py import people.csv                many at once (.csv or .json; columns as in add, also schedule.daily_target ...)
  python tools/clients.py export nora-byrne [--out FILE]   everything about one person in one zip, when they ask for it
  python tools/clients.py delete nora-byrne --yes          removes all of it here and says where else there is more

Every command takes --json. A new client is paused until `check` is clean and somebody says `resume`.
Where things are: the record (name, dates, consent ...) is in the database (tools/db.py) with a copy in clients/<id>/client.json.
Target, days and hours are in the client's own schedule. Applications and schedule are in the client's folder, where the tools
work, and in the database, where the dashboard and other programs see them. sync() makes both the same; tools/batch.py calls it.
"""
import argparse, collections, contextlib, csv, datetime as dt, glob, hashlib, io, json, os, re, shutil, stat, sys, zipfile

ONLY = os.environ.get("APPLYJET_CLIENT") or "me"  # a program that works for one client may not touch another one. Read before the imports,
                                                  # which can change it (tools/config.py)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db  # noqa: E402
import db_sync  # noqa: E402
import profile as P  # noqa: E402  tools/profile.py
import run_schedule as RS  # noqa: E402
import world  # noqa: E402
import ws  # noqa: E402

ACTOR = "clients.py"
UNSURE = "to be confirmed"  # in a draft of the facts
RECORD = db.load_schema()["collections"]["clients"]["fields"]
OWN = [k for k in RECORD if k not in ("run", "stats", "status")]  # what a person may set by hand; status has its own commands
DATES = ("start", "end", "consent_on", "consent_submit_on")
APPS, SCHEDULE, CONFIG = "data/applications.json", "data/settings/schedule.json", "data/settings/config.json"
SENT = ("applied", "interview", "offer", "rejected")  # what counts as sent, here and in the dashboard
NEEDS = {"record": "their record", "person": "contact details of their own", "dates": "the dates of the service", "name": "their name", "email": "an email address", "phone": "a phone number", "consent": "their agreement",
         "folder": "their folder", "profile": "their profile", "facts": "their experience", "projects": "their projects", "jobs": "which jobs to look for",
         "schedule": "the plan (days and jobs a day)"}  # missing() in a few words, for the dashboard
AHEAD = {"shortlisted": 1, "tailored": 2, "closed": 3, "skipped": 3, "dropped": 3, "applied": 4, "interview": 5, "offer": 6, "rejected": 6}


# ------------------------------------------------------------------ reading --
@contextlib.contextmanager
def database(make=True):
    """The database. make=False: only look; None when there is no database yet."""
    if not make and not ws.db_path():
        yield None
        return
    with db.Store() as s:
        yield s


def _applications(cid):
    d = ws.read_json(ws.path(APPS, cid=cid), {})
    if not isinstance(d, dict) or not all(isinstance(x, dict) for x in d.values()):
        raise ws.WsError(f"{ws.path(APPS, cid=cid)} is not a list of applications by id. Nothing was changed.")
    return d


def rows(cid, s=None):
    """{id: application} from the folder and the database. Between two syncs they can differ: then the row that is further counts."""
    out = s.applications_file(cid) if s and s.client(cid) else {}
    for k, x in _applications(cid).items():
        if k not in out or AHEAD.get(x.get("status"), 0) >= AHEAD.get(out[k].get("status"), 0):
            out[k] = x
    return out


def _time(v):
    t = db.moment(v) or dt.datetime.min
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def _bare(doc):
    """A schedule without what says nothing: empty values and the time of the change."""
    return doc and {k: v for k, v in RS.normalise(doc).items() if v is not None and k != "updated"}


def _sum(doc):
    return hashlib.sha256(json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]


def _use_file(s, cid, col, id, mine, theirs, newer=True):
    """Which of two copies of a document is right: True for the one in the folder, False for the one in the database. The one that
    was changed since the last sync. When both were, the one in the database, where the dashboard's are; when nobody knows, the newer one."""
    if mine is None or theirs is None:
        return mine is not None
    last = (s.remote(cid, "file", col, id) or {}).get("digest")
    here, there = _sum(mine) != last, _sum(theirs) != last
    if here and there and last:
        return False
    return newer if here == there else here


def _schedules(cid, s):
    """(the client's own schedule in the folder, the one in the database, is the first one right)"""
    mine = ws.read_json(ws.path(SCHEDULE, cid=cid))
    theirs = s.get(cid, "settings", "schedule") if s and s.client(cid) else None
    newer = _time((mine or {}).get("updated")) >= _time((theirs or {}).get("updated"))
    return mine, theirs, _use_file(s, cid, "settings", "schedule", _bare(mine), _bare(theirs), newer)


def schedule(cid, s=None):
    """When and how much we work for them, None for a client without an own schedule. The owner's may also be in his profile."""
    mine, theirs, right = _schedules(cid, s)
    own = RS.normalise(mine if right else theirs)
    if not own and cid != ws.ME:
        return None
    home = world.home_of(cid)                              # each saved plan is read by itself, before it is laid over another one
    if cid == ws.ME:
        with ws.acting(ws.ME):
            return {**world.settle(P.schedule(), home), **world.settle(own, home)}
    return {**_plan(cid), **world.settle(own, home)}


def _plan(cid):
    """The plan before anybody has set one, in the time zone that the client's profile names."""
    return {**P.SCHEDULE_DEFAULT, "timezone": RS.zone_name(cid)}


def numbers(apps, own, cid=None):
    """The numbers of a client's record (stats), by the rules of `db.py stats`: today and week = sent, applied to rejected = jobs
    with that status now, waiting = jobs that a person has to finish."""
    now, have = RS.now_local(own or {"timezone": RS.zone_name(cid)}), collections.Counter(x.get("status") for x in apps.values())
    sent = RS.counts({k: x for k, x in apps.items() if x.get("status") in SENT}, own, now)
    return {"today": sent["applied_today"], "week": sent["applied_this_week"], **{k: have[k] for k in ("applied", "interview", "offer", "rejected")},
            "waiting": len(for_a_person(apps)), "target": (own or {}).get("daily_target"),
            "last": max((str(x["updated"]) for x in apps.values() if x.get("updated")), default=None), "at": db.now()}


def for_a_person(apps):
    """{id: application} that the tools gave back: a person has to finish them."""
    return {k: x for k, x in apps.items() if x.get("handoff") and x.get("status") in ("shortlisted", "tailored")}


def clock(iso, form="%H:%M", zone=None):
    """A time in the database as people read it: 10:42 on the clock of your own plan, or in another zone."""
    return db.moment(iso).astimezone(RS.tz(zone or RS.zone_name())).strftime(form)


def at_work(r, s=None):
    """{"worker", "until"} of who works for the client of this record now: from the claims in the database, or from the note in the
    record when it is a worker on another computer. None: the client is free."""
    held = next((x for x in s.leases() if x["client"] == r["id"]), None) if s else None
    run = r.get("run") or {}
    until = db.moment(run.get("until"))
    return held or ({"worker": run.get("by") or "somebody", "until": db.stamp(until)} if until and db.stamp(until) > db.now() else None)


def look(cid, r, s=None):
    """All we know about a client now, read only. A file that cannot be read is named in "broken": it never stops the others."""
    v = {"id": cid, "record": r, "apps": {}, "schedule": None, "broken": r.get("broken", "")}
    try:
        v["apps"], v["schedule"] = rows(cid, s), schedule(cid, s)
        v["numbers"] = numbers(v["apps"], v["schedule"], cid)
    except (ws.WsError, ValueError, TypeError, AttributeError) as e:
        v["broken"] = v["broken"] or f"a file of this client cannot be read ({e})"
        v["numbers"] = numbers({}, None, cid)
    return v


# ------------------------------------------------------------------ writing --
def enter(s, cid):
    """The client's record from the database. A client who has only a folder (copied from another computer) is entered first, but never
    one who was deleted from the database."""
    if not s.client(ws.check_id(cid)):
        r = ws.record(cid)
        if r.get("broken"):
            raise ws.WsError(f"{cid}: {r['broken']}")
        s.save_client(r, ACTOR)
    return s.client(cid)


def _same_person(cid, new, everybody=None):
    """(id, field) of another client who has this email address or phone number already, else (None, None). Made-up people do not count."""
    for k in ("email", "phone"):
        mine = db.contact_key(k, new.get(k))
        for other, r in (ws.records() if everybody is None else everybody).items() if mine else ():
            if other != cid and not ws.example(other) and db.contact_key(k, r.get(k)) == mine:
                return other, k
    return None, None


def _one_person(cid, new, everybody=None):
    other, k = _same_person(cid, new, everybody)
    if other:
        raise ws.WsError(f"{'The owner' if other == ws.ME else other} has the {'email address' if k == 'email' else 'phone number'} {new[k]} already. "
                         "One person is one client.")


def save(s, cid, **change):
    """Change the record in the database and in its copy in the client's folder. None clears a field."""
    before = enter(s, cid)
    _one_person(cid, {k: change[k] for k in ("email", "phone") if change.get(k) and change[k] != before.get(k)})
    doc, _ = s.save_client({"id": cid, **change}, ACTOR)
    if cid != ws.ME and os.path.isdir(ws.root(cid)):
        ws.save_json(ws.path("client.json", cid=cid), {k: v for k, v in doc.items() if k != "rev"})
        _contact(cid, before, doc)
    return doc


def _contact(cid, before, after):
    """A new email, phone or city also goes on the resumes, unless the profile already had a different one on purpose."""
    file = ws.path("profile", "candidate.json", cid=cid)
    c = ws.read_json(file, {})
    items = [x for x in c.get("contact") or [] if isinstance(x, dict) and x.get("field") in ("email", "phone", "city")]
    todo = [x for x in items if after.get(x["field"]) and before.get(x["field"]) != after[x["field"]]
            and (x.get("value") == before.get(x["field"]) or "<" in str(x.get("value")))]
    for x in todo:
        x["value"] = after[x["field"]]
    if todo:
        ws.save_json(file, c)


def _folder(r):
    """The folder of a client whom the dashboard or another program added. What is only asked on application forms is left out of the
    profile: it can be added any time (clients/demo-nora/profile has all of it)."""
    cid = r["id"]
    ws.create(cid, r["name"], **{k: r.get(k) for k in OWN if k != "name"})
    file = ws.path("profile", "candidate.json", cid=cid)
    c = ws.read_json(file)
    c["contact"] = [x for x in c["contact"] if "<" not in x["value"] or x["field"] in RECORD]
    ws.save_json(file, {k: v for k, v in c.items() if k in P.REQUIRED_KEYS or "<" not in json.dumps(v)})
    ws.save_json(ws.path("client.json", cid=cid), {k: v for k, v in r.items() if k != "rev"})


def sync(s, cid):
    """The folder and the database hold the same applications, schedule and settings afterwards, and no change of either side is
    lost (the rules for one application are in Store.save_applications_file). What was typed in the dashboard goes into the profile, and
    what is still missing into the record. A client from the dashboard gets the folder. Only for the worker who has the client.
    Returns {"created", "updated", "same", "conflicts": how many, "notes": what a person must look at}."""
    r = enter(s, cid)
    if not os.path.isdir(ws.root(cid)):
        gone = "the service is over" if r.get("status") == "ended" else ws.record(cid).get("broken")
        if gone:
            raise ws.WsError(f"There is no folder for {cid}: {gone}")
        _folder(r)
    import tracker
    with tracker.locked(ws.path(APPS, cid=cid)), s.batch():  # first the file, then the database: apply_form.py does it in this order too
        mine = _applications(cid)
        n = s.save_applications_file(cid, mine, ACTOR)
        both = {k: _kept(mine.get(k), x) for k, x in s.applications_file(cid).items()}
        # a status from the phone: the dashboard never writes stage, so it is worked out again here
        moved = [k for k, x in both.items() if x.get("stage") and x.get("status") != (mine.get(k) or {}).get("status")]
        if moved:
            for k in moved:
                both[k]["stage"] = tracker.stage_of(both[k], k)[0]
            s.save_applications_file(cid, both, ACTOR)
        if not db.same(both, mine):
            tracker.save(both, ws.path(APPS, cid=cid))  # when this fails, nothing is changed in the database either
        n["notes"] = [x for x in (note(s, cid),) if x]
    for part in (_sync_schedule, _sync_config, _from_dashboard, _sync_stats):
        try:
            with s.batch():
                n["notes"] += part(s, cid) or []
        except (db.DbError, ws.WsError) as e:  # a setting that is not allowed must not keep the results of the work out
            n["notes"].append(str(e))
    return n


def _kept(old, new):
    """A row of the file stays as it is when the database says the same ("" is no value there, and a time may be a day)."""
    def bare(x):
        return {k: v for k, v in x.items() if v not in (None, "") and k not in ("created", "updated")}
    if old and db.same(bare(old), bare(new)):
        return old
    return {**({"created": old["created"]} if old and old.get("created") else {}), **new}


def _beside(cid):
    """data/last_sync.json, beside the applications: what the dashboard had at the last exchange (db_sync.memory)."""
    return os.path.join(os.path.dirname(ws.path(APPS, cid=cid)), "last_sync.json")


def files(s, snap):
    """What the folders know, for a pull into a database that is new: {client: (their applications, what the dashboard had the last time)}.
    A client who is in the dashboard and has a folder here is entered first. A broken file stops nothing here: the sync names it."""
    out = {}
    for cid in (ws.ME, *ws.ids()):
        if s.client(cid) or f"clients/{cid}" in snap.docs:
            with contextlib.suppress(ws.WsError, db.DbError):
                _enter_last(s, cid, snap)
                enter(s, cid)
                out[cid] = _applications(cid), {}
                out[cid] = out[cid][0], ws.read_json(_beside(cid), {})
    return out


def _enter_last(s, cid, snap):
    """A client who has a folder here and a record in the dashboard, and whom this database does not know. The record that was changed last
    counts as a whole, not field by field: a consent that is missing in it was taken back, and a pause holds. Email and phone from the
    dashboard are left to the pull, which looks whether another client has them already."""
    data, at, _ = snap.docs.get(f"clients/{cid}") or ({}, None, None)
    if s.client(cid) or not data:
        return
    here, theirs = ws.record(cid), db_sync.theirs_of(s, "clients", cid, data)
    if here.get("broken") or db_sync.newer(here.get("updated"), at, data) == "theirs":
        db_sync.save(s, cid, "clients", cid, {k: v for k, v in theirs.items() if k not in ("email", "phone")}, "dashboard", db_sync.times(data, at))
    else:
        enter(s, cid)
        s._link(cid, "dashboard", "clients", cid, remote_id=f"clients/{cid}", base=db.dumps(theirs))


def note(s, cid):
    """Saves beside the applications what the dashboard had, for the next computer that has the files but not this database. Only when the
    file has all changes of the database (after a sync): else that computer would take the old values in the file for new ones. Returns a
    sentence for a person when another computer has seen the dashboard later than this one: its file stays."""
    mark = s._one("SELECT version FROM remote WHERE client_id=? AND conn='file' AND collection='applications' AND doc_id=''", (cid,))
    if not mark or not s._meta("pulled") or s._one("SELECT 1 FROM events WHERE client_id=? AND collection='applications' AND seq>? AND "
                                                   "action<>'conflict'", (cid, mark[0])):
        return None
    old, new = {}, {"about": "What the dashboard had at the last exchange, as short codes. Written by tools/clients.py, not by hand.",
                    "at": s._meta("pulled"), **db_sync.memory(s, cid)}
    with contextlib.suppress(ws.WsError):
        old = ws.read_json(_beside(cid), {})
    old = old if isinstance(old, dict) else {}
    if {**old, "at": 0} == {**new, "at": 0}:
        return None
    if new["at"] < str(old.get("at") or "") <= db.now() and db.moment(old["at"]):          # a time that is still to come is a wrong clock
        return (f"Another computer has read the dashboard later than this one: {ws.rel(_beside(cid))} stays as it is. Before you go on here, save the "
                "dashboard's lists, pull, and sync again.")
    ws.save_json(_beside(cid), new)
    return None


def _mark(s, cid, col, id, doc):
    if doc is not None and _sum(doc) != (s.remote(cid, "file", col, id) or {}).get("digest"):
        s.set_remote(cid, "file", col, id, "", _sum(doc))


def _both(s, cid, id, lost, kept, col="settings", folder=False):
    """The sentence for a person when both sides changed a setting since the last sync. The history keeps the one that was not taken."""
    lost, kept = lost or {}, kept or {}
    differ = {k: [lost.get(k), kept.get(k)] for k in {**lost, **kept} if lost.get(k) != kept.get(k)}
    with s.batch() as c:
        s._event(c, cid, ACTOR, "conflict", col, id, differ, differ)
    said = json.dumps({k: a for k, (a, _) in differ.items()}, ensure_ascii=False)
    return (f"The setting {id} of {cid} was changed in the folder and in the dashboard. {'The one in the folder is newer and' if folder else 'The one from the dashboard'} stays. "
            f"The other one was: {said[:300]}{' ... (all of it: python tools/db.py changes --client ' + cid + ')' if said[300:] else ''}")


def _sync_schedule(s, cid):
    a, b, right = _schedules(cid, s)
    sums, last = [_sum(_bare(x)) for x in (a, b) if x], (s.remote(cid, "file", "settings", "schedule") or {}).get("digest")
    notes = [_both(s, cid, "schedule", _bare(b if right else a), _bare(a if right else b), folder=right)] if len({*sums, last}) == 3 else []
    if right and _bare(a) != _bare(b):
        s.put(cid, "settings", {"id": "schedule", **dict.fromkeys(_bare(b) or ()), **_bare(a)}, ACTOR)
    elif b and _bare(a) != _bare(b):
        ws.save_json(ws.path(SCHEDULE, cid=cid), {**RS.normalise(b), "updated": b["updated"]})
    _mark(s, cid, "settings", "schedule", _bare(a if right else b))
    return notes


def _sync_config(s, cid):
    """The settings from the dashboard that are only for this client, each document for itself: what one side changed since the last sync
    goes to the other one. When both did, the dashboard's stays. The owner's, which are for all, have tools/config.py pull."""
    if cid == ws.ME:
        return []

    def plain(doc):
        return {k: v for k, v in doc.items() if k not in db.META}
    file, notes = ws.path(CONFIG, cid=cid), []
    here, there = ws.read_json(file), {d["id"]: plain(d) for d in s.list(cid, "config")}
    link = s.remote(cid, "file", "config", "all") or {}
    last = (link.get("base") or {}) if here is not None else {}  # without the file nothing is known here, and nothing was deleted
    both, marks = {}, {}
    for k in sorted({*(here or {}), *there, *last}):
        a, b = (here or {}).get(k) or None, there.get(k) or None
        marks[k] = last.get(k)
        if a != b and (b and _sum(b)) == marks[k]:  # changed in the folder only
            try:
                b = plain(s.put(cid, "config", {"id": k, **a}, ACTOR, replace=True)[0]) if a else s.remove(cid, "config", k, ACTOR) and None
            except db.DbError as e:  # not allowed for a client: it stays in the folder
                notes.append(str(e))
                both[k] = a
                continue
        elif a != b and (a and _sum(a)) != marks[k]:
            notes.append(_both(s, cid, k, a, b, "config"))
        both[k], marks[k] = b, b and _sum(b)
    both, marks = ({k: v for k, v in x.items() if v} for x in (both, marks))
    if both != (here or {}):
        ws.save_json(file, both)
    if marks != (link.get("base") or {}):
        s.set_remote(cid, "file", "config", "all", "", _sum(marks), marks)
    return notes


def typed(cid):
    """What was typed about the client in the dashboard (Customize, Profile): the copy in the folder."""
    return (ws.read_json(ws.path(CONFIG, cid=cid)) or {}).get("profile") or {}


def _facts(profile):
    text = str(profile.get("facts") or "").strip()
    return text if len(text) > 40 else ""  # the dashboard too takes them as given from here on


def untouched(facts):
    """Nobody has written in this facts.md yet: it says only what profile.template says."""
    with open(os.path.join(ws.CODE, "profile.template", "facts.md"), encoding="utf-8") as f:
        usual = {x.strip() for x in f}
    return all(x.strip() in usual or x.startswith("# ") for x in facts.splitlines())


def _from_dashboard(s, cid):
    """What was typed about the client in the dashboard goes where the tools read it, as long as nobody has written something else there:
    contact details into the record and the profile, jobs and places of the plan into the search, the experience into facts.md."""
    if cid == ws.ME:
        return []
    r, said, plan = s.client(cid), typed(cid), schedule(cid, s) or {}
    line = {x.get("field"): str(x.get("value") or "").strip() for x in said.get("contact") or [] if isinstance(x, dict)}
    new = {k: line[k] for k in ("email", "phone", "city") if line.get(k) and not r.get(k)}
    r = save(s, cid, **new) if new else r
    file = ws.path("profile", "candidate.json", cid=cid)
    old = ws.read_json(file)
    if isinstance(old, dict) and all(isinstance(x, dict) for x in old.get("contact") or []):
        c = json.loads(json.dumps(old))
        for x in c.get("contact") or []:
            if "<" in str(x.get("value")):
                x["value"] = r.get(x.get("field")) or line.get(x.get("field")) or x["value"]
        have = [x.get("field") for x in c.get("contact") or []]
        c["contact"] = [*(c.get("contact") or []), *({"field": k, "value": v} for k, v in line.items() if k and v and k not in have)]
        # the first place here is also where they live when nothing else says it, so never one abroad
        near = [x for x in plan.get("locations") or [] if x != "Places abroad"]
        for part, k, values in (("targets", "roles", plan.get("job_families")), ("locations", "accept", near)):
            if values and isinstance(c.setdefault(part, {}), dict) and all("<" in str(x) for x in c[part].get(k) or []):
                c[part][k] = values
        c = {k: v for k, v in c.items() if v or k in old}
        if c != old:
            ws.save_json(file, c)
    if _facts(said):
        old, link = _read(cid, "facts.md"), s.remote(cid, "file", "files", "facts.md") or {}
        new = (f"# Candidate facts: {r['name']}\n\nThe only source of facts for resumes, letters and forms. They were typed in the dashboard (Customize, "
               f"Profile). Change them there, or here: then this file is no longer replaced.\n\n{_facts(said)}\n")
        if untouched(old) or _sum(old) == link.get("digest"):
            if old != new:
                with open(ws.path("profile", "facts.md", cid=cid), "w", encoding="utf-8", newline="\n") as f:
                    f.write(new)
            _mark(s, cid, "files", "facts.md", new)
        elif _sum(new) != link.get("digest"):  # typed since the last time, and somebody has written in facts.md too
            asked = link.get("base") or {}
            if not _not_there(cid, said) or asked.get("typed") == _sum(new) and asked.get("file") != _sum(old):
                s.set_remote(cid, "file", "files", "facts.md", "", _sum(new))  # a person has been at facts.md since they were told
            elif asked.get("typed") != _sum(new):
                s.set_remote(cid, "file", "files", "facts.md", "", link.get("digest"), {"typed": _sum(new), "file": _sum(old)})
                return [_take_over(cid, said)]
    return []


def _not_there(cid, said):
    """The lines of the experience typed in the dashboard that are not in facts.md."""
    have = {" ".join(x.split()) for x in _read(cid, "facts.md").splitlines()}
    return [x.strip() for x in _facts(said).splitlines() if x.strip() and " ".join(x.split()) not in have]


def _take_over(cid, said):
    text = " / ".join(_not_there(cid, said))
    return (f"The experience of {cid} was changed in the dashboard, and facts.md was changed by hand. facts.md stays. Take over there by hand what is "
            f"right: {text[:400]}{' ...' if text[400:] else ''}")


def facts_to_take_over(s, cid):
    """The same sentence as long as nobody has changed facts.md since it was said."""
    asked = (s.remote(cid, "file", "files", "facts.md") or {}).get("base") if s and s.client(cid) else None
    return [_take_over(cid, typed(cid))] if asked and asked.get("file") == _sum(_read(cid, "facts.md")) and _not_there(cid, typed(cid)) else []


def stats(s, cid):
    """What the dashboard shows of a client without reading all their jobs: the numbers, and what is missing before work can start."""
    own, r = schedule(cid, s), s.client(cid)
    people = {ws.ME: ws.record(ws.ME), **{x: s.client(x) for x in (s.holder(k, r.get(k), cid) for k in ("email", "phone")) if x and x != ws.ME}}
    return {**{k: v for k, v in numbers(rows(cid, s), own, cid).items() if v is not None}, **lacks(cid, r, own, people)}


def _sync_stats(s, cid):
    """The numbers in the record and, in a few words, what is missing before work can start: the dashboard shows both."""
    r, new = s.client(cid), stats(s, cid)
    if {**new, "at": None} != {**(r.get("stats") or {}), "at": None}:
        save(s, cid, stats=new)


def set_schedule(s, cid, change):
    """Change fields of the client's schedule in the database and in the folder. Refuses values that make no sense."""
    unknown = [k for k in change if k not in P.SCHEDULE_DEFAULT or k == "updated"]
    if unknown:
        raise ws.WsError(f"There is no schedule.{unknown[0]}. There are: {', '.join(k for k in P.SCHEDULE_DEFAULT if k != 'updated')}.")
    have = schedule(cid, s) or _plan(cid)
    if "places" in change or "way" in change:              # the old fields go with them, for older pages and tools
        home = world.home_of(cid)
        have, change = world.settle(have, home), {**change, **world.old_with({**world.settle(have, home), **change}, home)}
    new = RS.normalise({**have, **change})
    if len(new["days"] or []) != len(change.get("days") or new["days"] or [None]):
        raise ws.WsError("The schedule was not changed: write the days like mon,tue,wed.")
    wrong = [f"{k} is empty" for k in ("days", "daily_target") if not new.get(k)] + P.schedule_problems(new)
    if wrong:
        raise ws.WsError(f"The schedule was not changed: {'; '.join(wrong)}.")
    s.put(cid, "settings", {"id": "schedule", **{k: v for k, v in new.items() if k != "updated"}}, ACTOR)
    doc = s.get(cid, "settings", "schedule")
    ws.save_json(ws.path(SCHEDULE, cid=cid), {**new, "updated": doc["updated"]})
    _mark(s, cid, "settings", "schedule", _bare(doc))


# ------------------------------------------------------------------ is all there --


def lacks(cid, r, own, people=None):
    """{"missing": [what is missing before work can start, a few plain words each]} for the record; nothing for the owner and when the
    service is over."""
    return {} if cid == ws.ME or r.get("status") == "ended" else {"missing": list(dict.fromkeys(NEEDS[what] for what, _ in missing(cid, r, own, people=people)))}


def _to_fill_in(cid):
    """[(what, sentence)]: places of the template that are still empty, for each file of the profile."""
    out = []
    for what, f in (("profile", "candidate.json"), ("facts", "facts.md"), ("projects", "projects_certs.md")):
        text = _read(cid, f)
        left = P.placeholders(f, text)
        if left:
            n = sum(text.count(x) for x in left)
            line, first = next((i, min((x for x in left if x in row), key=row.index)) for i, row in enumerate(text.splitlines(), 1) if any(x in row for x in left))
            out.append((what, f"{f} has {db.count(n, 'place')} to fill in, the first in line {line}: {first}. Lines you do not need can be deleted."))
    return out


def missing(cid, r, own, everybody=None, people=None):
    """[(what, sentence)] that must be put right before work can start: the one list for check, the plan and the dashboard (lacks). With
    everybody's records also other people's details are looked for in the facts (slower). people: the same records, when the caller has
    them already and does not want that."""
    out, day, fix = [], ws.today(cid), f"python tools/clients.py set {cid}"
    if r.get("broken"):
        return [("record", r["broken"])]
    wrong = [k for k in DATES if r.get(k) and not _day(r[k])]
    out += [("dates", f"{k} is not a day such as 2026-12-31: {r[k]}") for k in wrong]
    if not str(r.get("name") or "").strip() or "@" in r["name"]:       # somebody from another system who has not filled in their profile there
        out.append(("name", f"There is no name on the record yet: {fix} \"name=First Last\""))
    out += [(k, f"There is no {k} on the record: {fix} {k}=...") for k in ("email", "phone") if not r.get(k)]
    other, k = _same_person(cid, r, people if everybody is None else everybody) if not ws.example(cid) else (None, None)
    if other:
        out.append(("person", f"{'The owner' if other == ws.ME else other} has the same {'email address' if k == 'email' else 'phone number'}: {r[k]}. One "
                              f"person is one client. Correct the wrong one: {fix} {k}=..."))
    if not r.get("consent_on"):
        out.append(("consent", f"It is not noted when they agreed that we keep their details and apply for them. When they have: {fix} consent_on={day}"))
    elif "consent_on" not in wrong and r["consent_on"] > day:
        out.append(("consent", f"The day they agreed is still to come: {r['consent_on']}."))
    if r.get("end") and not wrong:
        if r["end"] < day:
            out.append(("dates", f"The service ended on {r['end']}. For more service: {fix} end=..."))
        if (r.get("start") or "") > r["end"]:
            out.append(("dates", f"The service starts on {r['start']}, after its end on {r['end']}."))
    if not os.path.isdir(ws.root(cid)):
        return out + [("folder", f"There is no folder for their papers yet. This makes it: python tools/clients.py check {cid}")]
    with ws.acting(cid):
        out += [("facts" if "facts.md" in p else "projects" if "projects_certs.md" in p else "profile", p) for p in P.check() if "placeholder" not in p]
    out += _to_fill_in(cid)
    with contextlib.suppress(ValueError, AttributeError):  # a broken candidate.json is in the list already
        c = json.loads(_read(cid, "candidate.json") or "{}")
        out += [("profile", x) for x in _not_the_record(cid, r, c)]
        aims = c.get("targets") or {}
        if not (aims.get("roles") or aims.get("search_keywords") or (own or {}).get("job_families")):
            out.append(("jobs", f"It is not noted which jobs to look for: {fix} \"schedule.job_families=Marketing Executive,Content Writer\""))
    text = _read(cid, "facts.md")
    unsure = len(re.findall(UNSURE, text, re.I))
    if unsure:
        out.append(("facts", f"facts.md says '{UNSURE}' in {unsure} place{'s' * (unsure > 1)}. Go through them with {r['name']}, "
                             "correct them and take the words out."))
    for who, kind, written in _of_others(cid, everybody) if everybody else []:
        if kind != "name":
            out.append(("facts", f"The {kind} of {who} is in their profile: {written}"))
    if not own:
        out.append(("schedule", f"There is no schedule: {fix} schedule.daily_target=3 schedule.days=mon,tue,wed,thu,fri schedule.slots=09:00-18:00 "
                                f"schedule.places=\"{world.home_of(cid) or '<town, country>'}\""))
    else:
        out += [("schedule", f"The schedule is wrong: {p}") for p in P.schedule_problems(own)]
        if not own.get("daily_target") or not own.get("days") or not own.get("enabled", True):
            out.append(("schedule", "The schedule is switched off or has no days or no daily target."))
        if own.get("mode") == "auto_submit" and not r.get("consent_submit_on"):
            out.append(("schedule", f"Sending without asking (auto_submit) needs the day they agreed to it: {fix} consent_submit_on={day}, "
                                    "or schedule.mode=prepare"))
    return out


def _not_the_record(cid, r, c):
    """Name, email and phone of the profile (candidate.json) that are not those of the record. Forms are filled from the profile, and
    tools/apply_form.py sends nothing when the record says something else."""
    line, out = {x.get("field"): str(x.get("value") or "") for x in c.get("contact") or [] if isinstance(x, dict)}, []
    for k in ("email", "phone"):
        if line.get(k) and "<" not in line[k] and r.get(k) and db.contact_key(k, line[k]) != db.contact_key(k, r[k]):
            out.append(f"The {k} in candidate.json ({line[k]}) is not the one on the record ({r[k]}). Correct the wrong one; the record: "
                       f"python tools/clients.py set {cid} {k}=...")
    a, b = (set(ws.plain(x).split()) for x in (c.get("name"), r.get("name")))
    if a and b and "<" not in str(c["name"]) and not (a <= b or b <= a):
        out.append(f"The name in candidate.json ({c['name']}) is not the one on the record ({r['name']}). Correct the wrong one; the record: "
                   f"python tools/clients.py set {cid} name=...")
    return out


def good_to_know(cid, r, own, everybody):
    """Sentences that do not stop the work, but a person should see them."""
    day, out = ws.today(cid), []
    if not r.get("start") or not r.get("end"):
        out.append("The service has no first or last day, so it never stops by itself (start, end).")
    if (r.get("start") or "") > day:
        out.append(f"Work starts on {r['start']}.")
    if not r.get("plan"):
        out.append("The service they bought is not noted (plan).")
    with contextlib.suppress(ws.WsError, ValueError, OSError):  # a broken file is in the other list already
        m = world.me(cid)
        if not m["rights"]:
            out.append("Where they may work is not noted (Customize, Profile, or \"rights\" in candidate.json): questions about the right to work are left "
                       "to a person, and nothing is sent without asking." + (f" Their record says: {r['permission']}" if r.get("permission") else ""))
        if not m["home"] and not m["places"]:
            out.append("It is not noted where they live and where to look for jobs (city, schedule.places=\"Cork, Ireland\"), so no job fits.")
    cap = ws.limit("daily_cap")
    if own and int(own.get("daily_target") or 0) > cap:
        out.append(f"The daily target is {own['daily_target']}, but at most {cap} a day are sent for one client.")
    if os.path.isdir(ws.root(cid)):
        import guard
        facts = _read(cid, "facts.md")
        if facts and not guard._employers(guard._Text(facts)):
            out.append("Their facts name no employer in a form the checks can read. For each job: a line ### Title | Company, City | Jan 2024 - Present")
        if not re.search(r"^\|", _read(cid, "projects_certs.md"), re.M):
            out.append("No certifications or projects are noted (projects_certs.md). That is fine when there are none.")
        if not glob.glob(os.path.join(glob.escape(ws.path("profile", cid=cid)), "base_cv.*")):
            out.append(f"Their own CV is not here. To keep it: {ws.path('profile', 'base_cv.docx', cid=cid)} (or .pdf, .txt)")
        out += [f"The name of {who} is in their facts: {written}. Is that right?" for who, kind, written in _of_others(cid, everybody) if kind == "name"]
    return out


def _read(cid, name):
    try:
        with open(ws.path("profile", name, cid=cid), encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except FileNotFoundError:
        return ""


def _of_others(cid, everybody):
    import guard
    text = "\n".join(_read(cid, f) for f in ("facts.md", "projects_certs.md", "candidate.json"))
    return [("the owner" if who == ws.ME else who, guard.WHAT[kind], written) for who, kind, written in guard.strangers(text, cid, everybody, own_papers=False)]


def _day(v):
    try:
        return re.fullmatch(r"\d{4}-\d\d-\d\d", str(v)) and dt.date.fromisoformat(v)
    except ValueError:
        return None


def waiting_for(v, people=None):
    """What a client is waiting for, in a few words for the list. people: ws.records(), when the caller has them already."""
    r, n = v["record"], v["numbers"]["waiting"]
    if ws.example(v["id"]):
        return "nothing, a made-up example"
    if v["broken"]:
        return v["broken"]
    if r.get("status") == "paused":
        need = list(dict.fromkeys(what for what, _ in missing(v["id"], r, v["schedule"], people=people)))
        return "you: " + (", ".join(need[:3]) + (f" and {len(need) - 3} more" if need[3:] else "") if need else "resume")
    why = ws.why_not(r) if r.get("status") == "active" else ""
    return "; ".join(filter(None, (why, f"you: {n} job{'s' * (n > 1)}" if n else "")))


# ------------------------------------------------------------------ commands --
# Each returns (data for --json, text, did it work).
def table(heads, lines):
    lines = [[str(x if x is not None else "-") for x in line] for line in [heads, *lines]]
    wide = [max(len(line[i]) for line in lines) for i in range(len(heads))]
    return "\n".join("  ".join(x.ljust(w) for x, w in zip(line, wide)).rstrip() for line in lines)


def cmd_list(a):
    with database(make=False) as s:
        people = ws.records()
        seen = [look(cid, r, s) for cid, r in people.items() if a.status in (None, r.get("status"))]
    seen.sort(key=lambda v: (v["id"] != ws.ME, ws.example(v["id"]), ("active", "paused", "ended").index(v["record"].get("status") or "paused"),
                             ws.plain(v["record"].get("name")), v["id"]))
    out = [{"id": v["id"], "name": v["record"].get("name"), "status": v["record"].get("status"), **v["numbers"], "waiting_for": waiting_for(v, people)} for v in seen]
    text = table(["client", "name", "status", "today", "week", "interviews", "waiting for", "last activity"],
                 [[x["id"], x["name"], x["status"], f"{x['today']}/{x['target'] or '-'}", x["week"], x["interview"], x["waiting_for"] or "-", (x["last"] or "-")[:10]]
                  for x in out])
    return {"clients": out}, text if out else "No clients with that status.", True


def _plan_line(own):
    if not own:
        return "none yet"
    hours = ", ".join(f"{x['start']}-{x['end']}" for x in own.get("slots") or []) or "all day"
    return (f"{own.get('daily_target')} a day, {own.get('weekly_target') or 'any number'} a week, {' '.join(own.get('days') or [])} {hours}, "
            + ("sends without asking" if own.get("mode") == "auto_submit" else "a person presses Submit")
            + (f", paused until {own['pause_until']}" if own.get("pause_until") else "") + ("" if own.get("enabled", True) else ", SWITCHED OFF"))


def _where(cid, own):
    with ws.acting(cid):
        return RS.where_line(own)


def cmd_show(a):
    everybody = ws.records()
    r = ws.record(a.id)
    with database(make=False) as s:
        v = look(a.id, r, s)
        held = at_work(r, s)
    n, todo = v["numbers"], for_a_person(v["apps"])
    need = [] if a.id == ws.ME else missing(a.id, r, v["schedule"], everybody)
    data = {"client": {k: x for k, x in r.items() if k != "rev"}, "schedule": v["schedule"], "numbers": n, "folder": ws.root(a.id),
            "for_a_person": [{"id": k, "company": x.get("company"), "role": x.get("role"), "why": x["handoff"]} for k, x in todo.items()],
            "missing": [{"what": w, "text": t} for w, t in need], "at_work": held}
    lines = [f"{r.get('name')} ({a.id}), {r.get('status')}" + (f": {r['plan']}" if r.get("plan") else ""),
             "  ".join(str(r[k]) for k in ("email", "phone", "city") if r.get(k)) or "no contact details"]
    if a.id != ws.ME:
        lines += [f"Service   {r.get('start') or '?'} to {r.get('end') or 'no end'}; agreed on {r.get('consent_on') or 'NOT YET'}; "
                  f"sending without asking: {'agreed on ' + r['consent_submit_on'] if r.get('consent_submit_on') else 'not agreed'}"]
    lines += [f"Schedule  {_plan_line(v['schedule'])}", *([f"Where     {_where(a.id, v['schedule'])}"] if v["schedule"] else []),
              f"Numbers   {n['today']}/{n['target'] or '-'} today, {n['week']} this week; now {n['applied']} applied, {n['interview']} in interviews, "
              f"{n['offer']} offers, {n['rejected']} rejected", f"Folder    {ws.root(a.id)}"]
    if held:
        lines.append(f"Worker    {held['worker']} until {clock(held['until'])}")
    lines += [f"For you   {x.get('company')}, {x.get('role')}: {x['handoff']}" for x in todo.values()]
    lines += [f"Missing   {w}: {t}" for w, t in need]
    return data, "\n".join(lines + ([f"PROBLEM   {v['broken']}"] if v["broken"] else [])), True


def cmd_check(a):
    r, notes = ws.record(a.id), []
    if a.id == ws.ME:
        raise ws.WsError("The owner is checked by: python tools/applyjet.py doctor")
    with database(make=False) as s:
        if s and s.client(a.id) and not r.get("broken") and not at_work(r, s):
            notes = sync(s, a.id)["notes"]  # what was typed in the dashboard counts too
        own, everybody = schedule(a.id, s), ws.records()
        notes = list(dict.fromkeys(notes + facts_to_take_over(s, a.id)))
    r = everybody[a.id]
    need, know = missing(a.id, r, own, everybody), notes + good_to_know(a.id, r, own, everybody)
    data = {"client": a.id, "missing": [{"what": w, "text": t} for w, t in need], "good_to_know": know}
    state = "Nothing is missing." + (f" Start: python tools/clients.py resume {a.id}" if r.get("status") != "active" else "")
    text = "\n".join([f"CHECK {r.get('name')} ({a.id}): " + (f"{len(need)} to do" if need else "ready. " + state)]
                     + [f"  [ ] {w}: {t}" for w, t in need] + [f"  (i) {t}" for t in know])
    return data, text, not need


def _cv(file):
    """(lines, email, phone, LinkedIn) of a CV. Contact details only when there is exactly one at the top: a CV can also name referees."""
    if not os.path.isfile(file):
        raise ws.WsError(f"There is no file {file}.")
    kind = os.path.splitext(file)[1].lower()
    if kind == ".pdf":
        return [], None, None, None
    if kind not in (".docx", ".txt", ".md"):
        raise ws.WsError("The CV must be a .docx, .pdf, .txt or .md file.")
    import guard
    try:
        paper = guard.Paper(file)
    except (OSError, zipfile.BadZipFile, guard.ET.ParseError) as e:
        raise ws.WsError(f"{file} cannot be read ({e}).")

    def one(pattern):
        found = list(dict.fromkeys(x.strip() for x in re.findall(pattern, paper.top)))
        return found[0] if len(found) == 1 else None
    return (paper.lines, one(r"[\w.+-]+@[\w-]+\.[\w.-]*\w"), one(r"(?<![\w/])\+?\(?\d[\d ()/-]{6,}\d(?!\w)"), one(r"(?i)\b(?:\w+\.)?linkedin\.com/in/[\w%-]+"))


def add(s, cid, name=None, cv=None, everybody=None, **fields):
    """A new client: record and folder, paused. A client who came into the database from the dashboard or another program gets the folder.
    everybody: ws.records(), when the caller has them already."""
    ws.check_id(cid)
    there, fields = s.client(cid), {k: v for k, v in fields.items() if v not in (None, "")}
    if os.path.lexists(ws.root(cid)) or cid == ws.ME:
        raise ws.WsError(f"There is a client '{cid}' already: python tools/clients.py show {cid}")
    lines, email, phone, linkedin = _cv(cv) if cv else ([], None, None, None)
    known = {k: v for k, v in {"email": email, "phone": phone, **(there or {}), **fields}.items() if k in OWN}
    if name or not there:
        known["name"] = " ".join(str(name or "").split())
    if not known["name"]:
        raise ws.WsError('The name is missing. Add --name "First Last".')
    _one_person(cid, known, everybody)
    with s.batch():
        doc, _ = s.save_client({"id": cid, **({} if there else {"status": "paused"}), **known}, ACTOR)
        if there:
            _folder(doc)
        else:
            ws.create(cid, doc["name"], **{k: doc.get(k) for k in OWN if k != "name"})
        try:
            ws.save_json(ws.path("client.json", cid=cid), {k: v for k, v in doc.items() if k != "rev"})
            if cv:
                _take_cv(cid, cv, lines, linkedin)
            sync(s, cid)  # what the database already has for them
        except BaseException:
            shutil.rmtree(ws.root(cid), ignore_errors=True)
            raise
    return doc


def _take_cv(cid, cv, lines, linkedin):
    kind = os.path.splitext(cv)[1].lower()
    shutil.copyfile(cv, ws.path("profile", f"base_cv{kind}", cid=cid))
    if lines:
        with open(ws.path("profile", "facts.md", cid=cid), "a", encoding="utf-8", newline="\n") as f:
            f.write(f"\n## From their own CV ({UNSURE})\n\nCopied from base_cv{kind}, not checked by anybody. Move what is true into the parts above, "
                    "ask about the rest, then delete this part.\n\n" + "".join(f"> {x}\n" for x in lines))
    file = ws.path("profile", "candidate.json", cid=cid)
    c = ws.read_json(file)
    for x in c["contact"]:
        if x["field"] == "linkedin" and linkedin:
            x["value"] = linkedin
    ws.save_json(file, c)


def cmd_add(a):
    with database() as s:
        doc = add(s, a.id, a.name, a.from_cv, **{k: getattr(a, k) for k in OWN if hasattr(a, k) and k != "name"})
    return ({"client": doc, "folder": ws.root(a.id)},
            f"{doc['name']} is added as {a.id}, {doc['status']}.\nFolder: {ws.root(a.id)}\n"
            f"Fill in profile/, then see what is missing: python tools/clients.py check {a.id}", True)


def _slots(text):
    parts = [re.fullmatch(r"\s*(\d\d?:\d\d)\s*-\s*(\d\d?:\d\d)\s*", x) for x in re.split(r"[,;]", text) if x.strip()]
    if not all(parts):
        raise ws.WsError("Write the hours like 09:00-17:00, or 09:00-12:00,14:00-18:00.")
    return [{"start": m[1].zfill(5), "end": m[2].zfill(5)} for m in parts]


def _schedule_value(key, text):
    """A value of the schedule from the command line or from a table. Empty: the usual value."""
    if not isinstance(text, str):
        return text
    if not text.strip():
        return P.SCHEDULE_DEFAULT.get(key)
    if key == "slots":
        return _slots(text)
    if key in ("places", "remote_from"):                   # a label has a comma in it: Berlin, Germany; Austria
        return [got[0]["label"] if len(got) == 1 and not got[0]["maybe"] and (got[0]["cc"] or got[0]["area"]) else x.strip()
                for x in text.split(";") if x.strip() for got in [world.place_of(x)]]
    if key == "languages":
        return [world.language(x) or x.strip() for x in re.split(r"[,;]", text) if x.strip()]
    if key == "min_pay":
        try:
            return world.pay_text(text)
        except ValueError as e:
            raise ws.WsError(f"The schedule was not changed: {e}.") from None
    if isinstance(P.SCHEDULE_DEFAULT.get(key), list):
        return [x.strip() for x in re.split(r"[,;]", text) if x.strip()]
    return text.strip()


def cmd_set(a):
    record, plan = {}, {}
    for pair in a.pairs:
        key, eq, value = pair.partition("=")
        if not eq:
            raise ws.WsError(f"Write field=value, not '{pair}'.")
        if key.startswith("schedule."):
            plan[key[9:]] = _schedule_value(key[9:], value)
        elif key in OWN:
            try:
                record[key] = json.loads(value) if value and RECORD[key]["type"] == "map" else value or None
            except ValueError:
                raise ws.WsError(f'{key} is written like {{"hubspot": {{"id": "123"}}}}.') from None
        else:
            raise ws.WsError(f"'{key}' cannot be set. " + ("Use pause, resume or end." if key == "status" else f"There are: {', '.join(OWN)}, schedule.<field>."))
    r = ws.record(a.id)
    with database() as s, s.batch():
        said = _taken_back(s, a.id, record, plan)
        save(s, a.id, **record)
        if plan:
            set_schedule(s, a.id, plan)
        _sync_stats(s, a.id)
        doc, own = s.client(a.id), schedule(a.id, s)
    least = plan.get("min_pay")                             # shown as it was read: "45.000 EUR" is 45,000
    shown = [*record, *(f"schedule.{k}" + (f" = {least['amount']:,} {least['currency']} a {least['period']}" if k == "min_pay" and least else "") for k in plan)]
    return {"client": doc, "schedule": own, "notes": said}, "\n".join([f"Saved for {doc['name']}: {', '.join(shown)}.", *said]), True


def _taken_back(s, cid, record, plan):
    """A consent that is cleared works at once: the changes that belong to it are added to record and plan. Returns the sentences about it."""
    r, own, said = enter(s, cid), schedule(cid, s) or {}, []
    if cid == ws.ME or not any(k in record and not record[k] for k in ("consent_on", "consent_submit_on")):
        return said
    if own.get("mode") == "auto_submit":
        plan["mode"] = "prepare"
        said.append("Nothing is sent without asking any more (schedule.mode=prepare).")
    if "consent_on" in record and not record["consent_on"]:
        record["consent_submit_on"] = None
        if r.get("status") == "active":
            record["status"] = "paused"
        held = at_work(r, s)
        said.append(f"There is no new work for {r['name']} until they agree again. To delete their data: python tools/clients.py delete {cid} --yes"
                    + (f"\n{held['worker']} is at work for them until {clock(held['until'])}: stop it, its next step is refused." if held else ""))
    return said


def _status(cid, status):
    with database() as s:
        r = enter(s, cid)
        change = {"status": status}
        if status == "ended" and (not r.get("end") or r["end"] > ws.today(cid)):
            change["end"] = max(ws.today(cid), r.get("start") or "")
        return save(s, cid, **change)


def cmd_pause(a):
    doc = _status(a.id, "paused")
    return {"client": doc}, f"{doc['name']} is paused: no new work until python tools/clients.py resume {a.id}", True


def cmd_end(a):
    doc = _status(a.id, "ended")
    return ({"client": doc}, f"The service of {doc['name']} has ended (last day {doc['end']}): no new work. Answers of employers are still tracked.\n"
                             f"Their data stays until: python tools/clients.py delete {a.id} --yes", True)


def cmd_resume(a):
    data, text, ready = cmd_check(a)
    if not ready:
        return data, text + "\nNot started: do these first.", False
    doc = _status(a.id, "active")
    return ({**data, "client": doc}, f"{doc['name']} is active." + "".join(f"\n  (i) {t}" for t in data["good_to_know"])
            + "\nWho is due now: python tools/batch.py plan", True)


# ------------------------------------------------------------------ many at once --
OTHER_NAMES = {"fullname": "name", "client": "name", "emailaddress": "email", "mail": "email", "mobile": "phone", "phonenumber": "phone", "telephone": "phone",
               "tel": "phone", "town": "city", "location": "city", "service": "plan", "package": "plan", "startdate": "start", "enddate": "end", "expires": "end",
               "workpermission": "permission", "consent": "consent_on", "consentdate": "consent_on", "agreedon": "consent_on", "clientid": "id"}


def _people(file):
    """The rows of a CSV (comma, semicolon or tab; also from Excel) or a JSON list, as [{column: value}]."""
    try:
        with open(file, "rb") as f:
            raw = f.read()
    except OSError as e:
        raise ws.WsError(f"Cannot read {file}: {e.strerror or e}")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")  # Excel on Windows
    if file.lower().endswith(".json"):
        try:
            got = json.loads(text)
        except ValueError as e:
            raise ws.WsError(f"{file} is not valid JSON ({e}).")
        if isinstance(got, dict) and got.get("app") and got.get("kind"):
            raise ws.WsError(f"{file} is a backup of the dashboard, not a list of people. For a backup: python tools/db.py import {file}")
        got = got.get("clients", got) if isinstance(got, dict) else got
        got = [{"id": k, **v} for k, v in got.items() if isinstance(v, dict)] if isinstance(got, dict) else got
        if not isinstance(got, list) or not all(isinstance(x, dict) for x in got):
            raise ws.WsError(f"{file} must be a list of clients: [{{\"id\": \"nora-byrne\", \"name\": \"Nora Byrne\"}}]")
        return got
    first = text.split("\n", 1)[0]
    return [x for x in csv.DictReader(io.StringIO(text), delimiter=max(",;\t", key=first.count)) if any(isinstance(v, str) and v.strip() for v in x.values())]


def _person(row):
    """(fields of the record, schedule, columns that nobody knows) of one row."""
    record, plan, unknown = {}, {}, []
    for k, v in list(row.items()) + [(f"schedule.{k}", v) for k, v in (row.get("schedule") or {}).items()]:
        if k is None or k == "schedule" or v in (None, ""):
            continue
        low = re.sub(r"[^a-z]", "", str(k).lower())
        key = next((x for x in ("id", *OWN) if low == x.replace("_", "")), OTHER_NAMES.get(low))
        if str(k).lower().startswith("schedule."):
            plan[k[9:].lower()] = _schedule_value(k[9:].lower(), v)
        elif not key:
            unknown.append(str(k))
        else:
            v = v.strip() if isinstance(v, str) else v
            m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", str(v)) if key in DATES else None
            record[key] = f"{m[3]}-{int(m[2]):02}-{int(m[1]):02}" if m else v  # 31/12/2026: the day comes first
    return record, plan, unknown


def new_id(s, name):
    """nora-byrne, or nora-byrne-2 when that one is taken."""
    base, n = re.sub(r"^demo-", "", db.slug(ws.letters(name))[:36].strip("-")), 1
    while True:
        cid = base if n == 1 else f"{base}-{n}"
        with contextlib.suppress(ws.WsError):  # a name that Windows keeps for itself
            if ws.check_id(cid) != ws.ME and not s.client(cid) and not os.path.lexists(ws.root(cid)):
                return cid
        n += 1


def cmd_import(a):
    out, ignored = [], {}
    with database() as s:
        everybody = ws.records()  # read once: with every row it would take longer and longer
        for n, row in enumerate(_people(a.file), 1):
            record, plan, unknown = _person(row)
            ignored.update(dict.fromkeys(unknown))
            cid, name = record.pop("id", None), record.pop("name", None)
            try:
                known = cid if cid in everybody else _same_person(None, {"email": record.get("email")}, everybody)[0]
                if known:
                    out.append({"row": n, "client": known, "result": "already here"})
                    continue
                if not name:
                    raise ws.WsError("the name is missing")
                cid = str(cid or new_id(s, name))
                with s.batch():
                    doc = add(s, cid, name, everybody=everybody, **record)
                    try:
                        if plan:
                            set_schedule(s, cid, plan)
                    except BaseException:
                        shutil.rmtree(ws.root(cid), ignore_errors=True)
                        raise
                everybody[cid] = doc
                out.append({"row": n, "client": cid, "result": "added"})
            except (ws.WsError, db.DbError) as e:
                out.append({"row": n, "client": cid or name, "result": "not added", "why": str(e)})
    good = [x for x in out if x["result"] == "added"]
    text = table(["row", "client", "result"], [[x["row"], x["client"], x["result"] + (f": {x['why']}" if x.get("why") else "")] for x in out])
    if ignored:
        text += f"\nColumns that were not used: {', '.join(ignored)}"
    text += f"\n{len(good)} added" + (", paused. Next, for each: python tools/clients.py check <id>" if good else "")
    return {"rows": out, "not_used": list(ignored)}, text, bool(out) and all(x["result"] != "not added" for x in out)


# ------------------------------------------------------------------ their data --
def _documents(s, cid):
    """{collection: [document]} of one client."""
    if not s or not s.client(cid):
        return {}
    got = {col: s.list(cid, col) for col, spec in s.cols.items() if spec["scope"] != "record"}
    return {col: docs for col, docs in got.items() if docs}


def _history(s, cid):
    out, at = [], 0
    while s and s.client(cid):
        page = s.changes(at, cid)
        if not page["items"]:
            break
        out, at = out + page["items"], page["next"]
    return out


def _exports(cid):
    """Zip files that `export` made for this client."""
    d = os.path.join(ws.clients_dir(), "_exports")
    return [os.path.join(d, f) for f in (os.listdir(d) if os.path.isdir(d) else []) if re.fullmatch(re.escape(cid) + r"-\d{4}-\d\d-\d\d\.zip", f)]


def cmd_export(a):
    r = ws.record(a.id)
    if a.id == ws.ME:
        raise ws.WsError("The owner's data is this whole folder. For the database: python tools/db.py export")
    file = os.path.abspath(a.out or os.path.join(ws.clients_dir(), "_exports", f"{a.id}-{ws.today(a.id)}.zip"))
    os.makedirs(os.path.dirname(file), exist_ok=True)
    with database(make=False) as s:
        docs, history = _documents(s, a.id), _history(s, a.id)
    others = ", ".join(r.get("external") or {}) or "none that we know of"
    about = (f"Everything ApplyJet keeps about {r['name']}, made on {ws.today(a.id)}.\n\n"
             "database/client.json   who they are, the service, what they agreed to and when\n"
             "database/<name>.json   their applications, resumes, contacts, answers, settings and so on\n"
             "database/history.json  what was changed, when and by which program\n"
             "files/                 their folder: profile, job ads, resumes, letters, proof of sent applications\n\n"
             f"Other systems with an account of theirs (ask there too): {others}.\n")
    n = 0
    with zipfile.ZipFile(file + ".tmp", "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
        z.writestr("README.txt", about)
        for name, data in [("client", {k: v for k, v in r.items() if k != "rev"}), *docs.items(), ("history", history)]:
            z.writestr(f"database/{name}.json", json.dumps(data, ensure_ascii=False, indent=1))
        for base, _, files in os.walk(ws.root(a.id)):  # links are not followed
            for f in files:
                p = os.path.join(base, f)
                if ws._at_home(p, a.id) and not os.path.islink(p):
                    z.write(p, "files/" + os.path.relpath(p, ws.root(a.id)).replace("\\", "/"))
                    n += 1
    ws.replace(file + ".tmp", file)
    counts = {k: len(v) for k, v in docs.items()}
    return ({"file": file, "files": n, "documents": counts},
            f"Written: {file}\n{db.count(n, 'file')} and {db.count(sum(counts.values()), 'document')} of {r['name']}. Give it only to them, "
            "then delete it.", True)


def _dashboard(cid, docs):
    """The documents of a client in the dashboard's database: [path]."""
    shared = {col for col, spec in db.load_schema()["collections"].items() if spec["scope"] == "shared"}
    out = []
    for col, rows_ in docs.items():
        out += ([f"clients/{cid}/workflow/answers"] if col == "answers" else
                [f"{col}/{d['id']}" if col in shared else f"clients/{cid}/{col}/{d['id']}" for d in rows_ if col != "files"])
    return out + [f"clients/{cid}"]


def _remove(folder):
    """Delete a folder, also files that are read-only. Returns the files that are still there because a program has them open."""
    def again(func, path, _):
        with contextlib.suppress(OSError):
            os.chmod(path, stat.S_IWRITE)
            func(path)
    shutil.rmtree(folder, **{"onexc" if sys.version_info >= (3, 12) else "onerror": again})
    return [os.path.join(b, f) for b, _, files in os.walk(folder) for f in files]


def cmd_delete(a):
    import pagecount
    r, home = ws.record(a.id), ws.root(a.id)
    if a.id == ws.ME:
        raise ws.WsError("The owner cannot be deleted.")
    with database(make=False) as s:
        held = at_work(r, s)
        if held:
            raise ws.WsError(f"{held['worker']} is working for {a.id} until {clock(held['until'])}. Wait, or stop that worker first "
                             f"(python tools/batch.py release --worker {held['worker']} --client {a.id}).")
        docs = _documents(s, a.id)
        paths, zips = _dashboard(a.id, docs), _exports(a.id)
        n = sum(len(files) for _, _, files in os.walk(home))
        elsewhere = [f"The dashboard: {db.count(len(paths), 'document')}, clients/{a.id} and everything under it: python tools/db.py push "
                     "(or --json for the list)."]
        elsewhere += [f"{k}: their account there ({', '.join(str(x) for x in (v.values() if isinstance(v, dict) else [v]) if x)})."
                      for k, v in (r.get("external") or {}).items()]
        elsewhere += [f"A backup of the database: {f}" for f in glob.glob(glob.escape(ws.db_path() or "-") + ".*") if not f.endswith(("-wal", "-shm"))]
        private = os.path.join(ws.CODE, "data", "private")  # exports, backups and lists for the dashboard: who is in them is not known
        elsewhere += [f"A copy that may hold their data: {os.path.join(b, f)}" for b, _, files in os.walk(private) for f in sorted(files)]
        elsewhere += ["Copies that were given or mailed to somebody, a CRM you send applications to (tools/connect.py), and other backups of this computer."]
        data = {"client": a.id, "files": n, "documents": {k: len(v) for k, v in docs.items()}, "exports": zips, "elsewhere": elsewhere,
                "dashboard_writes": [{"op": "delete", "path": p} for p in paths]}
        what = f"{db.count(n, 'file')} in {home}, {db.count(sum(map(len, docs.values())), 'document')} in the database" + (
            f", {db.count(len(zips), 'export')}" if zips else "")
        if not a.yes:
            return ({**data, "deleted": False}, f"This would delete {r['name']} ({a.id}): {what}.\nIt cannot be undone. An export first: python tools/clients.py "
                                                f"export {a.id}\nNothing was deleted. To do it: python tools/clients.py delete {a.id} --yes", False)
        left, gone = [], os.path.join(ws.clients_dir(), f".deleted-{a.id}-{os.getpid()}")
        if os.path.isdir(home):
            try:
                os.rename(home, gone)  # in one step: from now on nobody finds the client, whatever happens next
            except OSError:
                raise ws.WsError(f"A program has a file of {a.id} open. Close it and try again. Nothing was deleted.") from None
        if s and s.client(a.id):
            s.delete_client(a.id, ACTOR)
        for folder in (gone, pagecount.office_home(a.id)):
            left += _remove(folder) if os.path.isdir(folder) else []
        for f in zips:
            os.remove(f)
    text = f"Deleted {r['name']} ({a.id}): {what}.\nStill to be removed by you:\n" + "\n".join(f"  - {x}" for x in elsewhere)
    if left:
        text += "\nThese files are open in a program. Close it and delete them by hand:\n" + "\n".join(f"  - {x}" for x in left)
    return {**data, "deleted": True, "left": left}, text, not left


# ------------------------------------------------------------------ command line --
def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine-readable output")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="command")

    def cmd(name, fn, text, who=True):
        p = sub.add_parser(name, parents=[common], help=text)
        p.set_defaults(fn=fn, one=who)
        if who:
            p.add_argument("id", help="the client, for example nora-byrne")
        return p
    cmd("list", cmd_list, "one line for each client", who=False).add_argument("--status", choices=RECORD["status"]["options"])
    cmd("show", cmd_show, "everything about one client")
    p = cmd("add", cmd_add, "a new client (paused)")
    for k in OWN:
        if k not in ("external", "consent_submit_on", "notes"):
            p.add_argument("--" + k.replace("_", "-"), help=RECORD[k]["label"])
    p.add_argument("--from-cv", metavar="FILE", help="their own CV (.docx, .pdf, .txt, .md)")
    cmd("set", cmd_set, "change fields: phone=... schedule.daily_target=3").add_argument(
        "pairs", nargs="+", metavar="field=value", help=f"nothing after = clears the field. Fields: {', '.join(OWN)}, schedule.<{', '.join(k for k in P.SCHEDULE_DEFAULT if k != 'updated')}>")
    cmd("check", cmd_check, "what is still missing before work can start")
    cmd("resume", cmd_resume, "start, or go on after a pause")
    cmd("pause", cmd_pause, "no new work for now")
    cmd("end", cmd_end, "the service is over")
    cmd("import", cmd_import, "many clients from a .csv or .json file", who=False).add_argument("file", help="the columns are the options of add, also schedule.daily_target ...")
    cmd("export", cmd_export, "everything about one person in one zip").add_argument("--out", metavar="FILE", help="another place than clients/_exports/")
    cmd("delete", cmd_delete, "remove a client and all their data").add_argument("--yes", action="store_true", help="really do it")
    return ap


def run(ap, argv=None):
    """Read the command line, do the command, print the answer (tools/batch.py uses this too)."""
    argv = sys.argv[1:] if argv is None else argv
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        a = ap.parse_args(argv)
        if ONLY != ws.ME and (not a.one or {getattr(a, "id", ONLY), getattr(a, "client", ONLY)} != {ONLY}):
            raise ws.WsError(f"APPLYJET_CLIENT is {ONLY}: this run works for {ONLY} and nobody else.")
        data, text, good = a.fn(a)
    except (ws.WsError, db.DbError, OSError) as e:
        text = str(e) if not isinstance(e, OSError) else f"That did not work: {e}"
        data, good = {"error": text}, False
    if "--json" in argv:
        print(json.dumps({"ok": good, **data}, ensure_ascii=False, indent=1, default=str))
    else:
        print(text, file=sys.stdout if "error" not in data else sys.stderr)
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(run(parser()))

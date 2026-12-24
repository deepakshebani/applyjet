"""batch.py: work for many clients at the same time, one worker for each client (docs/clients.md).

  python tools/batch.py plan [--workers 4]               who is due now and for what, in this order, and why the others are not
  python tools/batch.py claim --worker w1 [--client nora-byrne] [--step find|tailor|apply|track] [--minutes 30]
                                                         this worker gets the next client (or this one), and nobody else does
  python tools/batch.py renew --worker w1 [--minutes 30]     still working: more time. Do it after each job. It says when to stop
  python tools/batch.py done --worker w1 --found 5 --built 2 --applied 1 [--errors "..."]
  python tools/batch.py fail --worker w1 --reason "..."      it did not work; the client rests for an hour
  python tools/batch.py release --worker w1                  give the client back before the work is finished
  python tools/batch.py run --step open-check|build|score|next|sync [--workers 4] [--clients nora-byrne,omar-haddad]
                            [--timeout 300] [--ignore-schedule] [-- more words for the tool]
                                                         one tool for all clients at once, each client in a process of its own
  python tools/batch.py sync --client nora-byrne         the client's folder and the database hold the same again
  python tools/batch.py status                           who works for whom, until when
  python tools/batch.py report [--out data/private/writes.json]
                                                         one line per client; the file has their numbers for the dashboard

Every command takes --json. A worker is one AI agent (.claude/agents/client-worker.md), one person or one process.
What a client is due for comes from their own schedule (days, hours, daily and weekly target), status, service dates and what is
done today. First comes who has the smallest share of today's target, then who has waited longest, so nobody is left out.
Limits (tools/ws.py, or "clients" in config/applyjet.json): parallel = clients at the same time, daily_cap = applications a day
for one client, same_job = our clients at one job at the same time (near-identical applications for one job hurt all of them).
"""
import argparse, collections, concurrent.futures, datetime as dt, os, subprocess, sys, threading, time, uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clients  # noqa: E402
import db  # noqa: E402
import guard  # noqa: E402
import run_schedule as RS  # noqa: E402
import world  # noqa: E402
import ws  # noqa: E402
from clients import clock  # noqa: E402

WORK = "work"              # what is claimed is the whole client: two workers in one folder would undo each other's changes
AGENT = "client-worker"    # the name of the runs in the dashboard (collection agent_runs)
TRACK = ("followup", "close", "skip")  # steps of tracker.py that are only a note in the list; "apply" is its own; all others: tailor
READY = "READY_TO_SUBMIT"  # a hand-over that waits only for a person who presses Submit
READY_DAYS = 2             # so many days' worth of them may wait; then we stop until the person has sent some
FIND_AGAIN, TRACK_AGAIN, FAIL_AGAIN = 3, 12, 1  # hours until this is due again after a run
TRACK_DAYS = 60            # answers of employers are followed for so long after the end of the service
MANY = 10 ** 6
ASKED = "asked for by a person"  # a run that has nothing to do with the schedule


# ------------------------------------------------------------------ who is due --
def _now():
    return dt.datetime.now(dt.timezone.utc)


def _hours(iso):
    """Hours since a time in the database; many when there is none."""
    t = db.moment(iso)
    return (_now() - t).total_seconds() / 3600 if t else MANY


def _runs(s, cid):
    """The runs of the last two days for this client, the newest first."""
    since = db.stamp(_now() - dt.timedelta(days=2))
    return s.list(cid, "agent_runs", {"agent": AGENT, "started>=": since}, "started", True) if s and s.client(cid) else []


def _over(r):
    """The service is over, but the answers to what was sent are still followed for a while."""
    if r["id"] == ws.ME or not r.get("consent_on") or r.get("status") not in ("active", "ended"):
        return False
    day = ws.today(r["id"])
    end = r.get("end") or day
    last = (dt.date.fromisoformat(end) + dt.timedelta(days=TRACK_DAYS)).isoformat()
    return (r["status"] == "ended" or end < day) and last >= day


def _steps(cid, apps, own):
    """{application id: its next step}, the best first, only for jobs that fit the client's schedule."""
    import tracker
    with ws.acting(cid):
        full = {k: {**x, **{f: os.path.join(ws.root(cid), x[f]) for f in ("jd_file", "resume_md", "resume", "letter") if x.get(f)}} for k, x in apps.items()}
        me = world.me(plan=own or {})
        return {r["id"]: r["step"] for r in tracker.actionable(full) if r["step"] in TRACK or RS.job_ok(apps[r["id"]], own or {}, me)[0]}


def _row(r, **more):
    """A row of the plan. hard: nobody may work for this client, whoever asks. need: so many more jobs to make ready or to send today.
    most: so many may still be sent today when a person asks for more. enough: why need is 0. share: how much of today is done."""
    return {"client": r["id"], "name": r.get("name"), "status": r.get("status"), "worker": None, "until": None, "for": {}, "why": "", "hard": False, "again": None, "mode": None,
            "over": False, "today": 0, "goal": 0, "ready": 0, "need": 0, "most": 0, "enough": "", "share": 0, "left_out": [], "last_run": None, **more}


def _look(s, r, people=None):
    """(row, applications, {id: next step}) of one client, before the plan compares them with each other."""
    cid, over, at = r["id"], _over(r), clients.at_work(r, s) or {}
    v, runs = clients.look(cid, r, s), _runs(s, cid)
    own, apps, sent = v["schedule"] or {}, v["apps"], v["numbers"]
    stop = v["broken"] or ("" if over else ws.why_not(r))
    if not stop and not over and cid != ws.ME:
        need = dict.fromkeys(what for what, _ in clients.missing(cid, r, v["schedule"], people=people))
        stop = need and f"not ready ({', '.join(need)}): python tools/clients.py check {cid}"
    if stop:
        return _row(r, worker=at.get("worker"), until=at.get("until"), why=stop, hard=True), {}, {}

    day, cap = own.get("daily_target"), None if cid == ws.ME else ws.limit("daily_cap")
    goal = min(day or MANY, cap or MANY) if day or cap else own.get("max_per_run") or 1  # the owner may work without a target
    ready = [a for a in clients.for_a_person(apps).values() if str(a["handoff"]).startswith(READY)]
    zone = own.get("timezone")
    begun = sum(clock(n["started"], "%d", zone) == clock(db.now(), "%d", zone) for n in runs)  # runs today
    x = _row(r, worker=at.get("worker"), until=at.get("until"), mode=own.get("mode"), over=over, today=sent["today"], goal=goal, ready=len(ready),
             share=begun, last_run=runs[0] if runs else None)
    if over:
        return x, apps, {}
    made = sum(str(a.get("updated"))[:10] == ws.today(cid) for a in ready)  # made ready today
    left = min(goal - (sent["today"] if day or cap else 0), own["weekly_target"] - sent["week"] if own.get("weekly_target") else MANY)
    x["need"], x["most"] = max(0, min(left - made, READY_DAYS * goal - len(ready))), max(0, (cap or MANY) - sent["today"])
    x["share"] = round(max(sent["today"] + made, begun) / goal, 3)
    if not x["need"]:
        x["enough"] = (f"{db.count(len(ready), 'job')} ready, a person must press Submit" if left > 0 else
                       f"{'today' if sent['today'] >= goal else 'this week'}'s target is reached")
    with ws.acting(cid):
        time_only = RS.decide(apps, {**own, "daily_target": 0, "weekly_target": 0, "max_per_run": 0}, RS.now_local(own))
    if not time_only["should_run_now"]:
        x["why"], x["again"] = time_only["reason"], time_only["next_slot"]
    elif runs and runs[0]["status"] == "failed" and _hours(runs[0].get("ended")) < FAIL_AGAIN:
        x["why"] = f"rests for an hour after a failure ({runs[0].get('summary')})"
    return x, apps, _steps(cid, apps, own)


def plan(s, only=None):
    """The clients in the order in which they get a worker. "for": what each is due for and how many jobs that is. Empty: nothing now, and
    "why" says the reason. only: all are looked at (for the jobs they are at), but just this one comes back."""
    seen, people = [], ws.records()
    for cid, r in people.items():
        if not ws.example(cid):
            try:
                seen.append(_look(s, r, people))
            except (ValueError, TypeError, KeyError, AttributeError) as e:  # a mistake in one client's data must not stop the others
                seen.append((_row(r, why=f"there is a mistake in their data ({e})", hard=True), {}, {}))
    seen.sort(key=lambda v: (not v[0]["worker"], v[0]["share"], (v[0]["last_run"] or {}).get("started") or "", v[0]["client"]))
    index = guard.job_index({x["client"]: apps.values() for x, apps, _ in seen})
    for x, apps, steps in seen:
        jobs = {"track": [], "apply": [], "tailor": []}
        for k, step in steps.items():
            crowd = step not in TRACK and guard.full(guard.same_job(x["client"], apps[k], index))
            if crowd:
                x["left_out"].append({"id": k, "job": f"{apps[k].get('company')}, {apps[k].get('role')}", "why": crowd})
            else:
                jobs["track" if step in TRACK else "apply" if step in ("apply", "ready_to_submit") else "tailor"].append(k)
        if x["why"]:
            continue
        ran = _hours(x["last_run"].get("ended")) if x["last_run"] and x["last_run"]["status"] in ("done", "warn") else MANY
        answers = ran > TRACK_AGAIN and any(a.get("status") in ("applied", "interview") for a in apps.values())
        todo = {"track": len(jobs["track"]) or int(answers), "apply": min(len(jobs["apply"]), x["need"])}
        todo["tailor"] = min(len(jobs["tailor"]), x["need"] - todo["apply"])
        todo["find"] = x["need"] - todo["apply"] - todo["tailor"] if ran > FIND_AGAIN else 0
        x["for"] = {k: n for k, n in todo.items() if n}
        if not x["for"]:
            x["why"] = "the service is over" if x["over"] else x["enough"] or "the last search brought nothing more"
        for k in jobs["tailor"][:todo["tailor"]]:  # a worker will start on these, so they count for whoever comes next
            for key in guard.job_keys(apps[k]):
                index.setdefault(key, {}).setdefault(x["client"], 0)
    return [x for x, _, _ in seen if only in (None, x["client"])]


def places(rows, workers=None):
    """How many more workers may start."""
    most = ws.limit("parallel")
    return max(0, min(workers or most, most) - sum(bool(x["worker"]) for x in rows))


def _for(x):
    return ", ".join(k + (f" {n}" if k != "track" or n > 1 else "") for k, n in x["for"].items())


def _full():
    return f"All {ws.limit('parallel')} places are taken (limit parallel). Wait until a worker is done."


def cmd_plan(a):
    with clients.database(make=False) as s:
        rows = plan(s)
    due, free = [x for x in rows if x["for"] and not x["worker"]], places(rows, a.workers)
    start = [x["client"] for x in due[:free]]
    lines = [clients.table(["", "client", "name", "for", "today", "ready", "last run"],
                           [[i, x["client"], x["name"], _for(x), f"{x['today']}/{x['goal']}", x["ready"], clock(x["last_run"]["started"]) if x["last_run"] else "-"]
                            for i, x in enumerate(due, 1)]) if due else "Nobody is due now."]
    lines += [f"At work: {x['client']} ({x['worker']} until {clock(x['until'])})" for x in rows if x["worker"]]
    lines += [f"Not now: {x['client']}: {x['why']}" + (f", next {x['again']}" if x["again"] else "") for x in rows if x["why"] and not x["worker"]]
    crowded = collections.defaultdict(list)
    for x in rows:
        for j in x["left_out"]:
            crowded[j["job"]].append(x["client"])
    lines += [f"WARNING: {job}: only {ws.limit('same_job')} of our clients at one job at the same time. Leave it out for: {', '.join(who)}"
              for job, who in crowded.items()]
    if due:
        lines.append(f"Start {db.count(len(start), 'worker')}, each with its own name: python tools/batch.py claim --worker w1" if start else _full())
    return {"start": start, "places": free, "clients": rows}, "\n".join(lines), True


# ------------------------------------------------------------------ claims --
class Taken(ws.WsError):
    """Another worker was faster."""


def take(s, cid, worker, seconds):
    """The claim itself, all or nothing: this client is free, this worker has nobody else, and there is a place for one more worker."""
    with s.batch():
        clients.enter(s, cid)
        leases = {x["client"]: x for x in s.leases() if x["step"] == WORK}
        if cid in leases and leases[cid]["worker"] != worker:
            raise Taken(f"{leases[cid]['worker']} works for {cid} until {clock(leases[cid]['until'])}.")
        others = [c for c, x in leases.items() if x["worker"] == worker and c != cid]
        if others:
            raise ws.WsError(f"{worker} has {others[0]} already. First finish that: done, fail or release.")
        if sum(x["worker"] != worker for x in leases.values()) >= ws.limit("parallel"):
            raise ws.WsError(_full())
        return s.claim(cid, WORK, worker, seconds)["until"]


def claim(s, worker, cid=None, step=None, seconds=1800, any_time=False):
    """The next client who is due (or this one) for this worker: a row of the plan. any_time: a person asks for it, so the client's
    hours and target do not matter; status, service dates, consent and the facts always do."""
    has = next((x["client"] for x in s.leases() if x["step"] == WORK and x["worker"] == worker), None)
    if has and cid in (None, has):
        cid, any_time = has, True  # asked again, after a restart for example: it still has this client
    for _ in range(50):
        for x in plan(s, cid):
            busy = x["worker"] and x["worker"] != worker
            if not busy and not x["hard"] and (any_time or x["for"] and (not step or step in x["for"])):
                break
        else:
            return _nobody(s, cid, step)
        try:
            x["until"], x["worker"] = take(s, x["client"], worker, seconds), worker
        except Taken:
            continue  # look again: who is due now?
        if x["client"] == has or [r["id"] for r in _runs(s, x["client"])[:1]] == [r["id"] for r in [x["last_run"]] if r]:
            return _begin(s, x, step)
        s.release(x["client"], WORK, worker)  # somebody has worked for this client since we looked
    raise ws.WsError("The other workers were always faster. Try again.")


def _nobody(s, cid, step):
    """Why there is no work for this worker."""
    said = f"Nobody is due{' for ' + step if step else ''} now. See: python tools/batch.py plan"
    if cid:
        ws.record(cid)  # an error when there is no such client
        x = next(iter(plan(s, cid)), None)
        said = (f"{cid} is a made-up example, nobody works for them." if not x else f"{x['worker']} works for {cid} until {clock(x['until'])}." if x["worker"] else
                f"{cid} is not due: {x['why']}." if x["why"] else f"{cid} is not due for {step}, only for: {_for(x)}.")
    raise ws.WsError(said)


def _begin(s, x, step):
    """After a claim: both copies of the data are the same, the record says who works, and the run is in the list of runs."""
    cid, worker = x["client"], x["worker"]
    try:
        r, x["notes"] = s.client(cid), clients.sync(s, cid)["notes"]
        own = clients.schedule(cid, s)
        with s.batch():
            if (r.get("run") or {}).get("by") != worker or not _running(s, cid):  # else the same worker goes on
                _end_run(s, cid, "failed", "The worker stopped without a word.")
                s.put(cid, "agent_runs", {"id": f"r-{AGENT}-{uuid.uuid4().hex[:8]}", "agent": AGENT, "status": "running", "trigger": worker,
                                          "started": db.now(), "step": ASKED if x["why"] else step or _for(x) or ASKED}, worker)
                with ws.acting(cid):
                    RS.start_run(RS.now_local(own))  # max_per_run counts from here
            clients.save(s, cid, run={"by": worker, "until": x["until"]})
    except BaseException:
        s.release(cid, WORK, worker)
        raise
    return {**x, "folder": ws.root(cid), "per_run": (own or {}).get("max_per_run"), "run": _running(s, cid)[0]["id"]}


def _running(s, cid):
    return s.list(cid, "agent_runs", {"agent": AGENT, "status": "running"})


def _end_run(s, cid, status, summary, processed=None):
    for run in _running(s, cid):
        s.put(cid, "agent_runs", {"id": run["id"], "status": status, "ok": status != "failed", "ended": db.now(), "summary": summary, "processed": processed},
              run.get("trigger") or AGENT)


def held(s, worker, cid=None, seconds=300):
    """(the client this worker has, until when) with so much more time. A worker whose time was over still has the client as long as
    nobody else took it."""
    mine = [x["client"] for x in s.leases() if x["step"] == WORK and x["worker"] == worker]
    mine += [r["id"] for r in s.clients() if (r.get("run") or {}).get("by") == worker]
    found = next((c for c in mine if cid in (None, c)), None)
    if not found:
        raise ws.WsError(f"{worker} does not work for {cid or 'anybody'} now. Who does: python tools/batch.py status")
    try:
        return found, s.renew(found, WORK, worker, seconds)["until"]
    except db.DbError:
        raise ws.WsError(f"The time of {worker} was over, and {found} has another worker now. Stop working for {found}.") from None


def finish(s, worker, cid, status, said, processed=None):
    """The end of a run: the work is in the database, the numbers are in the record, and the client is free again."""
    notes = clients.sync(s, cid)["notes"]
    with s.batch():
        if status:
            _end_run(s, cid, status, said, processed)
        else:  # given back: as if there was no run
            for run in _running(s, cid):
                s.remove(cid, "agent_runs", run["id"], worker)
        doc = clients.save(s, cid, run=None, stats=clients.stats(s, cid))
        s.release(cid, WORK, worker)
    return {"client": cid, "name": ws.record(cid)["name"], "status": status or "released", "summary": said, "stats": doc["stats"], "notes": notes}


def _notes(lines, notes):
    return "\n".join([*lines, *(f"Tell a person: {n}" for n in notes)])


def cmd_claim(a):
    if a.ignore_schedule and not a.client:
        raise ws.WsError("--ignore-schedule needs --client: it is for one client, when a person asks for it.")
    with clients.database() as s:
        x = claim(s, a.worker, a.client, a.step, a.minutes * 60, a.ignore_schedule)
    most = min(x["most"] if a.ignore_schedule else x["need"], x["per_run"] or MANY)
    todo = f"At most {db.count(most, 'application')} in this run ({x['today']}/{x['goal']} today). " + (
        f"Mode auto_submit: when every gate has passed: python tools/applyjet.py apply <id> --submit --worker {a.worker} --client {x['client']}" if x["mode"] == "auto_submit" else
        f"Mode prepare: never press Submit. Make a job ready, then: applyjet.py set <id> \"handoff={READY}: prepare mode, <portal and answers>\"")
    lines = [f"{a.worker} works for {x['name']} ({x['client']}) until {clock(x['until'])}. Folder: {x['folder']}",
             f"For every command: APPLYJET_CLIENT={x['client']} or --client {x['client']}", f"Due for: {_for(x) or 'what a person asked for'}",
             "The service is over: only follow the answers, start nothing new." if x["over"] else todo]
    lines += [f"Leave out {j['id']} ({j['job']}): {j['why']}" for j in x["left_out"]]
    lines += [f"After each job: python tools/batch.py renew --worker {a.worker}",
              f"If something goes wrong: python tools/agent_log.py event {AGENT} warn \"...\" --run {x['run']} --client {x['client']}",
              f"At the end: python tools/batch.py done --worker {a.worker} --found N --built N --applied N [--errors \"...\"]"]
    return x, _notes(lines, x["notes"]), True


def cmd_renew(a):
    with clients.database() as s, s.batch():
        cid, until = held(s, a.worker, a.client, a.minutes * 60)
        clients.save(s, cid, run={"by": a.worker, "until": until})
        stop = _stopped(cid, s)
    if stop:
        return ({"client": cid, "until": until, "stop": stop}, f"STOP: no more work for {cid}: {stop}\nWrite down what is finished: python tools/batch.py "
                                                               f"done --worker {a.worker} ...", False)
    return {"client": cid, "until": until}, f"{a.worker} works for {cid} until {clock(until)}.", True


def _stopped(cid, s):
    """Why a worker must stop in the middle: the client was paused, ended or deleted, took the agreement back, or the schedule is paused."""
    r, own, begun = ws.record(cid), clients.schedule(cid, s) or {}, str(next(iter(_running(s, cid)), {}).get("step"))
    if _over(r) and not r.get("broken"):  # who only follows the answers may go on
        return "the service is over" if any(x in begun for x in ("find", "tailor", "apply")) else ""
    if begun == ASKED:  # whatever the schedule says
        return ws.why_not(r)
    with ws.acting(cid):
        now = RS.now_local(own)
        until = RS._pause_end(own.get("pause_until"), now.tzinfo)
    return ws.why_not(r) or ("the schedule is switched off" if not own.get("enabled", True) else
                             f"the schedule is paused until {own['pause_until']}" if until and now < until else "")


def cmd_done(a):
    with clients.database() as s:
        cid, _ = held(s, a.worker, a.client)
        with ws.acting(cid):
            noted = RS.counts(clients.rows(cid, s), None, RS.now_local(clients.schedule(cid, s)))["applied_this_run"]
        errors = [a.errors] if a.errors else []
        if a.applied > noted:  # what is not in the list would be sent a second time
            errors.append(f"{a.applied} applied, but only {noted} in the list since the start: note the others (applyjet.py log <id> applied)")
        out = finish(s, a.worker, cid, "warn" if errors else "done",
                     "; ".join([f"found {a.found}, built {a.built}, applied {a.applied}", *errors]), max(a.built, a.applied))
    return out, _notes([f"{out['name']} ({cid}): {out['summary']}. The client is free again."], out["notes"]), True


def cmd_fail(a):
    with clients.database() as s:
        out = finish(s, a.worker, held(s, a.worker, a.client)[0], "failed", a.reason)
    return out, _notes([f"{out['name']} ({out['client']}): failed: {a.reason}. The client rests for an hour."], out["notes"]), True


def cmd_release(a):
    with clients.database() as s:
        out = finish(s, a.worker, held(s, a.worker, a.client)[0], None, "given back")
    return out, _notes([f"{out['name']} ({out['client']}) is free again."], out["notes"]), True


# ------------------------------------------------------------------ one tool for all --
STEPS = {  # step: (the step of tracker.py that it does, what its exit codes mean; any other code is a failure)
    "open-check": ("open-check", {0: "open", 1: "closed", 2: "not sure"}), "build": ("build", {0: "built"}),
    "score": ("gates", {0: "passed", 1: "not passed"}), "next": (None, {0: "ok"}), "sync": (None, {0: "ok"})}


def _commands(s, cid, step, more, worker):
    """[(job, words after python)] that this step means for this client."""
    import tracker
    tool = os.path.join(ws.CODE, "tools", "applyjet.py")
    if step == "sync":
        return [(None, [os.path.abspath(__file__), "sync", "--client", cid, "--worker", worker])]
    if step == "next":
        return [(None, [tool, "next", *more])]
    out, apps = [], clients.rows(cid, s)
    for k, now in _steps(cid, apps, clients.schedule(cid, s)).items():
        x = apps[k]
        if now == STEPS[step][0]:
            words = ([x.get("link") or ""] if step == "open-check" else [x["resume_md"], x["jd_file"], x["resume"]] if step == "score" else
                     [os.path.splitext(os.path.basename(x["resume_md"]))[0], x.get("resume_code") or tracker.names_for(x.get("company"))[1]])
            out.append((k, [tool, now, *words, "--id", k, *more]))
    return out


def _stop(p):
    """End a process and everything it started (LibreOffice, for example)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        import signal
        os.killpg(p.pid, signal.SIGKILL)
    p.wait()


def _process(words, env, log, timeout):
    """One command in a process of its own. Its answer goes to the end of the log. -> (exit code, None when stopped; lines)"""
    own = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    with open(log, "a+", encoding="utf-8", errors="replace") as f:
        f.write(f"--- {db.now()} {subprocess.list2cmdline(words)}\n")
        f.flush()
        start = f.tell()
        p = subprocess.Popen([sys.executable, "-X", "utf8", *words], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, cwd=ws.CODE, env=env, **own)
        try:
            code = p.wait(timeout)
        except subprocess.TimeoutExpired:
            _stop(p)
            code = None
        f.seek(start)
        return code, [x.strip() for x in f if x.strip()]


ALONE = threading.Lock()  # ws.acting() turns this whole process into one client's: only the child processes run side by side


def _one(cid, step, more, timeout):
    """All commands of this step for one client, one after the other."""
    worker, out = f"run-{os.getpid()}-{cid}", {"client": cid, "result": "nothing to do", "commands": []}
    with clients.database() as s:
        with ALONE:
            take(s, cid, worker, timeout + 60)
        try:
            with ALONE:
                if not os.path.isdir(ws.root(cid)):  # added in the dashboard: sync makes the folder, and the log goes in it
                    clients.sync(s, cid)
                log, todo = ws.path("reports", f"batch_{step}.log", cid=cid), _commands(s, cid, step, more, worker)
                env = {**ws.env(cid), "APPLYJET_WORKER": worker}
            os.makedirs(os.path.dirname(log), exist_ok=True)
            open(log, "w").close()
            out["log"] = log
            for job, words in todo:
                s.renew(cid, WORK, worker, timeout + 60)
                begin = time.monotonic()
                code, lines = _process(words, env, log, timeout)
                result = f"stopped after {timeout} s" if code is None else STEPS[step][1].get(code, "failed")
                said = next((x for x in lines if x.startswith(("NEXT:", "GATES:"))), lines[-1] if lines else "")  # the line that says how it went
                out["commands"].append({"job": job, "result": result, "ok": code in STEPS[step][1], "seconds": round(time.monotonic() - begin, 1),
                                        "said": said.replace(ws.root(cid) + os.sep, "")[:300]})
            if step != "sync":
                with ALONE:
                    clients.sync(s, cid)
        finally:
            s.release(cid, WORK, worker)
    if out["commands"]:
        out["result"] = ", ".join(f"{n} {k}" if out["commands"][0]["job"] else k for k, n in collections.Counter(c["result"] for c in out["commands"]).items())
    return out


def _leave_out(x, step, any_time):
    """Why `run` leaves this client out, "" when it does not."""
    if x["worker"]:
        return f"{x['worker']} is at work"
    there = os.path.isdir(ws.root(x["client"]))
    if step == "sync" and (there or x["status"] != "ended"):  # also for paused and former clients
        return ""
    if not there:
        return "there is no folder"
    return "the service is over" if x["over"] else x["why"] if x["hard"] or x["again"] and not any_time else ""


def cmd_run(a):
    if any(len(x) > 2 and "--client".startswith(x.split("=")[0]) for x in a.more):
        raise ws.WsError("--client can't stand after the two dashes: each client is worked for with their own. Choose them in front: --clients nora-byrne")
    names = [ws.check_id(x.strip()) for x in (a.clients or "").split(",") if x.strip()]
    for cid in names:
        ws.record(cid)  # an error when there is no such client
    with clients.database(make=False) as s:
        rows = plan(s)
    free, rows = places(rows, a.workers), {x["client"]: _leave_out(x, a.step, a.ignore_schedule) for x in rows if not names or x["client"] in names}
    todo = [cid for cid, why in rows.items() if not why]
    if todo and not free:
        raise ws.WsError(_full())
    begin = time.monotonic()

    def one(cid):
        try:
            return _one(cid, a.step, a.more, a.timeout)
        except (ws.WsError, db.DbError, OSError, ValueError, KeyError, TypeError) as e:  # what is wrong with one client stays with this client
            return {"client": cid, "result": "failed", "commands": [], "why": str(e)}
    with concurrent.futures.ThreadPoolExecutor(max(1, free)) as pool:
        out = [*pool.map(one, todo), *({"client": cid, "result": "left out", "commands": [], "why": why} for cid, why in rows.items() if why)]
    bad = [x["client"] for x in out if x["result"] == "failed" or not all(c["ok"] for c in x["commands"])]
    said = {x["client"]: x.get("why") or next((c["said"] for c in x["commands"] if not c["ok"]), x["commands"][0]["said"] if len(x["commands"]) == 1 else "") for x in out}
    seconds = round(time.monotonic() - begin, 1)
    text = clients.table(["client", "result", "answer"], [[x["client"], x["result"], said[x["client"]][:110]] for x in out])
    text += f"\n{a.step} for {db.count(len(todo), 'client')}, up to {free} at the same time, {seconds} s." + (
        f" Problems: {', '.join(bad)}. The whole answer is in the client's folder: reports/batch_{a.step}.log" if bad else "")
    return {"step": a.step, "workers": free, "seconds": seconds, "clients": out}, text, not bad


def cmd_sync(a):
    cid = a.client or ws.ME
    with clients.database() as s:
        at = clients.at_work(clients.enter(s, cid), s)
        if at and at["worker"] != a.worker:  # it changes the same files
            raise ws.WsError(f"{at['worker']} works for {cid} until {clock(at['until'])}. This is done at the end of that work.")
        n = clients.sync(s, cid)
    return n, _notes([f"{cid}: {n['created']} new, {n['updated']} changed, {n['same']} the same."], n["notes"]), True


# ------------------------------------------------------------------ how it goes --
def cmd_status(a):
    now, late = [], []
    with clients.database(make=False) as s:
        for cid, r in ws.records().items():
            at, run = clients.at_work(r, s), r.get("run") or {}
            if at:
                now.append({"client": cid, "name": r.get("name"), "worker": at["worker"], "until": at["until"]})
            elif run.get("until"):
                late.append({"client": cid, "name": r.get("name"), "worker": run.get("by"), "until": run["until"]})
    text = clients.table(["worker", "client", "name", "until"], [[x["worker"], x["client"], x["name"], clock(x["until"])] for x in now]) if now else "Nobody is at work."
    text += "".join(f"\n{x['worker']} stopped without a word: its time for {x['client']} was over at {clock(x['until'])}. The client is free again." for x in late)
    return {"at_work": now, "places": max(0, ws.limit("parallel") - len(now)), "late": late}, text, True


def cmd_report(a):
    out, writes, lines = [], [], []
    with clients.database(make=False) as s:
        people = ws.records()
        for cid, r in people.items():
            if ws.example(cid):
                continue
            v, last = clients.look(cid, r, s), next(iter(_runs(s, cid)), {})
            n = v["numbers"]
            out.append({"client": cid, "name": r.get("name"), "status": r.get("status"), **n, "last_run": last.get("summary"), "problem": v["broken"]})
            if cid != ws.ME and not v["broken"]:
                writes.append({"op": "update", "path": f"clients/{cid}", "data": {"stats": {
                    **{k: x for k, x in n.items() if x is not None}, **clients.lacks(cid, r, v["schedule"], people)}}})
            facts = [f"{n['today']}/{n['target'] or '-'} today", f"{n['week']} this week", db.count(n["interview"], "interview")]
            facts += [f"{db.count(n['waiting'], 'job')} for a person"] if n["waiting"] else []
            facts += [r["status"]] if r.get("status") not in (None, "active") else []
            lines.append(f"{r.get('name')} ({cid}): " + (v["broken"] or ", ".join(facts))
                         + (f". Last run {clock(last['started'])}: {last.get('summary') or last['status']}" if last else ""))
    if a.out:
        ws.save_json(os.path.abspath(a.out), writes)
        lines.append(f"{db.count(len(writes), 'write')} for the dashboard: {os.path.abspath(a.out)}")
    return {"clients": out, "writes": writes}, "\n".join(lines), True


# ------------------------------------------------------------------ command line --
def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine-readable output")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="command")

    def cmd(name, fn, text, worker=False, one=True):
        p = sub.add_parser(name, parents=[common], help=text)
        p.set_defaults(fn=fn, one=one)
        if one:
            p.add_argument("--client", type=ws.check_id, default=clients.ONLY if clients.ONLY != ws.ME else None, metavar="ID",
                           help="the client, for example nora-byrne")
        if worker:
            p.add_argument("--worker", required=True, metavar="NAME", help="the name of the worker, for example w1")
        return p

    def minutes(p):
        p.add_argument("--minutes", type=int, default=30, choices=range(1, 1441), metavar="N", help="after this time the client is free again (30)")
        return p
    cmd("plan", cmd_plan, "who is due now and for what", one=False).add_argument("--workers", type=int, metavar="N", help="for so many workers (never more than is set for all)")
    p = minutes(cmd("claim", cmd_claim, "this worker gets the next client", worker=True))
    p.add_argument("--step", choices=("find", "tailor", "apply", "track"), help="only a client who is due for this")
    p.add_argument("--ignore-schedule", action="store_true", help="when a person asks for it: also outside the client's hours and target")
    minutes(cmd("renew", cmd_renew, "more time", worker=True))
    p = cmd("done", cmd_done, "the work is finished", worker=True)
    for k, text in (("found", "new jobs in the list"), ("built", "resumes made"), ("applied", "applications sent")):
        p.add_argument("--" + k, type=int, default=0, metavar="N", help=text)
    p.add_argument("--errors", default="", help="what went wrong, in a few words")
    cmd("fail", cmd_fail, "it did not work", worker=True).add_argument("--reason", required=True, metavar="TEXT", help="what went wrong, in a few words")
    cmd("release", cmd_release, "give the client back", worker=True)
    p = cmd("run", cmd_run, "one tool for all clients at once", one=False)
    p.add_argument("--step", required=True, choices=STEPS)
    p.add_argument("--workers", type=int, metavar="N", help="clients at the same time")
    p.add_argument("--clients", metavar="ID,ID", help="only these")
    p.add_argument("--timeout", type=int, default=300, metavar="SECONDS", help="for one command (300)")
    p.add_argument("--ignore-schedule", action="store_true", help="also outside the clients' hours")
    p.add_argument("more", nargs="*", help="after --: more words for the tool")
    cmd("sync", cmd_sync, "folder and database hold the same again").add_argument("--worker", metavar="NAME", help="the worker who has the client")
    cmd("status", cmd_status, "who works for whom", one=False)
    cmd("report", cmd_report, "one line per client", one=False).add_argument("--out", metavar="FILE", help="write the numbers for the dashboard to this file")
    return ap


if __name__ == "__main__":
    sys.exit(clients.run(parser()))

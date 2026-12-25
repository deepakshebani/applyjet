"""ApplyJet: the one command any AI model (Claude, GPT/Codex/ChatGPT, Gemini) or a person can call to run the job hunt.

Loop: `python tools/applyjet.py next` prints the next job and the step to do, run that step, repeat.
Every subcommand takes --json for machine-readable output. Exit code 0 = success / PASS.

  doctor [--net]                         check deps, page-count engine, profile, data files, access modes; lists what
                                         the model itself must supply (web search, browser, Gmail, writing)
  find [--days 7] [--max 40] [--import rows.json] [--offline] [--place "Berlin, Germany"] [--way remote] [--any-location]
                                         search ATS boards + LinkedIn (tools/find_jobs.py) -> jobs/candidates.json, in the
                                         places and the way of working of the plan, or in those named here
  shortlist [--top 10] [--include-flagged]
                                         add the best unflagged, untracked candidates to the tracker as shortlisted
  open-check <url> [--id ID]             open / closed / unknown (tools/open_check.py); exit 0 open, 1 closed, 2 unknown
  jd <url> [--company Co] [--role R] [--id ID] [--from-file F [--whole] [--take PARTS]]
                                         save the job description to jobs/jd_<Co>_<Role>.txt (tools/jd_fetch.py), each job
                                         to a file of its own, and name what is left out of a page or an answer (--take saves
                                         the parts that you name). With --id: company and role come from the tracker, an empty
                                         place is filled from the text, and what it says of place, permission and pay is
                                         noted (marks)
  projects <jd> [--check resume.md]      rank pool projects for this JD (tools/pick_projects.py)
  build <MdName> <Code> [--keywords "k1,k2"] [--id ID]
                                         resumes_md/<MdName>.md -> resumes/<Prefix>-<Code>.docx (tools/md2docx_v7.py)
  gates <md> <jd> <docx> [--keywords "k1,k2"] [--title T] [--id ID]
                                         every quality gate in one PASS/FAIL table; exit 0 when every required gate
                                         passes (optional page_fill and the audit score show WARN, never block; audit
                                         red flags such as raised seniority or unconfirmed numbers always FAIL).
                                         With --id: keywords must be recorded, the job must fit the chosen places and the
                                         right to work (gate where), and a row goes to data/scores.csv
  letter <md> <Code> [--id ID]           cover letter .md -> .docx (220-300 words, humanise clean)
  log <id> <status> [--note N] [--score 4.2] [--self] [--force]
                                         guarded status change: shortlisted tailored applied interview offer rejected
                                         dropped closed skipped, or a stage fact: open unknown evaluated gated followup;
                                         an own stage of the board works too (it also sets board_stage)
  set <id> key=value ...                 record a field (resume_md, letter_needed, eval_reason, keywords ...), or an own
                                         field of the board: custom.<key>=value
  next [--all] [--limit N] [--ignore-schedule] [--only id,id]
                                         the state machine: next actionable job and its step, within the schedule
                                         (run slots, pause, daily target, max per run, job families, min fit; mode prepare
                                         stops at ready_to_submit and never submits). --only: these jobs and no others, for
                                         example the new ones that shortlist has printed. Jobs that do not fit the places, the
                                         way of working or the right to work are left out always; what only a person may
                                         send goes to the person (tools/world.py)
  schedule [--from-json export.json] [--start-run] [--now ISO]
                                         effective schedule (dashboard settings/schedule over profile defaults),
                                         should_run_now and applications left today (tools/run_schedule.py). The file may
                                         hold the whole collection "settings": then THIS START says what a cloud start does,
                                         and only then: a run that is at work already does not need it
  export --period today|yesterday|this_week|last_week|this_month|last_month|custom [--from D --to D]
         [--format csv|xlsx|json] [--datasets applications,activity,contacts,companies,tasks,summary] [--auto]
                                         reports in reports/ (tools/export_crm.py), dates in the time zone of the schedule
  export --for hubspot|pipedrive|notion ... [--period ...]
                                         a file that this app can import: every application, or those of a period
  apply <id> [--submit] [--headed] [--wait-human 300] [--worker w1]
                                         fill a Greenhouse / Lever / Ashby form (tools/apply_form.py, Playwright)
  gmail [--days 3] [--messages inbox.json] [--apply] [--is <key>=rejection[:<job id>]]
                                         show the new replies of employers with a key each (tools/gmail_scan.py), and record what you
                                         read in them: --is <key>=<rejection, interview, assessment, offer, acknowledgement, action or other>
  due                                    applied jobs whose follow-up date has come

The settings of the dashboard (limits, format, sites, stages, agents, prompts) are read through tools/config.py:
`python tools/config.py brief` at the start of a run. CRMs and other apps: tools/connect.py. Another AI: tools/ai.py.
--client <id> after any command works for one client, with the files in clients/<id>/ (docs/clients.md). The commands that are
printed for the next step then name the client too.

Stages: shortlisted -> evaluated -> tailored -> gated -> applied -> followup (docs/data_model.md).
Hard limits stay in every step: never sign in, create accounts, enter passwords or solve CAPTCHAs; never send emails
or messages (drafts only); true facts only; no visa or work permit wording on resumes; submit only after every gate passes, in schedule mode
auto_submit and with the recorded approval.
"""
import argparse, datetime as dt, glob, importlib.util, json, os, platform, re, shutil, subprocess, sys, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import config as C  # noqa: E402  first: with --client it points APPLYJET_JOBS and the others to the client's files
import tracker  # noqa: E402
import world  # noqa: E402
import ws  # noqa: E402

JOBS = os.environ.get("APPLYJET_JOBS") or os.path.join(ROOT, "jobs")
AUDIT_GATE, LETTER_WORDS = 85, (220, 300)  # the other limits are settings: C.limits() = pages, ats, aim, keywords


# ------------------------------------------------------------------ helpers --
def rel(p):
    return C.rel(p) if p else p


def absp(p):
    p = C.find(p)
    return p if os.path.isabs(p) else os.path.join(ROOT, p) if not os.path.exists(p) else os.path.abspath(p)


def tool(name, *args, timeout=300, env=None):
    """Run tools/<name> with this Python. -> (exit code or None, stdout, stderr)."""
    path = os.path.join(TOOLS, name)
    if not os.path.exists(path):
        return None, "", f"{name} not found"
    e = dict(os.environ, PYTHONIOENCODING="utf-8", **(env or {}))
    try:
        r = subprocess.run([sys.executable, path, *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, cwd=ROOT, env=e)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return None, "", f"{name} timed out after {timeout}s"


def has_module(m):
    try:
        return importlib.util.find_spec(m) is not None
    except (ImportError, ValueError):
        return False


def out(args, data, text):
    print(tracker.for_client(json.dumps(data, ensure_ascii=False, indent=1, default=str) if args.json else text))


def co_name(s):
    return re.sub(r"[^A-Za-z0-9]+", "", s or "") or "Company"


@tracker.locked()
def record(doc_id, passed=False, **fields):
    """Write fields on a tracker doc (None removes). passed: every gate has passed, so the job leaves the shortlist. Returns the message."""
    if not doc_id:
        return None
    d = tracker.load()
    x = d.get(doc_id)
    if x is None:
        return f"no such doc: {doc_id}"
    for k, v in fields.items():
        if v is None:
            x.pop(k, None)
        else:
            x[k] = v
    if passed and x.get("status") == "shortlisted":
        tracker.transition(d, doc_id, "tailored")
    x["stage"] = tracker.stage_of(x, doc_id)[0]; x["updated"] = tracker.today().isoformat()
    tracker.save(d)
    return f"recorded on {doc_id}"


def soffice():
    import pagecount
    return pagecount.office()


def word_ok():
    return platform.system() == "Windows" and has_module("win32com") and has_module("pymupdf") and any(
        os.path.exists(p) for p in glob.glob(r"C:\Program Files*\Microsoft Office\root\Office*\WINWORD.EXE"))


def profile_author():
    """Expected .docx author from the candidate profile (or the name changed in the dashboard), or None."""
    try:
        return C.author()
    except Exception:
        return None


# ------------------------------------------------------------------- doctor --
def model_must_supply():
    lim = C.limits()
    return [
        "Web search (cloud runs, where ATS and LinkedIn APIs are blocked): find postings and pass them in with "
        "`python tools/applyjet.py find --offline --import rows.json` (rows: company, title, url, location).",
        "A browser for portals the form filler does not cover (Workday, LinkedIn Easy Apply, Indeed Apply, company "
        "sites) and to read pages `python tools/applyjet.py jd` cannot fetch (then `python tools/applyjet.py jd <url> --from-file tmp/page.md`, the whole text).",
        "Gmail read access through its own connector when no IMAP app password is set: save the messages as JSON and "
        "run `python tools/applyjet.py gmail --messages inbox.json --apply`.",
        "Writing: the job-eval report (`python tools/config.py skill job-eval`), the resume .md (`python tools/config.py "
        "prompt resume` and `skill cv-forge`), the cover letter .md (`python tools/config.py prompt cover_letter`), "
        "follow-up and outreach drafts. Facts only from the profile folder (profile/facts.md, profile/projects_certs.md).",
        "Judgement the tools cannot make: unknown required form questions, a 3.5-3.9 eval (needs the candidate's reason), "
        f"a resume below {lim['ats']:g} at the honest ceiling (the candidate decides). Sign-ins, passwords, codes and CAPTCHAs always "
        "go to the human.",
    ]
REQUIRED_TOOLS = ["tracker.py", "find_jobs.py", "ats_boards.py", "open_check.py", "jd_fetch.py", "pick_projects.py",
                  "md2docx_v7.py", "docmeta.py", "humanize_check.py", "ats_hound.py", "pagecount.py", "keyword_score.py",
                  "gmail_scan.py", "mail_rules.py", "resume_audit.py", "run_schedule.py", "config.py", "docstyle.py", "world.py"]
OPTIONAL_TOOLS = ["page_fill.py", "letter2docx.py", "apply_form.py", "firecrawl.py", "export_crm.py", "connect.py", "ai.py",
                  "remote_feeds.py"]


def form_browser():
    """(ready, what to say): the form filler needs the Python package and its browser."""
    if not has_module("playwright"):
        return False, "optional: bash setup.sh --browser (only for applyjet apply)"
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            path = p.chromium.executable_path
    except Exception as e:
        return False, f"installed, but it does not start ({str(e).strip().splitlines()[0][:80] if str(e).strip() else type(e).__name__}): run bash setup.sh --browser"
    if path and os.path.exists(path):
        return True, "installed (form filler ready)"
    return False, "installed, but its browser is missing: run bash setup.sh --browser (only for applyjet apply)"


def clock_line():
    """(status, text) about the time zone of the schedule: the hours of the plan are hours there."""
    import run_schedule as RS
    sch = schedule_now()[0] or {}
    zone, now = sch.get("timezone") or "Europe/Dublin", dt.datetime.now().astimezone()
    how, lost = "python tools/clients.py set me schedule.timezone=<Region/City>, for example Asia/Manila", RS.zone_lost(zone)
    if lost:
        return "FAIL", f"{zone} cannot be opened, so hours and days are counted in UTC. {lost}" + ("" if "pip install" in lost else f". Repair: {how}")
    there = now.astimezone(RS.tz(zone))
    if there.utcoffset() == now.utcoffset():
        return "OK", f"{zone}, the same time as on this computer"
    return "WARN", f"the hours of the schedule are {zone} time, there it is {there:%H:%M}, on this computer {now:%H:%M}. If that is not meant: {how}"


def doctor(args):
    rows = []

    def add(name, status, detail):
        rows.append(dict(check=name, status=status, detail=detail))

    v = sys.version_info
    add("python", "OK" if v >= (3, 9) else "FAIL", f"{v.major}.{v.minor}.{v.micro}" + ("" if v >= (3, 9) else " (need 3.9+)"))
    for m, pip in (("docx", "python-docx"), ("pypdf", "pypdf"), ("requests", "requests")):
        add(f"module {pip}", "OK" if has_module(m) else "FAIL", "installed" if has_module(m) else "pip install -r requirements.txt")
    ready, say = form_browser()
    add("module playwright", "OK" if ready else "WARN", say)
    so, wd = soffice(), word_ok()
    add("page count engine", "OK" if so or wd else "FAIL",
        ("LibreOffice " + so if so else "") + (" + Word (page_fill)" if wd else "") if (so or wd)
        else f"install LibreOffice (setup.sh) so the {C.limits()['pages']:g}-page gate can run")
    add("page fill (Word)", "OK" if wd else "INFO", "Word + pywin32 + pymupdf found" if wd else
        "not available here (Windows + Word only); the gate is skipped and pagecount covers the page limit")
    try:
        add("time zone", *clock_line())
    except Exception as e:
        add("time zone", "WARN", f"not readable: {str(e)[:120]}")
    for t in REQUIRED_TOOLS:
        if not os.path.exists(os.path.join(TOOLS, t)):
            add(f"tool {t}", "FAIL", "missing")
    missing_opt = [t for t in OPTIONAL_TOOLS if not os.path.exists(os.path.join(TOOLS, t))]
    add("tools", "OK" if not missing_opt else "WARN", "all present" if not missing_opt else "optional missing: " + ", ".join(missing_opt))
    def any_of(label, need, *cands, where=lambda c: os.path.join(ROOT, c)):
        hit = next((c for c in cands if os.path.exists(where(c))), None)
        add(label, "OK" if hit else need, hit or "missing: " + " or ".join(cands))

    any_of("facts", "FAIL", "profile/facts.md", where=C.home)
    any_of("projects and certs", "FAIL", "profile/projects_certs.md", where=C.home)
    any_of("resume rules", "FAIL", "prompts/resume_prompt.md")
    for f in (".claude/skills/cv-forge/SKILL.md", ".claude/skills/job-eval/SKILL.md", "prompts/cover_letter.md", "docs/portal_playbook.md"):
        any_of(f, "WARN", f)
    try:
        import profile as P
        probs = P.check()
        add("profile folder", "FAIL" if probs else "OK", (P.profile_dir() + ": " + "; ".join(probs))[:160] if probs else
            f"{P.profile_dir()} ({P.name()}, files {P.file_prefix()}-<Code>.docx)")
    except Exception as e:
        add("profile folder", "WARN", f"tools/profile.py not usable: {str(e)[:120]}")
    try:
        n, probs, path = len(C.saved()), C.problems(), C.own_path()
        add("settings", "WARN" if probs else "OK", "; ".join(probs)[:200] + " (python tools/config.py check)" if probs else
            f"{n} changed in the dashboard ({rel(path)}): python tools/config.py brief" if n else
            "all defaults" + ("" if os.path.exists(path) else "; to use the dashboard's: python tools/config.py pull <its collection config as JSON>"))
        for c in [c for c in C.connections() if c.get("on")]:
            ready = not c.get("key_env") or os.environ.get(c["key_env"])
            add(f"connection {c.get('l') or c['id']}", "OK" if ready else "WARN", C.key_state(c.get("key_env")) + f": python tools/connect.py --only {c['id']}")
    except SystemExit as e:
        add("settings", "FAIL", str(e)[:200])
    try:
        import apply_form
        p = apply_form.load_profile()
        add("form answers", "OK", f"{p.get('name')}: {len(p['answers'])} standard answers for the form filler")
    except Exception as e:
        add("form answers", "WARN", f"{str(e)[:140]} (needed by applyjet apply)")
    try:
        import resume_audit as RA
        src = RA.DEFAULT_FACTS
        if not os.path.exists(src):
            add("audit truth source", "WARN", "no \"## Proof I can use\" section in profile facts.md: resume_audit skips the number check (add that section to the profile)")
        else:
            add("audit truth source", "OK", f"{rel(src)} (\"Proof I can use\"): resume_audit truth check runs")
    except Exception as e:
        add("audit truth source", "WARN", f"tools/resume_audit.py not usable: {str(e)[:120]}")
    try:
        d = tracker.load()
        errs, warns = tracker.validate(d)
        add("data/applications.json", "FAIL" if errs else ("WARN" if warns else "OK"),
            f"{len(d)} docs, {len(errs)} errors, {len(warns)} warnings" + (f": {errs[0]}" if errs else ""))
    except Exception as e:
        add("data/applications.json", "FAIL", f"not valid JSON: {str(e)[:100]}")
    try:
        import run_schedule as RS
        sch, src = RS.effective()
        dec = RS.decide(tracker.load(), sch)
        add("schedule", "OK", f"{sch.get('mode')} mode, {' + '.join(src)}; now: "
            + ("run" if dec["should_run_now"] else "wait") + f" ({dec['reason']}). {RS.where_line(sch)}")
        me = world.me()
        add("right to work", "OK" if me["rights"] and me["home"] else "WARN",
            "; ".join(filter(None, ("" if me["home"] else "it is not noted where they live (the city in the profile)",
                                    "; ".join(map(world.show_rights, me["rights"])) or "not noted: forms about it are left to a person")))[:300])
    except Exception as e:
        add("schedule", "WARN", f"tools/run_schedule.py not usable: {str(e)[:120]}")
    sc = os.environ.get("APPLYJET_SCORES") or os.path.join(ROOT, "data", "scores.csv")
    if os.path.exists(sc):
        head = open(sc, encoding="utf-8", errors="replace").readline().strip()
        add("data/scores.csv", "OK" if head.startswith("Job,ATS score") else "WARN", head[:70])
    try:
        dj = json.load(open(os.path.join(ROOT, "data", "ats_hound_dict.json"), encoding="utf-8"))
        add("data/ats_hound_dict.json", "OK", ", ".join(f"{k} {len(v)}" for k, v in dj.items() if isinstance(v, (list, dict)))[:90])
    except Exception as e:
        add("data/ats_hound_dict.json", "FAIL", str(e)[:100])
    add("jobs/ folder", "OK" if os.path.isdir(JOBS) else "INFO", "present" if os.path.isdir(JOBS) else "created on first find/jd (gitignored)")
    add("FIRECRAWL_API_KEY", "OK" if os.environ.get("FIRECRAWL_API_KEY") else "INFO",
        "set: LinkedIn search and page scrape via Firecrawl" if os.environ.get("FIRECRAWL_API_KEY") else
        "not set: find uses ATS boards + LinkedIn guest API; the model's own web search fills the gap")
    imap = bool(os.environ.get("GMAIL_ADDRESS") and os.environ.get("GMAIL_APP_PASSWORD"))
    add("Gmail access", "OK" if imap else "INFO", "IMAP read-only (gmail_scan.py)" if imap else
        "connector mode: the model reads Gmail itself and runs `python tools/applyjet.py gmail --messages inbox.json --apply`")
    add("Dashboard access", "INFO", "claude.ai dashboard artifact needs Claude's ArtifactData tool; every other model works on "
        "data/applications.json (same schema) and reports what changed")
    if args.net:
        code, _, _ = __import__("open_check")._get("https://boards-api.greenhouse.io/v1/boards/stripe/jobs", 8, as_json=True)
        add("network: ATS APIs", "OK" if code == 200 else "WARN",
            "direct Greenhouse API reachable" if code == 200 else f"blocked or offline ({code}): use web search + find --offline --import")
    ok = not any(r["status"] == "FAIL" for r in rows)
    must = model_must_supply()
    data = dict(ok=ok, checks=rows, model_must_supply=must)
    lines = [f"{r['status']:5} {r['check']:30} {r['detail']}" for r in rows]
    lines += ["", "The model running ApplyJet must supply:"] + [f"  - {m}" for m in must]
    lines += ["", "DOCTOR: " + ("ready" if ok else "fix the FAIL lines first")]
    out(args, data, "\n".join(lines))
    return 0 if ok else 1


# --------------------------------------------------------------- find, list --
def find(args):
    a = ["--days", str(args.days), "--max", str(args.max)]
    if args.import_file:
        a += ["--import", args.import_file]
    if args.offline:
        a.append("--offline")
    if args.json:
        a.append("--json")
    a += [] if C.site_on("linkedin") else ["--no-firecrawl", "--no-linkedin-guest"]
    a += [] if any(C.site_on(s) for s in ("greenhouse", "ashby", "lever")) else ["--no-ats"]
    # what is not given here find_jobs.py takes from the plan by itself: remote only stays remote only
    for x in args.place or (["Anywhere"] if args.any_location else []):
        a += ["--place", x]
    a += ["--way", args.way] if args.way else []
    code, so, se = tool("find_jobs.py", *a, timeout=1800, env={"APPLYJET_JOBS": JOBS})
    sys.stderr.write(se[-2000:] if se else "")
    print(so.rstrip())
    return 0 if code == 0 else 1


@tracker.locked()
def shortlist(args):
    path = os.path.join(JOBS, "candidates.json")
    if not os.path.exists(path):
        out(args, dict(added=[], error="no jobs/candidates.json: run `python tools/applyjet.py find` first"), "no jobs/candidates.json: run `python tools/applyjet.py find` first")
        return 1
    jobs = json.load(open(path, encoding="utf-8"))
    d = tracker.load(); added, skipped, me = [], [], world.me()
    for j in jobs:
        if len(added) >= args.top:
            break
        if tracker.find_dup(d, j["company"], j["title"]):
            skipped.append(dict(company=j["company"], title=j["title"], why="already tracked")); continue
        real_flags = [f for f in j.get("flags", []) if not f.startswith("tracked as")]
        if real_flags and not args.include_flagged:
            skipped.append(dict(company=j["company"], title=j["title"], why=", ".join(real_flags))); continue
        k = tracker.slug(j["company"], j["title"])
        while k in d:
            k += "-2"
        d[k] = dict(company=j["company"], role=j["title"], link=j.get("url"), location=j.get("location", ""),
                    source=j.get("source", ""), status="shortlisted", priority="high" if j.get("top_tier") else "med",
                    notes=("posted " + j["posted"]) if j.get("posted") else "")
        known = {f: j[f] for f in WHERE if f in j} or where_fields(d[k], me)
        d[k].update({f: v for f, v in known.items() if v})
        d[k]["stage"] = tracker.stage_of(d[k], k)[0]; d[k]["updated"] = tracker.today().isoformat()
        added.append(k)
    tracker.save(d)
    out(args, dict(added=added, skipped=skipped[:30]),
        f"shortlisted {len(added)}: " + ", ".join(added) + (f"\nskipped {len(skipped)} (flags or already tracked)" if skipped else ""))
    return 0


# ---------------------------------------------------------- open check, jd --
WHERE = ("way", "remote_in", "marks")


def where_fields(x, me=None):
    """What is noted on a job when it is found and again when its posting is read. For showing, filtering and counting only: every check
    asks tools/world.py again. None = nothing to say."""
    r = world.fits(x, me or world.me())
    return {k: r[k] or None for k in WHERE}


def location_in(text):
    """The place of a posting that says it in a line of its own ("Location: Berlin, Germany"), else ""."""
    for m in re.finditer(r"^[\s*#>•-]*(?:job |work |office |primary )?locations?\**\s*[:–-]\s*(.{2,150})$", text, re.I | re.M):
        said = m[1].strip(" *_\t.")
        if any(p["cc"] or p["area"] or p["maybe"] for p in world.place_of(said)) or re.search(r"\b(remote|hybrid)\b", said, re.I):
            return said
    return ""


def open_check_cmd(args):
    import open_check
    company = args.company
    if args.id and not company:
        company = (tracker.load().get(args.id) or {}).get("company")
    r = open_check.check(args.url, args.timeout, company)
    if args.id:
        with tracker.locked():
            d = tracker.load()
            if args.id in d:
                x = d[args.id]
                x["open_check"], x["open_checked"], x["open_reason"] = r["status"], tracker.today().isoformat(), r["reason"][:200]
                if r["status"] == "closed" and x.get("status") in ("shortlisted", "tailored") and not x.get("sending"):
                    tracker.transition(d, args.id, "closed", note="open-check: " + r["reason"][:100])
                x["stage"] = tracker.stage_of(x, args.id)[0]; x["updated"] = tracker.today().isoformat()
                tracker.save(d); r["recorded"] = args.id
            else:
                r["recorded"] = f"no such doc: {args.id}"
    out(args, r, f"{r['status'].upper()}: {r['reason']} [{r['method']}]")
    return open_check.EXIT[r["status"]]


def advert_name(doc_id, company, role):
    """The file for the advert of a job, jd_<Company>_<Role>.txt. Each job has its own: two jobs with the same name at one company would write over
    each other, and the first one would then be judged by the advert of the second. So the next one gets _2, and a job that reads its advert again
    keeps its file."""
    stem = "jd_" + co_name(company) + (("_" + co_name(role)[:60]) if role else "")  # a long name does not fit into a path on Windows
    names = {k: os.path.basename(str(x.get("jd_file") or "").replace("\\", "/")) for k, x in tracker.load().items()}
    own, taken = names.pop(doc_id, ""), {n.lower() for n in names.values()}      # Windows and the Mac do not tell A from a
    if re.fullmatch(re.escape(stem) + r"(?:_\d+)?\.txt", own) and own.lower() not in taken:
        return own
    n = next(n for n in range(1, len(taken) + 2) if f"{stem}{f'_{n}' if n > 1 else ''}.txt".lower() not in taken)
    return f"{stem}{f'_{n}' if n > 1 else ''}.txt"


def jd(args):
    rec = tracker.load().get(args.id) if args.id else None
    company = args.company or (rec or {}).get("company")
    if not company:
        m = re.search(r"(?:greenhouse\.io|lever\.co|ashbyhq\.com)/([\w-]+)|https?://(?:www\.|careers\.|jobs\.)?([\w-]+)\.", args.url or "")
        company = (m.group(1) or m.group(2)) if m else "Company"
    named = args.id, company.split(" (")[0], args.role or (rec or {}).get("role")
    if not (args.url or args.from_file):
        out(args, dict(ok=False, error="give a job URL or --from-file"), "give a job URL or --from-file"); return 1
    new = os.path.join(JOBS, f"jd_{os.getpid()}-{time.monotonic_ns()}.new")
    a = ([args.url] if args.url else []) + ["--out", new] + (["--from-file", args.from_file] if args.from_file else []) + (["--whole"] if args.whole else []) \
        + (["--take", args.take] if args.take else [])
    code, so, se = tool("jd_fetch.py", *a, timeout=180)
    ok = code == 0 and os.path.exists(new)
    left = [x for x in se.splitlines() if x.startswith(("LEFT OUT ", "  now "))]
    text = open(new, encoding="utf-8").read() if ok else ""
    title = {x for x in re.findall(r"[^\W\d_]{2,}", str(named[2] or "").lower()) if x not in ("and", "of", "the", "in", "for")}
    if ok and 2 * len(title & set(re.findall(r"[^\W\d_]{2,}", text.lower()))) < len(title):
        left.append(f'NOT SURE: the words of the title "{named[2]}" do not stand in this text. Is it the advert of another job, or a page around it?')
    data = dict(ok=ok, file=None, words=len(text.split()), begins=" / ".join(x.strip() for x in text.splitlines() if x.strip())[:160], left_out=left,
                error=None if ok else (se.strip().splitlines() or ["fetch failed"])[-1])
    with tracker.locked():                                 # the name is chosen now: loading takes minutes, and another job may have got it by then
        path = os.path.join(JOBS, advert_name(*named))
        data["file"] = rel(path)
        if ok:
            ws.replace(new, path)
        elif os.path.exists(new):
            os.remove(new)
        if ok and args.id:
            row = {**(tracker.load().get(args.id) or {}), "jd_file": rel(path)}
            if not str(row.get("location") or "").strip():
                row["location"] = location_in(world.job_of(row)["text"])
            data["recorded"] = record(args.id, jd_file=row["jd_file"], **({"location": row["location"]} if row["location"] else {}), **where_fields(row))
    if any(x.startswith("LEFT OUT ") for x in left):
        left = [*left, "Does something of it belong to this advert? Run it again with --take and the names of all its parts, or with --whole for the whole page."]
    out(args, data, "\n".join([f"saved {data['file']} ({data['words']} words): {data['begins']} ...", *left]) if ok else "JD NOT SAVED: " + data["error"])
    return 0 if ok else 1


def projects(args):
    a = [args.jd] + (["--check", args.check] if args.check else []) + (["--json"] if args.json else [])
    code, so, se = tool("pick_projects.py", *a)
    print(so.rstrip() or se.rstrip())
    return code if code is not None else 1


# ------------------------------------------------------------- build, letter --
def build(args):
    job = (tracker.load().get(args.id) or {}) if args.id else {}
    kws = args.keywords or job.get("keywords")
    # accept "Name", "Name.md" or "resumes_md/Name.md": the builder wants the bare name
    name = os.path.basename(args.md_name.replace("\\", "/"))
    name = name[:-3] if name.lower().endswith(".md") else name
    md = C.home("resumes_md", name + ".md")
    if not os.path.exists(md):
        out(args, dict(ok=False, error=f"{rel(md)} not found"), f"BUILD FAILED: {rel(md)} not found")
        return 1
    code, so, se = tool("md2docx_v7.py", name, args.code, *([kws] if kws else []), *for_names(job))
    m = re.search(r"^(.*?\.docx)", so.strip(), re.M)
    ok = code == 0 and m is not None
    data = dict(ok=ok, md=rel(md), docx=rel(m.group(1)) if m else None, report=so.strip(), error=None if ok else se.strip()[-400:])
    if ok and args.id:
        data["recorded"] = record(args.id, resume_md=rel(md), resume=data["docx"], resume_code=args.code,
                                  gates_passed=None, gated_at=None, approved=None)
    out(args, data, so.strip() if ok else "BUILD FAILED: " + (se.strip()[-400:] or so))
    return 0 if ok else 1


def for_names(job):
    """What the Word builders need of the job: company and role (an own file name may use them, setting resume.file_name), the paper of its
    country, and if the resume may say that the person would move there."""
    if not job:
        return []
    me = world.me()
    return [a for k in ("company", "role") if job.get(k) for a in (f"--{k}", str(job[k]))] + \
        ["--page", world.paper(job, me)] + (["--relocate"] if world.relocates(job, me) else [])


def letter_words(text):
    """Words in the letter body: no header block (contact details), greeting or sign-off."""
    blocks = [b for b in re.split(r"\n\s*\n", re.sub(r"\*\*|^#+\s*", "", text, flags=re.M).strip()) if b.strip()]
    if blocks and re.search(r"@|\+\d{2,}|linkedin\.com|https?://", blocks[0]):
        blocks = blocks[1:]
    body = []
    for b in blocks:
        first = b.strip().splitlines()[0].lower()
        if first.startswith(("best regards", "kind regards", "regards", "sincerely", "yours", "thank you,", "many thanks")):
            break
        if re.match(r"^(dear|hello|hi)\b", first) and len(b.split()) <= 6:
            continue
        body.append(b)
    return len(" ".join(body).split())


def letter(args):
    md = absp(args.md)
    if not os.path.exists(md):
        out(args, dict(ok=False, error=f"{args.md} not found"), f"LETTER FAILED: {args.md} not found")
        return 1
    text = open(md, encoding="utf-8").read()
    n = letter_words(text)
    hc, hs, _ = tool("humanize_check.py", md)
    # a letter is written in the first person: the resume-only 'uses "I"' rule does not apply
    issues = [l.strip(" -") for l in hs.splitlines()[1:] if l.strip() and 'uses "I"' not in l]
    problems = []
    if not LETTER_WORDS[0] <= n <= LETTER_WORDS[1]:
        problems.append(f"{n} body words (need {LETTER_WORDS[0]}-{LETTER_WORDS[1]})")
    if issues:
        problems.append("humanise check: " + "; ".join(issues)[:300])
    if private_words(text):
        problems.append("words about work permission, such as visa or work permit (never in a letter)")
    if problems:
        out(args, dict(ok=False, words=n, problems=problems), "LETTER NOT BUILT: " + "; ".join(problems))
        return 1
    code, so, se = tool("letter2docx.py", md, args.code, *for_names((tracker.load().get(args.id) or {}) if args.id else {}))
    final = so.strip().splitlines()[-1] if code == 0 and so.strip() else None
    if not final or not os.path.exists(final):
        out(args, dict(ok=False, error=se.strip()[-300:]), "LETTER FAILED: " + se.strip()[-300:])
        return 1
    status, detail = gate_people([md, final], args.id)
    if status == "FAIL":
        out(args, dict(ok=False, words=n, docx=rel(final), problems=[detail]), f"LETTER NOT READY: {rel(final)}: {detail}")
        return 1
    data = dict(ok=True, words=n, docx=rel(final))
    if args.id:
        approved = (tracker.load().get(args.id) or {}).get("approved")  # the checks above are the gates of the letter
        more = {"approved": {**approved, "letter": tracker.fingerprint({"letter": rel(final)})["letter"]}} if approved else {}
        data["recorded"] = record(args.id, letter=rel(final), letter_needed=True, **more)
    out(args, data, f"{rel(final)}  ({n} words, humanise clean)")
    return 0


# -------------------------------------------------------------------- gates --
BANNED = re.compile(r"\bvisa\b|\bstamp ?[0-6] ?[a-z]?\b|work permit|work authori[sz]ation|date of birth|\bd\.o\.b\b|"
                    r"\bnationality\b|marital status|\bmarried\b", re.I)


def private_words(text):
    """The first words about work permission or citizenship of any country, and the private notes of "Right to work", in a text (tools/guard.py)."""
    import guard
    return [x for x in (guard.permission_in(text), *guard.notes_in(text)) if x]


def docx_text(path):
    import docx
    d = docx.Document(path)
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts += [c.text for c in row.cells]
    return "\n".join(parts), d.core_properties


def gate_clean(docx_path, profile_name):
    """Hard rules checked on the final file: no visa, work permit or personal data, no banned employer name, no em dashes, clean metadata."""
    try:
        text, cp = docx_text(docx_path)
    except Exception as e:
        return "FAIL", f"cannot read .docx: {e}", "FAIL", "cannot read"
    bad = sorted({w.lower() for w in [*(m.group(0) for m in BANNED.finditer(text)), *private_words(text)]})
    try:
        import profile as P
        bad += [f"employer name '{n}' (profile employer_naming says never)" for n in P.never_names()
                if re.search(rf"\b{re.escape(n)}\b", text, re.I)]
    except Exception:
        pass
    dashes = text.count("\u2014")
    c_status = "FAIL" if bad or dashes else "PASS"
    c_detail = ("found: " + ", ".join(bad) if bad else "") + (f" {dashes} em dash(es)" if dashes else "") or "no visa, work permit or personal data, no banned employer name, no em dashes"
    import zipfile
    try:
        app = re.search(r"<Application>([^<]*)</Application>", zipfile.ZipFile(docx_path).read("docProps/app.xml").decode("utf-8", "ignore"))
        app = app.group(1) if app else ""
    except Exception:
        app = ""
    issues = []
    if not cp.author or cp.author.lower() in ("python-docx", "un-named"):
        issues.append(f"author '{cp.author}'")
    if profile_name and cp.author and cp.author.strip().lower() != profile_name.strip().lower():
        issues.append(f"author '{cp.author}' is not '{profile_name}'")
    if cp.comments:
        issues.append("comments not empty")
    if re.search(r"python|docx|script|claude|gpt|openai|gemini", (cp.comments or "") + (cp.keywords or "") + app, re.I):
        issues.append("tool name in metadata")
    if app and app != "Microsoft Office Word":
        issues.append(f"application '{app}'")
    return c_status, c_detail, ("FAIL" if issues else "PASS"), ("; ".join(issues) or f"author {cp.author}, app {app or '-'}")


def gate_people(files, app_id=None):
    """Nothing of another person in these papers (tools/guard.py). The owner's own papers need it as soon as there is a client."""
    me = C.client() == "me"
    if me and not any(c != "me" and not tracker.ws.example(c) for c in tracker.ws.records()):
        return "SKIP", "there are no clients"
    code, so, se = tool("guard.py", "check", *files, *(["--job", app_id] if app_id and not me else []), "--json")
    try:
        r = json.loads(so)
        bad = [f"{f['file']}: {x}" for f in r["files"] for x in f["others" if me else "problems"]]
        return ("PASS", "nobody else's details" if me else "only this client's details") if not bad and (me or r["ok"]) else (
            "FAIL", "; ".join(bad)[:400] or "not clean")
    except (ValueError, KeyError, TypeError):
        return "FAIL", "the check for other people's details did not run: " + (se or so).strip()[-160:]


SCORES_HEADER = ["Job", "ATS score", "Technical", "Abilities", "Other", "Title", "Date", "Resume", "Notes"]


def scores_append(rec, r, docx_rel, ok):
    """One row per gate run in data/scores.csv, in the header format (AGENTS.md step 13)."""
    import csv
    path = os.environ.get("APPLYJET_SCORES") or os.path.join(ROOT, "data", "scores.csv")  # --client sets the variable

    def part(k):
        x = r.get(k) or {}
        pct = x.get("pct")
        hit, tot = x.get("got"), x.get("total")
        return "" if pct is None else f"{pct}%" + (f" ({hit}/{tot})" if hit is not None and tot else "")
    title = r.get("title") or {}
    row = [f"{rec.get('company') or '?'} - {rec.get('role') or '?'}", f"{r.get('overall')}%", part("technical"),
           part("abilities"), part("other"), "100%" if title.get("in_cv") else "0%",
           tracker.today().isoformat(), docx_rel, "ATS Hound via applyjet gates; GATES " + ("PASS" if ok else "FAIL")]
    new = not os.path.exists(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        if new:
            w.writerow(SCORES_HEADER)
        w.writerow(row)
    return rel(path)


def gates(args):
    md, jd_p, dx = absp(args.md), absp(args.jd), absp(args.docx)
    lim, rows = C.limits(), []

    def add(gate, status, detail, required=True):
        rows.append(dict(gate=gate, status=status, detail=detail, required=required))

    for p in (md, jd_p, dx):
        if not os.path.exists(p):
            out(args, dict(ok=False, error=f"not found: {p}"), f"GATES: FAIL (not found: {p})")
            return 1
    rec = tracker.load().get(args.id) if args.id else None
    approved = tracker.fingerprint({**(rec or {}), "resume": rel(dx)})  # taken before the checks: a later change is not approved
    kws = args.keywords or (rec or {}).get("keywords") or ""
    title = args.title or ((rec or {}).get("role") or "")

    # 1 humanise
    code, so, _ = tool("humanize_check.py", md, *([kws] if kws else []))
    add("humanise", "PASS" if code == 0 else "FAIL", " ".join(l.strip(" -") for l in so.strip().splitlines())[:160])
    # 2 keywords (95% of the 25 JD keywords, a setting). A tracked job (--id) must have them recorded.
    if kws:
        code, so, _ = tool("keyword_score.py", "score", md, kws)
        m = re.search(r"score (\d+)%", so)
        pct = int(m.group(1)) if m else 0
        add("keywords", "PASS" if pct >= lim["keywords"] else "FAIL", so.strip()[:160]
            + (f" (at least {lim['keywords']:g}%)" if C.is_changed("resume.limits.keywords") else ""), required=True)
    elif args.id:
        add("keywords", "FAIL", f"no keywords recorded on {args.id}: `python tools/keyword_score.py extract {rel(jd_p)}`, "
            f"then `python tools/applyjet.py set {args.id} \"keywords=k1,k2,...\"`", required=True)
    else:
        add("keywords", "SKIP", "no --keywords given (a check run without --id)", required=False)
    # 3 project relevance
    code, so, _ = tool("pick_projects.py", jd_p, "--check", md)
    flags = [l.strip()[6:] for l in so.splitlines() if l.strip().startswith("FLAG:")]
    add("projects", "PASS" if code == 0 else "FAIL", "PROJECT CHECK: clean" if code == 0 else "; ".join(flags)[:200] or so.strip()[-160:])
    # 4 ATS Hound on the final .docx
    code, so, se = tool("ats_hound.py", dx, jd_p, "--json")
    ats = None
    ats_report = None
    try:
        r = json.loads(so); ats = r.get("overall"); ats_report = r
        aim = f", aim {lim['aim']:g}" if C.is_changed("resume.limits") else ""
        with open(jd_p, encoding="utf-8", errors="replace") as f:
            n = len(f.read().split())
        add("ats_hound", "PASS" if ats is not None and ats >= lim["ats"] else "FAIL",
            f"{ats}% (gate {lim['ats']:g}{aim}) tech {r['technical']['pct']}% abil {r['abilities']['pct']}% other {r['other']['pct']}% title {r['title']['in_cv']}, "
            f"advert {n} words" + (", which is short: check that it is the whole ad" if n < C.SHORT_ADVERT else ""))
    except (ValueError, KeyError, TypeError):
        add("ats_hound", "FAIL", (se or so).strip()[-200:])
    # 5 page count (LibreOffice) and 6 page fill (Word, Windows only)
    pages_ok = None
    if soffice():
        code, so, se = tool("pagecount.py", dx, timeout=300)
        n = re.search(r"(\d+) page\(s\)", so)  # its exit code only knows the usual limit of 2 pages
        pages_ok = int(n.group(1)) <= lim["pages"] if n else None
        if n is None:  # no fault of the resume
            add("pages", "SKIP", ((se or so).strip().splitlines() or ["the pages could not be counted"])[-1][:240], required=True)
        else:
            add("pages", "PASS" if pages_ok else "FAIL", so.strip()[:120] + f" (max {lim['pages']:g})")
    else:
        add("pages", "SKIP", "LibreOffice not installed", required=True)
    if word_ok() and os.path.exists(os.path.join(TOOLS, "page_fill.py")):
        pdf = os.path.splitext(dx)[0] + ".pdf"
        had_pdf = os.path.exists(pdf)
        code, so, se = tool("page_fill.py", dx, timeout=300)
        if not had_pdf and os.path.exists(pdf):
            os.remove(pdf)  # v8 section 16: deliver the .docx only
        detail = " | ".join(l for l in so.splitlines() if l.startswith(("PAGES", "SPLIT", "PAGE 1 GAP", "RESULT")))
        add("page_fill", "PASS" if code == 0 else "FAIL", detail[:200] or se.strip()[-160:], required=False)
        n = re.search(r"^PAGES: (\d+)", so, re.M)
        if pages_ok is None and n and int(n.group(1)) <= lim["pages"]:
            fits = f"{lim['pages']:g} page{'s or fewer' if lim['pages'] != 1 else ''}"
            rows[[r["gate"] for r in rows].index("pages")].update(status="PASS", detail=f"{fits} (Word export via page_fill)")
    else:
        add("page_fill", "SKIP", "needs Windows + Word + pywin32 + pymupdf", required=False)
    # 7 CV Forge audit
    if os.path.exists(os.path.join(TOOLS, "resume_audit.py")):
        a = [dx, "--jd", jd_p, "--json"] + (["--title", title] if title else [])
        code, so, se = tool("resume_audit.py", *a)
        try:
            r = json.loads(so)
            flags_, score, note = list(r["red_flags"]), r["score"], ""
            # the resume prompt prints designations, not official titles, on the resume; the
            # audit's older "official titles" red flag (-5 truth points) is superseded. Official titles go in forms.
            old_title = [f for f in flags_ if f.startswith("None of the official job titles appear")]
            if old_title:
                flags_ = [f for f in flags_ if f not in old_title]
                score, note = score + 5, " (official-title flag ignored: v8 designations rule)"
            # red flags (raised seniority, a dropped Intern, bracket headings, unconfirmed numbers, personal data,
            # first person) are hard rules: a required gate. Only the score is optional (WARN).
            add("red_flags", "FAIL" if flags_ else "PASS", "; ".join(flags_)[:300] if flags_ else
                "no seniority, title, truth or personal-data red flags", required=True)
            add("audit", "PASS" if score >= AUDIT_GATE else "FAIL", f"{score}/100 (aim {AUDIT_GATE}){note}", required=False)
        except (ValueError, KeyError):
            add("red_flags", "FAIL", "audit did not run: " + (se or so).strip()[-160:], required=True)
            add("audit", "FAIL", (se or so).strip()[-160:], required=False)
    else:
        add("red_flags", "FAIL", "tools/resume_audit.py not present (required for the red-flag gate)", required=True)
        add("audit", "SKIP", "tools/resume_audit.py not present", required=False)
    # 8 clean text and 9 metadata
    cs, cd, ms, mdt = gate_clean(dx, profile_author())
    add("clean_text", cs, cd)
    add("metadata", ms, mdt)
    # the job itself: place, way of working, right to work, language and pay, with this posting (tools/world.py)
    if args.id:
        with open(jd_p, encoding="utf-8", errors="replace") as f:
            fit = world.fits({"title": (rec or {}).get("role"), "location": (rec or {}).get("location"), "text": f.read()}, world.me())
        add("where", "PASS" if fit["ok"] else "FAIL", ("; ".join(fit["marks"]) or "a chosen place, and nothing against it")
            + ("" if fit["ok"] else ". Not a fault of the resume: leave the job out, or correct its place or the plan")
            + (". Only a person may send it" if fit["ok"] and not fit["send"] else ""))
    else:
        add("where", "SKIP", "no --id given: the place of the job is not known", required=False)
    # 10 as soon as there are clients: nobody else's name, contact details or facts, in the letter too
    status, detail = gate_people([md, dx] + [absp(p) for p in [(rec or {}).get("letter")] if p and os.path.exists(absp(p))], args.id)
    if status != "SKIP":
        add("people", status, detail)

    # Optional gates (page_fill, audit) never block: a FAIL there is shown as WARN, to read and fix where true facts
    # allow. Only required gates decide GATES: PASS (AGENTS.md section 7).
    for r in rows:
        if not r["required"] and r["status"] == "FAIL":
            r["status"] = "WARN"
    ok = all(r["status"] == "PASS" or (not r["required"] and r["status"] in ("SKIP", "WARN")) for r in rows)
    data = dict(ok=ok, md=rel(md), jd=rel(jd_p), docx=rel(dx), ats_score=ats, limits=lim, gates=rows)
    if args.id:
        data["recorded"] = record(args.id, ok, gates={r["gate"]: r["status"] for r in rows}, gates_passed=ok, approved=approved if ok else None,
                                  gated_at=dt.datetime.now().astimezone().replace(microsecond=0).isoformat(),
                                  ats_score=int(ats) if ats is not None else None,
                                  resume_md=rel(md), jd_file=rel(jd_p), resume=rel(dx))
        if ats_report is not None:
            data["scores_csv"] = scores_append(rec or {}, ats_report, rel(dx), ok)
    lines = [f"{'GATE':12} {'RESULT':6} DETAIL"] + [f"{r['gate']:12} {r['status']:6} {r['detail']}" for r in rows]
    warn = [r["gate"] for r in rows if r["status"] == "WARN"]
    lines.append(f"\nGATES: {'PASS' if ok else 'FAIL'}" + ("" if ok else " (fix the FAIL rows; true facts only)")
                 + (f"\noptional WARN: {', '.join(warn)} (not required; read the detail and fix it if true facts allow)" if warn else ""))
    out(args, data, "\n".join(lines))
    return 0 if ok else 1


# ----------------------------------------------------- log, set, next, due --
def schedule_now():
    """(effective schedule, decision) or (None, None) when tools/run_schedule.py cannot be used."""
    try:
        import run_schedule as RS
        sch = RS.effective()[0]
        return sch, RS.decide(tracker.load(), sch)
    except Exception as e:
        print(f"warning: schedule not read ({e})", file=sys.stderr)
        return None, None


def as_the_mode_says(doc_id, stage, step, hint, sch=None, why=""):
    """The next step of a job, but not `apply` when the schedule is in prepare mode (or can't be read): then a person presses Submit.
    why: what the person should know about its place or the right to work."""
    if step != "apply" or (sch or schedule_now()[0] or {}).get("mode") == "auto_submit":
        return stage, step, hint
    return stage, "ready_to_submit", (f"prepare mode: never submit. Check the files and answers, then hand it to the candidate: "
                                      f"`python tools/applyjet.py set {doc_id} \"handoff=READY_TO_SUBMIT: prepare mode, {why + ', ' if why else ''}<portal and answers>\"`")


@tracker.locked()
def hand_over(whys):
    """Jobs that are ready, but only a person may send them ({id: why}), get the mark for the person. -> all applications."""
    d = tracker.load()
    for k, why in whys.items():
        x = d.get(k) or {}
        if tracker.stage_of(x, k)[1] == "apply":
            x["handoff"] = f"READY_TO_SUBMIT: {why}"
            x["stage"] = tracker.stage_of(x, k)[0]; x["updated"] = tracker.today().isoformat()
    tracker.save(d)
    return d


@tracker.locked()
def log(args):
    d = tracker.load()
    msg = "" if args.self_applied or args.force else tracker.needs_self(d, args.id, args.status)
    if msg:
        out(args, dict(ok=False, message=msg), msg)
        return 1
    ok, msg = tracker.transition(d, args.id, args.status, note=args.note, force=args.force,
                                 self_applied=args.self_applied, score=args.score, date=args.date)
    if ok:
        tracker.save(d)
    x = d.get(args.id) or {}
    stage, step, hint = as_the_mode_says(args.id, *tracker.stage_of(x, args.id)) if x else (None, None, None)
    out(args, dict(ok=ok, message=msg, stage=stage, next_step=step, hint=hint), msg + (f"\nnext: {step}: {hint}" if ok and step else ""))
    return 0 if ok else 1


@tracker.locked()
def set_cmd(args):
    d = tracker.load()
    x = d.get(args.id)
    if x is None:
        out(args, dict(ok=False, error=f"no such doc: {args.id}"), f"no such doc: {args.id}"); return 1
    for pair in args.pairs:
        k, _, v = pair.partition("=")
        if k == "status" or not (k in tracker.SCHEMA or k.startswith("custom.")):
            out(args, dict(ok=False, error=f"cannot set {k!r}"), f"cannot set {k!r} (unknown field, or status: use log)"); return 1
        err = tracker.set_field(x, k, v)
        if err:
            out(args, dict(ok=False, error=err), err); return 1
    if x.get("marks") is not None or x.get("jd_file"):  # noted before: what was corrected counts now
        if {p.partition("=")[0] for p in args.pairs} & {"location", "role", "jd", "jd_file"}:
            for k, v in where_fields(x).items():
                x.update({k: v}) if v else x.pop(k, None)
    x["stage"] = tracker.stage_of(x, args.id)[0]; x["updated"] = tracker.today().isoformat()
    tracker.save(d)
    stage, step, hint = as_the_mode_says(args.id, *tracker.stage_of(x, args.id))
    out(args, dict(ok=True, stage=stage, next_step=step, hint=hint), f"set {args.id}; next: {step or '-'}: {hint}")
    return 0


PRE_APPLY = {"open-check", "open-check-manual", "jd", "evaluate", "keywords", "write", "build", "gates", "fix-resume",
             "letter", "apply", "ready_to_submit"}


def next_cmd(args):
    d = tracker.load()
    rows, only_these = tracker.actionable(d), [x for x in re.split(r"[,\s]+", " ".join(args.only or [])) if x]
    unknown = [x for x in only_these if x not in d]
    if unknown:
        out(args, dict(ok=False, error=f"no such job: {', '.join(unknown)}"), f"NEXT: no such job: {', '.join(unknown)}")
        return 1
    if only_these:
        rows = [r for r in rows if r["id"] in only_these]
    stop = C.why_not()  # a client who is paused, has ended or has not agreed: follow the results, start nothing new
    if stop:
        rows = [r for r in rows if r["step"] not in PRE_APPLY]
        if not rows:
            out(args, dict(next=None, stopped=True, reason=stop, queue=0), f"NEXT: stopped: {stop}. No new work for {C.client()}.")
            return 0
    sch, dec = (None, None) if args.ignore_schedule else schedule_now()
    mode = sch or schedule_now()[0] or {"mode": "prepare"}  # --ignore-schedule is about the hours and targets, not about who sends and where
    filtered = []
    if "places" in mode:
        import run_schedule as RS
        keep, me = [], world.me(plan=mode)
        for r in rows:
            fits, why = RS.job_ok(d[r["id"]], sch or {}, me) if r["step"] in PRE_APPLY else (True, "")
            if fits:
                keep.append(r)
            else:
                filtered.append(dict(id=r["id"], company=r["company"], role=r["role"], why=why))
        rows = keep
        if dec and not dec["should_run_now"]:
            nxt = f" Next slot: {dec['next_slot']}." if dec.get("next_slot") else ""
            data = dict(next=None, stopped=True, reason=dec["reason"], schedule=dec, queue=len(rows), filtered=filtered)
            out(args, data, f"NEXT: stopped by the schedule: {dec['reason']} ({dec['local_time']}).{nxt} "
                            f"{len(rows)} jobs wait. `next --ignore-schedule` only when the candidate asks.")
            return 0
    only = {r["id"]: world.fits(d[r["id"]], me) for r in rows if r["step"] == "apply"} if "places" in mode else {}
    only = {k: f["why"] for k, f in only.items() if not f["send"]}  # ready, but only a person may send these
    if only and mode.get("mode") == "auto_submit":
        d, rows = hand_over(only), [r for r in rows if r["id"] not in only]
    for r in rows:
        _, r["step"], r["hint"] = as_the_mode_says(r["id"], None, r["step"], r["hint"], mode, only.get(r["id"], ""))
    handoffs = [dict(id=k, company=x.get("company"), role=x.get("role"), handoff=x.get("handoff") or tracker.unsure(x["sending"]), link=x.get("link"))
                for k, x in d.items() if (x.get("handoff") or x.get("sending")) and x.get("status") not in tracker.TERMINAL
                and x.get("status") not in ("applied", "interview", "offer")]
    hand_txt = "".join(f"\nHUMAN: {h['id']} ({h['company']} | {h['role']}): {h['handoff']} {h['link'] or ''}".rstrip()
                       for h in handoffs)
    counts, follow = {}, C.follow_days()
    for k, x in d.items():
        stage = tracker.stage_of(x, k, follow)[0]
        counts[stage] = counts.get(stage, 0) + 1
    out_txt = "\n" + f"{len(filtered)} left out by the plan: " + "; ".join(f"{f['id']} ({f['why']})" for f in filtered[:8]) + (
        " ..." if len(filtered) > 8 else "") if filtered else ""
    if not rows:
        data = dict(next=None, queue=0, counts=counts, handoffs=handoffs, filtered=filtered,
                    hint="nothing to do: `python tools/applyjet.py find` then `python tools/applyjet.py shortlist`, or `python tools/applyjet.py gmail` for replies")
        out(args, data, "NEXT: nothing waiting among these jobs. `python tools/applyjet.py next` shows the others." + hand_txt + out_txt if only_these else
            "NEXT: nothing waiting. Run `python tools/applyjet.py find` then `python tools/applyjet.py shortlist`; `python tools/applyjet.py gmail` for replies."
            + hand_txt + out_txt)
        return 0
    show = rows[: args.limit] if args.all else rows[:1]
    data = dict(next=rows[0], queue=len(rows), counts=counts, jobs=show if args.all else None, handoffs=handoffs,
                filtered=filtered, schedule=dec)
    lines = []
    for r in show:
        lines.append(f"NEXT: {r['id']} ({r['company']} | {r['role']})  stage={r['stage']}  step={r['step']}")
        lines.append(f"  do: {r['hint']}")
    lines.append(f"\n{len(rows)} actionable; stages: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    if handoffs:
        lines.append(f"{len(handoffs)} handed to the human:" + hand_txt)
    if filtered:
        lines.append(out_txt.strip())
    if dec:
        lines.append(f"schedule: {dec['mode']} mode, {dec['applied_today']} applied today"
                     + (f", {dec['left_today']} left today" if dec.get("left_today") is not None else "")
                     + (f", at most {dec['run_limit']} more this run" if dec.get("run_limit") is not None else ""))
    out(args, data, "\n".join(lines))
    return 0


def due(args):
    t = tracker.today().isoformat()
    rows = [dict(id=k, company=x.get("company"), role=x.get("role"), follow_up=x.get("follow_up"))
            for k, x in tracker.load().items()
            if tracker.stage_of(x, k)[1] == "followup"]
    out(args, rows, "\n".join(f"{r['follow_up']}  {r['company']} | {r['role']}  ({r['id']})" for r in rows) or "no follow-ups due")
    return 0


def apply_cmd(args):
    if args.submit:
        import apply_form
        why = apply_form.not_now()  # apply_form.py asks this again, with all that concerns the job, also directly before the click
        if why:
            print(tracker.for_client(f"SUBMIT REFUSED: {'; '.join(why)}. Dry run only. To hand the job to the candidate: "
                                     f"`python tools/applyjet.py set {args.id} \"handoff=READY_TO_SUBMIT: <why>\"`"))
            return 7
    a = ["--id", args.id] + (["--submit"] if args.submit else []) + (["--headed"] if args.headed else []) + \
        (["--wait-human", str(args.wait_human)] if args.wait_human else []) + (["--json"] if args.json else []) + \
        (["--worker", args.worker] if args.worker else [])
    path = os.path.join(TOOLS, "apply_form.py")
    r = subprocess.run([sys.executable, path, *a], cwd=ROOT)
    return r.returncode


def gmail(args):
    a = ["--days", str(args.days)] + (["--messages", args.messages] if args.messages else []) + \
        (["--apply"] if args.apply else []) + (["--json"] if args.json else []) + [x for w in args.told for x in ("--is", w)]
    code, so, se = tool("gmail_scan.py", *a, timeout=600)
    if se.strip():
        sys.stderr.write(se)
    print(so.rstrip())
    return 0 if code == 0 else 1


def schedule_cmd(args):
    import run_schedule as RS
    docs, notes = None, []
    if args.from_json:
        try:
            docs = C.take(args.from_json, "settings")[0]  # every shape the dashboard's settings arrive in, and only this person's
        except C.ConfigError as e:
            out(args, dict(ok=False, error=str(e)), f"SCHEDULE NOT LOADED: {e}"); return 1
        path, probs = RS.save_local(docs)
        if probs:
            out(args, dict(ok=False, problems=probs), "SCHEDULE NOT LOADED: " + "; ".join(probs)); return 1
        if docs.whole and "schedule" not in docs and not os.path.exists(path):
            notes.append("NOTE: this list has no settings/schedule. Then no plan is saved in the dashboard, and the one of profile/candidate.json counts.")
    if args.now:
        os.environ["APPLYJET_NOW"] = args.now
    sch, src = RS.effective()
    now = RS.now_local(sch)
    if args.start_run:
        RS.start_run(now)
    dec = RS.decide(tracker.load(), sch, now)
    ctl, first = RS.cloud_control(), docs is not None and docs.whole and C.client() == "me"  # one runner for all: its switches are the owner's
    if first and not ctl:
        ctl = {k: (docs.get("cloud") or {}).get(k) or "" for k in RS.SEEN}
        notes.append("NOTE: this list has no settings/cloud_control. Then nobody has set the runner yet, and the standard counts: not paused, a daily "
                     "run at the first full hour of the plan, requests every hour.")
    if args.start_run or docs is None:
        ctl = None                                         # a run that is at work asks this: what a start by the clock does is no question any more
    cloud = RS.cloud_plan(ctl, now, sch=sch, own=RS.own_now(now, args.run)) if ctl else None
    data = dict(ok=True, schedule=sch, sources=src, **dec, utc=now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                **(dict(cloud=cloud) if cloud else {}))
    lines = [f"schedule ({' + '.join(src)}): {'on' if sch.get('enabled', True) else 'OFF'}, {sch.get('mode')} mode, "
             f"{sch.get('timezone')}, days {','.join(sch.get('days') or [])}, slots "
             + (", ".join(f"{x.get('start')}-{x.get('end')}" for x in sch.get("slots") or []) or "any time"),
             f"targets: {sch.get('daily_target')} a day, {sch.get('weekly_target') or '-'} a week, {sch.get('max_per_run')} per run; "
             f"min fit {sch.get('min_fit') or 0}; pause until {sch.get('pause_until') or '-'}",
             f"{RS.where_line(sch)}; job families: {', '.join(sch.get('job_families') or []) or 'any'}",
             f"now {dec['local_time']}: applied {dec['applied_today']} today, {dec['applied_this_week']} this week"
             + (f", {dec['applied_this_run']} this run" if dec.get("run_started") else ""),
             f"SHOULD RUN NOW: {'yes' if dec['should_run_now'] else 'no'} ({dec['reason']})"
             + (f"; left today {dec['left_today']}" if dec.get("left_today") is not None else "")
             + (f"; this run at most {dec['run_limit']}" if dec.get("run_limit") is not None else "")
             + (f"; next slot {dec['next_slot']}" if dec.get("next_slot") else ""), *notes]
    if cloud:
        does = {"full": "the full run", "requests": "only the waiting requests", "nothing": "nothing", "go on": "go on with the work"}
        lines.append(f"THIS START (cloud runner): {does[cloud['do']]}: {cloud['reason']}"
                     + ("" if cloud["notify"] else "; send no notification")
                     + (f"; the run that began on {cloud['stopped']} was stopped before its end" if cloud["stopped"] else "")
                     + f"; the time for settings/cloud is {data['utc']}")
    if cloud and first:
        w = data["writes"] = RS.cloud_writes(cloud, docs, data["utc"])
        before, idle = (f"db_write, ops {json.dumps(w[k], ensure_ascii=False)}" for k in ("before", "idle"))
        lines += {"full": [f"A start by the clock sends this BEFORE the work: {before}", "  It also does what waits in the collection requests: save it too."],
                  "requests": ["A start by the clock now reads the collection requests.", f"  Nothing waits there: send this and stop: {idle}",
                               f"  Something waits: send this BEFORE the work: {before}"],
                  "nothing": ["A start by the clock " + (f"sends this and stops: {idle}" if w["idle"] else "stops now and writes nothing.")],
                  "go on": ["Its first write was taken. Go on with the next step of your guide."]}[cloud["do"]]
        if ctl.get("running_since") in RS.own_starts() and cloud["do"] != "go on":
            lines.append(f"  Only when you are this run yourself, and sent that first write in this session: run this command again with --run {ctl['running_since']}")
        if w["before"]:
            RS.own_starts(data["utc"])
            lines += ["  Refused? Then another start was faster or a switch was changed: save settings again and run this command again.",
                      f"  Taken? Then this run is {data['utc']}: run this command later only with --run {data['utc']}"]
        if w["before"] or cloud["do"] == "go on":
            data["mail_from"], began = f"{RS.mail_from(docs, now):%Y/%m/%d}", data["utc"] if w["before"] else ctl["running_since"]
            lines.append(f"  Does this run read the mail, then from after:{data['mail_from']} on, and its last write (the heartbeat) also gets \"last_mail\": \"{began}\".")
            if not dec["should_run_now"]:
                lines.append("  The plan says no. That does not count for what the candidate asked for themselves (Run now, a request): do it all the same, "
                             f"with `next --ignore-schedule`, at most {dec.get('max_per_run') or 'as many jobs as the request says'}"
                             f"{' jobs' if dec.get('max_per_run') else ''}.")
    out(args, data, "\n".join(lines))
    return 0


def export_cmd(args):
    import export_crm
    a = (["--period", args.period] if args.period else []) + ["--format", args.format, "--datasets", args.datasets] + \
        (["--from", args.date_from] if args.date_from else []) + (["--to", args.date_to] if args.date_to else []) + \
        (["--auto"] if args.auto else []) + (["--out", args.out_dir] if args.out_dir else []) + (["--json"] if args.json else []) + \
        (["--for", args.for_app] if args.for_app else [])
    return export_crm.main(a)


# ---------------------------------------------------------------------- CLI --
def parser():
    common = C.add_client(argparse.ArgumentParser(add_help=False))
    common.add_argument("--json", action="store_true", help="machine-readable output")
    ap = argparse.ArgumentParser(prog="applyjet", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    C.add_client(ap).add_argument("--json", dest="gjson", action="store_true", help="machine-readable output (also after the command)")
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="command")

    def sp(name, fn, help_):
        p = sub.add_parser(name, parents=[common], help=help_); p.set_defaults(fn=fn); return p

    p = sp("doctor", doctor, "check the setup"); p.add_argument("--net", action="store_true", help="also test ATS API access")
    p = sp("find", find, "search for jobs -> jobs/candidates.json")
    p.add_argument("--days", type=int, default=7); p.add_argument("--max", type=int, default=40)
    p.add_argument("--import", dest="import_file"); p.add_argument("--offline", action="store_true")
    p.add_argument("--any-location", action="store_true", help="look everywhere, not only in the places of the plan")
    p.add_argument("--place", action="append", metavar="PLACE", help="look here instead, for example \"Berlin, Germany\" (may be repeated)")
    p.add_argument("--way", choices=["any", "onsite", "remote"], help="onsite: on-site or hybrid; remote: only remote jobs")
    p = sp("shortlist", shortlist, "add top candidates to the tracker")
    p.add_argument("--top", type=int, default=10); p.add_argument("--include-flagged", action="store_true")
    p = sp("open-check", open_check_cmd, "is the posting still open"); p.add_argument("url")
    p.add_argument("--id"); p.add_argument("--company"); p.add_argument("--timeout", type=float, default=15)
    p = sp("jd", jd, "save the job description"); p.add_argument("url", nargs="?")
    p.add_argument("--company"); p.add_argument("--role"); p.add_argument("--id"); p.add_argument("--from-file")
    p.add_argument("--whole", action="store_true", help="the file has every sentence of the advert, the advert is this short; nothing is left out")
    p.add_argument("--take", help="the parts of a saved answer that are the advert, by their names in the LEFT OUT lines: description,requirements")
    p = sp("projects", projects, "rank pool projects for a JD"); p.add_argument("jd"); p.add_argument("--check")
    p = sp("build", build, "build the resume .docx"); p.add_argument("md_name"); p.add_argument("code")
    p.add_argument("--keywords"); p.add_argument("--id")
    p = sp("gates", gates, "run every quality gate"); p.add_argument("md"); p.add_argument("jd"); p.add_argument("docx")
    p.add_argument("--keywords"); p.add_argument("--title"); p.add_argument("--id")
    p = sp("letter", letter, "build the cover letter .docx"); p.add_argument("md"); p.add_argument("code"); p.add_argument("--id")
    p = sp("log", log, "status change or stage fact"); p.add_argument("id"); p.add_argument("status")
    p.add_argument("--note"); p.add_argument("--score", type=float); p.add_argument("--date")
    p.add_argument("--force", action="store_true"); p.add_argument("--self", dest="self_applied", action="store_true")
    p = sp("set", set_cmd, "record fields on a job"); p.add_argument("id"); p.add_argument("pairs", nargs="+")
    p = sp("next", next_cmd, "next job and step (state machine)"); p.add_argument("--all", action="store_true")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--only", nargs="+", metavar="ID", help="only these jobs: their ids, as shortlist prints them")
    p.add_argument("--ignore-schedule", action="store_true", help="skip the schedule (only when the candidate asks)")
    p = sp("schedule", schedule_cmd, "effective schedule and should_run_now")
    p.add_argument("--from-json", help="the dashboard's settings/schedule, or its whole collection settings, saved as JSON -> data/settings/")
    p.add_argument("--start-run", action="store_true", help="mark the start of a run (max_per_run counts from here)")
    p.add_argument("--run", metavar="TIME", help="a start by the clock that runs this command a second time: the time that its first answer gave it")
    p.add_argument("--now", help="pretend it is this local time (ISO), for checks")
    p = sp("export", export_cmd, "reports (CSV, XLSX, JSON) or a file for a CRM, in reports/")
    p.add_argument("--period", choices=["today", "yesterday", "this_week", "last_week", "this_month", "last_month", "custom"],
                   help="default: today, with --for everything")
    p.add_argument("--from", dest="date_from"); p.add_argument("--to", dest="date_to")
    p.add_argument("--format", default="csv", choices=["csv", "xlsx", "json"])
    p.add_argument("--datasets", default="applications,activity,contacts,companies,tasks,summary")
    p.add_argument("--for", dest="for_app", metavar="APP", help="a CSV that this CRM can import: hubspot, pipedrive ... (python tools/connect.py --list)")
    p.add_argument("--auto", action="store_true", help="daily report, plus weekly on Monday and monthly on the 1st")
    p.add_argument("--out", dest="out_dir", help="output folder (default reports/)")
    p = sp("apply", apply_cmd, "fill / submit a Greenhouse, Lever or Ashby form"); p.add_argument("id")
    p.add_argument("--submit", action="store_true"); p.add_argument("--headed", action="store_true")
    p.add_argument("--wait-human", type=int, default=0)
    p.add_argument("--worker", metavar="NAME", help="for a client: the name of your claim (tools/batch.py claim; default: APPLYJET_WORKER)")
    p = sp("gmail", gmail, "classify and record employer replies"); p.add_argument("--days", type=int, default=3)
    p.add_argument("--messages"); p.add_argument("--apply", action="store_true")
    p.add_argument("--is", dest="told", action="append", default=[], metavar="KEY=LABEL[:JOB]", help="what a mail under READ YOURSELF says, and for a mail with ? its job")
    sp("due", due, "follow-ups due")
    return ap


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    args.json = getattr(args, "json", False) or args.gjson
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())

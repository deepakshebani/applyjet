"""ApplyJet self-test. No pytest needed, no network needed, never touches the real tracker or jobs/ folder.

  python tests/run_tests.py            # exit 0 = all pass
  python tests/run_tests.py -v         # also print each passing check
  python tests/run_tests.py --skip-slow  # skip the ATS Hound regression run
  python tests/run_tests.py --skip-browser  # skip the Playwright form-filler run on local HTML pages

Covers: open_check decisions on saved pages (tests/fixtures/open_check), the tracker (transitions, applied
follow-up +7, email fields, validation), the `applyjet next` state machine end to end, gmail_scan classification
and --apply, find_jobs --import, pick_projects on two made-up JDs, apply_form planning (no browser), the letter
word counter, jd_fetch tidy, the run schedule (slots, pause, targets, filters, prepare mode), the gate rules (keywords
with --id, audit red flags, scores.csv), the CRM export, profile identity and codes, several programs that save at the same time,
sending (a made-up browser: once, only what was approved, only while it is allowed) and tools/ats_hound_test.py.
"""
import contextlib, datetime as dt, io, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIX = os.path.join(HERE, "fixtures")
TMP = tempfile.mkdtemp(prefix="applyjet_test_")
DATA = os.path.join(TMP, "applications.json")
TODAY = "2026-12-20"
# Point every tool at temp data BEFORE importing them.
SCHEDULE = os.path.join(TMP, "settings", "schedule.json")
CONTROL = os.path.join(TMP, "settings", "cloud_control.json")  # beside it the start marks of the runner are kept
os.environ.update(APPLYJET_DATA=DATA, APPLYJET_TODAY=TODAY, APPLYJET_JOBS=os.path.join(TMP, "jobs"),
                  APPLYJET_CONFIRM_DIR=os.path.join(TMP, "confirmations"), APPLYJET_SCHEDULE=SCHEDULE, APPLYJET_CLOUD_CONTROL=CONTROL,
                  APPLYJET_SCORES=os.path.join(TMP, "scores.csv"), APPLYJET_REPORTS=os.path.join(TMP, "reports"))
os.environ.pop("APPLYJET_NOW", None)
PERSON = os.path.join(ROOT, "profile.example")  # Alex Morgan is made up; the tests never need a real profile
os.environ["APPLYJET_PROFILE"] = PERSON
os.makedirs(os.path.dirname(SCHEDULE), exist_ok=True)
# the state machine tests submit: run them in auto_submit mode (the profile default is prepare)
json.dump({"mode": "auto_submit"}, open(SCHEDULE, "w", encoding="utf-8"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import tracker  # noqa: E402
import open_check as OC  # noqa: E402
import applyjet  # noqa: E402
import gmail_scan  # noqa: E402
import apply_form as AF  # noqa: E402
import jd_fetch  # noqa: E402
import pick_projects as PP  # noqa: E402
import world  # noqa: E402

VERBOSE = "-v" in sys.argv
RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    if VERBOSE or not cond:
        print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not cond else ""))


def posting(name):
    return open(os.path.join(PERSON, "papers", f"jd_{name}.txt"), encoding="utf-8").read()


def fx(*p):
    return open(os.path.join(FIX, *p), encoding="utf-8").read()


def run_aj(*argv):
    """applyjet.main in-process with --json; -> (exit code, parsed JSON or raw text)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = applyjet.main(list(argv) + ["--json"])
    txt = buf.getvalue()
    try:
        return code, json.loads(txt)
    except ValueError:
        return code, txt


def gated(doc_id, **fields):
    """Write what a run of the gates writes: their result, for exactly the address and files that the job has now."""
    d = tracker.load()
    d[doc_id].update(fields, approved=tracker.fingerprint(d[doc_id]))
    tracker.save(d)


def write(name, text="x"):
    p = os.path.join(TMP, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


# ------------------------------------------------------------- open_check --
def test_open_check():
    st, _ = OC.decide_linkedin(200, fx("open_check", "linkedin_closed.html"))
    check("open_check: LinkedIn 'No longer accepting applications' = closed", st == "closed", st)
    st, _ = OC.decide_linkedin(200, fx("open_check", "linkedin_open.html"))
    check("open_check: LinkedIn live posting = open", st == "open", st)
    st, _ = OC.decide_linkedin(429, "")
    check("open_check: LinkedIn rate limit = unknown", st == "unknown", st)
    st, _ = OC.decide_linkedin(404, "")
    check("open_check: LinkedIn 404 = closed", st == "closed", st)
    u = "https://ie.indeed.com/viewjob?jk=0123456789abcdef"
    st, _ = OC.decide_page(u, 200, u, fx("open_check", "indeed_expired.html"))
    check("open_check: Indeed 'This job has expired' = closed", st == "closed", st)
    st, _ = OC.decide_page(u, 200, "https://ie.indeed.com/jobs?q=sales&l=Dublin", "<html>search results</html>")
    check("open_check: Indeed redirect to search = closed", st == "closed", st)
    st, _ = OC.decide_page(u, 403, u, "")
    check("open_check: bot wall 403 = unknown", st == "unknown", st)
    g = "https://careers.example.com/jobs/123456"
    st, why = OC.decide_page(g, 200, g, fx("open_check", "generic_open.html"))
    check("open_check: closed phrases inside <script> ignored, Apply now = open", st == "open", why)
    st, _ = OC.decide_page(g, 200, g, fx("open_check", "generic_filled.html"))
    check("open_check: 'position has been filled' = closed", st == "closed", st)
    st, _ = OC.decide_page(g, 200, g, fx("open_check", "generic_unclear.html"))
    check("open_check: no signal = unknown", st == "unknown", st)
    st, _ = OC.decide_page(g, 410, g, "")
    check("open_check: 410 = closed", st == "closed", st)
    st, _ = OC.decide_api(200)
    check("open_check: Greenhouse/Lever API 200 = open", st == "open", st)
    st, _ = OC.decide_api(404)
    check("open_check: Greenhouse/Lever API 404 = closed", st == "closed", st)
    board = json.loads(fx("open_check", "ashby_board.json"))
    check("open_check: Ashby id on board = open", OC.decide_ashby(200, board, "33333333-3333-4333-8333-333333333333")[0] == "open")
    check("open_check: Ashby id missing = closed", OC.decide_ashby(200, board, "00000000-3333-4333-8333-333333333333")[0] == "closed")
    check("open_check: Workday posting = open", OC.decide_workday(200, json.loads(fx("open_check", "workday_open.json")))[0] == "open")
    check("open_check: Workday canApply false = closed", OC.decide_workday(200, json.loads(fx("open_check", "workday_noapply.json")))[0] == "closed")
    check("open_check: Workday 404 = closed", OC.decide_workday(404, None)[0] == "closed")
    r = OC.check("not a url")
    check("open_check: bad input = unknown, no crash", r["status"] == "unknown")
    real_get = OC._get
    OC._get = lambda *a, **k: (None, "offline", None)  # simulate no network at all
    try:
        r = OC.check("https://job-boards.greenhouse.io/example/jobs/123", 2)
        check("open_check: offline Greenhouse = unknown", r["status"] == "unknown", r["reason"])
        r = OC.check("https://www.linkedin.com/jobs/view/4000000001", 2)
        check("open_check: offline LinkedIn = unknown", r["status"] == "unknown", r["reason"])
    finally:
        OC._get = real_get


# ---------------------------------------------------------------- tracker --
def test_tracker():
    d = {"a": {"company": "ExampleSaaS", "role": "Sales Development Representative", "status": "tailored"},
         "b": {"company": "OtherCo", "role": "Account Executive", "status": "applied", "date": "2026-12-01"}}
    check("tracker: find_dup on similar role", tracker.find_dup(d, "ExampleSaaS", "SDR Sales Development Representative") is not None)
    check("tracker: find_dup ignores other company", tracker.find_dup(d, "Nobody", "Account Executive") is None)
    ok, msg = tracker.transition(d, "a", "applied")
    check("tracker: applied refused without passed gates", not ok, msg)
    ok, msg = tracker.transition(d, "a", "applied", self_applied=True)
    check("tracker: applied allowed with --self", ok, msg)
    check("tracker: applied sets date today", d["a"]["date"] == TODAY, d["a"].get("date"))
    check("tracker: applied sets follow_up +7 days", d["a"]["follow_up"] == "2026-12-27", d["a"].get("follow_up"))
    ok, _ = tracker.transition(d, "a", "shortlisted")
    check("tracker: applied -> shortlisted refused", not ok)
    ok, _ = tracker.transition(d, "a", "interview")
    check("tracker: applied -> interview allowed", ok and d["a"]["status"] == "interview")
    ok, _ = tracker.transition(d, "b", "bogus")
    check("tracker: unknown status refused", not ok)
    ok, msg = tracker.set_email(d, "b", summary="Rejection: update", tone="negative", date="2026-12-10", status="rejected")
    check("tracker: email sets tone/date/status", ok and d["b"]["email_tone"] == "negative" and d["b"]["status"] == "rejected", msg)
    ok, msg = tracker.set_email(d, "b", summary="old", tone="positive", date="2026-12-01")
    check("tracker: older email does not overwrite newer", ok and d["b"]["email_summary"] == "Rejection: update", msg)
    ok, _ = tracker.set_email(d, "b", tone="happy")
    check("tracker: bad tone refused", not ok)
    ok, msg = tracker.set_email(d, "a", summary="Offer: yes", tone="positive", date="2026-12-21", status="offer")
    check("tracker: interview -> offer via email", ok and d["a"]["status"] == "offer", msg)
    errs, warns = tracker.validate({"x": {"company": "C", "role": "R", "status": "maybe", "date": "20/12/2026",
                                          "priority": "medium", "email_tone": ""}})
    check("tracker: validate flags bad status and date", len(errs) == 2, errs)
    check("tracker: validate warns on priority 'medium', allows empty strings", len(warns) == 1 and len(errs) == 2, warns)
    for p in ("data/applications.json", "clients/demo-nora/data/applications.json"):
        if os.path.exists(os.path.join(ROOT, p)):  # a fresh copy has no list of its own yet
            errs, _ = tracker.validate(json.load(open(os.path.join(ROOT, p), encoding="utf-8")))
            check(f"tracker: {p} passes validation", not errs, errs[:3])


    asked, real = [], tracker.C.follow_days
    tracker.C.follow_days = lambda: asked.append(1) or 7
    try:
        due = tracker.actionable({f"s{n}": {"company": "C", "role": "R", "status": "applied", "date": "2026-12-10"} for n in range(50)})
    finally:
        tracker.C.follow_days = real
    check("tracker: a long list reads the settings once, not for every job", len(due) == 50 and len(asked) == 1, (len(due), len(asked)))


# ---------------------------------------------------- applyjet next machine --
def test_state_machine():
    jd = write("jd_Example.txt", posting("Lanternworks"))
    md = write("Example_v8.md", "## Professional Summary\nx\n")
    docx = write("Example.docx", "docx")
    letter = write("Letter.docx", "docx")
    tracker.save({"ex": {"company": "ExampleSaaS", "role": "Account Executive", "status": "shortlisted", "priority": "med", "location": "Dublin, Ireland",
                         "link": "https://jobs.lever.co/examplesaas/11111111-2222-3333-4444-555555555555", "fit": 70}})

    def step():
        code, out = run_aj("next")
        return (out.get("next") or {}).get("step") if isinstance(out, dict) else out

    check("next: new job starts with open-check", step() == "open-check")
    run_aj("log", "ex", "unknown")
    check("next: unknown open-check today asks for a manual check", step() == "open-check-manual")
    run_aj("log", "ex", "open")
    check("next: open -> fetch the JD", step() == "jd")
    run_aj("set", "ex", f"jd_file={jd}")
    check("next: JD saved -> evaluate", step() == "evaluate")
    code, out = run_aj("log", "ex", "evaluated")
    check("next: evaluated without --score is refused", code == 1)
    run_aj("log", "ex", "evaluated", "--score", "3.7")
    check("next: eval 3.7 with no reason -> skip", step() == "skip")
    run_aj("set", "ex", "eval_reason=candidate asked", "eval_verdict=build")
    check("next: eval 3.7 with the candidate's reason -> keywords first", step() == "keywords")
    run_aj("set", "ex", "keywords=account executive,salesforce,pipeline")
    check("next: keywords recorded -> write", step() == "write")
    code, out = run_aj("next")
    check("next: write hint names the md file from the company", "resumes_md/ExampleSaaS_v8.md" in out["next"]["hint"], out["next"]["hint"])
    old_md = write("ExampleOld.md", "## Professional Summary\nx\n")
    run_aj("set", "ex", f"resume_md={old_md}")
    check("next: a pre-v8 resume_md is never built -> write", step() == "write")
    run_aj("set", "ex", "eval_score=4.3", f"resume_md={md}")
    check("next: resume md written -> build", step() == "build")
    code, out = run_aj("next")
    check("next: build hint has the md name and company code", "build Example_v8 ESS" in out["next"]["hint"], out["next"]["hint"])
    future = dt.datetime.now() + dt.timedelta(minutes=5)
    os.utime(docx, (future.timestamp(), future.timestamp()))
    run_aj("set", "ex", f"resume={docx}")
    check("next: docx built -> gates", step() == "gates")
    later = (future + dt.timedelta(minutes=1)).replace(microsecond=0).isoformat()
    gated("ex", gates={"humanise": "PASS", "ats_hound": "FAIL"}, gates_passed=False, gated_at=later)
    check("next: a failed gate -> fix-resume", step() == "fix-resume")
    code, _ = run_aj("log", "ex", "applied")
    check("log: applied refused while gates fail", code == 1)
    code, _ = run_aj("log", "ex", "gated")
    check("log: gated refused while gates fail", code == 1)
    gated("ex", gates={"humanise": "PASS", "ats_hound": "PASS", "audit": "FAIL", "page_fill": "FAIL"})
    check("next: only optional gates failed (old record) -> re-run gates, not fix-resume", step() == "gates")
    gated("ex", gates={"humanise": "PASS", "ats_hound": "PASS", "audit": "WARN", "page_fill": "WARN"}, gates_passed=True)
    check("next: optional WARN gates never block -> apply", step() == "apply")
    # only a person may send it: the place says too little, so next gives it to the person, once
    keep = tracker.load()
    for place, why in (("Ireland", "says only Ireland, not the town"), ("", "place not stated")):
        d = tracker.load(); d["ex"]["location"] = place; tracker.save(d)
        code, out = run_aj("next")
        x = tracker.load()["ex"]
        check(f"next: ready, but {why} -> goes to the person", out.get("next") is None and x["handoff"] == f"READY_TO_SUBMIT: {why}"
              and [h["id"] for h in out["handoffs"]] == ["ex"], (out, x.get("handoff")))
        d = tracker.load(); d["ex"] = dict(keep["ex"]); d["ex"].pop("handoff", None); tracker.save(d)
    for place in ("London, UK", "Remote, US only"):
        d = tracker.load(); d["ex"]["location"] = place; tracker.save(d)
        for words in (("next",), ("next", "--ignore-schedule")):
            code, out = run_aj(*words)
            check(f"{' '.join(words)}: a job in another place is left out and stays untouched ({place})", out.get("next") is None and [f["id"] for f in out["filtered"]] == ["ex"]
                  and not tracker.load()["ex"].get("handoff"), out)
    d = tracker.load(); d["ex"].update(gates={"humanise": "PASS", "where": "FAIL"}, gates_passed=False, location="Dublin"); tracker.save(d)
    check("next: the gate where had failed and the place is corrected -> gates again, not fix-resume", step() == "gates")
    d = tracker.load(); d["ex"] = dict(keep["ex"]); tracker.save(d)
    code, out = run_aj("log", "ex", "gated")
    check("log: gated allowed with optional WARN gates", code == 0, out)
    gated("ex", gates={"humanise": "PASS", "ats_hound": "PASS", "audit": "SKIP"}, gates_passed=True)
    check("next: gates passed -> apply", step() == "apply")
    run_aj("set", "ex", "letter_needed=true")
    check("next: form has a letter field -> letter", step() == "letter")
    run_aj("set", "ex", f"letter={letter}")
    check("next: another letter than the one the gates have seen -> gates", step() == "gates")
    gated("ex", gates_passed=True, gated_at=later)
    check("next: letter built -> apply", step() == "apply")
    for field, value in (("link", "https://jobs.lever.co/another/11111111-2222-3333-4444-555555555555"), ("resume", old_md)):
        keep = dict(tracker.load()["ex"])
        run_aj("set", "ex", f"{field}={value}")
        check(f"next: another {field} -> the gates again", step() == "gates" and not tracker.load()["ex"].get("gates_passed"))
        d = tracker.load(); d["ex"] = keep; tracker.save(d)
    write("Example.docx", "another text")
    os.utime(docx, (future.timestamp(),) * 2)  # so only its content tells it apart
    check("next: the resume was changed after the gates -> gates", step() == "gates")
    write("Example.docx", "docx")
    os.utime(docx, (future.timestamp(),) * 2)
    for field in ("gates_passed=true", "gated_at=2026-12-20", "ats_score=99", "open_check=open", "open_checked=2026-12-20", "approved={}", 'sending={"at": "x"}'):
        code, out = run_aj("set", "ex", field)
        check(f"set: {field.split('=')[0]} is refused, a check that did not run must not look as if it had", code == 1, out)
    os.utime(md, ((future + dt.timedelta(minutes=10)).timestamp(),) * 2)
    check("next: resume md edited after the gate run -> build again", step() == "build")
    os.utime(md, (future.timestamp(),) * 2)
    d = tracker.load(); d["ex"]["open_checked"] = "2026-12-10"; tracker.save(d)
    check("next: open-check older than 3 days is redone before applying", step() == "open-check")
    run_aj("log", "ex", "open")
    code, out = run_aj("log", "ex", "applied")
    check("log: applied after gates", code == 0 and tracker.load()["ex"]["status"] == "applied", out)
    check("log: applied follow_up = today + 7", tracker.load()["ex"]["follow_up"] == "2026-12-27")
    code, out = run_aj("next")
    check("next: nothing to do right after applying", out.get("next") is None, out)
    os.environ["APPLYJET_TODAY"] = "2026-12-28"
    check("next: follow-up due after 7 days", step() == "followup")
    run_aj("log", "ex", "followup")
    check("next: follow-up recorded -> nothing to do", step() is None)
    d = tracker.load(); d["ex"].pop("followed_up"); tracker.save(d)
    os.environ["APPLYJET_TODAY"] = "2027-01-20"
    check("next: follow-up more than 14 days late is left alone", step() is None)
    os.environ["APPLYJET_TODAY"] = TODAY
    # ranking: a job ready to apply comes before a new one
    d = tracker.load()
    d["new"] = {"company": "Zed", "role": "SDR", "status": "shortlisted", "priority": "high"}
    d["ready"] = dict(d["ex"], status="tailored", company="Ready", role="AE"); d["ready"].pop("followed_up", None)
    d["ready"]["open_checked"] = TODAY
    d["closed"] = {"company": "Gone", "role": "AE", "status": "closed"}
    tracker.save(d)
    code, out = run_aj("next", "--all")
    order = [j["id"] for j in out["jobs"]]
    check("next --all: apply step ranks before open-check", order[:2] == ["ready", "new"], order)
    check("next --all: closed jobs are not listed", "closed" not in order, order)
    check("next --all: stage counts present", out["counts"].get("done") == 1, out["counts"])
    # handoff: a model with no browser marks a ready job for the human; next moves on and lists it
    code, out = run_aj("set", "ready", "handoff=READY_TO_SUBMIT: no browser in this session")
    code, out = run_aj("next", "--all")
    order = [j["id"] for j in out["jobs"]]
    check("handoff: next skips a job handed to the human", "ready" not in order and order[:1] == ["new"], order)
    check("handoff: next lists it under handoffs", [h["id"] for h in out.get("handoffs") or []] == ["ready"], out.get("handoffs"))
    code, out = run_aj("log", "ready", "applied")
    check("handoff: logging applied clears it", code == 0 and "handoff" not in tracker.load()["ready"], out)
    code, out = run_aj("next", "--all")
    check("handoff: none left after applying", not out.get("handoffs"), out.get("handoffs"))


# ------------------------------------------------------------------ gmail --
def test_gmail():
    apps = {"ex": {"company": "ExampleSaaS", "role": "SDR", "status": "applied", "date": "2026-12-10"},
            "oc": {"company": "OtherCo", "role": "AE", "status": "applied", "date": "2026-12-10"}}
    msgs = json.loads(fx("inbox.json"))
    rows = gmail_scan.process(msgs, apps)
    labels = {r["application"]: r["label"] for r in rows}
    check("gmail: job alerts and shop mail skipped", len(rows) == 2, [r["label"] for r in rows])
    check("gmail: interview invite matched", labels.get("ex") == "interview", labels)
    check("gmail: rejection matched", labels.get("oc") == "rejection", labels)
    check("gmail: one-time code hidden", all("482913" not in r["snippet"] for r in rows))
    gmail_scan.apply_rows(rows, apps)
    check("gmail --apply: interview status and positive tone", apps["ex"]["status"] == "interview" and apps["ex"]["email_tone"] == "positive", apps["ex"])
    check("gmail --apply: RFC 2822 date -> YYYY-MM-DD", apps["ex"]["email_date"] == "2026-12-14", apps["ex"].get("email_date"))
    check("gmail --apply: rejected and negative", apps["oc"]["status"] == "rejected" and apps["oc"]["email_tone"] == "negative", apps["oc"])
    # several jobs at one company: the title in the email says which one
    four = {"cp": {"company": "FourJobs", "role": "Garden Planner, North Coast", "status": "rejected", "date": "2026-12-05"},
            "am": {"company": "FourJobs", "role": "Shop Manager [Parental Leave Cover]", "status": "applied", "date": "2026-11-28"},
            "fs": {"company": "FourJobs (for Roses)", "role": "Plant Buyer - Roses", "status": "applied", "date": "2026-12-06"},
            "sf": {"company": "FourJobs", "role": "Senior Plant Buyer - Roses", "status": "applied", "date": "2026-12-06"}}

    def about(subject, body="We regret to inform you."):
        return gmail_scan.match_app("no-reply@fourjobs.example", subject, body, four)
    got = [about("Your Garden Planner, North Coast application with FourJobs"), about("FourJobs", "Your application for the Shop Manager role."),
           about("Plant Buyer - Roses - FourJobs"), about("Senior Plant Buyer - Roses - FourJobs")]
    check("gmail: of several jobs at a company the one that the email names", got == ["cp", "am", "fs", "sf"], got)
    check("gmail: no title and several jobs that wait: no guess", about("Thanks for applying to FourJobs") is None)
    four["fs"]["status"] = four["sf"]["status"] = "rejected"
    check("gmail: no title and one job that waits: this one", about("Thanks for applying to FourJobs") == "am")
    receipt = ("Hello, we have received your application to FourJobs.\n\nWe read every one, and if you are shortlisted we call you in the next two\n"
               "weeks.\n\nUnfortunately, due to the large number of letters we cannot write to\neverybody, only to people who are shortlisted.")
    check("gmail: an automatic receipt is no rejection and no interview", gmail_scan.classify("Shop Manager - FourJobs", receipt) == "acknowledgement",
          gmail_scan.classify("Shop Manager - FourJobs", receipt))
    check("gmail: the same receipt when the tool gives only its beginning", gmail_scan.classify("Shop Manager - FourJobs", receipt[:receipt.index("number")]) == "acknowledgement",
          gmail_scan.classify("Shop Manager - FourJobs", receipt[:receipt.index("number")]))
    said = {"Thanks for applying to ExampleSaaS!": "acknowledgement", "Your application for the SDR job was submitted successfully.": "acknowledgement",
            "Thanks so much for submitting your application for the SDR role!": "acknowledgement",
            "Thank you for submitting your application, but we will not be moving forward with your candidacy.": "rejection",
            "Unfortunately, due to the high number of strong applicants we will not be moving forward.": "rejection",
            "Unfortunately, we are unable to offer you the role.": "rejection", "You have been shortlisted, please book a time.": "interview"}
    got = {t: gmail_scan.classify("Your application", t) for t in said}
    check("gmail: confirmations, rejections and invitations in other words", got == said, got)
    # a polite sentence about the answers takes nothing away from a no in the same mail, and is no no by itself
    no = ("Unfortunately, we are unable to progress your application at this time and cannot respond with individual feedback.",
          "Unfortunately, on this occasion you have not been successful and due to the volume of applications we cannot reply individually with feedback.",
          "Unfortunately we have decided to go with other candidates and are unable to respond to each applicant personally.",
          "Unfortunately, due to the high standard of applicants we will not be taking your application further.",
          "Unfortunately, given the number of applications, you were not selected.", "Unfortunately because of a hiring freeze this role is now closed.",
          "Unfortunately due to a hiring freeze this role is now closed", "Unfortunately, we are unable to proceed and cannot respond in person.",
          "We will not be progressing your application. Unfortunately, due to the volume we are unable to reply individually.",
          "We have decided to go with another candidate. Unfortunately we cannot contact everyone by phone.",
          "Unfortunately, we can only reply with this short message: you were not selected.", "Your application was not successful on this occasion.",
          "Unfortunately, we are not in a position to make you a job offer at this time.", "Thank you for the interview. We chose another candidate.")
    receipts = ("Unfortunately, due to the volume of applications we can only contact shortlisted candidates, so if you do not hear from us within 14 days your application has been unsuccessful.",
                "Unfortunately only shortlisted candidates will be contacted.", "Only shortlisted candidates will be contacted.",
                "Unfortunately, we are unable to contact candidates who have not been selected.", "Unfortunately, it is not possible to reply to each application.",
                "Unfortunately, because of the high level of interest we can only get back to candidates whose applications we are taking forward.",
                "If you do not hear from us within two weeks, please assume that your application was unsuccessful.",
                "If your application is unsuccessful, we will keep your details on file.", "Successful applicants will be invited for interview.",
                "If your experience matches the role, we will contact you to arrange an interview.", "We will keep the ad open until the position is filled.",
                "This email does not constitute an offer of employment.", "Please note that we are unable to offer visa sponsorship.")
    said = {**{t: "rejection" for t in no}, **{t: "acknowledgement" for t in receipts}, "If you are still interested, please book a time here.": "interview",
            "You are one of the shortlisted candidates. We would like to arrange an interview.": "interview", "We are pleased to offer you the role.": "offer"}
    got = {t: gmail_scan.classify("Your application", "Thank you for applying. " + t) for t in said}
    check("gmail: a no beside a polite sentence is a no, and the sentence alone is none", got == said, {t: got[t] for t in said if got[t] != said[t]})
    two = {"p": {"company": "Acme", "role": "C++ Developer", "status": "applied", "date": "2026-12-01"}, "s": {"company": "Acme", "role": "C# Developer", "status": "applied", "date": "2026-12-02"}}
    which = lambda subject: gmail_scan.match_app("jobs@acme.example", subject, "", two)  # noqa: E731
    check("gmail: C++ and C# are two jobs", [which(x) for x in ("C++ Developer at Acme", "Acme: C# Developer (m/f/d)")] == ["p", "s"])
    two["s"]["role"] = "C++ Developer"
    check("gmail: the same title twice, and both wait: no guess", which("C++ Developer at Acme") is None)
    two["s"]["status"] = "rejected"
    check("gmail: the same title twice, and one waits: this one", which("C++ Developer at Acme") == "p")


# -------------------------------------------------------------- find_jobs --
def test_find_import():
    tracker.save({"t": {"company": "ExampleSaaS", "role": "Sales Development Representative", "status": "applied"}})
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "find_jobs.py"), "--offline", "--import",
                        os.path.join(FIX, "import_rows.json"), "--json"], capture_output=True, text=True, encoding="utf-8", env=env, cwd=ROOT)
    try:
        out = json.loads(r.stdout)
    except ValueError:
        check("find --import: JSON output", False, (r.stdout + r.stderr)[-300:]); return
    jobs = {j["company"]: j for j in out["jobs"]}
    check("find --import: non-Ireland job dropped", "FarAway Inc" not in jobs, list(jobs))
    check("find --import: row without URL skipped", "No Url Ltd" not in jobs, list(jobs))
    check("find --import: senior title flagged", "senior title" in jobs.get("BigCo", {}).get("flags", []), jobs.get("BigCo"))
    check("find --import: tracked job flagged", any(f.startswith("tracked as") for f in jobs.get("ExampleSaaS", {}).get("flags", [])), jobs.get("ExampleSaaS"))
    check("find --import: candidates.json written to APPLYJET_JOBS", os.path.exists(os.path.join(TMP, "jobs", "candidates.json")))


# ---------------------------------------------------------- pick_projects --
def test_projects():
    for name in ("jd_Lanternworks.txt", "jd_Pinefield.txt"):
        a = PP.analyse(os.path.join(PERSON, "papers", name))
        chosen = [c["id"] for c in a["chosen"]]
        tiers = {r["id"]: r["tier"] for r in a["ranked"]}
        check(f"pick_projects {name}: 1-3 projects chosen", 1 <= len(chosen) <= 3, chosen)
        check(f"pick_projects {name}: no Irrelevant project chosen", all(tiers[c] != "Irrelevant" for c in chosen), tiers)
        check(f"pick_projects {name}: sales family", a["family"] == "S", a["family"])
    a = PP.analyse(os.path.join(PERSON, "papers", "jd_Lanternworks.txt"))
    check("pick_projects Lanternworks: the HubSpot project (P1) is Direct", {r["id"]: r["tier"] for r in a["ranked"]}["P1"] == "Direct")
    good = write("good.md", "## Selected Projects\n\n- **CRM Follow-up Reminders (personal build, 2025):** x\n"
                            "- **Call Dashboard (personal build, 2023):** y\n\n## Education\n")
    bad = write("bad.md", "## Selected Projects\n\n- **Dublin Event Finder (personal build, 2024):** x\n\n## Education\n")
    flags, _ = PP.check_quiet(a, good)
    check("pick_projects --check: relevant projects clean", not flags, flags)
    flags, _ = PP.check_quiet(a, bad)
    check("pick_projects --check: Irrelevant project flagged", any("Irrelevant" in f for f in flags), flags)
    code, out = run_aj("projects", os.path.join(PERSON, "papers", "jd_Lanternworks.txt"))
    check("applyjet projects --json: chosen list", isinstance(out, dict) and out.get("chosen"), str(out)[:200])


# ------------------------------------------------------------- apply_form --
def test_apply_form():
    p = AF.load_profile(os.path.join(FIX, "candidate.example.json"))
    check("apply_form: profile contact list read", p["email"] == "alex@example.com" and p["first_name"] == "Alex", p)
    check("apply_form: LinkedIn gets https://", p["linkedin"] == "https://linkedin.com/in/alex-example")
    check("apply_form: instruction answers are not used as values",
          all("Leave blank" not in a["answer"] and "real source" not in a["answer"] for a in p["answers"]))
    ctx = {"role": "Junior Office Manager (Dublin)", "source": "LinkedIn", "job": world.job_of({"location": "Dublin, Ireland"})}  # a sponsor is asked for in a country
    fields = [
        dict(i=0, type="file", label="Resume/CV", required=True),
        dict(i=1, type="file", label="Cover Letter", required=False),
        dict(i=2, type="text", label="First Name *", required=True),
        dict(i=3, type="text", label="Last Name *", required=True),
        dict(i=4, type="email", label="Email *", required=True),
        dict(i=5, type="text", label="LinkedIn Profile", required=False),
        dict(i=6, type="select-one", label="Are you legally authorized to work in Ireland? *", required=True, options=["Select...", "Yes", "No"]),
        dict(i=7, type="radio", label="Yes", group="Will you now or in the future require sponsorship? *", required=True,
             options=["Yes", "No"], ids=[7, 8]),
        dict(i=9, type="select-one", label="Gender", required=False, options=["Male", "Female", "Decline to self identify"]),
        dict(i=10, type="select-one", label="Veteran status *", required=True, options=["Yes", "No", "I don't wish to answer"]),
        dict(i=11, type="checkbox", label="I agree to the privacy policy *", required=True),
        dict(i=12, type="checkbox", label="Send me marketing emails about future opportunities", required=False),
        dict(i=13, type="textarea", label="Why do you want to work here? *", required=True),
        dict(i=14, type="text", label="What are your salary expectations?", required=False),
        dict(i=15, type="text", label="How did you hear about this job?", required=False),
    ]
    acts, unknown, blockers = AF.plan(fields, p, "resume.docx", None, ctx)
    by = {a["i"]: a for a in acts}
    check("apply_form: resume uploaded, no letter when none built", by[0]["kind"] == "file" and 1 not in by)
    check("apply_form: name and email filled", by[2]["value"] == "Alex" and by[3]["value"] == "Example" and by[4]["value"] == "alex@example.com")
    check("apply_form: work authorisation select = Yes", by[6]["value"] == "Yes", by.get(6))
    check("apply_form: sponsorship radio clicks the 'No' radio", by.get(8, {}).get("kind") == "check" and 7 not in by, [by.get(7), by.get(8)])
    check("apply_form: optional demographic left blank", 9 not in by)
    check("apply_form: required demographic = decline", by.get(10, {}).get("value") == "I don't wish to answer", by.get(10))
    check("apply_form: required privacy box ticked", by.get(11, {}).get("kind") == "check")
    check("apply_form: marketing box never ticked", 12 not in by)
    check("apply_form: unknown required question reported, not guessed", any("Why do you want" in u for u in unknown) and 13 not in by, unknown)
    check("apply_form: salary by the words of the title", by.get(14, {}).get("value") == "EUR 42k", by.get(14))
    two = {"salary": {"SDR/BDR": "a", "AE/ISR": "b"}}
    check("apply_form: salary by kind of role", [AF.salary_for(p, x) for x in ("Event Planner", "Baker")] == ["EUR 48k + bonus", "EUR 42k"]
          and [AF.salary_for(two, x) for x in ("Business Development Rep", "Graduate AE", "Account Executive", "Baker")] == ["a", "a", "b", "b"] and AF.salary_for({}, "Baker") is None)
    many = {"salary": {k: k for k in ("Cook", "C++ Developer", "C# Developer", "Sales", "Sales Manager", "Office Manager", "Account Manager", "SDR/BDR")}}
    roles = {"C# Developer": "C# Developer", "Sales Manager, Cork": "Sales Manager", "Sales Assistant": "Sales", "Graduate Office Manager": "Office Manager", "SDR Team Lead": "SDR/BDR",
             "Business Development Representative": "SDR/BDR", "Graduate Nurse": "Cook", "Baker": "Cook", "": "Cook"}
    check("apply_form: the salary key that says most about the title", {x: AF.salary_for(many, x) for x in roles} == roles, {x: AF.salary_for(many, x) for x in roles})
    some = [(("SDR/BDR", "Account Executive"), "Enterprise AE", "Account Executive"), (("SDR", "SDR Manager"), "SDR Manager", "SDR Manager"), (("Office Manager", "AE/ISR"), "Staff Nurse", "Office Manager"),
            (("Office Manager", "Sales Development Representative"), "SDR", "Sales Development Representative"), (("Cook", "Planner OR Buyer"), "Buyer, Cork", "Planner OR Buyer"), (("AE/ISR",), "SDR", "AE/ISR")]
    got = [AF.salary_for({"salary": {k: k for k in keys}}, role) for keys, role, _ in some]
    check("apply_form: short and long titles are the same salary key", got == [x[2] for x in some], got)
    check("apply_form: 'how did you hear' from the job source", by.get(15, {}).get("value") == "LinkedIn", by.get(15))
    _, _, blockers = AF.plan([dict(i=0, type="password", label="Password", required=True)], p, "r.docx", None)
    check("apply_form: password field is a blocker, never filled", blockers and "password" in blockers[0], blockers)
    _, _, blockers = AF.plan([dict(i=0, type="text", label="Enter the verification code we sent", required=True)], p, "r.docx", None)
    check("apply_form: verification code box is a blocker", bool(blockers), blockers)
    check("apply_form: pick_option avoids 'no' inside other words", AF.pick_option(["Yes", "No"], "Full licence, own transport") is None)
    check("apply_form: portal detection", AF.portal_of("https://jobs.lever.co/x/11111111-2222-3333-4444-555555555555") == "lever"
          and AF.portal_of("https://jobs.ashbyhq.com/x/y") == "ashby" and AF.portal_of("https://x.wd3.myworkdayjobs.com/a") is None)
    check("apply_form: Lever form URL ends in /apply",
          AF.form_url("https://jobs.lever.co/x/11111111-2222-3333-4444-555555555555").endswith("/apply"))
    # the right to work: for the country of the job, never from another country and never from a general answer
    ask = lambda label, place="Dublin, Ireland", prof=p, **f: AF.plan([dict(dict(i=0, type="text", label=label, required=True), **f)], prof, "r.docx", None,
                                                                      dict(ctx, job=world.job_of({"location": place})))[:2]
    value = lambda *a, **k: next((x["value"] for x in ask(*a, **k)[0]), None)
    may, sponsor, permanent = "Are you authorised to work in the country of this job?", "Will you require sponsorship?", "Do you have a permanent right to work?"
    check("permission: Ireland is answered from the profile", [value(q) for q in (may, sponsor, permanent)] == ["Yes", "No", "Yes"], [ask(q) for q in (may, sponsor)])
    for place in ("Berlin, Germany", "London, UK", "New York, NY, USA", ""):
        check(f"permission: a job in {place or 'no known country'} gets no answer of Ireland", all(not ask(q, place)[0] and ask(q, place)[1] for q in (may, sponsor, permanent)), ask(may, place))
    check("permission: the country in the question counts, not that of the job", value("Are you authorised to work in Ireland?", "Berlin, Germany") == "Yes"
          and not ask("Are you authorised to work in Germany?")[0])
    general = dict(p, answers=[{"match": "work|sponsor|visa|citizen|reloc", "answer": "Yes"}, *p["answers"]])
    check("permission: a general answer never says it", not any(ask(q, "Berlin, Germany", general)[0] for q in
          (may, sponsor, permanent, "Do you need a visa?", "Do you have a visa?", "Do you require a work permit?", "Are you an EU national?", "Are you a German citizen?", "Are you willing to relocate?")))
    germany = dict(p, me=dict(p["me"], rights=[{"cc": "DE", "may": True, "sponsor": False, "citizen": False, "note": ""}]))
    check("permission: noted for Germany, said for Germany", [value(q, "Berlin, Germany", germany) for q in (may, sponsor)] == ["Yes", "No"], ask(may, "Berlin, Germany", germany))
    box = lambda label, prof, **f: ask(label, "Berlin, Germany", prof, type="checkbox", **f)
    agree = "I agree and confirm that I am authorised to work in Germany *"
    check("permission: a consent box that says it is ticked only when it is true", box(agree, germany)[0] and not box(agree, p)[0] and box(agree, p)[1], box(agree, p))
    check("permission: a box that does not fit stays empty", not box("I need a visa sponsor to work in Germany", germany)[0])
    tick = lambda label, place, **f: ask(label, place, type="checkbox", **f)
    for place, label in (("Sydney, Australia", "I confirm that I have full working rights in Australia"), ("London, UK", "I confirm that I hold a British passport"),
                         ("New York, NY, USA", "I certify that I am a green card holder"), ("London, UK", "I confirm I am not subject to immigration control"),
                         ("Riyadh, Saudi Arabia", "I confirm that I am a Saudi national"), ("London, UK", "I confirm that I hold an active security clearance"),
                         ("Austin, TX, USA", "I confirm I am a resident of the United States"), ("Berlin, Germany", "I confirm that I live in Germany"),
                         ("Dublin, Ireland", "I confirm that I am over 18 and have a driving licence"), ("Dublin, Ireland", "I certify that I have a degree and that this is true")):
        check(f"consent: '{label}' is a question for the person", not tick(label, place)[0] and tick(label, place)[1], tick(label, place))
    check("consent: 'I confirm' under a question is an answer to it", not tick("I confirm", "Dublin, Ireland", group="Do you have a driving licence?")[0] and not tick("Yes", "Dublin, Ireland", group="I live in Dublin")[0])
    for label, group in (("I agree", ""), ("I have read and agree to the Privacy Policy", ""), ("I consent to the processing of my personal data", ""), ("I accept the terms and conditions", ""),
                         ("I certify that all the information I have provided is true and complete", ""), ("By ticking this box you confirm that you have read our candidate privacy notice", ""),
                         ("I understand that I have the right to withdraw my consent", ""), ("I acknowledge", "Privacy notice"), ("Yes", "I agree to the data protection policy *")):
        check(f"consent: '{group} {label}' is ticked".replace("' ", "'"), len(tick(label, "Dublin, Ireland", group=group)[0]) == 1, tick(label, "Dublin, Ireland", group=group))
    opts = lambda *o: ask(sponsor, "Berlin, Germany", germany, type="select-one", options=["Select...", *o])
    check("permission: No is not found in other words", opts("Now", "None of these")[0] == [] and opts("Now", "None of these")[1] and opts("Yes, I do", "No, I do not")[0][0]["value"] == "No, I do not",
          opts("Yes, I do", "No, I do not"))
    pay = lambda place: value("What are your salary expectations?", place)
    check("salary: only in the money of the country of the job", pay("Dublin, Ireland") == pay("Berlin, Germany") == "EUR 42k" and pay("London, UK") is pay("Austin, TX, USA") is pay("") is None,
          [pay(x) for x in ("Dublin, Ireland", "London, UK")])
    alone = os.path.join(TMP, "alone.json")
    json.dump({"name": "Ana Example", "contact": [{"field": "city", "value": "Lisbon, Portugal"}, {"field": "email", "value": "ana@example.com"}, {"field": "phone", "value": "+351 000 000 000"}]}, open(alone, "w", encoding="utf-8"))
    ana = AF.load_profile(alone)
    check("permission: a profile named by its path brings only its own country and rights", ana["country"] == "Portugal" and not ask(may, "Dublin, Ireland", ana)[0]
          and not ask(may, "Lisbon, Portugal", ana)[0], ana["me"])
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    tracker.save({"g": {"company": "G", "role": "AE", "status": "tailored", "link": "https://jobs.lever.co/x/11111111-2222-3333-4444-555555555555"}})
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "apply_form.py"), "--id", "g", "--submit"],
                       capture_output=True, text=True, encoding="utf-8", env=env, cwd=ROOT)
    check("apply_form --submit refused when gates have not passed (exit 6)", r.returncode == 6, r.stdout[-200:])
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "apply_form.py"), "--url", "https://acme.wd3.myworkdayjobs.com/x/job/y",
                        "--resume", "x.docx"], capture_output=True, text=True, encoding="utf-8", env=env, cwd=ROOT)
    check("apply_form: Workday is left to the browser/human (exit 3)", r.returncode == 3, r.stdout[-200:])


# ------------------------------------------------------------- small bits --
def test_small():
    letter = ("Alex Example\nDublin | alex@example.com | +353 1 555 0100\n\nDear Hiring Team,\n\n" + "word " * 230 +
              "\n\nBest regards,\nAlex Example\n")
    check("letter: body word count skips header, greeting, sign-off", applyjet.letter_words(letter) == 230, applyjet.letter_words(letter))
    t = jd_fetch.tidy("Account Executive\nAccept all cookies\n\n\n\nWhat you'll bring\n- Salesforce", "https://x.example/job/1")
    check("jd_fetch: tidy drops cookie lines and adds the Apply URL", "cookies" not in t and "Apply: https://x.example/job/1" in t, t)
    page = ("Sales · Dublin\n\n# Account Manager \\| Dublin\n\n![logo](https://x.example/a.png)\n\n##### What you'll do\n\n- **Own** a book of *40* accounts, see [our story]"
            "(https://x.example/story)\n* C++ and snake_case stay\n\n---\n\nWe pay 2 * 30 k")
    for kind, raw in (("alone", json.dumps({"markdown": page, "rawHtml": "<p>" + "x" * 99, "metadata": {"title": "t"}})),
                      ("inside data, after a line of words", "HTTP 200\n" + json.dumps({"success": True, "data": {"markdown": page}}, indent=1)),
                      ("in a block of text", json.dumps([{"type": "text", "text": json.dumps({"markdown": page})}]))):
        t = jd_fetch.page_text(raw)
        check(f"jd_fetch: the saved answer of a page tool gives the words of the page, {kind}", all(x in t for x in (
            "Account Manager | Dublin", "What you'll do", "- Own a book of 40 accounts, see our story", "- C++ and snake_case stay", "We pay 2 * 30 k"))
            and not any(x in t for x in ("#", "**", "](", "logo", "---", "rawHtml", "xxx")), t)
    said = {"Verk\u00e4ufer\\*in": "Verk\u00e4ufer*in", r"**Kunden\*innen**": "Kunden*innen", r"5\* Hotel": "5* Hotel", r"REST\_API, max\_m@x.example": "REST_API, max_m@x.example",
            r"C\+\+ in D:\Data": r"C++ in D:\Data", "5* rating, (m/w/*), *.py": "5* rating, (m/w/*), *.py", "Verk\u00e4ufer*in, Kund*innen, my_var": "Verk\u00e4ufer*in, Kund*innen, my_var",
            "*so*, _so_, __so__ and ***so***": "so, so, so and so", "[**Role** \\\n\\\nDublin](https://x.example)": "Role \n\nDublin", "a * b * c": "a * b * c",
            "[Salesforce](https://x.example/a)[HubSpot](https://x.example/b_(c) 'x')[Excel](d) too": "Salesforce HubSpot Excel too", r"Manager \[m/f/d\](remote ok)": "Manager [m/f/d](remote ok)"}
    got = {t: jd_fetch.unmark(t) for t in said}
    check("jd_fetch: only the signs of Markdown go, not those of the advert", got == said, {t: got[t] for t in said if got[t] != said[t]})
    words = " ".join(f"word{n}" for n in range(400))
    t = jd_fetch.page_text(json.dumps({"data": {"rawHtml": f"<nav>Menu</nav><p>{words}</p><script>x</script>", "markdown": None}}))
    check("jd_fetch: an answer with the page only as HTML gives its words", t == words, t[:80])
    posting = json.dumps({"@type": "JobPosting", "description": f"<p>{words} and more</p>"})
    for kind, raw in (("under another name", {"job": {"title": "AE", "description": f"<p>{words}</p>", "link": "https://x.example"}}), ("as a text in a block", [{"type": "text", "text": words}]),
                      ("beside data of the page", {"markdown": words, "metadata": {"ld+json": posting}}), ("in the data of the page", {"metadata": {"ld+json": posting.replace(" and more", "")}})):
        t = jd_fetch.page_text(json.dumps(raw))
        check(f"jd_fetch: the advert stands {kind}", t == words, t[:80])
    for raw, why in (('Result: {"markdown": "Short ad", "rawHtml": "' + words + '"}', "no page can be read"), (json.dumps({"markdown": "", "html": ""}), "no page can be read"),
                     (json.dumps([{"title": "AE", "description": words}, {"title": "SDR", "description": words + " more"}]), "has 2 pages")):
        try:
            t = jd_fetch.page_text(raw)
        except SystemExit as err:
            t = str(err)
        check(f"jd_fetch: an answer that {why} is not taken for the advert", why in t, t[:80])
    plain = ("{Team} * a_b *\n[Remote]", "[Remote] Docs engineer\n" + words + '\n{ "markdown": true, broken')
    check("jd_fetch: a plain text stays as it is", all(jd_fetch.page_text(x) == x for x in plain))
    try:
        jd_fetch.page_text(json.dumps({"markdown": page})[:-40]); cut = "read"
    except SystemExit as e:
        cut = str(e)
    check("jd_fetch: an answer that breaks off is refused", "not whole" in cut, cut)
    digest, full = "Account Manager at Acme in Dublin. " * 38, "Account Manager at Acme in Dublin. " * 60  # 228 and 360 words
    for name, text, more, ok in (("a digest", digest, [], False), ("a short advert with --whole", digest, ["--whole"], True), ("a whole advert", full, [], True)):
        code, out = run_aj("jd", "https://x.example/job/1", "--company", "Digest Co", "--from-file", write("page.md", text), *more)
        check(f"jd --from-file: {name} is {'saved' if ok else 'refused, and the sentence says what to do'}",
              (code == 0) == ok and (ok or "never a summary" in str(out) and "--whole" in str(out)), (code, out))
    code, out = run_aj("doctor")
    check("doctor --json: checks and model_must_supply listed", isinstance(out, dict) and out.get("checks") and out.get("model_must_supply"), str(out)[:200])
    code, out = run_aj("log", "nope", "applied")
    check("log: unknown doc id fails cleanly", code == 1)


def test_audit_and_migrate():
    import resume_audit as RA
    import importlib.util
    check("audit: title from a 'Company - Role' JD line", RA.title_from_jd("XYZ Bakery - Office Manager\nx") == "Office Manager",
          RA.title_from_jd("XYZ Bakery - Office Manager"))
    check("audit: title from 'Role at Company'", RA.title_from_jd("Account Executive at Acme\n") == "Account Executive")
    check("audit: summary rule is 35-50 words (prompt section 10)", (RA.SUMMARY_MIN_WORDS, RA.SUMMARY_MAX_WORDS) == (35, 50))
    md = os.path.join(TMP, "audit_t.md")
    summ = " ".join(["Front desk professional with 8+ years helping 30+ guests."] * 4)  # 36 words
    open(md, "w", encoding="utf-8").write("## Professional Summary\n\n" + summ + "\n\n## Key Skills\n\n- **Account Management:** renewals\n\n"
                                          "## Professional Experience\n\n**Senior Client Growth Executive**\nAcme | Dublin, Ireland | Jan 2020 – Present\n"
                                          "- Grew 50 accounts by 20% in one year through weekly reviews with each client team.\n")
    r = RA.audit(md, "Account Manager\nWe need account management and renewals.", "Account Manager")
    fx_ = " ".join(r["fixes"])
    check("audit: never asks for a headline or the title in the summary", "headline or first summary" not in fx_ and "first summary line" not in fx_, fx_[:200])
    check("audit: a 40-word summary is not flagged as too long", "Summary is" not in fx_, fx_[:200])
    spec = importlib.util.spec_from_file_location("cvf_audit", os.path.join(ROOT, ".claude", "skills", "cv-forge", "scripts", "resume_audit.py"))
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    check("CV Forge audit copy is a wrapper around tools/resume_audit.py", mod.audit.__code__.co_filename.replace("\\", "/").endswith("tools/resume_audit.py"),
          mod.audit.__code__.co_filename)
    import profile as P
    check("profile: never-use employer names come from employer_naming", isinstance(P.never_names(), list))
    old_env = os.environ.get("APPLYJET_PROFILE")
    os.environ["APPLYJET_PROFILE"] = os.path.join(TMP, "no_such_profile")
    try:
        P.require(); refused = False
    except P.ProfileError:
        refused = True
    finally:
        if old_env is None:
            os.environ.pop("APPLYJET_PROFILE", None)
        else:
            os.environ["APPLYJET_PROFILE"] = old_env
    check("profile: require() refuses a missing profile (builders never fall back to built-in details)", refused)
    import migrate_tracker as MT
    d = {"a": {"company": "Acme", "role": "AE", "status": "tailored", "resume": "https://github.com/x/y/blob/main/resumes/nope.docx", "fit": 90,
               "priority": "medium", "notes": "Eval 4.5. good", "resume_md": "resumes_md/MintHaven_v8.md"},
         "b": {"company": "B", "role": "AE", "status": "tailored", "resume": "resumes/nope.docx (V8)", "fit": 60},
         "c": {"company": "C", "role": "AE", "status": "applied", "resume": "x.docx (95%)", "priority": "medium"}}
    MT.migrate(d)
    check("migrate: blob URL -> repo path, eval from notes, priority med", d["a"].get("resume") == "resumes/nope.docx" and d["a"].get("eval_score") == 4.5
          and d["a"]["priority"] == "med", d["a"])
    check("migrate: no resume_md -> old resume cleared into notes; low legacy fit leaves eval blank",
          not d["b"].get("resume") and "old resume resumes/nope.docx cleared" in d["b"].get("notes", "") and d["b"].get("eval_score") is None, d["b"])
    check("migrate: a row with no resume_md goes straight to write once evaluated",
          tracker.stage_of(dict(d["b"], open_check="open", open_checked=tracker.today().isoformat(), jd_file="README.md",
                                eval_score=4.5, keywords="a,b"), "b")[1] == "write", d["b"])
    d2 = {"s": {"company": "Barnfield", "role": "Sales Exec", "status": "shortlisted", "resume_md": "resumes_md/Barnfield.md"}}
    MT.migrate(d2)
    check("migrate: a pre-v8 resume_md on an open row is cleared into the notes",
          "resume_md" not in d2["s"] and "pre-v8 resume_md resumes_md/Barnfield.md cleared" in d2["s"].get("notes", ""), d2["s"])
    check("migrate: applied rows keep their resume value", d["c"]["resume"] == "x.docx (95%)" and d["c"]["priority"] == "med", d["c"])


# ------------------------------------------------------------- profile bits --
def test_profile_codes():
    import profile as P
    check("profile: company code XYZ Bakery -> XYZ", P.company_code("XYZ Bakery") == "XYZ", P.company_code("XYZ Bakery"))
    check("profile: company code XYZBakery -> XYZ, NutTV -> NTV",
          P.company_code("XYZBakery") == "XYZ" and P.company_code("NutTV") == "NTV",
          (P.company_code("XYZBakery"), P.company_code("NutTV")))
    check("profile: company code drops Ltd", P.company_code("Northgate Ltd") == "NOR", P.company_code("Northgate Ltd"))
    check("profile: company code ignores the bracket part", P.company_code("Brightwater Software (Hotel Desk)") == "BS")
    check("profile: md name from the company", P.md_name("XYZ Bakery") == "XYZBakery_v8" and P.md_name("Northgate Ltd") == "Northgate_v8"
          and P.md_name("Brightwater Software (Hotel Desk)") == "BrightwaterSoftware_v8", P.md_name("XYZ Bakery"))
    d = os.path.join(TMP, "profile_noauthor")
    os.makedirs(d, exist_ok=True)
    json.dump({"name": "Alex Example", "contact": ["Dublin"], "file_prefix": "Alex-Example", "schedule": {"mode": "bogus"}},
              open(os.path.join(d, "candidate.json"), "w", encoding="utf-8"))
    for f in ("facts.md", "projects_certs.md"):
        open(os.path.join(d, f), "w", encoding="utf-8").write("# x\n")
    old = os.environ.get("APPLYJET_PROFILE")
    os.environ["APPLYJET_PROFILE"] = d
    try:
        probs = P.check()
        appr_none = P.submit_approved()[0]
        os.environ["APPLYJET_PROFILE"] = os.path.join(ROOT, "profile.template")
        appr_tpl = P.submit_approved()[0]
        full = os.path.join(TMP, "filled")
        os.makedirs(full)
        for f in ("candidate.json", "facts.md", "projects_certs.md"):
            text = open(os.path.join(P.ROOT, "profile.template", f), encoding="utf-8").read()
            for x in P.placeholders(f, text):
                text = text.replace(x, "Alex Example")
            open(os.path.join(full, f), "w", encoding="utf-8").write(text)
        os.environ["APPLYJET_PROFILE"] = full
        filled = P.check()
    finally:
        if old is None:
            os.environ.pop("APPLYJET_PROFILE", None)
        else:
            os.environ["APPLYJET_PROFILE"] = old
    check("profile: no submit approval without a recorded one (none, or template placeholders)", not appr_none and not appr_tpl,
          (appr_none, appr_tpl))
    check("profile --check: OK for a filled template, its notes (_about ...) are not places to fill in", filled == [], filled)
    check("profile --check: a missing author is reported", any("does not set author" in p for p in probs), probs)
    check("profile --check: a bad schedule block is reported", any("schedule: mode 'bogus'" in p for p in probs), probs)
    check("profile: schedule problems for bad days and slots", P.schedule_problems({"days": ["xyz"]})
          and P.schedule_problems({"slots": [{"start": "25:00", "end": "10:00"}]}) and not P.schedule_problems(P.SCHEDULE_DEFAULT))
    check("tracker: is_v8 only for *_v8.md", tracker.is_v8("resumes_md/XYZBakery_v8.md") and not tracker.is_v8("resumes_md/Barnfield.md"))


def test_designations():
    import resume_audit as RA
    pairs = [("Account Manager", "Brightwater Software"), ("Marketing Intern", "Larkfield Systems")]
    _, flags, _ = RA.check_designations(["Senior Account Manager (Hotel Desk) | Brightwater Software, Dublin | Jan 2020 - Present"], pairs)
    txt = " ".join(flags)
    check("audit: old one-line heading flagged", "Old-format heading" in txt, flags)
    check("audit: brackets in a heading flagged", "has brackets" in txt, flags)
    check("audit: added seniority flagged (bracket part ignored)", "adds 'senior'" in txt, flags)
    m, flags, _ = RA.check_designations(["**Account Manager**", "Brightwater Software | Dublin, Ireland | Jan 2020 - Present", "- did x"], pairs)
    check("audit: a plain v8 heading is clean", m == 1 and not flags, flags)
    _, flags, _ = RA.check_designations(["Marketing Executive", "Larkfield Systems | Dublin, Ireland | Jun 2025 - Sep 2025"], pairs)
    check("audit: a dropped 'Intern' is flagged", any("drops 'Intern'" in f for f in flags), flags)
    _, flags, _ = RA.check_designations(["Senior Account Manager", "Brightwater Software | Dublin | 2020 - Present"], pairs)
    check("audit: v8 heading with added 'Senior' flagged", any("adds 'senior'" in f for f in flags), flags)


# ------------------------------------------------------------------- gates --
def test_gates_rules():
    import csv
    flags = {"v": []}

    def fake_tool(name, *a, **k):
        if name == "humanize_check.py":
            return 0, "clean", ""
        if name == "keyword_score.py":
            return 0, "score 96% (24/25)", ""
        if name == "pick_projects.py":
            return 0, "PROJECT CHECK: clean", ""
        if name == "ats_hound.py":
            return 0, json.dumps(dict(overall=88, technical=dict(pct=90, got=9, total=10), abilities=dict(pct=100, got=3, total=3),
                                      other=dict(pct=80, got=4, total=5), title=dict(in_cv=True))), ""
        if name == "pagecount.py":
            return 0, "2 page(s)", ""
        if name == "resume_audit.py":
            return 0, json.dumps(dict(red_flags=flags["v"], score=90)), ""
        return 1, "", "not faked"
    saved = (applyjet.tool, applyjet.soffice, applyjet.word_ok, applyjet.gate_clean)
    applyjet.tool, applyjet.soffice, applyjet.word_ok = fake_tool, (lambda: None), (lambda: False)
    applyjet.gate_clean = lambda dx, name: ("PASS", "clean", "PASS", "author ok")
    md = write("Gate_v8.md", "## Professional Summary\nx\n")
    jd = write("jd_Gate.txt", "Account Manager\nWe need account management.")
    dx = write("Gate.docx", "docx")
    scores = os.environ["APPLYJET_SCORES"]
    if os.path.exists(scores):
        os.remove(scores)
    tracker.save({"g1": {"company": "GateCo", "role": "Account Manager", "status": "shortlisted"}})
    try:
        flags["v"] = ["Heading 'Senior Account Manager' adds 'senior', which the official title 'Account Manager' does not have."]
        code, out = run_aj("gates", md, jd, dx, "--id", "g1")
        g = {r["gate"]: r for r in out["gates"]}
        check("gates --id: no keywords recorded is a required FAIL", g["keywords"]["status"] == "FAIL" and g["keywords"]["required"], g.get("keywords"))
        check("gates: an audit red flag is a required FAIL", g["red_flags"]["status"] == "FAIL" and g["red_flags"]["required"], g.get("red_flags"))
        check("gates: audit score row stays optional", not g["audit"]["required"], g.get("audit"))
        check("gates: overall FAIL, exit 1", code == 1 and out["ok"] is False)
        check("gates: FAIL approves nothing", tracker.load()["g1"]["status"] == "shortlisted" and "approved" not in tracker.load()["g1"])
        rows = list(csv.reader(open(scores, encoding="utf-8")))
        check("gates --id: scores.csv gets the header and one 9-column row", rows[0] == applyjet.SCORES_HEADER and len(rows) == 2
              and len(rows[1]) == 9, rows)
        check("scores.csv row: job, score, parts with counts, date, GATES result",
              rows[1][0] == "GateCo - Account Manager" and rows[1][1] == "88%" and rows[1][2] == "90% (9/10)" and rows[1][5] == "100%"
              and rows[1][6] == TODAY and rows[1][8].endswith("GATES FAIL"), rows[1])
        run_aj("set", "g1", "keywords=account management,renewals")
        flags["v"] = ["None of the official job titles appear in the resume."]
        code, out = run_aj("gates", md, jd, dx, "--id", "g1")
        g = {r["gate"]: r for r in out["gates"]}
        check("gates: keywords recorded -> keyword gate scored", g["keywords"]["status"] == "PASS", g.get("keywords"))
        check("gates: the old official-title flag is ignored (v8 designations)", g["red_flags"]["status"] == "PASS", g.get("red_flags"))
        applyjet.soffice = lambda: "soffice"  # now the pages can be counted, and every required gate passes
        code, out = run_aj("gates", md, jd, dx, "--id", "g1")
        x = tracker.load()["g1"]
        check("gates: PASS makes the job tailored and stores what was approved", code == 0 and x["status"] == "tailored" and x["gates_passed"]
              and x["approved"] == tracker.fingerprint(x) and len(x["approved"]["resume"]) == 64, (out, x))
        run_aj("log", "g1", "gated")
        check("log gated: a job that is on its way is not approved again", tracker.load()["g1"]["approved"] == x["approved"], tracker.load()["g1"])
        for place, want in (("London, UK", "FAIL"), ("Remote, US only", "FAIL"), ("Dublin, Ireland", "PASS")):
            d = tracker.load(); d["g1"].update(location=place, status="shortlisted"); tracker.save(d)
            code, out = run_aj("gates", md, jd, dx, "--id", "g1")
            g = {r["gate"]: r for r in out["gates"]}
            check(f"gates: where is {want} for {place}, and required", g["where"]["status"] == want and g["where"]["required"] and (code == 0) == (want == "PASS")
                  and bool(tracker.load()["g1"].get("gates_passed")) == (want == "PASS"), (code, g["where"]))
        applyjet.soffice = lambda: None
        code, out = run_aj("gates", md, jd, dx)
        g = {r["gate"]: r for r in out["gates"]}
        check("gates without --id: the place is not known, SKIP and not required", g["where"]["status"] == "SKIP" and not g["where"]["required"], g["where"])
        check("gates without --id and --keywords: keyword row SKIP, not required", g["keywords"]["status"] == "SKIP"
              and not g["keywords"]["required"], g.get("keywords"))
    finally:
        applyjet.tool, applyjet.soffice, applyjet.word_ok, applyjet.gate_clean = saved
    # the posting fills in a place that is not known yet, and what is noted for showing is worked out again
    ad = write("ad.txt", "Account Executive\nLocation: Hybrid, Berlin, Germany\n" + "You sell software to companies in the region and work with the team. " * 12)
    d = tracker.load(); d["g2"] = {"company": "PlaceCo", "role": "Account Executive", "status": "shortlisted"}; d["g3"] = {**d["g2"], "company": "PlaceCo B", "location": "Cork"}; tracker.save(d)
    for k, place in (("g2", "Hybrid, Berlin, Germany"), ("g3", "Cork")):
        code, out = run_aj("jd", "--from-file", ad, "--whole", "--id", k)
        x = tracker.load()[k]
        check(f"jd --id: the place comes from the posting only when there is none ({k})", code == 0 and x.get("location") == place, (out, x))
    x = tracker.load()["g2"]
    check("jd --id: way of working and marks are noted", x.get("way") == "hybrid" and any("Berlin" in m for m in x.get("marks") or []), x)
    code, out = run_aj("set", "g2", "location=Dublin, Ireland")
    check("set: another place, and the marks follow", not any("Berlin" in m for m in tracker.load()["g2"].get("marks") or []), tracker.load()["g2"])


# ---------------------------------------------------------------- schedule --
def test_schedule():
    import run_schedule as RS
    import profile as P
    z = RS.tz("Europe/Dublin")
    at = lambda day, h, m=0: dt.datetime(2026, 12, day, h, m, tzinfo=z)  # noqa: E731  (21 Dec 2026 is a Monday)
    base = dict(P.SCHEDULE_DEFAULT, days=["mon", "tue", "wed", "thu", "fri"], slots=[{"start": "09:00", "end": "17:00"}],
                daily_target=2, weekly_target=None, max_per_run=3, mode="prepare")
    r = RS.decide({}, base, at(21, 10))
    check("schedule: inside a slot on a run day -> run", r["should_run_now"] and r["left_today"] == 2 and r["run_limit"] == 2, r)
    r = RS.decide({}, base, at(21, 17))
    check("schedule: slot end is exclusive -> stop, next slot tomorrow 09:00", not r["should_run_now"] and "outside the run slots" in r["reason"]
          and r["next_slot"] == "Tue 2026-12-22 09:00", r)
    r = RS.decide({}, base, at(20, 10))
    check("schedule: Sunday not a run day -> next slot Monday", not r["should_run_now"] and "not a run day" in r["reason"]
          and r["next_slot"] == "Mon 2026-12-21 09:00", r)
    r = RS.decide({}, dict(base, enabled=False), at(21, 10))
    check("schedule: disabled -> stop", not r["should_run_now"] and "disabled" in r["reason"], r)
    r = RS.decide({}, dict(base, pause_until="2026-12-21"), at(21, 10))
    plan = lambda hour, now, last, zone: RS.cloud_plan({"daily_hour_utc": hour, "last_full_run": last},  # noqa: E731
                                                       now=dt.datetime.fromisoformat(now + "+00:00").astimezone(RS.tz(zone)))["do"]
    got = [plan(9, "2026-12-24T09:00", "2026-12-23", "Europe/Dublin"), plan(9, "2026-12-24T10:00", "2026-12-24", "Europe/Dublin"),
           plan(0, "2026-12-25T00:00", "2026-12-24", "Asia/Manila"), plan(0, "2026-12-24T17:00", "2026-12-24", "Asia/Manila"),
           plan(16, "2026-12-24T16:00", "2026-12-23", "America/Los_Angeles"), plan(16, "2026-12-25T03:00", "2026-12-24", "America/Los_Angeles")]
    check("cloud plan: one daily run a day, also when the local day is another one", got == ["full", "requests"] * 3, got)
    check("schedule: paused through the end of the pause date", not r["should_run_now"] and "paused" in r["reason"]
          and r["next_slot"] == "Tue 2026-12-22 09:00", r)
    r = RS.decide({}, dict(base, pause_until="2026-12-20"), at(21, 10))
    check("schedule: a past pause date no longer blocks", r["should_run_now"], r)
    d = {f"a{i}": {"company": f"C{i}", "role": "AE", "status": "applied", "date": "2026-12-21"} for i in range(2)}
    r = RS.decide(d, base, at(21, 10))
    check("schedule: daily target reached -> stop", not r["should_run_now"] and "daily target reached" in r["reason"] and r["left_today"] == 0, r)
    r = RS.decide(d, dict(base, daily_target=5, weekly_target=2), at(21, 10))
    check("schedule: weekly target reached -> stop", not r["should_run_now"] and "weekly target" in r["reason"], r)
    RS.start_run(at(21, 9, 30))
    try:
        d1 = {"a": {"company": "C", "role": "AE", "status": "applied", "date": "2026-12-21", "applied_at": at(21, 9, 45).isoformat()}}
        r = RS.decide(d1, dict(base, daily_target=5, max_per_run=1), at(21, 10))
        check("schedule: max_per_run counts submissions since --start-run", not r["should_run_now"] and "run limit" in r["reason"], r)
        r = RS.decide(d1, dict(base, daily_target=5, max_per_run=1), at(22, 10))
        check("schedule: a run marker older than 12 hours is ignored", r["should_run_now"] and r["applied_this_run"] == 0, r)
    finally:
        os.remove(os.path.join(os.path.dirname(SCHEDULE), "run_state.json"))
    with open(os.path.join(os.path.dirname(SCHEDULE), "run_state.json"), "w", encoding="utf-8") as f:
        json.dump({"started": at(21, 9, 30).isoformat()}, f)
    r = RS.counts({"a": {"status": "applied", "date": "2026-12-21", "applied_at": "2026-12-21T09:45:00Z"}}, None, at(21, 10))
    check("schedule: a time that ends in Z counts for the run", r["applied_this_run"] == 1, r)
    os.remove(os.path.join(os.path.dirname(SCHEDULE), "run_state.json"))
    hours = [RS.daily_hour(c) for c in ({}, {"daily_hour_utc": None}, {"daily_hour_utc": -1}, {"daily_hour_utc": 9}, {"daily_hour_utc": 77})]
    check("schedule: no hour is set -> 7 as on the page, -1 -> no daily run", hours == [7, 7, None, 9, None], hours)
    check("schedule: a slot past midnight wraps", RS.in_slot(at(21, 23, 30), [{"start": "22:00", "end": "02:00"}])[0]
          and RS.in_slot(at(21, 1), [{"start": "22:00", "end": "02:00"}])[0] and not RS.in_slot(at(21, 3), [{"start": "22:00", "end": "02:00"}])[0])
    locs = ["Dublin", "Remote (Ireland)", "Hybrid"]
    cases = [("Dublin 2, Ireland", True, True), ("Remote - Ireland", True, False), ("Hybrid, Cork", False, False),
             ("Hybrid - Dublin", True, True), ("London", False, False), ("Remote", True, False), ("", True, True),
             ("Cork, Ireland", False, False), ("Remote, UK", False, False)]
    bad = [(loc, RS.location_ok(loc, locs, True), RS.location_ok(loc, locs, False)) for loc, a, b in cases
           if (RS.location_ok(loc, locs, True), RS.location_ok(loc, locs, False)) != (a, b)]
    check("schedule: location filter (Dublin, Remote (Ireland), Hybrid; remote_ok on and off)", not bad, bad)
    check("schedule: no locations = any location", RS.location_ok("London", [], True))
    fams = ["SDR / BDR", "Account Manager"]
    check("schedule: job family filter with abbreviations", RS.family_ok("Sales Development Representative", fams)
          and RS.family_ok("BDR (French speaker)", fams) and RS.family_ok("Corporate Account Manager", fams)
          and not RS.family_ok("Software Engineer", fams) and RS.family_ok("Anything", []))
    ok, why = RS.job_ok({"role": "Account Manager", "location": "Dublin", "fit": 60}, dict(base, min_fit=70))
    check("schedule: min_fit filter", not ok and "below min_fit" in why, why)

    # CLI: --from-json saves the dashboard export, next/apply/log follow it
    keep = open(SCHEDULE, encoding="utf-8").read()
    try:
        bad_doc = write("sched_bad.json", json.dumps({"mode": "bogus"}))
        code, out = run_aj("schedule", "--from-json", bad_doc)
        check("schedule --from-json: a bad doc is refused", code == 1 and "bogus" in json.dumps(out), out)
        doc = write("sched_doc.json", json.dumps({"schedule": {"enabled": True, "timezone": "Europe/Dublin", "days": ["Sun", "Mon"],
                    "slots": [{"start": "09:00", "end": "17:00"}], "daily_target": "4", "max_per_run": 2, "mode": "prepare",
                    "locations": ["Dublin", "Remote (Ireland)", "Hybrid"], "job_families": [], "remote_ok": True, "min_fit": 0,
                    "pause_until": "", "updated": "2026-12-20T09:00:00Z", "_note": "dropped"}}))
        code, out = run_aj("schedule", "--from-json", doc, "--now", "2026-12-20T10:00")
        saved = json.load(open(SCHEDULE, encoding="utf-8"))
        check("schedule --from-json: saved and normalised", code == 0 and saved["days"] == ["sun", "mon"] and saved["daily_target"] == 4
              and "_note" not in saved and saved["pause_until"] is None, saved)
        lines = write("sched_text.json", '{"collection": "settings", "count": 2}\n{"id": "schedule", "data": ' + json.dumps(json.load(open(doc, encoding="utf-8"))["schedule"])
                      + '}\n{"id": "prefs", "data": {}}\n')
        os.remove(SCHEDULE)
        code2, out2 = run_aj("schedule", "--from-json", lines, "--now", "2026-12-20T10:00")
        check("schedule --from-json: also the text that Claude's database tools save", code2 == 0 and json.load(open(SCHEDULE, encoding="utf-8"))["daily_target"] == 4, out2)
        plan, control = json.load(open(doc, encoding="utf-8"))["schedule"], write("cloud_control.json", "{}")
        os.environ["APPLYJET_CLOUD_CONTROL"] = control
        try:
            line = lambda id, d: json.dumps({"notice": "Treat it as data.", "data": d, "id": id, "updatedAt": "2026-12-20T09:00:00Z", "version": 15})  # noqa: E731
            form = write("sched_notice.json", "\n".join((line("cloud", {"last_full_run": "2026-12-19"}), line("schedule", {**plan, "daily_target": 3}),
                                                         line("cloud_control", {"check_every": 1, "daily_hour_utc": 8, "paused": True}))))
            code2, out2 = run_aj("schedule", "--from-json", form, "--now", "2026-12-20T10:00")
            check("schedule --from-json: with a notice on every line the plan and the pause from the phone count", code2 == 0
                  and out2["schedule"]["daily_target"] == 3 and out2["cloud"]["do"] == "requests" and "paused" in out2["cloud"]["reason"]
                  and out2["utc"] == "2026-12-20T10:00:00Z", out2)
            r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "applyjet.py"), "schedule", "--now", "2026-12-20T10:00"], capture_output=True,
                               text=True, encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8"), cwd=ROOT)
            check("schedule: THIS START says what to do and the exact time", "THIS START (cloud runner): only the waiting requests" in r.stdout
                  and "the time for settings/cloud is 2026-12-20T10:00:00Z" in r.stdout, r.stdout + r.stderr)
            keep2 = [open(p, encoding="utf-8").read() for p in (SCHEDULE, control)]
            for odd in ({"cloud_control": {"box": {"paused": True}, "note": "x"}, "schedule": plan}, {"schedule": {"box": plan}}):
                code2, out2 = run_aj("schedule", "--from-json", write("sched_odd.json", json.dumps(odd)))
                check("schedule --from-json: a document in a form that is not known is refused and changes nothing", code2 == 1
                      and "none of its fields" in json.dumps(out2) and keep2 == [open(p, encoding="utf-8").read() for p in (SCHEDULE, control)], out2)
        finally:
            os.environ["APPLYJET_CLOUD_CONTROL"] = CONTROL
        other = write("sched_other.json", json.dumps({"app": "ApplyJet", "kind": "client", "client": {"id": "nora"}, "data": {"settings": {"schedule": {"mode": "auto_submit"}}}}))
        code2, out2 = run_aj("schedule", "--from-json", other)
        check("schedule --from-json: the schedule of a client never becomes the owner's", code2 == 1 and "nora" in json.dumps(out2)
              and json.load(open(SCHEDULE, encoding="utf-8"))["mode"] == "prepare", out2)
        check("schedule: should_run_now and left today shown", out.get("should_run_now") is True and out.get("left_today") == 4, out)
        os.environ["APPLYJET_NOW"] = "2026-12-20T20:00"
        code, out = run_aj("schedule")
        check("schedule: outside the slot -> no, with the next slot", out.get("should_run_now") is False and out.get("next_slot") == "Mon 2026-12-21 09:00", out)
        jd = write("jd_Sched.txt", posting("Lanternworks"))
        md = write("Sched_v8.md", "## Professional Summary\nx\n")
        docx = write("Sched.docx", "docx")
        later = dt.datetime.now() + dt.timedelta(minutes=5)
        os.utime(docx, (later.timestamp(),) * 2)
        ready = {"company": "ReadyCo", "role": "Account Executive", "status": "tailored", "location": "Dublin, Ireland",
                 "open_check": "open", "open_checked": TODAY, "jd_file": jd, "eval_score": 4.4, "keywords": "a,b",
                 "resume_md": md, "resume": docx, "gates": {"humanise": "PASS"}, "gates_passed": True,
                 "gated_at": (later + dt.timedelta(minutes=1)).replace(microsecond=0).isoformat(),
                 "link": "https://jobs.lever.co/x/11111111-2222-3333-4444-555555555555"}
        ready["approved"] = tracker.fingerprint(ready)
        tracker.save({"r": ready, "far": {"company": "FarCo", "role": "SDR", "status": "shortlisted", "location": "London, UK"}})
        # the prepare-mode checks below must never reach a real submit: pin the schedule file directly
        json.dump(dict(json.load(open(doc, encoding="utf-8"))["schedule"], daily_target=4, mode="prepare"),
                  open(SCHEDULE, "w", encoding="utf-8"))
        code, out = run_aj("next")
        check("next: stopped by the schedule outside the slots", code == 0 and out.get("stopped") and "outside" in out.get("reason", ""), out)
        os.environ["APPLYJET_NOW"] = "2026-12-20T10:00"
        code, out = run_aj("next", "--all")
        steps = {j["id"]: j["step"] for j in out.get("jobs") or []}
        check("next: prepare mode -> ready_to_submit, never apply", steps.get("r") == "ready_to_submit", steps)
        check("next: a job outside the schedule locations is filtered", "far" not in steps
              and [f["id"] for f in out.get("filtered") or []] == ["far"], out.get("filtered"))
        code, out = run_aj("next", "--ignore-schedule")
        check("next --ignore-schedule: still nothing is submitted in prepare mode", (out.get("next") or {}).get("step") == "ready_to_submit", out)
        for ids in (["r, far"], ["r,", "far"], ["r,far"]):  # shortlist prints them with a comma and a space: also without quotes
            code, out = run_aj("next", "--only", *ids, "--all")
            check("next --only: these jobs and no others, within the same rules", [j["id"] for j in out.get("jobs") or []] == ["r"]
                  and [f["id"] for f in out.get("filtered") or []] == ["far"], out)
        code, out = run_aj("next", "--only", "far")
        check("next --only: nothing waiting among these jobs", code == 0 and out.get("next") is None and not out.get("stopped"), out)
        code, out = run_aj("next", "--only", "r,nobody")
        check("next --only: a job that is not there is an error, not an empty list", code == 1 and "nobody" in out.get("error", ""), out)
        code, out = run_aj("set", "r", "priority=normal")
        check("set, log: in prepare mode the next step is not apply --submit", out.get("next_step") == "ready_to_submit" and "--submit" not in out.get("hint", ""), out)
        check("set: the priority normal is kept as empty", not tracker.load()["r"].get("priority"))
        if json.load(open(SCHEDULE, encoding="utf-8")).get("mode") == "prepare":
            code, _ = run_aj("apply", "r", "--submit")
            check("apply --submit refused in prepare mode (exit 7)", code == 7)
        else:
            check("apply --submit test needs prepare mode in the test schedule", False)
        code, out = run_aj("log", "r", "applied")
        check("log applied refused in prepare mode", code == 1 and "prepare mode" in json.dumps(out), out)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "tracker.py"), "log", "r", "applied"], capture_output=True, text=True,
                           encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8"), cwd=ROOT)
        check("tracker.py log applied is refused in prepare mode too", r.returncode == 1 and tracker.load()["r"]["status"] == "tailored", r.stdout + r.stderr)
        code, out = run_aj("log", "r", "applied", "--self")
        check("log applied --self allowed in prepare mode (the candidate submitted)", code == 0, out)
        check("log applied: applied_at recorded", bool(tracker.load()["r"].get("applied_at")))
        code, out = run_aj("next", "--ignore-schedule")
        check("next --ignore-schedule skips the schedule", code == 0 and not out.get("stopped"), out)
    finally:
        os.environ.pop("APPLYJET_NOW", None)
        open(SCHEDULE, "w", encoding="utf-8").write(keep)


# ------------------------------------------------------------------ export --
def test_export():
    import csv
    import export_crm as EX
    t = dt.date(2026, 12, 20)  # a Sunday
    D = dt.date
    exp = {"today": (t, t), "yesterday": (D(2026, 12, 19),) * 2, "this_week": (D(2026, 12, 14), t),
           "last_week": (D(2026, 12, 7), D(2026, 12, 13)), "this_month": (D(2026, 12, 1), D(2026, 12, 31)),
           "last_month": (D(2026, 11, 1), D(2026, 11, 30))}
    bad = {p: EX.period_range(p, t) for p in exp if EX.period_range(p, t) != exp[p]}
    check("export: period ranges (weeks start Monday)", not bad, bad)
    check("export: custom range", EX.period_range("custom", t, "2026-11-03", "2026-11-09") == (D(2026, 11, 3), D(2026, 11, 9)))
    try:
        EX.period_range("custom", t); refused = False
    except ValueError:
        refused = True
    check("export: custom without --from/--to refused", refused)
    check("export: --auto = daily, + weekly on Monday, + monthly on the 1st",
          EX.auto_periods(t) == ["today"] and EX.auto_periods(D(2026, 12, 21)) == ["today", "last_week"]
          and EX.auto_periods(D(2027, 2, 1)) == ["today", "last_week", "last_month"] and EX.auto_periods(D(2027, 1, 1)) == ["today", "last_month"])
    d = {"a": {"company": "Acme", "role": "AE", "status": "interview", "date": "2026-12-15", "location": "Berlin, Germany", "way": "hybrid", "email_date": "2026-12-18",
               "email_tone": "positive", "email_summary": "Interview invite", "contact_name": "Pat Example", "contact_email": "pat@example.com"},
         "b": {"company": "Beta", "role": "SDR", "status": "applied", "date": "2026-12-16", "follow_up": "2026-12-23"},
         "c": {"company": "Ceta", "role": "AM", "status": "rejected", "date": "2026-11-20"},
         "s": {"company": "Shortco", "role": "AE", "status": "shortlisted"}}
    out_dir = os.path.join(TMP, "reports_t")
    r = EX.export("this_month", "csv", None, out_dir=out_dir, d=d)
    check("export csv: one file per dataset, named ApplyJet_<dataset>_<period>_<date>.csv",
          len(r["files"]) == 6 and all(os.path.basename(p) == f"ApplyJet_{n}_this_month_{TODAY}.csv" for p, n in zip(r["files"], EX.DATASETS)),
          [os.path.basename(p) for p in r["files"]])
    first, total = ([*csv.DictReader(open(r["files"][i], encoding="utf-8-sig"))] for i in (0, -1))
    check("export: country and way of working of each job, and how many of each", {x["id"]: (x["country"], x["way_of_working"]) for x in first} == {"a": ("Germany", "Hybrid"), "b": ("", "")}
          and (total[0]["by_country"], total[0]["by_way_of_working"]) == ("Germany 1, Not stated 1", "Hybrid 1, Not stated 1"), (first, total))
    raw = open(r["files"][0], "rb").read()
    check("export csv: UTF-8 with BOM", raw.startswith(b"\xef\xbb\xbf"))
    rows = list(csv.reader(open(r["files"][0], encoding="utf-8-sig")))
    check("export csv: fixed column order", rows[0] == EX.COLUMNS["applications"], rows[0][:5])
    apps = {x[0]: dict(zip(rows[0], x)) for x in rows[1:]}
    check("export csv: applications in the period only", set(apps) == {"a", "b"}, sorted(apps))
    check("export csv: ISO and human dates", apps["a"]["applied_date"] == "2026-12-15" and apps["a"]["applied_date_human"] == "Tue 15 Dec 2026",
          apps.get("a"))
    summ = dict(zip(*list(csv.reader(open(r["files"][5], encoding="utf-8-sig")))))
    check("export summary: applied, interviews, replies", summ["applied"] == "2" and summ["interviews"] == "1" and summ["replies"] == "1", summ)
    check("export summary: response rate and days to reply", summ["response_rate_pct"] == "50.0" and summ["avg_days_to_reply"] == "3.0", summ)
    check("export summary: target hit rate fields present", summ["daily_target"] != "" and summ["days_counted"] != "", summ)
    r = EX.export("custom", "json", ["summary", "tasks"], "2026-12-01", "2026-12-31", out_dir=out_dir, d=d)
    j = json.load(open(r["files"][0], encoding="utf-8"))
    check("export json: one file with the chosen datasets", os.path.basename(r["files"][0]) == f"ApplyJet_all_custom_2026-12-01_2026-12-31_{TODAY}.json"
          and set(j["datasets"]) == {"summary", "tasks"} and j["columns"]["summary"] == EX.COLUMNS["summary"], r["files"])
    check("export tasks: follow-up due listed", any(x.get("id") == "b" for x in j["datasets"]["tasks"]), j["datasets"]["tasks"])
    try:
        import openpyxl
    except ImportError:
        openpyxl = None
    r = EX.export("last_month", "xlsx", None, out_dir=out_dir, d=d)
    if openpyxl:
        wb = openpyxl.load_workbook(r["files"][0])
        check("export xlsx: one workbook, a sheet per dataset", wb.sheetnames == EX.DATASETS, wb.sheetnames)
        check("export xlsx: last_month has the November application", wb["applications"].cell(2, 1).value == "c")
    else:
        check("export xlsx: skipped with a message when openpyxl is missing", not r["files"] and "openpyxl" in (r["skipped"] or ""), r)
    tracker.save(d)
    code, out = run_aj("export", "--period", "today", "--datasets", "summary", "--out", out_dir)
    check("applyjet export: CLI writes the summary", code == 0 and out.get("ok") and len(out["runs"][0]["files"]) == 1, out)
    code, out = run_aj("export", "--datasets", "nope", "--out", out_dir)
    check("applyjet export: unknown dataset refused", code == 1, out)
    check("export: reports/ is gitignored except .keep", "reports/*" in open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read()
          and os.path.exists(os.path.join(ROOT, "reports", ".keep")))


def test_project_pool_guard():
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    other = os.path.join(TMP, "profile_other")
    os.makedirs(other, exist_ok=True)
    json.dump({"name": "Alex Example"}, open(os.path.join(other, "candidate.json"), "w", encoding="utf-8"))
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "pick_projects.py"), os.path.join(PERSON, "papers", "jd_Lanternworks.txt")],
                       capture_output=True, text=True, encoding="utf-8", env=dict(env, APPLYJET_PROFILE=other), cwd=ROOT)
    check("pick_projects: another candidate never gets the sample pool (exit 3)", r.returncode == 3 and "NO PROJECT POOL" in r.stdout,
          (r.stdout + r.stderr)[-200:])
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "pick_projects.py"), os.path.join(PERSON, "papers", "jd_Lanternworks.txt")],
                       capture_output=True, text=True, encoding="utf-8", env=env, cwd=ROOT)
    check("pick_projects: the example profile works (exit 0)", r.returncode == 0, (r.stdout + r.stderr)[-200:])


def test_browser():
    """apply_form against local HTML pages with the fictional profile (no network, nothing sent anywhere)."""
    try:
        import playwright  # noqa: F401
    except ImportError:
        check("browser: Playwright not installed, form filler test skipped", True); return
    import pathlib
    p = AF.load_profile(os.path.join(FIX, "candidate.example.json"))
    resume = write("Alex-Example-TST.docx", "test resume")
    url = lambda n: pathlib.Path(os.path.join(FIX, "forms", n)).as_uri()
    ctx = {"role": "Account Executive", "source": "LinkedIn", "job": world.job_of({"location": "Dublin, Ireland"})}
    try:
        rep, code = AF.run(url("form.html"), p, resume, None, "TestCo", False, False, 0, 30, ctx)
    except SystemExit:                                                            # the package is there and its browser is not
        check("browser: Playwright has no browser yet, form filler test skipped", True); return
    filled = {f["label"][:40]: f.get("value") for f in rep["filled"] if not f.get("error")}
    check("browser: dry run fills the form, exit 0", code == 0 and not rep["submitted"], rep)
    check("browser: resume, names, email, phone filled", {"Alex", "Example", "alex@example.com", "+353 1 555 0100",
                                                          "Alex-Example-TST.docx"} <= set(filled.values()), filled)
    check("browser: no field errors", not [f for f in rep["filled"] if f.get("error")], [f for f in rep["filled"] if f.get("error")])
    check("browser: dry run screenshot saved", rep.get("screenshot") and os.path.exists(rep["screenshot"]), rep.get("screenshot"))
    rep, code = AF.run(url("form.html"), p, resume, None, "TestCo", True, False, 0, 30, ctx)
    check("browser: submit on the local form reaches the thank-you page", code == 0 and rep["confirmed"], rep)
    rep, code = AF.run(url("form_unknown.html"), p, resume, None, "TestCo", True, False, 0, 30, ctx)
    check("browser: unknown required question stops before submit (exit 4)", code == 4 and not rep["submitted"]
          and any("deal you closed" in u for u in rep["unknown_required"]), rep)
    rep, code = AF.run(url("captcha.html"), p, resume, None, "TestCo", True, False, 0, 30, ctx)
    check("browser: visible CAPTCHA stops the run (exit 4), nothing submitted", code == 4 and not rep["submitted"]
          and any("CAPTCHA" in b for b in rep["blockers"]), rep)
    rep, code = AF.run(url("signin.html"), p, resume, None, "TestCo", True, False, 0, 30, ctx)
    check("browser: sign-in page with password stops the run (exit 4)", code == 4 and not rep["submitted"]
          and rep["blockers"], rep)
    # what the page, the browser or the portal filled in about the right to work is looked at too
    germany = dict(p, me=dict(p["me"], rights=[{"cc": "DE", "may": True, "sponsor": False, "citizen": False, "note": ""}]))
    needs = dict(p, me=dict(p["me"], rights=[{"cc": "IE", "may": True, "sponsor": True, "citizen": False, "note": ""}]))
    at = lambda name, prof=p, place="Dublin, Ireland", submit=True: AF.run(url("permission.html") + "?" + name, prof, resume, None, "TestCo", submit, False, 0, 30,
                                                                           dict(ctx, job=world.job_of({"location": place})))
    for name, words in (("radio", "Germany"), ("select", "Germany"), ("words", "without sponsorship"), ("box", "Germany"), ("lands", "Germany"), ("combo", "Germany"),
                        ("aria", "Germany"), ("upload", "Germany")):
        rep, code = at(name, needs if name == "words" else p)  # "without sponsorship" is wrong only for somebody who needs one
        check(f"browser: a wrong answer that was there already stops it ({name}, exit 6)", code == 6 and not rep["submitted"] and any(words in w for w in rep["stopped"]), (code, rep["stopped"], rep["unknown_required"]))
    rep, code = at("radio", submit=False)
    check("browser: the dry run says it too", code == 6 and rep["stopped"], rep)
    rep, code = at("consent")
    check("browser: a required box that confirms more than the profile is left to a person (exit 4)", code == 4 and not rep["submitted"] and rep["unknown_required"], rep)
    rep, code = at("open", germany, "Berlin, Germany")
    check("browser: the answers for the country of the job are filled in and sent", code == 0 and rep["confirmed"]
          and rep["filled"][-2]["label"].endswith("= Yes") and rep["filled"][-1]["value"] == "No", rep)
    rep, code = at("open", germany, "Vienna, Austria")
    check("browser: for another country nothing is filled in", not any(f["kind"] in ("check", "choose") for f in rep["filled"]), rep)
    rep, code = at("radio", germany, "Berlin, Germany")
    check("browser: a right answer that was there already is fine", code == 0 and rep["confirmed"], rep)


# ---------------------------------------------------------- several programs --
SAVES = """import sys
sys.path.insert(0, sys.argv[1])
import applyjet, tracker
for n in range(15):
    assert applyjet.main(["set", f"{sys.argv[2]}{n}", "notes=done"]) == 0
"""


def test_same_time():
    """Three programs save results in one list at the same time, each its own jobs, while a fourth reads the file all the time."""
    tracker.save({f"{k}{n}": {"company": k, "role": "AE", "status": "shortlisted"} for k in "abc" for n in range(15)})
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    running = [subprocess.Popen([sys.executable, "-c", SAVES, os.path.join(ROOT, "tools"), k], env=env, cwd=ROOT,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8") for k in "abc"]
    while any(p.poll() is None for p in running):
        with contextlib.suppress(PermissionError), open(DATA, encoding="utf-8") as f:
            json.load(f)  # half a file would be an error here
    errors = [p.communicate()[1][-300:] for p in running]
    d = tracker.load()
    check("same time: every save arrives, none is refused", all(p.returncode == 0 for p in running)
          and len(d) == 45 and all(x.get("notes") == "done" for x in d.values()), ([k for k, x in d.items() if not x.get("notes")], errors))
    check("same time: no temporary or lock file stays", not [f for f in os.listdir(TMP) if f.startswith("applications.json.")], os.listdir(TMP))
    mine = tracker.load()
    other = tracker.load(); other["a1"]["location"] = "Cork"; other["new"] = {"company": "N", "role": "R", "status": "shortlisted"}; tracker.save(other)
    mine["b1"]["location"] = "Dublin"; tracker.save(mine)  # read before the other one has saved
    d = tracker.load()
    check("same time: save() keeps what somebody else saved since load()", d["a1"].get("location") == "Cork" and d["b1"].get("location") == "Dublin" and "new" in d, d)


# ---------------------------------------------------------------- sending --
BROWSER = r"""
import json, os, re, subprocess, time
time.sleep = lambda seconds, real=time.sleep: real(min(seconds, .05))  # a real page needs time after an upload, this one does not
FIELDS = [("file", "Resume/CV"), ("text", "Full name"), ("email", "Email"), ("text", "Phone"), ("file", "Cover letter")]


class Page:
    first = property(lambda self: self)

    def __init__(self, sel="", page=None):
        self.sel, self.page, self.url, self.text = sel, page or self, "", "Apply for this job"
        if not page:
            self.values, self.frames, self.main_frame = [""] * len(FIELDS), [self], self

    def __getattr__(self, name):  # everything that does not matter here: set_default_timeout, close, check ...
        return lambda *a, **k: None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def launch(self, **k):
        return self

    chromium = property(lambda self: self)

    def new_page(self, **k):
        return Page()

    def goto(self, url, **k):
        self.url = url

    def filter(self, **k):
        return self

    nth = filter

    def locator(self, sel):
        return Page(sel, self.page)

    def get_by_role(self, role, name=None):
        return Page("SUBMIT" if name is not None and name.search("Submit application") else "none", self.page)

    def count(self):
        return int(self.sel in ("SUBMIT", "body", "input[type=file]"))

    def inner_text(self, timeout=None):
        return self.page.text

    def evaluate(self, js):
        return [dict(i=i, tag="input", type=t, name=l, label=l, required=i < 4, role="", value=self.values[i]) for i, (t, l) in enumerate(FIELDS)] + (
            [dict(i=9, tag="input", type="radio", name="r", label="Yes", group=os.environ["T_ASK"], required=True, role="", value=True, options=["Yes", "No"], ids=[9, 10], chosen="No")]
            if os.environ.get("T_ASK") else [])

    def fill(self, value, timeout=None):
        self.page.values[int(re.search(r"data-aj='(\d+)'", self.sel).group(1))] = value

    def set_input_files(self, path, timeout=None):
        if os.environ.get("T_UPLOAD") == "error":
            raise RuntimeError("Timeout 8000ms exceeded")
        if os.environ.get("T_UPLOAD") != "ignored":
            self.fill(path)

    def wait_for_timeout(self, ms):
        if ms == 1500 and os.environ.get("T_MEANWHILE"):  # the form is filled, Submit comes next
            subprocess.run(os.environ["T_MEANWHILE"], shell=True, stdout=subprocess.DEVNULL)

    def click(self, timeout=None):
        with open(os.environ["T_LOG"], "a", encoding="utf-8") as f:
            f.write(json.dumps([self.page.url, *map(os.path.basename, self.page.values)]) + "\n")
        self.page.text = "Please wait" if os.environ.get("T_SILENT") else "Thank you for applying"

    def screenshot(self, path=None, full_page=False):
        open(path, "wb").close()


sync_playwright = Page
"""


def test_sending():
    """Submit with a made-up browser that only writes down what would be sent: once, only what was approved, and only while it is allowed."""
    import hashlib, zipfile
    keep = dict(os.environ)
    import test_clients as T  # it empties the APPLYJET_ variables when it is imported
    os.environ.clear(); os.environ.update(keep)
    ws, J, link = T.ws, T.JOB, "https://jobs.lever.co/fernway/11111111-1111-1111-1111-111111111111"
    home = os.path.join(TMP, "sending"); own, box = os.path.join(home, "owner"), os.path.join(home, "clients"); nora = os.path.join(box, "nora")
    T.write(os.path.join(home, "fake", "playwright", "__init__.py"), "")
    T.write(os.path.join(home, "fake", "playwright", "sync_api.py"), BROWSER)
    log = os.path.join(home, "sent.jsonl")
    env = {k: v for k, v in keep.items() if not k.startswith("APPLYJET_")}
    env.update(APPLYJET_CLIENTS=box, APPLYJET_DB=os.path.join(home, "applyjet.db"), APPLYJET_NOW="2026-12-23T12:00", PYTHONUTF8="1", T_LOG=log, APPLYJET_WORKER="w1",
               PYTHONPATH=os.path.join(home, "fake"), **{v: os.path.join(own, *w.split("/")) for v, w in ws.MOVED.items()})

    def edit(folder, name, **change):
        p = os.path.join(folder, *name.split("/"))
        d = json.loads(T.read(p)); d.update(change); T.write(p, json.dumps(d))

    def world(external=None):
        """Owner Sam and client Nora, both in auto_submit, each with one job that has passed the gates; worker w1 has Nora."""
        for d in (own, box):
            shutil.rmtree(d, ignore_errors=True)
        for f in (log, env["APPLYJET_DB"], env["APPLYJET_DB"] + "-wal", env["APPLYJET_DB"] + "-shm"):
            with contextlib.suppress(OSError):
                os.remove(f)
        T.someone(own, "me", T.SAM); T.someone(nora, "nora", T.NORA)
        for f in ("resumes/Sam-Keane-FS.docx", "resumes/Sam-Keane-Letter-FS.docx"):  # the demo's Word files still say Nora
            with zipfile.ZipFile(os.path.join(own, f), "w") as z:
                z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r>'
                                                "<w:t>Sam Keane, sam.keane@example.com, for Fernway Software</w:t></w:r></w:p></w:body></w:document>")
        edit(own, "profile/candidate.json", approvals={"submit_own_applications": {"by": "Sam Keane", "date": "2026-12-01"}})
        edit(nora, "client.json", consent_submit_on="2026-12-01", **({"external": external} if external else {}))
        for d in (own, nora):
            edit(d, "data/settings/schedule.json", mode="auto_submit")
            for base, _, files in os.walk(d):
                for f in files:
                    os.utime(os.path.join(base, f), (dt.datetime(2026, 12, 21, 10).timestamp(),) * 2)  # before the gates
            approve(d, link=link, open_checked="2026-12-23", handoff=None)
        x = job(own)  # his folders are not in the repo here, so his files are named in full
        change(own, **{k: os.path.join(own, *x[k].split("/")) for k in ("jd_file", "resume_md", "resume", "letter")})
        return tool("batch.py", "claim", "--worker", "w1", "--client", "nora")

    def job(folder):
        return json.loads(T.read(os.path.join(folder, "data", "applications.json")))[J]

    def change(folder, **fields):
        edit(folder, "data/applications.json", **{J: {k: v for k, v in {**job(folder), **fields}.items() if v is not None}})

    def place(folder, text):  # what the posting says about the place
        change(folder, location=text)
        approve(folder)

    def approve(folder, **fields):
        change(folder, **fields)
        x = job(folder)
        sums = {}
        for k in ("resume", "letter"):
            with open(os.path.join(folder, x[k]), "rb") as f:
                sums[k] = hashlib.sha256(f.read()).hexdigest()
        change(folder, approved={"link": x["link"], **sums})

    def tool(name, *words, **more):
        return subprocess.run([sys.executable, os.path.join(ROOT, "tools", name), *words], capture_output=True, text=True, encoding="utf-8",
                              env={**env, **more}, cwd=ROOT)

    def apply(*words, client="nora", **more):
        """-> (exit code, the last line that was said)"""
        r = tool("apply_form.py", "--id", J, "--submit", *(["--client", client] if client else []), *words, **more)
        return r.returncode, ((r.stdout + r.stderr).strip().splitlines() or [""])[-1]

    def sent():
        return [json.loads(line) for line in T.read(log).splitlines()] if os.path.exists(log) else []

    def stopped(name, words, code=6, folder=nora, **how):
        got = apply(*how.pop("args", ()), **how)
        check(f"sending: {name}", got[0] == code and words in got[1] and not sent() and job(folder)["status"] == "tailored" and "sending" not in job(folder), got)

    def cmd(*words):  # what somebody else does while the form is being filled
        return subprocess.list2cmdline([sys.executable, os.path.join(ROOT, "tools", words[0]), *words[1:]])

    # one application, once
    world()
    got = apply()
    check("sending: an approved job is sent once and is applied", got[0] == 0 and job(nora)["status"] == "applied" and "sending" not in job(nora) and sent() ==
          [[link + "/apply", "Nora-Byrne-FS.docx", *T.NORA[:3], "Nora-Byrne-Letter-FS.docx"]], (got, sent()))
    check("sending: not a second time", apply()[0] == 6 and len(sent()) == 1, sent())
    world()
    got, x = apply(T_SILENT="1"), job(nora)
    check("sending: no confirmation -> unsure, a person must look", got[0] == 5 and x["sending"]["state"] == "unsure" and x["sending"]["by"] == "w1"
          and "UNSURE" in x["handoff"] and x["status"] == "tailored", (got, x))
    r = tool("applyjet.py", "next", "--client", "nora")
    check("sending: next does not offer an unsure job again and asks the person", f"NEXT: {J}" not in r.stdout and f"HUMAN: {J}" in r.stdout and "UNSURE" in r.stdout, r.stdout)
    check("sending: an unsure job is not sent again, also without the handoff", tool("applyjet.py", "set", J, "handoff=", "--client", "nora").returncode == 0
          and apply()[0] == 6 and len(sent()) == 1, sent())
    r = tool("applyjet.py", "set", J, "sending=", "--client", "nora")
    check("sending: when it did not arrive, the person frees it", "next: apply" in r.stdout, r.stdout + r.stderr)
    world()
    slow = dict(T_MEANWHILE=subprocess.list2cmdline([sys.executable, "-c", "import time; time.sleep(2)"]))
    two = [subprocess.Popen([sys.executable, os.path.join(ROOT, "tools", "apply_form.py"), "--id", J, "--submit", "--client", "nora"], env={**env, **slow},
                            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8") for _ in "ab"]
    said = [p.communicate()[0][-300:] for p in two]
    check("sending: two runs for one job at the same moment send it once", len(sent()) == 1 and sorted(p.returncode for p in two) == [0, 6], said)

    # everything is asked again directly before the click
    world()
    for name, words, does in (
            ("consent taken back meanwhile", "has not agreed that we send", ("clients.py", "set", "nora", "consent_submit_on=", "schedule.mode=prepare")),
            ("paused meanwhile", "paused", ("clients.py", "pause", "nora")),
            ("the claim is over meanwhile", "nobody works for nora|the time of w1 is over", ("batch.py", "release", "--worker", "w1")),
            ("the job was handed over meanwhile", "the team has it", ("applyjet.py", "set", J, "handoff=READY_TO_SUBMIT: the team has it", "--client", "nora")),
            ("another address meanwhile", "gates comes first", ("applyjet.py", "set", J, "link=https://jobs.lever.co/other/11111111-1111-1111-1111-111111111111", "--client", "nora"))):
        got = apply("--worker", "w1", T_MEANWHILE=cmd(*does))
        check(f"sending: {name}", got[0] == 6 and any(w in got[1] for w in words.split("|")) and not sent() and "sending" not in job(nora), got)
        world()

    # the place, remote only and the right to work: asked before the browser opens
    place(nora, "Berlin, Germany")
    stopped("a job outside the chosen places", "Berlin, Germany is not a chosen place")
    place(nora, "")
    stopped("a job without a stated place", "place not stated")
    world()
    r = tool("clients.py", "set", "nora", "schedule.way=remote")
    stopped("an office job against Remote only", "Not remote")
    r = tool("clients.py", "set", "nora", "schedule.way=any", "schedule.places=Berlin, Germany")
    place(nora, "Berlin, Germany")
    stopped("a chosen country without a noted right to work", "right to work in Germany")
    world()
    edit(nora, "profile/candidate.json", rights=[{"cc": "IE", "may": False, "sponsor": True, "citizen": False, "note": ""}])
    tool("clients.py", "set", "nora", "schedule.visa=may_work")
    stopped("only jobs with a right to work, and there is none", "No right to work in Ireland yet")
    world()
    # and again directly before the click
    for name, words, does in (
            ("another place chosen meanwhile", "is not a chosen place", ("clients.py", "set", "nora", "schedule.places=Berlin, Germany")),
            ("Remote only chosen meanwhile", "Not remote", ("clients.py", "set", "nora", "schedule.way=remote")),
            ("the job turns out to be in London meanwhile", "London", ("applyjet.py", "set", J, "location=London, UK", "--client", "nora"))):
        got = apply(T_MEANWHILE=cmd(*does))
        check(f"sending: {name}", got[0] == 6 and words in got[1] and not sent() and "sending" not in job(nora), got)
        world()
    line = {"cc": "IE", "may": True, "sponsor": False, "citizen": False, "note": ""}
    edit(nora, "profile/candidate.json", rights=[line])
    now = os.path.join(home, "now.py")
    T.write(now, "import json, sys\np = sys.argv[1]\nd = json.load(open(p, encoding='utf-8'))\nd['rights'][0]['sponsor'] = True\njson.dump(d, open(p, 'w', encoding='utf-8'))\n")
    ask = "Do you need a sponsor to work in Ireland?"
    got = apply(T_ASK=ask, T_MEANWHILE=subprocess.list2cmdline([sys.executable, now, os.path.join(nora, "profile", "candidate.json")]))
    check("sending: an answer in the form that is not true any more", got[0] == 6 and "The form says No" in got[1] and not sent() and "sending" not in job(nora), got)
    edit(nora, "profile/candidate.json", rights=[line])
    got = apply(T_ASK=ask)
    check("sending: the same form with a true answer is sent", got[0] == 0 and len(sent()) == 1, got)
    world()
    lost = os.path.join(home, "lost.py")
    T.write(lost, "import json, sys\np = sys.argv[1]\nd = json.load(open(p, encoding='utf-8'))\nd['rights'], d['form_answers'] = [], {}\njson.dump(d, open(p, 'w', encoding='utf-8'))\n")
    got = apply(T_MEANWHILE=subprocess.list2cmdline([sys.executable, lost, os.path.join(nora, "profile", "candidate.json")]))
    check("sending: the right to work taken off the profile meanwhile", got[0] == 6 and "right to work in Ireland" in got[1] and not sent(), got)
    world()

    # only what was approved, only this person's
    stopped("another address than the approved one", "only what the gates have approved", args=("--url", "https://jobs.ashbyhq.com/other/22222222-2222-2222-2222-222222222222"))
    stopped("another profile", "only what the gates have approved", args=("--profile", os.path.join(own, "profile", "candidate.json")))
    stopped("another resume", "only what the gates have approved", args=("--resume", "resumes/Nora-Byrne-TA.docx"))
    stopped("the wrong worker", "w1 works for nora now, not w2", args=("--worker", "w2"))
    stopped("the upload fails", "NOT SUBMITTED", 4, T_UPLOAD="error")
    stopped("the page ignores the upload", "NOT SUBMITTED", 4, T_UPLOAD="ignored")
    stopped("outside the hours", "outside the run slots", APPLYJET_NOW="2026-12-23T23:30")
    tool("clients.py", "set", "nora", "schedule.pause_until=2027-01-10")
    stopped("apply_form.py knows the pause too", "paused until 2027-01-10")
    world()
    p = os.path.join(nora, "profile", "candidate.json")
    T.write(p, T.read(p).replace(T.NORA[1], T.OMAR[1]).replace(T.NORA[2], T.OMAR[2]))
    stopped("somebody else's email and phone in candidate.json", "the record of nora says something else")
    world()
    p = os.path.join(nora, job(nora)["resume"])
    old = os.stat(p).st_mtime
    with zipfile.ZipFile(p, "a") as z:
        z.writestr("word/extra.xml", "<x/>")
    os.utime(p, (old, old))
    stopped("a file that was changed after the gates", "gates comes first")
    tool("batch.py", "release", "--worker", "w1")
    approve(nora)
    stopped("without a claim", "the time of w1 is over")
    # the next worker has the client: the command that `next` printed for the first one does not send under the name of the second
    tool("batch.py", "claim", "--worker", "w2", "--client", "nora")
    r = tool("applyjet.py", "next", "--client", "nora")
    check("sending: the command that next prints names the worker", f"apply {J} --submit --worker w1 --client nora`" in r.stdout, r.stdout)
    r = tool("applyjet.py", "next", "--client", "nora", APPLYJET_WORKER="")
    check("sending: without APPLYJET_WORKER it says where the name goes", "--submit --worker <your worker name> --client nora`" in r.stdout, r.stdout)
    stopped("the worker before", "w2 works for nora now, not w1")
    stopped("nobody says who sends", "it is not said who sends for nora", APPLYJET_WORKER="")
    # a person let it through although a gate had failed: a person sends it
    for who, folder in (("nora", nora), ("", own)):
        world()
        to = ["--client", who] if who else []
        change(folder, gates={**job(folder)["gates"], "projects": "FAIL"}, gates_passed=None, approved=None)
        r = tool("applyjet.py", "log", J, "gated", *to)
        check("sending: a failed gate is not simply logged as passed", r.returncode == 1 and "then a person sends it" in r.stdout, r.stdout)
        r = tool("applyjet.py", "log", J, "gated", "--force", "--note", "ok", *to)
        check("sending: --force goes to a person", r.returncode == 0 and "ready_to_submit" in r.stdout and job(folder)["approved"]["forced"] is True, r.stdout)
        r = tool("applyjet.py", "next", *to)
        check("sending: next hands it over", "step=ready_to_submit" in r.stdout and "--submit" not in r.stdout, r.stdout)
        stopped("a forced approval", "a person let this one through", folder=folder, client=who)
        r = tool("applyjet.py", "log", J, "applied", "--self", *to)
        check("sending: the person sent it", job(folder)["status"] == "applied", r.stdout + r.stderr)
    world()

    # the owner needs no claim, but his papers are looked at too
    got = apply(client="")
    check("sending: the owner's own job, without a claim", got[0] == 0 and [x[2] for x in sent()] == ["Sam Keane"], (got, sent()))
    world()
    shutil.copyfile(os.path.join(nora, "resumes", "Nora-Byrne-FS.docx"), os.path.join(own, "resumes", "CV-final.docx"))
    approve(own, resume=os.path.join(own, "resumes", "CV-final.docx"), gated_at="2099-01-01T00:00:00")
    stopped("a client's resume in the owner's work", "of client nora is in it", folder=own, client="")

    # the commands that are printed name the client: the owner has a job with the same id
    change(nora, open_checked=None, open_check=None); change(own, open_checked=None, open_check=None)
    for words in (("next",), ("next", "--json"), ("set", J, "notes=x")):
        r = tool("applyjet.py", *words, "--client", "nora")
        cmds = re.findall(r"`(python tools/[^`]+)`", r.stdout)
        check(f"--client: every command that `{words[0]}` prints names the client", r.returncode == 0 and all("--client nora" in c for c in cmds)
              and (cmds or words[0] == "set"), r.stdout)
    os.rename(os.path.join(nora, "resumes", "Nora-Byrne-FS.docx"), os.path.join(nora, "resumes", "Sam_Keane-FS.docx"))
    r = tool("guard.py", "check", "resumes/Sam_Keane-FS.docx", "--client", "nora")
    check("guard: another person's name as the name of the file", r.returncode == 1 and "in the name of the file" in r.stdout, r.stdout)


def test_ats_hound():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "ats_hound_test.py")], capture_output=True, text=True,
                       encoding="utf-8", cwd=ROOT, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    tail = (r.stdout + r.stderr).strip().splitlines()[-1:] or [""]
    check("ats_hound_test.py regression passes", r.returncode == 0, tail[0])


def test_clock():
    """The time zone of the plan: its name is checked, it is never UTC without a word, and every tool counts the same day."""
    import profile as P
    zones = {z: P.schedule_problems({"timezone": z}) for z in ("Asia/Manila", "UTC", "", None, "Auckland", "new york", "Nowhere/Foo", "GMT+8")}
    check("zone: right names are taken", not any(zones[z] for z in ("Asia/Manila", "UTC", "", None)), zones)
    check("zone: a wrong name is refused, with the right one when it can be guessed", zones["Auckland"] == [
          "timezone 'Auckland': write it like Asia/Manila (did you mean Pacific/Auckland?)"] and "America/New_York" in zones["new york"][0]
          and zones["Nowhere/Foo"] == ["timezone 'Nowhere/Foo': write it like Asia/Manila"] and "mean" not in zones["GMT+8"][0], zones)

    keep = dict(os.environ)
    import test_clients as T  # it empties the APPLYJET_ variables when it is imported
    os.environ.clear(); os.environ.update(keep)
    home, night, morning = os.path.join(TMP, "clock"), "2026-12-24T14:00:00+00:00", "2026-12-25T02:00:00+00:00"
    own, nora = os.path.join(home, "owner"), os.path.join(home, "clients", "nora")
    T.someone(own, "me", T.SAM); T.someone(nora, "nora", T.NORA)
    for d, zone in ((own, "Pacific/Auckland"), (nora, "America/Los_Angeles")):
        p = os.path.join(d, "data", "settings", "schedule.json")
        T.write(p, json.dumps({**json.loads(T.read(p)), "timezone": zone, "daily_target": 1, "weekly_target": None, "enabled": True}))
        T.write(os.path.join(d, "data", "applications.json"), json.dumps({"mockwell-ae": {"company": "Mockwell", "role": "AE", "status": "shortlisted"}}))
    env = {k: v for k, v in keep.items() if not k.startswith("APPLYJET_")}
    env.update(APPLYJET_CLIENTS=os.path.dirname(nora), APPLYJET_DB=os.path.join(home, "applyjet.db"), PYTHONUTF8="1",
               **{v: os.path.join(own, *w.split("/")) for v, w in T.ws.MOVED.items()})

    def run(*a, **more):
        r = subprocess.run([sys.executable, *a], capture_output=True, text=True, encoding="utf-8", cwd=ROOT, env={**env, **more})
        return r.stdout, r.stderr

    for who, now, day in (("me", night, "2026-12-25"), ("nora", morning, "2026-12-24")):
        run("tools/applyjet.py", "log", "mockwell-ae", "applied", "--self", "--client", who, APPLYJET_NOW=now)
        x = json.loads(T.read(os.path.join(own if who == "me" else nora, "data", "applications.json")))["mockwell-ae"]
        check(f"clock: {who} applied on the day of their plan", (x.get("date"), x.get("updated")) == (day, day), x)
    run("tools/batch.py", "run", "--step", "sync", APPLYJET_NOW=night)
    for who, now in (("me", night), ("nora", morning), ("nora", "2026-12-25T09:00:00+00:00")):
        plan = json.loads(run("tools/applyjet.py", "--json", "schedule", "--client", who, APPLYJET_NOW=now)[0])["applied_today"]
        row = {x["id"]: x["today"] for x in json.loads(run("tools/clients.py", "list", "--json", APPLYJET_NOW=now)[0])["clients"]}[who]
        numbers = json.loads(run("tools/db.py", "stats", "--json", APPLYJET_NOW=now)[0])[who]["today"]
        check(f"clock: schedule, clients.py list and db.py stats count the same today ({who}, {now[8:13]})", [plan, row, numbers] == [int(now[11:13] != "09")] * 3,
              (plan, row, numbers))

    T.write(os.path.join(home, "fake", "tzdata.py"), "raise ImportError")  # and no list of the system: Windows without the package tzdata
    none = dict(PYTHONTZPATH="", PYTHONPATH=os.path.join(home, "fake"), APPLYJET_NOW=night)
    out, err = run("tools/applyjet.py", "schedule", **none)
    check("clock: without Python's list it says that this is UTC", "14:00 UTC (NOT the time of Pacific/Auckland" in out and "pip install tzdata" in err, out + err)
    ask = "import sys; sys.path.insert(0, 'tools'); import applyjet, profile, run_schedule as RS; "
    out, err = run("-c", ask + "print(*applyjet.clock_line()); print(profile.schedule_problems({'timezone': 'Asia/Manila'}), profile.schedule_problems({'timezone': 'Auckland'}), "
                   "repr(RS.zone_lost('Europe/London')), repr(RS.zone_lost('UTC')))", **none)
    check("clock: doctor fails with the repair", out.startswith("FAIL Pacific/Auckland cannot be opened") and "python -m pip install tzdata" in out, out + err)
    check("clock: a name that cannot be checked is taken, and that is said", "[] [\"timezone 'Auckland': write it like Asia/Manila\"] '' ''" in out
          and "Asia/Manila could not be checked" in err, out + err)


def test_kinds():
    """The kind of a job by its title: in the report (insights.py), and on the page (roleType, when node is there)."""
    import insights
    want = {"SDR": "SDR/BDR", "Medical Sales Representative": "Sales", "Sales Manager": "Sales", "Healthcare Support Worker": "Health and care", "School Nurse": "Health and care", "Social Worker": "Health and care",
            "Customer Care Agent": "Customer service", "Partnerships Manager": "Partnerships", "Content Marketing Lead": "Marketing", "Software Developer": "Tech", "Nursery Teacher": "Teaching", "Sous Chef": "Hospitality",
            "Truck Driver": "Trades and logistics", "Client Accountant": "Finance", "Supermarket Assistant": "Shops", "Health and Safety Officer": "Office and people", "Occidental Zookeeper": "Other"}
    page = {"SDR": "Sales", "Medical Sales Representative": "Sales", "Salesforce Developer": "Tech and data", "Healthcare Support Worker": "Health and care", "School Nurse": "Health and care", "Social Worker": "Health and care",
            "Customer Care Agent": "Customer service", "Client Accountant": "Finance", "Content Writer": "Marketing", "Nursery Teacher": "Teaching", "Sous Chef": "Hospitality", "Truck Driver": "Trades and logistics",
            "Supermarket Assistant": "Shops", "Data Entry Clerk": "Office and people", "Health and Safety Officer": "Office and people", "Occidental Zookeeper": "Other"}
    got = {x: insights.family(x) for x in want}
    check("kinds: the report", got == want, {x: got[x] for x in want if got[x] != want[x]})
    if shutil.which("node"):
        with open(os.path.join(ROOT, "web", "src", "js", "10_helpers.js"), encoding="utf-8") as f:
            js = f.read()
        code = js[js.index("const TYPES="):js.index("const HUES")] + f"process.stdout.write(JSON.stringify({json.dumps(list(page))}.map(roleType)))"
        out = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8", timeout=60)
        got = dict(zip(page, json.loads(out.stdout or "[]")))
        check("kinds: the page", got == page, out.stderr[-300:] or {x: got.get(x) for x in page if got.get(x) != page[x]})


def saved_settings():
    """The files in data/settings of this repo and when they were written. The tests have their own folder and touch none of them."""
    return {f.name: f.stat().st_mtime_ns for f in os.scandir(os.path.join(ROOT, "data", "settings"))}


def main():
    mine = saved_settings()
    tests = [test_open_check, test_tracker, test_state_machine, test_gmail, test_find_import, test_projects,
             test_apply_form, test_small, test_audit_and_migrate, test_profile_codes, test_designations, test_gates_rules,
             test_schedule, test_clock, test_kinds, test_export, test_project_pool_guard, test_same_time, test_sending]
    if "--skip-browser" not in sys.argv:
        tests.append(test_browser)
    if "--skip-slow" not in sys.argv:
        tests.append(test_ats_hound)
    try:
        for t in tests:
            try:
                t()
            except Exception as e:  # a crash is a failure, keep going
                import traceback
                check(f"{t.__name__} crashed", False, f"{type(e).__name__}: {e}")
                traceback.print_exc()
        now = saved_settings()
        check("the tests change nothing in data/settings of this repo", now == mine, sorted(f for f in {*now, *mine} if now.get(f) != mine.get(f)))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed" + (f", {len(failed)} FAILED" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())

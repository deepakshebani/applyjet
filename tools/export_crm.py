"""export_crm.py: reports from the tracker (data/applications.json) for a period, or a file that a CRM can import.

  python tools/applyjet.py export --period today|yesterday|this_week|last_week|this_month|last_month|custom
                                  [--from YYYY-MM-DD --to YYYY-MM-DD] [--format csv|xlsx|json]
                                  [--datasets applications,activity,contacts,companies,tasks,summary] [--auto]
  python tools/applyjet.py export --for hubspot [--period ...]       a CSV in the form HubSpot imports, with every
                                  application or those applied to in a period. The apps, their columns and stage names are
                                  in config/crm_presets.json (list: python tools/connect.py --list). The dashboard makes
                                  the same file: Customize > Connections. tools/connect.py sends without a file.
  (or python tools/export_crm.py with the same options; --client <id> for a client)

Files: reports/ApplyJet_<dataset|all>_<period>_<date>.<ext>, where <date> is the run date (time zone of the schedule) and a custom
period is written custom_<from>_<to>. CSV writes one file per dataset (UTF-8 with BOM so Excel opens it cleanly);
XLSX writes one workbook with a sheet per dataset (needs openpyxl; without it the export is skipped with a message);
JSON writes one file with every dataset. One dataset alone is named after the dataset.
Columns are fixed and ordered (COLUMNS below). Every date column comes twice: ISO (2026-12-20) and human (Sun 20 Dec 2026).
Own stages and own fields of the board (Customize in the dashboard) add columns at the end of applications: board_stage and
custom.<field>.
Weeks start on Monday. All dates are in the time zone of the schedule (zoneinfo; tools/run_schedule.py has the fallback rule).

Datasets
  applications  jobs applied to in the period (the tracker "date" field); country and way_of_working say where the work is
  activity      one row per event in the period: applied, employer reply, follow-up sent, gates run, open-check
  contacts      named contacts on jobs with activity in the period
  companies     one row per company with activity in the period: jobs, applied, interviews, offers, rejections
  tasks         follow-ups due in the period, jobs handed to the human, interviews to prepare
  summary       applied, interviews, offers, response rate, average days to reply, target hit rate (days that met
                the daily target / days in the period so far), and how many went to each country and way of working

--auto (last step of each daily run, AGENTS.md): the daily report (period today), plus last_week on a Monday and
last_month on the 1st of the month. reports/ is gitignored (only reports/.keep is in git).
"""
import argparse, collections, csv, datetime as dt, json, os, sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import config as C  # noqa: E402  first: with --client it points the others to the client's files
import tracker  # noqa: E402
import run_schedule as RS  # noqa: E402

PERIODS = ["today", "yesterday", "this_week", "last_week", "this_month", "last_month", "custom"]
DATASETS = ["applications", "activity", "contacts", "companies", "tasks", "summary"]
APPLIED = RS.APPLIED_STATUSES

COLUMNS = {
    "applications": ["id", "company", "role", "location", "country", "way_of_working", "status", "stage", "source", "applied_date", "applied_date_human",
                     "follow_up", "follow_up_human", "eval_score", "fit", "ats_score", "priority", "email_tone",
                     "email_date", "email_date_human", "email_summary", "contact_name", "contact_email", "self_applied",
                     "resume", "link", "notes"],
    "activity": ["date", "date_human", "type", "id", "company", "role", "status", "detail"],
    "contacts": ["contact_name", "contact_email", "company", "role", "id", "status", "last_activity", "last_activity_human"],
    "companies": ["company", "jobs_tracked", "applied_in_period", "interviews", "offers", "rejections", "replies",
                  "last_activity", "last_activity_human"],
    "tasks": ["due_date", "due_date_human", "type", "id", "company", "role", "status", "detail"],
    "summary": ["period", "from", "from_human", "to", "to_human", "applied", "interviews", "offers", "rejections",
                "replies", "response_rate_pct", "avg_days_to_reply", "daily_target", "days_counted", "days_target_hit",
                "target_hit_rate_pct", "generated", "timezone", "by_country", "by_way_of_working"],
}


def columns_of(name):
    """The columns of a dataset: the fixed ones, for applications also the person's own stages and fields."""
    if name != "applications":
        return COLUMNS[name]
    fields = [f["k"] for f in C.cfg("pipeline").get("fields") or [] if isinstance(f, dict) and f.get("k")]
    return COLUMNS[name] + (["board_stage"] if any(c.get("base") for c in C.columns()) else []) + [f"custom.{k}" for k in fields]


# ------------------------------------------------------------------ dates --
def human(iso):
    if not iso:
        return ""
    try:
        return dt.date.fromisoformat(str(iso)[:10]).strftime("%a %d %b %Y")
    except ValueError:
        return ""


ZONE = "Europe/Dublin"  # build() sets the one of the schedule


def day_of(v):
    """YYYY-MM-DD from a date or an ISO datetime (datetimes with a zone are converted to the zone of the schedule)."""
    if not v or not isinstance(v, str):
        return None
    if len(v) == 10:
        try:
            return dt.date.fromisoformat(v).isoformat()
        except ValueError:
            return None
    try:
        t = dt.datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t.astimezone(RS.tz(ZONE)) if t.tzinfo else t).date().isoformat()


def period_range(period, today, d_from=None, d_to=None):
    """-> (from date, to date) inclusive."""
    if period == "today":
        return today, today
    if period == "yesterday":
        y = today - dt.timedelta(days=1)
        return y, y
    monday = today - dt.timedelta(days=today.weekday())
    if period == "this_week":
        return monday, monday + dt.timedelta(days=6)
    if period == "last_week":
        return monday - dt.timedelta(days=7), monday - dt.timedelta(days=1)
    first = today.replace(day=1)
    if period == "this_month":
        nxt = (first + dt.timedelta(days=32)).replace(day=1)
        return first, nxt - dt.timedelta(days=1)
    if period == "last_month":
        last = first - dt.timedelta(days=1)
        return last.replace(day=1), last
    if period == "custom":
        if not (d_from and d_to):
            raise ValueError("--period custom needs --from YYYY-MM-DD and --to YYYY-MM-DD")
        a, b = dt.date.fromisoformat(d_from), dt.date.fromisoformat(d_to)
        if b < a:
            raise ValueError("--to is before --from")
        return a, b
    raise ValueError(f"unknown period {period!r}")


# --------------------------------------------------------------- datasets --
def events(k, x):
    """(day, type, detail) for every dated event on one tracker row."""
    ev = []
    if x.get("status") in APPLIED and x.get("date"):
        ev.append((day_of(x["date"]), "applied", "self-applied" if x.get("self_applied") else (x.get("applied_via") or "")))
    if x.get("email_date"):
        ev.append((day_of(x["email_date"]), "reply", f"{x.get('email_tone') or ''}: {x.get('email_summary') or ''}".strip(": ")))
    if x.get("followed_up"):  # the tools write the day, the dashboard writes true and the time in followed_up_at
        ev.append((day_of(x.get("followed_up_at")) or day_of(x["followed_up"]), "follow_up_sent", ""))
    if x.get("gated_at"):
        ev.append((day_of(x["gated_at"]), "gates", "PASS" if x.get("gates_passed") else "FAIL"))
    if x.get("open_checked"):
        ev.append((day_of(x["open_checked"]), "open_check", x.get("open_check") or ""))
    return [e for e in ev if e[0]]


def build(d, a, b, sch, now):
    global ZONE
    ZONE = sch.get("timezone") or "Europe/Dublin"
    A, B = a.isoformat(), b.isoformat()
    inside = lambda day: bool(day) and A <= day <= B  # noqa: E731
    out = {k: [] for k in DATASETS}
    active = {}
    for k, x in sorted(d.items()):
        evs = [e for e in events(k, x) if inside(e[0])]
        for day, typ, det in evs:
            out["activity"].append(dict(date=day, date_human=human(day), type=typ, id=k, company=x.get("company"),
                                        role=x.get("role"), status=x.get("status"), detail=det))
        if evs:
            active[k] = max(e[0] for e in evs)
        ad = day_of(x.get("date")) if x.get("status") in APPLIED else None
        if inside(ad):
            country, way = RS.place_words(x)
            out["applications"].append(dict(
                id=k, company=x.get("company"), role=x.get("role"), location=x.get("location"), country=country, way_of_working=way, status=x.get("status"),
                stage=tracker.stage_of(x, k)[0], source=x.get("source"), applied_date=ad, applied_date_human=human(ad),
                follow_up=x.get("follow_up") or "", follow_up_human=human(x.get("follow_up")), eval_score=x.get("eval_score"),
                fit=x.get("fit"), ats_score=x.get("ats_score"), priority=x.get("priority"), email_tone=x.get("email_tone"),
                email_date=day_of(x.get("email_date")) or "", email_date_human=human(x.get("email_date")),
                email_summary=x.get("email_summary"), contact_name=x.get("contact_name"), contact_email=x.get("contact_email"),
                self_applied=bool(x.get("self_applied")), resume=x.get("resume"), link=x.get("link"), notes=x.get("notes"),
                board_stage=x.get("board_stage"), **{f"custom.{c}": v for c, v in (x.get("custom") or {}).items()}))
        # tasks
        fu = x.get("follow_up")
        if x.get("status") == "applied" and fu and inside(fu) and not x.get("followed_up") and x.get("email_tone") not in ("positive", "negative"):
            out["tasks"].append(dict(due_date=fu, due_date_human=human(fu), type="follow_up", id=k, company=x.get("company"),
                                     role=x.get("role"), status=x.get("status"), detail="draft a follow-up (drafts only)"))
        if x.get("handoff") and x.get("status") not in tracker.TERMINAL | APPLIED:
            t = now.date().isoformat()
            out["tasks"].append(dict(due_date=t, due_date_human=human(t), type="handoff", id=k, company=x.get("company"),
                                     role=x.get("role"), status=x.get("status"), detail=x["handoff"]))
        if x.get("status") == "interview":
            t = day_of(x.get("email_date")) or now.date().isoformat()
            out["tasks"].append(dict(due_date=t, due_date_human=human(t), type="interview", id=k, company=x.get("company"),
                                     role=x.get("role"), status=x.get("status"), detail=x.get("iv_format") or "prepare with the interview coach"))
    out["activity"].sort(key=lambda r: (r["date"], r["id"], r["type"]))
    out["tasks"].sort(key=lambda r: (r["due_date"], r["type"], r["id"]))
    for k, last in sorted(active.items()):
        x = d[k]
        if x.get("contact_name") or x.get("contact_email"):
            out["contacts"].append(dict(contact_name=x.get("contact_name") or "", contact_email=x.get("contact_email") or "",
                                        company=x.get("company"), role=x.get("role"), id=k, status=x.get("status"),
                                        last_activity=last, last_activity_human=human(last)))
    cos = {}
    for k, x in d.items():
        c = (x.get("company") or "").strip()
        if not c:
            continue
        e = cos.setdefault(c.lower(), dict(company=c, jobs_tracked=0, applied_in_period=0, interviews=0, offers=0,
                                           rejections=0, replies=0, last_activity="", last_activity_human="", _active=False))
        e["jobs_tracked"] += 1
        if k in active:
            e["_active"] = True
            if active[k] > e["last_activity"]:
                e["last_activity"], e["last_activity_human"] = active[k], human(active[k])
            applied_here = x.get("status") in APPLIED and inside(day_of(x.get("date")))
            e["applied_in_period"] += applied_here
            e["interviews"] += x.get("status") in ("interview", "offer")
            e["offers"] += x.get("status") == "offer"
            e["rejections"] += x.get("status") == "rejected"
            e["replies"] += inside(day_of(x.get("email_date")))
    out["companies"] = sorted(({k: v for k, v in e.items() if k != "_active"} for e in cos.values() if e["_active"]),
                              key=lambda r: (-r["applied_in_period"], r["company"].lower()))
    # summary (over the jobs applied to in the period)
    apps = out["applications"]
    replied = [r for r in apps if r["email_tone"] in ("positive", "negative") and r["email_date"]]
    gaps = [(dt.date.fromisoformat(r["email_date"]) - dt.date.fromisoformat(r["applied_date"])).days for r in replied
            if r["email_date"] >= r["applied_date"]]
    target = int(sch.get("daily_target") or 0)
    last_day = min(b, now.date())
    per_day = {}
    for r in apps:
        per_day[r["applied_date"]] = per_day.get(r["applied_date"], 0) + 1
    days = [(a + dt.timedelta(days=i)).isoformat() for i in range(max(0, (last_day - a).days + 1))]
    days = [x for x in days if x[:10] and (not sch.get("days") or RS.DAYS[dt.date.fromisoformat(x).weekday()] in sch["days"])]
    hit = sum(1 for x in days if target and per_day.get(x, 0) >= target)
    split = lambda column: ", ".join(f"{k} {n}" for k, n in collections.Counter(r[column] or "Not stated" for r in apps).most_common())
    out["summary"] = [dict(
        period="", **{"from": A, "from_human": human(A), "to": B, "to_human": human(B)},
        applied=len(apps), interviews=sum(r["status"] in ("interview", "offer") for r in apps),
        offers=sum(r["status"] == "offer" for r in apps), rejections=sum(r["status"] == "rejected" for r in apps),
        replies=len(replied), response_rate_pct=round(100 * len(replied) / len(apps), 1) if apps else 0.0,
        avg_days_to_reply=round(sum(gaps) / len(gaps), 1) if gaps else "", daily_target=target or "",
        days_counted=len(days), days_target_hit=hit if target else "",
        target_hit_rate_pct=round(100 * hit / len(days), 1) if target and days else "",
        generated=now.replace(microsecond=0).isoformat(), timezone=sch.get("timezone") or "Europe/Dublin",
        by_country=split("country"), by_way_of_working=split("way_of_working"))]
    return out


# ----------------------------------------------------------------- writers --
def cell(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "yes" if v else "no"
    return v


def write_csv(path, name, rows):
    cols = columns_of(name)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([cell(r.get(c)) for c in cols])


def write_xlsx(path, data):
    try:
        import openpyxl
        from openpyxl.styles import Font
    except ImportError:
        return False
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in data.items():
        ws, cols = wb.create_sheet(name[:31]), columns_of(name)
        ws.append(cols)
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append([cell(r.get(c)) for c in cols])
        ws.freeze_panes = "A2"
        for i, col in enumerate(cols, 1):
            width = max([len(str(col))] + [len(str(cell(r.get(col)))) for r in rows[:200]])
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = min(60, max(10, width + 2))
    wb.properties.creator = "ApplyJet"
    wb.save(path)
    return True


def reports_dir(out_dir=None):
    out_dir = out_dir or os.environ.get("APPLYJET_REPORTS") or C.home("reports")
    os.makedirs(out_dir, exist_ok=True)
    return out_dir


def export_for(app, period=None, d_from=None, d_to=None, out_dir=None):
    """The import file for one app: every application, or those applied to in the period. -> the same dict as export()."""
    import connect
    now = RS.now_local(RS.effective()[0])
    a, b = period_range(period, now.date(), d_from, d_to) if period else (None, None)
    rows = connect.pick_apps(connect.read_apps(tracker.load()), connect.choose(app)[0])
    if period:
        rows = [(k, x) for k, x in rows if x.get("status") in APPLIED and a.isoformat() <= (day_of(x.get("date")) or "") <= b.isoformat()]
    label = "all" if not period else period if period != "custom" else f"custom_{a.isoformat()}_{b.isoformat()}"
    path = os.path.join(reports_dir(out_dir), f"ApplyJet_{app}_{label}_{now.date().isoformat()}.csv")
    n = connect.import_file(app, rows, path)
    return dict(period=label, files=[path], skipped=None, counts={"applications": n}, how=connect.choose(app)[0].preset.get("how") or [],
                **({"from": a.isoformat(), "to": b.isoformat()} if period else {}))


def export(period, fmt="csv", datasets=None, d_from=None, d_to=None, out_dir=None, d=None):
    """Write the files. -> dict(files, skipped, from, to, counts)."""
    datasets = [x for x in (datasets or DATASETS) if x]
    bad = [x for x in datasets if x not in DATASETS]
    if bad:
        raise ValueError(f"unknown dataset(s) {bad}; use {','.join(DATASETS)}")
    sch = RS.effective()[0]
    now = RS.now_local(sch)
    a, b = period_range(period, now.date(), d_from, d_to)
    data_all = build(tracker.load() if d is None else d, a, b, sch, now)
    label = period if period != "custom" else f"custom_{a.isoformat()}_{b.isoformat()}"
    for r in data_all["summary"]:
        r["period"] = label
    data = {k: data_all[k] for k in datasets}
    out_dir = reports_dir(out_dir)
    stamp = now.date().isoformat()
    base = lambda name, ext: os.path.join(out_dir, f"ApplyJet_{name}_{label}_{stamp}.{ext}")  # noqa: E731
    files, skipped = [], None
    if fmt == "csv":
        for name, rows in data.items():
            p = base(name, "csv"); write_csv(p, name, rows); files.append(p)
    elif fmt == "json":
        p = base(datasets[0] if len(datasets) == 1 else "all", "json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(dict(period=label, **{"from": a.isoformat(), "to": b.isoformat()}, timezone=sch.get("timezone"),
                           columns={k: columns_of(k) for k in data},
                           datasets={k: [{c: r.get(c) for c in r if c in columns_of(k)} for r in v] for k, v in data.items()}),
                      f, ensure_ascii=False, indent=1, default=str)
        files.append(p)
    elif fmt == "xlsx":
        p = base(datasets[0] if len(datasets) == 1 else "all", "xlsx")
        if write_xlsx(p, data):
            files.append(p)
        else:
            skipped = "openpyxl is not installed: XLSX export skipped (pip install openpyxl, or use --format csv)"
    else:
        raise ValueError(f"unknown format {fmt!r}")
    return dict(period=label, files=files, skipped=skipped, counts={k: len(v) for k, v in data.items()},
                **{"from": a.isoformat(), "to": b.isoformat()})


def auto_periods(today):
    """The daily report, plus last_week on a Monday and last_month on the 1st."""
    p = ["today"]
    if today.weekday() == 0:
        p.append("last_week")
    if today.day == 1:
        p.append("last_month")
    return p


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="export_crm", description=__doc__.splitlines()[0])
    ap.add_argument("--period", choices=PERIODS, help="default: today, with --for everything")
    ap.add_argument("--from", dest="date_from"); ap.add_argument("--to", dest="date_to")
    ap.add_argument("--format", default="csv", choices=["csv", "xlsx", "json"])
    ap.add_argument("--datasets", default=",".join(DATASETS))
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--for", dest="for_app", metavar="APP", help="a CSV that this app can import: hubspot, pipedrive ...")
    ap.add_argument("--out", dest="out_dir")
    ap.add_argument("--json", action="store_true")
    a = C.add_client(ap).parse_args(argv)
    sets = [x.strip() for x in a.datasets.split(",") if x.strip()]
    try:
        if a.for_app:
            runs = [export_for(a.for_app, a.period, a.date_from, a.date_to, a.out_dir)]
        elif a.auto:
            sch = RS.effective()[0]
            runs = [export(p, a.format, sets, out_dir=a.out_dir) for p in auto_periods(RS.now_local(sch).date())]
        else:
            runs = [export(a.period or "today", a.format, sets, a.date_from, a.date_to, a.out_dir)]
    except (ValueError, C.ConfigError) as e:
        print(json.dumps(dict(ok=False, error=str(e))) if a.json else f"EXPORT FAILED: {e}")
        return 1
    for r in runs:
        r["files"] = [C.rel(p) for p in r["files"]]
    if a.json:
        print(json.dumps(dict(ok=True, runs=runs), ensure_ascii=False, indent=1))
    else:
        for r in runs:
            print(r["period"] + (f" ({r['from']} to {r['to']})" if r.get("from") else "") + ": " + ", ".join(f"{k} {v}" for k, v in r["counts"].items()))
            for p in r["files"]:
                print("  " + p)
            for n, step in enumerate(r.get("how") or [], 1):
                print(f"  {n}. {step}")
            if r["skipped"]:
                print("  SKIPPED: " + r["skipped"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

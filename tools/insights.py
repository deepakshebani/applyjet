"""Job-hunt results analytics + coaching.

  python tools/insights.py [--client <id>]    # print JSON and save data/insights.json (of that client, tools/ws.py)

Reads data/applications.json (+ data/scores.csv for ATS scores) and works out what is getting replies and interviews:
funnel, rates by job board / role family / country / work pattern / ATS score / fit, weekly pace, time to first reply,
stale applications, follow-ups due, and plain-English coaching tips (with public benchmarks from Huntr's
Q2-2026 report of 103k applications). Scout and Screener read data/insights.json "focus" to aim the search.
"""
import csv, json, os, re, statistics, sys
from collections import defaultdict
from datetime import datetime, timedelta

import run_schedule as RS
import world
import ws

APPS = ws.path("data", "applications.json")
SCORES = ws.path("data", "scores.csv")
OUT = ws.path("data", "insights.json")
OWNER = ws.client() == ws.ME  # one tip names the owner's own numbers
BEST = "your best true number"
SUBMITTED = {"applied", "interview", "offer", "rejected"}  # what counts as sent, the same in every tool and in the dashboard
BENCH = {"tailored_interview_rate": 5.71, "untailored_interview_rate": 3.09, "google_rate": 7.91, "linkedin_rate": 3.36,
         "source": "Huntr Q2 2026 Job Search Trends (103k applications)"}


def d(s):
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def board(src):
    s = str(src or "").lower()
    for k, n in [("linkedin", "LinkedIn"), ("indeed", "Indeed"), ("greenhouse", "Greenhouse"), ("ashby", "Ashby"), ("workday", "Workday"), ("lever", "Lever"),
                 ("workable", "Workable"), ("irishjobs", "IrishJobs"), ("wellfound", "Wellfound"), ("recruit", "Recruiter"), ("email", "Email"), ("company", "Company site"), ("career", "Company site")]:
        if k in s:
            return n
    return "Other"


def family(role):
    r = str(role or "").lower()
    for pat, n in [(r"\b(sdr|bdr|sales development|business development rep)", "SDR/BDR"), (r"account executive|\bae\b|closer", "Account Executive"),
                   (r"account manag|client (success|manager)|key account", "Account Manager"), (r"customer success|\bcsm\b|customer experience|onboarding", "Customer Success"),
                   (r"\bsales\b|outbound", "Sales"), (r"\bnurs(e|es|ing)\b|(?<!customer )(?<!client )\bcare\b|carer|caregiver|clinic|health(?! (and|&) safety)|medic|pharma|therap|social work|support worker|midwi|\bdent(al|ist)", "Health and care"),
                   (r"customer|client (service|support|relation|care)|\bsupport (agent|advis|represent|specialist|associate|team)|(call|contact) cent|help ?desk", "Customer service"),
                   (r"partnerships", "Partnerships"), (r"\bmarketing|\bmarketer|campaign|\bgrowth\b|\bcrm\b|social media|\bseo\b|\bppc\b|\bbrand|\bcontent\b", "Marketing"),
                   (r"analyst|operations|admin|coordinator|salesforce", "Ops / Analyst"),
                   (r"engineer|developer|software|devops|\bit\b|\bqa\b|\bdata\b(?! entry)|programmer", "Tech"), (r"teach|tutor|lectur|school|nursery|childcare|early years", "Teaching"),
                   (r"\bcook\b|chef|kitchen|barista|hotel|waiter|waitress|housekeep|catering", "Hospitality"),
                   (r"weld|electric|plumb|carpent|mechanic|machin|fabricat|driver|warehouse|technician|courier|forklift", "Trades and logistics"),
                   (r"account|financ|payroll|audit|bookkeep", "Finance"), (r"retail|\bshop\b|\bstore\b|supermarket|cashier", "Shops"),
                   (r"assistant|office|reception|secretar|data entry|\bhr\b|human resources|recruit", "Office and people"),
                   ]:
        if re.search(pat, r):
            return n
    return "Other"


def pattern(a):
    return RS.place_words(a)[1] or "On-site"  # nothing said about it: a job at a place


def ats_scores():
    out = {}
    if not os.path.exists(SCORES):
        return out
    for row in csv.DictReader(open(SCORES, encoding="utf-8", errors="ignore")):
        job = (row.get("Job") or "").lower()
        m = re.search(r"(\d+)\s*%", row.get("ATS score") or "")
        if m:
            out[job.split(" - ")[0].strip()] = max(out.get(job.split(" - ")[0].strip(), 0), int(m.group(1)))
    return out


def rate(a, b):
    return round(100.0 * a / b, 1) if b else 0.0


def main():
    raw = json.load(open(APPS, encoding="utf-8"))
    apps = [dict(v, _id=k) for k, v in raw.items()] if isinstance(raw, dict) else raw
    sub = [a for a in apps if a.get("status") in SUBMITTED]
    ats = ats_scores()
    today = RS.today()

    def is_reply(a):
        return bool(a.get("email_date")) or a.get("status") in {"interview", "offer", "rejected"}

    def is_iv(a):
        return a.get("status") in {"interview", "offer"}

    def group(keyf):
        g = defaultdict(lambda: {"applied": 0, "replies": 0, "interviews": 0, "rejected": 0})
        for a in sub:
            k = keyf(a)
            g[k]["applied"] += 1; g[k]["replies"] += is_reply(a); g[k]["interviews"] += is_iv(a); g[k]["rejected"] += a.get("status") == "rejected"
        rows = [dict(name=k, **v, reply_rate=rate(v["replies"], v["applied"]), interview_rate=rate(v["interviews"], v["applied"])) for k, v in g.items()]
        return sorted(rows, key=lambda r: -r["applied"])

    def ats_bucket(a):
        s = ats.get(str(a.get("company", "")).lower().strip())
        if s is None:
            for k, v in ats.items():
                if k and k in str(a.get("company", "")).lower():
                    s = v; break
        return "no score" if s is None else "90%+" if s >= 90 else "80-89%" if s >= 80 else "under 80%"

    def fit_bucket(a):
        f = a.get("fit")
        try:
            f = float(f)
        except Exception:
            return "no fit score"
        return "fit 85+" if f >= 85 else "fit 70-84" if f >= 70 else "fit under 70"

    replies = [(d(a.get("email_date")) - d(a.get("date"))).days for a in sub if d(a.get("email_date")) and d(a.get("date")) and d(a.get("email_date")) >= d(a.get("date"))]
    weeks = []
    for w in range(7, -1, -1):
        start = today - timedelta(days=today.weekday() + 7 * w); end = start + timedelta(days=7)
        sent = [a for a in sub if d(a.get("date")) and start <= d(a.get("date")) < end]
        weeks.append({"week": start.isoformat(), "applied": len(sent), "interviews": sum(is_iv(a) for a in sent)})
    stale = [a for a in sub if a.get("status") == "applied" and not a.get("email_date") and d(a.get("date")) and (today - d(a.get("date"))).days >= 14]
    due = [a for a in sub if a.get("status") == "applied" and d(a.get("follow_up")) and d(a.get("follow_up")) <= today and not a.get("email_date")]

    funnel = {"submitted": len(sub), "replies": sum(map(is_reply, sub)), "interviews": sum(map(is_iv, sub)), "offers": sum(a.get("status") == "offer" for a in sub),
              "rejected": sum(a.get("status") == "rejected" for a in sub), "waiting": sum(a.get("status") == "applied" for a in sub),
              "tailored_ready": sum(a.get("status") == "tailored" for a in apps)}
    funnel["reply_rate"] = rate(funnel["replies"], funnel["submitted"]); funnel["interview_rate"] = rate(funnel["interviews"], funnel["submitted"])
    by_board, by_family, by_pattern = group(lambda a: board(a.get("source"))), group(lambda a: family(a.get("role"))), group(pattern)
    by_country = group(lambda a: RS.place_words(a)[0] or "Not stated")
    by_ats, by_fit = group(ats_bucket), group(fit_bucket)
    pace = weeks[-1]["applied"]; prev = weeks[-2]["applied"] if len(weeks) > 1 else 0

    tips, focus = [], {"prefer_boards": [], "prefer_roles": [], "avoid": []}
    ir = funnel["interview_rate"]
    tips.append(f"Your interview rate is {ir}% from {funnel['submitted']} applications. Tailored resumes average {BENCH['tailored_interview_rate']}% in Huntr's data, so "
                + ("you're ahead of the benchmark, keep the same quality." if ir >= BENCH["tailored_interview_rate"] else "quality per application matters more than volume: fewer, better-fit jobs."))
    good = [r for r in by_board if r["applied"] >= 3 and r["name"] != "Other"]
    if good:
        best = max(good, key=lambda r: (r["reply_rate"], r["applied"])); worst = min(good, key=lambda r: (r["reply_rate"], -r["applied"]))
        tips.append(f"{best['name']} gets you the most replies ({best['reply_rate']}% of {best['applied']}). {worst['name']} the fewest ({worst['reply_rate']}% of {worst['applied']}).")
        focus["prefer_boards"] = [r["name"] for r in sorted(good, key=lambda r: -r["reply_rate"])[:3]]
    li = next((r for r in by_board if r["name"] == "LinkedIn"), None)
    if li and li["applied"] >= funnel["submitted"] * 0.4:
        tips.append(f"{li['applied']} of your applications came from LinkedIn. Applications found on company career pages or Google got 2.4x LinkedIn's interview rate in Huntr's data: have Scout search company sites first.")
    fam = [r for r in by_family if r["applied"] >= 3 and r["name"] != "Other"]
    if fam:
        topf = max(fam, key=lambda r: (r["reply_rate"], r["interviews"]))
        tips.append(f"{topf['name']} roles answer you most ({topf['reply_rate']}% reply rate). Lean into those.")
        focus["prefer_roles"] = [r["name"] for r in sorted(fam, key=lambda r: -r["reply_rate"])[:3]]
    rem = next((r for r in by_pattern if r["name"] == "Remote"), None)
    town = next(iter(world.place_of(world.home_of())), {}).get("city", "")
    if rem and rem["applied"] >= 3 and rem["reply_rate"] < funnel["reply_rate"]:
        tips.append(f"Remote roles reply less ({rem['reply_rate']}% vs {funnel['reply_rate']}% overall); remote-only jobs had the lowest interview rate in Huntr's data too. Mix in {town + ' ' if town else ''}hybrid roles.")
        focus["avoid"].append("remote-only roles with 100+ applicants")
    if replies:
        tips.append(f"Employers reply after {statistics.median(replies):.0f} days on median (fastest {min(replies)}, slowest {max(replies)}). No reply after 14 days is a cue for one polite follow-up.")
    if due or stale:
        tips.append(f"{len(due)} follow-ups are due now and {len(stale)} applications have had no reply for 14+ days: the Outreach Drafter can draft humanised follow-ups.")
    tips.append(f"Pace: {pace} applications this week vs {prev} last week. " + ("Nice momentum." if pace >= prev and pace else "A few strong applications today keeps the streak alive."))
    tips.append("Resumes with money figures in the summary got 1.75x more interviews in Huntr's data: keep "
                + (BEST if OWNER else "your best true number") + " near the top.")

    out = {"generated": RS.now_local().replace(tzinfo=None).isoformat(timespec="seconds"), "funnel": funnel, "by_board": by_board, "by_role": by_family, "by_country": by_country, "by_pattern": by_pattern,
           "by_ats": by_ats, "by_fit": by_fit, "weeks": weeks, "reply_days": {"median": statistics.median(replies) if replies else None, "n": len(replies)},
           "stale": [{"id": a["_id"], "company": a.get("company"), "role": a.get("role"), "date": a.get("date")} for a in stale][:20],
           "due": [{"id": a["_id"], "company": a.get("company"), "role": a.get("role"), "follow_up": a.get("follow_up")} for a in due][:20],
           "tips": tips, "focus": focus, "benchmark": BENCH}
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()

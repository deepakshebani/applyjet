"""resume_coach.py - coach view on top of resume_audit.py.

  python resume_coach.py resume.(md|txt|docx) [--jd jd.txt] [--title "Exact JD title"] [--html out.html] [--json]

What it adds to the audit score:
  1. Named pass/fail checks in 4 groups, each failure with a point cost ("5 fail, together -34").
  2. Every bullet labelled RESULT or DUTY, grouped by role, with one coach question per weak bullet.
     The coach never rewrites a number in; it asks for the true one (answer goes into the official record).
  3. "Strongest first": flags a role whose first bullet is a duty while a later one is a result.
  4. Missing JD keywords as yes/no questions ("'SMS' comes up 2 times in the posting. Have you done it?").
Two pages is fine (no one-page penalty), no photo, visa or date of birth, for any country.
Exit 0 always (the audit's exit code stays the gate).
"""
import argparse
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import resume_audit as ra  # noqa: E402

RESULT_VERBS = re.compile(
    r"\b(grew|grow|increased?|raised|lifted|boosted|cut|reduced|lowered|saved|won|ranked|beat|exceeded|surpassed|"
    r"achieved|delivered|generated|closed|converted|doubled|tripled|recovered|retained|renewed|expanded|launched|"
    r"secured|signed|landed|sold|drove|improved|shortened|sped|accelerated|resulting|leading to|which (?:cut|grew|raised|lifted))\b",
    re.I)
DUTY_OPEN = re.compile(
    r"^(responsible for|duties|helped|assisted|worked on|involved in|participated in|tasked with|in charge of|handled|"
    r"logged|maintained|supported|managed|coordinated|ensured|performed|processed|answered|attended|prepared|monitored|"
    r"updated|tracked|followed up|liaised|communicated|explained|conducted|carried out|dealt with|used)\b", re.I)
DATE_LINE = re.compile(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}\b.*?(?:present|\d{4})", re.I)
DATE_TOKEN = re.compile(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}|\b\d{1,2}/\d{4}\b|\b(?:19|20)\d{2}\s*[-–]\s*(?:19|20)\d{2}\b", re.I)

# (pattern on the bullet, question)
QUESTIONS = [
    (r"quota|target|kpi|top sales|rank|attainment", "By how much did you beat the target: % of quota, rank, or how many weeks in a row?"),
    (r"crm|salesforce|hubspot|log|pipeline|report|dashboard", "What did this lead to: fewer missed follow-ups, faster replies, a report someone used? Give one number."),
    (r"renew|retain|retention|churn|reactivat|win.?back", "How many customers or what % did you keep, renew or bring back, and over what period?"),
    (r"upsell|cross.?sell|expan|revenue|budget|spend|€|\$|book", "What was the money: revenue added, budget size, or % growth?"),
    (r"campaign|ads?\b|ppc|seo|social|email|content|ctr|roas|cpa", "What moved: clicks, leads, ROAS, cost per lead? Before and after if you know it."),
    (r"lead|prospect|outbound|call|meeting|demo|pipeline", "How many leads, calls or meetings a week, and how many turned into sales?"),
    (r"customer|client|account|portfolio|advertiser", "How many accounts or customers, and what result did they get from you?"),
    (r"train|onboard|mentor|team|coach", "How many people, and what improved after you trained them?"),
    (r"process|automat|workflow|tool|template", "How much time or how many errors did it save, per week or per month?"),
]
GENERIC_Q = "What changed because of this, and by how much? A rough true number is fine."


def classify(b):
    has_num = bool(re.search(r"\d", b))
    has_res = bool(RESULT_VERBS.search(b))
    has_num = has_num or bool(re.search(r"\b(doubled|tripled|halved)\b", b, re.I))
    if has_num and has_res:
        return "RESULT", ""
    if has_num:
        return "RESULT", "has a number; make the outcome explicit if it is only a scope figure"
    if has_res and not DUTY_OPEN.search(b):
        return "WEAK", "states an outcome but no number"
    return "DUTY", "describes a day-to-day duty, not what came of it"


def question_for(b):
    low = b.lower()
    head = " ".join(low.split()[:7])  # the verb + object decide the topic, later words are context
    for scope in (head, low):
        for pat, q in QUESTIONS:
            if re.search(pat, scope):
                return q
    return GENERIC_Q


EXP_HEAD = re.compile(r"^(#+\s*)?(professional |work |relevant )?experience\b|^employment( history)?\b", re.I)
OTHER_HEAD = re.compile(r"^(#+\s*)?(key |core |technical )?(skills|projects?|education|certifications?|languages|awards|"
                        r"interests|summary|profile|achievements|publications|volunteering|references)\b", re.I)


def roles_with_bullets(text):
    """Group Experience-section bullets under the nearest role header (a line holding a date range)."""
    roles, cur, in_exp = [], None, False
    lines = [l.rstrip() for l in text.splitlines()]
    for i, l in enumerate(lines):
        s = l.strip()
        if not s:
            continue
        bare = re.sub(r"[*_]", "", s)
        if EXP_HEAD.match(bare) and len(bare) < 40:
            in_exp, cur = True, None
            continue
        if OTHER_HEAD.match(bare) and len(bare) < 40:
            in_exp, cur = False, None
            continue
        if not in_exp:
            continue
        if re.match(r"^\s*[-*•●▪]\s+\S", l):
            b = re.sub(r"^\s*[-*•●▪]\s*", "", l).strip()
            if cur is not None:
                cur["bullets"].append(b)
        elif DATE_LINE.search(s) and len(s) < 160:
            head = re.sub(r"[*#_]", "", s)
            if len(head.split("|")) < 2 and i > 0 and lines[i - 1].strip() and not re.match(r"^\s*[-*•]", lines[i - 1]):
                head = re.sub(r"[*#_]", "", lines[i - 1].strip()) + " · " + head
            cur = {"role": head, "bullets": []}
            roles.append(cur)
    return [r for r in roles if r["bullets"]]


def jd_company(jd):
    caps = re.findall(r"\b[A-Z][a-zA-Z0-9&]+\b", jd)
    common = {"The", "We", "You", "Our", "As", "In", "If", "This", "At", "For", "With", "And", "To", "A", "An", "Your", "What", "Who",
              "EMEA", "Europe", "English", "AI", "Customer", "Success", "Manager", "Sales", "Account"}
    places = ra.keyword_score.place_words(ra.keyword_score.job_place(jd), ra.world.home_of())
    cnt = ra.Counter(c for c in caps if c not in common and c.lower() not in places)
    top = cnt.most_common(1)
    return top[0][0].lower() if top and top[0][1] >= 4 else ""


def build(resume_path, jd_text="", title="", facts=ra.DEFAULT_FACTS, company=""):
    rep = ra.audit(resume_path, jd_text, title, facts)
    text, meta = ra.read_text(resume_path)
    low = text.lower()
    is_md = resume_path.lower().endswith(".md")
    exp_roles = roles_with_bullets(text)
    bl = [b for r in exp_roles for b in r["bullets"]] or ra.bullets_of(text)
    labels = [classify(b) for b in bl]
    duty = [b for b, (lab, _) in zip(bl, labels) if lab == "DUTY"]
    nonum = [b for b in bl if not re.search(r"\d", b)]
    words = rep["stats"].get("words", 0)
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    heads = {k: any(re.match(p, l, re.I) for l in lines) for k, p in ra.HEADINGS.items()}
    dates = [d for r in exp_roles for d in DATE_TOKEN.findall(r["role"])]  # experience dates only; education may use years
    styles = {("mon" if re.match(r"[a-z]", d, re.I) else "num" if "/" in d else "year") for d in dates}
    buzz = [w for w in ra.BUZZ if re.search(rf"\b{re.escape(w)}\b", low)]
    pron = [b for b in bl if ra.PRONOUN.search(b)]
    kw = rep.get("keywords") or {}

    def C(group, name, ok, cost, detail):
        return {"group": group, "name": name, "pass": bool(ok), "cost": 0 if ok else cost, "detail": "" if ok else detail}

    checks = [
        C("Content", "Every bullet states a result", not duty, 12, f"{len(duty)} bullet(s) describe duties, not what came of them."),
        C("Content", "Most claims carry a number (60%+)", len(bl) and (len(bl) - len(nonum)) / len(bl) >= 0.6, 10,
          f"{len(nonum)} of {len(bl)} bullets have no number."),
        C("Content", "JD title words in a designation or Key Skills", not any(f.startswith("Use the JD title words") for f in rep["fixes"]), 6,
          "Use the JD title words in a job designation or a Key Skills label where true (no headline; never claim the target title in the summary)."),
        C("Content", f"Summary is 3 sentences, {ra.SUMMARY_MIN_WORDS}-{ra.SUMMARY_MAX_WORDS} words",
          not any(f.startswith(("Summary is", "Add a 3-sentence", "The summary names")) for f in rep["fixes"]), 4,
          f"Keep the summary to {ra.SUMMARY_MIN_WORDS}-{ra.SUMMARY_MAX_WORDS} words with your best true number, and no target title claim."),
        C("Content", "No first person or filler words", not pron and not buzz, 5,
          ("First person in %d bullet(s). " % len(pron) if pron else "") + ("Filler: " + ", ".join(buzz) if buzz else "")),
        C("Format", "Standard section names", all(heads.values()), 4, "Missing: " + ", ".join(k.title() for k, v in heads.items() if not v)),
        C("Format", "Job dates in one format", len(styles) <= 1, 3, "Mixed date styles in Experience; use 'Mon YYYY – Mon YYYY' and 'Present' everywhere."),
        C("Format", "Fits 2 pages", 350 <= words <= 1000, 4, f"{words} words; aim 650-850 for a lean 2-page CV."),
        C("Format", "No em dashes", "—" not in text, 2, "Swap em dashes for commas or full stops."),
        C("What the ATS reads", "Email and phone in the body", is_md or (re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text) and re.search(r"\+?\d[\d\s()-]{8,}\d", text)), 6,
          "Contact line must sit in the document body."),
        C("What the ATS reads", "Nothing in the Word header or footer", not meta["header_footer_text"], 4, "Parsers skip headers and footers."),
        C("What the ATS reads", "No tables or text boxes", not meta["tables"], 6, f"{meta['tables']} table(s); Workday reads them out of order."),
        C("What the ATS reads", "Bullets are real list items", len(ra.bullets_of(text)) >= 6, 6, "Bullets look typed as paragraphs; use Word list bullets."),
        C("What the ATS reads", "LinkedIn URL on the contact line", is_md or "linkedin.com/in/" in low, 2, "Add linkedin.com/in/... to the contact line."),
        C("Job match", "Audit top-term coverage 80%+ (a hint; the keyword GATE is 95% of the 25 JD keywords)", not jd_text or kw.get("coverage", 0) >= 80, 10,
          f"{kw.get('coverage', 0)}% of the audit's top JD terms are on the page."),
    ]
    failed = [c for c in checks if not c["pass"]]
    score = max(0, 100 - sum(c["cost"] for c in checks))

    roles = []
    for r in exp_roles:
        items = []
        for b in r["bullets"]:
            lab, why = classify(b)
            items.append({"text": b, "label": lab, "why": why, "question": "" if lab == "RESULT" else question_for(b)})
        labs = [i["label"] for i in items]
        strongest_first = not (labs and labs[0] != "RESULT" and "RESULT" in labs[1:])
        roles.append({"role": r["role"], "bullets": items, "to_strengthen": sum(l != "RESULT" for l in labs),
                      "strongest_first": strongest_first})

    kw_q = []
    jl = (jd_text or "").lower()
    co = (company or jd_company(jd_text or "")).lower()
    for k in [k for k in kw.get("missing", []) if not co or co not in k][:12]:
        n = len(re.findall(rf"\b{re.escape(k)}\b", jl))
        kw_q.append({"keyword": k, "count": n,
                     "question": f"'{k}' comes up {n} time{'s' if n != 1 else ''} in the posting. Have you done it? Yes adds it where true; No keeps it off."})

    quick = next((i for r in roles for i in r["bullets"] if i["label"] == "DUTY"), None)
    return {"file": os.path.basename(resume_path), "coach_score": score, "audit_score": rep["score"], "audit_verdict": rep["verdict"],
            "fails": len(failed), "fail_cost": sum(c["cost"] for c in failed), "checks": checks, "roles": roles,
            "keyword_questions": kw_q, "red_flags": rep["red_flags"],
            "quick_win": quick and {"bullet": quick["text"], "why": quick["why"], "question": quick["question"]},
            "jd_coverage": kw.get("coverage")}


def to_text(c):
    out = [f"{c['file']}: coach {c['coach_score']}/100 · audit {c['audit_score']} ({c['audit_verdict']})",
           f"{c['fails']} checks fail. Together they cost {c['fail_cost']} points.", ""]
    grp = None
    for k in c["checks"]:
        if k["group"] != grp:
            grp = k["group"]
            n = [x for x in c["checks"] if x["group"] == grp]
            out.append(f"{grp}: {sum(x['pass'] for x in n)} of {len(n)} pass")
        out.append(f"  {'PASS' if k['pass'] else 'FAIL -%d' % k['cost']}  {k['name']}" + (f"  ({k['detail']})" if k["detail"] else ""))
    if c["quick_win"]:
        q = c["quick_win"]
        out += ["", "Quickest win:", f"  \"{q['bullet'][:110]}\"", f"  It {q['why']}.", f"  Coach asks: {q['question']}"]
    out.append("")
    for r in c["roles"]:
        tag = f"{len(r['bullets'])} bullets · {r['to_strengthen']} to strengthen" + ("" if r["strongest_first"] else " · put the strongest first")
        out.append(f"{r['role'][:90]}  [{tag}]")
        for b in r["bullets"]:
            out.append(f"  {b['label']:6} {b['text'][:100]}")
            if b["question"]:
                out.append(f"         ? {b['question']}")
    if c["keyword_questions"]:
        out += ["", "Missing JD keywords (answer yes/no; add only where true):"] + [f"  - {q['question']}" for q in c["keyword_questions"]]
    if c["red_flags"]:
        out += ["", "Red flags:"] + [f"  ! {x}" for x in c["red_flags"]]
    return "\n".join(out)


def to_html(c):
    e = html.escape
    ring = c["coach_score"]
    col = "#34c759" if ring >= 85 else "#ff9f0a" if ring >= 65 else "#ff453a"
    verdict = "Strong" if ring >= 85 else "Needs work" if ring >= 65 else "Weak"
    groups = []
    for g in dict.fromkeys(k["group"] for k in c["checks"]):
        ks = [k for k in c["checks"] if k["group"] == g]
        rows = "".join(
            f'<li class="{"ok" if k["pass"] else "bad"}"><span class="dot"></span><span class="nm">{e(k["name"])}</span>'
            + ("" if k["pass"] else f'<span class="cost">−{k["cost"]}</span><div class="dt">{e(k["detail"])}</div>') + "</li>" for k in ks)
        groups.append(f'<section class="grp"><h3>{e(g)} <small>{sum(k["pass"] for k in ks)} of {len(ks)} pass</small></h3><ul>{rows}</ul></section>')
    roles = []
    for r in c["roles"]:
        tag = f'{len(r["bullets"])} bullets · {r["to_strengthen"]} to strengthen' + ("" if r["strongest_first"] else " · put the strongest first")
        bs = "".join(
            f'<div class="b {b["label"].lower()}"><span class="lab">{b["label"]}</span><p>{e(b["text"])}</p>'
            + (f'<div class="q"><b>Coach</b> {e(b["question"])}</div>' if b["question"] else "") + "</div>" for b in r["bullets"])
        roles.append(f'<article class="role"><header><h4>{e(r["role"])}</h4><span class="tag{"" if r["to_strengthen"] == 0 else " warn"}">{e(tag)}</span></header>{bs}</article>')
    kq = "".join(f'<li><span class="kw">{e(q["keyword"])}</span> ×{q["count"]} <span class="yn">Yes, add it · No, skip</span></li>' for q in c["keyword_questions"])
    qw = c["quick_win"]
    quick = (f'<div class="quick"><b>Quickest win</b><p class="strike">{e(qw["bullet"])}</p><p>It {e(qw["why"])}.</p>'
             f'<div class="q"><b>Coach</b> {e(qw["question"])}</div></div>') if qw else ""
    flags = "".join(f"<li>{e(f)}</li>" for f in c["red_flags"])
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Resume coach · {e(c['file'])}</title><style>
:root{{--bg:#f2f2f7;--card:#fff;--fg:#1c1c1e;--mut:#6e6e73;--line:#e5e5ea;--blue:#0a84ff;--ok:#34c759;--warn:#ff9f0a;--bad:#ff453a}}
@media (prefers-color-scheme:dark){{:root{{--bg:#000;--card:#1c1c1e;--fg:#f2f2f7;--mut:#98989d;--line:#2c2c2e}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 -apple-system,Segoe UI,Inter,Arial,sans-serif;padding:24px 16px}}
.wrap{{max-width:1100px;margin:auto;display:grid;grid-template-columns:360px 1fr;gap:20px}}@media(max-width:820px){{.wrap{{grid-template-columns:1fr}}}}
.card{{background:var(--card);border-radius:14px;padding:18px;border:1px solid var(--line)}}
.score{{display:flex;gap:16px;align-items:center}}.ring{{width:84px;height:84px;border-radius:50%;display:grid;place-items:center;font-weight:700;font-size:28px;
background:conic-gradient({col} {ring*3.6}deg,var(--line) 0)}}.ring span{{background:var(--card);width:68px;height:68px;border-radius:50%;display:grid;place-items:center}}
h2{{margin:0;font-size:20px}}.mut{{color:var(--mut)}}h3{{font-size:13px;margin:16px 0 6px}}h3 small{{color:var(--mut);font-weight:400}}
ul{{list-style:none;padding:0;margin:0}}.grp li{{display:grid;grid-template-columns:14px 1fr auto;gap:8px;padding:6px 0;border-top:1px solid var(--line);align-items:start}}
.dot{{width:10px;height:10px;border-radius:50%;margin-top:5px;background:var(--ok)}}.bad .dot{{background:var(--warn)}}.cost{{color:var(--bad);font-weight:600}}
.dt{{grid-column:2/4;color:var(--mut);font-size:12.5px}}.role{{margin-bottom:14px}}.role header{{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px}}
h4{{margin:0;font-size:14px}}.tag{{font-size:12px;color:var(--ok)}}.tag.warn{{color:var(--warn)}}
.b{{border-left:3px solid var(--ok);padding:6px 10px;margin:6px 0;background:color-mix(in srgb,var(--card) 92%,var(--fg))}}.b.duty{{border-color:var(--bad)}}.b.weak{{border-color:var(--warn)}}
.b p{{margin:2px 0}}.lab{{font-size:10.5px;letter-spacing:.06em;font-weight:700;color:var(--mut)}}.q{{font-size:12.5px;margin-top:4px;color:var(--blue)}}.q b{{color:var(--fg);margin-right:6px}}
.quick{{margin-top:14px;padding:12px;border-radius:10px;background:color-mix(in srgb,var(--blue) 10%,var(--card))}}.strike{{text-decoration:line-through;color:var(--mut)}}
.kw{{font-weight:600}}.yn{{color:var(--blue);font-size:12px;margin-left:6px}}.flags li{{color:var(--bad)}}
</style></head><body><div class="wrap"><aside class="card"><div class="score"><div class="ring"><span>{ring}</span></div><div><h2>{verdict}</h2>
<div class="mut">Coach score out of 100 · audit {c['audit_score']} ({e(c['audit_verdict'])})</div><div>{c['fails']} checks fail. Together they cost {c['fail_cost']} points.</div></div></div>
{"".join(groups)}{quick}{f'<h3>Red flags</h3><ul class="flags">{flags}</ul>' if flags else ""}</aside>
<main class="card"><h2>Bullets by role</h2><p class="mut">Three to five bullets per role, strongest first, each with a result or a number. The coach asks; answer with true numbers only.</p>
{"".join(roles)}{f'<h3>Missing job keywords · answer yes or no</h3><ul>{kq}</ul>' if kq else ""}</main></div></body></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("resume")
    ap.add_argument("--jd")
    ap.add_argument("--title", default="")
    ap.add_argument("--facts", default=ra.DEFAULT_FACTS)
    ap.add_argument("--company", default="", help="employer name, kept out of the missing-keyword questions")
    ap.add_argument("--html", help="write the visual report here")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    jd = open(a.jd, encoding="utf-8", errors="replace").read() if a.jd else ""
    c = build(a.resume, jd, a.title, a.facts, a.company)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(c, indent=1) if a.json else to_text(c))
    if a.html:
        open(a.html, "w", encoding="utf-8").write(to_html(c))
        print(f"\nHTML: {a.html}")


if __name__ == "__main__":
    main()

"""Keyword tools.

  python tools/keyword_score.py extract jobs/jd_<Company>.txt [--n 25]    # suggest the JD's top keywords
  python tools/keyword_score.py score resumes_md/<Company>.md "kw1,kw2,..."   # % of keywords present + missing

--client <id> takes the files from that client's folder (tools/ws.py).
Extraction is a starting point: edit the list so it holds the JD's real skills and phrases (prompts/jd_analysis.md).
The town and country of the job and of the person are no keywords.
Scoring matches md2docx.py (case-insensitive, hyphens = spaces, word-start match).
"""
import os, re, sys
from collections import Counter

import world
import ws

STOP = set("""a an and are as at be by for from has have in into is it its of on or our that the their this to we will with you your
who what when where which while within across able also about over more most must should can may per not all any each other such
using use work working role team teams job company candidate experience years year strong ability skills skill including include
new well based help join day days etc e.g i.e within looking build through how make hiring best oriented
required make great like want need part every world one two three first time make sure take get way people global
who how why than then them they there these those what were been being very much many just also only both own""".split())

PHRASES = [
    "account management", "account executive", "business development", "lead generation", "pipeline", "prospecting",
    "cold calling", "outbound", "inbound", "qualification", "bant", "meddic", "quota", "forecasting", "salesforce",
    "hubspot", "crm", "saas", "b2b", "b2c", "smb", "mid-market", "enterprise", "customer success", "customer experience",
    "customer journeys", "customer journey mapping", "lifecycle", "segmentation", "personalisation", "personalization",
    "marketing automation", "digital marketing", "performance marketing", "paid media", "google ads", "meta ads",
    "a/b testing", "analytics", "google analytics", "tableau", "excel", "sql", "python", "kpis",
    "stakeholder management", "stakeholders", "requirements gathering", "workshops", "process mapping", "gap analysis",
    "user stories", "presentations", "negotiation", "closing", "upsell", "cross-sell", "retention", "renewals",
    "onboarding", "communication skills", "relationship building", "consultative selling", "solution selling",
    "go-to-market", "gtm", "partnerships", "advertising", "media sales", "campaign", "roi", "data-driven",
    "ai", "generative ai", "automation", "integrations", "apis", "data flows", "consent", "gdpr",
]
PHRASES += [  # and of other fields
    "customer service", "complaint handling", "cash handling", "stock control", "inventory management", "merchandising", "health and safety",
    "food safety", "haccp", "food preparation", "patient care", "care plans", "infection control", "medication administration", "first aid",
    "safeguarding", "lesson planning", "classroom management", "project management", "risk management", "change management", "agile", "scrum",
    "quality control", "quality assurance", "preventive maintenance", "welding", "blueprint reading", "forklift", "supply chain", "procurement",
    "logistics", "accounts payable", "accounts receivable", "financial reporting", "month end", "payroll", "bookkeeping", "audit", "compliance",
    "recruitment", "employee relations", "diary management", "travel arrangements", "minute taking", "data analysis", "data entry", "power bi",
    "machine learning", "javascript", "java", "react", "docker", "kubernetes", "aws", "azure", "ci/cd", "technical support", "autocad",
]


def norm(s):
    return s.lower().replace("-", " ")


def job_place(text, path=""):
    """Where a job is, by its saved posting: a line "Location: ...", the line "Company | Location", else the application with this file."""
    lines = [x.strip() for x in text.strip().splitlines() if x.strip()]
    for x in lines[:40]:
        m = re.match(r"(?:job )?location\s*:\s*(.+)", x, re.I)
        if m:
            return m.group(1)
    if len(lines) > 1 and "|" in lines[1]:
        return lines[1].split("|", 1)[1]
    name = os.path.basename(path)
    rows = ws.read_json(ws.path("data", "applications.json"), {}).values() if name else []
    return next((str(x.get("location") or "") for x in rows if os.path.basename(str(x.get("jd_file") or "")) == name), "")


def place_words(*places):
    """The words of these places and their countries, with their other names."""
    out = set()
    for p in (p for x in places if x for p in world.place_of(x)):
        land = world.LANDS.get(p["cc"], {})
        names = (p["city"], p["cc"], land.get("n"), *land.get("a", []), world.AREAS.get(p["area"], {}).get("n"))
        out |= set(world.fold(" ".join(filter(None, names))).split())
    return out


FEW = 10  # with fewer terms than this the lists of the posting are read too
PLAIN = set("""able about across all also any are be been being both can each every experience experienced good great have help high into is it its join
least like make more most must need needed new not one other our out over plus preferred provide relevant required requirement strong such take team than
that their them they this those through two up use using very want well what when where which who will within work working would year years you your""".split())


def extract(text, n=25, path=""):
    t, stop = norm(text), STOP | place_words(job_place(text, path), world.home_of())
    found = [(p, len(re.findall(r"\b" + re.escape(norm(p)) + r"\b", t))) for p in PHRASES]
    found = [(p, c) for p, c in found if c]
    words = Counter(w for w in re.findall(r"[a-z][a-z+/#.]{2,}", t) if w not in stop)
    ranked = sorted(found, key=lambda x: -x[1]) + [(w, c) for w, c in words.most_common(80) if c >= 3]
    out, seen = [], set()
    for k, _ in ranked:
        if k not in seen and not any(k in s for s in seen):
            out.append(k); seen.add(k)
        if len(out) == n:
            break
    return out if len(out) >= FEW else out + from_lists(text, stop, out)[:n - len(out)]


def from_lists(text, stop, have):
    """For a posting that gives almost nothing (short, or not an office job): terms of two or three words and single words of its lists of
    duties and requirements, also when they stand there once. The person or model who reads the posting picks from them."""
    lines = [m[1] for m in re.finditer(r"^\s*(?:[-*\u2022\u00b7\u2013]|\d+[.)])\s+(.+)$", text, re.M)] or [x for x in text.split("\n") if x.strip()][1:]
    small, terms, words = stop | PLAIN, Counter(), Counter()
    for line in lines:
        for part in re.split(r"[,;:.()/]|\b(?:and|or|with|of|for|to|in|on|at|the|a|an|as|by|from|per)\b", norm(line)):
            w = [x for x in re.findall(r"[a-z][a-z+#-]{1,}", part)]
            while w and w[0] in small:
                w.pop(0)
            while w and w[-1] in small:
                w.pop()
            if 2 <= len(w) <= 3 and not any(x in small for x in w):
                terms[" ".join(w)] += 1
            words.update(x for x in w if x not in small and len(x) > 3)
    got = []
    for k in [k for k, _ in terms.most_common()] + [k for k, _ in words.most_common()]:
        if not any(k == h or f" {k} " in f" {h} " for h in (*have, *got)):
            got.append(k)
    return got




def score(text, keywords):
    t = norm(text)
    hit = [k for k in keywords if re.search(r"\b" + re.escape(norm(k)), t)]
    return round(100 * len(hit) / max(1, len(keywords))), [k for k in keywords if k not in hit]


def resume_text(md):
    return md.split("## Key Optimizations Summary")[0]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
    args = ws.args()
    cmd = args[0] if args else ""
    if cmd == "extract":
        n = int(args[args.index("--n") + 1]) if "--n" in args else 25
        print(",".join(extract(open(ws.find(args[1]), encoding="utf-8").read(), n, args[1])))
    elif cmd == "score":
        sc, miss = score(resume_text(open(ws.find(args[1]), encoding="utf-8").read()), [k.strip() for k in args[2].split(",") if k.strip()])
        print(f"score {sc}%" + (f"  missing: {miss}" if miss else ""))
    else:
        print(__doc__)

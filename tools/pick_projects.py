#!/usr/bin/env python3
"""pick_projects.py: pick only the projects that fit one JD.

Rule (prompts/resume_prompt.md section 9): the Selected Projects section shows ONLY
projects relevant to that resume's JD. Every project of the pool is ranked:

  Direct      proves a must-have / top JD requirement, or the JD names its tool
  Strong      proves another JD requirement
  Supporting  related skill only (still matches at least one JD word)
  Irrelevant  nothing in the JD

Show Direct and Strong first, at most 3. Supporting only to reach 2 projects.
Never Irrelevant. Nothing at all: drop the whole Projects section, no filler.
Order by relevance (tier, then score), ties most recent first. The pool stands in
profile/projects_certs.md; what is never a project stands there too (not_pool).

Usage
  python tools/pick_projects.py jobs/jd_<Co>.txt            ranked table + lines
  python tools/pick_projects.py jobs/jd_<Co>.txt --json     machine output
  python tools/pick_projects.py jobs/jd_<Co>.txt --check resumes_md/<file>.md
      reads the resume's Projects section, names the pool project of each line,
      exit 1 on any flag, exit 0 when clean.

How the score works
  1. The JD is split into lines and each line gets a multiplier from the
     section it sits in:
       title (first line) x2, requirement sections ("What you'll bring",
       "Skills & Experience", "Minimum Qualifications", "Essential",
       "About You", "Your Background", "Requirements") x2, any line saying
       must / required / essential / minimum x2, responsibilities and other
       body x1, desirable / preferred / nice to have x1, "About <company>" /
       "Who we are" / "Our story" / "Company overview" x0.5,
       benefits / pay / why join / what we offer x0.
  2. Each project has evidence terms with a weight:
       3 = exact tool name (Salesforce, Tableau, Python, n8n, Claude ...)
       2 = skill the project proves (CRM, automation, dashboard, ROI ...)
       1 = nearby word (negotiation, reporting, funnel ...); words marked
           "domain" (travel, sport, healthcare) never
           make a project Supporting on their own.
     A term counts once, at its best multiplier: points = weight x multiplier.
     Ambiguous words are tight on purpose: bare "agents" (estate agents),
     a sales "pipeline", a football "pitch" and the adjective "analytical"
     score low or not at all.
  3. score = sum of points. must_points = sum of weights of terms found in a
     title or requirement line. req_points = the same, plus half the weight
     of terms found only in desirable / preferred lines. tool_hit = a
     weight-3 term in the title, a requirement or a duty line (not only in
     a desirable line, not only in the company blurb). tool_nice = a
     weight-3 term only in a desirable line.
  4. Tiers (thresholds tuned on 5 real JDs plus 6 edge cases, 20 Dec 2026):
       Direct      tool_hit, or must_points >= 4, or tool_nice with
                   must_points >= 2
       Strong      score >= 6, or req_points >= 2
       Supporting  score >= 2 and one skill word (weight 2+, or any
                   non-domain word in a requirement line) outside the blurb
       Irrelevant  the rest
  5. Of two projects with the same data (same_data_pairs) only the better one
     is shown unless both are Direct.
  6. JD family (S sales, A account management, O project / operations,
     M marketing / analytics, T AI / SaaS / automation) comes from title words
     (x6) and body words (x1, each word capped at 2). The library line for a
     chosen project is the variant whose families fit best (family score,
     normalised to 0-1) plus 1.5 x the JD-matched points the line body
     itself contains (normalised to 0-1). A line also gets credit for proof
     words that stand for a JD term (LINE_PROVES: a slide deck is a
     presentation, Claude is AI).

--check flags (exit 1): a line that is not in the pool, an
Irrelevant project, more than 3 projects, the same project twice, both of a
pair with the same data unless both are Direct, a Supporting project when 2 are already shown or
when a Direct/Strong one is unused, an unused project in a better tier than a
shown one, an unused project in the same tier scoring 3+ points more, an
unused Direct/Strong project while fewer than 3 are shown, or a Projects
section when nothing qualifies. Order different from the ranking, and a
single project when a Supporting one could make 2, are warnings only.

Where the pool comes from: the candidate profile file
profile/projects_certs.md (or projects_certs.md in the folder named by
APPLYJET_PROFILE, see tools/profile.py). Two parts are read: the "Project line
library" tables (one "### P<n> ..." heading per project, rows
"| Fits | **line** | Words |") and the JSON block under "Project match terms"
(match regexes, weights, identify regex, not-pool lines, same-data pairs).
If either part is missing or cannot be parsed, or the two do not name the same
projects, there is no pool and a note goes to stderr. Stdlib only.

Projects that were added in the dashboard (after tools/db.py pull) and are not in the file join the pool under the next free number:
matched by their words in "Good for jobs in" (weight 2) and their name, the line is the text written there. The ones in the file stay
as they are, because their lines are checked for length and truth.

For a client (--client <id> or APPLYJET_CLIENT, tools/ws.py) the pool comes from clients/<id>/profile/projects_certs.md
only; a file that does not parse is an error (exit 3). A client without projects
writes {"pool": {}} in the JSON block and leaves the line library empty: then no resume may show a Projects section.
"""
import argparse
import json
import os
import re
import sys

import ws
import config as C
P = C.module("profile")

TIERS = ["Direct", "Strong", "Supporting", "Irrelevant"]
DIRECT_MUST = 4
STRONG_SCORE = 6
STRONG_REQ = 2
SUPPORT_SCORE = 2
NICE_TOOL_MUST = 2  # a nice-to-have tool is Direct only with 2+ must points beside it
SAME_TIER_GAP = 3
OVERLAP_W = 1.5  # line choice: JD-term overlap counts 1.5x the family fit

# ---------------------------------------------------------------- the pool --
# (regex, weight, label). Regexes are matched case-insensitively with word
# edges on both sides, so write any suffix in the regex itself.
POOL, LIBRARY, NOT_POOL, IDENTIFY, PAIRS = {}, {}, [], [], []


# ------------------------------------------------------ profile loading --
def _profile_file():
    """projects_certs.md in the profile folder of the person we work for."""
    return ws.path("profile", "projects_certs.md")


def _parse_library(text):
    m = re.search(r"^##\s+Project line library[^\n]*\n(.*?)(?=^##\s|\Z)", text, re.S | re.M)
    if not m:
        return None
    lib, pid = {}, None
    for ln in m.group(1).splitlines():
        h = re.match(r"###\s+(P\d+)\b", ln)
        if h:
            pid = h.group(1)
            continue
        if pid and ln.startswith("|"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) >= 2 and cells[1].startswith("**"):
                fits = re.findall(r"\b([SAOMT])\b", cells[0])
                if fits:
                    lib.setdefault(pid, []).append((fits, cells[0], cells[1]))
    return lib or None


def _parse_terms(text):
    m = re.search(r"^##\s+Project match terms[^\n]*\n.*?```json\s*\n(.*?)\n```", text, re.S | re.M)
    if not m:
        return None
    spec = json.loads(m.group(1))
    pool, identify = {}, []
    for pid, p in spec["pool"].items():
        terms = []
        for e in p["terms"]:
            re.compile(e["regex"])
            terms.append((e["regex"], int(e["weight"]), e["label"]) + ((e["kind"],) if e.get("kind") else ()))
        if not re.fullmatch(r"\d{4}-\d{2}", str(p["when"])):
            raise ValueError(f"{pid} 'when' must be YYYY-MM, got {p['when']!r}")
        pool[pid] = {"name": p["name"], "when": p["when"], "terms": terms}
        re.compile(p["identify"])
        identify.append((pid, p["identify"]))
    not_pool = [(x["regex"], x["why"]) for x in spec.get("not_pool", [])]
    pairs = [tuple(x) for x in spec.get("same_data_pairs", [])]
    return pool, identify, not_pool, pairs


OWNER = ""  # whose projects the built-in pool holds (none: every pool comes from the profile)
FALLBACK = None  # why the built-in pool is in use, or None


def _profile_name():
    """The candidate name from candidate.json in the profile folder, or None."""
    try:
        with open(os.path.join(os.path.dirname(_profile_file()), "candidate.json"), encoding="utf-8") as f:
            return (json.load(f) or {}).get("name")
    except Exception:
        return None


def is_owners_pool():
    return bool(OWNER) and ws.client() == ws.ME and (_profile_name() or "").strip().lower() == OWNER.lower()


def pool_problem():
    """An error when another candidate would get the built-in pool, else None."""
    if FALLBACK and not is_owners_pool():
        return (f"{FALLBACK}. A pool never comes from somebody else, so there is none for "
                f"{_profile_name() or 'another candidate'}: fix {_profile_file()} (Project line library and match terms).")
    return None


def load_pool():
    """(POOL, LIBRARY, IDENTIFY, NOT_POOL, PAIRS, source) from the profile, else built-in (only for its owner:
    main() exits 3 when another candidate's profile would fall back to it)."""
    global FALLBACK
    mine = ws.client() == ws.ME
    builtin = (POOL, LIBRARY, IDENTIFY, NOT_POOL, PAIRS, "built-in") if mine else ({}, {}, [], [], [], "none")
    using = "using the built-in pool" if mine and POOL else "nothing else is used"
    path = _profile_file()
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        lib = _parse_library(text)
        terms = _parse_terms(text)
    except FileNotFoundError:
        FALLBACK = f"{path} not found"
        return builtin
    except Exception as e:  # bad JSON or bad regex
        FALLBACK = f"{path} not parseable ({e})"
        print(f"pick_projects: {FALLBACK}; {using}", file=sys.stderr)
        return builtin
    if (not mine or not POOL) and terms and not terms[0] and not lib:
        return {}, {}, [], terms[2], [], path  # this person has no projects to show
    if not lib or not terms or set(lib) != set(terms[0]):
        FALLBACK = f"{path} has no usable line library and match terms for the same projects"
        print(f"pick_projects: {FALLBACK}; {using}", file=sys.stderr)
        return builtin
    pool, identify, not_pool, pairs = terms
    return pool, lib, identify, not_pool, pairs, path


def add_dashboard(pool, library, identify, not_pool, pairs, source):
    """The pool with the projects that a person added in the dashboard."""
    global FALLBACK
    if FALLBACK and "not parseable" in FALLBACK:
        return pool, library, identify, not_pool, pairs, source  # a broken file is mended first
    if FALLBACK and not is_owners_pool():
        pool, library, identify, not_pool, pairs = {}, {}, [], [], []
    pool, library, identify = dict(pool), dict(library), list(identify)
    for x in P.dashboard_rows("projects"):
        name, text = " ".join(str(x.get("name") or "").split()), " ".join(str(x.get("summary") or "").split())
        if not name or not text or any(re.search(rx_, name, re.I) for rx_, _ in [*not_pool, *((i, 0) for _, i in identify)]):
            continue
        words = [str(w).strip() for w in x.get("use_for") or [] if str(w).strip()]
        day = re.search(r"\b((?:19|20)\d\d)(?:-(\d\d))?", str(x.get("when") or ""))
        pid = f"P{max([0, *(int(p[1:]) for p in pool)]) + 1}"
        pool[pid] = {"name": name, "when": f"{day[1]}-{day[2] or '01'}" if day else "0000-00",
                     "terms": [(re.escape(w), 2, w) for w in dict.fromkeys(words)] + [(re.escape(name), 2, name)]}
        about = ", ".join(str(x[k]) for k in ("source", "when") if x.get(k))
        library[pid] = [(list("SAOMT"), "all", f"**{name}{f' ({about})' if about else ''}:** {text}")]
        identify.append((pid, re.escape(name)))
        if not is_owners_pool():
            FALLBACK = None  # there is a pool of their own now
        source = source.removesuffix(", dashboard") + ", dashboard"
    return pool, library, identify, not_pool, pairs, source


POOL, LIBRARY, IDENTIFY, NOT_POOL, PAIRS, POOL_SOURCE = add_dashboard(*load_pool())
PAIR = {}
for _a, _b in PAIRS:
    PAIR[_a], PAIR[_b] = _b, _a


def _id_range():
    ids = sorted(POOL, key=lambda x: int(re.sub(r"\D", "", x) or 0))
    return f"{ids[0]}-{ids[-1]}" if len(ids) > 1 else ids[0] if ids else "none"

# ------------------------------------------------------------- JD families --
FAMILY_WORDS = {
    "S": [r"account executive", r"AE", r"sales development", r"SDR", r"BDR",
          r"business development", r"inside sales", r"sales representative",
          r"new business", r"prospect\w*", r"outbound", r"closing", r"quotas?",
          r"hunting", r"cold call\w*"],
    "A": [r"account manager", r"account management", r"customer success", r"CSM",
          r"retention", r"renewals?", r"upsell\w*", r"cross-sell\w*",
          r"existing (?:customers?|clients?|accounts?)", r"portfolio of",
          r"relationships?"],
    "O": [r"project manager", r"project coordinator", r"operations",
          r"service delivery", r"SLAs?", r"scheduling", r"programme",
          r"program manager", r"coordinator", r"PMO", r"procurement"],
    "M": [r"marketing", r"analyst", r"analytics", r"campaigns?", r"SEO", r"PPC",
          r"content", r"brand", r"data analy\w+", r"insights"],
    "T": [r"AI", r"artificial intelligence", r"SaaS", r"automation",
          r"(?:software|data|AI|ML|machine learning|cloud|solutions?|platform|DevOps|web|back-?end|front-?end|full[- ]stack) engineer\w*",
          r"developer", r"API", r"LLMs?", r"machine learning", r"Claude"],
}
FAMILY_NAMES = {"S": "sales / AE / SDR", "A": "account management / CS",
                "O": "project / operations", "M": "digital marketing / analytics",
                "T": "AI / SaaS / automation"}
TITLE_W = 6
BODY_CAP = 2

# ------------------------------------------------------------- JD sections --
NICE_HDR = re.compile(r"desirable|preferred|nice to have|bonus|a plus|advantageous", re.I)
MUST_HDR = re.compile(r"requirement|qualification|what you('|\u2019)?ll bring|what you will bring|"
                      r"skills (&|and) experience|about you|essential|your background|"
                      r"who you are|you have|must have|what we('|\u2019)?re looking for|"
                      r"what you need|experience required", re.I)
ZERO_HDR = re.compile(r"what we offer|benefits|why join|perks|compensation|pay range|salary|"
                      r"^pay\b|logistics|equal opportunit", re.I)
ABOUT_HDR = re.compile(r"^about (?!you|the role)|^who we are|^our (?:company|story|mission|culture)|"
                       r"^company (?:overview|description|profile)|^life at", re.I)
BODY_HDR = re.compile(r"responsibilit|role overview|about the role|what you('|\u2019)?ll do|"
                      r"you will|how you('|\u2019)?ll|key responsib|the role|overview", re.I)
MUST_LINE = re.compile(r"\b(must|required|essential|minimum)\b", re.I)
LIST_MARK = re.compile(r"^\s*([-*\u2022]|\d+[.)])\s+")


def rx(pattern):
    return re.compile(r"(?<![A-Za-z0-9])(?:" + pattern + r")(?![A-Za-z0-9])", re.I)


def is_header(line):
    s = line.strip()
    if not s or LIST_MARK.match(s):
        return False
    if s.startswith("#"):
        return True
    core = s.rstrip(":").strip()
    if len(core) > 60:
        return False
    if s.endswith(":"):
        return True
    # short title-like line with no sentence end
    return len(core.split()) <= 6 and not core.endswith(".")


def jd_lines(text):
    """Return (line, multiplier, is_must, is_req) for each non-empty JD line.

    is_req is true for must lines and for desirable / preferred lines.
    """
    out = []
    mult, must, nice = 1.0, False, False
    first = True
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        if first:
            out.append((s, 2.0, True, True))  # job title line
            first = False
            continue
        if is_header(s):
            h = s.lstrip("#").strip()
            if NICE_HDR.search(h):
                mult, must, nice = 1.0, False, True
            elif MUST_HDR.search(h):
                mult, must, nice = 2.0, True, False
            elif ZERO_HDR.search(h):
                mult, must, nice = 0.0, False, False
            elif ABOUT_HDR.search(h):
                mult, must, nice = 0.5, False, False
            elif BODY_HDR.search(h):
                mult, must, nice = 1.0, False, False
            # header text itself is scored at the new multiplier, except a
            # short inline "Label: text" line keeps going below
            if not (":" in s and not s.endswith(":")):
                continue
        # inline "Compensation: ..." or "Pay: ..." style lines
        head = s.split(":", 1)[0] if ":" in s[:40] else ""
        if head and ZERO_HDR.search(head):
            out.append((s, 0.0, False, False))
            continue
        if head and ABOUT_HDR.search(head):
            out.append((s, 0.5, False, False))
            continue
        line_nice = nice or bool(head and NICE_HDR.search(head))
        line_must = must or (mult > 0 and bool(MUST_LINE.search(s)))
        line_mult = 2.0 if line_must and mult > 0 else mult
        out.append((s, line_mult, line_must, line_must or (line_nice and mult > 0)))
    return out


def score_project(pid, lines):
    hits = {}
    for term in POOL[pid]["terms"]:
        pattern, weight, label = term[:3]
        domain = len(term) > 3 and term[3] == "domain"
        r = rx(pattern)
        best, must, req, nice, core = 0.0, False, False, False, 0.0
        for s, mult, is_must, is_req in lines:
            if r.search(s):
                best = max(best, weight * mult)
                must = must or (is_must and mult > 0)
                req = req or is_req
                if is_req and not is_must:
                    nice = True          # desirable / preferred line
                else:
                    core = max(core, mult)  # title, requirement or body line
        if best > 0:
            prev = hits.get(label)
            if prev is None or best > prev["points"]:
                hits[label] = {"points": best, "weight": weight, "must": must, "req": req,
                               "nice_only": nice and not must and core < 1,
                               "mult": core, "domain": domain, "pattern": pattern}
    score = sum(h["points"] for h in hits.values())
    must_points = sum(h["weight"] for h in hits.values() if h["must"])
    # a term only in a desirable / preferred line counts half
    req_points = sum(h["weight"] * (0.5 if h["nice_only"] else 1)
                     for h in hits.values() if h["req"])
    # the JD names the project's tool in its title, requirements or duties
    tool_hit = any(h["weight"] == 3 and h["mult"] >= 1 for h in hits.values())
    # the tool is named only as a nice-to-have
    tool_nice = any(h["weight"] == 3 and h["nice_only"] for h in hits.values())
    # Supporting needs a real skill word outside the company blurb, not just
    # a domain word (travel, sport, healthcare ...)
    skill_hit = any(not h["domain"] and (h["mult"] >= 1 or h["nice_only"])
                    and (h["weight"] >= 2 or h["must"]) for h in hits.values())
    if tool_hit or must_points >= DIRECT_MUST or (tool_nice and must_points >= NICE_TOOL_MUST):
        tier = "Direct"
    elif score >= STRONG_SCORE or req_points >= STRONG_REQ:
        tier = "Strong"
    elif score >= SUPPORT_SCORE and skill_hit:
        tier = "Supporting"
    else:
        tier = "Irrelevant"
    return {"id": pid, "name": POOL[pid]["name"], "when": POOL[pid]["when"],
            "tier": tier, "score": round(score, 1), "must_points": must_points,
            "req_points": req_points,
            "tool_hit": tool_hit, "hits": hits}


def guess_family(lines):
    scores = {f: 0 for f in FAMILY_WORDS}
    title = lines[0][0] if lines else ""
    body = [s for s, m, _, _ in lines[1:] if m > 0]
    for fam, words in FAMILY_WORDS.items():
        for w in words:
            r = re.compile(r"(?<![A-Za-z0-9])(?:" + w + r")(?![A-Za-z0-9])",
                           0 if w.isupper() else re.I)
            if r.search(title):
                scores[fam] += TITLE_W
            n = sum(len(r.findall(s)) for s in body)
            scores[fam] += min(n, BODY_CAP)
    order = sorted(scores, key=lambda f: -scores[f])
    return order[0], scores


# Line choice: words in a library line that prove a matched JD term even when
# the line does not repeat the JD word (a slide deck is a presentation).
LINE_PROVES = {
    "presentation": r"slides?|presentations?",
    "ROI": r"ROI|return",
    "financial model": r"financial models?|ROI",
    "stakeholder": r"stakeholders?|approval",
    "AI": r"AI|Claude|OpenAI|GPT[\w.-]*",
    "LLM": r"Claude|OpenAI|GPT[\w.-]*",
    "agent": r"agents?",
    "automation": r"automat\w+|workflows?",
    "workflow": r"workflows?|flows?",
    "CRM": r"Salesforce|records?",
    "CRM platform": r"Salesforce",
    "dashboard": r"dashboards?",
    "KPI dashboards": r"dashboards?",
    "data preparation": r"cleaned|prepared",
    "data cleaning": r"cleaned|merged",
    "reporting": r"reports?|dashboards?",
}


def pick_line(pid, result, fam_scores):
    top = max(fam_scores.values()) or 1
    variants = LIBRARY[pid]
    overlaps = []
    for fits, label, text in variants:
        body = text.split(":**", 1)[-1]  # the bold label is the same in every variant
        pts = 0.0
        for h in result["hits"].values():
            for lbl in [k for k, v in result["hits"].items() if v is h]:
                alias = LINE_PROVES.get(lbl)
                if rx(h["pattern"]).search(body) or (alias and rx(alias).search(body)):
                    pts += h["points"]
        overlaps.append(pts)
    omax = max(overlaps) or 1
    best, best_v = None, -1
    for (fits, label, text), pts in zip(variants, overlaps):
        fam_fit = max(fam_scores[f] for f in fits) / top
        v = fam_fit + OVERLAP_W * pts / omax
        if v > best_v:
            best, best_v = (fits, label, text), v
    return {"fits": best[1], "line": best[2]}


def rank_key(r):
    return (TIERS.index(r["tier"]), -r["score"], -int(r["when"].replace("-", "")))


def select(results):
    ranked = sorted(results, key=rank_key)
    chosen = []

    def pair_blocked(r):
        other = PAIR.get(r["id"])
        for c in chosen:
            if c["id"] == other and not (c["tier"] == "Direct" and r["tier"] == "Direct"):
                return True
        return False

    for r in ranked:
        if len(chosen) >= 3:
            break
        if r["tier"] in ("Direct", "Strong") and not pair_blocked(r):
            chosen.append(r)
    for r in ranked:
        if len(chosen) >= 2:
            break
        if r["tier"] == "Supporting" and r not in chosen and r["hits"] and not pair_blocked(r):
            chosen.append(r)
    return ranked, chosen


def analyse(jd_path):
    lines = jd_lines(C.read_file(jd_path))
    fam, fam_scores = guess_family(lines)
    results = [score_project(pid, lines) for pid in POOL]
    ranked, chosen = select(results)
    picks = []
    for r in chosen:
        p = pick_line(r["id"], r, fam_scores)
        picks.append({"id": r["id"], "tier": r["tier"], "score": r["score"], **p})
    return {"jd": jd_path, "family": fam, "family_name": FAMILY_NAMES[fam],
            "family_scores": fam_scores, "ranked": ranked, "chosen": picks,
            "drop_section": not picks}


def terms_str(r):
    parts = []
    for label, h in sorted(r["hits"].items(), key=lambda kv: -kv[1]["points"]):
        parts.append(label + ("*" if h["must"] else ""))
    return ", ".join(parts) or "-"


def print_report(a):
    fs = " ".join(f"{k}={v}" for k, v in sorted(a["family_scores"].items(), key=lambda kv: -kv[1]))
    print(f"JD: {a['jd']}")
    sure = max(a["family_scores"].values()) > 1  # one word alone says nothing: a welder's advert of "Example Engineering"
    print(f"JD family guess: {a['family']} ({a['family_name']})   [{fs}]" if sure else "JD family guess: none (the words of this posting say nothing about it)")
    print()
    print(f"{'Project':<40} {'Tier':<11} {'Score':>5} {'Must':>4} {'Req':>3}  Matched JD terms (* = in title/requirements)")
    for r in a["ranked"]:
        name = f"{r['id']} {r['name']}"
        print(f"{name:<40} {r['tier']:<11} {r['score']:>5} {r['must_points']:>4} {r['req_points']:>3}  {terms_str(r)}")
    print()
    if a["drop_section"]:
        print("CHOSEN: none. Drop the whole Selected Projects section (no filler).")
        return
    print(f"CHOSEN ({len(a['chosen'])}), paste in this order:")
    for c in a["chosen"]:
        print(f"[{c['id']} {c['tier']}, library fits {c['fits']}]")
        print(f"- {c['line']}")


# ------------------------------------------------------------------ check --
def resume_projects(md_path):
    lines = C.read_file(md_path).splitlines()
    out, inside, found = [], False, False
    for ln in lines:
        if ln.startswith("## "):
            inside = bool(re.match(r"##\s+(selected |key |personal )?projects\b", ln, re.I))
            found = found or inside
            continue
        if inside and LIST_MARK.match(ln):
            out.append(LIST_MARK.sub("", ln).strip())
    return found, out


def identify(line):
    label = line.split(":**", 1)[0] if ":**" in line else line
    for pattern, why in NOT_POOL:
        if re.search(pattern, label, re.I):
            return None, why
    for pid, pattern in IDENTIFY:
        if re.search(pattern, label, re.I):
            return pid, None
    return None, f"not a pool project ({_id_range()})"


def check(a, md_path):
    found, lines = resume_projects(md_path)
    by_id = {r["id"]: r for r in a["ranked"]}
    order = [r["id"] for r in a["ranked"]]
    flags, warns, used = [], [], []
    print(f"CHECK: {md_path}")
    if not found:
        print("  no Projects section in the resume")
    for ln in lines:
        pid, why = identify(ln)
        if pid is None:
            flags.append(f"'{ln[:60]}...': {why}")
            print(f"  ?? {ln[:70]}")
            continue
        r = by_id[pid]
        print(f"  {pid} {r['tier']:<10} score {r['score']:<5} {ln[:60]}")
        if pid in used:
            flags.append(f"{pid} appears twice")
        used.append(pid)
    uniq = list(dict.fromkeys(used))
    if found and lines and a["drop_section"]:
        flags.append("nothing in the pool fits this JD: drop the Projects section")
    if len(lines) > 3:
        flags.append(f"{len(lines)} projects shown, max 3")
    for pid in uniq:
        if by_id[pid]["tier"] == "Irrelevant":
            flags.append(f"{pid} is Irrelevant to this JD")
    for pa, pb in PAIRS:
        if pa in uniq and pb in uniq and not (by_id[pa]["tier"] == by_id[pb]["tier"] == "Direct"):
            flags.append(f"{pa} and {pb} use the same data: keep only the better one")
    unused = [by_id[p] for p in order if p not in uniq]

    def blocked(u):
        other = PAIR.get(u["id"])
        return other in uniq and not (u["tier"] == "Direct" and by_id[other]["tier"] == "Direct")

    unused_ds = [u for u in unused if u["tier"] in ("Direct", "Strong") and not blocked(u)]
    for pid in uniq:
        r = by_id[pid]
        if r["tier"] == "Supporting":
            if len(uniq) > 2:
                flags.append(f"{pid} is only Supporting and 2 projects are already shown")
            if unused_ds:
                flags.append(f"{pid} is only Supporting while {unused_ds[0]['id']} ({unused_ds[0]['tier']}) is unused")
        if r["tier"] == "Irrelevant":
            continue  # already flagged above
        for u in unused:
            if blocked(u) or u["tier"] == "Irrelevant":
                continue
            ti, tu = TIERS.index(r["tier"]), TIERS.index(u["tier"])
            if tu < ti:
                flags.append(f"{pid} ({r['tier']}) ranks below unused {u['id']} ({u['tier']})")
            elif tu == ti and u["score"] >= r["score"] + SAME_TIER_GAP:
                flags.append(f"{pid} ({r['tier']}, {r['score']}) ranks below unused {u['id']} ({u['tier']}, {u['score']})")
    if len(uniq) < 3 and unused_ds:
        flags.append(f"unused {unused_ds[0]['id']} is {unused_ds[0]['tier']}: add it (room for up to 3)")
    unused_sup = [u for u in unused if u["tier"] == "Supporting" and not blocked(u)]
    if len(uniq) < 2 and unused_sup and not unused_ds:
        warns.append(f"only {len(uniq)} shown: Supporting {unused_sup[0]['id']} may be added to reach 2")
    want = [p for p in order if p in uniq]
    if uniq != want:
        warns.append(f"order {' > '.join(uniq)}; ranking says {' > '.join(want)}")
    flags = list(dict.fromkeys(flags))
    for w in warns:
        print(f"  WARN: {w}")
    for fl in flags:
        print(f"  FLAG: {fl}")
    print("PROJECT CHECK: " + ("FAIL" if flags else "clean"))
    return flags, warns


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=f"Rank pool projects {_id_range()} against one JD.")
    ap.add_argument("jd", help="jobs/jd_<Company>.txt")
    ap.add_argument("--json", action="store_true", help="machine output")
    ap.add_argument("--check", metavar="RESUME_MD", help="check a resume's Projects section")
    ws.add_arg(ap)
    args = ap.parse_args()
    args.jd, args.check = ws.find(args.jd), args.check and ws.find(args.check)
    prob = pool_problem()
    if prob:
        print("PROJECT CHECK: FAIL (no project pool for this candidate)\n" + prob, file=sys.stderr)
        print("PROJECT CHECK: FAIL" if args.check else "NO PROJECT POOL: " + prob)
        sys.exit(3)
    a = analyse(args.jd)
    if args.json:
        out = {k: v for k, v in a.items() if k != "ranked"}
        out["ranked"] = [{k: v for k, v in r.items() if k != "hits"} | {
            "matched": {lbl: {"points": h["points"], "must": h["must"]} for lbl, h in r["hits"].items()}}
            for r in a["ranked"]]
        if args.check:
            flags, warns = check_quiet(a, args.check)
            out["check"] = {"resume": args.check, "flags": flags, "warnings": warns, "clean": not flags}
        print(json.dumps(out, indent=2, ensure_ascii=False))
        sys.exit(1 if args.check and out["check"]["flags"] else 0)
    if args.check:
        flags, _ = check(a, args.check)
        sys.exit(1 if flags else 0)
    print_report(a)


def check_quiet(a, md_path):
    import io
    import contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        return check(a, md_path)


if __name__ == "__main__":
    main()

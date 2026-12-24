# ApplyJet copy of the CV Forge audit (the skill also keeps a copy in .claude/skills/cv-forge/scripts/).
# Repo-only changes (20 Dec 2026): the official record defaults to the candidate profile, and job
# headings are checked as v8 designations (prompts/resume_prompt.md section 6) instead of requiring
# the official title on the resume.
"""resume_audit.py - score a resume against a job description and the candidate's official record.

  python tools/resume_audit.py resume.(md|txt|docx) --jd jd.txt [--title "Exact JD title"] [--location "Berlin, Germany"] [--facts FILE] [--json]

Official record (--facts default): the "Proof I can use" section of the candidate profile's facts.md
(profile/facts.md, or the folder in APPLYJET_PROFILE; tools/profile.py). If the profile has no such
section, the truth check is skipped.
For a client (--client <id>, tools/ws.py) only the client's own facts.md counts; without it the audit fails.
Job headings: a heading may be the official title or a JD-tailored designation; either way it must keep
the real level word and never add seniority (Senior, Manager, Lead, Head, Director...) that the official
title for that company does not have.

Score 0-100 (target 85+, no red flags). Sections: top third 15, keywords 25, bullets 25, language 10, format 10, truth 15.
Red flags (hard stops): numbers marked unconfirmed in the record, personal data that never stands on a resume (work permission of any country too),
first-person bullets, missing contact basics, a heading that adds seniority or drops "Intern", a heading with
brackets, and the old one-line heading format ("Title (x) | Company | Dates"). Stdlib only (python-docx used if installed for .docx).
"""
import argparse
import json
import os
import re
import sys
import zipfile
from collections import Counter

TOOLS = os.path.dirname(os.path.abspath(__file__))
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import guard, keyword_score, world, ws  # noqa: E402



def _default_facts():
    """The profile's facts.md when it has a 'Proof I can use' section. A client: their facts.md and nothing else."""
    if ws.client() != ws.ME:
        return ws.path("profile", "facts.md")
    import importlib.util
    try:
        spec = importlib.util.spec_from_file_location(
            "applyjet_profile", os.path.join(os.path.dirname(os.path.abspath(__file__)), "profile.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        f = mod.path("facts.md")
        if os.path.exists(f) and re.search(r"^##\s*Proof I can use", open(f, encoding="utf-8", errors="replace").read(), re.M | re.I):
            return f
    except Exception:
        pass
    return ""  # nothing to check against


DEFAULT_FACTS = _default_facts()
# "lead" as in sales leads ("Lead Generation Intern") is not a rank
LEAD_NOT_RANK = r"(?!\s+(?:generation|gen|qualification|qualifying|nurtur\w*|scoring|sourcing|research|conversion|follow\w*|management|routing))"
SENIORITY = ["senior", "manager", "lead", "head", "director", "principal", "chief", "vp", "vice president"]

STOP = set("""a an and or the of to in on for with at by from as is are be been being this that these those it its our your
you we they he she his her their them us will would can could should may might must shall do does did done have has had
having not no nor but if then than so such very more most other some any each every all both few many much own same also
into over under about above below up down out off again further once here there when where why how what which who whom
etc via per across within without including include includes including team role job work working company candidate
develop developing source proactively seek evaluate advance contribute document communicate establish establishing
build building speak need needs want wants like love apply applying ideal opportunity opportunities day days
candidates experience years year strong excellent great good ability able skills skill knowledge understanding looking
join us we're you'll you're our new using use based help ensure make making across key well plus""".split())

BUZZ = ["spearheaded", "leveraged", "leverage", "utilised", "utilized", "synergy", "seamless", "robust", "dynamic",
        "results-driven", "results driven", "passionate", "orchestrated", "fostered", "impactful", "pivotal",
        "cutting-edge", "delve", "empower", "elevate", "streamline", "unlock", "holistic", "meticulous",
        "proven track record", "team player", "detail-oriented", "go-getter", "think outside the box", "hard-working",
        "hardworking", "self-starter", "rockstar", "ninja", "guru"]
WEAK_OPEN = re.compile(r"^(responsible for|duties|helped|assisted|worked on|involved in|participated in|tasked with|"
                       r"in charge of|handled|various|successfully)\b", re.I)
PRONOUN = re.compile(r"\b(i|me|my|mine|i'm|i've|myself)\b", re.I)
PERSONAL = [(r"\bdate of birth\b|\bd\.?o\.?b\.?\b|\bborn (on|in)\b", "date of birth"),
            (r"\bmarital status\b|\bmarried\b|\bsingle\b(?! (page|column))", "marital status"),
            (guard.CITIZEN, "nationality or citizenship"), (guard.PERMISSION, "visa or work permission"),
            (r"\bphoto(graph)?\b", "photo"), (r"\bpps\b", "PPS number")]
HEADINGS = {"summary": r"^(#+\s*)?(professional )?(summary|profile)\b", "skills": r"^(#+\s*)?(key |core )?skills\b",
            "experience": r"^(#+\s*)?(professional |work )?experience\b", "education": r"^(#+\s*)?education\b"}
NUM = re.compile(r"(?:€|eur\s?|\$|£)?\s?\d+(?:[.,]\d+)?\s?(?:%|x\b|k\b|m\b|cr\b|million\b|bn\b)?|\b\d+(?:\.\d+)?x\b", re.I)


def read_text(path):
    if path.lower().endswith(".docx"):
        try:
            import docx  # python-docx
            d = docx.Document(path)
            parts = []
            for p in d.paragraphs:
                style = (p.style.name if p.style is not None else "") or ""
                is_list = "list" in style.lower() or p._p.find(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}numPr") is not None
                parts.append(("- " + p.text) if is_list and p.text.strip() else p.text)
            for t in d.tables:
                parts.append("[TABLE] " + " | ".join(c.text for r in t.rows for c in r.cells))
            hf = []
            for s in d.sections:
                hf += [p.text for p in s.header.paragraphs if p.text.strip()] + [p.text for p in s.footer.paragraphs if p.text.strip()]
            return "\n".join(parts), {"tables": len(d.tables), "header_footer_text": hf}
        except ImportError:
            with zipfile.ZipFile(path) as z:
                xml = z.read("word/document.xml").decode("utf-8", "replace")
            text = re.sub(r"</w:p>", "\n", xml)
            return re.sub(r"<[^>]+>", "", text), {"tables": xml.count("<w:tbl>"), "header_footer_text": []}
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read(), {"tables": 0, "header_footer_text": []}


def norm_num(s):
    s = s.lower().replace(",", "").replace(" ", "").replace("eur", "€")
    s = s.replace("million", "m")
    return s.strip()


def load_facts(path):
    """Verified numbers/titles from the 'Proof I can use' part of the record; unconfirmed ones from 'NOT confirmed' lines."""
    if not path or not os.path.exists(path):
        return None
    text = open(path, encoding="utf-8", errors="replace").read()
    m = re.search(r"##\s*Proof I can use(.*?)(?:\n##\s|\Z)", text, re.S | re.I)
    block = m.group(1) if m else text
    verified, unconfirmed, titles = set(), set(), []
    unconf_mode = False
    for line in block.splitlines():
        if not line.strip():
            unconf_mode = False          # an "unconfirmed" note only covers its own paragraph
            continue
        if unconf_mode == "para" and line.lstrip().startswith("- "):
            unconf_mode = False          # a sentence note ends where the next bullet starts
        if re.search(r"(?<!now )\b(not confirmed|unconfirmed)\b", line, re.I) and not re.search(r"confirmed true", line, re.I):
            unconf_mode = "list" if line.rstrip().endswith(":") else "para"
        target = unconfirmed if unconf_mode else verified
        for n in NUM.findall(line):
            n = norm_num(n)
            if re.search(r"\d", n) and not re.fullmatch(r"(?:19|20)\d{2}", n):
                target.add(n)
        t = re.search(r"Titles?:(.*)", line)
        if t and not unconf_mode:
            titles += [x.split("(")[0].strip() for x in re.split(r",|;", t.group(1)) if x.strip()]
    # titles can wrap over lines; collect "Title (Company)" pairs anywhere in the official paragraph
    line_titles = list(titles)
    pairs = []
    for tt, co in re.findall(r"([A-Z][A-Za-z&/ ]{3,40}) \(([A-Za-z .&]+)\)", block.split("Confirmed true")[0].split("NOT confirmed")[0]):
        tt = tt.strip()
        if line_titles and tt not in line_titles:
            continue  # with a "Titles:" line, only its titles count (not "Award (Company)" phrases)
        pairs.append((tt, co.strip()))
        if tt not in titles:
            titles.append(tt)
    verified -= unconfirmed
    unconfirmed = {x for x in unconfirmed if not __import__('re').fullmatch(r'[1-9]', x)}
    return {"verified": verified, "unconfirmed": unconfirmed, "titles": titles, "pairs": pairs}


DATES_RX = re.compile(r"\b(?:19|20)\d{2}\b|present", re.I)


def job_headings(lines):
    """(heading, company line, one_line) triples. v8 format: a heading line followed by 'Company | Location | Dates'
    (.md) or 'Company  |  Location<TAB>Dates' (built .docx). Old format, one line: 'Title (x) | Company, City | Dates'."""
    out, company_lines = [], set()
    for i in range(len(lines)):
        if i in company_lines:
            continue
        line = lines[i].strip().strip("*").strip()
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if ("|" in nxt and DATES_RX.search(nxt)
                and line and "|" not in line and not line.startswith(("-", "#", "[")) and len(line.split()) <= 12):
            out.append((line, nxt, False))
            company_lines.add(i + 1)
            continue
        parts = [p.strip() for p in line.split("|")]
        if (len(parts) >= 3 and not line.startswith(("-", "#", "[")) and DATES_RX.search(parts[-1])
                and not re.search(r"\d", parts[0]) and 1 <= len(parts[0].split()) <= 12):
            out.append((parts[0], " | ".join(parts[1:]), True))
    return out


def check_designations(lines, pairs):
    """v8 designations: a plain title (no brackets or slashes), the real level word kept, never added seniority.
    Returns (matched, flags, fixes)."""
    matched, flags, fixes = 0, [], []
    for head, co_line, one_line in job_headings(lines):
        if one_line:
            flags.append(f"Old-format heading '{head} | {co_line[:40]}': put the designation on its own line and "
                         "'Company | Location | Dates' under it (resume_prompt.md section 6).")
        if re.search(r"[()\[\]]", head):
            flags.append(f"Heading '{head}' has brackets: a designation is one plain title (resume_prompt.md section 6.1).")
        elif "/" in head:
            fixes.append(f"Heading '{head}' has a slash: use one title (resume_prompt.md section 6.4).")
        co_low = co_line.lower()
        official = next((t for t, c in pairs if c.lower() in co_low or c.lower().split(" (")[0] in co_low), None)
        if not official:
            continue
        matched += 1
        h, o = re.sub(r"\(.*?\)|\[.*?\]", " ", head).lower(), official.lower()
        for w in SENIORITY:
            pat = r"\b" + w + r"\b" + (LEAD_NOT_RANK if w == "lead" else "")
            if re.search(pat, h) and not re.search(r"\b" + w + r"\b", o):
                flags.append(f"Heading '{head}' adds '{w}', which the official title '{official}' does not have.")
        if re.search(r"\bintern\b", o) and not re.search(r"\bintern\b", h):
            flags.append(f"Heading '{head}' drops 'Intern' (official title '{official}').")
        level = o.split()[-1]
        if not re.search(r"\b" + re.escape(level) + r"\b", h):
            fixes.append(f"Heading '{head}' does not keep the real level word '{level}' from '{official}'.")
    return matched, flags, fixes


DICT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "ats_hound_dict.json")  # repo copy (works in any clone)


def known_terms():
    try:
        d = json.load(open(DICT_PATH, encoding="utf-8"))
        return {t.lower() for k in ("tech", "abilities", "titles") for t in d.get(k, [])}
    except Exception:
        return set()


def jd_keywords(jd, n=25):
    words = re.findall(r"[A-Za-z][A-Za-z+#&-]*", jd)
    grams = Counter()
    for chunk in re.split(r"[.,;:!?()\[\]/|\n•·]+", jd):
        toks = [w.lower().strip(".-") for w in re.findall(r"[A-Za-z][A-Za-z+#&-]*", chunk)]
        for size in (1, 2, 3):
            for i in range(len(toks) - size + 1):
                g = toks[i:i + size]
                if g[0] in STOP or g[-1] in STOP or any(len(x) < 2 for x in g):
                    continue
                if size == 1 and (g[0] in STOP or len(g[0]) < 3):
                    continue
                grams[" ".join(g)] += 1
    acronyms = {w for w in words if re.fullmatch(r"[A-Z]{2,6}s?", w) and w.lower() not in STOP}
    known = known_terms()
    scored = {}
    for g, c in grams.items():
        k = len(g.split())
        boost = 3.0 if g in known else 0
        if c < 2 and not boost and g.upper() not in acronyms:
            continue
        scored[g] = c * (1.6 if k > 1 else 1.0) + boost
    for a in acronyms:
        scored[a.lower()] = scored.get(a.lower(), 0) + 2.5
    first = jd.strip().splitlines()[0] if jd.strip() else ""
    proper = {w.lower() for w in re.findall(r"\b[A-Z][a-z]+\b", " ".join(re.split(r"[,.(|]| - | – | at ", first)[1:2]))}
    for g in list(scored):
        if set(g.split()) & proper:
            scored.pop(g)
    top = sorted(scored, key=lambda g: -scored[g])
    out = []
    for g in top:  # drop unigrams already inside a kept phrase
        if any(g != o and re.search(rf"\b{re.escape(g)}\b", o) for o in out):
            continue
        out.append(g)
        if len(out) >= n:
            break
    if len(out) < n:  # short JDs: top up with single-occurrence content words, longest phrases first
        rest = sorted((g for g, c in grams.items() if g not in out and g not in scored and len(g) > 3 and len(g.split()) <= 2),
                      key=lambda g: (-len(g.split()), -grams[g]))
        for g in rest:
            if any(re.search(rf"\b{re.escape(g)}\b", o) or re.search(rf"\b{re.escape(o)}\b", g) for o in out):
                continue
            out.append(g)
            if len(out) >= n:
                break
    return out


SUMMARY_MIN_WORDS, SUMMARY_MAX_WORDS = 35, 50  # prompts/resume_prompt.md section 10


def title_from_jd(jd_text):
    """Job title from a saved JD. Handles a first line of "Title", "Title at Company", "Title - Company" and the
    "Company - Title" form that tools/jd_fetch.py writes (a line like "Role: Title" or "Title: X" wins)."""
    lines = [l.strip() for l in jd_text.strip().splitlines() if l.strip()]
    for l in lines[:8]:
        m = re.match(r"(?:job\s+)?(?:title|role|position)\s*:\s*(.+)", l, re.I)
        if m:
            return " ".join(m.group(1).split()[:8])
    first = lines[0] if lines else ""
    parts = [p.strip() for p in re.split(r" - | – | — | \| ", first) if p.strip()]
    role_words = re.compile(r"\b(manager|executive|representative|rep|specialist|analyst|associate|coordinator|consultant|"
                            r"adviser|advisor|officer|developer|engineer|director|lead|intern|agent|partner|sdr|bdr|"
                            r"administrator|assistant|marketer|designer|owner|strategist)\b", re.I)
    if len(parts) > 1:
        withrole = [p for p in parts if role_words.search(p)]
        first = withrole[0] if withrole else parts[0]
    first = re.split(r"[,.(]| at ", first)[0].strip()
    return " ".join(first.split()[:8])


def bullets_of(text):
    return [re.sub(r"^\s*[-*•●▪]\s*", "", l).strip() for l in text.splitlines() if re.match(r"^\s*[-*•●▪]\s+\S", l)]


def audit(resume_path, jd_text="", title="", facts_path=DEFAULT_FACTS, location=""):
    if facts_path == DEFAULT_FACTS:
        facts_path = _default_facts()  # ws.use() may have changed the client since this file was imported
    text, meta = read_text(resume_path)
    low = text.lower()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    rep = {"score": 0, "sections": {}, "red_flags": [], "fixes": [], "keywords": {}, "stats": {}}
    flags, fixes = rep["red_flags"], rep["fixes"]

    # ---- top third (15)
    top = "\n".join(lines[:10]).lower()
    s_top = 0
    has_email = bool(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text))
    has_phone = bool(re.search(r"(\+?\d[\d\s()-]{8,}\d)", text))
    has_li = "linkedin.com/in/" in low
    s_top += 1.5 * has_email + 1.5 * has_phone + 2 * has_li
    if not (has_email and has_phone):
        if resume_path.lower().endswith(".md"):
            fixes.append("No contact line in the .md (md2docx adds it). Audit the built .docx too.")
            s_top += 3
        else:
            flags.append("Contact basics missing (email and phone) in the document body.")
    if not has_li and not resume_path.lower().endswith(".md"):
        fixes.append("Add your LinkedIn URL to the contact line (recruiters check it next).")
    if meta["header_footer_text"]:
        fixes.append("Move text out of the Word header/footer into the body; many ATS skip headers: " + "; ".join(meta["header_footer_text"])[:120])
    summ = ""
    m = re.search(r"(?:summary|profile)\s*\n+(.+?)(?:\n\s*\n|\n#|\n[A-Z ]{4,}\n)", text, re.I | re.S)
    if m:
        summ = m.group(1).strip()
    jd_title = title
    location = location or keyword_score.job_place(jd_text)
    where = keyword_score.place_words(location, world.home_of())  # the town and country of the job are no words of its title
    if not jd_title and jd_text.strip():
        jd_title = title_from_jd(jd_text)
    if jd_title:
        tkey = re.sub(r"[^a-z0-9 ]", " ", jd_title.lower())
        tkey = " ".join(w for w in tkey.split() if w not in {"m", "f", "d", "the", "a", "hybrid", "remote",
                                                               "emea", "apac", "uki", "dach", "nordics", "benelux", "eu", "europe",
                                                               "global", "international", "uk", "i"} | where)
        # Title match counts in the job designations and Key Skills, never in the summary: resume_prompt.md bans a
        # headline (section 12) and bans claiming the target title in the summary (section 10).
        body = low.replace(summ.lower(), " ") if summ else low
        body = re.sub(r"[^a-z0-9 ]", " ", body)
        hit = tkey and (f" {tkey} " in f" {' '.join(body.split())} ")
        core = [w for w in tkey.split() if len(w) > 2]
        part = sum(1 for w in core if re.search(rf"\b{re.escape(w)}\b", body)) / max(1, len(core))
        s_top += 6 if hit else 6 * part * 0.6
        if not hit:
            fixes.append(f'Use the JD title words "{jd_title}" in a job designation or Key Skills group label where the '
                         f'experience proves them (no headline, and never claim the target title in the summary).')
        if summ and tkey and f" {tkey} " in f" {' '.join(re.sub(r'[^a-z0-9 ]', ' ', summ.lower()).split())} ":
            fixes.append(f'The summary names the target title "{jd_title}"; describe the function instead (prompt section 10).')
    else:
        s_top += 3
    sw = len(summ.split())
    if summ:
        s_top += 2 if sw <= SUMMARY_MAX_WORDS else 1
        s_top += 2 if re.search(r"\d", summ) else 0
        if sw > SUMMARY_MAX_WORDS:
            fixes.append(f"Summary is {sw} words; keep it to {SUMMARY_MIN_WORDS}-{SUMMARY_MAX_WORDS} (prompt section 10).")
        if not re.search(r"\d", summ):
            fixes.append("Put your single best true number in the summary.")
    else:
        fixes.append("Add a 3-sentence Professional Summary at the top.")
    rep["sections"]["top_third"] = round(min(15, s_top), 1)

    # ---- keywords (25)
    s_kw = 12.5
    if jd_text.strip():
        kws = jd_keywords(jd_text)
        found = [k for k in kws if re.search(rf"\b{re.escape(k)}\b", low)]
        missing = [k for k in kws if k not in found]
        cov = len(found) / max(1, len(kws))
        s_kw = 25 * cov
        rep["keywords"] = {"top": kws, "found": found, "missing": missing, "coverage": round(cov * 100)}
        if cov < 0.8:
            fixes.append("Missing JD terms (add only where true): " + ", ".join(missing[:12]))
    else:
        fixes.append("No JD given: keyword score assumed at 50%. Pass --jd jd.txt.")
    rep["sections"]["keywords"] = round(s_kw, 1)

    # ---- bullets (25)
    bl = bullets_of(text)
    n = len(bl) or 1
    with_num = [b for b in bl if re.search(r"\d", b)]
    weak = [b for b in bl if WEAK_OPEN.search(b)]
    pron = [b for b in bl if PRONOUN.search(b)]
    lens = [len(b.split()) for b in bl]
    ok_len = [x for x in lens if 10 <= x <= 30]
    openers = Counter((b.split() or [""])[0].lower().strip(",.") for b in bl)
    rep_open = {w: c for w, c in openers.items() if c > 2 and w}
    ratio = len(with_num) / n
    s_b = 10 * min(1, ratio / 0.6) + (5 if not weak else max(0, 5 - 2 * len(weak))) + (4 if not rep_open else 1) \
        + 3 * (len(ok_len) / n) + (3 if not pron else 0)
    rep["stats"].update({"bullets": len(bl), "with_numbers_pct": round(ratio * 100), "avg_words": round(sum(lens) / n, 1) if bl else 0})
    if ratio < 0.6:
        fixes.append(f"Only {round(ratio*100)}% of bullets carry a number; aim for 60%+ (true numbers only).")
    for b in weak[:4]:
        fixes.append(f'Weak opener (duty, not result): "{b[:70]}…"')
    if rep_open:
        fixes.append("Same opening verb more than twice: " + ", ".join(f"{w} x{c}" for w, c in rep_open.items()))
    if pron:
        flags.append(f"First-person words in {len(pron)} bullet(s), e.g. \"{pron[0][:60]}…\"")
    long_b = [b for b in bl if len(b.split()) > 30]
    if long_b:
        fixes.append(f"{len(long_b)} bullet(s) over 30 words; split or tighten.")
    rep["sections"]["bullets"] = round(s_b, 1)

    # ---- language (10)
    buzz = sorted({w for w in BUZZ if re.search(rf"\b{re.escape(w)}\b", low)} - {w for w in BUZZ if re.search(rf"\b{re.escape(w)}\b", (jd_text or "").lower())})
    dashes = text.count("—")
    s_l = (6 if not buzz else max(0, 6 - 1.5 * len(buzz))) + (2 if not dashes else 0) + 2
    if buzz:
        fixes.append("AI/cliché words to replace with plain verbs: " + ", ".join(buzz))
    if dashes:
        fixes.append(f"{dashes} em dash(es); use commas or full stops.")
    rep["sections"]["language"] = round(s_l, 1)

    # ---- format & length (10)
    words = len(re.findall(r"\w+", text))
    heads = {k: any(re.match(p, l, re.I) for l in lines) for k, p in HEADINGS.items()}
    s_f = 5 * (sum(heads.values()) / len(heads))
    s_f += 5 if 450 <= words <= 1000 else (3 if 350 <= words <= 1150 else 1)
    if meta["tables"]:
        s_f -= 2
        fixes.append(f"{meta['tables']} table(s) in the DOCX; Workday reads tables out of order. Use plain lines.")
    for k, v in heads.items():
        if not v:
            fixes.append(f"Add a standard '{k.title()}' heading.")
    if words > 1000:
        fixes.append(f"{words} words: likely over 2 pages; cut older or less relevant lines.")
    if words < 350:
        there = {p["cc"] for p in world.place_of(location)}
        fixes.append(f"{words} words: thin for 5+ years; {'one or two pages are' if there and there <= {'US', 'CA'} else 'two pages is'} normal.")
    rep["stats"]["words"] = words
    rep["sections"]["format"] = round(max(0, s_f), 1)

    # ---- truth (15)
    s_t = 15
    facts = load_facts(facts_path)
    for pat, what in PERSONAL:
        if re.search(pat, low, re.I):
            flags.append(f"Remove {what} from the CV (never on a resume, for any country; it goes in form questions only).")
            s_t -= 3
    if facts:
        clean = re.sub(r"\+?\d[\d\s()-]{7,}\d|[\w.+-]+@[\w.-]+|https?://\S+|\b\w+\.(?:com|ie|io|net)\S*", " ", text)
        clean = re.sub(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}", " ", clean, flags=re.I)
        clean = re.sub(r"\b\d+\+?\s*(?:years?|yrs?|months?|pages?|weeks?)\b|\bq[1-4]\b|\b(?:19|20)\d{2}\b", " ", clean, flags=re.I)
        nums = {norm_num(x) for x in NUM.findall(clean) if re.search(r"\d", x)}
        nums = {x for x in nums if not re.fullmatch(r"\+?\d{6,}|[1-9]", x)}
        bad = sorted(x for x in nums if x in facts["unconfirmed"])
        unknown = sorted(x for x in nums if x not in facts["verified"] and x not in facts["unconfirmed"])
        for x in bad:
            flags.append(f"Unconfirmed claim '{x}' (marked NOT confirmed in the official record). Remove it or get it confirmed.")
        if bad:
            s_t = 0
        if unknown:
            s_t -= min(9, 1.5 * len(unknown))
            fixes.append("Numbers not found in the official record, check each is true: " + ", ".join(unknown[:12]))
        missing_titles = [t for t in facts["titles"] if t and t.lower() not in low]
        matched, d_flags, d_fixes = check_designations(lines, facts.get("pairs", []))
        flags += d_flags
        fixes += d_fixes
        s_t -= 3 * len(d_flags) + 1 * len(d_fixes)
        if facts["titles"] and len(missing_titles) == len(facts["titles"]) and not matched:
            flags.append("No job heading matches an official title or a company in the official record. Each heading must be "
                         "the official title or a JD-tailored designation that keeps the real level word (resume_prompt.md section 6).")
            s_t -= 5
        rep["stats"]["official_titles_missing"] = missing_titles
        rep["stats"]["designations_checked"] = matched
    elif ws.client() != ws.ME:
        flags.append(f"No facts to check this resume against: fill in {ws.path('profile', 'facts.md')} first.")
        s_t = 0
    else:
        fixes.append("No official record found (profile facts.md, section 'Proof I can use'); truth check skipped.")
    rep["sections"]["truth"] = round(max(0, s_t), 1)

    rep["score"] = round(sum(rep["sections"].values()))
    rep["verdict"] = "FAIL (fix red flags)" if flags else ("STRONG" if rep["score"] >= 85 else "NEEDS WORK")
    return rep


def to_md(rep, path):
    s = rep["sections"]
    out = [f"# Resume audit: {os.path.basename(path)}", "",
           f"**Score {rep['score']}/100 · {rep['verdict']}**", "",
           f"| Top third | Keywords | Bullets | Language | Format | Truth |", "|---|---|---|---|---|---|",
           f"| {s['top_third']}/15 | {s['keywords']}/25 | {s['bullets']}/25 | {s['language']}/10 | {s['format']}/10 | {s['truth']}/15 |", ""]
    st = rep["stats"]
    out.append(f"Words {st.get('words')} · bullets {st.get('bullets')} · with numbers {st.get('with_numbers_pct')}% · avg {st.get('avg_words')} words/bullet")
    if rep["keywords"]:
        out.append(f"JD keyword coverage {rep['keywords']['coverage']}% ({len(rep['keywords']['found'])}/{len(rep['keywords']['top'])})")
    if rep["red_flags"]:
        out += ["", "## Red flags (hard stops)"] + [f"- {x}" for x in rep["red_flags"]]
    if rep["fixes"]:
        out += ["", "## Fixes, biggest first"] + [f"- {x}" for x in rep["fixes"]]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("resume")
    ap.add_argument("--jd", help="job description text file")
    ap.add_argument("--title", default="", help="exact job title (default: first line of the JD)")
    ap.add_argument("--location", default="", help="where the job is (default: from the JD)")
    ap.add_argument("--facts", default=DEFAULT_FACTS, help="official record (default: the profile's facts.md)")
    ap.add_argument("--json", action="store_true")
    ws.add_arg(ap)
    a = ap.parse_args()
    a.resume, a.facts = ws.find(a.resume), a.facts if a.facts == DEFAULT_FACTS else ws.find(a.facts)
    jd = open(ws.find(a.jd), encoding="utf-8", errors="replace").read() if a.jd else ""
    rep = audit(a.resume, jd, a.title, a.facts, a.location or keyword_score.job_place(jd, a.jd or ""))
    if a.json:
        print(json.dumps(rep, indent=1, default=list))
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(to_md(rep, a.resume))
    sys.exit(0 if not rep["red_flags"] else 2)


if __name__ == "__main__":
    main()

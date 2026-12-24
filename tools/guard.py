"""guard.py: nothing of one person ends up in another person's papers.

  python tools/guard.py check resumes/Nora-Byrne-FE.docx --client nora [--job fernway-executive] [--json]
  python tools/guard.py check resumes_md/Fernway_v8.md resumes_md/Fernway_CoverLetter.md --client nora

Reads .md, .txt and .docx (also what Word does not show at first sight: page headers, comments, links, author). Exit code 1
and a line for each problem when
  somebody else   a name, email, phone, LinkedIn, website, address or project of another client or of the owner is in it, or
                  their name is in the name of the file
  header          this client's name, email or phone is not at the top of a resume or letter
                  (a resume .md has no header yet: the builder prints it from the profile)
  facts           an employer, a degree or a date range is not in this client's profile/facts.md
  private         work permission in any country, date of birth, nationality or a note of "Right to work" is in a resume or letter
  not finished    template text such as <Company> is still in it
  the job         (--job) the letter does not name the company, or enough of our other clients are at this job already
What two clients really share (a name, a home, a project they did together) is fine when it stands in both their profiles. An
email address and a phone number belong to one person only: whose they are says the record, never the profile.

It is a gate: tools/applyjet.py runs it in `gates` and `letter`, tools/apply_form.py before Submit. For the owner's own papers
only the first of these points counts there, as soon as there is a client.
  import guard;  guard.check("resumes/Nora-Byrne-FE.docx", "nora")
  -> {"ok", "file", "client", "kind", "problems": [...], "others": those of the problems that are about somebody else}
"""
import argparse, json, os, re, sys, urllib.parse, zipfile
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import keyword_score, world, ws  # noqa: E402

HEADER_LINES = 8           # name and contact details stand within the first lines
NOT_PRINTED = "key optimizations summary"  # this part of a resume .md is for us; the builder leaves it out
AT_WORK = ("tailored", "applied", "interview", "offer")  # our client is at this job: papers made or sent, not yet refused
GENERIC = {"linkedin.com", "github.com", "gitlab.com", "behance.net", "medium.com", "facebook.com", "instagram.com", "x.com"}
WHAT = {"name": "name", "email": "email", "phone": "phone number", "link": "web address", "address": "address", "project": "project"}
JOBS = r"(professional |work )?experience|employment( history)?"
PROJECTS = r"(selected |key )?projects"
PARTS = JOBS + r"|education|(key |core )?skills|(professional )?summary"  # a file with one of these headings is a resume
PERMISSION = (r"\bstamp[ -]?[0-6] ?[ag]?\b|\bwork permits?\b|\bvisas?\b|\bright to work\b|\bpermi(?:ssion|tted) to work\b|\bwork authori[sz]ation\b"
              r"|\b(?:authori[sz]ed|eligible|entitled|permitted) to (?:live and )?work\b|\bright to live and work\b|\b(?:full |unrestricted )?work(?:ing)? rights (?:in|for)\b|\bfull work(?:ing)? rights\b"
              r"|\bneeds? sponsorship\b|\b(?:need|require)s? (?:a |an )?(?:visa |work |employer )?sponsor\b|\b(?:without|require|requires|visa) sponsorship\b"
              r"|\bsponsorship (?:is )?(?:not )?(?:needed|required)\b|\bgreen[- ]cards?\b|\bsettled status\b|\bpermanent residen(?:ts?|ce|cy)\b"
              r"|\bleave to remain\b|\bh-?1b\b|\bblue card holder\b|\beu blue card\b|\b(?:residence|residency|employment) permits?\b"
              r"|\bindefinite leave\b|\bilr\b|\bUS[- ]person\b(?=\s*(?:$|[.,;:)|\n]|(?:status|under|as defined)\b))|\b(?:PR|permanent residency) holders?\b|\bcritical skills (?:employment )?permits?\b|\b(?:hold|holder of|holding|have|on) an? employment pass\b|\bemployment pass(?: holder)?(?=\s*(?:$|[.,;:)|\n]))"
              r"|\b(?:arbeitserlaubnis|arbeitsgenehmigung|aufenthalts(?:titel|erlaubnis|genehmigung)|niederlassungserlaubnis|werkvergunning|verblijfsvergunning)\b"
              r"|\b(?:permis de (?:travail|séjour)|titre de séjour|permiso de (?:trabajo|residencia)|permesso di (?:soggiorno|lavoro))\b")
_USUAL = {"yes", "no", "ok", "none", "nothing", "sure", "unsure", "unknown", "home", "ask", "asked", "later", "soon", "new", "old", "student", "work", "working", "graduate",
          "family", "wife", "husband", "partner", "spouse", "full", "time", "valid", "current", "active", "pending", "applied", "renewed", "expired", "city", "here", "born", "there"}
BIRTH = r"\bdate of birth\b|\bd\.?o\.?b\b|\bborn (?:on|in)\b"
_LANDS = "|".join(sorted({re.escape(ws.letters(n)) for x in world.LANDS.values() for n in (x["n"], *x.get("a", [])) if len(n) > 1}, key=len, reverse=True))
_FROM = r"(?:\w{2,}(?:ian|ean|can|ish|ese|ani|[aei]li|tch|sh|ch|ss|wi)|" + _LANDS + ")"  # Indian, Dutch, US, New Zealand
CITIZEN = (r"\bnationality\b|\bcitizenship\b|\b(?:e\.?u|eea|irish|british|uk) (?:citizen|national|passport)\b"
           rf"|\b(?:{_FROM}|german|u\.s\.?a?\.?|dual) (?:citizen|passport)\b|\b(?:citizen|national) of (?:the )?(?:{_LANDS})\b"
           rf"|\b(?:{_FROM}|german|dual) national(?=\s*(?:$|[.,;:)|\n•·]|(?:with|who|by|living|based|holding|residing)\b))")  # not "Canadian National Railway"
UNFINISHED = re.compile(r"<[A-Z][^<>\n]{1,60}>|\{\{\w+\}\}|\bTODO\b")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
MONTH = r"\b((?:" + "|".join(MONTHS) + r")[a-z]{0,6})\b\.?"
HALF = re.compile(MONTH + r"(\s*(?:-|–|—|\bto\b)\s*" + MONTH + r" )((?:19|20)\d\d)", re.I)  # June to August 2024
DAY = r"(?:" + MONTH + r",? |\b(\d\d?)[/.])?((?:19|20)\d\d)"
RANGE = re.compile(DAY + r"\s*(?:-|–|—|\bto\b|\buntil\b)\s*(?:" + DAY + r"\b|(present|now|today|current|ongoing)\b)", re.I)


# ------------------------------------------------------------------ the file --
def _docx(path):
    """(lines a reader sees, lines of the page header, everything else in the file)."""
    def lines_of(data):
        out, tag = [], lambda e: e.tag.rsplit("}", 1)[-1]
        root = ET.fromstring(data)
        for p in root.iter():
            if tag(p) == "p":
                text = ""
                for e in p.iter():
                    text += {"tab": "\t", "br": "\n", "cr": "\n", "noBreakHyphen": "-"}.get(tag(e), "")
                    text += e.text or "" if tag(e) in ("t", "delText") else ""  # delText: taken out with "track changes", still there
                out += text.split("\n")
        return out, [e.get(k) for e in root.iter() if tag(e) == "docPr" for k in ("descr", "title") if e.get(k)]
    body, top, rest = [], [], []
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n == "word/document.xml" or re.fullmatch(r"word/(header|footer|comments|footnotes|endnotes)\w*\.xml", n):
                lines, pictures = lines_of(z.read(n))
                (body if n == "word/document.xml" else top if n.startswith("word/header") else rest).extend(lines)
                rest += pictures
            elif re.fullmatch(r"docProps/\w+\.xml", n):
                rest += [e.text for e in ET.fromstring(z.read(n)).iter() if e.text]
            elif n.endswith(".rels"):
                rest += [e.get("Target", "") for e in ET.fromstring(z.read(n)).iter() if e.get("TargetMode") == "External"]
    return body, top, rest


class Paper:
    """One file as text, in the forms that are compared."""

    def __init__(self, path):
        self.type = os.path.splitext(path)[1].lower()
        if self.type == ".docx":
            body, top, rest = _docx(path)
        elif self.type in (".md", ".txt"):
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                body, top, rest = f.read().splitlines(), [], []
        else:
            raise ws.WsError(f"{os.path.basename(path)}: only .md, .txt and .docx can be checked. "
                             "For a PDF check the Word file it was made from.")
        self.lines = [line.strip() for line in body if line.strip()]
        name = re.sub(r"[\W_]+", " ", os.path.splitext(os.path.basename(path))[0]).title()  # the employer reads it too
        self._forms("\n".join([*top, *self.lines, *rest, name]))
        end = next((i for i, x in enumerate(self.lines) if ws.plain(_heading(x)) == NOT_PRINTED), len(self.lines))
        self.lines = self.lines[:end]
        self.top = "\n".join([*top, *self.lines[:HEADER_LINES]])
        self.shown = ws.letters("\n".join([*top, *self.lines, *rest]))
        if any(re.fullmatch(PARTS, _heading(x) or "", re.I) for x in self.lines):
            self.kind = "resume"
        elif any(re.match(r"subject:", x, re.I) for x in self.lines[:5]):
            self.kind = "other"  # an email
        else:
            letter = re.search(r"cover[-_ ]?letter|(^|[-_ ])letter([-_ .]|$)", os.path.basename(path), re.I)
            self.kind = "letter" if letter or any(re.match(r"dear\b", x, re.I) for x in self.lines[:20]) else "other"

    def _forms(self, text):
        self.text = ws.letters(text)
        self.low = urllib.parse.unquote(self.text).lower()
        self.words = f" {ws.plain(text)} "
        self.numbers = [re.sub(r"\D", "", n) for n in re.findall(r"\+?\d(?:[ \t().\u00a0/-]*\d){6,}", text)]

    def part(self, title):
        """The lines under a heading, up to the next heading."""
        out, on = [], False
        for line in self.lines:
            h = _heading(line)
            if h is not None:
                on = re.fullmatch(title, h, re.I) is not None
            elif on:
                out.append(line)
        return out


class _Text(Paper):
    """A piece of text that is not a file."""

    def __init__(self, text):
        self.lines = text.splitlines()
        self._forms(text)


def _heading(line):
    """The words of a heading ("## Education", EDUCATION as in the built Word file, Education), None for any other line."""
    m = re.match(r"#+\s+(.+)", line)
    if m:
        return m.group(1).strip()
    capitals = line.isupper() and "|" not in line and len(line.split()) <= 5 and not re.search(r"\d", line)
    return line if capitals or re.fullmatch(f"{PARTS}|{PROJECTS}|certifications", line, re.I) else None


# ------------------------------------------------------------------ the people --
def _candidate(cid):
    """candidate.json of a client, {} when there is none or it is broken (then the record still says who it is)."""
    try:
        c = ws.read_json(ws.path("profile", "candidate.json", cid=cid), {})
        return c if isinstance(c, dict) else {}
    except ws.WsError:
        return {}


def _papers(cid, *names):
    """The text of files in the profile folder."""
    out = []
    for n in names:
        p = ws.path("profile", n, cid=cid)
        if os.path.isfile(p):
            with open(p, encoding="utf-8-sig", errors="replace") as f:
                out.append(f.read())
    return "\n".join(out)


def _link(v):
    """linkedin.com/in/nora from any way of writing it, "" for a site everybody uses."""
    v = urllib.parse.unquote(ws.letters(v)).lower().strip().rstrip("/")
    v = re.sub(r"^(?:https?://)?(?:www\.)?(?:\w\w\.(?=linkedin))?", "", v)
    return "" if v in GENERIC else v


def on_record(record):
    """The email addresses and phone numbers in the record of a person."""
    other_systems = [x.get("email") for x in (record.get("external") or {}).values() if isinstance(x, dict)]
    return _contacts([record.get("email"), record.get("phone"), *other_systems])


def _contacts(values):
    """{kind: {form to compare: as it is written}} of emails, phone numbers and web addresses."""
    own = {k: {} for k in WHAT}
    for v in values:
        v = str(v or "").strip()
        digits = re.sub(r"\D", "", v)
        if "<" in v:
            continue
        if "@" in v:
            own["email"][v.lower()] = v
        elif re.search(r"[a-z]\.[a-z]{2}", v, re.I):
            own["link"].update({_link(v): v} if _link(v) else {})
        elif len(digits) >= 7 and not re.search(r"[a-z]", v, re.I):
            own["phone"][digits[-8:]] = v  # the end of a number is the same with and without the country code
    return own


def person(cid, record):
    """What tells this person apart from others: {kind: {form to compare: as it is written}}."""
    c = _candidate(cid)
    mine, own = c.get("personal") or {}, on_record(record)
    contact = [x.get("value") if isinstance(x, dict) else x for x in c.get("contact") or []]
    for kind, values in _contacts([*contact, mine.get("phone_local"), mine.get("github")]).items():
        own[kind].update(values)
    for v in (record.get("name"), c.get("name")):
        if v and "<" not in v:
            own["name"][ws.plain(v)] = v
    address = str(mine.get("address") or "")
    if "<" not in address:
        for part in re.split(r"[,;\n]", address):
            for street in re.findall(r"\b\d+[a-z]?(?: [a-z]\w+){2,}", ws.plain(part)):
                own["address"][street] = part.strip()
            code = re.search(r"\b[a-z]\d[\dw] ?[a-z0-9]{4}\b|\b[a-z]{1,2}\d[a-z\d]? ?\d[a-z]{2}\b", ws.plain(part))  # Eircode, UK
            if code:
                own["address"][code.group()] = part.strip()
    text = _papers(cid, "projects_certs.md")
    titles = re.findall(r"^###\s+[PX]\d+\s+(.+?)\s*(?:\(.*)?$", text, re.M) + re.findall(r'"name":\s*"([^"]+)"', text)
    for t in titles:
        if "<" not in t and len(t.split()) > 1:
            own["project"][ws.plain(t)] = t
    return own


def _finds(paper, kind, form, written):
    """Is this in the paper?"""
    if kind == "email":
        return re.search(rf"(?<![\w.+-]){re.escape(form)}(?![\w-]|\.\w)", paper.low)
    if kind == "phone":
        return any(form in n for n in paper.numbers)
    if kind == "link":
        return re.search(rf"(?<![\w-]){re.escape(form)}(?![\w-])", paper.low)
    if kind == "address":
        return f" {form} " in paper.words or f" {form.replace(' ', '')} " in paper.words
    if kind == "project":  # a title of three words is found anywhere, a shorter one ("Sales Dashboard") only as a project
        labels = [ws.plain(re.split(r"[:(]", x.lstrip("-*• "))[0]) for x in paper.part(PROJECTS)]
        return any(form in x for x in labels) or len(form.split()) > 2 and ws.letters(written) in paper.text
    return _named(paper, form)


def _named(paper, name, links=True):
    """A name in running text: with capitals ("Mark Price", not "to mark price changes"), also with a second name between, also
    as "Price, Mark"; in an email or web address (links) in any form."""
    w = name.split()
    if len(w) < 2:
        return any(ws.plain(x) == name for x in paper.lines)
    first, last = re.escape(w[0]), re.escape(w[-1])
    if not re.search(r"[a-z]", name):  # a script without capitals and often without spaces
        return "".join(w) in paper.words.replace(" ", "")
    for a, b in ((first, last), (last, first)):
        for m in re.finditer(rf"(?<!\w)({a})[\W_]+(?:(\w+)[\W_]+)?({b})(?!\w)", paper.text, re.I):
            if not any(x and x[0].islower() for x in m.groups()):
                return m
    joined = re.compile(rf"(?<![^\W_]){first}[._-]?{last}(?![^\W_])", re.I)
    return links and any(joined.search(x) for x in re.findall(r"\S*[@/]\S*", paper.text))


def strangers(paper, cid, records=None, own_papers=True):
    """[(client, kind, as written)]: what in this paper (or text) belongs to somebody else. Names, projects and links that
    stand in this client's own facts are theirs too; own_papers=False leaves that out (to check those facts themselves)."""
    paper = _Text(paper) if isinstance(paper, str) else paper
    records, out = records or ws.records(), []
    mine = records.get(cid) or {}
    own = {**person(cid, mine), **{k: on_record(mine)[k] for k in ("email", "phone")}}  # these two: not because the profile says so
    facts = _Text(_papers(cid, "facts.md", "projects_certs.md", "candidate.json")) if own_papers else None
    others = [o for o in records if o != cid and (ws.example(cid) or not ws.example(o))]  # a made-up person is nobody
    for other in others:
        for kind, values in person(other, records[other]).items():
            for form, written in values.items():
                shared = form in own[kind] or kind == "name" and any(f" {form} " in f" {n} " for n in own["name"])  # Nora Byrne (Kelly)
                if shared or not _finds(paper, kind, form, written):
                    continue
                if facts and kind in ("name", "project", "link") and _finds(facts, kind, form, written):
                    continue
                out.append((other, kind, written))
    return out


# ------------------------------------------------------------------ the facts --
def ranges(text):
    """The date ranges in a text: {((2016, 9), (2020, 6)): "Sep 2016 - Jun 2020"}; no month: (2024, None); still going on: "now"."""
    def month(word, number):
        return MONTHS.index(word[:3].lower()) + 1 if word else int(number) if number else None
    out = {}
    for m in RANGE.finditer(HALF.sub(r"\1 \4\2\4", text)):
        a, b, now = m.group(1, 2, 3), m.group(4, 5, 6), m.group(7)
        out[((int(a[2]), month(*a[:2])), "now" if now else (int(b[2]), month(*b[:2])))] = m.group().strip()
    return out


def _same_day(a, b):
    return a == b or "now" not in (a, b) and a[0] == b[0] and None in (a[1], b[1])


def _known_range(r, known):
    return any(_same_day(r[0], k[0]) and _same_day(r[1], k[1]) for k in known)


def _employers(facts):
    """[(names, line)]: employers in facts.md, from the table of official titles and the headings of the Experience section."""
    out = []
    for line in facts.part("official titles.*"):
        cells = [x.strip() for x in line.strip("|").split("|")]
        if line.startswith("|") and len(cells) > 2 and not re.fullmatch(r":?-+:?|company", cells[0], re.I):
            out.append((_names(cells[0]), line))
    for line in facts.lines:
        cells = [x.strip() for x in line.lstrip("# ").split("|")]
        if line.startswith("###") and len(cells) > 2:
            out.append((_names(cells[1]), line))
    return out


def _names(company):
    """The ways a company may be written: with and without what stands in brackets or after a comma."""
    short = re.sub(r"\(.*?\)", " ", company)
    return {n for n in (ws.plain(company), ws.plain(short), ws.plain(short.split(",")[0])) if n}


def _facts(paper, cid):
    """Employers, degrees and dates of a resume or letter that are not in the client's facts."""
    text = _papers(cid, "facts.md")
    if not text:
        return ["There is no profile/facts.md, so employers, degrees and dates cannot be checked."]
    facts, out = _Text(text), []
    known, employers = ranges(text + _papers(cid, "projects_certs.md")), _employers(facts)
    import resume_audit
    work = paper.part(JOBS) if paper.kind == "resume" else []
    jobs = resume_audit.job_headings(work)
    if work and not jobs:
        out.append("The jobs cannot be read: under each job title a line 'Company | Location | Dates' is needed.")
    if jobs and not employers:
        out.append("facts.md names no employer: fill in the table 'Official titles' or lines '### Title | Company, City | Dates'.")
    seen = set()
    for _, line, _ in jobs if employers else []:
        company = line.split("|")[0].strip()
        lines = [x for names, x in employers if names & _names(company)]
        seen |= set(ranges(line))
        if not lines:
            out.append(f"Employer '{company}' is not in facts.md.")
        out += [f"Dates of {company}: '{was}' is not in facts.md." for r, was in ranges(line).items()
                if lines and not _known_range(r, ranges("\n".join(lines)))]
    out += [f"The dates '{was}' are not in facts.md." for r, was in ranges("\n".join(paper.lines)).items()
            if r not in seen and not _known_range(r, known)]
    small = {"of", "in", "the", "and", "at", "for", "from", "with"}
    schools = [set(ws.plain(x).split()) for x in facts.part("education.*")]
    for line in paper.part("education.*") if paper.kind == "resume" else []:
        parts = [x for x in line.lstrip("-*• ").split("|")]
        if len(parts) < 2 or ws.plain(line).startswith("certif"):
            continue
        for what in parts if all(re.search(r"(?:19|20)\d\d", x) for x in parts) else [" | ".join(parts)]:  # two degrees on one line
            words = ws.plain(re.sub(r"(?:19|20)\d\d", " ", RANGE.sub(" ", what))).split()
            words = {w for w in words if w not in small and w[:3] not in MONTHS}
            if not any(words <= s for s in schools):
                missing = min((words - s for s in schools), key=len, default=words)
                out.append(f"Education: '{what.strip()}' is not in facts.md (not there: {', '.join(sorted(missing))}).")
    return out


# ------------------------------------------------------------------ private things --
def notes_in(text, cid=None):
    """The notes of the person's list "Right to work" that stand in this text: they are for the person only."""
    notes = [str(x.get("note") or "") for x in world.me(cid or "")["rights"]]
    lands = {ws.plain(n) for x in world.LANDS.values() for n in (x["n"], *x.get("a", []))}
    facts = f" {ws.plain(_papers(cid or ws.client(), 'facts.md'))} "  # "Google" as the place of a real job is fine
    short = lambda n: len(w := ws.plain(n).split()) < 3 and " ".join(w) not in lands and f" {' '.join(w)} " not in facts and any(len(x) > 2 and x not in _USUAL and not x.isdigit() for x in w)
    parts = {n for n in notes if len(ws.plain(n).split()) > 2 or short(n)} | {p.strip() for n in notes for p in re.split(r"[.,;()\n]", n) if len(ws.plain(p).split()) > 3}
    there = [p for p in parts if f" {ws.plain(p)} " in f" {ws.plain(text)} "]
    return sorted(p for p in there if not any(p != q and p in q for q in there))


def permission_in(text):
    """The first words about work permission or citizenship, of any country, or "": they never stand on a resume or letter."""
    m = re.search(PERMISSION, text, re.I) or re.search(CITIZEN, text, re.I)
    return m.group() if m else ""


def _private(paper, cid, record):
    """Work permission, date of birth and nationality, in general words and in the client's own."""
    c, out = _candidate(cid), []
    rights, personal = c.get("work_rights") or {}, c.get("personal") or {}
    facts = "\n".join(re.findall(r"^## *(?:experience|proof|projects|tools)[^\n]*\n(.*?)(?=^## |\Z)", _papers(cid, "facts.md"), re.M | re.S | re.I))
    for what, pattern in (("work permission", PERMISSION), ("date of birth", BIRTH), ("nationality", CITIZEN)):
        for m in re.finditer(pattern, paper.shown, re.I):
            if not re.search(rf"\b{re.escape(m.group())}\b", facts, re.I):  # "handled visa applications" as a real job is fine
                out.append(f"{what[0].upper()}{what[1:]} is never in these papers: '{m.group()}'.")
                break
    said = {"work permission": [record.get("permission"), rights.get("status"), rights.get("card_note")],
            "date of birth": [v for k, v in personal.items() if "birth" in k or k == "dob"], "nationality": []}
    for q, a in (c.get("form_answers") or {}).items():
        for what, pattern in (("date of birth", "birth"), ("nationality", "national|citizen"), ("work permission", "visa|permit|right to work")):
            said[what] += [a] if re.search(pattern, q, re.I) and isinstance(a, str) else []
    for what, texts in said.items():
        for t in (x.strip() for v in texts if v and "<" not in str(v) for x in re.split(r"[.,;()\n]", str(v))):
            words = ws.plain(t).split()
            only_a_date = what != "date of birth" and all(w.isdigit() or w[:3] in MONTHS for w in words)
            if (len(words) > 1 or re.search(r"\d", t)) and len(t) > 5 and not only_a_date and f" {ws.plain(t)} " in f" {ws.plain(paper.shown)} ":
                out.append(f"{what[0].upper()}{what[1:]} is never in these papers: '{t}'.")
    out += [f"A note of Right to work is never in these papers: '{n}'." for n in notes_in(paper.shown, cid)]
    if personal.get("nationality") and ws.plain(personal["nationality"]) in map(ws.plain, re.split(r"[|\n\t•·,]", paper.top)):
        out.append(f"Nationality is never in these papers: '{personal['nationality']}'.")
    return list(dict.fromkeys(out))


# ------------------------------------------------------------------ the job --
def _all_rows(records):
    """{client: applications}, from the folder and from the database: one of them may know more."""
    import db
    out = {}
    for cid in records:
        try:
            out[cid] = list(ws.read_json(ws.path("data", "applications.json", cid=cid), {}).values())
        except ws.WsError:
            out[cid] = []
    if ws.db_path():
        with db.Store(ws.db_path()) as s:
            for cid in filter(s.client, out):
                out[cid] += s.list(cid, "applications", {"status": list(AT_WORK)})
    return out


def job_keys(x):
    """The forms in which a job is compared: its link, and its company and role."""
    import db
    return [k for k in (db.job_link(x.get("link")), db.job_key(x.get("company"), x.get("role"))) if k]


def job_index(rows):
    """{form of a job: {client: how far, by AT_WORK}} from {client: applications}: who of our clients is at which job now."""
    at = {}
    for cid, x in ((c, x) for c, some in rows.items() for x in some):
        if x.get("status") in AT_WORK and not ws.example(cid):
            for k in job_keys(x):
                there = at.setdefault(k, {})
                there[cid] = max(there.get(cid, 0), AT_WORK.index(x["status"]))
    return at


def same_job(cid, job, index):
    """[client]: our other clients at this job who come before this one: they are further, or as far and earlier by id."""
    far = AT_WORK.index(job["status"]) if job.get("status") in AT_WORK else -1
    there = {o: n for k in job_keys(job) for o, n in index.get(k, {}).items() if o != cid}
    return sorted(o for o, n in there.items() if (-n, o) < (-far, cid))


def full(others):
    """Why no more of our clients may apply for a job where these `others` are, "" when one more is fine."""
    most = ws.limit("same_job")
    return "" if len(others) < most else (f"{len(others)} of our other clients are at this job already (at most {most}): many near-identical "
                                          "applications for one job hurt all of them. Leave it out: `python tools/applyjet.py log <id> skipped`.")


def _job(paper, cid, app_id, records):
    job = ws.read_json(ws.path("data", "applications.json", cid=cid), {}).get(app_id)
    if not job:
        return [f"There is no application '{app_id}' for this client."]
    company, where = ws.plain(job.get("company")).split(), keyword_score.place_words(str(job.get("location") or ""), world.home_of(cid))
    company = [w for w in company if len(w) > 2 and w not in ("ltd", "limited", "group", "gmbh", "inc", "the") and w not in where] or company
    out = [f"The letter does not name {job.get('company')}."] if paper.kind == "letter" and not set(company) & set(paper.words.split()) else []
    crowd = full(same_job(cid, job, job_index(_all_rows(records))))
    return out + ([crowd] if crowd else [])


# ------------------------------------------------------------------ all together --
def check(path, cid=None, job=None, records=None):
    """Is this paper of this client, and only of this client? {"ok", "file", "client", "kind", "problems": [plain sentences],
    "others": those of them that are about somebody else}."""
    cid = ws.check_id(cid) if cid else ws.client()
    records = records or ws.records()
    if cid not in records:
        raise ws.WsError(f"There is no client '{cid}'.")
    out = {"ok": False, "file": os.path.basename(path), "client": cid, "kind": "", "problems": [], "others": []}
    try:
        paper = Paper(path)
    except (OSError, zipfile.BadZipFile, ET.ParseError) as e:
        out["problems"].append("There is no such file." if isinstance(e, FileNotFoundError) else f"The file cannot be read ({e}).")
        return out
    out["kind"], p, own = paper.kind, out["problems"], person(cid, records[cid])
    for other, kind, written in strangers(paper, cid, records):
        where = "in the name of the file" if kind == "name" and ws.plain(written) in ws.plain(out["file"]) else "in it"
        out["others"].append(f"The {WHAT[kind]} of {'the owner' if other == ws.ME else 'client ' + other} is {where}: {written}")
    p += out["others"]
    if paper.kind == "letter" or paper.kind == "resume" and paper.type != ".md":
        top = _Text(paper.top)
        for kind, sure in (("name", True), ("email", True), ("phone", False)):
            values = own[kind].items()
            if not values and sure:
                p.append(f"There is no {kind} in this client's profile.")
            elif values and not any(_named(top, f, links=False) if kind == "name" else _finds(top, kind, f, w) for f, w in values):
                p.append(f"The {WHAT[kind]} of this client is not in the first lines ({' or '.join(own[kind].values())}).")
    if paper.kind != "other":
        p += _facts(paper, cid) + _private(paper, cid, records[cid])
    p += [f"Not finished: '{t}' is still in it." for t in sorted(set(UNFINISHED.findall(paper.shown)))]
    p += _job(paper, cid, job, records) if job else []
    out["ok"] = not p
    return out


def main():
    ap = ws.add_arg(argparse.ArgumentParser(description="Nothing of one person ends up in another person's papers."))
    ap.add_argument("command", choices=["check"])
    ap.add_argument("files", nargs="+", help=".md, .txt or .docx")
    ap.add_argument("--job", metavar="ID", help="the application these papers are for")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    records = ws.records()
    rows = [check(ws.find(f), job=a.job, records=records) for f in a.files]
    if a.json:
        print(json.dumps({"ok": all(r["ok"] for r in rows), "client": ws.client(), "files": rows}, ensure_ascii=False, indent=1))
    else:
        for r in rows:
            print(f"GUARD CHECK {r['file']}: " + (f"clean ({r['kind']} of {r['client']})" if r["ok"] else "PROBLEMS"))
            print("".join(f"  - {x}\n" for x in r["problems"]), end="")
    sys.exit(0 if all(r["ok"] for r in rows) else 1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()

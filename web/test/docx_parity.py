#!/usr/bin/env python3
"""docx_parity.py: are the Word files from the dashboard the same as the ones from the tools?

  python web/test/docx_parity.py              resumes and 2 letters, made by the page and by tools/md2docx_v7.py and
                                              tools/letter2docx.py, compared with python-docx: paper, margins, and for every
                                              paragraph the text, font, sizes, bold, colour, place, gaps, tabs, bullets, lines
  python web/test/docx_parity.py --word       also opens the files in Word: does the preview end its pages where Word does?
  python web/test/docx_parity.py Acme_v8 Bright_v8    other texts from resumes_md
  --tools DIR    another tools folder        --keep DIR    keep the files there

It also changes every option of Customize > Resume format in the page and checks that the file changes in that way and in no
other. When the tools read the settings too (tools/config.py), they build the same files with the same options.
Company codes and file names are compared as well, and for jobs in several countries the paper ("By country") and "Open to
relocation" in the contact line. Exit code 1 = something is different.
"""
import argparse, base64, copy, glob, io, json, os, re, shutil, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RESUMES = ["Lanternworks_v8", "FernwaySoftware_v8", "TidewellAnalytics_v8"]  # made-up people: profile.example and clients/demo-nora
LETTERS = ["Lanternworks_CoverLetter", "FernwaySoftware_DigitalMarketing_CoverLetter"]
COMPANIES = ["MintHaven", "XYZ", "XYZ Bakery", "XYZBakery", "Nut TV", "NutTV", "Olive Farm", "OliveFarm",
             "Tilia", "TOPmarkt", "Greenlark", "OAK Industries", "IBM Ireland", "HubSpot Ireland Ltd", "Bank of Ireland", "3M", "LmN",
             "eBay", "J.P. Morgan", "Grant Thornton (Ireland)", "O'Brien & Sons", "Kerry Group plc", "Group Ltd", "DeskFlow", "Three",
             "An Post", "RTÉ", "X", "", "(no name)", "Zoho-Corp", "ABCDEFG Services", "Clipwave", "monday.com", "Tandem, Inc.", "Zürich Énergie & Söhne"]


# ---------------------------------------------------------------- reading a Word file --
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class Look:
    """Formatting as Word works it out: the paragraph itself, then its style and what that is based on, then the file's defaults."""

    def __init__(self, d):
        root = d.styles.element
        self.styles = {s.get(W + "styleId"): s for s in root.iter(W + "style")}
        self.normal = next(k for k, s in self.styles.items() if s.get(W + "default") in ("1", "true") and s.get(W + "type") == "paragraph") \
            if any(s.get(W + "default") for s in self.styles.values()) else "Normal"
        self.default = {k: root.find(f"{W}docDefaults/{W}{k}Default/{W}{k}") for k in ("pPr", "rPr")}
        try:
            num = d.part.numbering_part.element
        except (KeyError, NotImplementedError):
            num = None
        self.num = {} if num is None else {n.get(W + "numId"): next(a for a in num.iter(W + "abstractNum") if a.get(W + "abstractNumId") == n.find(W + "abstractNumId").get(W + "val"))
                                           for n in num.findall(W + "num")}

    def chain(self, own, style, part):
        out, sid, seen = [own], style or self.normal, set()
        while sid and sid not in seen and sid in self.styles:
            seen.add(sid)
            s = self.styles[sid]
            out.append(s.find(W + part))
            base = s.find(W + "basedOn")
            sid = base.get(W + "val") if base is not None else None
        return [x for x in out + [self.default[part]] if x is not None]

    @staticmethod
    def get(chain, tag, attr="val"):
        for el in chain:
            x = el.find(W + tag)
            if x is not None and x.get(W + attr) is not None:
                return x.get(W + attr)

    @staticmethod
    def on(chain, tag):
        for el in chain:
            x = el.find(W + tag)
            if x is not None:
                return x.get(W + "val") not in ("0", "false", "none")
        return False


def text_of(name):
    """the .md of a resume or letter: the person's own, else one of the made-up people"""
    places = [os.path.join(ROOT, *p, name + ".md") for p in (("resumes_md",), ("profile.example", "papers"), ("clients", "demo-nora", "resumes_md"))]
    return next((p for p in places if os.path.exists(p)), places[0])


def facts(path):
    """Everything that decides how a file looks. Sizes in points, measures in 1/20 point like in the file."""
    import docx
    d = docx.Document(path)
    L, sec, paras = Look(d), d.sections[0]._sectPr, []
    size, mar = sec.find(W + "pgSz"), sec.find(W + "pgMar")
    for p in d.paragraphs:
        pPr = p._p.find(W + "pPr")
        sid = pPr.find(W + "pStyle").get(W + "val") if pPr is not None and pPr.find(W + "pStyle") is not None else None
        ch, runs = L.chain(pPr, sid, "pPr"), []
        for r in p._p.iter(W + "r"):
            rc = L.chain(r.find(W + "rPr"), sid, "rPr")
            look = {"font": L.get(rc, "rFonts", "ascii"), "size": int(L.get(rc, "sz") or 0) / 2, "bold": L.on(rc, "b"),
                    "color": (L.get(rc, "color") or "000000").upper().replace("AUTO", "000000")}
            for x in r:
                text = {W + "t": x.text or "", W + "tab": "\t", W + "br": "\n"}.get(x.tag)
                if not text:
                    continue
                if runs and (runs[-1]["look"] == look or text in "\t\n"):
                    runs[-1]["text"] += text  # a tab or a line break has no look of its own
                else:
                    runs.append({"text": text, "look": look})
        tw = lambda tag, attr: int(float(L.get(ch, tag, attr) or 0))
        num, bullet = next((x.find(W + "numPr") for x in ch if x.find(W + "numPr") is not None), None), None
        if num is not None and num.find(W + "numId").get(W + "val") in L.num:
            lvl = next(x for x in L.num[num.find(W + "numId").get(W + "val")].iter(W + "lvl") if x.get(W + "ilvl") == "0")
            ind = next((x.find(W + "ind") for x in [pPr, lvl.find(W + "pPr"), *ch] if x is not None and x.find(W + "ind") is not None), None)
            bullet = {"sign": lvl.find(W + "lvlText").get(W + "val"), "font": lvl.find(f"{W}rPr/{W}rFonts").get(W + "ascii"),
                      "left": int(ind.get(W + "left") or ind.get(W + "start")), "hanging": int(ind.get(W + "hanging"))}
        b = next((x.find(f"{W}pBdr/{W}bottom") for x in ch if x.find(f"{W}pBdr/{W}bottom") is not None), None)
        paras.append({"text": "".join(r["text"] for r in runs), "runs": runs, "place": {"start": "left", None: "left"}.get(L.get(ch, "jc"), L.get(ch, "jc")),
                      "before": tw("spacing", "before"), "after": tw("spacing", "after"), "line": tw("spacing", "line") or 240,
                      "rule": L.get(ch, "spacing", "lineRule") or "auto", "close": L.on(ch, "contextualSpacing"), "keep next": L.on(ch, "keepNext"),
                      "keep lines": L.on(ch, "keepLines"), "widow": L.on(ch, "widowControl"),
                      "tabs": [(int(float(t.get(W + "pos"))), t.get(W + "val")) for x in ch[:1] for t in x.iter(W + "tab")],
                      "under": {k: b.get(W + k) for k in ("val", "sz", "space", "color")} if b is not None else None, "bullet": bullet})
    st, cp = d.settings.element, d.core_properties
    with zipfile.ZipFile(path) as z:
        app, names = z.read("docProps/app.xml").decode("utf-8", "replace"), z.namelist()
        meta = "".join(z.read(n).decode("utf-8", "replace") for n in names if n.startswith("docProps/") and n.endswith(".xml"))
    return {"paper": (int(size.get(W + "w")), int(size.get(W + "h"))),
            "margins": {k: int(mar.get(W + k) or 0) for k in ("top", "bottom", "left", "right", "header", "footer", "gutter")},
            "paragraphs": paras, "author": (cp.author, cp.last_modified_by), "title": cp.title, "notes": (cp.comments or "") + (cp.keywords or "") + (cp.subject or ""),
            "program": (re.search(r"<Application>(.*?)</Application>", app) or [0, ""])[1],
            "mode": next((c.get(W + "val") for c in st.iter(W + "compatSetting") if c.get(W + "name") == "compatibilityMode"), None),
            "view": next((v.get(W + "val") for v in st.iter(W + "view")), None),
            "traces": sorted(set(re.findall(r"python-docx|docx\.js|Un-named|<property\b", meta, re.I))) + [n for n in names if "thumbnail" in n]}


def near(a, b):
    whole = all(isinstance(x, int) and not isinstance(x, bool) for x in (a, b))
    return abs(a - b) <= 1 if whole else a == b  # measures are whole numbers in 1/20 point: 1 is only rounding. Sizes must be equal


def diff(a, b, where="", skip=()):
    """Every difference between two files, in words. a = the one from the page."""
    if where in skip:
        return []
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in b for x in diff(a.get(k), b[k], f"{where}{' ' if where else ''}{k}", skip)]
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        if where.endswith("paragraphs"):
            out = [] if len(a) == len(b) else [f"{len(a)} paragraphs instead of {len(b)}"]
            for i, (x, y) in enumerate(zip(a, b), 1):
                if x["text"] != y["text"]:
                    return out + [f"paragraph {i}: text {x['text'][:60]!r} instead of {y['text'][:60]!r}"]
                out += [f"paragraph {i} {y['text'][:30]!r}: {z}" for z in diff({k: v for k, v in x.items() if k != "text"}, {k: v for k, v in y.items() if k != "text"})]
            return out
        if len(a) == len(b):
            return [x for i, (p, q) in enumerate(zip(a, b)) for x in diff(p, q, f"{where} {i + 1}", skip)]
    return [] if near(a, b) else [f"{where} {a!r} instead of {b!r}"]


# ---------------------------------------------------------------- the tools, in a process of their own --
def tool_side(job):
    """Builds the same files with the tools, into a folder of its own. Works with the old tools (fixed look, a ROOT to change)
    and with the ones that read the settings (tools/config.py)."""
    import importlib.util
    out, tools = job["out"], job["tools"]
    sys.path.insert(0, tools)

    def load(name, as_name=None):
        spec = importlib.util.spec_from_file_location(as_name or name, os.path.join(tools, name + ".py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    R, L = load("md2docx_v7"), load("letter2docx")
    C = getattr(R, "C", None)
    res = {"settings": bool(C), "files": {}, "names": []}
    for sub in ("resumes_md", "resumes"):
        os.makedirs(os.path.join(out, sub), exist_ok=True)
    if C:
        C.home = lambda *p: os.path.join(out, *p)
    for M in (R, L):
        if hasattr(M, "ROOT"):
            M.ROOT = out
    for md in job["mds"]:
        shutil.copy(text_of(md), os.path.join(out, "resumes_md", md + ".md"))
    for name, change in job["looks"].items():
        if change and not C:
            continue
        if C:
            with open(os.environ["APPLYJET_CONFIG"], "w", encoding="utf-8") as f:
                json.dump({"resume": change} if change else {}, f)
        for md in job["mds"] if not change else job["mds"][:1] + job["mds"][-1:]:
            if md in job["letters"]:
                src = os.path.join(out, "resumes_md", md + ".md")
                try:
                    p = L.build(src, "X", page=(change or {}).get("page", "A4"))
                except TypeError:
                    p = L.build(src, "X")
            else:
                p = R.build(md, "X")[0]
            to = os.path.join(out, f"{name}--{md}.docx".replace(" ", "-"))
            shutil.move(p, to)
            res["files"][f"{name}|{md}"] = to
    if job["jobs"]:  # the paper "By country" and the contact line, decided by tools/world.py
        import world
        with open(os.environ["APPLYJET_CONFIG"], "w", encoding="utf-8") as f:
            json.dump({}, f)
        me = world.person(job["me"])
        res["jobs"] = {}
        for name, row in job["jobs"].items():
            row = {"title": row["role"], "location": row["location"], "way": row.get("way", ""), "text": row.get("text", "")}
            page, move = world.paper(row, me), world.relocates(row, me)
            res["jobs"][name] = [page, move]
            for md in job["mds"][:1] + [m for m in job["mds"][-1:] if m in job["letters"]]:
                p = L.build(os.path.join(out, "resumes_md", md + ".md"), "X", page=page) if md in job["letters"] else R.build(md, "X", page=page, relocate=move)[0]
                to = os.path.join(out, f"job-{name}--{md}.docx".replace(" ", "-"))
                shutil.move(p, to)
                res["files"][f"job {name}|{md}"] = to
    P = load("profile", "applyjet_profile_check")
    res["codes"] = [P.company_code(c) for c in job["companies"]]
    if C:
        import docstyle
        for pattern, code, company, role in job["names"]:
            with open(os.environ["APPLYJET_CONFIG"], "w", encoding="utf-8") as f:
                json.dump({"resume": {"file_name": pattern}}, f)
            res["names"].append(docstyle.file_name("resume", code, company, role))
    print("\n@@" + json.dumps(res))


def run_tools(job):
    env = {**os.environ, "APPLYJET_CONFIG": os.path.join(job["out"], "settings.json"), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "APPLYJET_TODAY": job["today"]}
    r = subprocess.run([sys.executable, os.path.abspath(__file__), "--tool-side"], input=json.dumps(job), capture_output=True, text=True, encoding="utf-8", env=env)
    if "\n@@" not in r.stdout:
        sys.exit("the tools stopped:\n" + r.stdout + r.stderr)
    return json.loads(r.stdout.split("\n@@")[-1])


# ---------------------------------------------------------------- what each option must do --
def cm(v):
    return round(v * 360000 / 635)


def heads(f):
    """places of the section headings (they are the paragraphs with a line under them)"""
    return [i for i, p in enumerate(f["paragraphs"]) if p["under"]]


def sizes(f, **new):
    std = {"name": 20, "contact": 9.5, "heading": 12, "job": 11, "company": 10, "body": 10.5}
    to = {std[k]: v for k, v in new.items()}
    for p in f["paragraphs"]:
        for r in p["runs"]:
            r["look"]["size"] = to.get(r["look"]["size"], r["look"]["size"])


def paper(f, w, h, top, side):
    f["paper"] = (cm(w), cm(h))
    f["margins"].update(top=cm(top), bottom=cm(top), left=cm(side), right=cm(side))
    for p in f["paragraphs"]:
        p["tabs"] = [(cm(w - 2 * side), k) for _, k in p["tabs"]]


def space(f, line, factor):
    for p in f["paragraphs"]:
        p.update(line=round(240 * line), before=round(p["before"] * factor), after=round(p["after"] * factor))


def font(f, name):
    for p in f["paragraphs"]:
        for r in p["runs"]:
            r["look"]["font"] = name


def colour(f, c):
    for i in heads(f):
        p = f["paragraphs"][i]
        p["under"]["color"] = c
        for r in p["runs"]:
            r["look"]["color"] = c


def text(p, t):
    p["text"] = p["runs"][0]["text"] = t


def small(f, titles):
    for i, t in zip(heads(f), titles):
        text(f["paragraphs"][i], t)


def blocks(f):
    """the paragraphs before the first heading, then one list for each section"""
    h = heads(f) + [len(f["paragraphs"])]
    return f["paragraphs"][:h[0]], [f["paragraphs"][a:b] for a, b in zip(h, h[1:])]


def rebuild(f, order):
    top, secs = blocks(f)
    f["paragraphs"] = top + [p for i in order for p in secs[i]]


def last_keeps(f):
    """a bullet at the end of the text has nothing to stay with"""
    f["paragraphs"][-1]["keep next"] = False


def looks(titles, contact, templates):
    """name: (what is saved in cfg("resume"), what that does to a file with the default look)"""
    S = [{"k": k, "l": l, "on": True} for k, l in (("summary", "Professional Summary"), ("skills", "Key Skills"), ("experience", "Professional Experience"),
                                                   ("projects", "Selected Projects"), ("education", "Education"), ("certifications", "Certifications"))]
    which = lambda rx: [i for i, t in enumerate(titles) if re.search(rx, t, re.I)]
    skills, exp, summ = which("skill"), which("experience"), which("summary")
    rest = [i for i in range(len(titles)) if i not in skills + exp + summ]
    off = copy.deepcopy(S); off[1]["on"] = False
    renamed = copy.deepcopy(S); renamed[2]["l"] = "Where I worked"
    moved = [S[0], S[2], S[1], *S[3:]]
    item = {i["field"]: i["value"].strip() for i in contact["items"] if i["value"].strip()}

    def tpl(v):
        def go(f):
            sizes(f, **v["size"]); font(f, v["font"]); paper(f, 21, 29.7, v["margin"]["top"], v["margin"]["side"])
            line, k = {"tight": (1, .75), "normal": (1.15, 1), "airy": (1.3, 1.4)}[v["space"]]; space(f, line, k)
            if v["name_align"] == "left":
                for p in f["paragraphs"][:2]:
                    p["place"] = "left"
            if not v["heading_caps"]:
                small(f, titles)
            colour(f, v["color"])
        return go
    out = {
        "font": ({"font": "Georgia"}, lambda f: font(f, "Georgia")),
        "sizes": ({"size": {"name": 24, "contact": 10, "heading": 13, "job": 12, "company": 9, "body": 11.5}}, lambda f: sizes(f, name=24, contact=10, heading=13, job=12, company=9, body=11.5)),
        "body size": ({"size": {"body": 9.5}}, lambda f: [r["look"].update(size=9.5) for p in f["paragraphs"][2:] for r in p["runs"] if r["look"]["size"] == 10.5]),
        "US Letter": ({"page": "Letter"}, lambda f: paper(f, 21.59, 27.94, 1.5, 1.7)),
        "margins": ({"margin": {"top": 2, "side": 2.3}}, lambda f: paper(f, 21, 29.7, 2, 2.3)),
        "tight": ({"space": "tight"}, lambda f: space(f, 1, .75)),
        "airy": ({"space": "airy"}, lambda f: space(f, 1.3, 1.4)),
        "name left": ({"name_align": "left"}, lambda f: [p.update(place="left") for p in f["paragraphs"][:2]]),
        "no capitals": ({"heading_caps": False}, lambda f: small(f, titles)),
        "no line": ({"heading_line": False}, lambda f: [f["paragraphs"][i].update(under=None) for i in heads(f)]),
        "colour": ({"color": "1F3864"}, lambda f: colour(f, "1F3864")),
        "contact": ({"contact": ["email", "city"], "contact_sep": "  ·  "}, lambda f: text(f["paragraphs"][1], "  ·  ".join(item[k] for k in ("email", "city") if k in item))),
    }
    if skills:
        out["section off"] = ({"sections": off}, lambda f: (rebuild(f, [i for i in range(len(titles)) if i not in skills]), last_keeps(f)))
    if len(exp) == 1:
        out["section renamed"] = ({"sections": renamed}, lambda f: text(f["paragraphs"][heads(f)[exp[0]]], "WHERE I WORKED"))
        if skills and summ and rest:
            out["sections moved"] = ({"sections": moved}, lambda f: (rebuild(f, summ + exp + skills + rest), last_keeps(f)))
    for t in templates:
        out["template " + t["id"]] = ({"template": t["id"], **t["v"]}, tpl(t["v"]))
    return out


# ---------------------------------------------------------------- the page --
BUILD = """async([md,kind,look])=>{await cfgReset("resume");if(look)await cfgSet("resume",look);const f=await buildDocx(md,kind),a=new Uint8Array(await f.arrayBuffer());let s="";for(let i=0;i<a.length;i+=8192)s+=String.fromCharCode(...a.subarray(i,i+8192));
  const d=WP.read(md,kind);return{b:btoa(s),type:f.type,pages:d.pages,texts:d.list.map(b=>Array.isArray(b.x)?b.x.join("\\n"):b.x)}}"""
JOB = """async([md,kind,row])=>{await cfgReset("resume");await cfgSet("profile",{relocate:true});const r={id:"parity",company:"Parity Test Ltd",...row},l=FMT.look(r),f=await buildDocx(md,kind,r),a=new Uint8Array(await f.arrayBuffer());let s="";for(let i=0;i<a.length;i+=8192)s+=String.fromCharCode(...a.subarray(i,i+8192));
  await cfgSet("profile",{relocate:null});return{b:btoa(s),says:[l.page,l.relocate]}}"""
# the tools read the posting (text), the page the fields that the tools wrote from it (way, remote_in)
JOBS = {"US": {"role": "Sales Rep", "location": "Austin, TX"}, "Canada": {"role": "Sales Rep", "location": "Toronto, Canada"}, "Germany": {"role": "Sales Rep", "location": "Berlin, Germany"},
        "home": {"role": "Sales Rep", "location": "Cork, Ireland"}, "remote US": {"role": "Sales Rep", "location": "Remote (United States)"}, "remote": {"role": "Sales Rep", "location": "Remote"},
        "hybrid US": {"role": "Sales Rep", "location": "New York, NY", "way": "hybrid"}, "remote North America": {"role": "Sales Rep", "location": "Remote", "way": "remote", "remote_in": "US or Canada", "text": "This role is fully remote. You must be based in the United States or Canada."}, "nothing said": {"role": "Sales Rep", "location": ""}}
NAMES = """([list,want])=>{const keep=resumes;resumes=list;try{return want.map(id=>FMT.resumeFile(list.find(r=>r.id===id)))}finally{resumes=keep}}"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("md", nargs="*")
    ap.add_argument("--word", action="store_true")
    ap.add_argument("--tools", default=os.path.join(ROOT, "tools"))
    ap.add_argument("--keep", default="")
    ap.add_argument("--no-build", action="store_true")
    a = ap.parse_args()
    sys.path.insert(0, HERE)
    from harness import session
    have = lambda n: os.path.exists(text_of(n))
    read = lambda n: open(text_of(n), encoding="utf-8").read()
    letters = [n for n in (a.md or LETTERS) if have(n) and re.search("letter", n, re.I)]
    resumes = [n for n in (a.md or RESUMES) if have(n) and n not in letters]
    if not a.md and len(resumes) < len(RESUMES):  # another person's folder: the newest texts with sections
        new = sorted(glob.glob(os.path.join(ROOT, "resumes_md", "*.md")), key=os.path.getmtime, reverse=True)
        resumes += [n for n in (os.path.basename(p)[:-3] for p in new) if n not in resumes and not re.search("letter", n, re.I) and re.search("^## ", read(n), re.M)][:len(RESUMES) - len(resumes)]
    gone = [n for n in a.md if not have(n)]
    if gone or not resumes:
        sys.exit("not in resumes_md: " + ", ".join(gone) if gone else "no resume texts found")
    out = os.path.abspath(a.keep) if a.keep else tempfile.mkdtemp(prefix="aj_parity_")
    os.makedirs(out, exist_ok=True)
    bad, count = [], 0

    def check(name, problems, note=""):
        nonlocal count
        count += 1
        print(("ok    " if not problems else "WRONG ") + name + (f"  ({note})" if note else ""))
        for x in problems[:12]:
            print("        " + x)
        if problems:
            bad.append(name)

    with open(os.path.join(ROOT, "config", "applyjet.json"), encoding="utf-8") as f:
        std = json.load(f)["resume"]
    prof = json.load(open(os.path.join(os.environ.get("APPLYJET_PROFILE") or os.path.join(ROOT, "profile"), "candidate.json"), encoding="utf-8")) \
        if os.path.exists(os.path.join(os.environ.get("APPLYJET_PROFILE") or os.path.join(ROOT, "profile"), "candidate.json")) else {}
    first = resumes[0]
    titles = []
    for t in re.findall(r"^## (.+)$", read(first), re.M):
        if re.match(r"key optimi[sz]ations?\b", t, re.I):
            break
        titles.append(t.strip())
    with session(w=1280, rebuild=not a.no_build) as t:
        start = t.errors()
        lib = t.js("[...document.scripts].filter(s=>/docx/i.test(s.src)).length")
        check("the page starts without the Word library", [f"{lib} script"] if lib else [])
        today = t.js("T")
        LOOKS = looks(titles, {"items": t.js("pf().contact")}, t.js("FMT.TEMPLATES"))
        page = {}

        def make(name, md, kind, look):
            r = t.js(BUILD, [read(md), kind, look])
            p = os.path.join(out, f"page--{name}--{md}.docx".replace(" ", "-"))
            with open(p, "wb") as f:
                f.write(base64.b64decode(r["b"]))
            page[name, md] = {"path": p, "facts": facts(p), "pages": r["pages"], "texts": r["texts"]}
            if r["type"] != "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
                check("type of the file", [r["type"]])
        for md in resumes:
            make("default", md, "resume", None)
        for md in letters:
            make("default", md, "letter", None)
        for name, (look, _) in LOOKS.items():
            make(name, first, "resume", look)
            if letters:
                make(name, letters[-1], "letter", look)
        by_job = {}
        me = t.js("()=>{const S=World.plan();return{home:World.home(),places:S.places||[],way:S.way||'any',remote_from:S.remote_from||[],relocate:true}}")
        for name, row in JOBS.items():
            for md in [first] + letters[-1:]:
                x = t.js(JOB, [read(md), "letter" if md in letters else "resume", row])
                p = os.path.join(out, f"page--job-{name}--{md}.docx".replace(" ", "-"))
                with open(p, "wb") as f:
                    f.write(base64.b64decode(x["b"]))
                by_job[name, md] = [facts(p), x["says"]]
        visa = "Nora\n## Professional Summary\nSales rep in Dublin. I hold a valid H-1B visa. Seven years in sales.\n- Right to work in Ireland\n- Cold calls\n## Key Optimizations Summary\nNOT FOR PRINT"
        said = t.js("md=>FMT.blocks(md).map(b=>b.x)", visa)
        codes = t.js("l=>l.map(coCode)", COMPANIES)
        rows = [{"id": "a", "company": "MintHaven", "role": "Account Executive", "created": "2026-01-01"}, {"id": "b", "company": "MintHaven", "role": "Sales Development Representative", "created": "2026-01-02"},
                {"id": "c", "company": "Mill Hall", "role": "Sales Manager", "created": "2026-01-03"}, {"id": "d", "company": "MintHaven", "role": "SDR, Mid Market", "created": "2026-01-04"},
                {"id": "e", "company": "Zürich Énergie & Söhne", "role": "Vertrieb/Außendienst", "created": "2026-01-05"}, {"id": "f", "company": "Workhuman", "role": "BDR", "created": "2026-01-06"}]
        named = t.js(NAMES, [rows, [r["id"] for r in rows]])
        patterns = [[p, "OF", "Olive Farm", "Sales Rep (Dublin)"] for p in ("{name}-{code}", "{name}-{company}-{role}", "Resume {role} {date}", "{company}_{name}", "{name}", "", "a/b:{code}*{name}", "{name}-{nothing}-{code}")]
        t.js("()=>cfgReset('resume')")
        mine = []
        for p, code, company, role in patterns:
            mine.append(t.js("async([p,c,r])=>{const keep=resumes;resumes=[];try{await cfgSet('resume',{file_name:p});return FMT.resumeFile({company:c,role:r})}finally{resumes=keep;await cfgReset('resume')}}", [p, company, role]))
        check("no errors in the page", start + t.errors())

    tools = run_tools({"out": os.path.join(out, "tools"), "tools": os.path.abspath(a.tools), "root": ROOT, "mds": resumes + letters, "letters": letters, "companies": COMPANIES, "today": today,
                       "looks": {"default": None, **{k: v[0] for k, v in LOOKS.items()}}, "names": patterns, "jobs": JOBS, "me": me})
    print("\nThe same file from the page and from the tools")
    for md in resumes + letters:
        A, B, skip, note = page["default", md]["facts"], facts(tools["files"]["default|" + md]), [], ""
        if md in letters:  # the letter tool leaves these to python-docx; the page follows the settings
            skip = [k for k in ("paper", "mode", "view") if A[k] != B[k]]
            note = "the tool's letter has another " + ", ".join(skip) if skip else ""
        words = f"{len(A['paragraphs'])} paragraphs"
        check(f"{md}", diff(A, B, skip=skip), words + (", " + note if note else ""))
    A = page["default", first]["facts"]
    want = {"paper A4": A["paper"] == (cm(21), cm(29.7)), "print view": A["view"] == "print", "Word 2013 or newer": A["mode"] == "15", "author = the person": A["author"][0] == A["author"][1] and A["author"][0].lower() == A["paragraphs"][0]["text"].lower(),
            "title": A["title"] == "Resume - " + A["author"][0], "no traces of a program": not A["traces"] and not A["notes"] and A["program"] == "Microsoft Office Word"}
    check("paper, view, author and title", [k for k, v in want.items() if not v])
    check("nothing about a visa, nothing after Key Optimizations", [x for x in said if re.search("visa|stamp|right to work|optimi|not for", x, re.I)] + ([] if "Cold calls" in said and "Sales rep in Dublin. Seven years in sales." in said else ["too much is gone: " + str(said)]))

    print("\nThe paper by the country of the job, and Open to relocation")
    want = {"US": ["Letter", True], "Canada": ["Letter", True], "Germany": ["A4", True], "home": ["A4", False], "remote US": ["Letter", False], "remote": ["A4", False], "hybrid US": ["Letter", True], "remote North America": ["Letter", False], "nothing said": ["A4", False]}
    for name in JOBS:
        for md in [first] + letters[-1:]:
            X, says = by_job[name, md]
            check(f"{name}, {md}", ([f"the page says {says}, the tools {tools['jobs'][name]}, expected {want[name]}"] if not says == tools["jobs"][name] == want[name] else [])
                  + ([] if (md not in letters and X["paragraphs"][1]["text"].endswith("Open to relocation")) == (says[1] and md not in letters) else ["the contact line: " + X["paragraphs"][1]["text"]])
                  + diff(X, facts(tools["files"][f"job {name}|{md}"]), skip=("mode", "view") if md in letters else ()), ", ".join([says[0]] + ["relocation"] * says[1]))

    print("\nEvery option changes the file in its own way and nothing else")
    for name, (look, does) in LOOKS.items():
        f = copy.deepcopy(A)
        does(f)
        check(name, diff(page[name, first]["facts"], f) + ([] if name == "template classic" or f != A else ["changes nothing"]))
    if tools["settings"]:
        print("\nThe tools with the same options")
        for name in LOOKS:
            for md in [first] + letters[-1:]:
                X, Y = page[name, md]["facts"], facts(tools["files"][f"{name}|{md}"])
                check(f"{name}, {md}", diff(X, Y, skip=("mode", "view") if md in letters else ()))
    else:
        print("\n(The tools don't read the settings yet, so the options are not compared with them.)")

    print("\nCompany codes and file names")
    check(f"{len(COMPANIES)} company codes", [f"{c!r}: {x} instead of {y}" for c, x, y in zip(COMPANIES, codes, tools["codes"]) if x != y])
    who = std["file_name"].replace("{name}", prof.get("file_prefix") or "").replace("-{code}", "") if prof else ""
    exp = ["MH", "MH-SDR", "MHA", "MH-SDR-2", tools["codes"][COMPANIES.index(rows[4]["company"])], "WOR"]
    got = [n[len(who) + 1:-5] for n in named] if who else named
    check("the same code twice: a letter more, or a tag for the job", [f"{r['company']}, {r['role']}: {g} instead of {e}" for r, g, e in zip(rows, got, exp) if g != e] if who else [], ", ".join(got))
    odd = [n for n in named + mine if not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*\.docx", n)]
    check("only letters, digits and hyphens", odd)
    if tools["settings"]:
        check("own file name patterns", [f"{p[0]!r}: {x} instead of {y}" for p, x, y in zip(patterns, mine, tools["names"]) if x != y], ", ".join(mine[:3]))

    if a.word:
        print("\nPages in Word and in the preview")
        import win32com.client
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible, word.DisplayAlerts = False, 0
        try:
            for (name, md), x in page.items():
                doc = word.Documents.Open(x["path"], ReadOnly=True, AddToRecentFiles=False)
                try:
                    pages = [p.Range.Information(3) for p in doc.Paragraphs]
                    mode = doc.CompatibilityMode
                finally:
                    doc.Close(False)
                here = [n + 1 for n, l in enumerate(x["pages"]) for _ in l]
                wrong = next((i for i, (p, q) in enumerate(zip(pages, here)) if p != q), None)
                check(f"{name}, {md}", ([f"{max(here)} pages, Word has {max(pages)}"] if max(here) != max(pages) else [])
                      + ([f"{x['texts'][wrong][:50]!r} is on page {here[wrong]}, in Word on page {pages[wrong]}"] if wrong is not None else []) + ([] if mode == 15 else [f"compatibility mode {mode}"]), f"{max(pages)} page{'' if max(pages) == 1 else 's'}")
        finally:
            word.Quit()
    if not a.keep:
        shutil.rmtree(out, ignore_errors=True)
    print(f"\n{count - len(bad)} of {count} right" + (": all the same" if not bad else ", wrong: " + ", ".join(bad)))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    for s in (sys.stdout, sys.stdin):
        if isinstance(s, io.TextIOWrapper):
            s.reconfigure(encoding="utf-8")
    if "--tool-side" in sys.argv:
        tool_side(json.load(sys.stdin))
    else:
        main()

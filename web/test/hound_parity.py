"""The ATS score in the page must be the score of tools/ats_hound.py.

  python web/test/hound_parity.py          compare: fails when one pair differs by more than 1 point
  python web/test/hound_parity.py --sync   copy data/ats_hound_dict.json into the page (after the word list changed), then compare
  python web/test/hound_parity.py --node   without a browser: node runs hound() from web/src/js/30_resume_const.js

It scores real resumes against real job ads twice, once with the tool and once with hound() in the open page:
  - every resume in resumes_md with the job ad of the same name in jobs/, else with one of the made-up job ads
  - the papers of the made-up people (profile.example, clients/demo-nora), each with every made-up job ad
  - short texts that name a degree or a title, and texts that only look like it (tools/ats_hound_test.py)
It also checks that the word list, the title list and the number of words a job ad needs are the same on both sides.
"""
import glob, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "tools")]
import ats_hound as A
import ats_hound_test as cases

SRC = os.path.join(ROOT, "web", "src", "js", "30_resume_const.js")
DICT = os.path.join(ROOT, "data", "ats_hound_dict.json")
ALLOWED = 1
NEEDED = 12  # pairs


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def lists():
    d = json.loads(read(DICT))
    return {k: d[k] for k in ("tech", "abilities", "stopwords", "titles")}


def sync():
    """write the word list into the page's source"""
    line = "const HOUND=" + json.dumps(lists(), ensure_ascii=False, separators=(",", ":")) + ";"
    old = read(SRC)
    new, n = re.subn(r"^const HOUND=\{.*\};$", lambda m: line, old, flags=re.M)
    if n != 1:
        sys.exit("hound_parity.py: the line 'const HOUND={...};' was not found in " + SRC)
    if new != old:
        with open(SRC, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
    print("word list " + ("copied into the page" if new != old else "was already the same"))


def printed(md):
    """what the tool reads from a .md file"""
    return md.split("## Key Optimizations Summary")[0]


def pairs():
    out = []
    resumes = [p for p in sorted(glob.glob(os.path.join(ROOT, "resumes_md", "*.md"))) if "letter" not in os.path.basename(p).lower()]
    ads = {}
    for p in glob.glob(os.path.join(ROOT, "jobs", "jd_*.txt")):
        ads[os.path.basename(p)[3:-4].split("_")[0].lower()] = read(p)
    fixed = [(os.path.basename(p)[3:-4], read(p)) for p in sorted(glob.glob(os.path.join(ROOT, "profile.example", "papers", "jd_*.txt")) + glob.glob(os.path.join(ROOT, "clients", "demo-nora", "jobs", "jd_*.txt")))]
    for p in sorted(glob.glob(os.path.join(ROOT, "profile.example", "papers", "*.md")) + glob.glob(os.path.join(ROOT, "clients", "demo-nora", "resumes_md", "*.md"))):
        out += [(os.path.basename(p)[:-3] + " + " + name, printed(read(p)), ad) for name, ad in fixed]
    for i, p in enumerate(resumes):
        name, cv = os.path.basename(p)[:-3], printed(read(p))
        own = ads.get(name.split("_")[0].lower())
        if own:
            out.append((name + " + its own job ad", cv, own))
        elif fixed:
            ad = fixed[i % len(fixed)]
            out.append((name + " + " + ad[0], cv, ad[1]))
    for t in cases.split(cases.DEGREES) + cases.split(cases.NO_DEGREE) + list(cases.TITLES):
        out += [("resume: " + t, t, cases.ASKS), ("posting: " + t, "van driver, driver licence, chef", t)]
    return out


ROW = "(l)=>l.map(x=>{const s=hound(x[1],x[2]);return[s.overall,...s.tech,...s.ab,...s.other,s.title,s.titleHit,s.degree]})"


def in_node(todo):
    """(word list, titles, rows): the scorer cut out of the page's source, run by node"""
    src = read(SRC)
    code = src[src.index("const HOUND={"):src.index("/* a job ad with fewer words")]
    code += f"\nprocess.stdout.write(JSON.stringify([HOUND,HOUND_TITLES,({ROW})({json.dumps(todo)})]))"
    try:
        r = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8")
    except FileNotFoundError:
        sys.exit("hound_parity.py: --node needs Node.js, and there is no program `node`")
    if r.returncode:
        sys.exit("hound_parity.py: node stopped:\n" + r.stderr[-1500:])
    return json.loads(r.stdout)


def in_page(todo):
    """the same from the built page in a browser, and the errors of the page"""
    from harness import session
    with session(w=1280, q="empty") as t:
        return t.js("HOUND"), t.js("HOUND_TITLES"), t.js(ROW, todo), t.errors()


def main():
    if "--sync" in sys.argv:
        sync()
    todo = pairs()
    if len(todo) < NEEDED:
        sys.exit(f"hound_parity.py: only {len(todo)} pairs found, {NEEDED} are needed")
    tool = [A.score(cv, ad) for _, cv, ad in todo]
    words, titles, page, *errors = in_node(todo) if "--node" in sys.argv else in_page(todo)
    errors = errors[0] if errors else []
    bad = []
    for k, v in lists().items():
        if words.get(k) != v:
            bad.append(f"the word list '{k}' in the page is not the one in data/ats_hound_dict.json: run with --sync")
    tool_titles = A.TITLE_PRIORITY
    if [x.lower() for x in tool_titles] != [x.lower() for x in titles]:
        bad.append("the title list in the page is not the one in tools/ats_hound.py")
    worst, off = 0, 0
    for (name, _, _), a, b in zip(todo, tool, page):
        d = abs(a["overall"] - b[0])
        worst = max(worst, d)
        off += d > 0
        if d > ALLOWED:
            bad.append(f"{name}: tool {a['overall']}, page {b[0]}")
        if [a["title"]["detected"] or "", a["title"]["in_cv"], a["degree"]["ok"]] != b[7:]:
            bad.append(f"{name}: title and degree differ: tool {a['title']}, {a['degree']['ok']}, page {b[7:]}")
    parts = sum([a["technical"]["got"], a["technical"]["total"], a["abilities"]["got"], a["abilities"]["total"]] != b[1:5] for a, b in zip(tool, page))
    print(f"{len(todo)} pairs, scores {min(a['overall'] for a in tool)} to {max(a['overall'] for a in tool)}: "
          f"{len(todo) - off} exactly the same, largest difference {worst}, word counts differ in {parts}")
    for x in bad + ["page error: " + str(e) for e in errors]:
        print("FAIL", x)
    print("RESULT:", "FAIL" if bad or errors else "OK")
    sys.exit(1 if bad or errors else 0)


if __name__ == "__main__":
    main()

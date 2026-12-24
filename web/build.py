#!/usr/bin/env python3
"""build.py: put the ApplyJet dashboard together (one HTML file) from web/src.

  python web/build.py                    writes web/dashboard.html (the page that gets published)
  python web/build.py --out page.html    another place
  python web/build.py --test             also writes web/dist/test.html: the page of the made-up person in profile.example
                                         with a fake database (web/test/stub.js), for web/test/harness.py and to look around

How the page is made: head.html, every css/*.css in name order, every html/*.html in name order, the defaults
(profile, prompts, agents, skills, settings, CRM presets) as one JSON block, then every js/*.js in name order,
each in its own <script> so one broken file cannot stop the others.
The defaults come from this repo (profile/, prompts/, .claude/, config/ with the list of places), so the dashboard and the command line
always start from the same text. Standard library only.
"""
import argparse, glob, importlib.util, json, os, re, sys

WEB = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(WEB)
SRC = os.path.join(WEB, "src")


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read().replace("\r\n", "\n")


def load(name):
    spec = importlib.util.spec_from_file_location("applyjet_" + name, os.path.join(ROOT, "tools", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def section(text, start, end):
    i = text.find(start)
    if i < 0:
        return ""
    j = text.find(end, i + len(start))
    return text[i:j if j > 0 else None].strip()


def prompts():
    """prompts/<id>.md = '# Prompt: name', a short note, '---', the prompt. resume_prompt.md has its own header."""
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "prompts", "*.md"))):
        pid = os.path.splitext(os.path.basename(path))[0]
        text = read(path).strip()
        m = re.match(r"# (?:Prompt: )?(.+?)\n(.*?)\n---\n(.*)\Z", text, re.S)
        if pid != "resume_prompt" and m:
            name, note, body = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
        else:
            name, note, body = pid.replace("_", " ").capitalize(), "", text
        out.append({"id": "resume" if pid == "resume_prompt" else pid, "name": name[:1].upper() + name[1:], "note": note,
                    "text": body, "file": "prompts/" + pid + ".md"})
    return out


def front(path):
    text = read(path)
    m = re.match(r"---\n(.*?)\n---\n(.*)\Z", text, re.S)
    head = {}
    if m:
        for line in m.group(1).split("\n"):
            k, _, v = line.partition(":")
            if v:
                head[k.strip()] = v.strip().strip('"')
    return head, (m.group(2) if m else text).strip()


def agents():
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, ".claude", "agents", "*.md"))):
        head, body = front(path)
        aid = os.path.splitext(os.path.basename(path))[0]
        out.append({"id": aid, "note": head.get("description", ""), "text": body, "file": ".claude/agents/" + aid + ".md"})
    return out


def skills():
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, ".claude", "skills", "*", "SKILL.md"))):
        head, body = front(path)
        sid = os.path.basename(os.path.dirname(path))
        out.append({"id": sid, "note": head.get("description", ""), "text": body, "file": ".claude/skills/" + sid + "/SKILL.md"})
    return out


def plan(prof, world):
    """What the page knows of the owner before the database answers: the home, the schedule of the profile with places and way, and what the
    profile says about languages and pay. Never a client's: the page uses it only while no client is open."""
    c, home = prof.load(), world._home(prof.load(), {}, {})
    sched = {k: v for k, v in world.settle(c.get("schedule") or {}, home).items() if not k.startswith("_") and k != "updated"}
    speaks, wage = (c.get("languages") or {}).get("fluent") or [], c.get("min_salary") or {}
    pay = {"amount": wage["amount"], "currency": wage.get("currency") or "EUR", "period": wage.get("period") or "year"} if wage.get("amount") else None
    out = {"home": home, "usual": {"languages": [x for x in map(world.language, speaks) if x], "min_pay": pay}}
    return {**out, "schedule": sched} if sched else out


def defaults():
    prof, world = load("profile"), load("world")
    doc = prof.dashboard_doc()
    pc = read(prof.path("projects_certs.md")) if os.path.exists(prof.path("projects_certs.md")) else ""
    cfg = json.loads(read(os.path.join(ROOT, "config", "applyjet.json")))
    cfg.pop("_about", None)
    contact = [{"field": i.get("field", ""), "value": i.get("value", "")} for i in prof.load().get("contact") or [] if isinstance(i, dict)]
    cfg["profile"] = {**cfg.get("profile", {}), "name": prof.display_name(), "prefix": prof.file_prefix(), "contact": contact,
                      "years": doc["candidate"].get("years", ""), "blurb": doc["candidate"].get("blurb", ""),
                      "rights": prof.load().get("rights") or [], "relocate": prof.load().get("relocate") is True,
                      "facts": doc["facts"], "rules": doc["rules"]}
    crm = os.path.join(ROOT, "config", "crm_presets.json")
    return {"config": cfg, "places": world.LIST, **plan(prof, world), "prompts": prompts(), "agents": agents(), "skills": skills(),
            "projects_text": section(pc, "## Pool rules for resumes", "## Project match terms"),
            "certs_text": section(pc, "### Resume-ready certification lines", "### Names in the old"),
            "crms": json.loads(read(crm)).get("presets", []) if os.path.exists(crm) else []}


def files(kind):
    return sorted(glob.glob(os.path.join(SRC, kind, "*." + kind)))


def check_names():
    """every js file shares one global space: the same name in two files would break the page"""
    seen, bad = {}, []
    for p in files("js"):
        f, inside = os.path.basename(p), False
        for line in read(p).split("\n"):
            if re.match(r"(?:const \w+=)?\((?:async )?\(\)=>\{\s*$|\(function\(\)\{\s*$", line):
                m = re.match(r"const (\w+)=", line)
                inside = True
                names = [m.group(1)] if m else []
            elif re.match(r"\}\)\(\)", line):
                inside, names = False, []
            elif inside:
                continue
            else:
                m = re.match(r"(?:async )?(?:const|let|var|function|class)\s+([A-Za-z_$][\w$]*)", line)
                names = [m.group(1)] if m else []
            for n in names:
                if seen.setdefault(n, f) != f:
                    bad.append(f"{n}: {seen[n]} and {f}")
    if bad:
        sys.exit("The same name is used in two files:\n  " + "\n  ".join(bad))


def check_ids():
    """the same id in two files: the code would find the wrong element on the page"""
    seen, bad = {}, []
    for p in files("html") + files("js"):
        f = os.path.basename(p)
        for n in sorted(set(re.findall(r"(?<![\w-])id=\\?[\"']([A-Za-z][\w-]*)\\?[\"']", read(p)))):
            if seen.setdefault(n, f) != f:
                bad.append(f"{n}: {seen[n]} and {f}")
    if bad:
        sys.exit("The same element id is used in two files:\n  " + "\n  ".join(bad))


def page():
    check_names()
    check_ids()
    css = "".join(read(p).rstrip("\n") + "\n" for p in files("css"))
    html = "".join(read(p).rstrip("\n") + "\n" for p in files("html"))
    data = json.dumps(defaults(), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    js = "".join("<script>\n" + read(p).rstrip("\n") + "\n</script>\n" for p in files("js"))
    for p in files("js"):
        if re.search(r"</script", read(p), re.I):
            sys.exit(f"{os.path.basename(p)}: write <\\/script> inside a string, a plain closing tag ends the script")
    return (read(os.path.join(SRC, "head.html")).rstrip("\n") + "\n<style>\n" + css + "</style>\n" + html
            + '<script type="application/json" id="aj-defaults">' + data + "</script>\n" + js + "</body></html>\n")


def main():
    ap = argparse.ArgumentParser(description="Build the ApplyJet dashboard page from web/src.")
    ap.add_argument("--out", default=os.path.join(WEB, "dashboard.html"))
    ap.add_argument("--test", action="store_true", help="also write web/dist/test.html with the fake database")
    a = ap.parse_args()
    example, prof = os.path.join(ROOT, "profile.example"), load("profile")
    if not os.path.exists(prof.path("candidate.json")):
        if not a.test:
            sys.exit("There is no profile yet, so there is no page to make. First: bash setup.sh, then fill in profile/. To look around: python web/build.py --test")
        os.environ["APPLYJET_PROFILE"] = example
    s = page()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="") as f:
        f.write(s)
    msg = f"{os.path.relpath(a.out, ROOT)}  {len(s.encode('utf-8')) // 1024} KB"
    if a.test:
        dist = os.path.join(WEB, "dist")
        os.makedirs(dist, exist_ok=True)
        stub = read(os.path.join(WEB, "test", "stub.js"))
        if not os.environ.get("APPLYJET_PROFILE"):
            os.environ["APPLYJET_PROFILE"] = example
            s = page()
        i = s.index("<body>") + len("<body>")
        with open(os.path.join(dist, "test.html"), "w", encoding="utf-8", newline="") as f:
            f.write(s[:i] + "<script>\n" + stub + "\n</script>" + s[i:])
        msg += "  +  web/dist/test.html"
    print(msg)


if __name__ == "__main__":
    main()

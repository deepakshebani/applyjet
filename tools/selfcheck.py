"""Self-check, snapshot and restore. The Brain agent runs this around every fix.

  python tools/selfcheck.py check              -> runs all checks, prints PASS/FAIL per check, exit 0 only if all pass
  python tools/selfcheck.py snapshot <label>   -> copies the code files into a folder <time>-<label> (BACKUPS below), prints the folder
  python tools/selfcheck.py restore <folder>   -> copies that snapshot back (undo a fix)
  python tools/selfcheck.py list               -> lists snapshots, newest first

With --client <id> the scored resume and the log are that client's (tools/ws.py). Checks: every tools/*.py compiles; ATS Hound scores a real resume;
agent_log reads the log.
"""
import datetime as dt, glob, json, os, py_compile, re, shutil, subprocess, sys, tempfile

import ws
ws.use(ws.client())  # the tools it starts check the same client

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKUPS = os.path.join(ROOT, "tmp", "backups")
CODE = ["tools", ".claude/agents", "prompts", "docs"]


def run(cmd):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode == 0, (p.stdout + p.stderr).strip()[-600:]


def checks():
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, "tools", "*.py"))):
        try:
            py_compile.compile(f, doraise=True, cfile=os.path.join(tempfile.gettempdir(), "applyjet_selfcheck.pyc")); ok, msg = True, ""
        except py_compile.PyCompileError as e:
            ok, msg = False, str(e)[-400:]
        out.append((f"python compiles: tools/{os.path.basename(f)}", ok, msg))
    md = sorted(glob.glob(os.path.join(ws.path("resumes_md"), "*.md")))
    jd = sorted(glob.glob(os.path.join(ws.path("jobs"), "jd_*.txt")))
    pair = next(((m, j) for j in jd for m in md if os.path.basename(m)[:-3] == os.path.basename(j)[3:-4]), None)
    if pair:
        ok, msg = run([sys.executable, "tools/ats_hound.py", pair[0], pair[1]])
        out.append(("ATS Hound scores a real resume", ok, "" if ok else msg))
    # A regex \b written through a non-raw Python string becomes a backspace character and silently breaks matching
    bad = [f for pat in ("tools/*.py", "*/*.html", "*/*.mjs", ".claude/agents/*.md") for f in glob.glob(os.path.join(ROOT, pat))
           if "\x08" in open(f, encoding="utf-8", errors="ignore").read()]
    out.append(("no stray backspace characters in code", not bad, "Found in: " + ", ".join(os.path.relpath(f, ROOT) for f in bad)))
    out.append(("agent_log reads the log", *run([sys.executable, "tools/agent_log.py", "show"])))
    return [(n, ok, "" if ok else m) for n, ok, m in out]


def snapshot(label):
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(BACKUPS, f"{stamp}-{re.sub(r'[^A-Za-z0-9_-]+', '-', label)[:40]}")
    for item in CODE:
        src = os.path.join(ROOT, item)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(dest, item), ignore=shutil.ignore_patterns("__pycache__"))
        elif os.path.exists(src):
            os.makedirs(os.path.dirname(os.path.join(dest, item)), exist_ok=True); shutil.copy2(src, os.path.join(dest, item))
    return dest


def restore(folder):
    folder = folder if os.path.isabs(folder) else os.path.join(BACKUPS, os.path.basename(folder))
    if not os.path.isdir(folder):
        raise SystemExit(f"No snapshot at {folder}")
    for item in CODE:
        src = os.path.join(folder, item)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(ROOT, item), dirs_exist_ok=True)
        elif os.path.exists(src):
            shutil.copy2(src, os.path.join(ROOT, item))
    return folder


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = ws.args() or ["check"]
    cmd = args[0]
    if cmd == "check":
        res = checks(); bad = [r for r in res if not r[1]]
        for n, ok, m in res:
            if not ok or "--all" in args:
                print(f"{'PASS' if ok else 'FAIL'}  {n}" + (f"\n      {m}" if m else ""))
        print(f"\n{len(res) - len(bad)}/{len(res)} checks passed" + ("" if bad else ": ALL PASS"))
        sys.exit(1 if bad else 0)
    elif cmd == "snapshot":
        print(snapshot(args[1] if len(args) > 1 else "fix"))
    elif cmd == "restore":
        print("Restored", restore(args[1]))
    elif cmd == "list":
        for d in sorted(os.listdir(BACKUPS) if os.path.isdir(BACKUPS) else [], reverse=True):
            print(d)
    else:
        raise SystemExit(__doc__)

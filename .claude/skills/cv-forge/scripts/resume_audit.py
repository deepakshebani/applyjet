"""resume_audit.py (CV Forge copy): a thin wrapper around the one real audit, tools/resume_audit.py.

There is only one audit. This file finds tools/resume_audit.py in the ApplyJet repo and re-exports it, so
resume_coach.py and anyone who runs this path get the same rules, flags and scores as `applyjet gates`.

  python .claude/skills/cv-forge/scripts/resume_audit.py resume.(md|txt|docx) --jd jd.txt [--title "Exact JD title"] [--json]

Search order for the repo: the APPLYJET_ROOT environment variable, then the folders above this file, then the
folders above the current working directory.
"""
import importlib.util
import os
import sys


def _find_real():
    starts = [os.environ.get("APPLYJET_ROOT") or "", os.path.dirname(os.path.abspath(__file__)), os.getcwd()]
    for start in starts:
        d = os.path.abspath(start) if start else ""
        while d:
            cand = os.path.join(d, "tools", "resume_audit.py")
            if os.path.isfile(cand) and os.path.abspath(cand) != os.path.abspath(__file__):
                return cand
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    sys.exit("resume_audit: tools/resume_audit.py not found. Run from inside the ApplyJet repo or set APPLYJET_ROOT.")


_path = _find_real()
_spec = importlib.util.spec_from_file_location("applyjet_resume_audit", _path)
_mod = importlib.util.module_from_spec(_spec)
sys.modules["applyjet_resume_audit"] = _mod
_spec.loader.exec_module(_mod)

for _k in dir(_mod):
    if not _k.startswith("__"):
        globals()[_k] = getattr(_mod, _k)

if __name__ == "__main__":
    sys.exit(_mod.main())

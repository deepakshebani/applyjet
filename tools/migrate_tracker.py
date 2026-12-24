"""One-time clean-up of legacy tracker rows (written before the ApplyJet state machine, 20 Dec 2026).

  python tools/migrate_tracker.py            # dry run: print what would change
  python tools/migrate_tracker.py --apply    # write data/applications.json (a .bak copy is kept next to it)

Old rows that reached `tailored` by hand often have no eval_score, no resume_md and a `resume` value that is not a
usable path ("resumes/X.docx (V8)", a GitHub blob URL, a bare file name, or a .md path). `applyjet next` would then send
them back to evaluate / write / build and overwrite finished work. This script, for every row that is not finished:

  1. resume: strips a trailing "(V8)"-style note, turns a GitHub blob URL into the repo path, finds a bare file name under
     resumes/, and moves a .md value into resume_md. Unknown files are left as they are and reported.
  2. eval_score: from "eval 4.5" in the notes; else fit / 20 (the documented fit = score x 20) with a note saying so,
     but only when that reaches the 4.0 gate. A lower legacy fit is left unset, so `next` re-runs job-eval instead of
     skipping a job on an old guess.
  3. resume_md and jd_file: from the table below (rows built under the final prompt) when the file exists in the repo.

  4. priority: "medium" becomes "med" on any row.
  5. resume with no resume_md: an open row whose only resume is a pre-v8 file (no source .md under the final prompt,
     for example an old file that still shows a retired employer name) gets `resume` cleared. The old value is kept in
     the notes as history. `next` then goes straight to `write` for a fresh resume instead of gating an old file.
  6. resume_md that is not a `*_v8.md` file (written before the final prompt) is cleared the same way, with a note, so
     `next` asks for a fresh v8 resume instead of rebuilding history.

It never changes status, never invents gate results and never touches applied or closed rows. Safe to run twice.
"""
import argparse, json, os, re, shutil, sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import tracker  # noqa: E402

# Rows whose .docx was built under the final prompt: tracker id -> (resume_md, jd_file).
KNOWN = {}
DONE = tracker.TERMINAL | {"applied", "interview", "offer"}


def exists(rel):
    return bool(rel) and os.path.exists(os.path.join(ROOT, rel))


def clean_resume(val):
    """Return (resume, resume_md_from_value, problem)."""
    v = (val or "").strip()
    if not v:
        return "", "", ""
    v = re.sub(r"\s*\((?:v\d+|final|new|old)[^)]*\)\s*$", "", v, flags=re.I).strip()
    m = re.match(r"https?://github\.com/[^/]+/[^/]+/(?:blob|raw)/[^/]+/(.+)$", v)
    if m:
        v = m.group(1)
    v = v.replace("\\", "/")
    if v.lower().endswith(".md"):
        md = v if "/" in v else "resumes_md/" + v
        return "", md if exists(md) else "", "" if exists(md) else f"md not found: {md}"
    if "/" not in v and exists("resumes/" + v):
        v = "resumes/" + v
    return v, "", "" if exists(v) else f"file not in repo: {v}"


def migrate(d):
    changes = []
    for k, x in d.items():
        if x.get("priority") == "medium":  # docs/data_model.md: high, med, low (any status)
            before = dict(x)
            x["priority"] = "med"
            changes.append((k, {"priority": ("medium", "med")}, ""))
        if x.get("status") in DONE:
            continue
        before = dict(x)
        notes = x.get("notes") or ""
        res, md_from_val, prob = clean_resume(x.get("resume"))
        if (x.get("resume") or "") != res and (res or md_from_val):
            if res:
                x["resume"] = res
            else:
                x.pop("resume", None)
        if md_from_val and not x.get("resume_md"):
            x["resume_md"] = md_from_val
        if k in KNOWN:
            md, jd = KNOWN[k]
            if exists(md) and not x.get("resume_md"):
                x["resume_md"] = md
            if not x.get("jd_file"):
                x["jd_file"] = jd  # jobs/ is gitignored: on another machine `next` asks for `jd` again
        if x.get("resume_md") and not tracker.is_v8(x["resume_md"]):
            # only *_v8.md files follow the final prompt; an older .md is history and never rebuilt
            old_md = x.pop("resume_md")
            x["notes"] = ((x.get("notes") or "") + f" | {tracker.today().isoformat()}: pre-v8 resume_md {old_md} cleared "
                          "(history only, write a new v8 resume)").strip(" |")
        if x.get("resume") and not x.get("resume_md"):
            old = x.pop("resume")
            x["notes"] = ((x.get("notes") or "") + f" | {tracker.today().isoformat()}: old resume {old} cleared "
                          "(pre-v8 file with no resume_md; history only, write a new v8 resume)").strip(" |")
        if x.get("eval_score") is None:
            m = re.search(r"\beval(?:uation)?\s*(?:score)?\s*[:=]?\s*([1-5](?:\.\d)?)\b", notes, re.I)
            if m:
                x["eval_score"] = float(m.group(1))
            elif isinstance(x.get("fit"), (int, float)) and x["fit"] / 20 >= tracker.EVAL_PASS:
                x["eval_score"] = round(x["fit"] / 20, 1)
                x["notes"] = (notes + f" | {tracker.today().isoformat()}: eval_score {x['eval_score']} migrated from legacy fit "
                              f"{x['fit']} (fit = score x 20); re-run job-eval if in doubt").strip(" |")
            if x.get("eval_score") is not None and not x.get("eval_verdict"):
                s_ = x["eval_score"]
                x["eval_verdict"] = "build" if s_ >= tracker.EVAL_PASS or (s_ >= tracker.EVAL_MAYBE and x.get("eval_reason")) else "skip"
        if x != before:
            x["stage"] = tracker.stage_of(x, k)[0]
            changes.append((k, {f: (before.get(f), x.get(f)) for f in set(before) | set(x)
                                if before.get(f) != x.get(f) and f != "notes"}, prob))
        elif prob:
            changes.append((k, {}, prob))
    return changes


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    a = ap.parse_args()
    d = tracker.load()
    changes = migrate(d)
    for k, diff, prob in changes:
        print(k)
        for f, (b, n) in sorted(diff.items()):
            print(f"   {f}: {b!r} -> {n!r}")
        if prob:
            print(f"   NOTE: {prob}")
    n = sum(1 for _, diff, _ in changes if diff)
    if a.apply and n:
        p = os.path.join(ROOT, "data", "applications.json")
        shutil.copyfile(p, p + ".bak")
        tracker.save(d)
        print(f"\n{n} rows migrated (backup: data/applications.json.bak)")
    else:
        print(f"\n{n} rows would change" + ("" if a.apply else " (dry run; add --apply)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

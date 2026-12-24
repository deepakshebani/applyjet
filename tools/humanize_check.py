"""Humanise check for a resume Markdown file: flags wording that reads as AI-written.
Usage: python tools/humanize_check.py resumes_md/<Name>.md ["jd keyword1,jd keyword2"] [--client <id>]
JD keywords passed in are allowed even if they appear on the cliche list.
Exit code 1 if anything is flagged."""
import re, sys
from collections import Counter

import config as C

CLICHES = [
    "spearhead", "leverag", "utilis", "utiliz", "synerg", "cutting-edge", "cutting edge", "seamless", "robust",
    "delve", "tapestry", "navigate the complexities", "fast-paced world", "in today's", "go-getter",
    "thought leader", "game-changer", "game changer", "best-in-class", "world-class", "orchestrat", "champion",
    "foster", "elevat", "empower", "transformative", "holistic", "meticulous", "passionate about", "dynamic",
    "results-driven", "results driven", "detail-oriented", "self-starter", "hard-working", "proactive approach",
    "drive impactful", "impactful", "pivotal", "unparalleled", "ever-evolving", "paradigm", "streamlin",
    "harness", "unlock", "revolutioni", "visionary", "strategic mindset", "proven ability to",
]
SKIP_SECTIONS = {"key optimizations summary"}


def resume_text(md):
    out, skip = [], False
    for ln in md.splitlines():
        if ln.startswith("## "):
            skip = ln[3:].strip().lower() in SKIP_SECTIONS
            continue
        if not skip and ln.strip():
            out.append(ln)
    return out


def check(md, allowed=()):
    lines = resume_text(md)
    text = "\n".join(lines)
    low = text.lower()
    allowed = [a.lower() for a in allowed]
    issues = []
    for c in CLICHES:
        if c in low and not any(c in a for a in allowed):
            n = low.count(c)
            issues.append(f'AI-sounding word "{c}" x{n}')
    if "—" in text or " -- " in text:
        issues.append(f"em dashes x{text.count(chr(8212))}: use commas or full stops")
    bullets = [l[2:].strip() for l in lines if l.startswith("- ") and not l.startswith("- **")]
    first = Counter(re.sub(r"[^a-z]", "", b.split()[0].lower()) for b in bullets if b.split())
    for w, n in first.items():
        if n > 2:
            issues.append(f'bullet opener "{w}" used {n} times (max 2)')
    lens = [len(b.split()) for b in bullets]
    if len(lens) >= 6 and max(lens) - min(lens) < 6:
        issues.append("bullets are all about the same length: mix short and longer ones")
    for b in bullets:
        if re.search(r"\b(\w+), (\w+),? and (\w+) (\w+)\b", b) and b.count(",") >= 3:
            issues.append(f'list-heavy bullet (comma stacking): "{b[:60]}..."')
            break
    if re.search(r"\bI\b", text):
        issues.append('uses "I"')
    return issues


if __name__ == "__main__":
    args = C.args()
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0 if args else 1)
    md = C.read_file(args[0])
    allowed = [k.strip() for k in args[1].split(",")] if len(args) > 1 else []
    found = check(md, allowed)
    print("Humanise check: " + ("clean" if not found else f"{len(found)} issue(s)"))
    for f in found:
        print(" -", f)
    sys.exit(1 if found else 0)

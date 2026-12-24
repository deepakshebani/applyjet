"""Page fill check for a built resume: no job split across pages, no blank gap at the bottom of page 1.

  python tools/page_fill.py resumes/<prefix>-<Code>.docx [--client <id>]

Exports a PDF with Microsoft Word (same as what employers see), then reports:
  PAGES      page count (2 at most, or the limit set in the dashboard: Customize > Resume format)
  SPLIT      a job whose bullets continue on the next page (md2docx keeps each job whole, so this should be no)
  PAGE 1 GAP free lines at the bottom of page 1. 2+ lines = FILL: add a true bullet (never more Key Skills lines,
             prompts/resume_prompt.md section 7) until the gap is under 2 lines, without pushing the last job on page 1
             over to page 2 (rule of 9 Dec 2026; skills rule 19 Dec 2026).
Exit code 0 = OK, 1 = needs a fix.
"""
import os
import sys

import pymupdf
import win32com.client

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402
import docstyle  # noqa: E402

S = docstyle.spec("resume")  # the resume format with the changes from the dashboard
MAX_PAGES = C.limits()["pages"]
LINE_PT = round(14.0 * S.size["li"] / 10.5 * (S.line or 1.15) / 1.15, 1)  # one line of a bullet: 14 pt when the text is 10.5 pt
BOTTOM_PT = round(S.top * 72 / 2.54, 1)  # the empty strip at the bottom of a page: 42.5 pt when it is 1.5 cm


def to_pdf(path):
    src = os.path.abspath(path)
    out = os.path.splitext(src)[0] + ".pdf"
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(src, ReadOnly=True)
        doc.SaveAs(out, FileFormat=17)
        doc.Close(False)
    finally:
        word.Quit()
    return out


def lines(page):
    rows = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            text = "".join(s["text"] for s in ln["spans"]).strip()
            if text:
                rows.append((ln["bbox"][1], ln["bbox"][3], text))
    return sorted(rows)


def check(path):
    pdf = to_pdf(path) if path.lower().endswith(".docx") else path
    d = pymupdf.open(pdf)
    pages = len(d)
    p1 = lines(d[0])
    gap_pt = d[0].rect.height - BOTTOM_PT - (p1[-1][1] if p1 else 0)
    gap = max(0, int(gap_pt // LINE_PT))
    split = False
    if pages > 1:
        first = lines(d[1])[0][2] if lines(d[1]) else ""
        split = first[:1] in ("", "•", "●", "-")  # page 2 opens with a bullet, not a job title or heading
    ok = pages <= MAX_PAGES and not split and gap < 2
    print(f"PDF: {pdf}")
    print(f"PAGES: {pages}{f'  (over {MAX_PAGES:g}: cut)' if pages > MAX_PAGES else ''}")
    print(f"SPLIT: {'yes, a job continues on page 2' if split else 'no'}")
    print(f"PAGE 1 GAP: {gap} free lines{'  -> FILL: add a true bullet (not more skills)' if gap >= 2 else ''}")
    print(f"PAGE 1 ENDS: {p1[-1][2][:80] if p1 else ''}")
    print("RESULT: OK" if ok else "RESULT: FIX")
    return ok


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if not C.args():
        raise SystemExit(__doc__)
    raise SystemExit(0 if check(C.find(C.args()[0])) else 1)

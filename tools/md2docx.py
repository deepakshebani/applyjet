"""Older v5 layout: Markdown (resumes_md/<Name>.md) -> black-text one-column DOCX + keyword score.

Usage: python tools/md2docx.py <Name> [keyword1,keyword2,...] [--page A4|Letter]
  -> resumes/<prefix>-<Name>.docx
New resumes use tools/md2docx_v7.py (prompts/resume_prompt.md section 15); this builder stays for
rebuilding older v5 files. Name, contact line, file prefix and author come from the candidate
profile (profile/candidate.json or APPLYJET_PROFILE; tools/profile.py), else the built-in values.
Every line before the first '## ' heading is ignored: no headline prints (rule of 19 Dec 2026),
and a name or contact line in the .md never prints twice.
The 'Key Optimizations Summary' section stays in the .md only (notes, not resume content).
"""
import re
import sys
import docx
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH

import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
MD = os.path.join(ROOT, 'resumes_md', '{}.md')
# Filled from the candidate profile below (no built-in fallback)
PREFIX = NAME = HEADER = None


PROFILE_ERROR = None


def _profile():
    """tools/profile.py loaded by path (the name 'profile' is also a stdlib module).
    There is no built-in fallback: if the candidate profile cannot be loaded, build() stops
    (need_profile), so one candidate's name and contact line never print on another's file."""
    global PROFILE_ERROR
    import importlib.util
    try:
        spec = importlib.util.spec_from_file_location("applyjet_profile", os.path.join(HERE, "profile.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.require()
        return mod
    except Exception as e:
        PROFILE_ERROR = str(e) or e.__class__.__name__
        return None


def need_profile():
    if _P is None:
        sys.exit(f"md2docx.py: cannot load the candidate profile: {PROFILE_ERROR}. Fix profile/candidate.json "
                 "(or APPLYJET_PROFILE); the builder has no built-in name or contact details.")


_P = _profile()
if _P:
    NAME, HEADER, PREFIX = _P.display_name(), _P.contact_line(), _P.file_prefix()
OUT = os.path.join(ROOT, 'resumes', (PREFIX or 'NO-PROFILE') + '-{}.docx')  # HEADER is also read by tools/ats_hound.py
BLACK = RGBColor(0, 0, 0)
SKIP = {"key optimizations summary"}


def add_runs(p, text, size=10.5):
    # **bold** segments become bold runs
    for i, part in enumerate(re.split(r'\*\*(.+?)\*\*', text)):
        if part:
            r = p.add_run(part)
            r.bold = i % 2 == 1
            r.font.size = Pt(size)
            r.font.color.rgb = BLACK


def build(name, page=None):
    need_profile()
    lines = open(MD.format(name), encoding='utf-8').read().splitlines()
    d = docx.Document()
    import docstyle
    look = docstyle.spec(page=page)
    for s in d.sections:
        m = float(os.environ.get('RESUME_MARGIN_CM', 0) or 0)  # optional tight margins (one-page versions)
        s.top_margin = s.bottom_margin = Cm(m or 1.5)
        s.left_margin = s.right_margin = Cm(m or 1.8)
        s.page_width, s.page_height = Cm(look.width), Cm(look.height)
    st = d.styles['Normal']
    st.font.name = 'Calibri'
    st.font.size = Pt(10.5)
    st.paragraph_format.space_after = Pt(2)

    p = d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_runs(p, f"**{NAME}**", 16)
    p = d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_runs(p, HEADER, 9.5)

    skipping = False
    started = False  # nothing before the first '## ' heading prints (no headline)
    for ln in lines:
        ln = ln.rstrip()
        if not ln:
            continue
        if not started and not ln.startswith('## '):
            continue
        started = True
        if ln.startswith('## '):
            title = ln[3:].strip()
            if title.lower() in SKIP:
                break  # notes start here: everything after is md-only (fit table, keyword map, gaps)
            skipping = False
            p = d.add_paragraph()
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(3)
            add_runs(p, f"**{title.upper()}**", 11.5)
            p.paragraph_format.keep_with_next = True
            # thin rule under the heading
            pPr = p._p.get_or_add_pPr()
            bdr = docx.oxml.OxmlElement('w:pBdr'); b = docx.oxml.OxmlElement('w:bottom')
            for k, v in (('w:val', 'single'), ('w:sz', '6'), ('w:space', '1'), ('w:color', '000000')):
                b.set(docx.oxml.ns.qn(k), v)
            bdr.append(b); pPr.append(bdr)
        elif skipping:
            continue
        elif ln.startswith('- '):
            p = d.add_paragraph(style='List Bullet')
            p.paragraph_format.keep_together = True
            add_runs(p, ln[2:])
            last_bullet = p
        else:
            # job title / project group line: never left alone at the bottom of a page
            p = d.add_paragraph()
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.keep_with_next = True
            add_runs(p, ln)
    # Each job stays whole on one page: its bullets are chained to the next bullet of the same job
    # (rule of 9 Dec 2026: a job that does not fit moves to the next page). The blank space this can
    # leave at the bottom of page 1 is filled with a true bullet, never with more Key Skills (docs/resume_rules.md), checked with tools/page_fill.py.
    paras = d.paragraphs
    for i, par in enumerate(paras[:-1]):
        if par.style.name == 'List Bullet' and paras[i + 1].style.name == 'List Bullet':
            par.paragraph_format.keep_with_next = True
    out = OUT.format(name)
    d.save(out)
    sys.path.insert(0, HERE)
    import docmeta; docmeta.clean(out, kind="Resume")  # no generator traces in metadata
    return out, '\n'.join(par.text for par in d.paragraphs)


def score(text, keywords):
    t = text.lower().replace('-', ' ')
    hit = [k for k in keywords if re.search(r'\b' + re.escape(k.lower().replace('-', ' ')), t)]
    return round(100 * len(hit) / len(keywords)), [k for k in keywords if k not in hit]


if __name__ == '__main__':
    args, page = sys.argv[1:], None
    if "--page" in args:
        n = args.index("--page")
        page, args = "".join(args[n + 1:n + 2]), args[:n] + args[n + 2:]
        if page not in ("A4", "Letter"):
            sys.exit("--page is A4 or Letter")
    if not args:
        sys.exit(__doc__)
    out, text = build(args[0], page)
    words = len(re.findall(r'\w+', text))
    msg = f"{out}  ({words} words)"
    if len(args) > 1:
        sc, miss = score(text, [k.strip() for k in args[1].split(',')])
        msg += f"  score {sc}%" + (f"  missing: {miss}" if miss else "")
    print(msg)

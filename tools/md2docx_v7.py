"""Resume builder: Markdown -> Word file with one column (rules: prompts/resume_prompt.md, docs/resume_rules.md).

Usage: python tools/md2docx_v7.py <MdName> <Code> [kw1,kw2,...] [--company "Olive Farm"] [--role "Sales Rep"] [--page A4|Letter] [--relocate]
  reads resumes_md/<MdName>.md  ->  resumes/<prefix>-<Code>.docx
  --page and --relocate ("Open to relocation" in the contact line) follow the job: python tools/world.py check --id <id>

Name, contact line, file prefix and document author come from the candidate profile (profile/candidate.json, or the folder in
APPLYJET_PROFILE; tools/profile.py). There is no built-in name: without a profile the builder stops.
How it looks (font, sizes, paper, margins, sections, file name) comes from the settings: tools/config.py, part "resume",
in the dashboard Customize > Resume format. tools/docstyle.py turns them into measures; this file writes the Word file.
Write plain Markdown and leave the look to the settings.
File names: short, hyphens only, no underscores, no role words.
<Code> = short company code in capitals: initials of the CamelCase name, or the first
3 letters of a one-word name (MintHaven -> MH, OliveFarm -> OF, NutTV -> NTV,
Tilia -> TIL, XYZ -> XYZ). If the file already exists for another company, add the next
letter (MHA). Second role at the same company: add a short tag (MH-SDR).
Markdown: the builder prints the name and contact line itself, and never a headline
(rule of 19 Dec 2026): every line before the first '## ' heading is ignored (an old
headline, '# NAME' or contact line in the .md never prints). '## ' sections; job =
'**Designation**' line then 'Company | Location | Dates' line, then '- ' bullets.
Everything after a '## Key Optimizations Summary' heading stays in the .md only.
"""
import argparse, os, re, sys
import docx
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import config as C  # noqa: E402
import docstyle  # noqa: E402

BLACK = RGBColor(0, 0, 0)
GREY = RGBColor(0x33, 0x33, 0x33)
PROFILE_ERROR = None


def _profile():
    """The candidate profile, or None. There is no built-in fallback: if it cannot be loaded, build() stops
    (need_profile), so one candidate's name and contact line never print on another's file."""
    global PROFILE_ERROR
    try:
        mod = C.module("profile")
        mod.require()
        return mod
    except Exception as e:
        PROFILE_ERROR = str(e) or e.__class__.__name__
        return None


def need_profile():
    if _P is None:
        sys.exit(f"md2docx_v7.py: cannot load the candidate profile: {PROFILE_ERROR}. Fix profile/candidate.json "
                 "(or APPLYJET_PROFILE); the builder has no built-in name or contact details.")


_P = _profile()


def runs(p, text, size, color=BLACK, bold_all=False):
    for i, part in enumerate(re.split(r'\*\*(.+?)\*\*', text)):
        if part:
            r = p.add_run(part)
            r.bold = bold_all or i % 2 == 1
            r.font.size = Pt(size)
            r.font.color.rgb = color


def rule(p, color):
    pPr = p._p.get_or_add_pPr()
    bdr = OxmlElement('w:pBdr'); b = OxmlElement('w:bottom')
    for k, v in (('w:val', 'single'), ('w:sz', '6'), ('w:space', '1'), ('w:color', color)):
        b.set(qn(k), v)
    bdr.append(b); pPr.append(bdr)


def modern(d):
    """Word 2013+ mode (no 'Compatibility Mode' banner) and open in Print Layout."""
    st = d.settings.element
    for c in st.iter(qn('w:compatSetting')):
        if c.get(qn('w:name')) == 'compatibilityMode':
            c.set(qn('w:val'), '15')
    if st.find(qn('w:view')) is None:
        v = OxmlElement('w:view'); v.set(qn('w:val'), 'print'); st.insert(0, v)


BULLET, SMALL = re.compile(r'\s{0,3}[-*•]\s+(.*)'), re.compile(r'#{3,}\s+(.*)')


def read(lines):
    """[(title, [(kind, text), ...])]: the sections of the .md. Kinds: job, co (dates after a tab), li, p.
    The same rules as blocks() in web/src/js/36_md_docx.js: '* ' is a bullet too, '### ' a designation."""
    out, prev = [], None  # nothing before the first '## ' heading prints (no headline; name/contact come from the profile)
    for ln in (l.rstrip() for l in lines):
        if ln.startswith('## '):
            title, prev = ln[3:].strip(), None
            if docstyle.STOP.match(title):
                break
            out.append((title, []))
            continue
        if not ln or not out:
            continue
        kind, text, li, h3 = 'p', ln, BULLET.fullmatch(ln), SMALL.fullmatch(ln)
        if li:
            kind, text = 'li', li.group(1)
        elif h3 or re.fullmatch(r'\*\*.+\*\*', ln):  # designation
            kind, text = 'job', (h3.group(1) if h3 else ln).strip('*')
        elif prev == 'job' and ln.count('|') >= 2:  # company | location | dates, dates right-aligned
            *who, dates = [x.strip() for x in ln.split('|')]
            kind, text = 'co', f"{'  |  '.join(who)}\t{dates}"
        out[-1][1].append((kind, text))
        prev = kind
    return out


def build(md_name, role_name, company="", role="", page=None, relocate=False):
    """role_name = the short company code of the file name (MH, MH-SDR). page, relocate = world.paper and world.relocates."""
    need_profile()
    with open(C.home('resumes_md', md_name + '.md'), encoding='utf-8') as f:
        sections = docstyle.arrange(read(f))
    S = docstyle.spec('resume', page)
    d = docx.Document()
    s = d.sections[0]
    s.page_width, s.page_height = Cm(S.width), Cm(S.height)
    s.top_margin = s.bottom_margin = Cm(S.top)
    s.left_margin = s.right_margin = Cm(S.side)
    st = d.styles['Normal']; st.font.name = S.font; st.font.size = Pt(S.size['li'])
    st.element.rPr.rFonts.set(qn('w:eastAsia'), S.font)
    if S.line:
        st.paragraph_format.line_spacing = S.line
    blocks = []  # [(kind, paragraph)]

    def add(kind, text, color=BLACK, bold=False):
        p = d.add_paragraph(style='List Bullet') if kind == 'li' else d.add_paragraph()
        pf = p.paragraph_format
        if kind in ('name', 'contact') and not S.left:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf.space_before, pf.space_after = (Pt(x) for x in S.gap[kind])
        # a heading stays with its first line, a job with its bullets, and the bullets of one job together
        pf.keep_with_next = kind in ('h', 'job', 'co')
        if kind == 'li' and blocks and blocks[-1][0] == 'li':
            blocks[-1][1].paragraph_format.keep_with_next = True
        pf.keep_together = True
        pf.widow_control = True
        if kind == 'co':
            pf.tab_stops.add_tab_stop(Cm(S.width - 2 * S.side), WD_TAB_ALIGNMENT.RIGHT)
        runs(p, text, S.size[kind], color, bold_all=bold)
        blocks.append((kind, p))
        return p

    add('name', C.display_name(), bold=True)
    add('contact', docstyle.contact_line(relocate))
    for title, lines in sections:
        p = add('h', title.upper() if S.caps else title, RGBColor.from_string(S.color), bold=True)
        if S.rule:
            rule(p, S.color)
        for kind, text in lines:
            add(kind, text, GREY if kind == 'co' else BLACK, bold=kind == 'job')
    if not sections:
        print(f"WARNING: {md_name}.md has no '## ' heading that prints, so the file holds only the name", file=sys.stderr)
    out = C.home('resumes', docstyle.file_name('resume', role_name, company or docstyle.company_of(md_name), role))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    modern(d)
    d.save(out)
    import docmeta; docmeta.clean(out, kind="Resume")
    return out, '\n'.join(x.text for x in d.paragraphs)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Resume builder: resumes_md/<MdName>.md -> resumes/<prefix>-<Code>.docx",
                                 epilog="More in the first lines of tools/md2docx_v7.py. The look: python tools/docstyle.py")
    ap.add_argument("md_name", metavar="MdName"); ap.add_argument("code", metavar="Code")
    ap.add_argument("keywords", nargs="?", help="kw1,kw2,... to count in the text")
    ap.add_argument("--company", default="", help="full company name, for a file name with {company}")
    ap.add_argument("--role", default="", help="job title, for a file name with {role}")
    ap.add_argument("--page", choices=list(docstyle.PAPER), help="the paper for this job; without it the setting, else A4")
    ap.add_argument("--relocate", action="store_true", help='put "Open to relocation" at the end of the contact line')
    a = C.add_client(ap).parse_args(argv)
    out, text = build(a.md_name, a.code, a.company, a.role, a.page, a.relocate)
    msg = f"{out}  ({len(text.split())} words)"
    if a.keywords:
        kws = [k.strip() for k in a.keywords.split(',')]
        t = text.lower().replace('-', ' ')
        miss = [k for k in kws if not re.search(r'\b' + re.escape(k.lower().replace('-', ' ')), t)]
        msg += f"  keywords {round(100*(len(kws)-len(miss))/len(kws))}%" + (f" missing: {miss}" if miss else "")
    print(msg)


if __name__ == '__main__':
    main()

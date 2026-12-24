"""Builds a cover letter .docx from Markdown (plain paragraphs, **bold** allowed).

  python tools/letter2docx.py resumes_md/<Company>_<Role>_CoverLetter.md [Code] [--company "Olive Farm"] [--role "..."]
      -> resumes/<prefix>-Letter-<Code>.docx

<prefix> comes from the candidate profile (profile/candidate.json "file_prefix", or the folder in
APPLYJET_PROFILE; tools/profile.py). <Code> is the same short company code as the resume
(prompts/resume_prompt.md section 15): give it as the second argument, or it is made from the part
of the .md name before the first underscore (MintHaven -> MH, OliveFarm -> OF, Tilia -> TIL).
Hyphens only, no underscores. The letter's document title is "Cover Letter - <author>".
A letter has the font of the resume, text half a point bigger and margins 0.7 cm wider (tools/docstyle.py; the choices are
settings: Customize > Resume format in the dashboard, python tools/config.py get resume). --page A4 or Letter = the paper for
the country of this job (tools/world.py check --id <id> says which); without it the paper of the settings, else A4.
"""
import argparse, os, re, sys
import docx
from docx.shared import Pt, Cm, RGBColor

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import config as C  # noqa: E402
import docstyle  # noqa: E402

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
        sys.exit(f"letter2docx.py: cannot load the candidate profile: {PROFILE_ERROR}. Fix profile/candidate.json "
                 "(or APPLYJET_PROFILE); the builder has no built-in name or contact details.")


_P = _profile()


def code_for(md_path, code=None):
    return docstyle.clean_code(code) if code else _P.company_code(docstyle.company_of(md_path))


def build(md_path, code=None, company="", role="", page=None):
    need_profile()
    with open(md_path, encoding="utf-8") as f:
        text = f.read().strip()
    S = docstyle.spec("letter", page)
    d = docx.Document()
    for s in d.sections:
        s.page_width, s.page_height = Cm(S.width), Cm(S.height)
        s.top_margin = s.bottom_margin = Cm(S.top); s.left_margin = s.right_margin = Cm(S.side)
    st = d.styles["Normal"]; st.font.name = S.font; st.font.size = Pt(S.size["lp"])
    st.paragraph_format.space_after = Pt(S.gap["lp"][1])
    if S.line:
        st.paragraph_format.line_spacing = S.line
    for bi, block in enumerate(re.split(r"\n\s*\n", text)):
        p = d.add_paragraph()
        lines = [l.strip().lstrip("# ") for l in block.splitlines() if l.strip()]
        # Header (first block) and sign-off keep their line breaks; body paragraphs are joined into one line
        keep = bi == 0 or lines[0].lower().startswith(("best", "kind regards", "regards", "thank", "sincerely", "yours"))
        for n, line in enumerate(lines if keep else [" ".join(lines)]):
            if n:
                p.add_run().add_break()
            for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", line)):
                if part:
                    r = p.add_run(part); r.bold = i % 2 == 1; r.font.color.rgb = RGBColor(0, 0, 0)
    out = C.home("resumes", docstyle.file_name("letter", code_for(md_path, code), company or docstyle.company_of(md_path), role))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    d.save(out)
    try:
        import docmeta; docmeta.clean(out, kind="Cover Letter")
    except Exception as e:  # the letter is still usable; say so instead of hiding it
        print(f"WARNING: docmeta.clean failed ({e}); check the file's author and title by hand", file=sys.stderr)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Cover letter builder: a .md file -> resumes/<prefix>-Letter-<Code>.docx",
                                 epilog="More in the first lines of tools/letter2docx.py. The look: python tools/docstyle.py")
    ap.add_argument("md", help="resumes_md/<Company>_<Role>_CoverLetter.md"); ap.add_argument("code", nargs="?", metavar="Code")
    ap.add_argument("--company", default="", help="full company name, for a file name with {company}")
    ap.add_argument("--role", default="", help="job title, for a file name with {role}")
    ap.add_argument("--page", choices=list(docstyle.PAPER), help="the paper for this job")
    ap.add_argument("--relocate", action="store_true", help="taken like in md2docx_v7.py; a letter does not print it")
    a = C.add_client(ap).parse_args(argv)
    print(build(C.find(a.md), a.code, a.company, a.role, a.page))


if __name__ == "__main__":
    main()

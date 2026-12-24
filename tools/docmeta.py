"""Strip generator traces from a .docx: author/comments set by python-docx, the
2013 template dates and the template thumbnail. Usage: python docmeta.py file_or_folder ...

Author, last-modified-by and the title name come from the candidate profile
(profile/candidate.json "author", or the folder in APPLYJET_PROFILE; tools/profile.py), or from the name
the candidate changed in the dashboard (Customize > Your profile; tools/config.py).
Title = "<kind> - <author>", kind "Resume" or "Cover Letter" (a file whose name has
"Letter" as a word, e.g. <prefix>-Letter-<Code>.docx, or "CoverLetter" is a cover letter)."""
import datetime, os, re, sys, zipfile, shutil, tempfile
import docx

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import config  # noqa: E402



def author():
    """(name, "") from the candidate profile, or ("", why not). No built-in fallback: if the profile cannot be loaded,
    clean() refuses, so a file never gets another candidate's name in its metadata."""
    try:
        config.module("profile").require()
        return config.author(), ""
    except Exception as e:
        return "", str(e) or e.__class__.__name__


def kind_of(path):
    base = os.path.basename(path).lower()
    if "coverletter" in re.sub(r"[-_ ]", "", base) or re.search(r"(?:^|[-_ ])letter(?:[-_ .]|$)", base):
        return "Cover Letter"
    return "Resume"


def clean(path, kind=None):
    name, why = author()
    if not name:
        raise RuntimeError(f"cannot load the candidate profile: {why}. Fix profile/candidate.json "
                           "(or APPLYJET_PROFILE); docmeta has no built-in author")
    d = docx.Document(path)
    cp = d.core_properties
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    cp.author = name
    cp.last_modified_by = name
    cp.comments = ""
    cp.keywords = ""
    cp.subject = ""
    cp.category = ""
    was = "Cover Letter" if (cp.title or "").startswith("Cover Letter - ") else None  # an own file name may not say "Letter"
    cp.title = f"{kind or was or kind_of(path)} - {name}"
    cp.created = now
    cp.modified = now
    cp.revision = 1
    d.save(path)
    # drop the template thumbnail and any reference to it
    tmp = tempfile.mktemp(suffix=".docx")
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            if item.filename.startswith("docProps/thumbnail"):
                continue
            data = zin.read(item.filename)
            if item.filename == "_rels/.rels":
                data = re.sub(rb'<Relationship[^>]*thumbnail[^>]*/>', b"", data)
            elif item.filename == "[Content_Types].xml":
                data = re.sub(rb'<Override[^>]*thumbnail[^>]*/>', b"", data)
                data = re.sub(rb'<Default Extension="jpeg"[^>]*/>', b"", data) if b"media/" not in data else data
            elif item.filename == "docProps/app.xml":
                data = re.sub(rb"<Application>[^<]*</Application>", b"<Application>Microsoft Office Word</Application>", data)
                data = re.sub(rb"<Company>[^<]*</Company>", b"", data)
            zout.writestr(item, data)
    shutil.move(tmp, path)
    return path


if __name__ == "__main__":
    n, ARGS = 0, config.args()
    if author()[1]:
        sys.exit(f"docmeta.py: cannot load the candidate profile: {author()[1]}")
    for arg in map(config.find, ARGS):
        files = [arg] if arg.lower().endswith(".docx") else [
            os.path.join(arg, f) for f in os.listdir(arg) if f.lower().endswith(".docx") and not f.startswith("~$")]
        for f in files:
            try:
                clean(f); n += 1
            except Exception as e:
                print("skip", f, e)
    print("cleaned", n)

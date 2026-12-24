"""check_links.py: does every file that the guides name exist? Run it after a change to a guide, a file name or a heading.

  python tools/check_links.py        exit 0 = all found, 1 = a list of what is missing, with the file and the line

It reads every .md file of the repo (not the resumes, the job ads and the clients) and checks
  1. links: [text](path#heading), from the folder of the guide; web addresses are not opened
  2. names of repo files in the text, such as docs/clients.md or tools/ws.py, from the main folder
and in the code and the settings it checks every name docs/<name>.md.
"""
import functools, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {".git", "node_modules", "__pycache__", "resumes", "jobs", "reports", "office", "dist"}
CODE = (".py", ".js", ".json", ".html", ".sh", ".yml")
LINK = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)\)")
NAME = re.compile(r"(?<![\w/.\\<>{}*-])((?:docs|tools|prompts|config|db|web|tests|\.claude|\.github|data/schema|profile\.template|profile\.example)/[\w./-]*\w\.(?:md|py|js|json|html|yml|sql))(?![\w*<{])")
DOC = re.compile(r"(?<![\w/.\\])(docs/[\w-]+\.md)")
ELSEWHERE = {"web/dist/test.html", "web/dashboard.html"}   # made by web/build.py


def files():
    for folder, dirs, names in os.walk(ROOT):
        own = os.path.relpath(folder, ROOT) == "clients"   # below it are people's own files: only its README is read
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith("_") and not own]
        for n in names:
            yield os.path.join(folder, n)


@functools.lru_cache(maxsize=None)
def names(folder):
    return set(os.listdir(folder))


def there(path):
    """Is it in the repo, with the same capitals? Windows opens a file under a name with other capitals, GitHub does not."""
    at = ROOT
    for part in os.path.relpath(path, ROOT).split(os.sep):
        if part != "." and (not os.path.isdir(at) or part not in names(at)):
            return False
        at = os.path.join(at, part)
    return True


def headings(path):
    """The addresses of the headings, as GitHub makes them: small letters, no signs, spaces to hyphens."""
    text = re.sub(r"```.*?```", "", open(path, encoding="utf-8").read(), flags=re.S)
    return {re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-") for h in re.findall(r"^#+ +(.+)$", text, re.M)}


def problems(path):
    here = os.path.relpath(path, ROOT).replace("\\", "/")
    for no, line in enumerate(open(path, encoding="utf-8", errors="replace"), 1):
        if path.endswith(CODE):
            wanted = [(ROOT, m) for m in DOC.findall(line)]
        elif path.endswith(".md"):
            wanted = [(ROOT, m) for m in NAME.findall(line)] + [(os.path.dirname(path), m) for m in LINK.findall(line)]
        else:
            return
        for base, name in wanted:
            if re.match(r"\w+:", name) or name in ELSEWHERE:   # https:, mailto:
                continue
            file, _, anchor = name.partition("#")
            target = os.path.normpath(os.path.join(base, file)) if file else path
            if not there(target):
                yield f"{here}:{no}: {name} does not exist"
            elif anchor and target.endswith(".md") and anchor not in headings(target):
                yield f"{here}:{no}: {name}: no such heading"


def main():
    if len(sys.argv) > 1:
        sys.exit(__doc__)
    found = [p for path in files() if path.endswith(CODE + (".md",)) for p in problems(path)]
    print("\n".join(found + [f"LINK CHECK: {len(found)} missing" if found else "LINK CHECK: OK"]))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

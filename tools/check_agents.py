"""Validate the front matter of .claude/agents/*.md and quote descriptions so the claude CLI can load every agent. Run after editing any agent file.
Needs nothing but Python. Exit 1 when a file is not right."""
import glob, os, re, sys
D = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".claude", "agents")


def head(text):
    """The front matter as a dict. Only "name: value" on one line: that is all the agent files use, and all that every AI reads the same way."""
    m = re.match(r"---\r?\n(.*?)\r?\n---[ \t]*(\r?\n|$)", text, re.S)
    if not m:
        raise ValueError("it must start with --- and a second --- line")
    out = {}
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        k, sep, v = line.partition(":")
        if not sep or not re.fullmatch(r"[A-Za-z][\w-]*", k) or (v and v[0] != " "):
            raise ValueError(f'not "name: value" on one line: {line[:60]}')
        v = v.strip()
        if v[:1] in "\"'":
            if len(v) < 2 or v[-1] != v[0] or v[0] in v[1:-1]:
                raise ValueError(f"the quotes of {k} do not close")
            v = v[1:-1]
        elif re.search(r": |:$| #", v) or v[:1] in "[]{}>|*&!%@`":
            raise ValueError(f"{k} needs quotes")
        if k in out:
            raise ValueError(f"{k} is there twice")
        out[k] = v
    for k in ("name", "description"):
        if not out.get(k):
            raise ValueError(f"no {k}")
    return out


def check(path):
    with open(path, encoding="utf-8", newline="") as fh:
        s = fh.read()

    def q(m):
        v = m.group(1).strip()
        if v.startswith('"') and v.endswith('"'):
            return m.group(0)
        return 'description: "' + v.replace('"', "'") + '"'
    s2 = re.sub(r'(?m)^description:[ \t]*([^\r\n]*)', q, s, count=1)
    d = head(s2)
    if d["name"] != os.path.basename(path)[:-3]:
        raise ValueError(f"its name is {d['name']}")
    if s2 != s:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(s2)
    return d


def main():
    bad = 0
    files = sorted(glob.glob(os.path.join(D, "*.md")))
    for f in files:
        try:
            d = check(f)
            print(os.path.basename(f), "OK", d["name"], "| tools:", len([t for t in d.get("tools", "").split(",") if t.strip()]))
        except ValueError as e:
            bad += 1
            print(os.path.basename(f), "NOT RIGHT:", e)
    if not files:
        print("no agent files in", D)
    return 1 if bad or not files else 0


if __name__ == "__main__":
    sys.exit(main())

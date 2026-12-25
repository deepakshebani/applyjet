#!/usr/bin/env python3
"""config.py: one set of settings for the dashboard, the tools and every AI.

The defaults are files of this repo: config/applyjet.json, prompts/, .claude/agents/, .claude/skills/ and profile/.
What the person changed in the dashboard (Customize) is in its database, in the collection "config". Save that collection
as data/settings/config.json (command "pull") and every tool and every AI follows the same changes. Only differences are
kept, so a better default still reaches everybody. The dashboard is the master: a change made here with "set" is lost at
the next pull unless it is saved in the dashboard too. docs/architecture.md shows the whole picture.

  python tools/config.py brief                    what an AI must know at the start of a run (under 80 lines)
  python tools/config.py pull <file>              take over the dashboard's settings: its collection "config" as JSON, a
                                                  folder with one file per document, a backup file, or - for stdin
  python tools/config.py list                     every setting, prompt, agent and skill; what is changed or off
  python tools/config.py prompt cover_letter      the final text of a prompt (also: agent <id>, skill <id>)
  python tools/config.py facts                    everything that may be used as a fact about the candidate
  python tools/config.py get resume.size.body     one value (get resume = the whole part)
  python tools/config.py set resume.size.body 10  change one value here (JSON, plain text, or @file for a long text)
  python tools/config.py reset resume.size        back to the default (reset all --yes = everything)
  python tools/config.py export [--out file]      the changes as a backup file that Customize > Backup can read
  python tools/config.py check                    are the settings right? (config/schema.json)
  Add --json for machine-readable output. "import" is another name for "pull".
  --client <id>: a client has an own profile, resume, sources and prompts. The other settings are the same for everybody.

In Python (from tools/):
  import config
  config.cfg("resume")["font"]        a part with the changes on top (a copy)
  config.get("resume.limits.ats")     one value
  config.item("prompt", "resume")     {"id", "name", "note", "text", "on", "custom", "changed"}
  config.is_changed("resume.page")    did the person change it?

A list value is found by its key: get resume.sections.projects.on, get sources.sites.lever.domain.
Never put a key, token or password in a setting: connections and the AI runner hold the NAME of an environment variable. The key
itself is in the environment, or in the file .env of this folder (copy .env.example), which git never takes.
"""
import argparse, copy, datetime as dt, glob, importlib.util, json, os, re, sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
try:
    import ws                       # many clients, each with an own folder (docs/clients.md)
    if ws.client() == ws.ME:
        ws.env(ws.ME)               # stops here when APPLYJET_DATA or another one points into clients/
    else:
        ws.use(ws.client())         # from here on APPLYJET_DATA and the others point to the client's files
except ImportError:
    ws = None

PARTS = ("profile", "look", "layout", "pipeline", "resume", "ai", "sources", "connections")
KINDS = ("prompt", "agent", "skill")
OWN = re.compile(r"(?:profile|resume|sources|prompt\..+)\Z")  # what a client may have for themselves, as CFG_OWN in the page
DOC = re.compile(r"(?:%s|(?:%s)\.[A-Za-z0-9_-]{1,60})\Z" % ("|".join(PARTS), "|".join(KINDS)))
CORE = ("shortlisted", "tailored", "applied", "interview", "offer", "rejected", "closed", "dropped", "skipped")


class ConfigError(SystemExit):
    """A mistake in plain words. A tool that does not catch it prints the sentence and stops with exit code 1."""


# ------------------------------------------------------------------ files --
def client():
    return ws.client() if ws else "me"


def home(*parts):
    """A file of the person we work for: in the repo folder for the owner, in clients/<id>/ for a client."""
    return ws.path(*parts) if ws else os.path.join(ROOT, *parts)


def root():
    """The folder that short file names in the data (resumes/x.docx, jobs/jd_x.txt) start from."""
    return ws.root() if ws else ROOT


def find(name, new=False):
    """A file named on the command line. For a client: in the client's folder first (a new one always there), and never
    another person's file."""
    return ws.find(name, new=new) if ws else name


def rel(path):
    """The short name of a file, to print and to keep in the data: from root() when it is in there, with forward slashes."""
    if client() != "me":
        return ws.rel(path)
    full_path = os.path.abspath(path)
    try:
        short = os.path.relpath(full_path, ROOT)
    except ValueError:  # another drive on Windows
        short = ".."
    return (full_path if short.startswith("..") else short).replace("\\", "/")


def why_not():
    """Why no new work may start now for the client we work for (paused, ended, no consent), "" when it may. Never for the owner."""
    return ws.why_not(ws.record()) if client() != "me" else ""


def add_client(parser):
    """--client for a tool's parser, when ApplyJet for many clients is installed (tools/ws.py)."""
    if ws:
        ws.add_arg(parser)
    return parser


def args():
    """The command line without the program name and without --client <id>, for tools that have no parser."""
    return ws.args() if ws else sys.argv[1:]


def shared_path():
    """The copy of the dashboard's collection "config" (stages, format, prompts, agents, connections: for everyone)."""
    return os.environ.get("APPLYJET_CONFIG") or os.path.join(ROOT, "data", "settings", "config.json")


def own_path():
    """Where changes of the current person are: the shared file for the owner, an own file on top of it for a client."""
    return shared_path() if client() == "me" else home("data", "settings", "config.json")


def flag():
    """What a printed command needs so that it works for the same person."""
    return "" if client() == "me" else f" --client {client()}"


SHORT_ADVERT = 350  # words: most adverts have 400 to 1,500, a digest that a model types has fewer


def read_file(name):
    """The text of a file that a person named, also one that > in the Windows PowerShell has written (UTF-16) or an old editor (ANSI). A mistake in the
    name is one sentence, not a page of Python."""
    try:
        with open(find(name), "rb") as f:
            return _letters(f.read()).replace("\r\n", "\n").replace("\r", "\n")
    except FileNotFoundError:
        raise ConfigError(f"There is no file {name}.") from None
    except OSError as e:
        raise ConfigError(f"Cannot read {name}: {e.strerror or e}") from None


def _letters(raw):
    """The bytes of a file as text. UTF-8 is tried first, because hardly any other text is UTF-8 by chance; only UTF-16 without its mark can be, and
    that one is full of zero bytes. What is neither is the old Windows code (cp1252)."""
    marked, zeros = raw[:2] in (b"\xff\xfe", b"\xfe\xff"), raw.count(0)
    if marked:
        return raw.decode("utf-16", "replace")
    if zeros * 50 > len(raw):                                                    # the zero is the second byte of a letter, or the first
        return raw.decode("utf-16-le" if raw[1::2].count(0) * 2 >= zeros else "utf-16-be", "replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("utf-8-sig", "replace")                                # one broken letter in a long list: all others are UTF-8 all the same
        broken = text.count("\ufffd")
        return text if sum(c > "\x7f" for c in text) > 2 * broken else raw.decode("cp1252", "replace")


def read_rows(name):
    """[{...}, ...] from a file that a person named: a JSON list, or one JSON object per line."""
    raw = read_file(name).strip()
    try:
        rows = json.loads(raw) if raw.startswith("[") else [json.loads(x) for x in raw.splitlines() if x.strip()]
    except ValueError as e:
        raise ConfigError(f"{name} is not a JSON list ({e}).") from None
    if not all(isinstance(r, dict) for r in rows):
        raise ConfigError(f"{name} is not a list of JSON objects.")
    return rows


def env_file(path=os.path.join(ROOT, ".env")):
    """The keys in .env count like environment variables; what is set already wins. The switches of ApplyJet itself (APPLYJET_...)
    are not taken from it: a forgotten line there must not send the work of one person to another."""
    if not os.path.isfile(path):
        return
    for line in _text(path).split("\n"):
        name, eq, value = line.strip().removeprefix("export ").partition("=")
        quoted = re.match(r"""\s*(["'])(.*?)\1""", value)
        value = quoted[2] if quoted else re.split(r"(?:^|\s)#", value.strip())[0].strip()
        if eq and value and KEY_NAME.match(name.strip()) and not name.strip().startswith("APPLYJET_"):
            os.environ[name.strip()] = os.environ.get(name.strip()) or value


def _text(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return f.read().replace("\r\n", "\n")


def read_json(path, what="file"):
    try:
        return json.loads(_text(path))
    except OSError as e:
        raise ConfigError(f"Cannot read the {what} {path}: {e.strerror or e}")
    except ValueError as e:
        raise ConfigError(f"The {what} {path} is not valid JSON ({e}).")


def write_json(path, data):
    """In one step, so a reader or a crash never sees half a file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    module("ws").replace(tmp, path)  # waits while another program reads the old file (Windows)


def module(name):
    """tools/<name>.py loaded by its path ("profile" is also the name of a Python library)."""
    if name not in _modules:
        spec = importlib.util.spec_from_file_location("applyjet_" + name, os.path.join(TOOLS, name + ".py"))
        _modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_modules[name])
    return _modules[name]


_modules, _memo = {}, {}


# ------------------------------------- merge rules: the same as web/src/js/00_config.js --
def same(a, b):
    """Equal as JSON: 20 and 20.0 are the same, True and 1 are not."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def over(default, change):
    """The default with a change on top: objects merge, everything else (lists too) replaces, null = the default."""
    if change is None:
        return copy.deepcopy(default)
    if not (isinstance(default, dict) and isinstance(change, dict)):
        return copy.deepcopy(change)
    return {k: over(default.get(k), change[k]) if k in change else copy.deepcopy(default[k]) for k in {**default, **change}}


def apply(current, patch, default):
    """Put a patch into a full copy; null = back to the default (or gone when there is none)."""
    for k, v in patch.items():
        d = default.get(k) if isinstance(default, dict) else None
        if v is None:
            if d is None:
                current.pop(k, None)
            else:
                current[k] = copy.deepcopy(d)
        elif isinstance(v, dict) and isinstance(current.get(k), dict):
            apply(current[k], v, d)
        else:
            current[k] = copy.deepcopy(v)
    return current


def diff(default, value):
    """Only what differs from the default. None = nothing."""
    if value is None or same(default, value):
        return None
    if not (isinstance(default, dict) and isinstance(value, dict)):
        return copy.deepcopy(value)
    out = {k: diff(default.get(k), v) for k, v in value.items()}
    return {k: v for k, v in out.items() if v is not None} or None


# --------------------------------------------------------------- defaults --
def _front(path):
    text = _text(path)
    m = re.match(r"---\n(.*?)\n---\n(.*)\Z", text, re.S)
    head = {}
    for line in (m.group(1).split("\n") if m else []):
        k, _, v = line.partition(":")
        if v:
            head[k.strip()] = v.strip().strip('"')
    return head, (m.group(2) if m else text).strip()


def _prompt_files():
    """prompts/<id>.md is "# Prompt: name", a note, "---" and the prompt. resume_prompt.md is one long text, id "resume"."""
    out = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "prompts", "*.md"))):
        pid, text = os.path.splitext(os.path.basename(path))[0], _text(path).strip()
        m = re.match(r"# (?:Prompt: )?(.+?)\n(.*?)\n---\n(.*)\Z", text, re.S)
        name, note, body = (g.strip() for g in m.groups()) if m and pid != "resume_prompt" else (pid.replace("_", " "), "", text)
        pid = "resume" if pid == "resume_prompt" else pid
        out[pid] = {"id": pid, "name": name[:1].upper() + name[1:], "note": note, "text": body, "file": _repo(path)}
    return out


def _instruction_files(pattern, name_of):
    out = {}
    for path in sorted(glob.glob(os.path.join(ROOT, ".claude", *pattern))):
        head, body = _front(path)
        out[name_of(path)] = {"id": name_of(path), "note": head.get("description", ""), "text": body, "file": _repo(path)}
    return out


def _repo(path):
    return os.path.relpath(path, ROOT).replace("\\", "/")


def _profile_defaults(base):
    """Name, contact line and fact sheet from profile/candidate.json. A client never gets the owner's line under the name."""
    P = module("profile")
    doc = P.dashboard_doc()
    return {**(base if client() == "me" else {k: "" for k in base}),
            "name": P.display_name(), "prefix": P.file_prefix() if P.name() else "",
            "contact": [{"field": i.get("field", ""), "value": i.get("value", "")} for i in P.load().get("contact") or [] if isinstance(i, dict)],
            "years": doc["candidate"].get("years", ""), "blurb": doc["candidate"].get("blurb", ""),
            "facts": doc["facts"], "rules": doc["rules"], "rights": P.load().get("rights") or [], "relocate": P.load().get("relocate") is True}


def defaults():
    """{"parts": {...}, "prompt": {...}, "agent": {...}, "skill": {...}}: what everybody starts from."""
    if "defaults" not in _memo:
        parts = read_json(os.path.join(ROOT, "config", "applyjet.json"), "defaults file")
        parts = {p: parts.get(p) or {} for p in PARTS}
        parts["profile"] = _profile_defaults(parts["profile"])
        _memo["defaults"] = {
            "parts": parts, "prompt": _prompt_files(),
            "agent": _instruction_files(("agents", "*.md"), lambda p: os.path.splitext(os.path.basename(p))[0]),
            "skill": _instruction_files(("skills", "*", "SKILL.md"), lambda p: os.path.basename(os.path.dirname(p)))}
    return _memo["defaults"]


def presets():
    """CRMs and apps we know: config/crm_presets.json."""
    if "presets" not in _memo:
        _memo["presets"] = read_json(os.path.join(ROOT, "config", "crm_presets.json"), "list of CRMs").get("presets") or []
    return _memo["presets"]


# ------------------------------------------------ documents of the dashboard --
WRAP = {"id", "_id", "doc_id", "docId", "path", "version", "exists", "tooLarge", "updatedAt", "createdAt", "notice"}  # around a document
META = {"rev", "created", "updated"}  # what the database adds to its fields
# a copy of the dashboard or of the data has a folder for each client: jobs/dash/clients/nora/config.json
CLIENT_PATH = re.compile(r".*/clients/([^/]+)/(?:data/settings/)?(?:config|settings|schedule)[^/]*\Z", re.S)
SETTINGS = ("schedule", "cloud_control", "cloud", "connect_state")


class Docs(dict):
    """{document id: fields} as documents() gives them. version: {id: the number that the next write to it must name}. whole: this was the
    list of the collection, and not only the document settings/schedule: what is missing in it does not exist."""
    def __init__(self):
        super().__init__()
        self.version, self.whole = {}, True


def _documents(text):
    """JSON; or the text that Claude's database tools save: a summary, then one document per line. ValueError when a part is missing."""
    parts = ws.saved(text) if ws else []
    if not parts:
        return json.loads(text)
    if said := next(filter(None, map(ws.refusal, parts)), "") if ws else "":
        raise ConfigError(f"This is an error and not the settings: {said}. Nothing was changed.")
    docs = [p for p in parts if isinstance(p, dict) and "id" in p and ("data" in p or p.get("tooLarge"))]
    heads = [p for p in parts if isinstance(p, dict) and p.keys() & {"collection", "count", "nextCursor"} and "app" not in p and p not in docs]
    if len(parts) == 1 and not heads:
        return parts[0]
    if not docs and not heads:
        raise ValueError(f"{len(parts)} values, and none is a document of the dashboard")
    docs = [*(d for h in heads for d in h.get("documents") or h.get("docs") or []), *docs]  # one summary for each page
    count = sum(h["count"] for h in heads if isinstance(h.get("count"), int))
    if count > len(docs):
        raise ValueError(f"it has only {len(docs)} of {count} documents")
    return {**{k: v for h in heads[-1:] for k, v in h.items() if k != "docs"}, "documents": docs}


def _not_mine(who):
    return ConfigError(f"This file is about {'the owner' if who == 'me' else who}, and this run works for "
                       f"{'the owner' if client() == 'me' else client()}. Nothing was changed.")


def _the_owners(lists, unsure):
    """Until 23 December 2026 the page saved the data of an open client as "everything", without a word whose it is: refused by the email
    (without one, by the name) in its profile. unsure: the file does not say whose it is; then its profile must not be somebody else's than the
    owner's who is saved here. tools/db_sync.py whose() has the same rules."""
    docs = lists.get("config") if isinstance(lists, dict) else None
    docs = {d.get("id"): d for d in docs if isinstance(d, dict)} if isinstance(docs, list) else docs if isinstance(docs, dict) else {}
    p = _body(docs.get("profile")) or {}
    mails = {str(x.get("value")).strip().lower() for x in p.get("contact") or [] if isinstance(x, dict) and x.get("field") == "email"}
    people = module("ws").records() if mails or p.get("name") else {}
    for cid, r in people.items():
        if cid != "me" and (str(r.get("email") or "").strip().lower() in mails if mails else r.get("name") == p.get("name")):
            raise ConfigError(f"This file calls itself a backup of everything, but it is about {r.get('name')} ({cid}): it was saved while they "
                              "were open in the dashboard. Nothing was changed. Save it there once more.")
    if unsure and module("ws").same_person(p, _read_docs(shared_path(), "me").get("profile"), people.get("me")) is False:
        raise ConfigError(f"This file does not say whose it is, and its profile ({p.get('name') or 'without a name'}) is not the one saved for the "
                          "owner. Nothing was changed. Save it again in the dashboard: a new copy says whose it is.")


def documents(raw, col, me=None):
    """({document id: fields}, [what was left out]) of the dashboard's collection `col` ("config", "settings") in every shape it arrives
    in: the plain object, a list of documents, an answer that has such a list inside, a backup file. Only what belongs to the person
    we work for: a document whose place says somebody else (clients/omar/config/profile) is left out, a file about somebody else is refused."""
    me = me or client()
    mine, before = [col] if me == "me" else ["clients", me, col], ""
    if isinstance(raw, dict) and raw.get("app") == "ApplyJet":
        kind, who, unsure = raw.get("kind"), raw.get("client"), "clients" not in raw
        who = str((who.get("id") if isinstance(who, dict) else who) or "me")
        if kind == "everything" and me != "me":
            raw = (raw.get("clients") or {}).get(me)
            if not isinstance(raw, dict):
                raise _not_mine("me")
        elif who != me:
            raise _not_mine(who)
        if kind in ("everything", "client"):
            raw = raw.get("data") or raw.get("collections") or {}  # "collections": files from before 23 December 2026
            if kind == "everything" and me == "me":
                _the_owners(raw, unsure)
            if col not in raw:
                raise ConfigError("There are no settings in this file. Nothing was changed.")
            raw = raw[col]
    known = lambda k: DOC.match(str(k).split("/")[-1]) if col == "config" else str(k).split("/")[-1] in SETTINGS
    ours = lambda o: any(known(k) and isinstance(v, dict) for k, v in o.items())
    out, left = Docs(), []
    if isinstance(raw, dict) and isinstance(raw.get("data"), dict) and known(raw.get("path") or raw.get("id")):
        raw = [raw]  # one document alone
        out.whole = str(raw[0].get("path") or raw[0].get("id")).split("/")[-1] != "schedule"
    while isinstance(raw, dict) and not ours(raw):
        inner = next((raw[k] for k in (col, "config", "data", "docs", "documents", "items", "results") if isinstance(raw.get(k), (dict, list))), None)
        if inner is None:
            break
        if isinstance(raw.get("collection"), str):
            before = raw["collection"].strip("/") + "/"
        raw = inner  # a file or an answer around the documents
    if col == "settings" and isinstance(raw, dict) and not ours(raw) and raw.keys() & {"mode", "slots", "days", "daily_target", "enabled"}:
        out["schedule"], out.whole = raw, False  # only its fields
        return out, left
    pairs = list(raw.items()) if isinstance(raw, dict) else []
    if isinstance(raw, list):
        for d in raw:
            if not isinstance(d, dict):
                raise ConfigError("A list of settings needs one object per document, each with its id.")
            pairs.append((next((d[k] for k in ("path", "id", "_id", "doc_id", "docId", "name") if isinstance(d.get(k), str) and d[k]), ""), d))
    elif not isinstance(raw, dict):
        raise ConfigError("This is not a list of settings. It should be the dashboard's collection \"config\" or a backup file.")
    for name, d in pairs:
        *place, did = (name if "/" in str(name) else before + str(name)).strip("/").split("/")
        body = _body(d)
        if (not place or place == mine) and known(did) and isinstance(body, dict) and (me == "me" or col != "config" or OWN.match(did)):
            if d.get("tooLarge") and body is d:
                left.append(f"{did} (too large for the list: save it alone)")
            else:
                out[did] = {k: v for k, v in body.items() if k not in WRAP | META}
                if body is not d and isinstance(d.get("version"), int):
                    out.version[did] = d["version"]
        elif did not in ("_about", "updated", "version", "app", "kind", "saved", "client"):
            left.append("/".join([*place, did]) or "(no id)")
    return out, left


def _body(d):
    """The fields of a document without what is around them."""
    if isinstance(d, dict):
        for k in ("data", "fields", "value"):
            if isinstance(d.get(k), dict) and (set(d) <= WRAP | META | {k, "name", "client"} or k == "data" and ws and ws.boxed(d)):
                return d[k]
    return d


def take(source, col):
    """documents() of a file, a folder with one file per document, or - for stdin."""
    if source == "-":
        text = sys.stdin.buffer.read().decode("utf-8-sig", "replace")
    else:
        who = CLIENT_PATH.match(os.path.realpath(source).replace("\\", "/").replace("__", "/"))
        if who and who[1] != client():
            raise _not_mine(who[1])
        source = source if who else find(source)
        if os.path.isdir(source):
            docs = [{"id": os.path.splitext(f)[0], "data": _body(read_json(os.path.join(source, f)))} for f in sorted(os.listdir(source)) if f.endswith(".json")]
            return documents(docs, col)
        text = read_file(source)
    try:
        raw = _documents(text)
    except ValueError as e:
        raise ConfigError(f"{'What came in' if source == '-' else f'The file {source}'} is not valid JSON ({e}). Save it again, as the database "
                          "tool gives it. Nothing was changed.") from None
    if isinstance(raw, dict) and raw.get("nextCursor"):
        raise ConfigError("This is only the first page of the list (nextCursor). Save the other pages in the same file too. Nothing was changed.")
    docs, left = documents(raw, col)
    if not docs and left:
        raise ConfigError(f"No settings found in it for {'the owner' if client() == 'me' else client()} (only {', '.join(left[:5])}). Nothing was changed.")
    return docs, left


# ---------------------------------------------------------- saved changes --
def _read_docs(path, me=None):
    if not os.path.exists(path):
        return {}
    try:
        docs = documents(read_json(path, "settings file"), "config", me)[0]
        return {k: v for k, v in docs.items() if v}
    except ConfigError as e:
        raise ConfigError(f"{e} Save it again (python tools/config.py pull <file>), or delete it to use the defaults.")


def _stamp(path):
    try:
        s = os.stat(path)
        return s.st_mtime_ns, s.st_size
    except OSError:
        return None


def _layers():
    """(shared changes, own changes). For the owner both are the same file, so the second one is empty."""
    shared, own = shared_path(), own_path()
    key = (shared, _stamp(shared), own, _stamp(own))
    if _memo.get("key") != key:
        docs = _read_docs(shared, "me")
        if own != shared:
            docs.pop("profile", None)  # never the owner's name, facts or contact details on another person's papers
        layers = docs, _read_docs(own) if own != shared else {}
        S = schema()
        _memo.update(key=key, layers=layers, usable=tuple(
            {k: _right(v, S["properties"].get(k) or S["definitions"]["item"], S) for k, v in x.items()} for x in layers))
    return _memo["layers"]


def _right(v, rule, S):
    """A saved value without what has the wrong form (a text where a list belongs, a section without a name). The standard counts there,
    so that no tool stops half way; `check` names it."""
    rule = _rule(rule, S)
    types = [rule["type"]] if isinstance(rule.get("type"), str) else rule.get("type") or []
    if types and not any(_is(v, t) for t in types):
        return None
    if isinstance(v, dict):
        props, more = rule.get("properties", {}), rule.get("additionalProperties")
        got = {k: x if x is None else _right(x, props.get(k) or (more if isinstance(more, dict) else {}), S) for k, x in v.items()}
        return {k: x for k, x in got.items() if x is not None or v[k] is None}
    if isinstance(v, list):
        item = _rule(rule.get("items") or {}, S)
        rows = [x for x in (_right(x, item, S) for x in v) if x is not None and not (isinstance(x, dict) and set(item.get("required", [])) - set(x))]
        return rows if rows or not v else None
    return v


def saved(usable=False):
    """{document id: what is changed}, for the person we work for. usable: without what has the wrong form."""
    shared, own = _layers()
    if usable:
        shared, own = _memo["usable"]
    return {k: over(shared.get(k), own.get(k)) for k in {**shared, **own}}


def _default(doc):
    kind, _, key = doc.partition(".")
    return defaults()["parts"].get(doc) if not key else defaults()[kind].get(key)


def _base(doc):
    """What a person's own changes are compared with: the default, for a client with the shared changes on top."""
    return _default(doc) if own_path() == shared_path() else over(_default(doc) or {}, _layers()[0].get(doc))


def full(doc):
    return over(_default(doc) or {}, saved(True).get(doc))


# -------------------------------------------------------------------- read --
def split(path):
    """"resume.size.body" -> ("resume", ["size", "body"]);  "prompt.cover_letter.text" -> ("prompt.cover_letter", ["text"])."""
    bits = [b for b in str(path).strip().split(".") if b]
    n = 2 if bits and bits[0] in KINDS else 1
    doc = ".".join(bits[:n])
    if doc.startswith("prompt."):
        doc = {"prompt.resume_prompt": "prompt.resume"}.get(doc, doc)
    if not DOC.match(doc):
        raise ConfigError(f"There is no setting '{path}'. It starts with one of: {', '.join(PARTS)}, prompt.<id>, agent.<id>, skill.<id>.")
    return doc, bits[n:]


def _find(node, key):
    """The place of `key` in an object or a list (a list item is found by its k, id or name, else by its number)."""
    if isinstance(node, dict):
        return key if key in node else None
    if isinstance(node, list):
        for i, x in enumerate(node):
            if isinstance(x, dict) and key in (x.get("k"), x.get("id"), x.get("name"), x.get("field")):
                return i
        if key.isdigit() and int(key) < len(node):
            return int(key)
    return None


_NOTHING = object()


def get(path, default=_NOTHING):
    doc, keys = split(path)
    if "." in doc and not item(*doc.split(".", 1)):
        raise ConfigError(f"There is no {doc.replace('.', ' ', 1)}. python tools/config.py list shows them all.")
    node = item(*doc.split(".", 1)) if "." in doc else full(doc)
    for k in keys:
        i = _find(node, k)
        if i is None:
            if default is not _NOTHING:
                return default
            has = [str(x) for x in node] if isinstance(node, dict) else \
                  [str(x.get("k") or x.get("id") or x.get("name") or n) if isinstance(x, dict) else str(n) for n, x in enumerate(node)] \
                if isinstance(node, list) else []
            raise ConfigError(f"There is no setting '{path}': '{k}' was not found" + (f". It has: {', '.join(has[:30])}." if has else "."))
        node = node[i]
    return node


def cfg(part):
    """One part (resume, pipeline, ...) with the person's changes on top. A copy: change it as you like."""
    if part not in PARTS:
        raise ConfigError(f"There is no part '{part}'. Parts: {', '.join(PARTS)}.")
    return full(part)


def changed(doc):
    """What is changed in a document ("resume", "prompt.humanise"), {} when nothing is."""
    return saved().get(doc) or {}


def is_changed(path):
    """Did the person change this value? is_changed("resume.page")"""
    doc, keys = split(path)
    node = saved().get(doc)
    for k in keys:
        if not isinstance(node, dict) or node.get(k) is None:
            return False
        node = node[k]
    return node is not None


def item(kind, iid):
    """A prompt, agent or skill with its changes. custom = made by the person, changed = differs from the default."""
    if kind not in KINDS:
        raise ConfigError(f"'{kind}' is not one of {', '.join(KINDS)}.")
    iid = str(iid).removesuffix(".md")
    iid = "resume" if kind == "prompt" and iid == "resume_prompt" else iid
    doc = f"{kind}.{iid}"
    base, ch = _default(doc) if DOC.match(doc) else None, saved(True).get(doc)
    if not base and not ch:
        return None
    x = over(base or {}, ch)
    return {**x, "id": iid, "name": x.get("name") or iid.replace("-", " ").replace("_", " ").capitalize(), "note": x.get("note", ""),
            "text": x.get("text", ""), "on": x.get("on") is not False, "custom": not base, "changed": bool(ch)}


def items(kind):
    known = list(defaults()[kind])
    mine = sorted(k.split(".", 1)[1] for k in saved() if k.startswith(kind + ".") and k.split(".", 1)[1] not in known)
    return [x for x in (item(kind, i) for i in [*known, *mine]) if x]


def prompt(pid):
    x = item("prompt", pid)
    if not x:
        raise ConfigError(f"There is no prompt '{pid}'. Prompts: {', '.join(p['id'] for p in items('prompt'))}.")
    return x["text"]


# ------------------------------------------- the candidate, with the changes --
def pretty_name(name):
    """NORA BYRNE -> Nora Byrne; a name that is not all capitals stays as it is (pfName in the page)."""
    return " ".join("-".join(p[:1].upper() + p[1:].lower() for p in w.split("-")) for w in name.split()) if name.isupper() else name


def display_name():
    return (cfg("profile").get("name") or "").upper() if is_changed("profile.name") else module("profile").display_name()


def author():
    return pretty_name(cfg("profile").get("name") or "") if is_changed("profile.name") else module("profile").author()


def file_prefix():
    if not is_changed("profile.prefix"):
        return module("profile").file_prefix()
    return re.sub(r"[^\w-]+", "-", cfg("profile").get("prefix") or "").replace("_", "-").strip("-") or module("profile").file_prefix()


def contact_line():
    """The line under the name. As in profile/candidate.json until the person changes it, its order or the sign between."""
    if not any(is_changed(p) for p in ("profile.contact", "resume.contact", "resume.contact_sep")):
        return module("profile").contact_line()
    r, val = cfg("resume"), {}
    for i in cfg("profile").get("contact") or []:
        if isinstance(i, dict) and str(i.get("value") or "").strip():
            val.setdefault(i.get("field"), str(i["value"]).strip())
    return str(r.get("contact_sep") or "  |  ").join(val[k] for k in r.get("contact") or [] if k in val)


def limits():
    """{"pages": 2, "ats": 85, "aim": 90, "keywords": 95}: what a resume must reach."""
    std, out = defaults()["parts"]["resume"]["limits"], {}
    for k, d in std.items():
        v = cfg("resume")["limits"].get(k)
        out[k] = v if isinstance(v, (int, float)) and not isinstance(v, bool) else d
    return out


# ------------------------------------------------------ stages, sites, apps --
def follow_days():
    """Days after applying when a follow-up is due (1 to 60)."""
    try:
        return min(60, max(1, round(float(cfg("pipeline").get("follow_days")))))
    except (TypeError, ValueError):
        return 7


def columns():
    return [c for c in cfg("pipeline").get("columns") or [] if isinstance(c, dict) and c.get("k")]


def own_stage(key):
    """The column of a stage the person added on the board (it sits on top of a main stage, its base), else None."""
    return next((c for c in columns() if c["k"] == key and c.get("base")), None)


def column_of(app):
    """The board column of an application. An own stage (board_stage) counts only while its main stage is still the status."""
    st, own = app.get("status") or "shortlisted", app.get("board_stage")
    cols = columns()
    hit = next((c for c in cols if own and c["k"] == own and c.get("base") == st), None)
    key = "closed" if st in ("dropped", "skipped") else st
    return hit or next((c for c in cols if c["k"] == key), None) or {"k": key, "l": key.capitalize()}


def sites(all_=False):
    """Job sites that are switched on, in the person's order."""
    return [s for s in cfg("sources").get("sites") or [] if isinstance(s, dict) and s.get("id") and (all_ or s.get("on"))]


def site_on(sid):
    return any(s["id"] == sid for s in sites())


def connections():
    return [c for c in cfg("connections").get("list") or [] if isinstance(c, dict) and c.get("id")]


# -------------------------------------------------------- secrets stay out --
_SECRET = re.compile(r"(?:^|\s)(?:sk-|sk_|pk_|rk_|pat-|pat[A-Za-z0-9]{14}\.|secret_|ntn_|xox[a-z]-|gh[pousr]_|github_pat_|glpat-|eyJ[\w-]{8,}|"
                     r"AIza|ya29\.|shpat_|AKIA[A-Z0-9]{8}|Bearer\s)")
KEY_NAME = re.compile(r"[A-Z][A-Z0-9_]{1,59}\Z")


def is_token(v):
    """Surely a key or token: it starts like one of a well-known service, or it is very long. Web addresses are fine (a
    webhook address is private, but needed)."""
    v = str(v or "").strip()
    return not re.match(r"https?://", v) and bool(_SECRET.search(v) or (len(v) > 70 and not re.search(r"\s", v)))


def looks_secret(v):
    """Rather a key than the name of a variable? For the field key_env only: model names look like keys to this rule."""
    v = str(v or "").strip()
    if is_token(v):
        return True
    named = re.match(r"[A-Za-z]{2,}(?:[_\s-](?:[A-Za-z]+|\d{1,4}))*\Z", v)
    return len(v) >= 16 and not named and not re.match(r"https?://", v) and bool(re.match(r"\S*[A-Za-z]\S*\Z", v) and re.search(r"\d", v))


def _secrets(doc, body):
    """Places of `body` where something looks like a key: [(where, holder, field)]."""
    out = []
    if doc == "ai" and isinstance(body.get("runner"), dict):
        out += [(f"ai.runner.{k}", body["runner"], k) for k, bad in (("key_env", looks_secret), ("model", is_token)) if bad(body["runner"].get(k))]
    for c in (body.get("list") or []) if doc == "connections" and isinstance(body.get("list"), list) else []:
        if isinstance(c, dict):
            who = f"connections.{c.get('id') or '?'}"
            if looks_secret(c.get("key_env")):
                out.append((f"{who}.key_env", c, "key_env"))
            opts = c.get("opts") if isinstance(c.get("opts"), dict) else {}
            out += [(f"{who}.{k}", opts, k) for k, v in opts.items() if is_token(v)]
    return out


# ------------------------------------------------------------------- write --
def _refuse_keys(doc, body):
    for where, *_ in _secrets(doc, body):
        raise ConfigError(f"Not saved: {where} looks like a key. Never save a key, only the NAME of the environment variable that holds it.")


def _refuse_shared(doc):
    if client() != "me" and not OWN.match(doc):
        raise ConfigError(f"{doc} is the same for everybody. Change it without --client.")


def save(doc, body):
    """Keep the changes of one document (None = back to the default). Returns the differences that were saved."""
    _refuse_shared(doc)
    base = _base(doc) or {}
    ch = diff(base, over(base, body)) if body else None
    _refuse_keys(doc, ch or {})
    path = own_path()
    docs = _read_docs(path)
    if ch:
        docs[doc] = ch
    else:
        docs.pop(doc, None)
    write_json(path, docs)
    return ch


def put(path, value):
    """Change one value ("resume.size.body"); None = back to the default. Returns the document's differences."""
    doc, keys = split(path)
    _refuse_shared(doc)
    base = _base(doc) or {}
    before, now = over(base, _own(doc)), over(base, _own(doc))
    if not before and value is None:
        raise ConfigError(f"There is no {doc.replace('.', ' ', 1)}.")
    if not keys:
        if value is None:
            return save(doc, None)
        if not isinstance(value, dict):
            raise ConfigError(f"'{path}' is a group of values. Name one of them, for example {path}.{next(iter(now), 'text')}.")
        apply(now, value, base)
    else:
        node, std = now, base  # the place to change, and the same place in the defaults
        for k in keys[:-1]:
            i, d = _find(node, k), _find(std, k)
            if i is None and isinstance(node, dict):
                node[k], i = {}, k  # the check below refuses names ApplyJet does not know
            if i is None or not isinstance(node[i], (dict, list)):
                raise ConfigError(f"There is no setting '{path}'.")
            node, std = node[i], std[d] if d is not None else {}
        i, d = _find(node, keys[-1]), _find(std, keys[-1])
        if i is None and not isinstance(node, dict):
            raise ConfigError(f"There is no setting '{path}'.")
        at = keys[-1] if i is None else i
        if value is not None:
            node[at] = value
        elif d is not None:
            node[at] = copy.deepcopy(std[d])
        elif i is not None:
            del node[i]
    if doc == "resume" and value is not None and keys == ["template"]:  # a template is a set of values, as in the page
        apply(now, module("docstyle").template(value), base)
    _refuse_keys(doc, now)
    old = problems({doc: before})
    bad = [p for p in problems({doc: now}) if p not in old]
    if bad:
        raise ConfigError("Not saved. " + " ".join(bad))
    return save(doc, diff(base, now))


def _own(doc):
    shared, own = _layers()
    return (shared if own_path() == shared_path() else own).get(doc)


def pull(source):
    """Take over the dashboard's settings. Returns {"saved": [...], "dropped": [...], "unknown": [...], "path": ...}."""
    docs, unknown = take(source, "config")
    dropped, out = [], {}
    for doc, body in docs.items():
        for where, holder, field in _secrets(doc, body):
            holder[field] = ""
            dropped.append(where)
        ch = diff(_base(doc) or {}, over(_base(doc) or {}, body))
        if ch:
            out[doc] = ch
    write_json(own_path(), out)
    return {"saved": sorted(out), "dropped": dropped, "unknown": unknown, "path": own_path()}


def backup():
    return {"app": "ApplyJet", "kind": "setup", "version": 1, **({} if client() == "me" else {"client": client()}),
            "saved": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"), "config": saved() if client() == "me" else _layers()[1]}


# ------------------------------------------------------------------- check --
_TYPES = {"object": (dict, "a group of values"), "array": (list, "a list"), "string": (str, "text"), "boolean": (bool, "true or false"),
          "null": (type(None), "empty"), "number": ((int, float), "a number"), "integer": ((int, float), "a whole number")}


def _is(value, kind):
    number = kind in ("number", "integer")
    return isinstance(value, _TYPES[kind][0]) and not (number and (isinstance(value, bool) or (kind == "integer" and value != int(value))))


def _rule(rule, root):
    return {**root["definitions"][rule["$ref"].rsplit("/", 1)[1]], **{k: v for k, v in rule.items() if k != "$ref"}} if "$ref" in rule else rule


def validate(value, schema, where="", root=None):
    """The part of JSON Schema that config/schema.json uses. Returns problems in plain words."""
    root = root or schema
    schema = _rule(schema, root)
    out, types = [], schema.get("type") or []
    types = [types] if isinstance(types, str) else types
    if types and not any(_is(value, t) for t in types):
        return [f"{where}: {_short(value)} is not {' or '.join(_TYPES[t][1] for t in types)}."]
    if "enum" in schema and not any(same(value, e) for e in schema["enum"]):
        out.append(f"{where}: {_short(value)} is not one of {', '.join(_short(e) for e in schema['enum'])}.")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value < schema.get("minimum", value):
            out.append(f"{where}: {value:g} is less than {schema['minimum']:g}.")
        if value > schema.get("maximum", value):
            out.append(f"{where}: {value:g} is more than {schema['maximum']:g}.")
    if isinstance(value, str):
        if len(value) > schema.get("maxLength", len(value)):
            out.append(f"{where}: is longer than {schema['maxLength']} characters.")
        if len(value) < schema.get("minLength", 0):
            out.append(f"{where}: is empty.")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{where}: {_short(value)} is not {schema.get('means', 'in the right form')}.")
    if isinstance(value, list):
        if len(value) > schema.get("maxItems", len(value)):
            out.append(f"{where}: has {len(value)} entries, the most is {schema['maxItems']}.")
        for i, x in enumerate(value):
            name = next((str(x[k]) for k in ("k", "id", "name", "field") if isinstance(x, dict) and x.get(k)), i)
            out += validate(x, schema.get("items") or {}, f"{where}.{name}", root)
    if isinstance(value, dict):
        out += [f"{where}: '{k}' is missing." for k in schema.get("required", []) if k not in value]
        props, extra = schema.get("properties", {}), schema.get("additionalProperties", True)
        for k, v in value.items():
            here = f"{where}.{k}" if where else str(k)
            if k in props:
                out += validate(v, props[k], here, root)
            elif extra is False:
                out.append(f"{here}: is not a setting ApplyJet knows.")
            elif isinstance(extra, dict):
                out += validate(v, extra, here, root)
    return out


def _short(v):
    if isinstance(v, str) and looks_secret(v):
        return "(something that looks like a key, not shown)"
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return f"'{s[:40]}...'" if len(s) > 43 else f"'{s}'" if isinstance(v, str) else s


def schema():
    if "schema" not in _memo:
        _memo["schema"] = read_json(os.path.join(ROOT, "config", "schema.json"), "schema")
    return _memo["schema"]


def problems(docs=None):
    """What is wrong with the settings: {document id: full value}, default = everything as it is used now."""
    if docs is None:
        docs = {p: over(_default(p), saved().get(p)) for p in PARTS}
        docs.update({f"{k}.{x['id']}": over(_default(f"{k}.{x['id']}") or {}, saved().get(f"{k}.{x['id']}")) for k in KINDS for x in items(k)})
    S, out = schema(), []
    for doc, v in docs.items():
        kind = doc.split(".")[0]
        out += validate(v, S["properties"][doc] if doc in PARTS else S["definitions"]["item"], doc, S)
        if kind in KINDS and isinstance(v, dict) and not str(v.get("text") or "").strip():
            out.append(f"{doc}: has no text.")
        out += _logic(doc, v) if isinstance(v, dict) else []
        out += [f"{w}: looks like a key. Only the NAME of an environment variable belongs here." for w, *_ in _secrets(doc, v if isinstance(v, dict) else {})]
    return out


def _logic(doc, v):
    """Rules between values, which a schema cannot say."""
    out, dup = [], lambda xs: sorted({x for x in xs if xs.count(x) > 1})
    rows = lambda k: [x for x in v.get(k) or [] if isinstance(x, dict)] if isinstance(v.get(k), list) else []
    if doc == "pipeline":
        keys = [c.get("k") for c in rows("columns")]
        out += [f"pipeline.columns: '{k}' is there twice." for k in dup([str(k) for k in keys])]
        out += [f"pipeline.columns: the main stage '{k}' is missing." for k in CORE[:7] if k not in keys]
        out += [f"pipeline.columns.{c.get('k')}: needs a main stage (base)." for c in rows("columns") if c.get("k") not in CORE and not c.get("base")]
        out += [f"pipeline.fields: '{k}' is there twice." for k in dup([str(f.get('k')) for f in rows("fields")])]
    if doc == "resume":
        out += [f"resume.sections: '{k}' is there twice." for k in dup([str(s.get("k")) for s in rows("sections")])]
        for k in ("file_name", "letter_name"):
            if isinstance(v.get(k), str) and "{code}" not in v[k] and "{company}" not in v[k]:
                out.append(f"resume.{k}: needs {{code}} or {{company}}, else one file overwrites the other.")
        if v.get("file_name") and v.get("file_name") == v.get("letter_name"):
            out.append("resume.letter_name: is the same as file_name, so a letter would overwrite its resume.")
    if doc == "sources":
        out += [f"sources.sites: '{k}' is there twice." for k in dup([str(s.get("id")) for s in rows("sites")])]
        out += [f"sources.sites.{s.get('id')}: has no address." for s in rows("sites") if s.get("kind") == "web" and not s.get("domain")]
    if doc == "ai":
        r = v.get("runner") if isinstance(v.get("runner"), dict) else {}
        if r.get("provider") == "compatible" and not r.get("base_url"):
            out.append("ai.runner: an AI that works like OpenAI's needs its address (base_url).")
    if doc == "connections":
        known = {p["id"]: p for p in presets()}
        out += [f"connections.list: '{k}' is there twice." for k in dup([str(c.get("id")) for c in rows("list")])]
        for c in rows("list"):
            p = known.get(c.get("preset") or c.get("id"))
            if not p:
                out.append(f"connections.{c.get('id')}: there is no app '{c.get('preset') or c.get('id')}' in config/crm_presets.json.")
            elif c.get("on"):
                opts = c.get("opts") if isinstance(c.get("opts"), dict) else {}
                miss = [n["l"] for n in p.get("needs") or [] if not n.get("optional") and not str(opts.get(n["k"], n.get("d")) or "").strip()]
                if miss:
                    out.append(f"connections.{c.get('id')}: is on, but these are not filled in: {', '.join(miss)}.")
    return out


# ------------------------------------------------------------------- brief --
def _leaves(node, where=""):
    """[(place, value)] of a set of changes. A list counts as one value."""
    if isinstance(node, dict) and node:
        return [x for k, v in node.items() for x in _leaves(v, f"{where}.{k}" if where else k)]
    return [(where, node)]


def _say(v, n=70):
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, list):
        v = ", ".join(str(next((x[k] for k in ("l", "name", "value", "k", "id") if x.get(k)), "?") if isinstance(x, dict) else x) for x in v) or "none"
    s = " ".join((json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else str(v)).split())
    return s if len(s) <= n else s[:n - 3].rstrip() + "..."


def key_state(name):
    return "no key needed" if not name else f"key {name} is set" if os.environ.get(name) else f"key {name} is NOT set"


def brief():
    """Everything an AI needs to know at the start of a run, as lines."""
    ch, path = saved(), own_path()
    L = [f"ApplyJet settings for {pretty_name(cfg('profile').get('name') or '') or 'nobody yet (fill in profile/candidate.json)'}"
         + (f" (client {client()})" if client() != "me" else "")]
    if os.path.exists(path):
        when = dt.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M")
        L.append(f"From the dashboard, saved {when}: {len(ch) or 'no'} part{'s' if len(ch) != 1 else ''} changed.")
    else:
        L.append("No copy of the dashboard's settings here, so everything is as the defaults say. Can you read the dashboard?")
        L.append(f"Save its collection \"config\" as JSON, run: python tools/config.py pull <file>{flag()}, then read this again.")
    parts = [p for p in PARTS if p in ch]
    if parts:
        L += ["", "CHANGED BY THE CANDIDATE (this wins over what the docs say)"]
        for p in parts:
            rows = [f"{k}: {_say(v)}" for k, v in _leaves(ch[p])]
            L.append(f"  {p}: " + "; ".join(rows[:6]) + (f"; and {len(rows) - 6} more (config.py get {p})" if len(rows) > 6 else ""))
        if "facts" in ch.get("profile", {}):
            L.append(f"  The fact sheet was changed: read python tools/config.py facts{flag()}, not only profile/facts.md.")
    own = {k: [x for x in items(k) if x["changed"]] for k in KINDS}
    off = [x["id"] for x in own["agent"] if not x["on"]]
    off_s = [x["id"] for k in ("skill", "prompt") for x in own[k] if not x["on"]]
    L += ["", "INSTRUCTIONS (never read prompts/*.md or .claude/ directly: these commands give the text with the changes)",
          f"  python tools/config.py prompt <id>{flag()}   agent <id>   skill <id>",
          f"  Prompts: {', '.join(p['id'] for p in items('prompt'))}"]
    L.append("  Agents that are OFF, skip their step: " + (", ".join(off) or "none"))
    if off_s:
        L.append("  Also off: " + ", ".join(off_s))
    texts = [f"{k} {x['id']}{' (new)' if x['custom'] else ''}" for k in KINDS for x in own[k] if x["on"] and (x["custom"] or "text" in ch.get(f"{k}.{x['id']}", {}))]
    if texts:
        L.append("  Changed text: " + ", ".join(texts[:14]) + (f" and {len(texts) - 14} more" if len(texts) > 14 else ""))
    r, lim = cfg("resume"), limits()
    show = [s["l"] for s in r["sections"] if s.get("on") is not False]
    L += ["", "RESUME", f"  Must reach: {lim['pages']:g} page{'s' if lim['pages'] != 1 else ''} at most, ATS Hound {lim['ats']:g} (aim {lim['aim']:g}), keywords {lim['keywords']:g}%",
          f"  Look: {r['template']}, {r['font']} {r['size']['body']:g}, {r['page']}. The builders do this by themselves: write plain Markdown.",
          "  Sections: " + ", ".join(show) + (f". Leave out: {', '.join(s['l'] for s in r['sections'] if s.get('on') is False)}" if len(show) < len(r["sections"]) else "")]
    cols, fields = columns(), [f for f in cfg("pipeline").get("fields") or [] if isinstance(f, dict)]
    L += ["", "STAGES", "  " + ", ".join(f"{c.get('l') or c['k']}" + (f" (own stage: status {c['base']}, board_stage {c['k']})" if c.get("base") else "") for c in cols if not c.get("off"))]
    if fields:
        L.append("  Own fields (field custom of an application): " + ", ".join(f"{f.get('k')} = {f.get('l')}" for f in fields[:12]))
    L.append(f"  Follow up {follow_days()} day{'s' if follow_days() != 1 else ''} after applying.")
    L += ["", "WHERE TO LOOK FOR JOBS (only these)"]
    L += [f"  {s.get('l')}: " + ("the Indeed connector" if s.get("kind") == "indeed" else "its open list, for remote jobs only" if s.get("kind") == "feed" else f"search site:{s.get('domain')}") for s in sites()[:12]] or ["  Every site is off: do not search for jobs."]
    if any(site_on(s) for s in ("linkedin", "greenhouse", "ashby", "lever")):
        L.append(f"  python tools/applyjet.py find{flag()} searches LinkedIn, Greenhouse, Ashby and Lever itself, where they can be reached from here.")
    L += ["", "AI AND APPS"]
    run = cfg("ai").get("runner") or {}
    L.append("  tools/ai.py: " + (f"{run['provider']}{' ' + run['model'] if run.get('model') else ''}, {key_state(run.get('key_env'))}" if run.get("provider") else "not set (you are the AI)"))
    conns = connections()
    for c in conns[:8]:
        L.append(f"  {c.get('l') or c['id']}: " + (f"on, {key_state(c.get('key_env'))}. After a run: python tools/connect.py --only {c['id']} --send{flag()}" if c.get("on") else "off"))
    if not conns:
        L.append("  No CRM is connected.")
    L += ["", "SCHEDULE"] + ["  " + x for x in _schedule_lines()]
    bad = problems()
    if bad:
        L += ["", f"PROBLEMS ({len(bad)}): python tools/config.py check"] + ["  " + p for p in bad[:4]]
    return L


def _schedule_lines():
    try:
        return module("run_schedule").brief_lines()
    except (Exception, SystemExit) as e:  # noqa: BLE001  the brief is still useful without this part
        return [f"could not be read ({e}): python tools/applyjet.py schedule"]


def facts():
    """Everything that may be used as a fact: profile/facts.md, and the fact sheet when the person changed it in the dashboard."""
    path = module("profile").path("facts.md")
    text = _text(path).strip() if os.path.exists(path) else f"(there is no {path})"
    p = cfg("profile")
    if is_changed("profile.facts") and module("profile").placeholders("facts.md", text):
        text = "# Facts from the dashboard (facts.md is not filled in yet)\n\n" + p["facts"].strip()  # template text is no fact
    elif is_changed("profile.facts"):
        text += "\n\n## Fact sheet from the dashboard (written by the candidate later, so it wins where the two differ)\n\n" + p["facts"].strip()
    if str(p.get("rules") or "").strip():
        text += "\n\n## Rules the candidate set\n\n" + p["rules"].strip()
    return text


# ----------------------------------------------------------------- command --
def _value(text):
    """A value typed on the command line: JSON when it is JSON, @file for the text of a file, else plain text."""
    if text.startswith("@"):
        return read_file(text[1:]).strip()
    try:
        return json.loads(text)
    except ValueError:
        return text


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    both = argparse.ArgumentParser(add_help=False)
    both.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="machine-readable output")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    sub, cmds = ap.add_subparsers(dest="cmd", required=True), {}
    for name, text, args in (
            ("brief", "what an AI must know at the start of a run", ()), ("list", "all settings, prompts, agents, skills", ()),
            ("get", "one value", ("path",)), ("set", "change one value", ("path", "value")), ("reset", "back to the default", ("path",)),
            ("prompt", "final text of a prompt", ("id",)), ("agent", "final instructions of an agent", ("id",)),
            ("skill", "final text of a skill", ("id",)), ("facts", "all facts about the candidate", ()),
            ("pull", "take over the dashboard's settings", ("file",)), ("import", "same as pull", ("file",)),
            ("export", "the changes as a backup file", ()), ("check", "are the settings right?", ())):
        cmds[name] = sub.add_parser(name, help=text, parents=[both])
        for a in args:
            cmds[name].add_argument(a)
        add_client(cmds[name])
    cmds["export"].add_argument("--out", help="write to this file")
    cmds["reset"].add_argument("--yes", action="store_true", help="needed for: reset all")
    a = ap.parse_args(argv)
    show = lambda o: print(json.dumps(o, ensure_ascii=False, indent=1))

    if a.cmd == "brief":
        lines = brief()
        show({"client": client(), "changed": saved(), "off": [x["id"] for x in items("agent") if not x["on"]], "limits": limits(),
              "sites": sites(), "columns": columns(), "follow_days": follow_days(), "problems": problems(), "text": lines}) if a.json else print("\n".join(lines))
    elif a.cmd == "get":
        v = get(a.path)
        show(v) if a.json or not isinstance(v, str) else print(v)
    elif a.cmd in ("set", "reset"):
        if a.cmd == "reset" and a.path == "all":
            if not a.yes:
                raise ConfigError("This puts every setting back to its default. Add --yes if you mean it.")
            write_json(own_path(), {})
            return show({"ok": True, "changed": {}}) if a.json else print("Everything is back to the defaults (here; the dashboard keeps its own copy).")
        doc = split(a.path)[0]
        put(a.path, None if a.cmd == "reset" else _value(a.value))
        now = saved().get(doc)
        if a.json:
            return show({"ok": True, "document": doc, "changes": now or {}})
        print(f"{a.path} is now {_say(get(a.path, None), 200)}" if a.cmd == "set" else f"{a.path} is back to the default")
        print(f"In the dashboard: collection {'config' if client() == 'me' else f'clients/{client()}/config'}, document {doc}: " + (json.dumps(now, ensure_ascii=False)[:600] if now else "delete it"))
    elif a.cmd in KINDS:
        x = item(a.cmd, a.id)
        if not x:
            raise ConfigError(f"There is no {a.cmd} '{a.id}'. There are: {', '.join(i['id'] for i in items(a.cmd))}.")
        if a.json:
            return show(x)
        if not x["on"]:
            print(f"The {a.cmd} {x['id']} is OFF in the dashboard (Customize). Do not use it: skip its step.")
        else:
            print(x["text"])
    elif a.cmd == "facts":
        show({"text": facts()}) if a.json else print(facts())
    elif a.cmd == "list":
        rows = [(p, "changed: " + ", ".join(k for k, _ in _leaves(saved()[p]))[:90] if p in saved() else "") for p in PARTS]
        its = {k: items(k) for k in KINDS}
        if a.json:
            return show({"settings": {p: saved().get(p) or {} for p in PARTS}, **{k + "s": [{i: x[i] for i in ("id", "name", "on", "custom", "changed")} for x in v] for k, v in its.items()}})
        for k, v in its.items():
            rows += [(None, f"{k.capitalize()}s (python tools/config.py {k} <id>)")]
            rows += [(x["id"], "OFF" if not x["on"] else "own" if x["custom"] else "changed" if x["changed"] else "") for x in v]
        print("Settings (python tools/config.py get <name>)")
        print("\n".join(t if n is None else f"  {n:<21} {t}".rstrip() for n, t in rows))
    elif a.cmd in ("pull", "import"):
        r = pull(a.file)
        if a.json:
            return show({"ok": True, **r})
        print(f"Saved {rel(r['path'])}: " + (", ".join(r["saved"]) if r["saved"] else "nothing is changed, so all defaults are used"))
        for w in r["dropped"]:
            print(f"WARNING: {w} held something that looks like a key. It was left out. Put the NAME of the variable there, and make a new key: this one was in the dashboard.")
        if r["unknown"]:
            print("Left out (unknown, the same for everybody, or somebody else's): " + ", ".join(r["unknown"][:10]))
        bad = problems()
        print("\n".join(["PROBLEM: " + p for p in bad] + ["Where the form is wrong, the standard is used."] * bool(bad)), end="\n" if bad else "")
    elif a.cmd == "export":
        data = backup()
        private = [c.get("l") or c["id"] for c in (data["config"].get("connections") or {}).get("list") or [] if isinstance(c, dict) and (c.get("opts") or {}).get("url")]
        if private:
            print(f"Keep this file to yourself: it has the private address of {', '.join(private)}.", file=sys.stderr)
        if a.out:
            out = find(a.out, new=True)
            write_json(out, data)
            return show({"ok": True, "file": rel(out)}) if a.json else print(f"Saved {rel(out)}")
        show(data)
    elif a.cmd == "check":
        bad = problems()
        if a.json:
            show({"ok": not bad, "problems": bad})
        else:
            print("\n".join(["PROBLEM: " + p for p in bad] + [f"SETTINGS CHECK: {'FAIL' if bad else 'OK'} ({len(saved())} changed)"]))
        return 1 if bad else 0
    return 0


env_file()
if __name__ == "__main__":
    sys.exit(main() or 0)

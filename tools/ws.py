"""Workspaces: who we work for right now, and where the files of that person are.

  import ws
  ws.CODE                                  the repo folder: tools, prompts, config, skills (shared by all clients)
  ws.client()                              current client: --client on the command line, else APPLYJET_CLIENT, else "me"
  ws.root("nora")                          the folder clients/nora ("me", the owner, has the repo folder itself)
  ws.path("data", "applications.json")     a file of the current client (cid="nora": of that one); never outside the folder
  ws.find("resumes/Nora-Byrne-Acme.docx")  a file named on the command line: the client's folder first, never another client's
                                           (new=True: a file that will be written)
  ws.rel(path)                             the short name to print or to save in the data
  ws.add_arg(parser)                       adds --client to a tool (ws.args(): the command line without it, for tools with no parser)
  ws.use("nora")                           this process and everything it starts now work for nora
  with ws.acting("nora"): ...              the same for a few lines, for tools that go through several clients
  ws.env("nora")                           the environment for one child process that works for nora
  ws.record("nora")                        the client's record: name, email, status, dates ... (ws.records(): everybody's)
  ws.why_not(record)                       why no new work may start for this client today, "" when all is well
  ws.create("nora", "Nora Byrne", ...)     a new folder from profile.template
  ws.ids()                                 every client that has a folder
  ws.limit("parallel")                     a limit for many clients at once: LIMITS, or "clients" in config/applyjet.json; how many at the
                                           same time is set on the dashboard's page Clients
  ws.example("demo-nora")                  True for a made-up client (demo-...). Their folders are in git, a real person's never

  python tools/ws.py [--client nora] [--json]      show who and where

A client's folder has the same shape as the repo: profile/ data/ jobs/ resumes_md/ resumes/ reports/, plus client.json.
All of them are in clients/, or in the folder named by APPLYJET_CLIENTS (for example on another disk).
APPLYJET_PROFILE, APPLYJET_DATA and the others in MOVED move files of the owner only. A client without a file has none:
nothing falls back to the owner's.

Tools that read paths when they are imported (tracker.py for example) need this first:  ws.use(ws.client())
"""
import argparse, contextlib, datetime as dt, functools, json, os, random, re, shutil, sys, threading, time, unicodedata

CODE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ME = "me"
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
DEVICES = {"con", "prn", "aux", "nul"} | {f"{d}{n}" for d in ("com", "lpt") for n in range(10)}  # Windows opens these as devices
FOLDERS = ("profile", "data/settings", "jobs", "resumes_md", "resumes", "reports")
PERSONAL = {"profile", "data", "jobs", "resumes_md", "resumes", "reports", "exports"}  # folders of the owner in the repo
LIMITS = {  # what: (default, lowest, highest)
    "parallel": (4, 1, 8),       # clients worked on at the same time
    "daily_cap": (12, 1, 50),    # applications for one client on one day, whatever the schedule says
    "same_job": (2, 1, 20),      # our clients at the same job at the same time
}
MOVED = {  # the owner may keep these somewhere else (the tests do); for a client they always point into the client's folder
    "APPLYJET_PROFILE": "profile",
    "APPLYJET_DATA": "data/applications.json",
    "APPLYJET_JOBS": "jobs",
    "APPLYJET_SCHEDULE": "data/settings/schedule.json",
    "APPLYJET_SCORES": "data/scores.csv",
    "APPLYJET_REPORTS": "reports",
    "APPLYJET_CONFIRM_DIR": "data/confirmations",
}
_LETTERS = str.maketrans({"ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "đ": "d", "Đ": "D", "ı": "i", "ß": "ss", "æ": "ae", "Æ": "Ae",
                          "œ": "oe", "Œ": "Oe", "þ": "th", "Þ": "Th", "ð": "d", "Ð": "D"})
_now = None    # set by use()
_told = None   # the client that client() has named before: paths may have been made for it
_owner = {}    # the owner's own values of MOVED while use() works for a client


class WsError(SystemExit):
    """A mistake in plain words. A tool that does not catch it prints the sentence and stops with exit code 1; it is not an
    ordinary Exception, so a careless "except Exception" can never swallow a refused path and carry on."""


# ------------------------------------------------------------------- who --
def check_id(cid):
    """The id if it is a good one: short, small letters, digits and hyphens, and a folder name on every computer."""
    cid = str(cid)
    if not ID.fullmatch(cid):
        raise WsError(f"'{cid[:60]}' is not a client id. Use 1 to 40 small letters, digits and hyphens, for example nora-byrne.")
    if cid in DEVICES or cid == "all":
        raise WsError(f"'{cid}' cannot be a client id: " +
                      ("it means every client." if cid == "all" else "Windows keeps this name for itself."))
    return cid


def _typed():
    """The value of --client on the command line, None without one. What follows a bare "--" belongs to another program."""
    for i, a in enumerate(sys.argv[1:], 1):
        if a == "--":
            break
        if a == "--client":
            return sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
        if a.startswith("--client="):
            return a[len("--client="):]
    return None


def args():
    """sys.argv without the program name and without --client <id>."""
    a, out, skip = sys.argv[1:], [], False
    for i, x in enumerate(a):
        if x == "--":
            return out + a[i:]
        if skip or x == "--client" or x.startswith("--client="):
            skip = x == "--client" and not skip
        else:
            out.append(x)
    return out


def client():
    """Who we work for. An empty --client is a mistake (a variable without a value), never the owner."""
    global _told
    if _now:
        return _now
    typed = _typed()
    if typed is not None and not typed.strip():
        raise WsError("--client needs the id of a client, for example --client nora.")
    cid = check_id((typed or os.environ.get("APPLYJET_CLIENT") or ME).strip())
    if cid not in (ME, _told) and not os.path.isdir(root(cid)):
        raise _unknown(cid)
    _told = cid
    return cid


def _unknown(cid):
    return WsError(f"There is no client '{cid}'. See python tools/clients.py list, or add one: python tools/clients.py add {cid} --name \"First Last\"")


class _ClientArg(argparse.Action):
    def __call__(self, parser, ns, value, option=None):
        value = check_id(value)
        if (_now or _told or value) != value:  # shortened to --cl: argparse knows it, but this run has begun for someone else
            parser.error(f"write --client in full; this run already works for {_now or _told}")
        use(value)
        setattr(ns, self.dest, value)


def add_arg(parser):
    """--client for a tool's parser. Without it: APPLYJET_CLIENT, else the owner."""
    parser.add_argument("--client", action=_ClientArg, default=argparse.SUPPRESS, metavar="ID",
                        help="work for this client (default: APPLYJET_CLIENT, else the owner)")
    return parser


def env(cid):
    """The environment for a child process that works for this client only."""
    cid = check_id(cid)
    e = {k: v for k, v in os.environ.items() if k not in MOVED}
    e["APPLYJET_CLIENT"] = cid
    e.update(_owner_values() if cid == ME else {var: path(where, cid=cid) for var, where in MOVED.items()})
    return e


def use(cid):
    """Work for this client from now on, in this process and in every process it starts."""
    global _now, _told, _owner
    mine, e = _owner_values(), env(cid)
    for var in [*MOVED, "APPLYJET_CLIENT"]:
        if var in e:
            os.environ[var] = e[var]
        else:
            os.environ.pop(var, None)
    _now, _owner = e["APPLYJET_CLIENT"], mine
    _told = _now
    return _now


_ONE = threading.RLock()  # acting() counts for the whole process: two threads with two clients take turns, or one would get the other's files


@contextlib.contextmanager
def acting(cid):
    """Work for this client inside a with block. Afterwards everything is as it was before."""
    with _ONE:
        yield from _acting(cid)


def _acting(cid):
    global _now, _told, _owner
    before = {v: os.environ.get(v) for v in [*MOVED, "APPLYJET_CLIENT"]}, (_now, _told, _owner)
    use(cid)
    try:
        yield cid
    finally:
        for var, value in before[0].items():
            if value is None:
                os.environ.pop(var, None)
            else:
                os.environ[var] = value
        _now, _told, _owner = before[1]


def _owner_values():
    """MOVED as the owner set it (the profile folder may be named from the repo folder). A value inside clients/ is never the
    owner's: it came from use() in the process that started this one, or somebody set it by hand, which is refused."""
    if _now and _now != ME:
        return dict(_owner)
    mine = {v: os.environ[v] for v in MOVED if os.environ.get(v)}
    if "APPLYJET_PROFILE" in mine:
        mine["APPLYJET_PROFILE"] = os.path.join(CODE, mine["APPLYJET_PROFILE"])
    for v in [v for v, p in mine.items() if _inside(p, clients_dir())]:
        if (os.environ.get("APPLYJET_CLIENT") or ME) == ME:
            raise WsError(f"{v} points into clients/. Unset it and choose the client with --client <id> or APPLYJET_CLIENT.")
        del mine[v]
    return mine


# ----------------------------------------------------------------- where --
def clients_dir():
    p = os.environ.get("APPLYJET_CLIENTS") or "clients"
    return os.path.normpath(p if os.path.isabs(p) else os.path.join(CODE, p))


def root(cid=None):
    cid = check_id(cid) if cid else client()
    return CODE if cid == ME else os.path.join(clients_dir(), cid)


_LONG = re.compile(r"[\\/]{2}[?.][\\/](?:(UNC)[\\/]|(?=[a-z]:))" if os.name == "nt" else r"(?!)", re.I)


def _usual(p):
    r"""A path as it is usually written: for Windows \\?\C:\x is C:\x, and \\?\UNC\pc\x is \\pc\x."""
    m = _LONG.match(str(p))
    return ("\\\\" if m[1] else "") + str(p)[m.end():] if m else str(p)


def _true(p):
    """Where a path really leads, through links."""
    return _usual(os.path.realpath(_usual(p)))


def _real(p):
    return os.path.normcase(_true(p))


_base = functools.lru_cache(32)(_real)  # for the repo and clients/, which stay where they are: asking Windows each time is slow


def _inside(p, folder):
    p, folder = _real(p), _base(folder).rstrip(os.sep)
    return p == folder or p.startswith(folder + os.sep)


def _at_home(p, cid):
    """Resolved through links and junctions, the path is still under this client's own name."""
    p, home = _real(p), os.path.join(_base(clients_dir()), cid)
    return p == home or p.startswith(home + os.sep)


def _names(parts):
    """The parts as plain folder and file names. Refuses everything that could lead somewhere else."""
    whole = "/".join(str(p).replace("\\", "/") for p in parts)
    names = [n for n in whole.split("/") if n not in ("", ".")]
    if whole.startswith("/") or any(":" in n or "\0" in n or n[-1] in ". " or n.split(".")[0].strip().lower() in DEVICES
                                    for n in names):
        raise WsError(f"'{whole[:120]}' is not a file inside the client's folder. "
                      "Use a name like resumes/file.docx, without .., drive letters or a leading slash.")
    return names


def path(*parts, cid=None):
    """A file or folder of the client (default: the current one). It need not exist, but it is always in the right folder."""
    cid, names = check_id(cid) if cid else client(), _names(parts)
    if cid != ME:
        p = os.path.join(root(cid), *names)
        if not _at_home(p, cid):
            raise WsError(f"{'/'.join(names) or 'The folder'} of {cid} is a link that leads out of the client's folder. Not opened.")
        return p
    if names and names[0].lower() == "clients":
        raise WsError("Files in clients/ belong to clients. Add --client <id>.")
    key, moved = "/".join(names), _owner_values()
    for var, where in MOVED.items():
        if var in moved and (key == where or key.startswith(where + "/")):
            return os.path.join(moved[var], *key[len(where):].strip("/").split("/")).rstrip("/\\")
    return os.path.join(CODE, *names)


def find(name, cid=None, new=False):
    """A file that a person or another tool named: looked up in the client's folder first, then from the current folder; a new
    one is always meant for the client's folder. A file of another client, or of the owner when we work for a client, is
    refused. Files elsewhere, with a full path or ./ in front (a download), are fine. In a run for a client not over the network:
    the share C$ of localhost is this computer again."""
    cid, name = check_id(cid) if cid else client(), str(name)
    if cid != ME and not os.path.isabs(name) and not re.match(r"\.\.?[\\/]", name):
        p = path(name, cid=cid)
        if new or os.path.exists(p) or not os.path.exists(name):
            return p
    drive, *ours = (os.path.normcase(os.path.splitdrive(_usual(p))[0]) for p in (name, CODE, clients_dir()))
    if cid != ME and drive[:2] in ("\\\\", "//") and drive not in ours:
        raise WsError(f"{name} is a network or device name, and this run works for {cid}. Copy the file to this computer first.")
    owner = whose(name)
    if owner and owner != cid:
        raise WsError(f"{name} belongs to {'the owner' if owner == ME else owner}, and this run works for "
                      f"{'the owner' if cid == ME else cid}. " + ("" if owner == ME else f"For that file add --client {owner}."))
    return name


def whose(p):
    """The client a file belongs to, "me" for the owner's folders in the repo, None for shared files and files elsewhere."""
    real = _true(p)
    if _inside(real, clients_dir()):
        first = os.path.relpath(real, _true(clients_dir())).replace("\\", "/").split("/")[0].lower()
        return first if ID.fullmatch(first) else None
    if _inside(real, CODE):
        names = os.path.relpath(real, _true(CODE)).replace("\\", "/").split("/")
        if names[:2] == ["data", "private"]:  # exports and backups, often about everybody: tools/db.py has its own way in
            one = names[2].lower() if len(names) > 3 else ""
            return one if one and one != "all" and ID.fullmatch(one) and os.path.isdir(os.path.join(clients_dir(), one)) else ME
        shared = len(names) > 1 and names[0] == "data" and names[1] in ("schema", "ats_hound_dict.json")
        return ME if names[0] in PERSONAL and not shared else None
    return None


def rel(p, cid=None):
    """Short name with forward slashes: from the client's folder when the file is in it, else the full path."""
    base = root(cid)
    return os.path.relpath(p, base).replace("\\", "/") if _inside(p, base) else os.path.abspath(p)


# ---------------------------------------------------------------- record --
def read_json(p, default=None):
    """The JSON in a file, `default` when there is no such file. A broken file is an error that names it."""
    try:
        with open(p, encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as e:
        raise WsError(f"Cannot read {p}: {e}")


def save_json(p, data):
    """Write a JSON file in one step, so a reader or a crash never sees half of it."""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    replace(tmp, p)


AROUND = {"id", "path", "data", "version", "updatedAt", "createdAt", "tooLarge", "exists", "notice"}  # beside the fields of a document


def boxed(v):
    """True when v is a document as the dashboard's database gives it, {"id": ..., "data": {...}, "version": 3, "updatedAt": ...}, and not
    its bare fields. With a place and a version, words that are not known here may stand beside the data: since December 2026 the tool puts
    a "notice" on every line, and as long as nobody knew that here, a pause that was set on the phone did not count."""
    return (isinstance(v, dict) and ("data" in v or bool(v.get("tooLarge")))
            and (set(v) <= AROUND or bool(v.keys() & {"id", "path"}) and bool(v.keys() & {"version", "updatedAt"})))


def saved(text):
    """The JSON values in a text that a database tool, a mail tool or an AI saved, in their order: one whole JSON, or a summary and one
    document per line, with words or tags in lines between them. ValueError when one breaks off, or when a document stands behind something
    else in its line: a list that is here only in part must never look like a whole one."""
    text, out, at, rest = re.sub(r"^\ufeff+", "", text, flags=re.M), [], 0, []
    start, reader = re.compile(r"^[ \t]*(?=\{|\[\s*[\[{\]\"])", re.M), json.JSONDecoder(parse_constant=lambda _: None)
    while m := start.search(text, at):
        rest.append(text[at:m.start()])
        try:
            v, at = reader.raw_decode(text, m.end())
        except (ValueError, RecursionError):
            raise ValueError(f"it breaks off in line {text.count(chr(10), 0, m.end()) + 1}") from None
        out.append(v)
    if re.search(r'"(?:id|data|version)"\s*:', "\n".join([*rest, text[at:]])):
        raise ValueError("one of its documents does not stand at the start of a line")
    return out


def unwrapped(v):
    """The values of saved() without the text blocks around them, [{"type": "text", "text": "{...}"}] or {"content": [...]}. Everything else, and a
    block with something else than JSON, stays as it is. ValueError as in saved()."""
    out = []
    for x in v:
        inner = x.get("content") if isinstance(x, dict) else x
        if isinstance(inner, list) and inner and all(isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str) for b in inner):
            out += [y for b in inner for y in unwrapped(saved(b["text"])) or [b["text"]]]
        elif isinstance(x, dict) and x.get("type") == "text" and isinstance(x.get("text"), str):
            out += unwrapped(saved(x["text"])) or [x["text"]]
        else:
            out.append(x)
    return out


def refusal(v):
    """What a tool says when it did not work, {"error": ...} or {"code": ..., "message": ...}, as a text. "" for everything else."""
    if not isinstance(v, dict) or set(v) - {"error", "isError", "code", "message", "status", "type", "details", "hint", "retryable"}:
        return ""
    said = next((v[k] for k in ("message", "error", "isError") if v.get(k)), "")
    return refusal(said) or str(said)[:200]


def replace(new, p):
    """os.replace that waits a moment when another process has the old file open to read it: Windows refuses that at first."""
    end = time.monotonic() + 10
    while True:
        try:
            return os.replace(new, p)
        except PermissionError:
            if time.monotonic() > end:
                os.remove(new)
                raise
            time.sleep(random.uniform(.005, .05))


def db_path():
    """The database file if there is one, else None (then the files in clients/ are all there is)."""
    p = os.environ.get("APPLYJET_DB") or os.path.join(CODE, "data", "applyjet.db")
    return p if os.path.exists(p) else None


def ids():
    """Every client with a folder and a record in it, without the owner."""
    d = clients_dir()
    names = sorted(os.listdir(d)) if os.path.isdir(d) else []
    return [n for n in names if ID.fullmatch(n) and n not in DEVICES and os.path.isfile(os.path.join(d, n, "client.json"))
            and _at_home(os.path.join(d, n), n)]


def _saved(folders, only=None):
    """({id: record} of the clients in the database, {id: where} of those who were deleted in one place, the dashboard or the database,
    and are still in another). Both are empty when there is no database file. only: nothing about anybody else."""
    if not db_path():
        return {}, {}
    import db
    try:
        with db.Store(db_path()) as s:
            rows = {c["id"]: c for c in ([s._find("clients", None, only)] if only else s.clients()) if c}
            away = {r[0]: "dashboard" for r in s._rows("SELECT client_id FROM remote WHERE conn='dashboard' AND collection='clients' AND digest='gone'"
                                                       + " AND client_id=?" * bool(only), (only,) if only else ())}
            return rows, {**away, **{c: "database" for c in folders if c not in rows and s._one(
                "SELECT 1 FROM events WHERE client_id=? AND collection='clients' AND action='deleted'", (c,))}}
    except db.DbError as e:
        raise WsError(str(e))


def _left(cid, where, known):
    """The sentence about a client who was deleted in one place only: what there still is, and how it goes too."""
    still = " and ".join([f"the folder {root(cid)}"] * os.path.isdir(root(cid)) + ["the record in the database"] * known)
    return (f"was deleted in the {where}, so nobody works for them any more. Still here: {still}. To delete that too: python tools/clients.py "
            f"delete {cid} --yes" + (f". To put them back in the dashboard: python tools/db.py push --again {cid}" if where == "dashboard" else ""))


def records():
    """{id: record} of the owner (first) and every client: from the database, else from clients/<id>/client.json. "broken" says why
    nobody can work for a client at all: a file that cannot be read, or they were deleted in one place."""
    return _records()


def _records(only=None):
    folders = [n for n in ids() if only in (None, n)]
    rows, away = _saved(folders, only)
    c = read_json(path("profile", "candidate.json", cid=ME), {})  # the owner's profile says who the owner is
    line = {x.get("field"): x.get("value") for x in c.get("contact") or [] if isinstance(x, dict)}
    mine = {"name": c.get("name"), **{k: line.get(k) for k in ("email", "phone", "city")}}
    out = {ME: {"status": "active", **rows.pop(ME, {}), **{k: v for k, v in mine.items() if v}, "id": ME}}
    out.update(rows)
    for cid in folders:
        if cid not in out:
            try:
                out[cid] = {**read_json(path("client.json", cid=cid)), "id": cid}
            except (WsError, TypeError) as e:  # one broken file must not stop the work for everybody else
                out[cid] = {"id": cid, "name": cid, "status": "paused", "broken": f"client.json cannot be read ({e})"}
    for cid, where in away.items():
        if cid in out:
            out[cid] = {**out[cid], "broken": out[cid].get("broken") or _left(cid, where, cid in rows)}
    return out


def record(cid=None):
    """The record of one client. A client that does not exist is an error."""
    cid = check_id(cid) if cid else client()
    r = _records(cid).get(cid)  # not everybody's: this is asked for each job and each client
    if not r:
        raise _unknown(cid)
    return r


def same_person(profile, *known):
    """Is this profile (name, contact) about the person of these records? False when the email address or the name is another one, None when
    there is nothing to compare."""
    def of(x):
        mails = [x.get("email"), *(c.get("value") for c in x.get("contact") or [] if isinstance(c, dict) and c.get("field") == "email")]
        return {str(m).strip().lower() for m in mails if m and "<" not in str(m)}, set(plain(x.get("name")).split()) if "<" not in str(x.get("name")) else set()
    mails, name = of(profile)
    theirs = [of(x) for x in known if isinstance(x, dict)]
    said = [bool(mails & set().union(*(m for m, _ in theirs)))] if mails and any(m for m, _ in theirs) else []
    said += [any(name <= n or n <= name for _, n in theirs if n)] if name and any(n for _, n in theirs) else []
    return all(said) if said else None


def limit(name):
    """One of LIMITS, kept inside its bounds. A value in config/applyjet.json, "clients", replaces the default. How many clients at the
    same time is set on the dashboard's page Clients, and that comes first."""
    usual, low, high = LIMITS[name]
    v = _switches().get(name) if name == "parallel" else None
    if v is None:
        v = (read_json(os.path.join(CODE, "config", "applyjet.json"), {}).get("clients") or {}).get(name, usual)
    return max(low, min(high, int(v))) if isinstance(v, (int, float)) else usual


def _switches():
    """What is set in the dashboard for the runner (settings/cloud_control): the file from the dashboard, or the owner's document in the
    database, whichever is newer."""
    import db, run_schedule
    both = [run_schedule.cloud_control() or {}]
    if db_path():
        try:
            with db.Store(db_path()) as s:
                both.append(s.get(ME, "settings", "cloud_control") or {})
        except db.DbError as e:
            raise WsError(str(e))
    return max(both, key=lambda x: db.stamp(db.moment(x.get("updated"))) if db.moment(x.get("updated")) else "")


def today(cid=None):
    """Today as YYYY-MM-DD on the clock of this client's plan, default the current one (tests set APPLYJET_TODAY or APPLYJET_NOW)."""
    import run_schedule
    return run_schedule.today(cid).isoformat()


def why_not(r, day=None):
    """Why no new work may start for the client with this record, "" when it may. The last day of the service still counts.
    After the end results are still tracked (tools/batch.py does that), but nothing new is found, written or sent."""
    if r.get("id") == ME:
        return ""
    day = day or today(r.get("id"))
    if r.get("broken"):
        return r["broken"]
    if r.get("status") != "active":
        return "service ended" if r.get("status") == "ended" else "paused"
    if not r.get("consent_on") or r["consent_on"] > day:
        return "has not agreed to the service yet (consent_on)"
    if r.get("start") and r["start"] > day:
        return f"service starts on {r['start']}"
    if r.get("end") and r["end"] < day:
        return f"service ended on {r['end']}"
    return ""


def example(cid):
    """A made-up client for tests and documents. No worker is ever sent to work for one."""
    return cid.startswith("demo-")


# ---------------------------------------------------------------- create --
def create(cid, name, **fields):
    """New folder for a client, filled from profile.template: what we know is written in, the rest stays as <Placeholder>
    for the person who fills it in. `fields` are fields of the record (email, phone, city, start ...). Returns the folder."""
    cid, name = check_id(cid), " ".join(str(name or "").split())
    if cid == ME:
        raise WsError("'me' is the owner. Choose another id for a client.")
    if example(cid):
        raise WsError("An id that starts with demo- is for made-up people: their folders are in git. Choose another id.")
    if not name:
        raise WsError("A client needs a name.")
    home, fields = root(cid), {k: v for k, v in fields.items() if v not in (None, "")}
    if os.path.lexists(home):
        raise WsError(f"The folder {home} exists already. Nothing was changed.")
    new = os.path.join(clients_dir(), f".new-{cid}-{os.getpid()}")  # made aside, so nobody sees a half-made client
    try:
        for f in FOLDERS:
            os.makedirs(os.path.join(new, *f.split("/")))
        _profile(new, name, fields)
        now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        save_json(os.path.join(new, "data", "applications.json"), {})
        save_json(os.path.join(new, "client.json"),
                  {"id": cid, "name": name, "status": "paused", **fields, "created": now, "updated": now})
        os.rename(new, home)
    except OSError as e:
        raise WsError(f"Could not make the folder {home}: {e}")
    finally:
        shutil.rmtree(new, ignore_errors=True)
    return home


def letters(text):
    """The text without accents and invisible signs, so that Zoë and Zoe are the same."""
    text = unicodedata.normalize("NFKD", str(text or "").translate(_LETTERS))
    return "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")


def plain(text):
    """Only the words of a text, in small letters without accents, one space between: the form for comparing."""
    return " ".join(re.findall(r"[^\W_]+", letters(text).casefold()))


def file_prefix(name):
    """First-Last for file names: plain letters only ("Zoë O'Brien" is Zoe-OBrien), at most 60. Empty for a name in another script."""
    words = letters(name).encode("ascii", "ignore").decode().split()
    return "-".join(re.sub(r"[^A-Za-z0-9-]", "", w) for w in words if re.search(r"[A-Za-z0-9]", w))[:60].strip("-")


def _without_notes(v):
    """JSON of the template without its explanations (keys that start with _)."""
    if isinstance(v, dict):
        return {k: _without_notes(x) for k, x in v.items() if not k.startswith("_")}
    return [_without_notes(x) for x in v] if isinstance(v, list) else v


def _profile(folder, name, fields):
    src = os.path.join(CODE, "profile.template")
    c = _without_notes(read_json(os.path.join(src, "candidate.json")))
    for k in ("schedule", "dashboard", "crm"):  # the schedule has its own file, data/settings/schedule.json
        c.pop(k, None)
    c.update(name=name, author=name, file_prefix=file_prefix(name) or "<First-Last>")
    known = {k: fields[k] for k in ("city", "phone", "email") if fields.get(k)}
    for item in c["contact"]:
        item["value"] = known.get(item["field"], item["value"])
    c["approvals"] = {}  # an approval is given by the client, never by a template
    save_json(os.path.join(folder, "profile", "candidate.json"), c)
    words = {"<Full Name>": name, "<City, postcode, Country>": known.get("city"), "<+CountryCode Phone>": known.get("phone"),
             "<email@domain>": known.get("email")}
    for f in ("facts.md", "projects_certs.md"):
        with open(os.path.join(src, f), encoding="utf-8") as h:
            text = h.read()
        for old, new in words.items():
            text = text.replace(old, new or old)
        with open(os.path.join(folder, "profile", f), "w", encoding="utf-8", newline="\n") as h:
            h.write(text)


def main():
    ap = add_arg(argparse.ArgumentParser(description="Who we work for and where the files are."))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = record()
    out = {"client": client(), "name": r.get("name"), "status": r.get("status"), "code": CODE, "root": root(),
           "database": db_path(), "files": {k: os.path.exists(path(k)) for k in
                                            (*FOLDERS, "profile/facts.md", "data/applications.json", "data/settings/schedule.json")}}
    if a.json:
        return print(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"{out['client']}: {out['name']} ({out['status']})\nFolder: {out['root']}")
    print("Missing: " + (", ".join(k for k, there in out["files"].items() if not there) or "nothing"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

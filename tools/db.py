"""db.py: ApplyJet's database. One file (data/applyjet.db, SQLite) for any number of clients.

In Python
  import db
  with db.Store() as s:                  # env APPLYJET_DB, else data/applyjet.db; ":memory:" for a test
      s.save_client({"id": "nora", "name": "Nora Byrne"})
      s.add("nora", "applications", {"company": "Acme", "role": "SDR", "link": "https://example.com/jobs/1"})
      s.list("nora", "applications", {"status": ["applied", "interview"], "date>=": "2026-12-01"}, order="date", desc=True)

On the command line: python tools/db.py <command> [--client nora] [--db FILE] [--json]
Without --client (or APPLYJET_CLIENT) it is about the owner, the client "me".
  init                                      makes the file, or brings an older one up to date
  import FILE [FILE ...]                    the dashboard's backup, data/applications.json, a folder of json files, a CSV file
  export [--client nora|all] [--format json|csv|sql] [--out FILE]
  list applications [--where status=applied] [--where "date>=2026-12-01"] [--order date] [--desc] [--limit 20]
  get applications acme-sdr                 remove applications acme-sdr
  set applications acme-sdr status=applied date=2026-12-22 warning=      (nothing after = clears the field)
  stats                                     a small table: the numbers of every client
  changes [--since 100]                     what changed, by whom and when, oldest first
  check [--fix]                             what is wrong in the data; --fix puts right what is certain
  backup [--out FILE]      restore FILE --yes
  delete-client nora --yes                  everything about one person in the database (tools/clients.py delete: their folder too)
  pull FILE [FILE ...]     push [--out writes.json]     the dashboard, both ways
  push --done                               say it when the dashboard took all writes of the last push, and only then
  ddl --dialect sqlite|d1|postgres|mysql    the tables for another database
  jsonschema                                the same definition as JSON Schema

With --client or APPLYJET_CLIENT it only reads and writes that person. A file for the main folder of the repo goes to data/private/,
which stays out of git.

What each collection and field is: db/schema.json. Where everything is and how another project uses it: docs/database.md.
Files, the dashboard and other databases are in tools/db_sync.py, the HTTP server is tools/api.py.
"""
import argparse
import base64
import contextlib
import csv
import datetime as dt
import hashlib
import json
import math
import os
import pathlib
import re
import sqlite3
import sys
import threading
import time
import unicodedata
import uuid
from urllib.parse import parse_qsl, quote, quote_plus, unquote

TOOLS = os.path.dirname(os.path.abspath(__file__))
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import world  # noqa: E402
ROOT = os.path.dirname(TOOLS)
SCHEMA_FILE = os.path.join(ROOT, "db", "schema.json")
# fields of an application that only the checks of ApplyJet write, never a person or another program (tracker.py, api.py and set below)
CHECKED = ("approved", "sending", "gates", "gates_passed", "gated_at", "ats_score", "open_check", "open_checked")
PRIVATE = os.path.join(ROOT, "data", "private")                   # exports, backups and writes for the dashboard; git leaves it out
OWNER = "me"
BLANK = {"name": "Owner", "status": "active"}                     # the owner's record until somebody writes it
WAIT = 30                                                         # seconds to wait while another program writes
META = ("id", "rev", "created", "updated")                        # every document has these; they are never "fields"
WATCHED = ("status", "date", "board_stage")                       # the change feed keeps the old and the new value of these
SENT = ("applied", "interview", "offer", "rejected")              # what counts as applied, as in the dashboard
CLIENT_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
RESERVED = re.compile(r"all|con|prn|aux|nul|com\d|lpt\d")         # "all" means everybody; the others can't be a folder on Windows
DOC_ID = re.compile(r"(?!\.\.?$)[A-Za-z0-9_.:@+~-]{1,200}")
STEP = re.compile(r"[a-z0-9][a-z0-9._-]{0,59}")


class DbError(Exception):
    """code: invalid, not_found, duplicate, busy, forbidden, stale (it was changed since you read it). str(e) says it in plain words."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------------ time --------------
TIME = re.compile(r"((?:19|20|21)\d\d-\d\d-\d\d)(?:[T ](\d\d:\d\d)(?::(\d\d)(?:[.,](\d{1,9}))?)?\s?(Z|[+-]\d\d:?\d\d)?)?", re.I | re.A)


def moment(v):
    """A day or a time in ISO form as a datetime, else None. It has a zone only when the text has one."""
    m = TIME.fullmatch(v.strip()) if isinstance(v, str) else None
    if not m:
        return None
    day, clock, sec, part, zone = m.groups()
    zone = "+00:00" if zone in ("Z", "z") else f"{zone[:3]}:{zone[-2:]}" if zone else ""
    try:
        return dt.datetime.fromisoformat(f"{day}T{clock or '00:00'}:{sec or '00'}.{(part or '0')[:6]:0<6}{zone}")
    except ValueError:
        return None


def stamp(t):
    """A datetime as the dashboard writes it: 2026-12-22T21:04:05.123Z. Without a zone it is taken as UTC."""
    t = t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
    return t.astimezone(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def now():
    return stamp(dt.datetime.now(dt.timezone.utc))


def today(zone=None):
    """Today in a time zone, without one on the clock of the plan of the person whose data is open (tools/run_schedule.py)."""
    import run_schedule
    return run_schedule.now_local({"timezone": zone}).date() if zone else run_schedule.today()


# ------------------------------------------------------------------ the same job ------
# Two links are the same job when only tracking words, the port, www or the order of the parts differ.
TRACKING = re.compile(r"utm_[a-z_]+|gh_src|lever-[a-z]+|source|src|trid|trk|trkinfo|trackingid|refid|fbclid|gclid"
                      r"|msclkid|mc_cid|mc_eid|_hsenc|_hsmi", re.I | re.A)
PORTS = {"http": 80, "https": 443}
SPACE = "".join(map(chr, range(33)))


def _pct(text, extra):
    return "".join(c if 32 < ord(c) < 127 and c not in extra else quote(c, safe="") for c in text)


def _form(pairs):
    def enc(s):
        return quote_plus(s, safe="*").replace("~", "%7E")
    return "&".join(f"{enc(n)}={enc(v)}" for n, v in pairs)


def link_key(url):
    """The one form of a job link: no tracking parameters, no www., no plain #anchor, parameters sorted, small letters.
    '' when it is not an http(s) link."""
    s = re.sub(r"[\t\n\r]", "", str(url or "").strip(SPACE))
    m = re.match(r"([A-Za-z][A-Za-z0-9+.-]*):(.*)", s, re.S)
    if not m or m.group(1).lower() not in PORTS:
        return ""
    scheme, rest = m.group(1).lower(), m.group(2)
    rest, hashed, frag = rest.partition("#")
    rest, asked, query = rest.partition("?")
    auth, slash, path = rest.replace("\\", "/").lstrip("/").partition("/")
    hp = re.fullmatch(r"(\[[^\]]*\]|[^:@]*)(?::(\d*))?", auth)
    if not hp or not hp.group(1) or (hp.group(2) and int(hp.group(2)) > 65535):
        return ""
    host, port = unquote(hp.group(1)).lower(), hp.group(2)
    if not host.isascii():
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            return ""
    if not re.fullmatch(r"\[[^\]]*\]|[^:@/?#]+", host):
        return ""
    port = f":{int(port)}" if port and int(port) not in (0, PORTS[scheme]) else ""
    out, segs = [], path.split("/") if slash else [path]
    for i, seg in enumerate(segs):                                # . and .. as a browser resolves them
        last, low = i == len(segs) - 1, seg.lower()
        if low in ("..", ".%2e", "%2e.", "%2e%2e"):
            out = out[:-1] + ([""] if last else [])
        elif low in (".", "%2e"):
            out += [""] if last else []
        else:
            out.append(seg)
    path = re.sub(r"/+$", "", "/" + "/".join(_pct(seg, '"<>^`{}') for seg in out)) or "/"
    query = _pct(query, "\"<>'") if asked else ""
    pairs = parse_qsl(query, keep_blank_values=True)
    query = _form(sorted((p for p in pairs if not TRACKING.fullmatch(p[0])), key=lambda p: p[0].encode("utf-16-be")))
    frag = _pct(frag, '"<>`') if hashed and frag.startswith(("/", "!")) else ""
    return (f"{scheme}://{re.sub(r'^www[.]', '', host)}{port}{path}" + (f"?{query}" if query else "")
            + (f"#{frag}" if frag else "")).lower()


SHORT = ("to.indeed.com", "lnkd.in", "grnh.se", "bit.ly", "t.co")


def own_page(url):
    """Does the address belong to one job? A general careers page (/careers/jobs/all) does not: many jobs can share it, so there only
    company and role count. The same rule is in the dashboard (web/src/js/22_add.js, ownPage)."""
    m = re.match(r"(?:https?://)?(?:www\.)?([^/?#]+)([^?#]*)(\?[^#]*)?(#.*)?$", str(url or "").lower())
    if not m:
        return False
    host, path, query, hashed = m[1], m[2], m[3] or "", m[4] or ""
    if host in SHORT:
        return len(path) > 4
    text = path + query + (hashed if re.match(r"#[!/]", hashed) else "")
    return bool(re.search(r"[0-9]{4,}", text) or re.search(r"(?=[a-z0-9]*[0-9])(?=[a-z0-9]*[a-z])[a-z0-9]{5,}", text)
                or re.search(r"(^|/)(?!page/)[^/]*/[0-9]+/?$", path)
                or re.search(r"[?&](jk|vjk|\w*jid|\w*job\w*|id|req\w*|vacancy\w*|posting\w*|position\w*|pid|oid)=[^&]{2,}", query, re.A)
                or any(sum(bool(re.search(r"[a-z]{2}", w)) for w in re.split(r"[-_+]|%20", part)) > 2 for part in path.split("/")))


def job_link(url):
    """link_key() of an address that belongs to one job, else ''. This is what says that two records are the same job."""
    return link_key(url) if own_page(url) else ""


def job_key(company, role):
    """Company and role in one form: small letters and digits (C++ and C# stay different). '' when one of them is missing."""
    def words(s):
        s = unicodedata.normalize("NFKC", str(s or "")).casefold()
        return " ".join(re.findall(r"[^\W_]+[+#]*", s) or s.split())
    c, r = words(company), words(role)
    return f"{c} | {r}" if c and r else ""


def slug(*parts):
    """An id made from words: 'Acme Ltd', 'SDR' gives acme-ltd-sdr. A long one ends in a short code, so that two stay different."""
    text = " ".join(str(p) for p in parts if p)
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")
    if not s or len(s) > 60:
        s = (s[:51].rstrip("-") + "-" + hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:8]).lstrip("-")
    return s


# ------------------------------------------------------------------ values ------------
YES, NO = {"true", "yes", "y", "1", "on"}, {"false", "no", "n", "0", "off"}
MUST = {"int": "must be a whole number", "number": "must be a number", "date": "must be a date like 2026-12-31",
        "time": "must be a time like 2026-12-31T14:30:00Z", "bool": "must be yes or no", "list": "must be a list",
        "map": "must be an object with names and values", "url": "must be a link that starts with https://",
        "email": "must be an email address"}
LONGEST = {"url": 4000, "email": 254}


def tidy(v, depth=0):
    """The value as every database and JSON can hold it: no NUL, no half characters, NaN means not set. ValueError when it can't be."""
    if isinstance(v, str):
        v = v.replace("\x00", "")
        return v if v.isascii() else v.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    if v is None or isinstance(v, (bool, int)):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    if depth > 20:
        raise ValueError("is nested too deeply")
    if isinstance(v, dict):
        return {tidy(str(k)): tidy(x, depth + 1) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [tidy(x, depth + 1) for x in v]
    raise ValueError(f"can't hold a {type(v).__name__}")


def read_value(f, v, doc=None):
    """One value as the field f keeps it. None is "not set" (null and an empty text). ValueError says in plain words what it must be."""
    t = f["type"]
    v = tidy(v)
    if v is None or v == "":
        return None
    if t in ("list", "map"):
        if not isinstance(v, list if t == "list" else dict):
            raise ValueError(MUST[t])
        return v
    if t == "date" and isinstance(v, bool) and f.get("true_from"):   # the page writes followed_up: true, followed_up_at: <time>
        v = (doc or {}).get(f["true_from"]) or v if v else None
        if v is None:
            return None
    if t == "bool":
        low = str(v).strip().lower()
        if isinstance(v, (list, dict)) or low not in YES | NO:
            raise ValueError(MUST[t])
        return low in YES
    if isinstance(v, (bool, list, dict)):
        raise ValueError(MUST.get(t, "must be text"))
    if t in ("int", "number"):
        try:
            n = float(v)
        except ValueError:
            n = math.nan
        if not math.isfinite(n) or (t == "int" and n != int(n)):
            raise ValueError(MUST[t])
        n = int(n) if n == int(n) else n
        low, high = f.get("min", -2 ** 53), f.get("max", 2 ** 53)
        if not low <= n <= high:
            raise ValueError(f"must be from {low} to {high}")
        return n
    v = str(v)
    if t == "choice":
        low = v.strip().lower()
        low = f.get("also", {}).get(low, low)
        if not low:                                               # an old word for "not set"
            return None
        if low not in f["options"]:
            raise ValueError(f"must be one of: {', '.join(f['options'])}")
        return low
    if t in ("date", "time", "url", "email"):
        v = v.strip()
        ok = (moment(v) if t in ("date", "time") else re.fullmatch(r"https?://[^\s<>\"]+", v, re.I) if t == "url"
              else re.fullmatch(r"[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[^@\s,;<>\".]+", v))
        if not ok:
            raise ValueError(MUST[t])
        v = v[:10] if t == "date" else v
    longest = f.get("max") or LONGEST.get(t)
    if longest and len(v) > longest:
        raise ValueError(f"is too long: at most {longest} characters")
    return v


def typed(f, text):
    """A value from the command line or a CSV file. A list is written as JSON or with commas, a map as JSON."""
    kind, text = (f or {}).get("type"), text.strip()
    if kind not in ("list", "map") or not text:
        return text or None
    if text[0] in "[{":
        try:
            return json.loads(text)
        except ValueError:
            raise ValueError(f"{f['label']} is not whole JSON") from None
    return [x.strip() for x in text.split(",") if x.strip()] if kind == "list" else text


def conditions(spec, parts):
    """["status=applied,offer", "date>=2026-12-01", "resume="] as the where of a list. Nothing after = means: not set."""
    out = {}
    for p in parts or []:
        m = re.fullmatch(r"\s*(\w+)\s*(>=|<=|!=|>|<|=)(.*)", p, re.S)
        if not m:
            raise DbError("invalid", f"A condition is field=value, such as status=applied. This is not one: {p[:40]}")
        name, op, v = m[1], m[2], m[3].strip()
        key, many = name + ("" if op == "=" else op), spec["fields"].get(name, {}).get("type") == "choice" and "," in v
        if key in out:
            raise DbError("invalid", f"There are two conditions for {key}.")
        out[key] = [x.strip() for x in v.split(",")] if many else v or None
    return out


def contact_key(kind, v):
    """An email or a phone number in one form, to see whether two are the same: +353 20 915 0147 is 020 915 0147. "" for a number that is
    too short to tell (tools/guard.py compares numbers like this too)."""
    if kind == "email":
        return str(v or "").strip().lower()
    n = re.sub(r"\D", "", str(v or ""))
    return n[-8:] if len(n) > 6 else ""


def same(a, b):
    """a == b, but false is not 0 and true is not 1, also inside of lists and maps."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(v, b[k]) for k, v in a.items())
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same, a, b))
    return a == b and isinstance(a, bool) == isinstance(b, bool)


def dumps(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def digest(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()[:12]


def q(name):
    return '"' + name.replace('"', '""') + '"'


def load_schema(path=None):
    with open(path or SCHEMA_FILE, encoding="utf-8") as f:
        return json.load(f)


def columns(spec):
    """The fields of a collection in the order of its table: long ones last, so that reading the short ones stays fast."""
    return sorted({**spec["fields"], **spec.get("derived", {})}.items(), key=lambda kv: kv[1]["type"] in ("long", "list", "map"))


# The tables that do not come from db/schema.json. A new column may be added at the end of a list; it is then added to old files.
CORE = {
    # every change, never the text of a field: vals holds the old and new value of WATCHED (and what a conflict put aside),
    # old a short code of the old values, so that an old copy of a file can be told from a change
    "events": ["seq INTEGER PRIMARY KEY AUTOINCREMENT", "ts TEXT NOT NULL", "client_id TEXT NOT NULL", "actor TEXT NOT NULL",
               "action TEXT NOT NULL", "collection TEXT NOT NULL", "doc_id TEXT NOT NULL", "fields TEXT NOT NULL", "vals TEXT", "old TEXT"],
    "leases": ["client_id TEXT NOT NULL REFERENCES clients(id) ON DELETE CASCADE", "step TEXT NOT NULL", "worker TEXT NOT NULL",
               "since TEXT NOT NULL", "until TEXT NOT NULL", "PRIMARY KEY (client_id, step)"],
    # the same document in another system: base is the copy of the last time, sent what the dashboard was asked to write since then,
    # raw a short code of the document as it was read, so that one that is still the same is passed over quickly
    "remote": ["client_id TEXT NOT NULL", "conn TEXT NOT NULL", "collection TEXT NOT NULL", "doc_id TEXT NOT NULL", "remote_id TEXT",
               "digest TEXT", "base TEXT", "at TEXT NOT NULL", "sent TEXT", "version INTEGER", "raw TEXT",
               "PRIMARY KEY (client_id, conn, collection, doc_id)"],
    "api_keys": ["id TEXT PRIMARY KEY", "name TEXT NOT NULL", "client_id TEXT REFERENCES clients(id) ON DELETE CASCADE",
                 "rights TEXT NOT NULL", "sha256 TEXT NOT NULL UNIQUE", "created TEXT NOT NULL", "used TEXT", "revoked TEXT"],
    "api_replies": ["key_id TEXT NOT NULL", "idem TEXT NOT NULL", "digest TEXT NOT NULL", "status INTEGER NOT NULL", "body TEXT NOT NULL",
                    "client_id TEXT REFERENCES clients(id) ON DELETE CASCADE", "at TEXT NOT NULL", "PRIMARY KEY (key_id, idem)"],
    "meta": ["key TEXT PRIMARY KEY", "value TEXT NOT NULL"],
}
CORE_INDEXES = ["CREATE INDEX IF NOT EXISTS events_client ON events (client_id)",
                "CREATE INDEX IF NOT EXISTS events_time ON events (client_id, collection, ts)"]
SQLITE = {"int": "INTEGER", "number": "REAL", "bool": "INTEGER"}  # everything else is TEXT; list and map hold JSON


class Applications(dict):
    """The shape of data/applications.json. seq: how far the change feed was when it was read."""
    seq = None


class Store:
    """The database. One Store may be used by several threads (they take turns); several programs may use one file at the same time."""

    def __init__(self, path=None, schema=None):
        self.path = str(path or os.environ.get("APPLYJET_DB") or os.path.join(ROOT, "data", "applyjet.db"))
        self.schema = schema or load_schema()
        self.cols = self.schema["collections"]
        self._lock, self._deep, self._since = threading.RLock(), 0, 0
        on_disk = self.path != ":memory:"
        new = on_disk and not os.path.exists(self.path)
        if on_disk:
            os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self._c = None
        try:
            self._c = sqlite3.connect(self.path, timeout=WAIT, isolation_level=None, check_same_thread=False)
            self._c.row_factory = sqlite3.Row
            self._retry("PRAGMA journal_mode=WAL")
            if new:
                os.chmod(self.path, 0o600)                        # Linux: only this user may read it
            for setting in ("synchronous=NORMAL", "foreign_keys=ON", "secure_delete=ON"):   # deleted data is really overwritten
                self._c.execute("PRAGMA " + setting)
            self._migrate()
        except BaseException as e:
            if self._c:
                self._c.close()
            if isinstance(e, sqlite3.DatabaseError):
                raise DbError("invalid", f"{self.path} can't be used as a database ({e}).") from e
            raise

    def close(self):
        self._c.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    # ---- transactions
    def _retry(self, sql, run=None):
        """Runs it, and again for a while when another program is writing."""
        end = time.monotonic() + WAIT
        while True:
            try:
                return run() if run else self._c.execute(sql)
            except sqlite3.OperationalError as e:
                if not re.search("locked|busy", str(e)):
                    raise
                if time.monotonic() > end:
                    raise DbError("busy", "Another program is writing in the database. Try again in a moment.") from e
                time.sleep(0.05)

    @contextlib.contextmanager
    def batch(self, begin="BEGIN IMMEDIATE"):
        """Many changes as one: all of them, or none when something goes wrong. A batch inside another undoes only its own changes."""
        with self._lock:
            begin, end, undo = ("SAVEPOINT part", "RELEASE part", "ROLLBACK TO part") if self._deep else (begin, "COMMIT", "ROLLBACK")
            self._retry(begin)
            self._since = self._since if self._deep else time.monotonic()
            self._deep += 1
            try:
                yield self._c
                self._c.execute(end)
            except BaseException:
                if self._c.in_transaction:
                    self._c.execute(undo)
                    if self._deep > 1:
                        self._c.execute(end)
                raise
            finally:
                self._deep -= 1

    def breathe(self):
        """In a long batch, between two documents: once a second it saves what is done and lets other programs write. True when it did;
        what was read before may then be old. A batch inside another one stays whole."""
        if self._deep != 1 or time.monotonic() - self._since < 1:
            return False
        self._c.execute("COMMIT")
        time.sleep(.15)                                           # a program that waits looks every 0.1 seconds
        self._retry("BEGIN IMMEDIATE")
        self._since = time.monotonic()
        return True

    def reading(self):
        """For several reads that belong together: all of them see the same state, also when other programs write in the meantime."""
        return self.batch("BEGIN")

    def _rows(self, sql, args=()):
        with self._lock:
            return self._c.execute(sql, args).fetchall()

    def _one(self, sql, args=()):
        r = self._rows(sql, args)
        return r[0] if r else None

    # ---- tables
    def _table_sql(self, col, name=None):
        own = [] if col == "clients" else ["client_id TEXT NOT NULL REFERENCES clients(id) ON DELETE CASCADE"]
        fields = [f"{q(n)} {SQLITE.get(f['type'], 'TEXT')}" for n, f in columns(self.cols[col])]
        key = "PRIMARY KEY (id)" if col == "clients" else "PRIMARY KEY (client_id, id)"
        return (f"CREATE TABLE {q(name or col)} (" + ", ".join(own + ["id TEXT NOT NULL", "rev INTEGER NOT NULL", "created TEXT NOT NULL",
                                                                     "updated TEXT NOT NULL", *fields, "extra TEXT", key]) + ")")

    def _index_sql(self, col):
        own = [] if col == "clients" else ["client_id"]
        return [f"CREATE INDEX IF NOT EXISTS {q('_'.join([col, *ix]))} ON {q(col)} ({', '.join(map(q, own + ix))})"
                for ix in self.cols[col].get("indexes", [])]

    def _shape(self):
        """What the tables depend on. A new label or note changes nothing here."""
        def bare(fields):
            return {n: {k: v for k, v in f.items() if k not in ("label", "note")} for n, f in fields.items()}
        return {"core": CORE, "collections": {c: {"scope": s["scope"], "fields": bare(s["fields"]), "derived": bare(s.get("derived", {})),
                                                  "indexes": s.get("indexes", [])} for c, s in self.cols.items()}}

    def _meta(self, key):
        r = self._one("SELECT value FROM meta WHERE key=?", (key,)) if self._one("SELECT 1 FROM sqlite_master WHERE name='meta'") else None
        return r[0] if r else None

    def _migrate(self):
        """Makes the tables, or brings those of an older file into the present shape. Nothing is lost: a value of a field that is gone
        moves to extra, and one that waited in extra moves to its new column."""
        shape = self._shape()
        if self._meta("shape") == dumps(shape):
            return
        self._c.execute("PRAGMA foreign_keys=OFF")                # else replacing the clients table would delete everybody's data
        try:
            with self.batch() as c:
                old = json.loads(self._meta("shape") or "{}")
                old = old.get("collections", {})
                if not old and c.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                    raise DbError("forbidden", f"{self.path} is the database of another program. Nothing was changed.")
                has, mine, new = int(self._meta("version") or 0), self.schema["version"], shape["collections"]
                more = [n for n in old if n not in new or set(old[n]["fields"]) - set(new[n]["fields"])]
                if has > mine or (has == mine and more):          # the same number, but the file knows more than this tool
                    raise DbError("forbidden", f"This database was made by a newer ApplyJet (its version is {has}, this tool knows version "
                                               f"{mine}). Update ApplyJet first. Nothing was changed.")
                for table, parts in CORE.items():
                    c.execute(f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(parts)})")
                    there = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
                    for part in parts:
                        if part.split()[0] not in there | {"PRIMARY"}:
                            c.execute(f"ALTER TABLE {table} ADD COLUMN {part}")
                for sql in CORE_INDEXES:
                    c.execute(sql)
                for col in new:
                    if col not in old:
                        c.execute(self._table_sql(col))
                    elif old[col] != new[col]:
                        self._rebuild(c, col, old[col])
                    for sql in self._index_sql(col):
                        c.execute(sql)
                shape["collections"] = {**old, **new}             # a collection that is no longer defined stays in the file
                for k, v in (("shape", dumps(shape)), ("version", str(mine))):
                    c.execute("INSERT INTO meta VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, v))
                if not self._find("clients", OWNER, OWNER):
                    self._write(c, "clients", OWNER, OWNER, BLANK, 1, now(), now())
        finally:
            self._c.execute("PRAGMA foreign_keys=ON")

    def _rebuild(self, c, col, old):
        """The table in its new shape. Every document is read again, so that each value finds its place."""
        tmp = col + "__new"
        c.execute(self._table_sql(col, tmp))
        for r in c.execute(f"SELECT * FROM {q(col)}"):
            doc = self._doc(col, r, old)
            doc.pop("client", None) if old["scope"] == "shared" else None
            self._write(c, col, r["id"] if col == "clients" else r["client_id"], r["id"], self.clean(col, doc, strict=False),
                        r["rev"], r["created"], r["updated"], table=tmp)
        c.execute(f"DROP TABLE {q(col)}")
        c.execute(f"ALTER TABLE {q(tmp)} RENAME TO {q(col)}")

    # ---- one document
    def _spec(self, col):
        if not isinstance(col, str) or col not in self.cols:
            raise DbError("invalid", f"There is no collection '{str(col)[:40]}'. There are: {', '.join(self.cols)}.")
        return self.cols[col]

    def _known(self, col, id=None):
        """The fields that are defined for a document of this collection. In settings and config each document has its own."""
        spec = self._spec(col)
        return spec["fields"] or spec.get("documents", {}).get(id, {}).get("fields", {})

    def clean(self, col, doc, strict=True, id=None):
        """The fields of doc as they are kept, None for "not set". strict refuses a value that does not fit; else it stays as it is."""
        if not isinstance(doc, dict):
            raise DbError("invalid", "A document is an object with names and values.")
        fields, out = self._known(col, id), {}
        for k, v in doc.items():
            k = str(k)
            if k in META:
                continue
            f = fields.get(k)
            try:
                v = tidy(v)
            except ValueError as e:
                raise DbError("invalid", f"{f['label'] if f else k[:60]} {e}.") from None
            try:
                out[k] = read_value(f, v, doc) if f else v
            except ValueError as e:
                if strict:
                    raise DbError("invalid", f"{f['label']} {e}.") from None
                out[k] = v
        return out

    def _doc(self, col, row, spec=None):
        """A row of the table as a document."""
        spec, doc = spec or self.cols[col], {"id": row["id"]}
        for n, f in spec["fields"].items():
            v = row[n]
            if v is not None:
                t = f["type"]
                doc[n] = (json.loads(v) if t in ("list", "map") else bool(v) if t == "bool"
                          else int(v) if t == "number" and v == int(v) else v)
        if row["extra"]:
            doc.update(json.loads(row["extra"]))
        if spec["scope"] == "shared" and row["client_id"] != OWNER:
            doc["client"] = row["client_id"]
        doc.update(rev=row["rev"], created=row["created"], updated=row["updated"])
        return doc

    def _write(self, c, col, cid, id, doc, rev, created, updated, table=None):
        """The document as a row. A value that does not fit its column, and a field that is not in the schema, goes into extra."""
        spec, vals, extra = self.cols[col], {}, {}
        for k, v in doc.items():
            if v is None or k in META:
                continue
            f, fits = spec["fields"].get(k), False
            if f:
                with contextlib.suppress(ValueError):
                    fits = same(read_value(f, v), v)
            if fits:
                vals[k] = dumps(v) if f["type"] in ("list", "map") else int(v) if f["type"] == "bool" else v
            else:
                extra[k] = v
        if "link_key" in spec.get("derived", {}):
            vals["link_key"] = link_key(doc.get("link")) or None
            vals["job_key"] = job_key(doc.get("company"), doc.get("role")) or None
        if "country" in spec.get("derived", {}):
            vals["country"] = world.land_code(doc.get("location")) or None
        row = {"id": id, "rev": rev, "created": created, "updated": updated, **{n: vals.get(n) for n, _ in columns(spec)},
               "extra": dumps(extra) if extra else None}
        row, keys = (row, ["id"]) if col == "clients" else ({"client_id": cid, **row}, ["client_id", "id"])
        c.execute(f"INSERT INTO {q(table or col)} ({', '.join(map(q, row))}) VALUES ({', '.join('?' * len(row))}) "
                  f"ON CONFLICT ({', '.join(keys)}) DO UPDATE SET " + ", ".join(f"{q(k)}=excluded.{q(k)}" for k in row if k not in keys),
                  list(row.values()))

    def _find(self, col, cid, id):
        sql, args = ("id=?", (id,)) if col == "clients" else ("client_id=? AND id=?", (cid, id))
        r = self._one(f"SELECT * FROM {q(col)} WHERE {sql}", args)
        return self._doc(col, r) if r else None

    def fields(self, col, doc):
        """Only the fields of a document: without id, rev, created, updated and the name of the client."""
        skip = (*META, "client") if self.cols[col]["scope"] == "shared" else META
        return {k: v for k, v in (doc or {}).items() if k not in skip}

    def _event(self, c, cid, actor, action, col, id, fields=(), vals=None, old=None):
        c.execute("INSERT INTO events (ts,client_id,actor,action,collection,doc_id,fields,vals,old) VALUES (?,?,?,?,?,?,?,?,?)",
                  (now(), cid, tidy(str(actor))[:100], action, col, id, dumps(sorted(fields)),
                   dumps(vals) if vals else None, dumps(old) if old else None))

    def _put(self, c, cid, col, id, doc, actor, replace=False, strict=True, if_rev=None):
        """Saves one document inside a transaction. strict=False is for files and the dashboard: old values that do not fit are kept."""
        spec, old = self._spec(col), self._find(col, cid, id)
        if if_rev is not None and (old["rev"] if old else 0) != if_rev:
            raise DbError("stale", "This was changed in the meantime. Read it again, then save.")
        cur, new = self.fields(col, old), self.clean(col, doc, strict, id)
        if spec["scope"] == "shared":
            if (new.pop("client", None) or cid) != cid:
                raise DbError("invalid", "This belongs to another client.")
            if not old and self._one(f"SELECT 1 FROM {q(col)} WHERE id=?", (id,)):       # in the dashboard they are all in one place
                raise DbError("duplicate", "This id is taken. Use another one.")
        if strict and (replace or not old):
            new.update({n: f["default"] for n, f in spec["fields"].items() if "default" in f and new.get(n) is None})
        merged = {k: v for k, v in {**({} if replace else cur), **new}.items() if v is not None}
        changed = [k for k in {**cur, **merged} if not same(cur.get(k), merged.get(k))]
        if strict:
            for n, f in spec["fields"].items():
                if f.get("required") and n not in merged and (replace or not old or n in cur):
                    raise DbError("invalid", f"{f['label']} is missing.")
            self._rules(cid, col, id, merged, changed)
        if old and not changed:
            return old, "same"
        t, state = now(), "updated" if old else "created"
        given = {k: tidy(doc[k]).strip() for k in ("created", "updated") if moment(doc.get(k))}
        made = [x for x in (old and old["created"], given.get("created") if not old or not strict else None) if x] or [t]
        self._write(c, col, cid, id, merged, old["rev"] + 1 if old else 1, min(made, key=lambda x: stamp(moment(x))),
                    t if strict else given.get("updated", t))
        self._event(c, cid, actor, state, col, id, changed, {k: [cur.get(k), merged.get(k)] for k in WATCHED if k in changed},
                    {k: digest(cur.get(k)) for k in changed} if old and col == "applications" else None)
        return self._find(col, cid, id), state

    def _rules(self, cid, col, id, doc, changed):
        """What must be true between fields. The check command looks for the same things in data that came from outside. Only a change of
        these fields is refused: when the dashboard took the consent back, a worker must still be able to finish and note the results."""
        if col == "clients":
            if {"start", "end"} & set(changed) and doc.get("start") and doc.get("end") and doc["end"] < doc["start"]:
                raise DbError("invalid", "The service ends before it starts.")
            for k in {"email", "phone"} & set(changed) & set(doc):
                if other := self.holder(k, doc[k], cid):
                    raise DbError("duplicate", f"{other} has the {k} {doc[k]} already. One person is one client.")
            if {"status", "consent_on"} & set(changed) and cid != OWNER and doc.get("status") == "active" and not doc.get("consent_on"):
                raise DbError("invalid", f"{doc.get('name')} can't be active yet: consent_on is missing (the day they agreed that we keep "
                                         "their details and apply for them).")
        elif cid != OWNER and self.cols[col].get("documents", {}).get(id, {}).get("shared"):
            raise DbError("invalid", f"{col}/{id} is the same for all clients. Save it for 'me'.")
        elif cid != OWNER and (col, id) == ("settings", "schedule") and doc.get("mode") == "auto_submit":
            r = self.client(cid)
            if not r.get("consent_submit_on"):
                raise DbError("invalid", f"{cid} has not agreed to sending without asking: consent_submit_on is missing. Use the mode prepare.")

    # ---- clients
    def holder(self, kind, value, but):
        """The id of another client (not `but`) who has this email address or phone number, else None. Made-up people do not count."""
        mine = contact_key(kind, value)
        return next((r["id"] for r in self._rows(f"SELECT id, {q(kind)} v FROM clients WHERE id<>? AND id NOT LIKE 'demo-%' AND {q(kind)} "
                                                 "IS NOT NULL", (but,)) if contact_key(kind, r["v"]) == mine), None) if mine else None

    def _cid(self, cid):
        if not isinstance(cid, str) or not CLIENT_ID.fullmatch(cid) or RESERVED.fullmatch(cid):
            raise DbError("invalid", "A client id has 1 to 40 small letters, digits or hyphens, such as nora-byrne.")
        return cid

    def _need(self, cid):
        if not self._one("SELECT 1 FROM clients WHERE id=?", (self._cid(cid),)):
            raise DbError("not_found", f"There is no client '{cid}'.")
        return cid

    def _free_id(self, col, cid, base):
        """base, or base-2, base-3 ... when it is taken."""
        id, n = base, 2
        while self._find(col, cid, id) or (col == "clients" and RESERVED.fullmatch(id)):
            id, n = f"{base}-{n}", n + 1
        return id

    def clients(self, status=None):
        sql, args = self._filter("clients", {"status": status} if status else None)
        rows = self._rows(f"SELECT * FROM clients WHERE {' AND '.join(['1', *sql])} ORDER BY id<>'me', name COLLATE NOCASE, id", args)
        return [self._doc("clients", r) for r in rows]

    def _ids(self):
        return [r[0] for r in self._rows("SELECT id FROM clients ORDER BY id<>'me', id")]

    def client(self, cid):
        return self._find("clients", None, self._cid(cid))

    def save_client(self, client, actor="cli", if_rev=None):
        """Adds a client or changes one (only the given fields). Without an id it gets one made from the name: nora-byrne."""
        if not isinstance(client, dict):
            raise DbError("invalid", "A client is an object with names and values.")
        with self.batch() as c:
            cid = client.get("id") or self._free_id("clients", None, slug(client.get("name"))[:36].strip("-"))
            return self._put(c, self._cid(cid), "clients", cid, client, actor, if_rev=if_rev)

    def delete_client(self, cid, actor="cli", if_rev=None):
        """Everything about one person, also the list of their files, their history and their API keys. Returns {collection: how many}.
        Only the places of their documents in the dashboard are kept, until push has deleted them there too."""
        with self.batch() as c:
            if self._need(cid) == OWNER:
                raise DbError("forbidden", "The owner can't be deleted.")
            if if_rev is not None and self.client(cid)["rev"] != if_rev:
                raise DbError("stale", "This was changed in the meantime. Read it again, then delete it.")
            n = {col: c.execute(f"SELECT count(*) FROM {q(col)} WHERE client_id=?", (cid,)).fetchone()[0]
                 for col in self.cols if col != "clients"}
            c.execute("DELETE FROM clients WHERE id=?", (cid,))    # every other table follows (ON DELETE CASCADE)
            c.execute("DELETE FROM events WHERE client_id=?", (cid,))
            c.execute("DELETE FROM remote WHERE client_id=? AND conn<>'dashboard'", (cid,))
            c.execute("UPDATE remote SET remote_id=NULL, digest=NULL, base=NULL, sent=NULL, raw=NULL WHERE client_id=?", (cid,))
            c.execute("DELETE FROM api_replies WHERE client_id IS NULL")       # the answer to an import can name anybody
            self._event(c, cid, actor, "deleted", "clients", cid)
        with self._lock:
            if not self._deep:                                    # nothing of it stays in the file next to the database; while another
                self._c.execute("PRAGMA busy_timeout=1000")       # program reads for longer than a second, it stays until the next time
                self._c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                self._c.execute(f"PRAGMA busy_timeout={WAIT * 1000}")
        return {col: k for col, k in n.items() if k}

    # ---- documents
    def _place(self, cid, col, id="x"):
        if self._spec(col)["scope"] == "record":
            raise DbError("invalid", "Clients have their own calls: clients, client, save_client, delete_client.")
        if not isinstance(id, str) or not DOC_ID.fullmatch(id):
            raise DbError("invalid", "An id has 1 to 200 letters, digits or the signs - _ . : @ + ~")
        return self._need(cid)

    def get(self, cid, col, id):
        self._place(cid, col, id)
        return self._find(col, cid, id)

    def put(self, cid, col, doc, actor="cli", replace=False, if_rev=None):
        """Saves a document by its id: only the given fields (null clears one), or all of it with replace=True.
        if_rev: only when the document still has this rev (0: only when it is not there yet), else DbError stale."""
        id = doc.get("id") if isinstance(doc, dict) else None
        with self.batch() as c:
            self._place(cid, col, id)
            return self._put(c, cid, col, id, doc, actor, replace, if_rev=if_rev)

    def twin(self, cid, col, doc):
        """The document that is already there for the same thing (applications: the same link, or company and role), or None."""
        spec, words = self._spec(col), [doc.get(k) for k in self._spec(col).get("id_from", [])]
        if doc.get("id"):
            return self._find(col, cid, doc["id"])
        if col == "applications":
            for key, v in (("link_key", job_link(doc.get("link"))), ("job_key", job_key(doc.get("company"), doc.get("role")))):
                r = v and self._one(f"SELECT * FROM applications WHERE client_id=? AND {key}=? ORDER BY created, id", (cid, v))
                if r:
                    return self._doc(col, r)
        return self._find(col, cid, slug(*words)) if spec.get("once") and any(words) else None

    def add(self, cid, col, doc, actor="cli"):
        """Adds a document unless the same one is there (see twin): then that one comes back and nothing changes."""
        if not isinstance(doc, dict):
            raise DbError("invalid", "A document is an object with names and values.")
        with self.batch() as c:
            self._place(cid, col, doc.get("id") or "x")
            there = self.twin(cid, col, doc)
            if not there and col == "applications" and doc.get("id"):
                there = self.twin(cid, col, {**doc, "id": None})
            if there:
                return there, "duplicate"
            words = [doc.get(k) for k in self.cols[col].get("id_from", [])]
            id = doc.get("id") or (self._free_id(col, cid, slug(*words)) if any(words) else uuid.uuid4().hex[:16])
            return self._put(c, cid, col, id, doc, actor)

    def remove(self, cid, col, id, actor="cli", if_rev=None):
        self._place(cid, col, id)
        with self.batch() as c:
            old = self._find(col, cid, id)
            if not old:
                return False
            if if_rev is not None and old["rev"] != if_rev:
                raise DbError("stale", "This was changed in the meantime. Read it again, then delete it.")
            c.execute(f"DELETE FROM {q(col)} WHERE client_id=? AND id=?", (cid, id))
            self._event(c, cid, actor, "deleted", col, id)
            return True

    # ---- lists
    def _filter(self, col, where):
        """{"status": "applied"}, {"status": ["applied", "offer"]}, {"date>=": "2026-12-01"}, {"date": None} as SQL.
        Operators: = != > >= < <="""
        spec = self._spec(col)
        fields = {**spec["fields"], **spec.get("derived", {}), "id": {"type": "text"}, "rev": {"type": "int"},
                  "created": {"type": "time"}, "updated": {"type": "time"}}
        sql, args = [], []
        for key, v in (where or {}).items():
            m = re.fullmatch(r"([A-Za-z_]\w*)(>=|<=|!=|>|<|=)?", str(key), re.A)
            f = fields.get(m.group(1)) if m else None
            if not f or f["type"] in ("list", "map"):
                raise DbError("invalid", f"You can't filter {spec['label'].lower()} by '{str(key)[:40]}'.")
            name, op = q(m.group(1)), m.group(2) or "="
            kind = {k: x for k, x in f.items() if k not in ("min", "max")}      # a filter may ask for what no record can have
            try:
                vals = [read_value(kind, x) for x in (v if isinstance(v, (list, tuple, set)) else [v])]
            except ValueError as e:
                raise DbError("invalid", f"{m.group(1)} {e}.") from None
            if op in ("=", "!="):
                some = [x for x in vals if x is not None]
                part = f"({name} IN ({','.join('?' * len(some))}){f' OR {name} IS NULL' if None in vals else ''})"
                sql.append(part if op == "=" else f"NOT ifnull({part}, 0)")
                args += some
            elif len(vals) != 1 or vals[0] is None:
                raise DbError("invalid", f"{key} needs one value.")
            else:
                sql.append(f"{name} {op} ?")
                args += vals
        return sql, args

    def _order(self, col, order):
        f = self._spec(col)["fields"].get(order, {"type": "text"} if order in META else None) if isinstance(order, str) else None
        if not f or f["type"] in ("list", "map"):
            raise DbError("invalid", f"You can't sort {self.cols[col]['label'].lower()} by '{str(order)[:40]}'.")
        return q(order)

    def _select(self, cid, col, where, order, desc, limit, offset=0, more=(), more_args=()):
        sql, args = self._filter(col, where)
        name = self._order(col, order)
        if any(not isinstance(n, int) or isinstance(n, bool) or n < 0 for n in (limit or 0, offset)):
            raise DbError("invalid", "limit and offset are whole numbers from 0.")
        way = "DESC" if desc else "ASC"
        rows = self._rows(f"SELECT * FROM {q(col)} WHERE {' AND '.join([self._whose(cid, col), *sql, *more])} "
                          f"ORDER BY {name} {way}, id {way} LIMIT ? OFFSET ?",
                          (cid, *args, *more_args, -1 if limit is None else limit, offset))
        return [self._doc(col, r) for r in rows]

    @staticmethod
    def _whose(cid, col):
        """The first condition of every list: only this client. cid is None for the list of all clients itself."""
        return "client_id=?" if col != "clients" else "id=?" if cid is not None else "? IS NULL"

    def list(self, cid, col, where=None, order=None, desc=False, limit=None, offset=0):
        self._place(cid, col)
        return self._select(cid, col, where, order or "created", desc, limit, offset)

    def page(self, cid, col, where=None, order=None, desc=False, limit=100, cursor=None, since=None):
        """One page of a list for programs: {"items": [...], "next": cursor or None}. New and changed records do not shift the pages.
        since: only what was saved in this database at that time or later (what was deleted is in changes).
        page(None, "clients") is the list of the clients; page("nora", "clients") only nora."""
        if col != "clients":
            self._place(cid, col)
        order, more, args = order or "created", [], []
        name = self._order(col, order)
        if since is not None:
            t = moment(since)
            if not t:
                raise DbError("invalid", f"updated_since {MUST['time']}.")
            more.append("id IN (SELECT doc_id FROM events WHERE collection=? AND ts>=?" + (" AND client_id=?)" if cid is not None else ")"))
            args += [col, stamp(t), *([cid] if cid is not None else [])]
        if cursor:
            try:
                was, was_desc, v, id = json.loads(base64.urlsafe_b64decode(str(cursor).encode() + b"=="))
                if (was, was_desc) != (order, bool(desc)) or isinstance(v, (list, dict)) or not isinstance(id, str):
                    raise ValueError
            except (ValueError, TypeError):
                raise DbError("invalid", "This cursor belongs to another list. Start again without it.") from None
            # null comes first, or last with desc; a row with the same value comes after it by its id
            after = {(False, True): f"{name} IS NOT NULL", (False, False): f"{name}>?",
                     (True, True): "0", (True, False): f"({name}<? OR {name} IS NULL)"}
            more.append(f"({after[bool(desc), v is None]} OR ({name} IS ? AND id{'<' if desc else '>'}?))")
            args += [*([] if v is None else [v]), v, id]
        with self.reading():
            items = self._select(cid, col, where, order, desc, limit + 1, 0, more, args)
            if len(items) <= limit:
                return {"items": items, "next": None}
            last = items[limit - 1]["id"]
            value = self._one(f"SELECT {name} FROM {q(col)} WHERE {self._whose(cid, col)} AND id=?", (cid, last))[0]
        cursor = base64.urlsafe_b64encode(dumps([order, bool(desc), value, last]).encode()).decode().rstrip("=")
        return {"items": items[:limit], "next": cursor}

    # ---- change feed
    def last_seq(self):
        r = self._one("SELECT seq FROM sqlite_sequence WHERE name='events'")
        return r[0] if r else 0

    def changes(self, since=0, cid=None, limit=500):
        """What changed after the number since, oldest first. Ask again with "next". values: the old and the new value of status, date and
        board_stage; for the action conflict the value that was not used and the one that was."""
        if any(not isinstance(n, int) or isinstance(n, bool) or n < 0 for n in (since, limit)):
            raise DbError("invalid", "since and limit are whole numbers from 0.")
        where, args = ("AND client_id=?", (self._cid(cid),)) if cid is not None else ("", ())
        items = []
        for r in self._rows(f"SELECT * FROM events WHERE seq>? {where} ORDER BY seq LIMIT ?", (since, *args, limit)):
            e = {"seq": r["seq"], "ts": r["ts"], "client": r["client_id"], "actor": r["actor"], "action": r["action"],
                 "collection": r["collection"], "id": r["doc_id"], "fields": json.loads(r["fields"])}
            items.append({**e, "values": json.loads(r["vals"])} if r["vals"] else e)
        return {"items": items, "next": items[-1]["seq"] if items else since}

    # ---- who works on what
    def _until(self, step, worker, seconds):
        if not isinstance(step, str) or not STEP.fullmatch(step) or not isinstance(worker, str) or not 0 < len(worker.strip()) <= 100:
            raise DbError("invalid", "A claim needs a step (small letters, digits, hyphens) and the name of the worker "
                                     "(at most 100 characters).")
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 1 <= seconds <= 86400:
            raise DbError("invalid", "A claim lasts 1 to 86400 seconds.")
        return stamp(dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=seconds))

    def claim(self, cid, step, worker, seconds=900):
        """This worker does this step for this client now; until then nobody else can claim it. After that time it is free again."""
        until = self._until(step, worker, seconds)
        with self.batch() as c:
            self._need(cid)
            t = now()
            r = c.execute("SELECT * FROM leases WHERE client_id=? AND step=? AND until>?", (cid, step, t)).fetchone()
            if r and r["worker"] != worker:
                raise DbError("busy", f"{r['worker']} works on '{step}' for {cid} until {r['until'][11:16]} UTC.")
            c.execute("INSERT INTO leases (client_id,step,worker,since,until) VALUES (?,?,?,?,?) ON CONFLICT(client_id,step) "
                      "DO UPDATE SET worker=excluded.worker, since=excluded.since, until=excluded.until",
                      (cid, step, worker, r["since"] if r else t, until))
        return {"client": cid, "step": step, "worker": worker, "until": until}

    def renew(self, cid, step, worker, seconds=900):
        """More time for the worker that holds the claim. When the time was over and somebody else took it: DbError busy."""
        until = self._until(step, worker, seconds)
        with self.batch() as c:
            r = c.execute("SELECT worker FROM leases WHERE client_id=? AND step=?", (self._need(cid), step)).fetchone()
            if not r:
                raise DbError("not_found", f"Nobody has claimed '{step}' for {cid}.")
            if r["worker"] != worker:
                raise DbError("busy", f"{r['worker']} works on '{step}' for {cid} now.")
            c.execute("UPDATE leases SET until=? WHERE client_id=? AND step=?", (until, cid, step))
        return {"client": cid, "step": step, "worker": worker, "until": until}

    def release(self, cid, step, worker):
        self._cid(cid)
        with self.batch() as c:
            return c.execute("DELETE FROM leases WHERE client_id=? AND step=? AND worker=?", (cid, str(step), str(worker))).rowcount > 0

    def leases(self):
        return [{"client": r["client_id"], "step": r["step"], "worker": r["worker"], "since": r["since"], "until": r["until"]}
                for r in self._rows("SELECT * FROM leases WHERE until>? ORDER BY client_id, step", (now(),))]

    # ---- the same document in another system
    def remote(self, cid, conn, col, id):
        r = self._one("SELECT * FROM remote WHERE client_id=? AND conn=? AND collection=? AND doc_id=?", (self._cid(cid), conn, col, id))
        if not r:
            return None
        return {"remote_id": r["remote_id"], "digest": r["digest"], "base": json.loads(r["base"] or "null"), "at": r["at"]}

    def set_remote(self, cid, conn, col, id, remote_id, digest, base=None):
        self._spec(col)
        with self.batch():
            self._link(self._need(cid), conn, col, id, remote_id=remote_id, digest=digest, base=None if base is None else dumps(tidy(base)))

    def _link(self, cid, conn, col, id, **vals):
        """Remembers something about a document in another system; the columns that are not named stay as they are."""
        vals = {"client_id": cid, "conn": conn, "collection": col, "doc_id": id, "at": now(), **vals}
        with self.batch() as c:
            c.execute(f"INSERT INTO remote ({','.join(vals)}) VALUES ({','.join('?' * len(vals))}) "
                      "ON CONFLICT(client_id,conn,collection,doc_id) DO UPDATE SET "
                      + ", ".join(f"{k}=excluded.{k}" for k in list(vals)[4:]), list(vals.values()))

    # ---- data/applications.json
    def applications_file(self, cid):
        """All applications of one client in the shape of data/applications.json: {id: fields}."""
        seq = self.last_seq()                                     # first the number, so that a change in between is not missed
        out = Applications((d["id"], {**self.fields("applications", d), "updated": d["updated"][:10]})
                           for d in self.list(cid, "applications", order="id"))
        out.seq = seq
        return out

    def save_applications_file(self, cid, apps, actor="cli"):
        """Saves the whole file back: every difference is a change made in the file, except a value that the database itself had since the
        file was read or last saved. That is an old copy, and the newer value of the database (from the dashboard, another worker) stays.
        A job that is not in the file stays; remove() deletes one. Returns {"created", "updated", "same", "conflicts"}."""
        self._need(cid)
        n = {"created": 0, "updated": 0, "same": 0, "conflicts": 0}
        with self.batch() as c:
            mark = self._one("SELECT version FROM remote WHERE client_id=? AND conn='file' AND collection='applications' AND doc_id=''",
                             (cid,))
            since = getattr(apps, "seq", None)
            since = since if since is not None else mark[0] if mark else None
            had, deleted = {}, set()                              # {(id, field): codes of the values the database had since then}
            for r in self._rows("SELECT * FROM events WHERE client_id=? AND collection='applications' AND seq>?", (cid, since or 0)):
                old = json.loads(r["old"] or "{}")
                for k in json.loads(r["fields"]) if r["action"] in ("created", "updated") else ():
                    had.setdefault((r["doc_id"], k), set()).add(old.get(k) or digest(None))
                (deleted.add if r["action"] == "deleted" else deleted.discard)(r["doc_id"])
            for id, row in apps.items():
                self._place(cid, "applications", id)
                mine, theirs = self._find("applications", cid, id), self.clean("applications", row, strict=False)
                if not mine:
                    state = "same" if id in deleted else self._put(c, cid, "applications", id, row, actor, strict=False)[1]
                    n[state] += 1
                    continue
                # a field that is gone in a whole row was cleared in the file; part of a row, or the first save, clears nothing
                whole = since is not None and theirs.get("company") and theirs.get("role")
                change = {k: theirs.get(k) for k in {**theirs, **(self.fields("applications", mine) if whole else {})}
                          if not same(theirs.get(k), mine.get(k)) and digest(theirs.get(k)) not in had.get((id, k), ())}
                both = {k: [mine.get(k), v] for k, v in change.items() if (id, k) in had and since is not None}
                n[self._put(c, cid, "applications", id, change, actor, strict=False)[1]] += 1
                if both:
                    n["conflicts"] += 1
                    self._event(c, cid, actor, "conflict", "applications", id, both, both)
            self._link(cid, "file", "applications", "", version=self.last_seq())
        return n

    # ---- numbers
    def _zone(self, cid):
        """The time zone of this client's plan: the plan here, else the one in their folder."""
        import run_schedule
        return (self._find("settings", cid, "schedule") or {}).get("timezone") or run_schedule.zone_name(cid)

    def today(self, cid):
        """Today on the clock of this client's plan."""
        return today(self._zone(cid))

    def stats(self, cid=None):
        """The numbers of one client, or {client: numbers} of all. today and week: jobs applied for (days of their plan, a week starts on Monday);
        applied, interview, offer, rejected: jobs with that status now; waiting: jobs that need a person before they can be sent;
        target: the daily target; last: the newest change; at: now."""
        ids = [self._need(cid)] if cid is not None else self._ids()
        at, out, rows = now(), {}, {}
        days = {i: self.today(i) for i in ids}
        only, args = ("WHERE client_id=?", (cid,)) if cid is not None else ("", ())
        for day in set(days.values()):                                        # nearly always one, never more than three
            monday = day - dt.timedelta(days=day.weekday())
            rows.update({r["client_id"]: r for r in self._rows(
                f"""SELECT client_id, sum(day=?) today, sum(day>=? AND day<=?) week, sum(status='applied') applied,
                    sum(status='interview') interview, sum(status='offer') offer, sum(status='rejected') rejected,
                    sum(handoff IS NOT NULL AND status IN ('shortlisted','tailored')) waiting, max(updated) last
                    FROM (SELECT client_id, status, handoff, updated,
                          CASE WHEN status IN ({','.join('?' * len(SENT))}) THEN date END day FROM applications {only})
                    GROUP BY client_id""", (str(day), str(monday), str(day), *SENT, *args)) if days.get(r["client_id"]) == day})
        goals = {r["client_id"]: json.loads(r["extra"] or "{}").get("daily_target")
                 for r in self._rows("SELECT client_id, extra FROM settings WHERE id='schedule'")}
        for i in ids:
            r = rows.get(i)
            out[i] = {**{k: (r[k] or 0) if r else 0 for k in ("today", "week", "applied", "interview", "offer", "rejected", "waiting")},
                      "target": goals.get(i), "last": r["last"] if r else None, "at": at}
        return out if cid is None else out[cid]

    # ---- looking for mistakes
    def check(self, cid=None, fix=False, actor="check"):
        """What is wrong in the data: [{client, collection, id, problem, text, can_fix, fixed}]. fix=True puts right what is certain
        (look at the text of each); the rest needs a person. Make a backup() first."""
        found = []
        with self.batch() if fix else self.reading() as c:
            def say(problem, who, col, id, text, do=None):
                if fix and do:
                    do()
                found.append({"client": who, "collection": col, "id": id, "problem": problem, "text": text,
                              "can_fix": bool(do), "fixed": bool(fix and do)})

            def put(who, col, id, **change):
                return lambda: self._put(c, who, col, id, change, actor, strict=False)

            def drop(who, col):
                return lambda: c.execute(f"DELETE FROM {q(col)} WHERE client_id=?", (who,))

            tables = [(col, spec) for col, spec in self.cols.items() if col != "clients"]
            for col, spec in tables:
                for r in self._rows(f"SELECT client_id, count(*) n FROM {q(col)} WHERE client_id NOT IN (SELECT id FROM clients) "
                                    "GROUP BY 1"):
                    who = r["client_id"]
                    if cid in (None, who):
                        say("no_client", who, col, None, f"{r['n']} {spec['label'].lower()} of a client that is gone. Fix: delete them.",
                            drop(who, col))
            for who in [self._need(cid)] if cid is not None else self._ids():
                self._check_client(who, self.today(who).isoformat(), say, put)
                self._check_jobs(who, self._zone(who), say, put, actor)
                for col, spec in tables:
                    for r in self._rows(f"SELECT id, extra FROM {q(col)} WHERE client_id=? AND extra IS NOT NULL", (who,)):
                        self._check_values(who, col, r["id"], json.loads(r["extra"]), say)
                    for k, to in [(k, f["ref"]) for k, f in spec["fields"].items() if "ref" in f]:
                        for r in self._rows(f"SELECT id, {q(k)} v FROM {q(col)} t WHERE client_id=? AND {q(k)} IS NOT NULL AND NOT EXISTS "
                                            f"(SELECT 1 FROM {q(to)} r WHERE r.client_id=t.client_id AND r.id=t.{q(k)})", (who,)):
                            say("lost_link", who, col, r["id"], f"It belongs to {to}/{r['v']}, which is gone. Fix: clear {k}.",
                                put(who, col, r["id"], **{k: None}))
        return found

    def _check_client(self, cid, day, say, put):
        r, plan = self.client(cid), self._find("settings", cid, "schedule") or {}
        if cid == OWNER:
            return
        if r.get("end") and r["end"] < day and r.get("status") != "ended":
            say("ended", cid, "clients", cid, f"The service ended on {r['end']}, but the status is {r.get('status')}. Fix: ended.",
                put(cid, "clients", cid, status="ended"))
        elif r.get("status") == "active" and not r.get("consent_on"):
            say("no_consent", cid, "clients", cid, "Active, but it is not noted when they agreed to the service (consent_on). Fix: paused.",
                put(cid, "clients", cid, status="paused"))
        if plan.get("mode") == "auto_submit" and not r.get("consent_submit_on"):
            say("no_consent", cid, "settings", "schedule", "Sends without asking, but it is not noted that they agreed to that "
                "(consent_submit_on). Fix: mode prepare.", put(cid, "settings", "schedule", mode="prepare"))
        extra = self._one("SELECT extra FROM clients WHERE id=?", (cid,))[0]
        self._check_values(cid, "clients", cid, json.loads(extra or "{}"), say)

    def _check_values(self, cid, col, id, extra, say):
        """Values that wait in extra because they do not fit their field."""
        for k, f in self._known(col, id).items():
            if k in extra and (col, k) != ("applications", "status"):      # that one has its own line
                try:
                    read_value(f, extra[k], extra)
                except ValueError as e:
                    say("misfit", cid, col, id, f"{f['label']} ({k}) {e}. It is kept as it was.")

    def _check_jobs(self, cid, zone, say, put, actor):
        import run_schedule
        clock = run_schedule.tz(zone)

        def day(v):
            """the day of a time on the clock of their plan"""
            t = moment(v)
            return (t.astimezone(clock) if t and t.tzinfo else t).date().isoformat() if t else None

        jobs = "FROM applications WHERE client_id=? AND"
        for r in self._rows(f"SELECT id, extra, date, applied_at {jobs} status IS NULL", (cid,)):
            was = json.loads(r["extra"] or "{}").get("status")
            better = "applied" if r["date"] or r["applied_at"] else "shortlisted"
            say("status", cid, "applications", r["id"], f"The status is {repr(was) if was else 'missing'}. Fix: {better}.",
                put(cid, "applications", r["id"], status=better))
        for r in self._rows(f"SELECT id, status, applied_at, activity {jobs} date IS NULL "
                            "AND status IN ('applied','interview','offer','rejected')", (cid,)):
            log = [a for a in json.loads(r["activity"] or "[]") if isinstance(a, dict)]
            sent = [day(a["at"]) for a in log if a.get("to") == "applied" and moment(a.get("at"))]
            d = day(r["applied_at"]) or (min(sent) if sent else None)
            say("no_date", cid, "applications", r["id"], f"The status is {r['status']}, but the day it was sent is missing. "
                + (f"Fix: {d}." if d else "Fill in date."), put(cid, "applications", r["id"], date=d) if d else None)
        far = {"tailored": 1, "dropped": 2, "applied": 3, "interview": 4, "rejected": 5, "offer": 6}
        for key, what in (("link_key", "the same link"), ("job_key", "the same company and role")):
            for g in self._rows(f"SELECT {key} k {jobs} {key} IS NOT NULL GROUP BY 1 HAVING count(*)>1", (cid,)):
                twins = [self._doc("applications", r) for r in self._rows(f"SELECT * {jobs} {key}=? ORDER BY created, id", (cid, g["k"]))]
                if key == "link_key" and not own_page(twins[0].get("link")):
                    continue                                      # a careers page that several jobs share
                if key == "job_key" and len({link_key(d.get("link")) for d in twins}) == 1 and twins[0].get("link"):
                    continue                                      # already said for the link
                best = max(twins, key=lambda d: (far.get(d.get("status"), 0), d["updated"]))
                rest = [d["id"] for d in twins if d is not best]
                text = f"{', '.join(rest)} {'is' if len(rest) == 1 else 'are'} the same job ({what}). "
                if key == "link_key":
                    say("duplicate", cid, "applications", best["id"], text + "Fix: make them one.",
                        lambda best=best, twins=twins: self._join(cid, best, twins, actor))
                else:
                    say("duplicate", cid, "applications", best["id"], text + "Look whether it is one job; then delete one.")

    def _join(self, cid, best, twins, actor):
        """Two records of one job become one: the one that is furthest keeps its values, the others fill the gaps and the history."""
        with self.batch() as c:
            change, log = {}, []
            for d in twins:
                log += [a for a in d.get("activity") or [] if a not in log]
                change = {**change, **{k: v for k, v in self.fields("applications", d).items() if k not in best and k not in change}}
            if log:
                change["activity"] = sorted(log, key=lambda a: str(a.get("at") or "") if isinstance(a, dict) else "")
            self._put(c, cid, "applications", best["id"], change, actor, strict=False)
            for d in twins:
                if d is best:
                    continue
                for col, spec in self.cols.items():
                    for k in [k for k, f in spec["fields"].items() if f.get("ref") == "applications"]:
                        for r in self._rows(f"SELECT id FROM {q(col)} WHERE client_id=? AND {q(k)}=?", (cid, d["id"])):
                            self._put(c, cid, col, r["id"], {k: best["id"]}, actor, strict=False)
                self.remove(cid, "applications", d["id"], actor)

    # ---- safety copies
    def backup(self, file=None):
        """A copy of everything in one file, checked. Returns its name. It holds personal data: keep it as safe as the database."""
        if not file and self.path == ":memory:":
            raise DbError("invalid", "This database is only in memory: give the backup a file name.")
        name, n = f"{self.path}.{dt.datetime.now():%Y%m%d-%H%M%S}", 1
        while not file or (n > 1 and os.path.exists(file)):       # a second one in the same second
            file, n = f"{name}{f'-{n}' if n > 1 else ''}.bak", n + 1
        file = os.path.abspath(file)
        if os.path.exists(file):
            raise DbError("invalid", f"There is already a file {file}. Choose another name.")
        os.makedirs(os.path.dirname(file), exist_ok=True)
        with contextlib.closing(sqlite3.connect(file)) as copy:
            os.chmod(file, 0o600)
            with self._lock:
                self._c.backup(copy)
            copy.execute("PRAGMA journal_mode=DELETE")            # one file, nothing next to it
            if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise DbError("invalid", f"The backup {file} is not whole. Look at the disk, then try again.")
        return file

    def restore(self, file):
        """Everything as it was in that backup. Returns {"saved": the backup of what was there until now, "back": clients who were deleted
        after that backup and are now there again}. The API keys stay as they are now: a key that was taken back does not work again."""
        if not os.path.isfile(file):
            raise DbError("not_found", f"There is no file {file}.")
        with contextlib.closing(sqlite3.connect(pathlib.Path(file).absolute().as_uri() + "?mode=ro&immutable=1", uri=True)) as src:
            made = None
            with contextlib.suppress(sqlite3.DatabaseError):
                if src.execute("PRAGMA integrity_check").fetchone()[0] == "ok":
                    made = src.execute("SELECT value FROM meta WHERE key='version'").fetchone()
            if not made:
                raise DbError("invalid", f"{file} is not a whole backup of ApplyJet. Nothing was changed.")
            if int(made[0]) > self.schema["version"]:
                raise DbError("forbidden", "This backup was made by a newer ApplyJet. Update ApplyJet first. Nothing was changed.")
            safe, seq, keys = self.backup(), self.last_seq(), [tuple(r) for r in self._rows("SELECT * FROM api_keys")]
            gone = {r[0] for r in self._rows("SELECT client_id FROM events WHERE collection='clients' AND action='deleted'")}
            with self._lock:
                self._retry(None, lambda: src.backup(self._c))
                self._retry("PRAGMA journal_mode=WAL")
        self._migrate()
        with self.batch() as c:                                   # programs that follow the change feed go on counting and read all again
            c.execute("UPDATE sqlite_sequence SET seq=max(seq, ?) WHERE name='events'", (seq,))
            ids = self._ids()
            for i in ids:
                self._event(c, i, "restore", "restored", "clients", i)
            c.execute("DELETE FROM api_keys")
            for k in keys:
                if k[2] is None or k[2] in ids:
                    c.execute(f"INSERT INTO api_keys VALUES ({','.join('?' * len(k))})", k)
        return {"saved": safe, "back": sorted(gone & set(ids))}


# ------------------------------------------------------------------ the command line --
def save_file(path, text, bom=False):
    """Writes a whole file or nothing, and only this user may read it (it can hold personal data)."""
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8-sig" if bom else "utf-8", newline="") as f:
            os.chmod(tmp, 0o600)
            for part in [text] if isinstance(text, str) else text:
                f.write(part)
        os.replace(tmp, path)
    except OSError as e:
        raise DbError("invalid", f"{path} can't be written ({e.strerror or e}).") from None
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return path


def folder_of(store, cid):
    """The folder of a client who still has one, else None. Only for the database that the other tools work in, not for a copy of it."""
    import ws
    main, home = os.environ.get("APPLYJET_DB") or os.path.join(ROOT, "data", "applyjet.db"), os.path.join(ws.clients_dir(), cid)
    mine = os.path.exists(main) and os.path.exists(store.path) and os.path.samefile(main, store.path)
    return home if mine and os.path.isfile(os.path.join(home, "client.json")) else None


def _about(file):
    """The people that a file says it is about; nobody when it does not say it."""
    import db_sync as sync
    try:
        if not file.lower().endswith((".csv", ".tsv")):
            return sync.read([file]).about
        with open(file, encoding="utf-8-sig", newline="") as f:
            rows = csv.reader(f)
            return {r[0] for r in rows if r} if next(rows, [""])[0] == "client" else set()
    except (DbError, OSError, ValueError):
        return set()


def _given(name, client):
    """A file that somebody named (also collection=file): in the current folder, in the client's, or in data/private. A file in the folder
    of another person is refused, and a run for one client only gets a file of data/private that says it is about that client."""
    import ws
    col, eq, file = name.partition("=")
    if not eq or os.path.exists(name):
        col, eq, file = "", "", name
    near = file if os.path.exists(file) else os.path.join(PRIVATE, file)
    if os.path.exists(near) and ws._inside(near, PRIVATE):
        if only() and not ws._inside(near, os.path.join(PRIVATE, only())) and _about(near) != {only()}:
            raise DbError("forbidden", f"{name} does not say that it is about {only()} and nobody else, and this run works for {only()} only.")
        return col + eq + near
    try:
        return col + eq + ws.find(file, client or OWNER)
    except ws.WsError as e:
        raise DbError("forbidden", str(e)) from None


def _target(name, client):
    """Where a file with personal data is written: never into the main folder of the repo, not into the folder of another person, and for one
    client not over a file in data/private that is about others."""
    import ws
    path = os.path.abspath(name)
    if os.path.normcase(os.path.dirname(path)) == os.path.normcase(ROOT):
        path = os.path.join(PRIVATE, os.path.basename(path))
    if ws._inside(path, PRIVATE):
        if client not in (None, OWNER) and os.path.exists(path) and not ws._inside(path, os.path.join(PRIVATE, client)) and _about(path) != {client}:
            raise DbError("forbidden", f"There is already a file {path}, and it does not say that it is about {client} and nobody else. Take "
                                       f"another name, such as data/private/{client}/{os.path.basename(path)}")
    elif ws.whose(path) not in (None, OWNER, client):
        raise DbError("forbidden", f"{name} is in the folder of {ws.whose(path)}. Take another place.")
    return path


def table(heads, rows):
    def cell(v):
        v = re.sub(r"\s+", " ", "" if v is None else dumps(v) if isinstance(v, (list, dict)) else str(v))
        return v if len(v) <= 48 else v[:45] + "..."
    cells = [[cell(v) for v in r] for r in [heads, *rows]]
    wide = [max(map(len, col)) for col in zip(*cells)]
    lines = ["  ".join(v.ljust(w) for v, w in zip(r, wide)).rstrip() for r in cells]
    return "\n".join([lines[0], "  ".join("-" * w for w in wide), *lines[1:]])


def saved(path, text):
    file = save_file(path, text)
    return {"file": file}, f"Saved: {file}"


def count(n, one, many=None):
    return f"{n:,} {one if n == 1 else many or one + 's'}"


def _notes(lines, notes):
    return "\n".join([*lines, *(f"- {n}" for n in notes)])


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise DbError("invalid", f"{message[:1].upper()}{message[1:]}. Help: python tools/{self.prog.split()[0]} --help")


# Every command: (store, options) gives (what --json prints, what a person reads) and, when something is left to do, exit code 1.
def cmd_init(s, a):
    n = {"file": os.path.abspath(s.path), "version": s.schema["version"], "clients": len(s.clients()),
         "applications": s._one("SELECT count(*) FROM applications")[0]}
    return n, f"{n['file']} is ready: {count(n['clients'], 'client')}, {count(n['applications'], 'application')}."


def cmd_import(s, a):
    import db_sync as sync
    total, files = {"created": 0, "updated": 0, "same": 0, "notes": []}, []
    names, tables = dict(m.partition("=")[::2] for m in a.map or []), []
    for f in a.files:
        (tables if f.lower().endswith((".csv", ".tsv")) else files).append(_given(f, a.client))
    snap = sync.read(files, s.schema) if files else None          # first all of them are read, so that a broken one changes nothing
    with s.batch():
        for f in tables:
            r = sync.load_csv(s, a.client or OWNER, a.collection, f, names)
            total = {k: total[k] + r[k] for k in total}
    if snap:
        r = sync.load(s, snap, a.client)
        total = {k: total[k] + r[k] for k in total}
    return total, _notes([f"{total['created']:,} created, {total['updated']:,} updated, {total['same']:,} the same."], total["notes"])


def cmd_export(s, a):
    import db_sync as sync
    who = a.client or OWNER
    with s.reading():
        text = (sync.csv_text(s, who, a.collection) if a.format == "csv" else sync.data_sql(s, who, a.dialect) if a.format == "sql"
                else json.dumps(sync.dump(s, who), ensure_ascii=False, indent=1) + "\n")
        if not a.out:
            return None, "".join(text).rstrip("\n")
        file = save_file(_target(a.out, a.client), text, bom=a.format == "csv")
    size = os.path.getsize(file)
    return {"file": file, "bytes": size}, f"Saved: {file} ({size / 1024:,.0f} KB). It holds personal data."


def cmd_list(s, a):
    spec, most = s._spec(a.collection), a.limit if a.limit is not None else None if a.json else 100
    where = conditions(spec, a.where)
    if a.collection == "clients":
        rows = s.page(a.client, "clients", where, a.order or "name", a.desc, limit=2 ** 31)["items"]
        rows = rows[a.offset:][:most or None]
    else:
        rows = s.list(a.client or OWNER, a.collection, where, a.order, a.desc, most or None, a.offset)
    if not rows:
        return [], f"No {spec['label'].lower()}."
    short = [n for n, f in spec["fields"].items() if f["type"] not in ("long", "list", "map")]
    first = [n for n in short if spec["fields"][n].get("required") or [n] in spec.get("indexes", [])]
    heads = ["id", *[*first, *(n for n in short if n not in first)][:5]] if short else ["id", "updated"]
    text = table(heads, [[r.get(h) for h in heads] for r in rows])
    return rows, text + (f"\nOnly the first {most}. All of them: --limit 0" if most and len(rows) == most else "")


def cmd_get(s, a):
    doc = s.client(a.id) if a.collection == "clients" else s.get(a.client or OWNER, a.collection, a.id)
    if not doc:
        raise DbError("not_found", f"There is no {a.collection}/{a.id}.")
    return doc, json.dumps(doc, ensure_ascii=False, indent=1)


def cmd_set(s, a):
    fields, doc = s._known(a.collection, a.id), {"id": a.id}
    for p in a.values:
        name, eq, v = p.partition("=")
        if not eq or not name.strip():
            raise DbError("invalid", f"Write field=value, such as status=applied. This is not it: {p[:40]}")
        try:
            doc[name.strip()] = typed(fields.get(name.strip()), v)
        except ValueError as e:
            raise DbError("invalid", f"{e}.") from None
    if name := next((n for n in CHECKED if n in doc), None) if a.collection == "applications" else None:
        raise DbError("forbidden", f"{name} can't be set or changed by hand: only the checks of ApplyJet write it "
                                   "(python tools/applyjet.py gates, open-check, apply).")
    doc, state = s.save_client(doc) if a.collection == "clients" else s.put(a.client or OWNER, a.collection, doc)
    return {"state": state, "doc": doc}, f"{a.collection}/{a.id}: {state}."


def cmd_remove(s, a):
    if a.collection == "clients":
        raise DbError("invalid", f"To delete a person with everything about them: python tools/clients.py delete {a.id}")
    if not s.remove(a.client or OWNER, a.collection, a.id):
        raise DbError("not_found", f"There is no {a.collection}/{a.id}.")
    return {"deleted": a.id}, f"{a.collection}/{a.id} is deleted."


def cmd_stats(s, a):
    n = {a.client: s.stats(a.client)} if a.client else s.stats()
    who = {c["id"]: c for c in s.clients()}
    keys = ("today", "target", "week", "applied", "interview", "offer", "rejected", "waiting")
    rows = [[i, who[i].get("name"), who[i].get("status"), *(x[k] for k in keys), (x["last"] or "")[:10]] for i, x in n.items()]
    if len(rows) > 1:
        rows.append(["all", "", "", *(sum(x[k] or 0 for x in n.values()) for k in keys), ""])
    return n, table(["client", "name", "status", *keys, "last change"], rows)


def cmd_check(s, a):
    saved = s.backup() if a.fix and s.path != ":memory:" and s.check(a.client) else None
    found = s.check(a.client, a.fix)
    left = [x for x in found if not x["fixed"]]
    lines = [f"{x['client']}  {x['collection']}/{x['id'] or '*'}: {'(fixed) ' if x['fixed'] else ''}{x['text']}" for x in found]
    lines.append("Nothing is wrong." if not found else f"{count(len(found), 'problem')}, {len(found) - len(left)} fixed."
                 + (" The rest needs a person." if a.fix and left else "" if a.fix else " To put right what says Fix: check --fix"))
    return {"problems": found, "backup": saved}, "\n".join(lines + ([f"Backup of before: {saved}"] if saved else [])), 1 if left else 0


def cmd_backup(s, a):
    file = s.backup(a.out and _target(a.out, None))
    return {"file": file}, f"Backup: {file}. It holds personal data."


def cmd_restore(s, a):
    if not a.yes:
        raise DbError("forbidden", f"Everything in {s.path} would be replaced by {a.file}. Add --yes to do it.")
    r = s.restore(_given(a.file, None))
    back = [f"{i} was deleted after that backup and is there again. If it has to stay deleted: python tools/clients.py delete {i} --yes"
            for i in r["back"]]
    return r, _notes([f"Restored from {a.file}. What was there before: {r['saved']}"], back)


def cmd_delete_client(s, a):
    c = s.client(a.id)
    if not c:
        raise DbError("not_found", f"There is no client '{a.id}'.")
    if home := folder_of(s, a.id):                                # else the next tool finds the folder and works for them again
        raise DbError("forbidden", f"{a.id} still has the folder {home}, and this command deletes only what is in the database. Nothing was "
                                   f"deleted. For both: python tools/clients.py delete {a.id} --yes")
    if not a.yes:
        raise DbError("forbidden", f"{c.get('name')} ({a.id}) and everything about them would be deleted. Add --yes to do it.")
    n = s.delete_client(a.id, "cli")
    what = ", ".join(f"{k:,} {s.cols[col]['label'].lower()}" for col, k in n.items()) or "no documents"
    return n, _notes([f"{c.get('name')} ({a.id}) is deleted: {what}."], [
        "Older backups and exports still hold their data: delete those too.",
        "If the dashboard has them too: push deletes them there."])


def _folders(s):
    """tools/clients.py when this is the database that goes with the files in the folders, None for another one (--db)."""
    import clients
    own = os.environ.get("APPLYJET_DB") or os.path.join(ROOT, "data", "applyjet.db")
    return clients if os.path.abspath(s.path) == os.path.abspath(own) else None


def _note(s):
    """What the dashboard has now, beside the files of everybody. Returns sentences for a person."""
    own = _folders(s)
    return [x for x in (own.note(s, cid) for cid in (s._ids() if own else ()) if cid == OWNER or os.path.isdir(own.ws.root(cid))) if x]


def cmd_pull(s, a):
    import db_sync as sync
    snap, own = sync.read([_given(f, None) for f in a.files], s.schema), _folders(s)
    r = sync.pull(s, snap, a.deletes, files=own and own.files(s, snap))
    head = f"{r['read']:,} read: {r['created']:,} created, {r['updated']:,} updated, {r['same']:,} the same, {r['deleted']:,} deleted."
    clashes = [f"{x['client']} {x['collection']}/{x['id']}: {x['text']}" + (f" ({', '.join(x['fields'])})" if x["fields"] else "")
               for x in r["conflicts"]]
    return r, _notes([head], clashes + r["notes"])


def cmd_push(s, a):
    import db_sync as sync
    if a.done:
        n, notes = sync.accepted(s), _note(s)
        return {"accepted": n, "notes": notes}, _notes([f"{count(n, 'write')} noted as accepted by the dashboard."], notes)
    file = _target(a.out, None)
    batches, notes = sync.push(s, a.again, lambda b: save_file(file, json.dumps(b, ensure_ascii=False, indent=1) + "\n") or file)
    notes += _note(s)
    n = sum(map(len, batches))
    text = (f"{count(n, 'write')} in {count(len(batches), 'batch', 'batches')}: {file}" if n
            else "Nothing to write. The dashboard is up to date.")
    return {"writes": n, "batches": len(batches), "file": file, "notes": notes}, _notes([text], notes)


def cmd_changes(s, a):
    r = s.changes(a.since, a.client, a.limit)
    rows = [[e["seq"], e["ts"][:19], e["client"], e["actor"], e["action"], f"{e['collection']}/{e['id']}", ", ".join(e["fields"])]
            for e in r["items"]]
    return r, table(["seq", "time", "client", "by", "action", "what", "fields"], rows) if rows else "No changes."


def cmd_ddl(s, a):
    import db_sync as sync
    text = sync.ddl(load_schema(), a.dialect)
    return saved(a.out, text) if a.out else (None, text)


def cmd_jsonschema(s, a):
    import db_sync as sync
    schema = load_schema()
    if a.collection and a.collection not in schema["collections"]:
        raise DbError("invalid", f"There is no collection '{a.collection[:40]}'.")
    v = sync.jsonschema(schema, a.collection) if a.collection else {c: sync.jsonschema(schema, c) for c in schema["collections"]}
    text = json.dumps(v, ensure_ascii=False, indent=1)
    return saved(a.out, text + "\n") if a.out else (None, text)


def _options():
    def common(**kw):                                             # new ones each time: argparse shares the objects of a parent
        c = _Parser(add_help=False, **kw)
        c.add_argument("--client", help="whose data (default: APPLYJET_CLIENT, else the owner)")
        c.add_argument("--db", help="the database file (default: APPLYJET_DB, else data/applyjet.db)")
        c.add_argument("--json", action="store_true", help="the answer as JSON")
        return c
    p = _Parser(prog="db.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, parents=[common()],
                allow_abbrev=False)
    sub = p.add_subparsers(dest="command", required=True, metavar="command")

    def command(name, about, *args, run=None):
        # an option that is not given after the command must not clear the one that stands before it
        c = sub.add_parser(name, help=about, description=about, parents=[common(argument_default=argparse.SUPPRESS)], allow_abbrev=False)
        c.set_defaults(run=run or globals()["cmd_" + name.replace("-", "_")])
        for flags, more in args:
            c.add_argument(*flags.split(), **more)
    col, id, out, yes = ("collection", {}), ("id", {}), ("--out", {}), ("--yes", {"action": "store_true"})
    files, dialect = ("files", {"nargs": "+"}), ("--dialect", {"default": "sqlite", "choices": ["sqlite", "d1", "postgres", "mysql"]})
    command("init", "make the file, or bring an older one up to date")
    command("import", "add and update from files; deletes nothing", files,
            ("--collection", {"default": "applications", "help": "for a CSV file"}),
            ("--map", {"action": "append", "metavar": "HEADING=FIELD", "help": "for a CSV file"}))
    command("export", "everything of one client, or of all", ("--format", {"default": "json", "choices": ["json", "csv", "sql"]}),
            ("--collection", {"default": "applications", "help": "for a CSV file"}), dialect, out)
    command("list", "records as a table", col, ("--where", {"action": "append", "metavar": "FIELD=VALUE"}), ("--order", {}),
            ("--desc", {"action": "store_true"}), ("--limit", {"type": int}), ("--offset", {"type": int, "default": 0}))
    command("get", "one record", col, id)
    command("set", "change a record or add one", col, id, ("values", {"nargs": "+", "metavar": "field=value"}))
    command("remove", "delete one record", col, id)
    command("stats", "the numbers of every client")
    command("check", "what is wrong in the data", ("--fix", {"action": "store_true"}))
    command("backup", "a copy of everything in one file", out)
    command("restore", "everything as it was in a backup", ("file", {}), yes)
    command("delete-client", "everything about one person in the database", id, yes)
    command("pull", "the dashboard's documents into the database", files, ("--deletes", {"action": "store_true"}))
    command("push", "the writes that the dashboard needs", ("--out", {"default": os.path.join(PRIVATE, "writes.json")}),
            ("--again", {"metavar": "CLIENT"}), ("--done", {"action": "store_true", "help": "the dashboard took all writes of the last push"}))
    command("changes", "what changed, oldest first", ("--since", {"type": int, "default": 0}), ("--limit", {"type": int, "default": 500}))
    command("ddl", "the tables for another database", dialect, out)
    command("jsonschema", "the collections as JSON Schema", ("collection", {"nargs": "?"}), out)
    return p


def answer(argv, work):
    """Runs work() and prints what it gives, or in plain words why it did not work. Returns the exit code."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        result, text, *code = work()
        print(json.dumps(result, ensure_ascii=False, indent=1) if "--json" in argv and result is not None else text)
        return code[0] if code else 0
    except (DbError, sqlite3.Error, OSError) as e:
        code, text = getattr(e, "code", "invalid"), str(e) if isinstance(e, DbError) else f"That did not work: {e}"
    except KeyboardInterrupt:
        code, text = "invalid", "Stopped. Run it again to finish: what a pull or an import has saved already is not done twice."
    if "--json" in argv:
        print(json.dumps({"error": {"code": code, "message": text}}, ensure_ascii=False))
    else:
        print(text, file=sys.stderr)
    return 1


def only():
    """The one client this run is for (APPLYJET_CLIENT), None when it may see everybody."""
    who = os.environ.get("APPLYJET_CLIENT") or OWNER
    return who if who != OWNER else None


def _one_client(a):
    """A run for one client reads and writes only that client, as in tools/clients.py."""
    who = only()
    if who and a.client != who:
        raise DbError("forbidden", f"APPLYJET_CLIENT is {who}: this run works for {who} and nobody else.")
    if a.client in (None, OWNER, "all"):
        return
    if a.command in ("backup", "restore", "pull", "push"):
        raise DbError("forbidden", f"{a.command} is about everybody, and this run works for {a.client} only.")
    people = getattr(a, "collection", None) == "clients"
    if a.command == "import" and people or (people or a.command == "delete-client") and getattr(a, "id", a.client) != a.client:
        raise DbError("forbidden", f"This run works for {a.client} and nobody else.")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv

    def work():
        a = _options().parse_args(argv)
        a.client = a.client or os.environ.get("APPLYJET_CLIENT") or None
        if a.client and (a.client != "all" or a.command not in ("stats", "check", "changes", "export")):
            Store._cid(None, a.client)
        _one_client(a)
        if a.client == "all" and a.command != "export":
            a.client = None
        if a.command in ("ddl", "jsonschema"):
            return a.run(None, a)
        with Store(a.db) as s:
            return a.run(s, a)
    return answer(argv, work)


if __name__ == "__main__":
    import db                                                     # the same file under its own name, so that there is only one DbError
    sys.exit(db.main())

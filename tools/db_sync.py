"""db_sync.py: ApplyJet's data in and out: files, the dashboard (both ways) and other databases. The commands are in tools/db.py.

  read(FILES)               documents from files, as one Snapshot: the dashboard's backup, an export of db.py, data/applications.json, the
                            lists that Claude's database tools save, a folder of json files, or {path: document}
  load(store, snap)         import: adds and updates, deletes nothing         load_csv(store, client, collection, file, names)
  dump(store, client)       export: one client or "all", in a shape that read() takes back         csv_text(store, client, collection)
  pull(store, snap)         the dashboard's documents into the database: a three-way merge, field by field
  memory(store, client)     what the dashboard had, in short codes, for a computer that has the files but not this database
  push(store)               the writes that the dashboard needs, in batches of 50; accepted(store) when it took all of them
  ddl(schema, dialect)      the tables for another database         data_sql(store, client, dialect)   the data for them
  jsonschema(schema, col)   a collection as JSON Schema

Places in the dashboard: applications/<id> is the owner's, clients/<client>/applications/<id> a client's, and clients/<client> is the
client's record. requests, agent_runs, agent_events and cloud_runs are at the top for everybody and name the client in the field client.
workflow/answers is one document there and one row per question (collection answers) here.
"""
import csv
import datetime as dt
import io
import json
import os
import re
import time

import db
import ws
from db import OWNER, DbError, dumps, moment, q, same, stamp

BATCH, BATCH_BYTES, DOC_BYTES = 50, 900_000, 256 * 1024           # what the dashboard's database takes in one call, and in one document
FEW = 5                                                           # more documents of one list than this do not vanish without a yes
REMOVE = {"__delete__": True}                                     # how an update of the dashboard's database removes a field
ANSWERS, GONE, MISSING = ("workflow", "answers"), "gone", "missing"
NONE = object()                                                   # "is not there", which is not the same as null


def _map(v):
    return v if isinstance(v, dict) else {}


# ------------------------------------------------------------------ reading files -----
class Snapshot:
    """docs: {path: (fields, time or None, version or None)}. whole: the collections that were read to the end, so that a document that is
    missing there was deleted. notes: what could not be used. tracker: all of it is one file in the shape of data/applications.json.
    about: the people that a backup says it is about (empty for other files, which do not say it). unsure: it calls itself a backup of
    everything, but does not say whose: such a copy from before 23 December 2026 can also be about the client who was open in the page."""

    def __init__(self, schema):
        self.docs, self.whole, self.cut, self.notes, self.cols, self.tracker = {}, set(), set(), [], schema["collections"], False
        self.about, self.unsure, self.maybe = set(), False, {}    # maybe: {collection: the note when only a first page of it is here}
        self.wrong, self.more, self.pages = [], {}, {}            # wrong: why a file does not have what its name says. more: {collection: the
        #                                                           file that says there is a next page}. pages: {collection: their numbers}
        self.at, self.times = None, {}                            # times: {collection: when the oldest file of it was saved}

    def known(self, path):
        """True for the place of a collection or a document: applications, settings/schedule, clients/nora/applications."""
        p = path.split("/")
        return all(p) and p[-1 if len(p) % 2 else -2] in self.cols and (len(p) < 3 or p[0] == "clients") and len(p) < 5

    def named(self, name):
        """The place that a file name says. applications-2 is the second page of applications."""
        name = name.replace(os.sep, "/").replace("__", "/")
        return next((p for p in (name, re.sub(r"[ ._-]*(page)?[ ._-]*\d+$", "", name)) if self.known(p)), "")

    def placed(self, name):
        """named() for a file. The number of the page is kept."""
        base, n = self.named(name), re.search(r"\d+$", name)
        if base and not base.count("/") % 2:
            self.pages.setdefault(base, []).append(int(n[0]) if n and len(n[0]) < 4 else 1)      # a longer number is a day or a time
        return base

    def add(self, path, v):
        """One document: the bare fields, or with its time and version as the dashboard's database gives them."""
        at = version = None
        if ws.boxed(v):
            at, version, v = v.get("updatedAt"), v.get("version"), v.get("data")
        if not isinstance(v, dict):
            self.notes.append(f"{path} has no fields: it is too large for a list, or not a document. Read it alone.")
            self.cut.add(path.rpartition("/")[0])
            return
        self.seen(path.rpartition("/")[0])
        if isinstance(version, int) and (self.docs.get(path, (0, 0, 0))[2] or 0) > version:
            return                                                # it changed while the pages were read: the newer copy is here already
        if isinstance(at, (int, float)):
            at = stamp(dt.datetime.fromtimestamp(at / (1000 if at > 1e11 else 1), dt.timezone.utc))
        self.docs[path] = (v, at if moment(at) else None, version if isinstance(version, int) else None)

    def seen(self, col):
        if self.at is not None:
            self.times[col] = min(self.at, self.times.get(col, self.at))

    def collection(self, path, v, end=True):
        """{id: document} or [document with its id] of one collection. end: these are all documents, or the last ones."""
        self.seen(path)
        if end:
            self.whole.add(path)
        for id, d in v.items() if isinstance(v, dict) else [(x.get("id") if isinstance(x, dict) else None, x) for x in v]:
            if id is None:
                raise DbError("invalid", f"A document of {path} has no id.")
            self.add(f"{path}/{id}", d)

    def nested(self, v, top=""):
        """{collection: {id: document}}"""
        for col, docs in _map(v).items():
            if col in self.cols and isinstance(docs, (dict, list)):
                alone = not top or self.cols[col]["scope"] == "client"       # a client's requests are at the top, between those of others
                self.collection(top + col if alone else col, docs, end=alone)
            else:
                self.notes.append(f"'{top}{col}' is not a collection of ApplyJet. It was left out.")

    @staticmethod
    def lists(part):
        """The lists of a backup. Copies that the page saved before 23 December 2026 call them collections."""
        return {**_map(_map(part).get("collections")), **_map(_map(part).get("data"))}

    def take(self, v, base=""):
        """Any JSON that holds documents. base: the collection that the name of the file says."""
        if isinstance(v, list) and all(isinstance(x, dict) and isinstance(x.get("path"), str) for x in v):
            if any("op" in x for x in v):
                raise DbError("invalid", "These are writes for the dashboard, not its documents.")
            for x in v:
                self.add(x["path"], x)
        elif isinstance(v, list) and base:
            self.collection(base, v)
        elif isinstance(v, dict) and v.get("app") == "ApplyJet":
            if v.get("kind") not in ("everything", "client"):
                raise DbError("invalid", "This file has only a part of the data. In the dashboard take Export, then "
                                         "'Everything in one file'.")
            one, own = v["kind"] == "client", _map(v.get("client")).get("id")
            if one and not own:
                raise DbError("invalid", "This is the backup of one client, but it does not say whose (client.id).")
            for cid, part in ({own: v} if one else _map(v.get("clients"))).items():
                self.add(f"clients/{cid}", _map(_map(part).get("client")))
                self.nested(self.lists(part), f"clients/{cid}/")
                self.about.add(cid)
            if not one:
                self.nested(self.lists(v))
                self.about.add(OWNER)
                self.unsure |= "clients" not in v
            self.notes += [f"The part '{k}' of the file was not read." for k, x in v.items()
                           if x and isinstance(x, (dict, list)) and k not in ("client", "clients", "data", "collections")]
        elif isinstance(v, dict) and any("/" in k for k in v):
            for path, d in v.items():
                self.add(path, d)
        elif isinstance(v, dict) and base:
            self.collection(base, v)
        elif isinstance(v, dict) and all(k in self.cols for k in v):
            self.nested(v)
        elif isinstance(v, dict) and all(isinstance(d, dict) and d.get("company") for d in v.values()):
            self.collection("applications", v)
        else:
            raise DbError("invalid", "I can't tell what this file has. Say the collection, such as applications=FILE")

    def file(self, name, base=None):
        """One file: JSON, or the text that Claude's database tools save (a summary, then one document per line). base: the place of what is
        in it; None: the name of the file says it, "": its name is known and says nothing."""
        try:
            with open(name, encoding="utf-8-sig") as f:
                text, self.at = f.read(), os.fstat(f.fileno()).st_mtime
        except FileNotFoundError:
            raise DbError("invalid", f"There is no file {name}.") from None
        except (OSError, UnicodeDecodeError) as e:
            raise DbError("invalid", f"{name} can't be read ({e.__class__.__name__}).") from None
        try:
            self._file(name, text, self.placed(os.path.splitext(os.path.basename(name))[0]) if base is None else base)
        finally:
            self.at = None

    def _file(self, name, text, base):
        try:
            parts = ws.saved(text)
        except ValueError as e:
            raise DbError("invalid", f"{name} is not whole JSON: {e}. Save it again, as the database tool gives it.") from None
        if said := next(filter(None, map(ws.refusal, parts)), ""):
            raise DbError("invalid", f"{name} has an error instead of the documents: {said}")
        about = [v for v in parts if isinstance(v, dict) and "exists" in v and "data" not in v]       # what db_get says about one document
        parts = [v for v in parts if v not in about]
        docs = [v for v in parts if isinstance(v, dict) and "id" in v and (set(v) <= ws.AROUND or ws.boxed(v))]
        self.tracker = False
        if base.count("/") % 2:                                   # one document: applications/acme-sdr.json
            one = docs or parts
            if len(one) != 1 or not isinstance(one[0], dict):
                raise DbError("invalid", f"{name} should have one document, but it has {len(one) if len(one) > 1 else 'none'}.")
            around = {k: v for x in about for k, v in x.items() if k in ("version", "updatedAt")}
            return self.add(base, one[0] if docs or not around else {"id": "", **around, "data": one[0]})
        heads = [v for v in parts if isinstance(v, dict) and v.keys() & {"nextCursor", "count", "documents"} and "app" not in v and v not in docs]
        said = next((str(h["collection"]).strip("/") for h in heads if h.get("collection")), "")
        if base and self.known(said) and said != base:
            raise DbError("invalid", f"{name} should have the documents of {base}, but it has those of {said}.")
        base = base or self.named(said)
        docs = [d for h in heads for d in h.get("documents") or h.get("docs") or []] + docs
        if not docs and not heads:
            if len(parts) != 1:
                raise DbError("invalid", f"{name} has no documents.")
            first, v = not self.docs, parts[0]
            self.fits(name, base, list(v.values()) if isinstance(v, dict) and "app" not in v and not any("/" in k for k in v) else v)
            self.take(v, base)
            self.tracker = first and isinstance(v, dict) and list(self.docs) == [f"applications/{id}" for id in v]
            return None
        if not base:
            raise DbError("invalid", f"{name} does not say which collection it is. Say it, such as applications={name}")
        self.fits(name, base, docs)
        count = sum(h["count"] for h in heads if isinstance(h.get("count"), int))
        if count > len(docs):
            self.notes.append(f"{name} has only {len(docs)} of {count} documents.")
            self.wrong.append(self.notes[-1])
            self.cut.add(base)
        full, more = not heads and len(docs) % 50 == 0, bool(heads and heads[-1].get("nextCursor"))
        if full:                                                  # 100 documents and no summary: there may be a second page
            self.maybe[base] = f"{name} may be only the first page of {base}. So nothing counts as deleted there."
        if more:
            self.more[base] = f"{name} says that {base} has a next page, but it is not here."
        return self.collection(base, docs, end=not full and not more)

    def fits(self, name, base, docs):
        """Refuses a list whose documents can't be those of its collection: another one was saved under this name."""
        col = base.rpartition("/")[2]
        must = [k for k, f in self.cols[col]["fields"].items() if f.get("required")] if base == "clients" or col != "clients" and base else []
        docs = [_map(d.get("data")) or d for d in docs if isinstance(d, dict) and not d.get("tooLarge")] if isinstance(docs, list) else []
        if must and docs and not any(k in d for d in docs for k in must):
            raise DbError("invalid", f"{name} should have the documents of {base}, but none of them has {' or '.join(must)}.")


def read(sources, schema=None):
    """The documents of one or more files. A source is a file, a folder (the names of its files are the collections: applications.json,
    clients/nora/applications.json or clients__nora__applications.json), collection=file, or JSON that is already read."""
    snap = Snapshot(schema or db.load_schema())
    for src in sources if isinstance(sources, (list, tuple)) else [sources]:
        if isinstance(src, dict):
            snap.take(src)
            continue
        name, eq, file = str(src).partition("=")
        if eq and not os.path.exists(src):
            if not snap.known(name.strip("/")):
                raise DbError("invalid", f"There is no collection '{name[:60]}'.")
            snap.file(file, name.strip("/"))
        elif os.path.isdir(src):
            for folder, dirs, files in os.walk(src):
                dirs.sort()
                for f in sorted(files):
                    stem, kind = os.path.splitext(os.path.relpath(os.path.join(folder, f), src))
                    if kind.lower() in (".json", ".jsonl", ".ndjson", ".txt"):
                        base, short = snap.placed(stem), stem.replace(os.sep, "/")
                        lost = not base and "/" in short and snap.named(short.rpartition("/")[2])
                        if lost:
                            snap.wrong.append(f"{short}{kind} is not a place of ApplyJet: give the folder that has the lists. Those of a client are in "
                                              "clients/<id>/ there.")
                        try:
                            snap.file(os.path.join(folder, f), base)
                        except DbError as e:
                            snap.notes.append(f"{f} was left out. {e}")
                            snap.wrong += [str(e)] if base else []
            snap.tracker = False
        else:
            snap.file(str(src))
    snap.wrong += [note for col, note in snap.more.items() if col not in snap.whole]
    snap.wrong += [f"A page of {col} is missing: number {max(n)} is here, but only {len(n)} in all." for col, n in snap.pages.items() if max(n) > len(n)]
    snap.whole -= snap.cut
    snap.notes += [note for col, note in snap.maybe.items() if col not in snap.whole]
    if not snap.docs and not snap.whole:
        raise DbError("invalid", " ".join(["There is nothing to read here.", *(snap.wrong or snap.notes), "Nothing was changed."]))
    return snap


def place(store, path, data):
    """(client, collection, id) of a document of the dashboard. DbError when it has no place in the database."""
    p = path.split("/")
    cid, col, id = (p[1], *p[2:]) if len(p) == 4 and p[0] == "clients" else (OWNER, *p) if len(p) == 2 else (None, "", "")
    if col not in store.cols or (cid != OWNER and store.cols[col]["scope"] != "client"):
        raise DbError("invalid", f"{path} is not a place in ApplyJet's data.")
    if col == "clients":
        return store._cid(id), col, id
    if not db.DOC_ID.fullmatch(id):
        raise DbError("invalid", f"{path} has an id that can't be used here.")
    return store._cid(data.get("client") or OWNER if store.cols[col]["scope"] == "shared" else cid), col, id


def path_of(store, cid, col, id):
    top = cid == OWNER or store.cols[col]["scope"] == "shared"
    return f"clients/{id}" if col == "clients" else f"{col}/{id}" if top else f"clients/{cid}/{col}/{id}"


def _records_first(path):
    return path.count("/") != 1 or not path.startswith("clients/"), path


# ------------------------------------------------------------------ one document -------
def keyed(items):
    """[{q, a}] as {question: {a, order}}, so that two lists can be compared question by question. The same question twice gets a mark."""
    out = {}
    for i, x in enumerate(items if isinstance(items, list) else []):
        x = x if isinstance(x, dict) else {"q": str(x)}
        text, n = str(x.get("q") or ""), 2
        k = text
        while k in out:
            k, n = f"{text}\x1f{n}", n + 1
        out[k] = {**{a: b for a, b in x.items() if a != "q"}, "order": i}
    return out


def listed(items):
    """The way back: [{q, a}] in its order."""
    rows = sorted(items.items(), key=lambda kv: kv[1].get("order", 0))
    return [{"q": k.partition("\x1f")[0], **{a: b for a, b in x.items() if a != "order"}} for k, x in rows]


def _answers(store, cid):
    """The rows in their order; those without one come last, as they were added."""
    rows = store._rows('SELECT * FROM answers WHERE client_id=? ORDER BY "order" IS NULL, "order", rowid', (cid,))
    return [store._doc("answers", r) for r in rows]


def mine_of(store, cid, col, id):
    """(fields, time) of a document here, as the dashboard keeps it, or (None, None). workflow/answers comes with its questions."""
    d = store._find(col, cid, id)
    f, at = (store.fields(col, d), d["updated"]) if d else (None, None)
    if (col, id) == ANSWERS:
        rows = _answers(store, cid)
        if rows or d:
            f = {**(f or {}), "items": keyed([store.fields("answers", r) for r in rows])}
            at = max([r["updated"] for r in rows] + ([at] if at else []))
    return f, at


def theirs_of(store, col, id, data):
    """The fields of a document from outside, read by the rules of db/schema.json. Old values that do not fit stay as they are."""
    f = {k: v for k, v in store.clean(col, data, strict=False, id=id).items() if v is not None}
    if store.cols[col]["scope"] == "shared":
        f.pop("client", None)
    if (col, id) == ANSWERS:
        f["items"] = keyed(f.get("items"))
    return f


def save(store, cid, col, id, fields, actor, times):
    """Writes the whole document: "created", "updated" or "same". times: its own created and updated, when it has them."""
    with store.batch() as c:
        if (col, id) != ANSWERS:
            return store._put(c, cid, col, id, {**fields, **times}, actor, replace=True, strict=False)[1]
        rows, own, states = _answers(store, cid), {k: v for k, v in fields.items() if k != "items"}, set()
        have, items = dict(zip(keyed([store.fields("answers", r) for r in rows]), rows)), fields.get("items", {})
        if sorted(items, key=lambda k: items[k].get("order", 0)) == list(have):          # none came, went or moved: they keep their numbers
            items = {k: {**x, "order": have[k].get("order")} for k, x in items.items()}
        if own or store._find(col, cid, id):
            states.add(store._put(c, cid, col, id, {**own, **times}, actor, replace=True, strict=False)[1])
        for k, x in items.items():
            text, row = k.partition("\x1f")[0], have.pop(k, None)
            to = row["id"] if row else store._free_id("answers", cid, db.slug(text))
            states.add(store._put(c, cid, "answers", to, {"q": text, **x}, actor, replace=True, strict=False)[1])
        for row in have.values():
            store.remove(cid, "answers", row["id"], actor)
        return "same" if states <= {"same"} and not have else "created" if states == {"created"} else "updated"


def _union(b, m, t):
    """A list that both sides only add to (the history of an application): all entries once, by their time."""
    def code(x):
        return json.dumps(x, sort_keys=True)
    base, mine, theirs = ({code(x) for x in part} for part in (b, m, t))
    out = [x for x in t if code(x) in mine or code(x) not in base]
    out += [x for x in m if code(x) not in theirs and code(x) not in base]
    return sorted(out, key=lambda x: str(x.get("at") or "") if isinstance(x, dict) else "")


def merge(base, mine, theirs, side, fields=None):
    """Two versions of a document that come from the same base. Changed in one: that value. Changed in both: the value of the newer one
    (side: "mine" or "theirs"), and lost has {field: [the value not used, the value used]}. Returns (document, lost)."""
    out, lost = {}, {}
    for k in {**theirs, **mine, **base}:
        b, m, t = base.get(k, NONE), mine.get(k, NONE), theirs.get(k, NONE)
        if same(m, t) or same(t, b):
            v = m
        elif same(m, b):
            v = t
        elif (fields or {}).get(k, {}).get("merge") == "union" and isinstance(m, list) and isinstance(t, list):
            v = _union(b if isinstance(b, list) else [], m, t)
        elif isinstance(m, dict) and isinstance(t, dict):
            v, inner = merge(b if isinstance(b, dict) else {}, m, t, side)
            lost.update({f"{k}.{n}": x for n, x in inner.items()})
        else:
            v, other = (m, t) if side == "mine" else (t, m)
            lost[k] = [None if x is NONE else x for x in (other, v)]
        if v is not NONE:
            out[k] = v
    return out, lost


def newer(updated, at, data):
    """Which side was changed last. When it can't be seen (no time, or only the same day) it is theirs: there a person works by hand."""
    t = at or data.get("updated")
    if not moment(t) or not moment(updated):
        return "theirs"
    late = t.strip()[:10] >= updated[:10] if len(t.strip()) == 10 else stamp(moment(t)) >= stamp(moment(updated))
    return "theirs" if late else "mine"


def times(data, at=None):
    """The document's own created and updated; else the time that the dashboard gives."""
    return {k: v for k, v in (("created", data.get("created") or at), ("updated", data.get("updated") or at)) if moment(v)}


# ------------------------------------------------------------------ import and export --
def _owner(store):
    """What is known about the owner: his profile and record in the database, and profile/candidate.json."""
    r = store.client(OWNER) or {}
    known = [_map(store.get(OWNER, "config", "profile")), {} if r.get("name") == db.BLANK["name"] else r]
    try:
        known.append(ws.record(OWNER))
    except ws.WsError:                                            # a broken profile: then only what the database knows
        pass
    return known


def whose(store, snap, client=None, pulled=False):
    """Refuses a backup that is about somebody else than the person it would go to. pulled: a pull also deletes what is not in it, so there
    it must be certain whose it is."""
    if client and snap.about and client not in snap.about:
        them = ", ".join("the owner" if x == OWNER else str(x) for x in sorted(snap.about))
        raise DbError("invalid", f"This file is about {them}, not about {'the owner' if client == OWNER else client}. Nothing was changed.")
    # until 23 December 2026 the page saved the data of an open client as "everything", without a word whose it is
    mine = _map(snap.docs.get("config/profile", ({},))[0]) if OWNER in snap.about and len(snap.about) == 1 else {}
    mails = {str(x.get("value")).strip().lower() for x in mine.get("contact") or [] if isinstance(x, dict) and x.get("field") == "email"}
    for c in store.clients() if mine and f"clients/{OWNER}" not in snap.docs else ():
        if c["id"] != OWNER and (c.get("email", "").lower() in mails if mails else c.get("name") == mine.get("name")):
            raise DbError("invalid", f"This file calls itself a backup of everything, but it is about {c.get('name')} ({c['id']}): it was "
                                     "saved while they were open in the dashboard. Nothing was changed. Save it there once more.")
    if snap.unsure:
        his, again = ws.same_person(mine, *_owner(store)), "Nothing was changed. Save it again in the dashboard: a new copy says whose it is."
        if his is False:
            raise DbError("invalid", f"This file does not say whose it is, and its profile ({mine.get('name') or 'without a name'}) is not the one "
                                     f"saved for the owner. {again}")
        if his is None and pulled:
            raise DbError("invalid", f"This file does not say whose it is, and a pull also deletes what is not in it. {again}")
        if his is None:
            snap.notes.append("This file does not say whose it is. It was taken as the owner's.")


def load(store, snap, client=None, actor="import"):
    """Adds and updates, deletes nothing. When a document is there already, the newer one of the two wins and the other fills its gaps.
    client: only for this person. The documents of a file that does not say whose they are (applications/x) go to them, and of a backup of
    several people only their part is taken. Returns {"created", "updated", "same", "notes"}."""
    if client:
        store._need(client)
    whose(store, snap, client)
    n, notes, lost, others, contact = {"created": 0, "updated": 0, "same": 0}, list(snap.notes), {}, 0, {}
    with store.batch() as c:
        if snap.tracker and not any(at for _, at, _ in snap.docs.values()):      # data/applications.json: see save_applications_file
            r = store.save_applications_file(client or OWNER, {p.partition("/")[2]: d for p, (d, _, _) in snap.docs.items()}, actor)
            return {**{k: r[k] for k in n}, "notes": notes}
        for path in sorted(snap.docs, key=_records_first):
            store.breathe()
            data, at, _ = snap.docs[path]
            try:
                cid, col, id = place(store, path, data)
                if client and snap.about and client != (id if col == "clients" else cid):
                    others += 1
                    continue
                if client and (cid not in (OWNER, client) or (col == "clients" and id != client)):
                    raise DbError("invalid", f"This belongs to another client than {client}.")
                cid = client or cid
                if col != "clients" and not store.client(cid):
                    lost[cid] = lost.get(cid, 0) + 1
                    continue
                theirs, (mine, updated) = theirs_of(store, col, id, data), mine_of(store, cid, col, id)
                side = "theirs" if mine is None or (col == "clients" and mine == db.BLANK) else newer(updated, at, data)
                first, last = (mine or {}, theirs) if side == "theirs" else (theirs, mine)
                both = {**first, **last}
                if (col, id) == ANSWERS and mine is not None:
                    both["items"] = {**first["items"], **last["items"]}
                if col == "clients":
                    contact[cid] = mine or {}
                n[save(store, cid, col, id, both, actor, times(data, at) if side == "theirs" else {})] += 1
            except DbError as e:
                if e.code == "busy":
                    raise
                notes.append(f"{path} was left out. {e}")
        notes += _one_person(store, c, contact, actor)
        notes += [f"{k} documents of '{cid}' were left out: there is no client '{cid}'." for cid, k in lost.items()]
        if others:
            notes.append(f"{others} documents of other people in this file were left out.")
    return {**n, "notes": notes}


def dump(store, client=OWNER):
    """Everything of one client, or of "all", in the shape of the dashboard's backup: data has the owner's collections and those that all
    share, clients has the rest. The file of one client is {"kind": "client", "client": the record, "data": {collection: {id: document}}}.
    """
    top, parts = {}, {}
    for cid in [c["id"] for c in store.clients()] if client == "all" else [store._need(client)]:
        part = parts[cid] = {"client": {k: v for k, v in store.client(cid).items() if k != "rev"}, "data": {}}
        for col, spec in store.cols.items():
            if col == "clients":
                continue
            rows = {d["id"]: {k: v for k, v in d.items() if k not in ("id", "rev")} for d in store.list(cid, col, order="id")}
            if col == "workflow" and (answers := mine_of(store, cid, *ANSWERS)[0]):       # the page reads them from this document
                rows["answers"] = {**rows.get("answers", {}), "items": listed(answers["items"])}
            if rows:
                own = cid != OWNER and (client != "all" or spec["scope"] == "client")
                (part["data"] if own else top).setdefault(col, {}).update(rows)
    head = {"app": "ApplyJet", "kind": "everything", "version": 1, "exported_at": db.now(), "timezone": zone_of(store)}
    if client in ("all", OWNER):
        return {**head, "data": top, "clients": parts}
    return {**head, "kind": "client", **parts[client]}


def zone_of(store):
    """The time zone of the owner's plan: days, and times that name no zone, are on this clock."""
    import profile
    name = str((store._find("settings", OWNER, "schedule") or {}).get("timezone") or "")
    return name if name and not profile.zone_problem(name) else "Europe/Dublin"


def _cell(v):
    """A value for a CSV file that is safe to open: no cell starts a formula in Excel. Numbers and +353 1 555 0100 stay as they are."""
    if v is None or isinstance(v, (int, float)):
        return "" if v is None else str(v).lower() if isinstance(v, bool) else v
    v = v if isinstance(v, str) else dumps(v)
    risky = v[:1] in ("=", "@", "\t", "\r") or (v[:1] in ("+", "-") and not re.fullmatch(r"[+-]?[\d.,]+|\+[\d\s()]+", v))
    return "'" + v if risky else v


def csv_text(store, client, col="applications"):
    """One collection as a table for a spreadsheet. The long texts (resume, job ad) are only in the JSON export."""
    spec, ids = store._spec(col), [c["id"] for c in store.clients()] if client == "all" else [store._need(client)]
    rows = [{"client": i, **d} for i in ids for d in ([store.client(i)] if col == "clients" else store.list(i, col))]
    names = [n for n, f in spec["fields"].items() if f["type"] != "long" or n == "notes"]
    names += sorted({k for r in rows for k in r} - set(spec["fields"]) - {*db.META, "client"})
    names = [n for n in names if any(r.get(n) is not None for r in rows)]
    names = [*(["client"] if col != "clients" else []), "id", *names, "created", "updated"]     # whose lines they are: see load_csv
    out = io.StringIO()
    csv.writer(out, lineterminator="\r\n").writerows([names, *([_cell(r.get(n)) for n in names] for r in rows)])
    return out.getvalue()


# Headings that people and other programs use, in small letters without spaces.
HEADINGS = {"stage": "status", "mainstage": "status", "employer": "company", "companyname": "company", "organisation": "company",
            "organization": "company", "jobtitle": "role", "title": "role", "position": "role", "url": "link", "joburl": "link",
            "applieddate": "date", "dateapplied": "date", "fullname": "name", "emailaddress": "email", "phonenumber": "phone",
            "applyjetid": "id", "jobid": "id", "jobdescription": "jd", "note": "notes"}


def _days(name, values):
    """{22/12/2026: 2026-12-22}. Which number is the month is decided for the whole column; without a sign of it the day comes first."""
    parts = {v: re.fullmatch(r"\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\s*", v) for v in values}
    parts = {v: [int(x) for x in m.groups()] for v, m in parts.items() if m}
    us = any(p[1] > 12 for p in parts.values())
    if us and any(p[0] > 12 for p in parts.values()):
        raise DbError("invalid", f"The dates in the column '{name}' are written in two ways. Write them all like 2026-12-31.")
    return {v: f"{p[2]}-{p[0 if us else 1]:02}-{p[1 if us else 0]:02}" for v, p in parts.items()}


def _headings(spec, heads, names):
    """The field of each column ("" = left out), and the columns that are no field of ApplyJet."""
    def plain(s):
        return re.sub(r"[\W_]+", "", str(s).lower())
    exact = [*spec["fields"], "id", "created", "updated"]
    known = {**{plain(n): n for n in exact}, **{plain(f["label"]): n for n, f in spec["fields"].items()},
             **{k: v for k, v in HEADINGS.items() if v in exact}}
    if "mainstage" in map(plain, heads):                          # the dashboard's file: Stage is a column of the person's own board there
        known["stage"] = ""
    fields, own = [], []
    for h in (h.strip() for h in heads):
        f = names[h] if h in names else h if h in exact else known.get(plain(h))
        if f is None and plain(h) not in ("rev", "client"):
            f = re.sub(r"[\W_]+", "_", h.lower()).strip("_")
            own += [f] if f else []
        fields.append(f if f and f not in fields else "")
    return fields, own


def load_csv(store, client, col, file, names=None, actor="import"):
    """A table with one record per line. names: {heading: field} for headings that are not found by themselves ("" leaves a column out).
    A record that is there already (the same id, or the same thing) gets the new values; an empty cell changes nothing. ApplyJet's own tables
    say in the column client whose line it is: those of other people are left out."""
    spec = store._spec(col)
    try:
        with open(file, "rb") as f:
            raw = f.read()
    except OSError:
        raise DbError("not_found", f"There is no file {file}.") from None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:                                    # Excel on Windows still writes this one
        text = raw.decode("cp1252", "replace")
    first = text.partition("\n")[0]
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=max(",;\t", key=first.count)))
    if len(rows) < 2:
        raise DbError("invalid", f"{file} has no lines under the headings.")
    fields, own = _headings(spec, rows[0], names or {})
    days = {i: _days(rows[0][i], [r[i] for r in rows[1:] if i < len(r)]) for i, f in enumerate(fields)
            if spec["fields"].get(f, {}).get("type") == "date"}
    who, people = next((i for i, h in enumerate(rows[0]) if h.strip().lower() == "client" and h.strip() not in (names or {})), None), {}
    known = None if [h.strip() for h in rows[0][:2]] == ["client", "id"] else set(store._ids())    # else it may be any word, such as a company
    for r in rows[1:] if who is not None and col != "clients" else ():
        v = r[who].strip() if who < len(r) else ""
        if v and v != client and (known is None or v in known):
            people.setdefault(v, []).append(r)
    skip = {id(r) for lines in people.values() for r in lines}
    if skip and len(skip) == sum(any(r) for r in rows[1:]):
        raise DbError("invalid", f"This table is about {', '.join(sorted(people))}, not about {client}. Nothing was changed.")
    n, notes = {"created": 0, "updated": 0, "same": 0}, []
    if skip:
        notes.append(f"{len(skip)} lines of other people were left out: {', '.join(f'{k} {len(x)}' for k, x in sorted(people.items()))}.")
    if own:
        notes.append(f"No fields of ApplyJet, kept as extra fields: {', '.join(own)}.")
    with store.batch():
        for line, r in enumerate(rows[1:], 2):
            if id(r) in skip:
                continue
            cells = {f: days.get(i, {}).get(r[i], r[i].strip()) for i, f in enumerate(fields) if f and i < len(r)}
            cells = {f: v[1:] if re.match(r"'[=@+\-\t\r]", v) else v for f, v in cells.items() if v}     # what _cell put there
            if cells:
                try:
                    n[_save_line(store, client, col, spec, cells, actor, lambda t, line=line: notes.append(f"Line {line}: {t}"))] += 1
                except (DbError, ValueError) as e:
                    if getattr(e, "code", "") == "busy":
                        raise
                    notes.append(f"Line {line} was left out. {e}")
    return {**n, "notes": notes}


def _save_line(store, client, col, spec, cells, actor, say):
    doc = {k: db.typed(spec["fields"].get(k), v) for k, v in cells.items()}
    if col == "clients":
        return store.save_client(doc, actor)[1]
    there = store.twin(client, col, doc) or store.twin(client, col, {**doc, "id": None})
    missing = [f["label"] for k, f in spec["fields"].items() if f.get("required") and k not in doc and "default" not in f]
    if missing and not there:
        raise DbError("invalid", f"{' and '.join(missing)} missing.")
    for k, v in doc.items():
        try:
            db.read_value(spec["fields"].get(k, {"type": "text"}), v, doc)
        except ValueError as e:
            say(f"{spec['fields'][k]['label']} {e}. It is kept as it was: {str(v)[:40]}")
    with store.batch() as c:
        if there:
            return store._put(c, client, col, there["id"], doc, actor, strict=False)[1]
        words = [doc.get(k) for k in spec.get("id_from", [])]
        id = doc.get("id") or store._free_id(col, client, db.slug(*words) if any(words) else db.uuid.uuid4().hex[:16])
        store._place(client, col, id)
        return store._put(c, client, col, id, {**{k: f["default"] for k, f in spec["fields"].items() if "default" in f}, **doc}, actor,
                          strict=False)[1]


# ------------------------------------------------------------------ the dashboard ------
def _links(store, base="base"):
    """What we know about the documents of the dashboard: {(client, collection, id): row}. base: what it had at the last pull.
    sent: what the last push asked it to write and no pull has seen yet ("null": to delete it). version: for its next write.
    digest "gone" at a client: the record was deleted in the dashboard; "missing": one of many documents that the last pull did not find
    there. raw: a short code of the document as it was read. A pull asks only whether there is a base, because all of them together can be
    large."""
    return {(r["client_id"], r["collection"], r["doc_id"]): r for r in store._rows(
        f"SELECT client_id, collection, doc_id, digest, sent, version, raw, {base} base FROM remote WHERE conn='dashboard'")}


def _base(store, key):
    """The document as the dashboard had it at the last pull, or None."""
    r = store._one("SELECT base FROM remote WHERE conn='dashboard' AND client_id=? AND collection=? AND doc_id=?", key)
    return json.loads(r[0] or "null") if r else None


def _forget(c, cid, col, id):
    c.execute("DELETE FROM remote WHERE client_id=? AND conn='dashboard' AND collection=? AND doc_id=?", (cid, col, id))


def _arrived(base, sent, theirs):
    """Did the writes of the last push arrive, when nobody has said so (see accepted)? They go all or none: one field that shows our new
    value says yes, but not when another one still has its old value (or is not there yet). Then a person has set the same value by hand, or
    only an earlier push arrived. In doubt it is no: the value of the run is sent again, and nothing is lost."""
    new = [k for k in {**base, **sent} if not same(sent.get(k, NONE), base.get(k, NONE))]
    ours, old = (any(same(theirs.get(k, NONE), x.get(k, NONE)) for k in new) for x in (sent, base))
    return ours and not old


def _code(v):
    """The short code of a value, or the one it stands for (see remember)."""
    return v["__code__"] if isinstance(v, dict) and set(v) == {"__code__"} else db.digest(v)


def memory(store, cid):
    """What the dashboard had of a client's applications the last time, for a computer that gets only the files: {"applications": {id: {field: a
    short code of the value}}, "versions": {id: number}, "sent": the codes of what the last push asked it to write when nobody has said that it
    took it, or null for a job that was removed here}. It is kept beside data/applications.json (clients.note). See remember."""
    out, here = {"applications": {}, "versions": {}, "sent": {}}, {r[0] for r in store._rows("SELECT id FROM applications WHERE client_id=?", (cid,))}
    for r in store._rows("SELECT doc_id, base, sent, version FROM remote WHERE conn='dashboard' AND client_id=? AND collection='applications' "
                         "ORDER BY doc_id", (cid,)):
        id, base, sent = r["doc_id"], *(json.loads(r[k] or "null") for k in ("base", "sent"))
        for part, doc in (("applications", base), ("sent", sent if id in here else None)):
            if doc is not None:
                out[part][id] = {k: _code(doc[k]) for k in sorted(doc)}
        if r["version"]:
            out["versions"][id] = r["version"]
        if id not in here:
            out["sent"][id] = None
    wait = _waiting(store).get(cid, {})
    return {part: {**_map(wait.get(part)), **docs} for part, docs in out.items()}


def _waiting(store):
    """{client: {"ids": [...], and what memory() said about them}}: applications of the files whose page of the dashboard's list nobody has
    read yet. Whether they are there, and what changed, is seen when it comes."""
    return json.loads(store._meta("waiting") or "{}")


def _keep(c, key, value):
    c.execute("INSERT INTO meta VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def remember(store, snap, cid, rows, known, actor="file"):
    """For a new database beside files that are not new. The cloud routine starts like that each time: with a fresh copy of the repo and
    without the database. rows: data/applications.json, known: memory() of the computer that saved it. The applications go into the
    database, and the copy of the last time is made again from the codes: a value that still has its code on one of the two sides is the
    value of that time. After that a pull sees who changed what, and which job was deleted on the phone or removed here. A value that was
    changed on both sides since then is not known any more: like every such value it goes by the time."""
    wait = _waiting(store)
    if cid not in wait and store._one("SELECT 1 FROM remote WHERE conn='dashboard' AND client_id=? AND collection='applications'", (cid,)):
        return
    known, top = _map(wait.get(cid, known)), path_of(store, cid, "applications", "x").rpartition("/")[0]
    had = {part: _map(known.get(part)) for part in ("applications", "versions", "sent")}
    ids = {**rows, **dict.fromkeys(wait.get(cid, {}).get("ids", ())), **had["applications"], **had["sent"]}
    there = {id: snap.docs.get(f"{top}/{id}") for id in ids}
    later = [id for id, d in there.items() if not d and top not in snap.whole]

    def then(part, id, *docs):
        codes = had[part].get(id)
        return None if not isinstance(codes, dict) else dumps(
            {k: next((d[k] for d in docs if k in d and db.digest(d[k]) == code), {"__code__": code}) for k, code in codes.items()})

    def when(id):
        """When a row was changed that does not say it: not after the dashboard, and long ago while that is not known."""
        d, day = there[id], rows[id].get("date")
        return (d[1] or d[0].get("updated")) if d else (day if moment(day) else "2000-01-01") if id in later else None

    with store.batch() as c:
        if not store.remote(cid, "file", "applications", ""):
            late = {id: when(id) for id, row in rows.items() if not moment(row.get("updated"))}
            store.save_applications_file(cid, {id: {**row, **({"updated": late[id]} if late.get(id) else {})} for id, row in rows.items()}, actor)
        for id, d in there.items():
            mine, theirs = store.get(cid, "applications", id), theirs_of(store, "applications", id, d[0]) if d else {}
            base, sent = (then(part, id, store.fields("applications", mine), theirs) for part in ("applications", "sent"))
            removed = not mine and id in had["sent"] and had["sent"][id] is None
            if id not in later and (base or sent) and (mine or removed):
                version = had["versions"].get(id)
                store._link(cid, "dashboard", "applications", id, remote_id=f"{top}/{id}", base=base, sent=sent,
                            version=version if isinstance(version, int) else None)
        wait.pop(cid, None)
        if later:
            wait[cid] = {"ids": later, **{part: {id: x[id] for id in later if id in x} for part, x in had.items()}}
        _keep(c, "waiting", dumps(wait))


def pull(store, snap, deletes=False, actor="dashboard", files=None):
    """The dashboard's documents into the database. Every field is compared with the copy of the last time: changed on one side, that
    value; changed on both sides, the newer one, and the other value is kept in the change feed (action conflict). A document that is
    gone in the dashboard goes here too when its list was read to the end and nobody changed it here; more than 5 of one list only with
    deletes=True. A client who is gone there is paused here; one who is there again can be resumed. An email address or a
    phone number that another client has is not taken over. A document that is the same as at the last pull is passed over, and a long pull
    is saved in parts, so that others can write in between; one that was stopped goes on where it was when it runs again.
    files: {client: (rows, known)} for a database that has not seen the dashboard yet (see remember).
    A list that is here only in part, or that is older than the last writes that the dashboard took, changes nothing (DbError).
    Returns {"read", "created", "updated", "same", "deleted", "conflicts": [...], "notes": [...]}."""
    whose(store, snap, pulled=True)
    if snap.wrong:                                                # half a list would hide changes from the phone, and seem to have deletions
        raise DbError("invalid", f"{' '.join(snap.wrong[:4])} Save the lists again, as the database tool gives them. Nothing was changed.")
    took = json.loads(store._meta("accepted") or "{}")
    if old := sorted(col for col, at in snap.times.items() if at < took.get(col, 0) - .02):       # .02: file systems count time in steps
        raise DbError("invalid", f"This list was saved before the last writes to the dashboard: {', '.join(old[:4])}. What is new since then "
                                 "would seem to be deleted there. Save the lists again, then pull. Nothing was changed.")
    before = store._meta("pulled")
    last = {cid: before or _map(known).get("at") for cid, (_, known) in (files or {}).items()}          # when we saw the dashboard before this
    for cid, (rows, known) in (files or {}).items():
        remember(store, snap, cid, rows, known)
    out = {"read": len(snap.docs), "created": 0, "updated": 0, "same": 0, "deleted": 0, "conflicts": [], "notes": list(snap.notes)}
    with store.batch() as c:
        links, here = _links(store, "base IS NOT NULL"), set(store._ids())
        ended, seen, unknown, contact = {k[0] for k in links} - here, set(), {}, {}          # ended: deleted here, push deletes them there

        def clash(key, lost, text):
            store._event(c, key[0], actor, "conflict", *key[1:], lost, lost)
            out["conflicts"].append({"client": key[0], "collection": key[1], "id": key[2], "fields": sorted(lost), "text": text})

        for path in sorted(snap.docs, key=_records_first):
            if store.breathe():                                   # somebody may have been deleted in the meantime
                ended |= here - set(store._ids())
                here -= ended
            data, at, version = snap.docs[path]
            raw = db.digest([store.schema["version"], data])
            try:
                cid, col, id = key = place(store, path, data)
                link = links.get(key)
                old = link and link["raw"] == raw and link["base"] and link["sent"] is None and link["version"] == version
                old = old and not link["digest"] and cid in here and key[1:] != ANSWERS
                theirs = None if old else theirs_of(store, col, id, data)
            except DbError as e:
                out["notes"].append(f"{path} was left out. {e}")
                continue
            if col == "answers" or key == (OWNER, "clients", OWNER):         # they come with workflow/answers; the owner is no client there
                continue
            seen.add(key)
            if old:
                out["same"] += 1
                continue
            if cid in ended:                                      # everything about them is to go, also what was made there since
                store._link(*key[:1], "dashboard", *key[1:], remote_id=path, base=None, sent=None, version=version, digest=None, raw=None)
                continue
            if col != "clients" and cid not in here:
                unknown[cid] = unknown.get(cid, 0) + 1
                continue
            if store.cols[col]["scope"] == "shared":              # it was given to another client in the dashboard
                for r in store._rows(f"SELECT client_id FROM {q(col)} WHERE id=? AND client_id<>?", (id, cid)):
                    store.remove(r[0], col, id, actor)
                    _forget(c, r[0], col, id)
                    links.pop((r[0], col, id), None)
            base, sent = (_base(store, key), json.loads(link["sent"] or "null")) if link else (None, None)
            if link and version and version == (link["version"] or 0) - (sent is None) and not _after(at, last.get(cid, before)):
                base, sent = theirs, None                         # as it was before our last writes: they did not arrive, whatever was said (see
                #                                                   accepted). But one written after that was deleted and put back: it counts again from 1
            (mine, updated), new = mine_of(store, cid, col, id), theirs
            if mine is None and link:
                if base is None or same(theirs, base) or same(theirs, sent):       # deleted here; push deletes it there (again)
                    store._link(cid, "dashboard", col, id, sent=None, version=version)
                    continue
                clash(key, {}, "deleted here, but changed in the dashboard after that: it is back")
            elif mine is not None:
                side = newer(updated, at, data)
                base = sent if sent is not None and _arrived(base or {}, sent, theirs) else base or {}
                new, lost = merge(base, mine, theirs, side, store.cols[col]["fields"])
                if lost:
                    clash(key, lost, f"changed on both sides, the {'dashboard' if side == 'theirs' else 'database'} was newer")
            if col == "clients":
                contact[cid] = mine or {}
                if link and link["digest"] == GONE:
                    out["notes"].append(f"{cid} is in the dashboard again. Here they are {(mine or new).get('status')}. To go on working for them: "
                                        f"python tools/clients.py resume {cid}")
            state = "same" if same(new, mine) else save(store, cid, col, id, new, actor, times(data, at) if same(new, theirs) else {})
            out[state] += 1
            here.add(cid)
            store._link(cid, "dashboard", col, id, remote_id=path, base=dumps(theirs), sent=None, version=version, digest=None, raw=raw)
        out["notes"] += _one_person(store, c, contact, actor)
        _gone(store, c, snap, links, seen, here, ended, deletes, actor, out, clash)
        out["notes"] += [f"{k} documents of '{cid}' were left out: the client has no record (clients/{cid})." for cid, k in unknown.items()]
        _keep(c, "pulled", db.now())
        c.execute("DELETE FROM meta WHERE key='open'")
    return out


def _after(a, b):
    """Is time a later than time b? No when one of them is not known, or has no zone."""
    a, b = moment(a), moment(b)
    return bool(a and b and a.tzinfo and b.tzinfo and a > b)


def _one_person(store, c, contact, actor):
    """One person is one client: an email address or a phone number that came from outside and that another client has already is taken back.
    contact: {client: their record before}. Looked at when all records are in, since a number can also go from one client to another.
    Returns the sentences for a person."""
    notes = []
    for cid in sorted(contact, key=lambda x: (store.client(x) or {}).get("created") or "", reverse=True):       # the newest one gives way
        for k, what in (("email", "email address"), ("phone", "phone number")):
            now, old = (store.client(cid) or {}).get(k), contact[cid].get(k)
            other = store.holder(k, now, cid) if now and now != old else None
            if other:
                old = None if store.holder(k, old, cid) else old
                store._put(c, cid, "clients", cid, {k: old}, actor, strict=False)
                notes.append(f"{cid}: the {what} {now} was not taken over, because {'the owner' if other == OWNER else other} has it already and one "
                             f"person is one client. {f'{old} stays' if old else f'So {cid} has none now'}. When you know what is right: python "
                             f"tools/clients.py set {cid} {k}=...")
    return notes


def _gone(store, c, snap, links, seen, here, ended, deletes, actor, out, clash):
    """The second half of a pull: documents that we know from the dashboard, or sent there, and that are not in the files."""
    whole = snap.whole | ({p.rpartition("/")[0] for p in snap.docs} - {"clients"} if deletes else set())
    missing = {k[0]: link for k, link in links.items()
               if k[1] == "clients" and k[0] in here - {OWNER} and "clients" in whole and k not in seen}
    away = {cid for cid, link in missing.items() if link["base"]}             # the others never arrived, and nothing of them did
    for cid in sorted(away):                                      # a whole person: a yes from a human is needed
        store._link(cid, "dashboard", "clients", cid, digest=GONE)
        r = store.client(cid)
        if r.get("status") == "active":
            said = f"Paused on {store.today(cid)}: deleted in the dashboard."
            store._put(c, cid, "clients", cid, {"status": "paused", "notes": "\n".join(filter(None, (r.get("notes"), said)))}, actor,
                       strict=False)
        out["notes"].append(f"{cid} was deleted in the dashboard. Here work for {cid} has stopped ({store.client(cid).get('status')}), but the "
                            f"data and the files in clients/{cid}/ are still here. To delete them here too: python tools/clients.py delete "
                            f"{cid} --yes. To put them back there: python tools/db.py push --again {cid}, then after the next pull python "
                            f"tools/clients.py resume {cid}")
    gone, unread = {}, {}
    for key, link in links.items():
        cid, top = key[0], path_of(store, *key).rpartition("/")[0]
        if key in seen or cid in away:
            continue
        if cid in ended:                                          # the record goes last, so when it is gone the rest is gone as well
            if top in whole or ("clients" in whole and link["sent"] == "null" and (cid, "clients", cid) not in seen):
                _forget(c, *key)
        elif cid in missing:
            _forget(c, *key)
        elif top in whole:
            mine = mine_of(store, *key)[0]
            if mine is None or not link["base"]:                  # deleted on both sides, or our new document never arrived: send it again
                _forget(c, *key)
            elif same(mine, _base(store, key)) or same(mine, json.loads(link["sent"] or "null")):
                gone.setdefault(top, []).append(key)
            else:
                _forget(c, *key)
                clash(key, {}, "deleted in the dashboard, but changed here after that: it stays")
        elif link["sent"]:
            unread[top] = unread.get(top, 0) + 1
    out["notes"] += [f"Whether {n} writes to {top} arrived can't be seen: that list was not in the files." for top, n in unread.items()]
    for top, keys in gone.items():
        if len(keys) > FEW and not deletes:
            out["notes"].append(f"{len(keys)} documents of {top} are not in the dashboard any more: {', '.join(k[2] for k in keys[:20])}"
                                f"{' ...' if keys[20:] else ''}. Here nothing was deleted. Is a page of the list missing? Then save all of it again. "
                                "Only when a person says that they deleted them there: pull with --deletes")
            for key in keys:
                store._link(key[0], "dashboard", *key[1:], digest=MISSING)
            continue
        for key in keys:
            if key[1:] == ANSWERS:
                save(store, *key, {"items": {}}, actor, {})
            store.remove(*key, actor)
            _forget(c, *key)
            out["deleted"] += 1


def _change(old, new):
    """What an update must say to turn old into new. An update joins maps, so a name that is gone inside a map is named too."""
    out = {}
    for k in {**old, **new}:
        a, b = old.get(k, NONE), new.get(k, NONE)
        if b is NONE:
            out[k] = REMOVE
        elif not same(a, b):
            out[k] = {**b, **_change(a, b)} if isinstance(a, dict) and isinstance(b, dict) else b
    return out


def save_stats(store, actor="stats"):
    """The numbers in every client's record, for the list of clients in the dashboard. Only written when a number is different."""
    with store.batch() as c:
        for cid, n in store.stats().items():
            had = (store.client(cid).get("stats") or {}) if cid != OWNER else {}
            n = {**{k: v for k, v in n.items() if v is not None}, **{k: had[k] for k in ("missing",) if k in had}}     # that one is clients.py's
            if cid != OWNER and {**had, "at": None} != {**n, "at": None}:
                store._put(c, cid, "clients", cid, {"stats": n}, actor, strict=False)


def push(store, again=None, write=None):
    """The writes that bring the dashboard up to date, as ([[{"op", "path", "data", "ifVersion"}, ... up to 50], ...], notes). A second push
    is refused until accepted() or a pull: it would list only what is new since then, in the place of writes that perhaps nobody has sent.
    Whether they arrived is seen at the next pull, and what did not arrive is listed again after it.
    ifVersion: the version of the last pull; the dashboard then refuses to write over something newer.
    again: a client (or "all") whose documents are all sent once more.
    write: called with the batches, returns where they are; when it fails nothing counts as sent."""
    if not store._meta("pulled"):
        raise DbError("invalid", "Pull first, so that ApplyJet knows what the dashboard has: python tools/db.py pull FILE")
    if not again and (place := store._meta("open")):
        raise DbError("invalid", f"The writes of the last push are still open: {place}. Nothing new was made ready, and they are as they were. Not sent "
                                 "yet? Send them. The dashboard took all of them? Then python tools/db.py push --done, and push again when there is "
                                 "more. One was refused? Save the dashboard's lists again, pull, then push.")
    ops, notes, blind = [], [], 0
    with store.batch() as c:
        if again:
            c.execute("DELETE FROM remote WHERE conn='dashboard' AND client_id IN (SELECT id FROM clients WHERE ? IN (id, 'all'))",
                      (again if again == "all" else store._need(again),))
        save_stats(store)
        for r in store._rows("SELECT DISTINCT client_id FROM answers "
                             "WHERE client_id NOT IN (SELECT client_id FROM workflow WHERE id='answers')"):
            store._put(c, r[0], *ANSWERS, {"title": "Standard answers", "order": 90}, "push", strict=False)     # the document around them
        links, missing = _links(store), 0
        away = {k[0] for k, link in links.items() if link["digest"] == GONE} - {OWNER}
        wait = {(cid, "applications", id) for cid, x in _waiting(store).items() for id in x["ids"]}

        def op(key, link, kind, known, **data):
            nonlocal blind
            one = {"op": kind, "path": path_of(store, *key), **data}
            if link and link["version"] and link["sent"] is None:
                one["ifVersion"] = link["version"]
            blind += "ifVersion" not in one and known
            ops.append(one)

        for col, spec in store.cols.items():
            for r in c.execute(f"SELECT * FROM {q(col)}") if col != "answers" else ():
                doc = store._doc(col, r)
                key = cid, _, id = (doc["id"] if col == "clients" else r["client_id"], col, doc["id"])
                link = links.pop(key, None)
                if cid in away or key in wait or key == (OWNER, "clients", OWNER):         # the owner is no client in the dashboard
                    continue
                mine = mine_of(store, *key)[0] if key[1:] == ANSWERS else store.fields(col, doc)
                known = json.loads(link["sent"] or link["base"] or "null") if link else None
                change = dict(mine) if known is None else _change(known, mine)
                if known is not None and not change:
                    continue
                if link and link["digest"] == MISSING:            # an update of what is not there: the dashboard would refuse the whole batch
                    missing += 1
                    continue
                if key[1:] == ANSWERS and "items" in change:
                    change["items"] = listed(mine["items"])
                if known is None:
                    change["created"] = doc["created"]
                    if spec["scope"] == "shared" and cid != OWNER:
                        change["client"] = cid
                size = len(dumps(mine).encode())
                if size > DOC_BYTES - 1000:
                    notes.append(f"{path_of(store, *key)} is too large for the dashboard ({size // 1024} KB, at most "
                                 f"{DOC_BYTES // 1024} KB). It was not sent.")
                    continue
                op(key, link, "set" if known is None else "update", known is not None, data={**change, "updated": doc["updated"]})
                store._link(cid, "dashboard", col, id, remote_id=ops[-1]["path"], sent=dumps(mine))
        for key, link in links.items():                           # we know it from the dashboard, and it was deleted here
            if link["sent"] != "null" and key[0] not in away and key[1] in store.cols:
                op(key, link, "delete", True)
                store._link(key[0], "dashboard", *key[1:], sent="null")
        if wait:
            notes.append(f"{len(wait)} applications wait for the rest of the dashboard's list and were not sent. Save all pages of it, pull, then "
                         "push.")
        if missing:
            notes.append(f"{missing} documents were changed here, but the last pull did not find them in the dashboard. They were not sent.")
        if blind:
            notes.append(f"For {blind} of the writes the version of the document is not known (it was sent before and not read again, or "
                         "it came from a backup file). When the dashboard refuses them: save its lists again, pull, then push.")
        batches, size = [], BATCH_BYTES
        ops.sort(key=lambda o: (o["op"] == "delete", _records_first(o["path"])[0] ^ (o["op"] == "delete"), o["path"]))
        for one in ops:                                           # a client's record first, when it is deleted last
            n = len(dumps(one).encode())
            if size + n > BATCH_BYTES or len(batches[-1]) == BATCH:
                batches.append([])
                size = 0
            batches[-1].append(one)
            size += n
        place = write(batches) if write else None
        if ops:
            _keep(c, "open", place or "the list that this gave back")
    return batches, notes


def accepted(store):
    """The dashboard took all writes of the last push. So it has now what we sent, and each version is one higher: a value that a person puts
    back there after that counts as a change, and a new document that a later pull does not find was deleted there. The time is kept too: in a
    list that was saved before it the new documents are missing as well, so a pull refuses such a list. Returns how many writes there were."""
    with store.batch() as c:
        keys = [(r[0], r[1], r[2]) for r in c.execute("SELECT client_id, collection, doc_id FROM remote WHERE conn='dashboard' AND sent IS NOT NULL")]
        c.execute("DELETE FROM remote WHERE conn='dashboard' AND sent='null' AND client_id IN (SELECT id FROM clients)")
        c.execute("UPDATE remote SET version=CASE WHEN base IS NULL THEN 1 ELSE version+1 END, base=sent, sent=NULL, raw=NULL "
                  "WHERE conn='dashboard' AND sent<>'null'")
        took = {**json.loads(store._meta("accepted") or "{}"), **{path_of(store, *k).rpartition("/")[0]: time.time() for k in keys}}
        _keep(c, "accepted", json.dumps(took))
        c.execute("DELETE FROM meta WHERE key='open'")
    return len(keys)


# ------------------------------------------------------------------ other databases ----
DIALECTS = {                                                      # what is not named is TEXT
    "sqlite": db.SQLITE,
    "d1": db.SQLITE,
    "postgres": {"int": "BIGINT", "number": "DOUBLE PRECISION", "bool": "BOOLEAN", "date": "DATE", "time": "TIMESTAMPTZ", "list": "JSONB",
                 "map": "JSONB"},
    "mysql": {"int": "BIGINT", "number": "DOUBLE", "bool": "BOOLEAN", "date": "DATE", "time": "VARCHAR(40)", "list": "JSON",
              "map": "JSON", "choice": "VARCHAR(40)", "long": "MEDIUMTEXT", "ref": "VARCHAR(200)",
              "id": "VARCHAR(200) CHARACTER SET ascii COLLATE ascii_bin"},
}
D1_STATEMENT, PIECE = 95_000, 20_000                              # bytes in one statement (its limit is 100 KB); letters in one piece


def _dialect(name):
    if name not in DIALECTS:
        raise DbError("invalid", f"The dialect is one of: {', '.join(DIALECTS)}.")
    return DIALECTS[name], (lambda n: f"`{n}`") if name == "mysql" else q


def _text(v, dialect, kind=None):
    """A text as it is written in SQL."""
    if kind == "time" and dialect == "postgres":                  # it does not know all the forms that we accept
        v = moment(v).isoformat()
    return "'" + (v.replace("\\", "\\\\") if dialect == "mysql" else v).replace("'", "''") + "'"


def _about(f):
    """What a table or a field is, as a comment in one line."""
    parts = [f["label"], f.get("note"), f"One of: {', '.join(f['options'])}" if "options" in f else None,
             f"The id of a row in {f['ref']}" if "ref" in f else None]
    return re.sub(r"\s+", " ", ". ".join(p.strip().rstrip(".") for p in parts if p)).replace(";", ",")


def _columns(col, spec):
    """(name, field, rule) of every column of a table."""
    own = [] if col == "clients" else [("client_id", {"type": "id", "label": "The client this belongs to"}, "NOT NULL")]
    return [*own, ("id", {"type": "id", "label": "Id", "note": "A short text, such as acme-sdr"}, "NOT NULL"),
            ("rev", {"type": "int", "label": "Counts the changes"}, "NOT NULL"),
            ("created", {"type": "time", "label": "Made at"}, "NOT NULL"),
            ("updated", {"type": "time", "label": "Changed at"}, "NOT NULL"), *((n, f, "") for n, f in db.columns(spec)),
            ("extra", {"type": "map", "label": "Fields that are not in the definition"}, "")]


def ddl(schema, dialect):
    """The tables, indexes and comments for another database. All names are those of db/schema.json."""
    types, n = _dialect(dialect)
    lite, my = types is db.SQLITE, dialect == "mysql"
    out = [f"-- ApplyJet's tables for {dialect}, made from db/schema.json version {schema['version']} by: "
           f"python tools/db.py ddl --dialect {dialect}",
           "-- Every table except clients has client_id. Deleting a client deletes all of their rows"
           + (", when PRAGMA foreign_keys is ON." if dialect == "sqlite" else "."), ""]
    for col, spec in schema["collections"].items():
        cols, about = _columns(col, spec), _about({"label": spec["label"], "note": spec.get("note")})
        key = ["id"] if col == "clients" else ["client_id", "id"]
        indexes = [("_".join([col, *ix]), [*key[:-1], *ix]) for ix in spec.get("indexes", [])]
        body = [(" ".join([n(name), types.get("ref" if "ref" in f else f["type"], "TEXT"), rule]).rstrip()
                 + (f" COMMENT {_text(_about(f)[:1000], dialect)}" if my else ""), _about(f)) for name, f, rule in cols]
        body.append((f"PRIMARY KEY ({', '.join(map(n, key))})", ""))
        if col != "clients":
            body.append((f"FOREIGN KEY ({n('client_id')}) REFERENCES {n('clients')} ({n('id')}) ON DELETE CASCADE", ""))
        if my:                                                    # it has no CREATE INDEX IF NOT EXISTS, and a text needs a length there
            short = {name for name, f, _ in cols if f["type"] not in ("text", "url", "long") or "ref" in f}
            body += [(f"KEY {n(name)} ({', '.join(n(c) + ('' if c in short else '(191)') for c in part)})", "") for name, part in indexes]
        out.append(f"CREATE TABLE IF NOT EXISTS {n(col)} (" + (f"  -- {about}" if lite else ""))
        out += [f"  {sql}{',' if i < len(body) else ''}" + (f"  -- {note}" if lite and note else "")
                for i, (sql, note) in enumerate(body, 1)]
        out.append(f") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT={_text(about, dialect)};" if my else ");")
        if dialect == "postgres":
            out.append(f"COMMENT ON TABLE {n(col)} IS {_text(about, dialect)};")
            out += [f"COMMENT ON COLUMN {n(col)}.{n(name)} IS {_text(_about(f), dialect)};" for name, f, _ in cols]
        if not my:
            out += [f"CREATE INDEX IF NOT EXISTS {n(name)} ON {n(col)} ({', '.join(map(n, part))});" for name, part in indexes]
        out.append("")
    return "\n".join(out)


def data_sql(store, client, dialect):
    """The rows of one client, or of "all", for the tables of ddl(), as pieces of text. It can run again: what the other database has about
    these clients is deleted first, and with "all" also what it has about clients who were deleted here."""
    types, n = _dialect(dialect)
    ids = [store._need(client)] if client != "all" else [c["id"] for c in store.clients()]
    old = list(ids) if client != "all" else [r[0] for r in store._rows("SELECT id FROM clients UNION SELECT client_id FROM events "
                                                                       "WHERE collection='clients' AND action='deleted' ORDER BY 1")]
    yield f"-- ApplyJet's data ({client}) for {dialect}, {db.now()}. The tables: python tools/db.py ddl --dialect {dialect}\n"
    if dialect == "postgres":
        yield f"SET TIME ZONE '{zone_of(store)}';  -- the clock of a time without a zone\n"
    if dialect != "d1":                                           # D1 makes its own transaction and refuses this word
        yield "BEGIN;\n"
    for col in reversed(store.cols):                              # clients is the first one, so it goes last
        for i in range(0, len(old), 500):
            names = ", ".join(_text(x, dialect) for x in old[i:i + 500])
            yield f"DELETE FROM {n(col)} WHERE {n('id' if col == 'clients' else 'client_id')} IN ({names});\n"
    for col, spec in store.cols.items():
        kinds = {name: f["type"] for name, f, _ in _columns(col, spec)}
        for cid in ids:
            key = "id" if col == "clients" else "client_id"
            for r in store._rows(f"SELECT * FROM {q(col)} WHERE {key}=? ORDER BY id", (cid,)):
                vals = {k: str(bool(r[k])).upper() if kinds[k] == "bool" else str(r[k]) if kinds[k] in ("int", "number")
                        else _text(r[k], dialect, kinds[k]) for k in r.keys() if r[k] is not None}
                yield from _insert(n(col), n, vals, r, cid, col, dialect)
    if dialect != "d1":
        yield "COMMIT;\n"


def _insert(table, n, vals, row, cid, col, dialect):
    """One row as an INSERT. For D1 a statement that is too long gets its longest texts piece by piece after it."""
    def sql():
        return f"INSERT INTO {table} ({', '.join(map(n, vals))}) VALUES ({', '.join(vals.values())});\n"
    late = []
    while dialect == "d1" and len(sql().encode()) > D1_STATEMENT:
        k = max(vals, key=lambda k: len(vals[k]))
        late.append(k)
        vals[k] = "''"
    yield sql()
    where = " AND ".join(f"{n(k)}={_text(v, dialect)}" for k, v in ([] if col == "clients" else [("client_id", cid)]) + [("id", row["id"])])
    for k in late:
        for i in range(0, len(row[k]), PIECE):
            yield f"UPDATE {table} SET {n(k)} = {n(k)} || {_text(row[k][i:i + PIECE], dialect)} WHERE {where};\n"


JSON_KIND = {"int": "integer", "number": "number", "bool": "boolean", "list": "array", "map": "object"}
JSON_MORE = {"date": {"format": "date"}, "email": {"format": "email"}, "url": {"format": "uri", "pattern": "^https?://"},
             "time": {"pattern": r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}([.,]\d+)?)? ?([Zz]|[+-]\d{2}:?\d{2})?)?$"}}


def _json_fields(fields):
    names = {"options": "enum", "min": "minimum", "max": "maxLength", "default": "default", "note": "description"}
    out = {}
    for name, f in fields.items():
        kind = JSON_KIND.get(f["type"], "string")
        out[name] = {"type": kind, "title": f["label"], **JSON_MORE.get(f["type"], {}),
                     **{("maximum" if k == "max" and kind != "string" else to): f[k] for k, to in names.items() if k in f}}
    return out


def jsonschema(schema, col):
    """One collection as standard JSON Schema: a document as the database gives it. Other fields are allowed and kept."""
    spec = schema["collections"][col]
    own = {"id": {"type": "string", "title": "Id", "maxLength": 200},
           "rev": {"type": "integer", "title": "Counts the changes", "readOnly": True},
           "created": {"type": "string", "title": "Made at", "readOnly": True},
           "updated": {"type": "string", "title": "Changed at", "readOnly": True}}
    if spec["scope"] == "shared":
        own["client"] = {"type": "string", "title": "The client this belongs to", "description": "Missing: the owner (me)."}
    out = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": f"urn:applyjet:{col}:{schema['version']}",
           "title": spec["label"], "description": spec.get("note", ""), "type": "object",
           "properties": {**own, **_json_fields(spec["fields"])},
           "required": [n for n, f in spec["fields"].items() if f.get("required")], "additionalProperties": True}
    if "documents" in spec:                                       # one document per subject, each with its own fields
        out["$defs"] = {id: {"type": "object", "title": d["label"], **({"description": d["note"]} if "note" in d else {}),
                             "properties": _json_fields(d["fields"]), "additionalProperties": True} for id, d in spec["documents"].items()}
    return {k: v for k, v in out.items() if v not in ("", [])}


if __name__ == "__main__":
    print(__doc__)

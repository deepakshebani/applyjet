"""api.py: ApplyJet's database for other programs, over HTTP: a website, a CRM, an automation. Standard library only.

  python tools/api.py key add --name my-site --client nora --rights write      prints the key, once
  python tools/api.py key list                 python tools/api.py key revoke k1a2b3c4
  python tools/api.py serve [--port 8846]      http://127.0.0.1:8846, for programs on this computer
  python tools/api.py openapi --out db/openapi.json      the description of all routes; make it again when db/schema.json or ROUTES changed

Every call except /v1/health and /openapi.json needs the header "Authorization: Bearer KEY". A key is for one client or for all, and it
reads, or reads and writes. With a key for one client every other client looks as if it did not exist, and only a key for all clients adds
or deletes a client. No key notes what a client agreed to (consent_on, consent_submit_on): a person does that. Nor does a key write what the checks of ApplyJet found (approved, sending, gates ...). The routes are in ROUTES below and in db/openapi.json. Examples that work: docs/database.md.

For other computers: leave the server on 127.0.0.1 and put a web server with HTTPS in front of it (Caddy, nginx, a Cloudflare Tunnel).
The log has the time, the route, the status and the id of the key; never the id of a person, a value or the key itself.
"""
import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import socket
import socketserver
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, unquote_plus

import db
import db_sync as sync
from db import CHECKED, DbError, dumps

PORT, BODY, PAGE, MOST = 8846, 1024 * 1024, 100, 500              # bytes of a request at most; records on a page, and at most
AT_ONCE, SECONDS = 16, 20                                         # calls answered at the same time; how long a silent caller may take
NO_KEY, NEW = 3, 64                                               # the same for callers who have not shown a key yet, and how many of them
AGREED = ("consent_on", "consent_submit_on")
STATUS = {"invalid": 400, "forbidden": 403, "not_found": 404, "duplicate": 409, "stale": 412, "busy": 503}

ROUTES = (                                                        # method, address, method of Call, what the key must allow, about
    ("GET", "/v1/health", "health", None, "Is the API running? Needs no key"),
    ("GET", "/openapi.json", "openapi", None, "This description. Needs no key"),
    ("GET", "/v1/clients", "clients", "read", "The clients, page by page"),
    ("POST", "/v1/clients", "add_client", "write", "Add a client. Without an id it gets one made from the name"),
    ("GET", "/v1/clients/{client}", "client", "read", "The record of one client"),
    ("PATCH", "/v1/clients/{client}", "change_client", "write", "Change fields of the record; null clears one"),
    ("DELETE", "/v1/clients/{client}", "delete_client", "write", "Delete a client and everything about them, for good"),
    ("GET", "/v1/clients/{client}/export", "export", "read", "Everything of one client in one file"),
    ("GET", "/v1/clients/{client}/{collection}", "list", "read", "Page by page"),
    ("POST", "/v1/clients/{client}/{collection}", "add", "write", "Add one. 409 with its id when the same one is there already"),
    ("GET", "/v1/clients/{client}/{collection}/{id}", "get", "read", "Read one"),
    ("PUT", "/v1/clients/{client}/{collection}/{id}", "save", "write", "Save a whole one; fields that are not sent are cleared"),
    ("PATCH", "/v1/clients/{client}/{collection}/{id}", "change", "write", "Change fields; null clears one"),
    ("DELETE", "/v1/clients/{client}/{collection}/{id}", "delete", "write", "Delete one"),
    ("POST", "/v1/import", "load", "write", "Add and update many at once, in any shape that db.py import reads. Deletes nothing"),
    ("GET", "/v1/changes", "changes", "read", "What changed after the number since, oldest first. Ask again with next"),
    ("POST", "/v1/leases", "claim", "write", "This worker does this step for this client now. Again by the same worker: more time"),
    ("DELETE", "/v1/leases", "release", "write", "The worker is done"),
)


class Refused(Exception):
    """The answer when something can't be done."""

    def __init__(self, status, code, message, headers=None, **more):
        super().__init__(message)
        self.status, self.headers, self.body = status, headers or {}, {"error": {"code": code, "message": message, **more}}


# ------------------------------------------------------------------ keys --------------
def _sha(text):
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def add_key(store, name, client=None, rights="read"):
    """Makes a key for one client, or for all (None). The key itself is only in the answer: the database has its SHA-256."""
    if not isinstance(name, str) or not 0 < len(name.strip()) <= 60:
        raise DbError("invalid", "A key needs a name of at most 60 characters: the program that uses it.")
    if rights not in ("read", "write"):
        raise DbError("invalid", "The rights are read or write.")
    key = "aj_" + secrets.token_urlsafe(32)
    row = {"id": "k" + secrets.token_hex(4), "name": name.strip(), "client": client, "rights": rights}
    with store.batch() as c:
        c.execute("INSERT INTO api_keys (id,name,client_id,rights,sha256,created) VALUES (?,?,?,?,?,?)",
                  (row["id"], row["name"], store._need(client) if client else None, rights, _sha(key), db.now()))
    return {**row, "key": key}


def keys(store):
    return [{"id": r["id"], "name": r["name"], "client": r["client_id"], "rights": r["rights"], "created": r["created"], "used": r["used"],
             "revoked": r["revoked"]} for r in store._rows("SELECT * FROM api_keys ORDER BY created, id")]


def revoke_key(store, id):
    """The key stops working at once. False when there is no such key, or it was revoked before."""
    with store.batch() as c:
        return c.execute("UPDATE api_keys SET revoked=? WHERE id=? AND revoked IS NULL", (db.now(), id)).rowcount > 0


def find_key(store, text):
    r = store._one("SELECT * FROM api_keys WHERE sha256=? AND revoked IS NULL", (_sha(text),))
    if r and r["used"] != db.today().isoformat():                 # only the day, so that reading does not write each time
        with contextlib.suppress(DbError), store.batch() as c:
            c.execute("UPDATE api_keys SET used=? WHERE id=?", (db.today().isoformat(), r["id"]))
    return r


# ------------------------------------------------------------------ one call ----------
def bind(template, path):
    """The parts of an address by their names, or None when it is not this route."""
    want, have = template.split("/"), path.split("/")
    if len(want) != len(have) or not all(w == h or (w[:1] == "{" and h) for w, h in zip(want, have)):
        return None
    return {w[1:-1]: unquote(h) for w, h in zip(want, have) if w[:1] == "{"}


def whole(text, name, low, high):
    if not re.fullmatch(r"\d{1,15}", text, re.A) or not low <= int(text) <= high:
        raise Refused(400, "invalid", f"{name} is a whole number from {low} to {high}.")
    return int(text)


class Call(BaseHTTPRequestHandler):
    """One request. A method that ROUTES names gives (status, value, headers), or raises Refused or DbError."""
    protocol_version, timeout, key, route, left, sent, placed = "HTTP/1.1", NO_KEY, None, "", 0, None, False

    # ---- the way of a request
    def work(self):
        began = time.perf_counter()
        self.close_connection = True                              # one call per connection, so no caller holds a place for longer
        try:
            status, value, headers = self.run()
        except Refused as e:
            status, value, headers = e.status, e.body, e.headers
        except DbError as e:
            status, value = STATUS[e.code], {"error": {"code": e.code, "message": str(e)}}
            headers = {"Retry-After": "2"} if status == 503 else {}
        except OSError:                                           # the caller went away, or did not send what it promised
            return
        except Exception as e:                                    # a mistake of ours: the caller gets a number, the log the place
            number, at = secrets.token_hex(4), traceback.extract_tb(e.__traceback__)[-1]
            self.server.say(f"error {number}: {type(e).__name__} in {os.path.basename(at.filename)} line {at.lineno}")
            text = f"Something went wrong in the server. Its log has more under the number {number}."
            status, value, headers = 500, {"error": {"code": "error", "message": text}}, {}
        self.answer(status, value, headers)
        with contextlib.suppress(OSError):                        # else the caller may see a broken connection instead of the answer
            rest = min(self.left, 4 * BODY)
            while rest > 0 and (part := self.rfile.read1(min(rest, 65536))):
                rest -= len(part)
        self.server.say(f"{self.command} {self.route or '(no such address)'} {status} {(time.perf_counter() - began) * 1000:.0f} ms "
                        f"{self.key['id'] if self.key else '-'}")

    def finish(self):
        if self.placed:
            self.server.room.release()
        super().finish()

    def place(self):
        """Only a caller with a key takes one of the AT_ONCE places, so that nobody else can hold them all."""
        self.server.known(self.connection)
        self.connection.settimeout(SECONDS)
        self.placed = self.server.room.acquire(timeout=SECONDS)
        if not self.placed:
            raise DbError("busy", "Too many calls at the same time. Try again in a moment.")

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = work

    def run(self):
        self.store, length = self.server.store, self.headers.get("Content-Length") or ""
        self.left = int(length) if re.fullmatch(r"\d{1,15}", length, re.A) else 0           # what the caller still sends
        path, _, self.query = self.path.partition("?")
        method = "GET" if self.command == "HEAD" else self.command
        there = [(r, names) for r in ROUTES if (names := bind(r[1], path)) is not None]
        if not there:
            raise Refused(404, "not_found", "There is no such address. All of them are in /openapi.json.")
        self.route, allowed = there[0][0][1], ", ".join(r[0] for r, _ in there)
        if method == "OPTIONS" and self.origin():                 # a browser asks before it calls from a web page
            return 204, None, {"Access-Control-Allow-Methods": allowed, "Access-Control-Max-Age": "600",
                               "Access-Control-Allow-Headers": "Authorization, Content-Type, If-Match, If-None-Match, Idempotency-Key"}
        route, names = next(((r, n) for r, n in there if r[0] == method), (None, None))
        if not route:
            raise Refused(405, "invalid", f"{method} is not possible here, only {allowed}.", {"Allow": allowed})
        self.route, do = route[1], getattr(self, "on_" + route[2])
        if not route[3]:
            return do()
        self.key = self.who()
        self.place()
        if route[3] == "write" and self.key["rights"] != "write":
            raise Refused(403, "forbidden", "This key can only read.")
        if "client" in names:
            self.mine(names["client"])
        if "collection" in names:
            if names["collection"] not in self.store.cols or names["collection"] == "clients":
                raise Refused(404, "not_found", f"There is no collection '{names['collection'][:40]}'.")
            self.route = self.route.replace("{collection}", names["collection"])
        return self.once(lambda: do(**names), names.get("client")) if method == "POST" else do(**names)

    def answer(self, status, value, headers):
        body = b"" if value is None else (dumps(value) + "\n").encode("utf-8", "replace")
        origin = self.origin()
        web = {"Access-Control-Allow-Origin": origin, "Access-Control-Expose-Headers": "ETag, Location, Retry-After"} if origin else {}
        headers = {"Date": self.date_time_string(), "Server": "ApplyJet", "Connection": "close", "Cache-Control": "no-store",
                   "X-Content-Type-Options": "nosniff", **headers, **web,
                   **({"Content-Type": "application/json; charset=utf-8"} if body else {}),
                   **({"Content-Length": str(len(body))} if status not in (204, 304) else {}),
                   **({"Vary": "Origin"} if self.server.origins else {})}
        with contextlib.suppress(OSError):
            self.send_response_only(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(b"" if self.command == "HEAD" else body)

    def send_error(self, code, message=None, explain=None):       # http.server calls this for what it can't read itself
        self.close_connection, self.command = True, self.command or "-"
        self.answer(code, {"error": {"code": "invalid", "message": "This is not a request that can be read."}}, {})
        self.server.say(f"- (not readable) {code}")

    def log_message(self, *_):                                    # its own log would have the ids of people
        pass

    # ---- who asks, and for what
    def origin(self):
        """The web page that asks, when pages from there may use the API (--allow-origin)."""
        o = getattr(self, "headers", None) and self.headers.get("Origin")
        return o if o and {o, "*"} & self.server.origins else None

    def who(self):
        kind, _, text = (self.headers.get("Authorization") or "").partition(" ")
        key = find_key(self.store, text.strip()) if kind.lower() == "bearer" and text.strip() else None
        if not key:
            raise Refused(401, "unauthorized", "A valid key is needed, in the header: Authorization: Bearer KEY",
                          {"WWW-Authenticate": "Bearer"})
        return key

    def mine(self, cid):
        """This client, when it is there and the key is for it. Else the same answer for both, so nobody learns who is a client."""
        can = isinstance(cid, str) and db.CLIENT_ID.fullmatch(cid) and self.key["client_id"] in (None, cid)
        if not can or not self.store.client(cid):
            raise Refused(404, "not_found", f"There is no client '{str(cid)[:40]}'.")
        return cid

    def for_all(self):
        if self.key["client_id"]:
            raise Refused(403, "forbidden", "Only a key for all clients can add or delete a client.")

    def agreed(self, doc, old=None):
        """What a client agreed to is noted by a person, in the dashboard or with tools/clients.py, never by a program with a key."""
        for name in AGREED:
            if name in doc and self.date(name, doc[name]) != (old or {}).get(name):
                raise Refused(403, "forbidden", f"{name} can't be set or changed with a key: a person notes in the dashboard what the client "
                                                "agreed to. To stop the work, set status to paused.")

    def checked(self, col, doc, old, whole=False):
        """An outside program can't approve an application or say that it was not sent: these fields are written by the tools of ApplyJet only.
        whole: the document replaces the old one, so what is not in it would be lost."""
        for name in CHECKED if col == "applications" and isinstance(doc, dict) else ():
            if name in doc and not db.same(doc[name], (old or {}).get(name)):
                raise Refused(403, "forbidden", f"{name} can't be set or changed with a key: only the checks of ApplyJet write it.")
            if whole and name in (old or {}):
                doc[name] = old[name]
        return doc

    def date(self, name, v):
        try:
            return db.read_value(self.store.cols["clients"]["fields"][name], v)
        except ValueError:
            return v

    @property
    def actor(self):
        return f"api:{self.key['name']}"

    def asked(self, *names, more=False):
        """The query as ({name: value} of these names, [conditions such as "date>=2026-12-01"]). A program that sends names and values
        writes the same condition as the name date>= with a value."""
        given, rest = {}, []
        for part in filter(None, self.query.split("&")):
            name, eq, v = part.partition("=")
            name, v = unquote_plus(name), unquote_plus(v)
            if name in names and name not in given:
                given[name] = v
            elif more and name not in names:
                rest.append(name + ("=" if eq and not name.endswith("=") else "") + v)
            else:
                raise Refused(400, "invalid", f"The parameter '{name[:40]}' is {'there twice' if name in given else 'not known here'}.")
        return given, rest

    def body(self, kind=dict):
        """The JSON that was sent."""
        if self.sent is None:
            if "Transfer-Encoding" in self.headers or not re.fullmatch(r"\d{1,15}", self.headers.get("Content-Length") or "", re.A):
                raise Refused(411, "invalid", "The length of the body is missing (Content-Length).")
            if self.left > BODY:
                raise Refused(413, "too_large", "A request can have at most 1 MB.")
            parts, end = [], time.monotonic() + 3 * SECONDS
            while self.left:
                part = self.rfile.read1(self.left)
                if not part or time.monotonic() > end:
                    raise ConnectionError
                parts.append(part)
                self.left -= len(part)
            try:
                self.sent = json.loads(b"".join(parts))
            except (ValueError, RecursionError):
                raise Refused(400, "invalid", "The body is not whole JSON.") from None
        if not isinstance(self.sent, kind):
            raise Refused(400, "invalid", "The body has to be a JSON object with names and values.")
        return self.sent

    def once(self, do, cid):
        """A POST with the header Idempotency-Key is done once: the same request again within a day gets the same answer again."""
        idem = self.headers.get("Idempotency-Key")
        self.body((dict, list))                                   # before the database is taken: a slow caller must not hold it
        if idem is None:
            return do()
        if not re.fullmatch(r"[!-~]{1,200}", idem):
            raise Refused(400, "invalid", "An Idempotency-Key has 1 to 200 letters, digits or signs, without spaces.")
        code, name = _sha(json.dumps([self.path, self.sent], sort_keys=True)), (self.key["id"], idem)
        with self.store.batch() as c:
            c.execute("DELETE FROM api_replies WHERE at<?", (db.stamp(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)),))
            old = c.execute("SELECT * FROM api_replies WHERE key_id=? AND idem=?", name).fetchone()
            if old and old["digest"] != code:
                raise Refused(422, "invalid", "This Idempotency-Key was used for another request. Take a new one.")
            if old:
                value, headers = json.loads(old["body"])
                return old["status"], value, {**headers, "Idempotent-Replayed": "true"}
            status, value, headers = do()
            about = cid or (value.get("client") or value.get("id") or self.key["client_id"] if isinstance(value, dict) else None)
            c.execute("INSERT INTO api_replies VALUES (?,?,?,?,?,?,?)", (*name, code, status, dumps([value, headers]), about, db.now()))
        return status, value, headers

    # ---- answers that many routes give
    def one(self, doc, status=200, place=None):
        """One record with its version as the ETag. 304 when the caller has this version already (If-None-Match)."""
        tag = f'"{doc["rev"]}"'
        if self.command in ("GET", "HEAD") and tag in re.findall(r'"[^"]*"', self.headers.get("If-None-Match") or ""):
            return 304, None, {"ETag": tag}
        return status, doc, {"ETag": tag, **({"Location": place} if place else {})}

    def page(self, cid, col):
        o, rest = self.asked("limit", "cursor", "updated_since", "sort", more=True)
        since = re.sub(r"(T[\d:.]+) (\d\d:?\d\d)$", r"\1+\2", o.get("updated_since") or "") or None      # in an address + means a space
        sort, limit = o.get("sort") or "", whole(o.get("limit") or str(PAGE), "limit", 1, MOST)
        where, order, desc = db.conditions(self.store.cols[col], rest), sort.lstrip("-") or None, sort.startswith("-")
        return 200, self.store.page(cid, col, where, order, desc, limit, o.get("cursor") or None, since), {}

    def if_rev(self):
        """The version that the record must still have (If-Match), 0 when it must not be there yet (If-None-Match: *), else None."""
        want = self.headers.get("If-Match")
        if want is None:
            return 0 if (self.headers.get("If-None-Match") or "").strip() == "*" else None
        m = re.fullmatch(r'\s*(?:W/)?"?(\d{1,15})"?\s*', want, re.A)
        if not m:
            raise Refused(400, "invalid", 'If-Match has to be the ETag of the record, such as "3".')
        return int(m[1])

    def fields(self, id):
        doc = self.body()
        if doc.get("id") not in (None, id):
            raise Refused(400, "invalid", "The id in the body is not the id in the address.")
        return {**doc, "id": id}

    # ---- the routes
    def on_health(self):
        return 200, {"ok": True, "app": "ApplyJet", "version": self.store.schema["version"]}, {}

    def on_openapi(self):
        return 200, self.server.description, {}

    def on_clients(self):
        return self.page(self.key["client_id"], "clients")

    def on_add_client(self):
        self.for_all()
        doc = self.body()
        with self.store.batch():
            if doc.get("id") and self.store.client(doc["id"]):
                raise Refused(409, "duplicate", "There is already a client with this id.", {"Location": f"/v1/clients/{doc['id']}"},
                              id=doc["id"])
            self.agreed(doc)
            c = self.store.save_client(doc, self.actor)[0]
        return self.one(c, 201, f"/v1/clients/{c['id']}")

    def on_client(self, client):
        return self.one(self.store.client(client) or self.mine(client))      # the second one says 404 when it was deleted just now

    def on_change_client(self, client):
        doc, want = self.fields(client), self.if_rev()
        with self.store.batch():
            self.mine(client)                                     # 404 when it was deleted just now: a change must not bring it back
            self.agreed(doc, self.store.client(client))
            return self.one(self.store.save_client(doc, self.actor, if_rev=want)[0])

    def on_delete_client(self, client):
        self.for_all()
        gone, home = self.store.delete_client(client, self.actor, if_rev=self.if_rev()), db.folder_of(self.store, client)
        if not home:
            return 200, {"deleted": gone}, {}
        import ws                                                 # the files are not the API's to delete, but nobody works from them now
        file = os.path.join(home, "client.json")
        why = f"deleted on {ws.today(client)}. Only this folder is left: python tools/clients.py delete {client} --yes"
        try:
            old = ws.read_json(file)
        except ws.WsError:
            old = {}
        ws.save_json(file, {**(old if isinstance(old, dict) else {"id": client}), "status": "paused", "broken": why})
        return 200, {"deleted": gone, "left": "The files of this client are still on the computer of ApplyJet. "
                                              f"There: python tools/clients.py delete {client} --yes"}, {}

    def on_export(self, client):
        with self.store.reading():
            return 200, sync.dump(self.store, client), {}

    def on_list(self, client, collection):
        return self.page(client, collection)

    def on_add(self, client, collection):
        doc, state = self.store.add(client, collection, self.checked(collection, self.body(), None), self.actor)
        place = f"/v1/clients/{client}/{collection}/{quote(doc['id'], safe=':@+~')}"
        if state == "duplicate":
            raise Refused(409, "duplicate", "This is there already.", {"Location": place}, id=doc["id"])
        return self.one(doc, 201, place)

    def on_get(self, client, collection, id):
        doc = self.store.get(client, collection, id)
        if not doc:
            raise Refused(404, "not_found", f"There is no {collection}/{id[:200]}.")
        return self.one(doc)

    def on_save(self, client, collection, id):
        doc, want = self.fields(id), self.if_rev()
        with self.store.batch():
            doc = self.checked(collection, doc, self.store.get(client, collection, id), whole=True)
            doc, state = self.store.put(client, collection, doc, self.actor, replace=True, if_rev=want)
        return self.one(doc, 201 if state == "created" else 200)

    def on_change(self, client, collection, id):
        doc, want = self.fields(id), self.if_rev()
        with self.store.batch():
            self.on_get(client, collection, id)                   # 404 when it is not there
            self.checked(collection, doc, self.store.get(client, collection, id))
            return self.one(self.store.put(client, collection, doc, self.actor, if_rev=want)[0])

    def on_delete(self, client, collection, id):
        if not self.store.remove(client, collection, id, self.actor, if_rev=self.if_rev()):
            raise Refused(404, "not_found", f"There is no {collection}/{id[:200]}.")
        return 204, None, {}

    def on_load(self):
        o, snap = self.asked("client")[0], sync.Snapshot(self.store.schema)
        cid = self.mine(o["client"]) if "client" in o else self.key["client_id"]
        snap.take(self.body((dict, list)))                        # never sync.read: that opens files by their names
        if not snap.docs:
            raise Refused(400, "invalid", " ".join(["There is nothing to read here.", *snap.notes]))
        for path in [p for p in snap.docs if re.fullmatch("clients/[^/]+", p)]:
            who, doc = path.partition("/")[2], snap.docs[path][0]
            old = db.CLIENT_ID.fullmatch(who) and self.store.client(who) or {}
            for name in AGREED:
                if self.date(name, doc.get(name)) not in (None, old.get(name)):
                    del doc[name]
                    snap.notes.append(f"{who}: {name} was left out. A person notes in the dashboard what the client agreed to.")
        for path in [p for p in snap.docs if re.search("(^|/)applications/[^/]+$", p)]:
            p, doc = path.split("/"), snap.docs[path][0]
            who = cid or (p[1] if len(p) == 4 else db.OWNER)
            old = db.CLIENT_ID.fullmatch(who) and self.store._find("applications", who, p[-1]) or {}
            for name in CHECKED:
                if name in doc and not db.same(doc[name], old.get(name)):
                    del doc[name]
                    snap.notes.append(f"{path}: {name} was left out. Only the checks of ApplyJet write it.")
        return 200, sync.load(self.store, snap, cid, self.actor), {}

    def on_changes(self):
        o = self.asked("since", "limit", "client")[0]
        cid = self.mine(o["client"]) if "client" in o else self.key["client_id"]
        since, limit = whole(o.get("since") or "0", "since", 0, 2 ** 48), whole(o.get("limit") or str(PAGE), "limit", 1, MOST)
        return 200, self.store.changes(since, cid, limit), {}

    def on_claim(self):
        b = self.body()
        cid = self.mine(b.get("client") or self.key["client_id"] or "")
        try:
            return 200, self.store.claim(cid, b.get("step"), b.get("worker"), b.get("seconds", 900)), {}
        except DbError as e:
            if e.code != "busy":
                raise
            raise Refused(409, "busy", str(e)) from None          # another worker has it, which is no trouble of the server

    def on_release(self):
        o = self.asked("client", "step", "worker")[0]
        if not self.store.release(self.mine(o.get("client") or self.key["client_id"] or ""), o.get("step"), o.get("worker")):
            raise Refused(404, "not_found", "This worker does not hold this step.")
        return 204, None, {}


class Server(ThreadingHTTPServer):
    """store: one Store for all calls. origins: web pages that may call from a browser. say: where the lines of the log go."""
    daemon_threads, request_queue_size = True, 64
    allow_reuse_address = os.name != "nt"                         # on Windows this would let a second server take the same port

    def __init__(self, store, host="127.0.0.1", port=PORT, origins=(), say=None):
        self.store, self.origins, self.description = store, set(origins), openapi(store.schema)
        self.say = say or (lambda text: print(f"{db.now()} {text}", file=sys.stderr, flush=True))
        self.room, self.new, self.lock = threading.BoundedSemaphore(AT_ONCE), {}, threading.Lock()    # new: callers without a key so far
        super().__init__((host, port), Call)

    def server_bind(self):                                        # the one of http.server asks the network for a name, which can take long
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def process_request(self, request, address):
        with self.lock:
            self.new[request] = True
            old = next(iter(self.new)) if len(self.new) > NEW else None
        if old:                                                   # the one who waits longest without a key has to go
            self.known(old)
            with contextlib.suppress(OSError):
                old.shutdown(socket.SHUT_RDWR)
        super().process_request(request, address)

    def known(self, request):
        with self.lock:
            self.new.pop(request, None)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.known(request)

    def handle_error(self, request, address):
        self.say(f"- connection lost ({sys.exc_info()[0].__name__})")


# ------------------------------------------------------------------ the description ---
def openapi(schema):
    """All routes as OpenAPI 3.1, made from ROUTES and db/schema.json, so that other tools can make a client out of it."""
    def ref(name, part="schemas"):
        return {"$ref": f"#/components/{part}/{name}"}

    def js(s):
        return {"application/json": {"schema": s}}

    def obj(need="", **fields):
        return {"type": "object", "properties": fields, **({"required": need.split()} if need else {})}

    def param(name, about, where="query", **kind):
        return {"name": name, "in": where, "description": about, "schema": kind or {"type": "string"},
                **({"required": True} if where == "path" else {})}

    text, number, cols, kinds = {"type": "string"}, {"type": "integer"}, schema["collections"], {}
    texts, numbers = {"type": "array", "items": text}, {"type": "object", "additionalProperties": number}
    for col, spec in cols.items():
        need = [n for n, f in spec["fields"].items() if f.get("required") and "default" not in f]
        s = {k: v for k, v in sync.jsonschema(schema, col).items() if k not in ("$schema", "$id", "$defs", "required")}
        kinds[col] = {**s, **({"required": need} if need else {})}
    kinds["change_of_fields"] = {"type": "object", "additionalProperties": True,
                                 "description": "Only the fields to change. null clears a field."}
    kinds["error"] = obj("error", error=obj(
        "code message", code={**text, "enum": [*STATUS, "unauthorized", "too_large", "error"]}, message=text,
        id={**text, "description": "With 409 duplicate: the record that is there."}))
    kinds["event"] = obj(
        "seq ts client actor action collection id fields", seq=number, ts=text, client=text, actor=text, collection=text, id=text,
        action={**text, "enum": ["created", "updated", "deleted", "conflict", "restored"]}, fields=texts,
        values={"type": "object", "description": "For status, date and board_stage: [the old value, the new value]."})
    kinds["lease"] = obj("client step worker until", client=text, step=text, worker=text, until=text)
    kinds["import"] = {"description": "A backup of the dashboard, an export of one client, {collection: {id: document}} or [{path, data}].",
                       "type": ["object", "array"], "items": {"type": "object"}}
    params = {
        "client": param("client", "The id of a client, such as nora", "path"), "id": param("id", "The id of the record", "path"),
        "limit": param("limit", f"At most so many ({PAGE} when it is not given)", type="integer", minimum=1, maximum=MOST),
        "cursor": param("cursor", "next of the page before"),
        "updated_since": param("updated_since", "Only what was saved at that time or later: 2026-12-22T10:00:00Z. "
                                                "What was deleted is in /v1/changes"),
        "sort": param("sort", "A field; with a minus the other way round: -date"),
        "where": {**param("where", "Any short field as a filter: status=applied,interview or date>=2026-12-01 or fit<=50 or "
                                   "priority!=low or resume= (not set)", type="object", additionalProperties=text),
                  "style": "form", "explode": True},
        "since": param("since", "The number next of the last answer; 0 for all", type="integer", minimum=0),
        "only_client": param("client", "Only for this client"), "step": param("step", "The step"),
        "worker": param("worker", "Who holds it"),
        "if_match": param("If-Match", "The ETag that was read: 412 when somebody changed the record since then", "header"),
        "idempotency_key": param("Idempotency-Key", "The same request with the same key again within a day is done only once", "header")}
    asks = {"clients": "limit cursor updated_since sort where", "list": "limit cursor updated_since sort where", "load": "only_client",
            "changes": "since limit only_client", "release": "only_client step worker"}
    seconds = {**number, "minimum": 1, "maximum": 86400, "default": 900}
    send = {"add_client": ref("clients"), "change_client": ref("change_of_fields"), "change": ref("change_of_fields"),
            "load": ref("import"), "claim": obj("client step worker", client=text, step=text, worker=text, seconds=seconds)}
    # what a route gives; the others give one record, or nothing (None)
    gives = {"health": obj(ok={"type": "boolean"}, app=text, version=number), "openapi": {"type": "object"}, "export": {"type": "object"},
             "delete_client": obj("deleted", deleted=numbers, left={**text, "description": "What is still there, and how to delete it."}), "delete": None, "claim": ref("lease"), "release": None,
             "changes": obj("items next", items={"type": "array", "items": ref("event")}, next=number),
             "load": obj("created updated same notes", created=number, updated=number, same=number, notes=texts)}
    paths = {}
    for method, path, name, right, about in ROUTES:
        for col in [c for c in cols if c != "clients"] if "{collection}" in path else [""]:
            one, label = ref(col or "clients"), cols[col]["label"] if col else ""
            page = obj("items next", items={"type": "array", "items": one}, next={"type": ["string", "null"]})
            result = page if name in ("clients", "list") else gives.get(name, one)
            status = "204" if result is None else "201" if name in ("add", "add_client") else "200"
            body = one if name in ("add", "save") else send.get(name)
            names = [n for n in ("client", "id") if f"{{{n}}}" in path] + asks.get(name, "").split()
            names += ["idempotency_key"] * (method == "POST")
            names += ["if_match"] * (name in ("change_client", "delete_client", "save", "change", "delete"))
            paths.setdefault(path.replace("{collection}", col), {})[method.lower()] = {
                "operationId": f"{name}_{col}" if col else name, "summary": f"{label}: {about[0].lower()}{about[1:]}" if col else about,
                "tags": [label or ("Clients" if path.startswith("/v1/clients") else "ApplyJet")],
                **({"parameters": [ref(n, "parameters") for n in names]} if names else {}),
                **({"requestBody": {"required": True, "content": js(body)}} if body else {}),
                "responses": {status: {"description": "Done", **({"content": js(result)} if result else {})},
                              **({"default": ref("error", "responses")} if right else {})}, **({} if right else {"security": []})}
    info = {"title": "ApplyJet", "version": str(schema["version"]),
            "description": "Clients, their job applications and everything around them. Every record has id, rev (counts its changes, "
                           "also in the ETag), created and updated."}
    parts = {"securitySchemes": {"key": {"type": "http", "scheme": "bearer", "description": "python tools/api.py key add --name my-site"}},
             "parameters": params, "responses": {"error": {"description": "Not done, and why", "content": js(ref("error"))}},
             "schemas": kinds}
    return {"openapi": "3.1.0", "info": info, "servers": [{"url": f"http://127.0.0.1:{PORT}"}], "security": [{"key": []}],
            "paths": paths, "components": parts}


# ------------------------------------------------------------------ the command line --
def cmd_serve(s, a):
    try:
        server = Server(s, a.host, a.port, a.allow_origin or ())
    except (OSError, OverflowError) as e:
        raise DbError("invalid", f"The address {a.host}, port {a.port} can't be used ({getattr(e, 'strerror', None) or e}). "
                                 "Another port: --port") from None
    url = f"http://{a.host}:{server.server_port}"
    with server:
        print(dumps({"url": url}) if a.json
              else f"ApplyJet's API: {url}   Database: {os.path.abspath(s.path)}   To stop it: Ctrl+C", flush=True)
        if a.host not in ("127.0.0.1", "localhost"):
            print("Careful: other computers can reach this address, and it is plain HTTP. Put a web server with HTTPS in front of it; "
                  "else keys and personal data can be read on the way.", file=sys.stderr, flush=True)
        if not any(not k["revoked"] for k in keys(s)):
            print("There is no key yet: python tools/api.py key add --name my-site", file=sys.stderr, flush=True)
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()
    return None, "Stopped."


def cmd_key(s, a):
    if a.action == "add":
        who = a.client or os.environ.get("APPLYJET_CLIENT") or "all"
        k = add_key(s, a.name, None if who == "all" else who, a.rights)
        about, does = "all clients" if who == "all" else who, "reads" if a.rights == "read" else "reads and writes"
        return {**k, "client": who}, (f"Key {k['id']} '{k['name']}' for {about}: {does}. It is shown only now:\n{k['key']}\n"
                                      "Keep it in the settings of the other program (an environment variable), never in its code or in a "
                                      "web page.")
    if a.action == "revoke":
        if not revoke_key(s, a.id):
            raise DbError("not_found", f"There is no working key {a.id}. All of them: python tools/api.py key list")
        return {"revoked": a.id}, f"Key {a.id} does not work any more."
    rows = [{**k, "client": k["client"] or "all"} for k in keys(s)]
    days = [{**k, **{h: (k[h] or "")[:10] for h in ("created", "used", "revoked")}} for k in rows]
    heads = ("id", "name", "client", "rights", "created", "used", "revoked")
    return rows, db.table(heads, [[k[h] for h in heads] for k in days]) if rows else "No keys."


def cmd_openapi(_, a):
    text = json.dumps(openapi(db.load_schema()), ensure_ascii=False, indent=1) + "\n"
    return db.saved(a.out, text) if a.out else (None, text.rstrip("\n"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv

    def common(p):
        p.add_argument("--db", help="the database file (default: APPLYJET_DB, else data/applyjet.db)")
        p.add_argument("--json", action="store_true", help="the answer as JSON")
        return p

    def work():
        p = db._Parser(prog="api.py", description=__doc__, formatter_class=db.argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
        sub = p.add_subparsers(dest="command", required=True, metavar="serve | key | openapi")
        serve = common(sub.add_parser("serve", help="starts the server", allow_abbrev=False))
        serve.add_argument("--port", type=int, default=PORT)
        serve.add_argument("--host", default="127.0.0.1", help="another address than this computer only: put HTTPS in front")
        serve.add_argument("--allow-origin", action="append", metavar="https://example.com",
                           help="web pages from there may call from a browser")
        key = sub.add_parser("key", help="who may use it", allow_abbrev=False)
        key = key.add_subparsers(dest="action", required=True, metavar="add | list | revoke")
        add = common(key.add_parser("add", help="a new key", allow_abbrev=False))
        add.add_argument("--name", required=True, help="the program that uses it")
        add.add_argument("--client", help="one client, or all (default: APPLYJET_CLIENT, else all)")
        add.add_argument("--rights", choices=["read", "write"], default="read")
        common(key.add_parser("list", help="all keys, without the keys themselves", allow_abbrev=False))
        common(key.add_parser("revoke", help="makes a key useless", allow_abbrev=False)).add_argument("id")
        common(sub.add_parser("openapi", help="the description of all routes", allow_abbrev=False)).add_argument("--out")
        a = p.parse_args(argv)
        if a.command == "openapi":
            return cmd_openapi(None, a)
        one = db.only()
        if one and not (a.command == "key" and a.action == "add" and (a.client or one) == one):
            raise DbError("forbidden", f"APPLYJET_CLIENT is {one}: this run works for {one} and nobody else.")
        with db.Store(a.db) as s:
            return (cmd_serve if a.command == "serve" else cmd_key)(s, a)
    return db.answer(argv, work)


if __name__ == "__main__":
    sys.exit(main())

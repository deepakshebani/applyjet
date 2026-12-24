"""Tests of ApplyJet's HTTP server: tools/api.py, db/openapi.json and the examples in docs/database.md.

  python tests/test_api.py                 all of them (about 20 seconds)
  python tests/test_api.py Requests        one class

Standard library only. The server runs on 127.0.0.1 with a free port and a database in a temporary folder; nothing else is called.
All people, companies and addresses are made up.
"""
import contextlib
import http.client
import io
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from urllib.parse import quote, urlencode

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.pop("APPLYJET_CLIENT", None)
os.environ["APPLYJET_DB"] = os.path.join(tempfile.gettempdir(), "applyjet-tests-never-used.db")
import api  # noqa: E402
import db  # noqa: E402

NORA = {"id": "nora", "name": "Nora Byrne", "email": "nora@example.com", "status": "active", "consent_on": "2026-12-01"}
OMAR = {"id": "omar", "name": "Omar Haddad", "email": "omar@example.com", "status": "active", "consent_on": "2026-12-02"}
JOB = {"company": "Acme Ltd", "role": "Sales Development Representative", "link": "https://www.example.com/jobs/1?utm_source=x"}
STATUS = (*db.SENT, "dropped")


class Case(unittest.TestCase):
    """A server with two clients and three keys for every test."""
    origins = ()

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="applyjet-api-")
        self.path = os.path.join(self.dir, "a.db")
        self.s, self.log = db.Store(self.path), []
        self.s.save_client(NORA)
        self.s.save_client(OMAR)
        self.all, self.nora, self.reader = (api.add_key(self.s, n, c, r)["key"] for n, c, r in (
            ("everything", None, "write"), ("her site", "nora", "write"), ("her page", "nora", "read")))
        self.server = api.Server(self.s, port=0, origins=self.origins, say=self.log.append)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
        self.thread.start()
        self.port = self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)
        self.s.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def call(self, method, path, body=None, key=NotImplemented, raw=None, **headers):
        """(status, value, headers) of one call. key: the one for everything when it is not given."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {k.replace("_", "-"): v for k, v in headers.items()}
        key = self.all if key is NotImplemented else key
        if key:
            h["Authorization"] = f"Bearer {key}"
        try:
            c.request(method, path, raw if raw is not None else None if body is None else json.dumps(body), h)
            r = c.getresponse()
            data = r.read()
        finally:
            c.close()
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        if data:
            self.assertEqual(r.headers["Content-Type"], "application/json; charset=utf-8")
        return r.status, json.loads(data) if data else None, r.headers

    def ok(self, *args, status=200, **kw):
        got = self.call(*args, **kw)
        self.assertEqual(got[0], status, got[1])
        return got[1]

    def refused(self, status, code, *args, words=".", **kw):
        got, value, headers = self.call(*args, **kw)
        self.assertEqual((got, value["error"]["code"]), (status, code), (args, value))
        self.assertRegex(value["error"]["message"], words)
        return value["error"], headers


class Routes(Case):
    """What every route does."""

    def test_the_life_of_a_client(self):
        self.assertEqual(self.ok("GET", "/v1/health", key=None), {"ok": True, "app": "ApplyJet", "version": self.s.schema["version"]})
        status, mei, h = self.call("POST", "/v1/clients", {"name": "Mei Lin", "email": "mei@example.com", "external": {"shop": {"id": 7}}})
        self.assertEqual((status, mei["id"], mei["status"], h["Location"], h["ETag"]),
                         (201, "mei-lin", "paused", "/v1/clients/mei-lin", '"1"'))
        self.assertEqual(self.refused(409, "duplicate", "POST", "/v1/clients", {"id": "mei-lin", "name": "Mei"})[0]["id"], "mei-lin")
        self.assertEqual([c["id"] for c in self.ok("GET", "/v1/clients?sort=name")["items"]], ["mei-lin", "nora", "omar", "me"])
        self.assertEqual([c["id"] for c in self.ok("GET", "/v1/clients?status=paused")["items"]], ["mei-lin"])
        self.refused(400, "invalid", "PATCH", "/v1/clients/mei-lin", {"status": "active"}, words="consent_on is missing")
        self.s.save_client({"id": "mei-lin", "consent_on": "2026-12-22"})                        # a person notes it, never a program
        mei = self.ok("PATCH", "/v1/clients/mei-lin", {"status": "active", "consent_on": "2026-12-22", "email": None})
        self.assertEqual((mei["rev"], "email" in mei, mei["external"]), (3, False, {"shop": {"id": 7}}))
        self.assertEqual(self.ok("GET", "/v1/clients/mei-lin"), mei)
        self.ok("POST", "/v1/clients/mei-lin/applications", JOB, status=201)
        self.assertEqual(self.ok("DELETE", "/v1/clients/mei-lin"), {"deleted": {"applications": 1}})
        self.refused(404, "not_found", "GET", "/v1/clients/mei-lin")
        self.assertEqual([(e["action"], e["actor"]) for e in self.ok("GET", "/v1/changes?client=nora")["items"]], [("created", "cli")])
        self.refused(403, "forbidden", "DELETE", "/v1/clients/me", words="owner")

    def test_a_program_never_notes_what_a_client_agreed_to(self):
        said = {"words": "a person notes in the dashboard what the client agreed to"}
        for body in ({"consent_submit_on": "2026-12-22"}, {"consent_on": "2026-12-05"}, {"consent_on": None}, {"consent_on": ""}):
            self.refused(403, "forbidden", "PATCH", "/v1/clients/nora", body, key=self.nora, **said)
        self.refused(403, "forbidden", "POST", "/v1/clients", {"name": "Mei Lin", "consent_on": "2026-12-22"}, **said)
        self.assertIsNone(self.s.client("mei-lin"))
        self.assertEqual(self.ok("PATCH", "/v1/clients/nora", {"consent_on": "2026-12-01T10:00:00Z", "city": "Cork"})["city"], "Cork")
        new = {"name": "Nora Byrne", "city": "Galway", "consent_on": "2026-12-05", "consent_submit_on": "2026-12-05"}
        for body in ({"clients": {"nora": new}}, [{"path": "clients/nora", "data": new}],
                     {"app": "ApplyJet", "kind": "client", "client": {"id": "nora", **new}, "data": {}}):
            r = self.ok("POST", "/v1/import", body, key=self.nora)
            self.assertRegex(" ".join(r["notes"]), "nora: consent_on was left out.*nora: consent_submit_on was left out")
        nora = self.s.client("nora")
        self.assertEqual((nora["consent_on"], nora.get("consent_submit_on")), ("2026-12-01", None))

    def test_a_program_never_approves_an_application(self):
        """What the checks found, and that Submit was pressed, is written by the tools of ApplyJet only."""
        words, mark = "only the checks of ApplyJet write it", {"at": "2026-12-22T10:00", "by": "w1", "state": "unsure"}
        self.s.put("nora", "applications", {"id": "a", **JOB, "sending": mark, "gates_passed": True})
        place = "/v1/clients/nora/applications"
        for body in ({"approved": {"link": "https://example.com"}}, {"sending": None}, {"gates_passed": False}, {"ats_score": 99}, {"open_check": "open"}):
            self.refused(403, "forbidden", "PATCH", f"{place}/a", body, key=self.nora, words=words)
            if None not in body.values():
                self.refused(403, "forbidden", "POST", place, {"company": "Other", "role": "Analyst", **body}, key=self.nora, words=words)
        self.refused(403, "forbidden", "PUT", f"{place}/a", {**JOB, "sending": {}}, key=self.nora, words=words)
        doc = self.ok("PUT", f"{place}/a", {**JOB, "notes": "all of it is new"}, key=self.nora)       # what is left out here is not lost
        self.assertEqual((doc["sending"], doc["gates_passed"], doc["notes"]), (mark, True, "all of it is new"))
        self.ok("PUT", f"{place}/a", doc, key=self.nora)                                             # the same values are no change
        r = self.ok("POST", "/v1/import", {"applications": {"a": {**JOB, "sending": {}, "notes": "from a file"}}}, key=self.nora)
        self.assertRegex(" ".join(r["notes"]), "sending was left out")
        self.assertEqual(self.s.get("nora", "applications", "a")["sending"], mark)

    def test_a_deleted_client_with_a_folder(self):
        """The database is empty of them, the folder stays, and nobody works from it any more."""
        home = os.path.join(self.dir, "clients", "nora")
        os.makedirs(home)
        with open(os.path.join(home, "client.json"), "w", encoding="utf-8") as f:
            json.dump(NORA, f)
        with unittest.mock.patch.dict(os.environ, {"APPLYJET_DB": self.path, "APPLYJET_CLIENTS": os.path.join(self.dir, "clients")}):
            self.assertRegex(self.ok("DELETE", "/v1/clients/nora")["left"], "clients.py delete nora --yes")
            self.assertEqual(self.ok("DELETE", "/v1/clients/omar"), {"deleted": {}})
            import ws
            self.assertRegex(ws.why_not(ws.record("nora"), "2026-12-23"), "deleted on .*clients.py delete nora --yes")

    def test_the_life_of_a_document(self):
        at = "/v1/clients/nora/applications"
        status, a, h = self.call("POST", at, {**JOB, "salary": "40k", "notes": "Zo\u00eb \u674e\u6885 \U0001f642 'x' \"y\""})
        self.assertEqual((status, a["id"], a["status"], a["salary"], h["Location"]),
                         (201, "acme-ltd-sales-development-representative", "shortlisted", "40k", f"{at}/{a['id']}"))
        self.assertEqual(self.ok("GET", h["Location"]), a)
        e, h = self.refused(409, "duplicate", "POST", at, {"company": "Another name", "role": "x", "link": "https://example.com/jobs/1/"})
        self.assertEqual((e["id"], h["Location"]), (a["id"], f"{at}/{a['id']}"))
        b = self.ok("PATCH", h["Location"], {"status": "Applied", "date": "2026-12-22T21:00:00Z", "salary": None, "fit": "80"})
        self.assertEqual((b["status"], b["date"], b["fit"], "salary" in b, b["notes"], b["rev"]),
                         ("applied", "2026-12-22", 80, False, a["notes"], 2))
        status, c, h = self.call("PUT", f"{at}/other:1+x@y~z", {"company": "Bmce", "role": "AE", "status": "offer"})
        self.assertEqual((status, c["id"], h["ETag"]), (201, "other:1+x@y~z", '"1"'))
        self.assertEqual(self.ok("GET", f"{at}/{quote('other:1+x@y~z', safe='')}"), c)
        d = self.ok("PUT", f"{at}/{c['id']}", {"id": c["id"], "company": "Bmce", "role": "AE"})
        # what is not sent is cleared, or has its default
        self.assertEqual((d["rev"], d["status"]), (2, "shortlisted"))
        self.assertEqual(self.ok("PUT", f"{at}/{c['id']}", {"company": "Bmce", "role": "AE"})["rev"], 2)
        self.assertEqual({x["id"] for x in self.ok("GET", at)["items"]}, {a["id"], c["id"]})
        status, value, h = self.call("DELETE", f"{at}/{c['id']}")
        self.assertEqual((status, value, h["Content-Length"]), (204, None, None))
        for method, body in (("GET", None), ("DELETE", None), ("PATCH", {"fit": 5})):
            self.refused(404, "not_found", method, f"{at}/{c['id']}", body, words="There is no applications/other")
        self.assertEqual(self.ok("PUT", "/v1/clients/nora/settings/schedule", {"daily_target": 5}, status=201)["daily_target"], 5)
        self.assertEqual(self.ok("POST", "/v1/clients/nora/requests", {"text": "Find more"}, status=201)["client"], "nora")
        self.assertEqual({e["actor"] for e in self.ok("GET", "/v1/changes?since=2")["items"]}, {"api:everything"})

    def test_where_in_the_world(self):
        """The plan with places, the right to work and the three words about a job pass, and jobs can be asked for by country."""
        at = "/v1/clients/nora/"
        plan = {"daily_target": 5, "places": ["Berlin, Germany", "Europe"], "way": "remote", "remote_from": ["Ireland"], "visa": "may_work", "languages": ["English", "German"],
                "min_pay": {"amount": 32000, "currency": "EUR", "period": "year"}, "locations": ["Places abroad"], "remote_ok": False,
                "old_was": {"locations": ["Places abroad"], "remote_ok": False}}
        got = self.ok("PUT", at + "settings/schedule", plan, status=201)
        self.assertEqual({k: got.get(k) for k in plan}, plan)
        rights = [{"cc": "IE", "may": True, "sponsor": False, "citizen": True, "note": ""}, {"cc": "*", "may": False, "sponsor": True, "citizen": False, "note": "asked on 3 May"}]
        got = self.ok("PUT", at + "config/profile", {"rights": rights, "relocate": True}, status=201)
        self.assertEqual((got["rights"], got["relocate"]), (rights, True))
        got = self.ok("POST", at + "requests", {"type": "find_jobs", "places": ["Austria"], "way": "onsite"}, status=201)
        self.assertEqual((got["places"], got["way"]), (["Austria"], "onsite"))
        for i, (place, way, area) in enumerate((("Berlin, Germany", "hybrid", ""), ("Remote (Germany)", "remote", "Germany"), ("Dublin", "onsite", ""))):
            got = self.ok("POST", at + "applications", {"company": f"C{i}", "role": "SDR", "location": place, "way": way, "remote_in": area, "marks": ["pay not stated"]}, status=201)
            self.assertEqual((got["way"], got.get("remote_in") or "", got["marks"]), (way, area, ["pay not stated"]))
        self.assertEqual([x["company"] for x in self.ok("GET", at + "applications?country=DE&sort=company")["items"]], ["C0", "C1"])
        self.assertEqual([x["company"] for x in self.ok("GET", at + "applications?way=onsite")["items"]], ["C2"])
        self.refused(400, "invalid", "PATCH", at + "settings/schedule", {"way": "sometimes"})

    def test_filters_and_pages(self):
        with self.s.batch():
            for i in range(230):
                self.s.put("nora", "applications", {"id": f"j{i:03}", "company": f"C & {i % 7}", "role": "A=B", "status": STATUS[i % 5],
                                                    "date": f"2026-12-{i % 20 + 1:02}", "fit": i % 101})
        at, all_of = "/v1/clients/nora/applications", self.s.list("nora", "applications")

        def ids(query):
            got, cursor = [], None
            for _ in range(99):
                r = self.ok("GET", f"{at}?{query}" + (f"&cursor={cursor}" if cursor else ""))
                got += [d["id"] for d in r["items"]]
                cursor = r["next"]
                if not cursor:
                    return got
        for query, want in (
                ("limit=50", lambda d: True), ("handoff=&limit=100", lambda d: True), ("priority!=&limit=3", lambda d: False),
                ("status=applied,offer&limit=7", lambda d: d["status"] in ("applied", "offer")), ("fit>98", lambda d: d["fit"] > 98),
                ("date>=2026-12-15&date<=2026-12-16", lambda d: d["date"][-2:] in ("15", "16")),
                ("date%3E=2026-12-19", lambda d: d["date"] >= "2026-12-19"), ("date%3E%3D2026-12-19", lambda d: d["date"] >= "2026-12-19"),
                (urlencode({"date>=": "2026-12-19", "status!=": "offer"}), lambda d: d["date"] >= "2026-12-19" and d["status"] != "offer"),
                (urlencode({"company": "C & 3", "role": "A=B"}), lambda d: d["company"] == "C & 3")):
            self.assertEqual(sorted(ids(query)), [d["id"] for d in all_of if want(d)], query)
        self.assertEqual(ids("sort=-fit&limit=33"), [d["id"] for d in sorted(all_of, key=lambda d: (d["fit"], d["id"]), reverse=True)])
        self.assertEqual(ids("sort=priority&limit=100"), sorted(d["id"] for d in all_of))
        since = db.now()
        time.sleep(.01)
        self.s.put("nora", "applications", {"id": "j005", "fit": 1})
        for form in (since, since.replace("Z", "+00:00")):
            self.assertEqual(ids(f"updated_since={form}"), ["j005"], form)
        for query, words in (("limit=0", "from 1 to 500"), ("limit=501", "from 1 to 500"), ("limit=x", "whole number"),
                             ("cursor=abc", "another list"), ("sort=nothere", "can't sort"), ("nothere=1", "can't filter"),
                             ("activity=1", "can't filter"), ("date>=soon", "must be a date"), ("status=maybe", "must be one of"),
                             ("limit=1&limit=2", "is there twice"), ("status=applied&status=offer", "two conditions"),
                             ("updated_since=yesterday", "must be a time"), ("x", "condition"), ("fit>=1,2", "whole number"),
                             ("date>=", "needs one value"), ("company;DROP=1", "condition")):
            self.refused(400, "invalid", "GET", f"{at}?{query}", words=words)
        first = self.ok("GET", f"{at}?limit=2")
        self.refused(400, "invalid", "GET", f"{at}?limit=2&sort=fit&cursor={first['next']}", words="another list")

    def test_export_and_import(self):
        self.s.add("nora", "applications", JOB)
        self.s.put("omar", "contacts", {"id": "x", "name": "Mei Lin"})
        out = self.ok("GET", "/v1/clients/nora/export", key=self.reader)
        self.assertEqual((out["kind"], out["client"]["name"], list(out["data"]["applications"])),
                         ("client", "Nora Byrne", ["acme-ltd-sales-development-representative"]))
        self.assertEqual(self.ok("POST", "/v1/import", out), {"created": 0, "updated": 0, "same": 2, "notes": []})
        r = self.ok("POST", "/v1/import", {"contacts": {"c1": {"name": "Zo\u00eb"}, "c2": {"name": "Ann"}}})
        self.assertEqual((r["created"], len(self.s.list("me", "contacts"))), (2, 2))             # without a client it is the owner's
        r = self.ok("POST", "/v1/import?client=omar", [{"path": "applications/a", "data": {**JOB, "status": "strange"}}])
        self.assertEqual((r["created"], self.s.get("omar", "applications", "a")["status"]), (1, "strange"))
        r = self.ok("POST", "/v1/import", {"clients/zed": {"name": "Zed"}, "clients/zed/files/f": {"kind": "cv", "name": "a.docx"},
                                           "nothere/x": {}, "clients/gone/files/f": {"name": "x"}})
        self.assertEqual((r["created"], len(r["notes"])), (2, 2))

    def test_changes(self):
        r = self.ok("GET", "/v1/changes")
        for i in range(5):
            self.s.put("nora", "applications", {"id": "a", **JOB, "status": STATUS[i], "notes": "secret words"})
        self.s.put("omar", "applications", {"id": "a", **JOB})
        self.s.remove("nora", "applications", "a")
        got, n = [], r["next"]
        while (r := self.ok("GET", f"/v1/changes?since={n}&limit=2"))["items"]:
            got, n = got + r["items"], r["next"]
        self.assertEqual([(e["client"], e["action"]) for e in got],
                         [("nora", "created")] + [("nora", "updated")] * 4 + [("omar", "created"), ("nora", "deleted")])
        self.assertEqual((got[1]["values"], got[1]["fields"]), ({"status": ["applied", "interview"]}, ["status"]))
        self.assertNotIn("secret words", json.dumps(got))
        self.assertEqual({e["client"] for e in self.ok("GET", "/v1/changes?client=omar")["items"]}, {"omar"})
        for query in ("since=-1", "since=x", "limit=501", "clinet=omar"):
            self.refused(400, "invalid", "GET", f"/v1/changes?{query}")

    def test_leases(self):
        one = {"client": "nora", "step": "apply", "worker": "w1", "seconds": 60}
        a = self.ok("POST", "/v1/leases", one)
        self.assertEqual((a["client"], a["step"], a["worker"]), ("nora", "apply", "w1"))
        self.refused(409, "busy", "POST", "/v1/leases", {**one, "worker": "w2"}, words="w1 works on 'apply'")
        time.sleep(.01)
        self.assertGreater(self.ok("POST", "/v1/leases", one)["until"], a["until"])
        self.ok("POST", "/v1/leases", {**one, "client": "omar", "worker": "w2"})
        self.refused(404, "not_found", "DELETE", "/v1/leases?client=nora&step=apply&worker=w2")
        self.ok("DELETE", "/v1/leases?client=nora&step=apply&worker=w1", status=204)
        self.ok("POST", "/v1/leases", {**one, "worker": "w2"})
        for bad in ({}, {**one, "step": "A b"}, {**one, "worker": ""}, {**one, "worker": 5}, {**one, "seconds": 0}, {**one, "seconds": "x"},
                    {**one, "client": 5}, {**one, "client": ["nora"]}):
            self.assertIn(self.call("POST", "/v1/leases", bad)[0], (400, 404), bad)


def fill(path, client="nora", collection="applications", id="acme-ltd-sales-development-representative"):
    """The address of a route with real names in it."""
    return path.replace("{client}", client).replace("{collection}", collection).replace("{id}", id)


class Access(Case):
    """Who may do what."""

    def test_no_key_no_answer(self):
        self.s.add("nora", "applications", JOB)
        every = [(method, fill(path)) for method, path, _, right, _ in api.ROUTES if right]
        self.assertGreater(len(every), 12)
        old = api.add_key(self.s, "old", None, "write")
        self.assertTrue(api.revoke_key(self.s, old["id"]))
        before = self.s.last_seq()
        for method, path in every:
            for header in (None, "Bearer", "Bearer ", "Bearer x", f"Bearer {old['key']}", f"Bearer {self.all[:-1]}", f"Bearer {self.all} x",
                           f"Basic {self.all}", self.all, "Bearer " + api._sha(self.all)):
                e, h = self.refused(401, "unauthorized", method, path, {}, key=None, **({"Authorization": header} if header else {}))
                self.assertEqual(h["WWW-Authenticate"], "Bearer")
            # never in the address
            self.refused(401, "unauthorized", method, f"{path}?key={self.all}&access_token={self.all}", {}, key=None)
        self.assertEqual(self.s.last_seq(), before)

    def test_a_key_that_reads(self):
        self.s.add("nora", "applications", JOB)
        before = self.s.last_seq()
        for method, path, name, right, _ in api.ROUTES:
            if right == "write":
                self.refused(403, "forbidden", method, fill(path), JOB, key=self.reader, words="only read")
            else:
                self.ok(method, fill(path), key=self.reader)
        self.assertEqual(self.s.last_seq(), before)

    def test_one_client_never_sees_another(self):
        for cid, mark in (("nora", "OF-NORA"), ("omar", "OF-OMAR")):
            for col, spec in self.s.cols.items():
                if col not in ("clients", "settings", "config", "workflow"):
                    self.s.put(cid, col, {"id": "same" if spec["scope"] == "client" else cid, "name": mark, "kind": "cv", "company": mark,
                                          "role": mark, "q": mark})
            self.s.put(cid, "settings", {"id": "schedule", "daily_target": 5, "note": mark})
            self.s.claim(cid, "find", mark)
        before, seen = json.dumps(api.sync.dump(self.s, "omar")["data"]), []
        places = [(method, path, col, id) for method, path, _, right, _ in api.ROUTES if right
                  for col in (self.s.cols if "{collection}" in path else [""])
                  for id in (("same", "omar", "schedule") if "{id}" in path else [""])]
        for method, path, col, id in places:
            if "{client}" in path:                                # his, one that is not there, tricks: no difference
                body = None if method in ("GET", "DELETE") else {"id": id or "omar", "name": "Mine now", "client": "omar"}
                tricks = ("nobody", "OMAR", "me", "nora%2F..%2Fomar", "omar%00") if col in ("", "applications") else ()
                for cid in ("omar", *tricks):
                    e, _ = self.refused(404, "not_found", method, fill(path, cid, col, id), body, key=self.nora)
                    self.assertRegex(e["message"], "^There is no client '")
            if method == "GET":                                   # and in what she can read there is nothing of his
                status, value, _ = self.call(method, fill(path, "nora", col, id), key=self.nora)
                if status == 200:
                    seen.append(value)
                else:
                    self.assertRegex(value["error"]["message"], r"^There is no (\w+/(same|omar|schedule)\.|collection)")
        text = json.dumps(seen)
        self.assertGreater(text.count("OF-NORA"), 50)
        self.assertIsNone(re.search("OF-OMAR|omar|Omar", text))
        for query in ("?client=omar", "?client=me", "?client=nobody", "?client="):
            self.refused(404, "not_found", "GET", f"/v1/changes{query}", key=self.nora, words="no client")
            self.refused(404, "not_found", "POST", f"/v1/import{query}", {"contacts": {"c": {"name": "x"}}}, key=self.nora,
                         words="no client")
        self.refused(404, "not_found", "POST", "/v1/leases", {"client": "omar", "step": "find", "worker": "OF-OMAR"}, key=self.nora)
        self.refused(404, "not_found", "DELETE", "/v1/leases?client=omar&step=find&worker=OF-OMAR", key=self.nora)
        self.refused(403, "forbidden", "POST", "/v1/clients", {"name": "Zed"}, key=self.nora, words="all clients")
        self.refused(403, "forbidden", "DELETE", "/v1/clients/nora", key=self.nora, words="all clients")
        r = self.ok("POST", "/v1/import", {"clients/omar": {"name": "Hacked"},
                                           "clients/omar/applications/same": {"company": "Hacked", "role": "x"},
                                           "clients/zed": {"name": "Zed"}, "clients/me": {"name": "Hacked"},
                                           "requests/omar": {"client": "omar", "text": "Hacked"},
                                           "applications/new": {"company": "Hers", "role": "x"}}, key=self.nora)
        self.assertEqual((r["created"], r["updated"], len(r["notes"])), (1, 0, 5), r)
        self.assertEqual(self.s.get("nora", "applications", "new")["company"], "Hers")
        self.refused(409, "duplicate", "PUT", "/v1/clients/nora/requests/omar", {"text": "x"}, key=self.nora)
        self.refused(400, "invalid", "PUT", "/v1/clients/nora/requests/mine", {"text": "x", "client": "omar"}, key=self.nora,
                     words="another client")
        self.ok("DELETE", "/v1/clients/nora/applications/same", key=self.nora, status=204)
        self.assertEqual(json.dumps(api.sync.dump(self.s, "omar")["data"]), before)
        self.assertEqual(self.s.client("omar")["name"], "Omar Haddad")
        self.assertEqual([c["id"] for c in self.ok("GET", "/v1/clients", key=self.nora)["items"]], ["nora"])

    def test_keys_are_not_kept(self):
        self.ok("GET", "/v1/clients", key=self.reader)
        self.assertEqual({k["name"]: k["used"] for k in api.keys(self.s)},
                         {"everything": None, "her site": None, "her page": db.today().isoformat()})
        self.assertEqual(len({self.all, self.nora, self.reader}), 3)
        self.assertRegex(self.all, r"^aj_[\w-]{43}$")
        self.s._c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        with open(self.path, "rb") as f:
            data = f.read()
        self.assertNotIn(self.all[3:].encode(), data)
        self.assertIn(api._sha(self.all).encode(), data)
        self.assertNotIn(self.all[3:], json.dumps(api.keys(self.s)) + "".join(self.log))
        self.s.delete_client("nora")
        self.refused(401, "unauthorized", "GET", "/v1/clients", key=self.nora)
        for bad in (("", None, "read"), ("x" * 61, None, "read"), ("x", None, "admin"), (None, None, "read")):
            with self.assertRaises(db.DbError):
                api.add_key(self.s, *bad)
        with self.assertRaises(db.DbError):
            api.add_key(self.s, "x", "nobody", "read")


class Versions(Case):
    """Nobody writes over the change of somebody else, and nothing is done twice."""

    def test_etag(self):
        at = "/v1/clients/nora/applications/a"
        self.ok("PUT", at, JOB, status=201)
        _, _, h = self.call("GET", at)
        self.assertEqual(self.call("GET", at, If_None_Match=h["ETag"])[0:2], (304, None))
        self.assertEqual(self.call("GET", at, If_None_Match=f'"9", W/{h["ETag"]}')[0], 304)
        self.assertEqual(self.ok("PATCH", at, {"fit": 1}, If_Match=h["ETag"])["rev"], 2)
        self.assertEqual(self.call("GET", at, If_None_Match=h["ETag"])[0], 200)
        for method, body in (("PATCH", {"fit": 9}), ("PUT", {**JOB, "fit": 9}), ("DELETE", None)):
            self.refused(412, "stale", method, at, body, If_Match=h["ETag"], words="in the meantime")
            self.refused(400, "invalid", method, at, body, If_Match='"x"', words="ETag")
        self.assertEqual(self.s.get("nora", "applications", "a")["fit"], 1)
        self.ok("PATCH", at, {"fit": 2}, If_Match="2")
        self.ok("PATCH", at, {"fit": 3}, If_Match='W/"3"')
        self.refused(412, "stale", "PUT", at, JOB, If_None_Match="*")
        self.ok("PUT", "/v1/clients/nora/applications/new", {"company": "New", "role": "x"}, status=201, If_None_Match="*")
        self.refused(412, "stale", "PUT", "/v1/clients/nora/applications/new2", {"company": "New2", "role": "x"}, If_Match='"1"')
        self.ok("DELETE", at, status=204, If_Match='"4"')
        self.refused(412, "stale", "PATCH", "/v1/clients/nora", {"city": "Cork"}, If_Match='"5"')
        self.refused(412, "stale", "DELETE", "/v1/clients/nora", If_Match='"5"')
        self.ok("DELETE", "/v1/clients/nora", If_Match='"1"')

    def test_ten_writers(self):
        """Everybody adds 1 to the same number. With If-Match and trying again nothing is lost."""
        self.ok("PUT", "/v1/clients/nora/settings/prefs", {"n": 0}, status=201)
        errors, stale = [], []

        def work():
            try:
                for _ in range(5):
                    while True:
                        _, d, h = self.call("GET", "/v1/clients/nora/settings/prefs")
                        status = self.call("PATCH", "/v1/clients/nora/settings/prefs", {"n": d["n"] + 1}, If_Match=h["ETag"])[0]
                        if status == 200:
                            break
                        self.assertEqual(status, 412)
                        stale.append(1)
            except Exception as e:
                errors.append(e)
        threads = [threading.Thread(target=work) for _ in range(10)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(errors, [])
        self.assertEqual(self.s.get("nora", "settings", "prefs")["n"], 50)
        self.assertGreater(len(stale), 0)

    def test_done_once(self):
        at = "/v1/clients/nora/outreach"
        first = self.call("POST", at, {"message": "Hello"}, Idempotency_Key="order-1")
        again = self.call("POST", at, {"message": "Hello"}, Idempotency_Key="order-1")
        self.assertEqual((first[0], first[1], first[2]["Location"], first[2]["ETag"]),
                         (201, again[1], again[2]["Location"], again[2]["ETag"]))
        self.assertEqual((first[2]["Idempotent-Replayed"], again[2]["Idempotent-Replayed"]), (None, "true"))
        # another key is another caller
        self.ok("POST", at, {"message": "Hello"}, status=201, key=self.nora, Idempotency_Key="order-1")
        self.ok("POST", at, {"message": "Hello"}, status=201)
        self.assertEqual(len(self.s.list("nora", "outreach")), 3)
        self.refused(422, "invalid", "POST", at, {"message": "Other"}, Idempotency_Key="order-1", words="another request")
        self.refused(422, "invalid", "POST", at.replace("nora", "omar"), {"message": "Hello"}, Idempotency_Key="order-1")
        for bad in ("a b", "x" * 201, ""):
            self.refused(400, "invalid", "POST", at, {"message": "x"}, Idempotency_Key=bad)
        self.refused(400, "invalid", "POST", "/v1/clients/nora/applications", {"company": "Acme"}, Idempotency_Key="order-2")
        # what did not work is not remembered
        self.ok("POST", "/v1/clients/nora/applications", JOB, status=201, Idempotency_Key="order-2")
        for route, body in (("/v1/clients", {"name": "Mei Lin"}), ("/v1/import", {"contacts": {"c": {"name": "x"}}}),
                            ("/v1/leases", {"client": "nora", "step": "s", "worker": "w"})):
            a, b = (self.call("POST", route, body, Idempotency_Key="k" + route) for _ in range(2))
            self.assertEqual((a[0] in (200, 201), a[1], b[2]["Idempotent-Replayed"]), (True, b[1], "true"), route)
        self.assertEqual(len(self.s.clients()), 4)
        got = []
        threads = [threading.Thread(target=lambda: got.append(self.call("POST", at, {"message": "At once"},
                                                                        Idempotency_Key="order-3")[1]["id"])) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual((len(got), len(set(got))), (8, 1))
        self.s._c.execute("UPDATE api_replies SET at='2026-01-01T00:00:00.000Z'")
        self.ok("POST", at, {"message": "Next day"}, status=201, Idempotency_Key="order-1")
        self.assertEqual(self.s._one("SELECT count(*) FROM api_replies")[0], 1)
        self.s.delete_client("nora")                                                             # and the answers about her go with her
        self.assertEqual(self.s._one("SELECT count(*) FROM api_replies")[0], 0)


class Requests(Case):
    """What a careless or a bad caller sends."""

    def raw(self, data, end=True, wait=10):
        """The answer to bytes as they are."""
        with socket.create_connection(("127.0.0.1", self.port), timeout=wait) as c:
            c.sendall(data)
            if end:
                c.shutdown(socket.SHUT_WR)
            out = b""
            with contextlib.suppress(OSError):
                while part := c.recv(65536):
                    out += part
            return out

    def test_bodies(self):
        at = "/v1/clients/nora/applications"
        for raw, words in ((b"", "whole JSON"), (b"{", "whole JSON"), (b"[1,2]", "JSON object"), (b"null", "JSON object"),
                           (b'"C:/secret.json"', "JSON object"), (b"\xff\xfe\x00", "whole JSON"), (b"{\"a\": 1} x", "whole JSON"),
                           (b"[" * 100_000, "whole JSON"), (b'{"a": ' + b"9" * 5000 + b"}", "whole JSON"),
                           (b'{"company": "A", "role": "x", "x": ' + b"[" * 30 + b"]" * 30 + b"}", "nested too deeply"),
                           (b'{"company": "A"}', "Role is missing"), (b'{"company": {"a": 1}, "role": "x"}', "must be text"),
                           (b'{"company": "' + b"x" * 201 + b'", "role": "x"}', "at most 200"),
                           (b'{"id": "a/b", "company": "A", "role": "x"}', "An id has"),
                           (b'{"id": 5, "company": "A", "role": "x"}', "An id has"),
                           (b'{"company": "A", "role": "x", "link": "javascript:alert(1)"}', "must be a link")):
            self.refused(400, "invalid", "POST", at, raw=raw, words=words)
        self.assertEqual(self.s.list("nora", "applications"), [])
        self.refused(400, "invalid", "PUT", f"{at}/a", {"id": "b", **JOB}, words="not the id in the address")
        self.refused(413, "too_large", "POST", at, raw=b'{"company": "' + b"x" * api.BODY + b'"}', words="1 MB")
        self.ok("POST", at, {**JOB, "x": "y" * (api.BODY - 500)}, status=201)
        d = self.ok("POST", at, raw=b'{"company": "A\\u0000B", "role": "\\ud800 x", "nan": NaN, "big": 1e999}', status=201)
        self.assertEqual((d["company"], d["role"], "nan" in d, "big" in d), ("AB", "\ufffd x", False, False))
        head = f"POST {at} HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer {self.all}\r\n".encode()
        got = self.raw(head + b"Transfer-Encoding: chunked\r\n\r\n2\r\n{}\r\n0\r\n\r\n")
        self.assertRegex(got, rb"(?s)^HTTP/1.1 411 .*Content-Length")
        self.assertRegex(self.raw(head + b"\r\n"), rb"^HTTP/1.1 411 ")
        for length in (b"-5", b"1e3", b"\xb2", b"5, 5"):
            self.assertRegex(self.raw(head + b"Content-Length: " + length + b"\r\n\r\n{}"), rb"^HTTP/1.1 411 ")
        got = self.raw(head + b'Content-Length: 500\r\n\r\n{"company": "Half')
        # it never arrived whole, so nothing happened
        self.assertEqual((got, len(self.s.list("nora", "applications"))), (b"", 2))

    def test_addresses(self):
        for method, path in (("GET", "/"), ("GET", "/v1"), ("GET", "/v1/clients/"), ("DELETE", "/v1/clients/nora/"), ("GET", "/v2/clients"),
                             ("GET", "/v1/clients/nora/applications/a/b"), ("GET", "//v1/clients//nora"),
                             ("GET", "/v1/clients/nora/nothere"), ("GET", "/v1/clients/nora/clients"), ("GET", "/v1/clients/nora/api_keys"),
                             ("GET", "/v1/clients/nora/events/1"), ("GET", "/V1/CLIENTS"), ("POST", "/v1/clients/nora/export"),
                             ("GET", "/v1/clients/..%2f..%2fetc"), ("GET", "http://127.0.0.1/v1/clients"),
                             ("GET", "/v1/clients/nora/../omar")):
            self.refused(404, "not_found", method, path, {} if method == "POST" else None)
        for method, path, allow in (("DELETE", "/v1/clients", "GET, POST"),
                                    ("POST", "/v1/clients/nora/applications/a", "GET, PUT, PATCH, DELETE"), ("PUT", "/v1/health", "GET"),
                                    ("OPTIONS", "/v1/clients", "GET, POST")):
            self.assertEqual(self.refused(405, "invalid", method, path)[1]["Allow"], allow)
        for id in ("a%2Fb", "..", "%2e%2e", "a%20b", "a%00", "%", "x" * 201, "'%20OR%201=1--", "%F0%9F%99%82"):
            self.refused(400, "invalid", "GET", f"/v1/clients/nora/applications/{id}", words="An id has")
            self.refused(400, "invalid", "PUT", f"/v1/clients/nora/applications/{id}", JOB, words="An id has|id in the")
        self.assertEqual(self.call("HEAD", "/v1/clients")[0:2], (200, None))
        self.assertGreater(int(self.call("HEAD", "/v1/clients")[2]["Content-Length"]), 100)
        self.assertEqual(len(self.s.clients()), 3)

    def test_what_is_no_http(self):
        for data in (b"\x00\x01\x02\r\n\r\n", b"GET\r\n\r\n", b"GET / HTTP/9.9\r\n\r\n", b"GET /" + b"a" * 70000 + b" HTTP/1.1\r\n\r\n",
                     b"BREW /v1/health HTTP/1.1\r\nHost: x\r\n\r\n", b"GET /v1/health HTTP/1.1\r\n" + b"A: b\r\n" * 200 + b"\r\n",
                     b"GET /v1/health HTTP/1.1\r\nHost: x\r\n" + b"X: " + b"y" * 70000 + b"\r\n\r\n", b""):
            got = self.raw(data)
            self.assertNotIn(b"<", got)
            self.assertNotIn(b"Traceback", got)
            if b"HTTP/1.1 " in got:
                self.assertIn(b'{"error":{"code":"invalid"', got)
        self.ok("GET", "/v1/health", key=None)

    def test_silent_callers(self):
        """Whoever has no key holds no place: the others get their answer at once, however many of them there are."""
        idle = [socket.create_connection(("127.0.0.1", self.port)) for _ in range(api.NEW + 20)]
        time.sleep(.2)
        self.assertLessEqual(len(self.server.new), api.NEW)
        idle[-1].sendall(b"GET /v1/clients HTTP/1.1\r\nAuthorization: Bearer wrong\r\nContent-Length: 900\r\n\r\n")
        began = time.monotonic()
        self.ok("GET", "/v1/clients")
        self.assertLess(time.monotonic() - began, 1)
        [c.close() for c in idle]
        # those with a key wait for a place, and are told when there is none
        with unittest.mock.patch.object(api, "SECONDS", .2):
            [self.server.room.acquire() for _ in range(api.AT_ONCE)]
            self.ok("GET", "/v1/health", key=None)
            self.assertEqual(self.refused(503, "busy", "GET", "/v1/clients")[1]["Retry-After"], "2")
            self.server.room.release(api.AT_ONCE)
        self.ok("GET", "/v1/clients")

    def test_random_requests(self):
        """Whatever comes, the answer is JSON with a right status, never a mistake of the server."""
        rnd, words = random.Random(5), ["nora", "omar", "me", "applications", "clients", "settings", "schedule", "a", "", "..", "%00",
                                        "status", "date", "2026-12-22", "applied", "'", "\u00e9", "x" * 300, "requests", "answers",
                                        "workflow"]

        def value(deep=0):
            kind = rnd.randrange(9 if deep < 4 else 6)
            if kind < 6:
                return [None, True, rnd.choice([0, -1, 7, 1e300, 2 ** 70, 1.5]), rnd.choice(words), "",
                        "https://example.com/" + rnd.choice(words)][kind]
            if kind == 6:
                return [value(deep + 1) for _ in range(rnd.randrange(3))]
            names = [*words, "company", "role", "app", "kind", "data", "client", "path", "id", "items", "q", "clients/nora/applications/x",
                     "activity", "at"]
            return {**{rnd.choice(names): value(deep + 1) for _ in range(rnd.randrange(5))},
                    **({"app": "ApplyJet", "kind": rnd.choice(["everything", "client", "lists"])} if rnd.random() < .3 else {})}
        seen = set()
        for i in range(1200):
            method, path, name, right, _ = rnd.choice(api.ROUTES)
            if name in ("openapi", "delete_client"):
                continue
            path = re.sub(r"{\w+}", lambda m: quote(rnd.choice(["nora", "nora", rnd.choice(words)] if m[0] == "{client}" else words)), path)
            asked = [*words, "limit", "cursor", "sort", "since", "client", "updated_since", "date>="]
            asked = {rnd.choice(asked): rnd.choice([*words, "1", "-1"]) for _ in range(rnd.randrange(4))}
            path += rnd.choice(["", "", "?" + urlencode(asked), "?&=%zz>=!"])
            status, got, _ = self.call(method, path, value() if method not in ("GET", "DELETE") else None,
                                       key=rnd.choice([self.all, self.nora]),
                                       **({"If_Match": rnd.choice(['"1"', "x"])} if rnd.random() < .1 else {}))
            seen.add(status)
            self.assertIn(status, (200, 201, 204, 400, 403, 404, 405, 409, 412),
                          (method, path, got, [x for x in self.log if x.startswith("error")]))
        self.assertLessEqual({200, 201, 400, 403, 404}, seen)
        self.assertEqual([x for x in self.log if x.startswith("error")], [])
        self.assertEqual(self.s._rows("PRAGMA foreign_key_check"), [])

    def test_a_mistake_of_ours(self):
        with unittest.mock.patch.object(db.Store, "page", side_effect=RuntimeError("Nora Byrne is secret")):
            e, _ = self.refused(500, "error", "GET", "/v1/clients/nora/applications")
        number = re.search("number ([0-9a-f]{8})", e["message"])[1]
        self.assertNotIn("Nora", e["message"])
        self.assertRegex("\n".join(self.log), f"error {number}: RuntimeError in mock.py line")
        with unittest.mock.patch.object(db.Store, "batch", side_effect=db.DbError("busy", "Another program is writing in the database.")):
            self.assertEqual(self.refused(503, "busy", "PUT", "/v1/clients/nora/applications/a", JOB)[1]["Retry-After"], "2")

    def test_the_log(self):
        self.ok("POST", "/v1/clients/nora/applications", {**JOB, "id": "secret-id", "notes": "secret note"}, status=201)
        self.ok("GET", "/v1/clients/nora/applications?company=Acme%20Ltd&contact_email=mei@example.com", key=self.nora)
        self.call("GET", "/v1/clients/nora/applications/secret-id", key="aj_wrong")
        self.call("GET", "/nora/secret")
        self.raw(b"nora secret\r\n\r\n")
        text = "\n".join(self.log)
        self.assertEqual(len(self.log), 5, text)
        self.assertRegex(self.log[0], r"^POST /v1/clients/\{client\}/applications 201 \d+ ms k[0-9a-f]{8}$")
        self.assertRegex(self.log[3], r"^GET \(no such address\) 404 \d+ ms -$")
        self.assertNotRegex(text, "(?i)nora|secret|acme|mei@|aj_|her site")


class Browser(Case):
    """Web pages from other addresses."""

    def test_off(self):
        _, _, h = self.call("GET", "/v1/clients", Origin="https://example.com")
        self.assertEqual([k for k in h if k.lower().startswith("access-control")], [])
        self.assertEqual(self.call("OPTIONS", "/v1/clients", key=None, Origin="https://example.com",
                                   Access_Control_Request_Method="GET")[0], 405)

    def test_on(self):
        self.server.origins = {"https://example.com"}
        status, _, h = self.call("OPTIONS", "/v1/clients/nora/applications/a", key=None, Origin="https://example.com",
                                 Access_Control_Request_Method="PATCH")
        self.assertEqual((status, h["Access-Control-Allow-Origin"], h["Access-Control-Allow-Methods"], h["Vary"]),
                         (204, "https://example.com", "GET, PUT, PATCH, DELETE", "Origin"))
        self.assertIn("Authorization", h["Access-Control-Allow-Headers"])
        for key, status in ((self.all, 200), (None, 401)):                                       # a refusal can be read by the page too
            got, _, h = self.call("GET", "/v1/clients", key=key, Origin="https://example.com")
            self.assertEqual((got, h["Access-Control-Allow-Origin"], "ETag" in h["Access-Control-Expose-Headers"],
                              h["Access-Control-Allow-Credentials"]), (status, "https://example.com", True, None))
        for origin in ("https://example.com.evil.example", "http://example.com", "null", "https://example.org"):
            _, _, h = self.call("GET", "/v1/clients", Origin=origin)
            self.assertEqual((h["Access-Control-Allow-Origin"], h["Vary"]), (None, "Origin"), origin)


class Description(Case):
    """db/openapi.json"""

    def test_it_is_up_to_date(self):
        with open(os.path.join(ROOT, "db", "openapi.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), json.loads(json.dumps(api.openapi(db.load_schema()))),
                             "Make it again: python tools/api.py openapi --out db/openapi.json")

    def test_it_is_whole(self):
        d = self.ok("GET", "/openapi.json", key=None)
        text = json.dumps(d)
        for name in set(re.findall(r'"\$ref": "#/([^"]+)"', text)):
            at = d
            for part in name.split("/"):
                at = at[part]
        ops = [(path, method, op) for path, ms in d["paths"].items() for method, op in ms.items()]
        self.assertEqual(len({op["operationId"] for _, _, op in ops}), len(ops))
        cols = len(self.s.cols) - 1
        self.assertEqual(len(ops), sum(cols if "{collection}" in r[1] else 1 for r in api.ROUTES))
        for path, method, op in ops:
            params = [d["components"]["parameters"][p["$ref"].rpartition("/")[2]] for p in op.get("parameters", [])]
            self.assertEqual({p["name"] for p in params if p["in"] == "path"}, set(re.findall(r"{(\w+)}", path)), path)
            self.assertEqual("requestBody" in op, method in ("post", "put", "patch"), (path, method))
            self.assertTrue(op["summary"] and op["responses"])
        self.assertTrue(all(hasattr(api.Call, "on_" + r[2]) for r in api.ROUTES))

    def fits(self, v, sch, d, at=""):
        """The few words of JSON Schema that the description uses."""
        if "$ref" in sch:
            for part in sch["$ref"][2:].split("/"):
                d2 = d if part == "components" else d2
                d2 = d2[part]
            return self.fits(v, d2, d, at)
        kinds = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict, "null": type(None)}
        types = sch.get("type", list(kinds))
        self.assertTrue(any(isinstance(v, kinds[t]) for t in (types if isinstance(types, list) else [types])), (at, v, types))
        self.assertIn(v, sch.get("enum", [v]), at)
        if isinstance(v, dict):
            self.assertLessEqual(set(sch.get("required", [])), set(v), at)
            for k, x in v.items():
                self.fits(x, sch.get("properties", {}).get(k, {}), d, f"{at}.{k}")
        for x in v if isinstance(v, list) else ():
            self.fits(x, sch.get("items", {}), d, at + "[]")

    def test_the_answers_fit_it(self):
        d = api.openapi(self.s.schema)
        self.s.put("nora", "applications", {"id": "a", **JOB, "activity": [{"at": "2026-12-01"}], "fit": 50})
        send = {"add_client": {"name": "Mei Lin"}, "change_client": {"city": "Cork"}, "add": {"company": "B", "role": "x"}, "save": JOB,
                "change": {"fit": 51}, "load": {"contacts": {"c": {"name": "x"}}},
                "claim": {"client": "nora", "step": "s", "worker": "w"}}
        for method, path, name, right, _ in sorted(api.ROUTES, key=lambda r: r[0] == "DELETE"):
            at = fill(path, "omar" if name == "delete_client" else "nora", id="a")
            at += "?client=nora&step=s&worker=w" if name == "release" else ""
            status, value, _ = self.call(method, at, send.get(name))
            answers = d["paths"][path.replace("{collection}", "applications")][method.lower()]["responses"]
            self.assertIn(str(status), answers, (method, at, value))
            r = answers[str(status)]
            if "content" in r:
                self.fits(value, r["content"]["application/json"]["schema"], d, at)
            else:
                self.assertIsNone(value)
        self.fits(self.refused(404, "not_found", "GET", "/v1/clients/nobody")[0],
                  d["components"]["schemas"]["error"]["properties"]["error"], d)


class Program(Case):
    """The command line, and the examples of docs/database.md."""

    def main(self, *args, ok=True):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(api.main(list(args)), 0 if ok else 1, out.getvalue())
        return out.getvalue()

    def test_keys(self):
        to = ("--db", self.path)
        k = json.loads(self.main("key", "add", "--name", "my site", "--client", "nora", *to, "--json"))
        self.assertEqual((k["name"], k["client"], k["rights"]), ("my site", "nora", "read"))
        self.assertEqual([c["id"] for c in self.ok("GET", "/v1/clients", key=k["key"])["items"]], ["nora"])
        text = self.main("key", "add", "--name", "other", "--rights", "write", *to)
        self.assertRegex(text, r"for all clients: reads and writes\. It is shown only now:\naj_")
        with unittest.mock.patch.dict(os.environ, {"APPLYJET_CLIENT": "nora"}):
            self.assertRegex(self.main("key", "add", "--name", "worker", *to), "for nora: reads")
        self.assertRegex(self.main("key", "list", *to), r"my site +nora +read +20\d\d-\d\d-\d\d +20\d\d-\d\d-\d\d\n")
        self.assertRegex(self.main("key", "revoke", k["id"], *to), "does not work any more")
        self.refused(401, "unauthorized", "GET", "/v1/clients", key=k["key"])
        self.assertRegex(self.main("key", "revoke", k["id"], *to, ok=False), "no working key")
        self.assertRegex(self.main("key", "add", "--name", "x", "--client", "nobody", *to, ok=False), "no client 'nobody'")
        self.assertEqual(json.loads(self.main("key", "add", "--json", *to, ok=False))["error"]["code"], "invalid")
        self.assertRegex(self.main("serve", "--port", str(self.port), *to, ok=False), "can't be used")
        self.assertEqual(json.loads(self.main("openapi"))["openapi"], "3.1.0")

    def test_the_program(self):
        """The real program in its own process, on the same file as this one."""
        p = subprocess.Popen([sys.executable, os.path.join(ROOT, "tools", "api.py"), "serve", "--port", "0", "--db", self.path, "--json"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.dir)
        try:
            self.port = int(json.loads(p.stdout.readline())["url"].rpartition(":")[2])
            a = self.ok("POST", "/v1/clients/nora/applications", JOB, status=201)
            self.assertEqual(self.s.get("nora", "applications", a["id"]), a)
            self.s.put("nora", "applications", {"id": a["id"], "fit": 70})
            self.assertEqual(self.ok("GET", f"/v1/clients/nora/applications/{a['id']}")["fit"], 70)
        finally:
            p.terminate()
            err = p.communicate(timeout=10)[1].decode()
            self.port = self.server.server_port
        self.assertRegex(err, r"20\d\d-\d\d-\d\dT[\d:.]+Z POST /v1/clients/{client}/applications 201 \d+ ms k")

    def test_the_examples(self):
        """Every example of docs/database.md runs as it stands there."""
        with open(os.path.join(ROOT, "docs", "database.md"), encoding="utf-8") as f:
            blocks = re.findall(r"^```(\w+)\n(.*?)^```", f.read(), re.S | re.M)
        env = {**os.environ, "APPLYJET_URL": f"http://127.0.0.1:{self.port}", "APPLYJET_KEY": self.all, "APPLYJET_DB": self.path,
               "PYTHONPATH": os.path.join(ROOT, "tools"), "PYTHONIOENCODING": "utf-8"}
        self.s.put("nora", "applications", {"id": "bmce-ae", "company": "Bmce", "role": "AE", "status": "applied", "date": "2026-12-22"})
        self.s.put("nora", "applications", {"id": "cmce-csm", "company": "Cmce", "role": "CSM", "status": "tailored"})
        os.makedirs(os.path.join(self.dir, "tools"))              # they run in a copy, because some of them write files
        for name in ("tools/db.py", "tools/db_sync.py", "tools/api.py"):
            shutil.copy(os.path.join(ROOT, name), os.path.join(self.dir, name))
        shutil.copytree(os.path.join(ROOT, "db"), os.path.join(self.dir, "db"))
        ran, programs = [], {"python": sys.executable, "js": shutil.which("node"), "bash": shutil.which("bash")}
        if "system32" in (programs["bash"] or "").lower():        # that is another Linux computer inside Windows
            programs["bash"] = None
        for kind, code in blocks:
            if not programs.get(kind):
                continue
            file = os.path.join(self.dir, f"example{len(ran)}.{'mjs' if kind == 'js' else kind}")
            with open(file, "w", encoding="utf-8", newline="\n") as f:
                # an export for the main folder lands in data/private
                f.write(("set -e\n" if kind == "bash" else "") + code.replace('open("nora.json"', 'open("data/private/nora.json"'))
            r = subprocess.run([programs[kind], os.path.basename(file)], cwd=self.dir, env=env, capture_output=True, text=True,
                               encoding="utf-8", timeout=60)
            self.assertEqual(r.returncode, 0, f"{kind}:\n{code}\n{r.stdout}\n{r.stderr}")
            self.assertNotIn('"error"', r.stdout, code)
            ran.append((kind, r.stdout))
            print(kind, r.stdout[:1500]) if os.environ.get("SHOW") else None
        kinds, out = {k for k, _ in ran}, "\n".join(text for _, text in ran)
        self.assertEqual(kinds, {k for k, program in programs.items() if program})
        if len(kinds) == 3:
            for want in ("Acme applied version 2\n", "acme-sdr Acme applied\n", "0 created, 0 updated, 4 the same.", "cmce-csm\n",
                         "nora acme-sdr shortlisted -> applied\n"):
                self.assertIn(want, out)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *sys.argv[1:]])

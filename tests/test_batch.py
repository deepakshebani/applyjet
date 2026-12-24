"""Tests of the work for many clients at the same time (tools/batch.py): who is due, who gets whom, five real programs side by
side, a crash in the middle, one tool for everybody.

  python tests/test_batch.py                   all of them (about 30 seconds)
  python tests/test_batch.py Workers           one class

Standard library only. The only website is a small server on this computer. The made-up people are from tests/test_clients.py: every
test has its own in a temporary folder, on Wednesday 23 December 2026 at 10:00 in Ireland (claims run on the real clock).
"""
import http.server
import json
import os
import subprocess
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_clients import MEI, NORA, NORA_2, OMAR, ROOT, WRONG_IDS, ZOFIA, World, changed, read, tree, write  # noqa: E402

import batch  # noqa: E402
import clients  # noqa: E402
import guard  # noqa: E402
import ws  # noqa: E402

FIVE = {"nora": NORA, "omar": OMAR, "mei": MEI, "nora-2": NORA_2, "zofia": ZOFIA}
TODAY = "2026-12-23"
OPEN_JOB = "oakline-marketing-coordinator"  # of the demo client: found, nothing done yet
READY_JOB = "fernway-digital-marketing-executive"  # everything done, a person must press Submit


def sent(n, day=TODAY):
    return {f"sent-{i}": {"company": f"Firm {i}", "role": "Marketing Executive", "status": "applied", "date": day, "updated": day} for i in range(n)}


class Many(World):
    def setUp(self):
        super().setUp()
        p = os.environ["APPLYJET_SCHEDULE"]  # no work for the owner here, unless a test says so
        ws.save_json(p, {**ws.read_json(p), "enabled": False})

    def someone(self, cid, **change):
        """One more made-up client, called after the id, with an open job that nobody else has."""
        n, name = len(ws.ids()), cid.replace("-", " ").title()
        self.person(cid, (f"{name} Example", f"{cid}@example.com", f"+353 20 93{n} 0{n:03}", f"{n + 1} Sample Road, Dublin"), **change)
        self.change(cid, OPEN_JOB, company=f"{name} Travel", link=f"https://jobs.example.com/{cid}")

    def plan(self):
        with clients.database(make=False) as s:
            return {x["client"]: x for x in batch.plan(s)}

    def runs(self, cid):
        with clients.database() as s:
            return [(r["status"], r["trigger"], r.get("summary")) for r in s.list(cid, "agent_runs", None, "started")]


class Plan(Many):
    def test_who_is_due(self):
        """One client for each reason."""
        due, answers = r"", r"^answers$"  # answers: the service is over, but what employers write is still noted
        cases = {
            "normal": ({}, due), "ends-today": ({"end": TODAY}, due), "ends-tomorrow": ({"end": "2026-12-24"}, due), "ended-yesterday": ({"end": "2026-12-22"}, answers),
            "ended-by-hand": ({"status": "ended", "end": "2026-12-20"}, answers), "ended-long-ago": ({"end": "2026-09-22"}, "service ended on 2026-09-22"),
            "starts-today": ({"start": TODAY}, due), "starts-later": ({"start": "2027-01-04"}, "service starts on 2027-01-04"),
            "on-pause": ({"status": "paused"}, "paused"), "no-consent": ({"consent_on": None}, "has not agreed"),
            "auto-without-consent": ({"schedule": {"mode": "auto_submit"}}, r"not ready \(schedule\)"),
            "auto": ({"schedule": {"mode": "auto_submit"}, "consent_submit_on": "2026-12-01"}, due),
            "target-reached": ({"apps": sent(3)}, "today's target is reached"), "week-reached": ({"schedule": {"weekly_target": 4}, "apps": sent(4, "2026-12-22")}, "this week's target is reached"),
            "over-the-cap": ({"schedule": {"daily_target": 40, "weekly_target": 200}, "apps": sent(12)}, "today's target is reached"),
            "weekend-only": ({"schedule": {"days": ["sat", "sun"]}}, "."), "evening-only": ({"schedule": {"slots": [{"start": "18:00", "end": "21:00"}]}}, "."),
            "on-holiday": ({"schedule": {"pause_until": "2026-12-28"}}, "."), "switched-off": ({"schedule": {"enabled": False}}, "not ready|off")}
        for cid, (change, _) in cases.items():
            self.someone(cid, **change)
        cases |= {"no-schedule": ({}, r"not ready \(schedule\)"), "broken-list": ({}, "cannot be read"), "broken-record": ({}, "cannot be read"), "wrong-list": ({}, "cannot be read")}
        for cid in ("no-schedule", "broken-list", "broken-record", "wrong-list"):
            self.someone(cid)
        os.remove(ws.path(clients.SCHEDULE, cid="no-schedule"))
        write(ws.path(clients.APPS, cid="broken-list"), "{oops")
        write(ws.path("client.json", cid="broken-record"), "{oops")
        write(ws.path(clients.APPS, cid="wrong-list"), '{"a": 1, "b": [2]}')
        rows = self.plan()
        self.assertEqual(set(rows), {"me", *cases})
        for cid, (_, why) in cases.items():
            x = rows[cid]
            if cid.endswith("reached") or cid == "over-the-cap":  # nothing more to send, but there are answers to look for
                x["for"].pop("track", None)
                x["why"] = x["why"] or x["enough"]
            with self.subTest(cid=cid):
                if why in (due, answers):
                    self.assertEqual((x["why"], "tailor" in x["for"], "track" in x["for"]), ("", why == due, True), x)
                else:
                    self.assertEqual(x["for"], {})
                    self.assertRegex(x["why"], why)
        code, text = self.said(batch, "plan", "--workers", "2")
        self.assertEqual(code, 0)
        self.assertIn("Start 2 workers", text)
        self.assertIn("Not now: on-pause: paused", text)

    def test_how_many_more(self):
        """What a client needs today: the target, less what is sent and what waits for a person, never over the cap."""
        ready = {f"r{i}": {"company": f"Ready {i}", "role": "X", "status": "tailored", "handoff": batch.READY + ": all done", "updated": TODAY} for i in range(7)}
        old = {k: {**x, "updated": "2026-12-21"} for k, x in ready.items()}
        some = lambda d, n: dict(list(d.items())[:n])  # noqa: E731
        cases = {"fresh": ({}, 3), "one-sent": ({"apps": sent(1)}, 2), "one-ready": ({"apps": some(ready, 1)}, 2), "one-of-each": ({"apps": {**sent(1), **some(ready, 1)}}, 1),
                 "three-from-before": ({"apps": some(old, 3)}, 3), "five-from-before": ({"apps": some(old, 5)}, 1), "six-from-before": ({"apps": some(old, 6)}, 0),
                 "one-left-this-week": ({"schedule": {"weekly_target": 5}, "apps": sent(4, "2026-12-21")}, 1),
                 "one-under-the-cap": ({"schedule": {"daily_target": 40, "weekly_target": 200}, "apps": sent(11)}, 1)}
        for cid, (change, _) in cases.items():
            self.someone(cid, **{**change, "apps": {READY_JOB: None, **change.get("apps", {})}})
        rows = self.plan()
        self.assertEqual({cid: rows[cid]["need"] for cid in cases}, {cid: n for cid, (_, n) in cases.items()})
        self.assertIn("6 jobs ready, a person must press Submit", rows["six-from-before"]["enough"])

    def test_nobody_is_left_out(self):
        """The smallest share of the target comes first, then who has waited longest: with one worker, all five get their turn."""
        for i in range(5):
            self.someone(f"client-{i}", apps=sent(i % 3))
        first = [x for x in self.plan().values() if x["for"]]
        self.assertEqual([x["share"] for x in first], sorted(x["share"] for x in first))
        self.assertEqual([x["client"] for x in first], ["client-0", "client-3", "client-1", "client-4", "client-2"])
        turns = []
        for _ in range(9):
            code, d = self.call(batch, "claim", "--worker", "w1")
            self.assertEqual(code, 0, d)
            turns.append(d["client"])
            self.assertEqual(self.call(batch, "done", "--worker", "w1", "--found", "1")[0], 0)
        self.assertEqual([t[-1] for t in turns], list("031403142"))

    def test_too_many_at_one_job(self):
        for cid, who in FIVE.items():
            self.person(cid, who)  # the same open job for all of them
        rows = self.plan()
        self.assertEqual([c for c, x in rows.items() if "tailor" in x["for"]], ["mei", "nora"])
        self.assertEqual({c: [j["id"] for j in x["left_out"]] for c, x in rows.items() if x["left_out"]}, {c: [OPEN_JOB] for c in ("nora-2", "omar", "zofia")})
        self.assertIn("WARNING: Oakline Travel, Marketing Coordinator: only 2 of our clients at one job at the same time. Leave it out for: nora-2, omar, zofia", self.said(batch, "plan")[1])
        self.assertIn(f"Leave out {OPEN_JOB}", self.said(batch, "claim", "--worker", "w1", "--client", "omar")[1])


class Claims(Many):
    def test_one_worker_one_client(self):
        self.person("nora", NORA)
        self.person("omar", OMAR)
        code, d = self.call(batch, "claim", "--worker", "w1")
        self.assertEqual((code, d["client"], d["worker"], d["folder"]), (0, "nora", "w1", ws.root("nora")))
        self.assertEqual(ws.read_json(ws.path("client.json", cid="nora"))["run"]["by"], "w1")
        self.assertEqual(self.call(batch, "claim", "--worker", "w1")[1]["client"], "nora")  # asked again, after a restart
        self.assertEqual(len(self.runs("nora")), 1)
        self.assertIn("w1 works for nora until", self.call(batch, "claim", "--worker", "w2", "--client", "nora")[1]["error"])
        self.assertIn("w1 has nora already", self.call(batch, "claim", "--worker", "w1", "--client", "omar")[1]["error"])
        self.assertEqual(self.call(batch, "claim", "--worker", "w2")[1]["client"], "omar")
        self.assertIn("Nobody is due now", self.call(batch, "claim", "--worker", "w3")[1]["error"])
        self.assertEqual([(x["worker"], x["client"]) for x in self.call(batch, "status")[1]["at_work"]], [("w1", "nora"), ("w2", "omar")])
        self.assertIn("w1 works for nora", self.call(batch, "sync", "--client", "nora")[1]["error"])
        self.assertIn("is working for nora", self.call(clients, "delete", "nora", "--yes")[1]["error"])
        for words in (("renew", "--worker", "w3"), ("done", "--worker", "w1", "--client", "omar"), ("release", "--worker", "nobody")):
            self.assertIn("does not work for", self.call(batch, *words)[1]["error"])

        self.assertEqual(self.call(batch, "release", "--worker", "w2")[0], 0)  # given back: as if there was no run
        self.assertEqual((self.runs("omar"), "run" in ws.record("omar")), ([], False))
        code, d = self.call(batch, "fail", "--worker", "w1", "--reason", "The website of the employer was down")
        self.assertEqual((code, self.runs("nora")), (0, [("failed", "w1", "The website of the employer was down")]))
        self.assertIn("rests for an hour", self.plan()["nora"]["why"])
        self.assertIn("is not due: rests for an hour", self.call(batch, "claim", "--worker", "w1", "--client", "nora")[1]["error"])
        self.assertEqual(self.call(batch, "claim", "--worker", "w1", "--client", "nora", "--ignore-schedule")[0], 0)  # a person wants it now

    def test_who_cannot_be_claimed(self):
        self.person("nora", NORA, status="paused")
        self.person("omar", OMAR, schedule={"slots": [{"start": "18:00", "end": "21:00"}]})
        self.person("mei", MEI, apps=sent(12))
        for cid in (x for x in WRONG_IDS if x and not x.startswith("-")):
            with self.subTest(cid=cid[:40]):
                code, d = self.call(batch, "claim", "--worker", "w1", "--client", cid)
                self.assertEqual((code, "client id" in d["error"]), (1, True), d)
        for words, why in ((("nobody",), "no client 'nobody'"), (("nora", "--ignore-schedule"), "nora is not due: paused"), (("omar",), "omar is not due"),
                           (("mei", "--step", "tailor"), "mei is not due for tailor")):
            self.assertIn(why, self.call(batch, "claim", "--worker", "w1", "--client", *words)[1]["error"])
        self.assertIn("needs --client", self.call(batch, "claim", "--worker", "w1", "--ignore-schedule")[1]["error"])
        code, text = self.said(batch, "claim", "--worker", "w1", "--client", "omar", "--ignore-schedule")
        self.assertEqual((code, "At most 3 applications" in text), (0, True), text)
        code, text = self.said(batch, "claim", "--worker", "w2", "--client", "mei", "--ignore-schedule")
        self.assertEqual((code, "At most 0 applications" in text), (0, True), text)  # also a person cannot go over the daily cap

    def test_places(self):
        for i in range(6):
            self.someone(f"client-{i}")
        self.assertEqual([self.call(batch, "claim", "--worker", f"w{i}")[0] for i in range(5)], [0, 0, 0, 0, 1])
        self.assertIn("All 4 places are taken", self.call(batch, "claim", "--worker", "w5")[1]["error"])
        self.assertEqual(self.call(batch, "plan")[1]["places"], 0)
        self.call(batch, "release", "--worker", "w2")
        self.assertEqual(self.call(batch, "claim", "--worker", "w5")[0], 0)

    def test_a_worker_that_stops(self):
        """Its client is free when the time is over, the next worker goes on, and the first one is told so when it comes back."""
        self.person("nora", NORA)
        with clients.database() as s:
            batch.claim(s, "w1", "nora", seconds=1)
            self.change("nora", "found-by-w1", company="Hillgate", role="Marketing Executive", status="shortlisted")
            time.sleep(1.3)
            self.assertIsNone(clients.at_work(s.client("nora"), s))
            self.assertEqual(self.call(batch, "status")[1]["late"][0]["worker"], "w1")
            batch.held(s, "w1", seconds=1)  # nobody has taken her yet, so w1 may still go on
            time.sleep(1.3)
            self.assertEqual(batch.claim(s, "w2", "nora")["client"], "nora")
            self.assertEqual(s.get("nora", "applications", "found-by-w1")["company"], "Hillgate")  # what w1 found is not lost
            with self.refused("has another worker now|does not work for"):
                batch.held(s, "w1", "nora")
        self.assertEqual(self.runs("nora"), [("failed", "w1", "The worker stopped without a word."), ("running", "w2", None)])

    def test_told_to_stop(self):
        """Paused, ended or without agreement in the middle of the work: renew says so, and what is finished can still be written down."""
        self.person("nora", NORA)
        self.assertEqual(self.call(batch, "claim", "--worker", "w1")[0], 0)
        self.assertEqual(self.call(batch, "renew", "--worker", "w1")[0], 0)
        for words, why in ((("pause", "nora"), "paused"), (("resume", "nora"), ""), (("set", "nora", "schedule.pause_until=2026-12-28"), "paused until 2026-12-28"),
                           (("end", "nora"), "the service is over")):
            self.assertEqual(self.call(clients, *words)[0], 0)
            code, d = self.call(batch, "renew", "--worker", "w1")
            self.assertEqual((code, why in d.get("stop", "")), (int(bool(why)), True), d)
        self.assertEqual(self.call(batch, "done", "--worker", "w1")[0], 0)

    def test_the_name_of_the_worker_goes_along(self):
        """apply_form.py sends only for the worker who has the client, so the claim and every child process say who that is."""
        self.person("nora", NORA, schedule={"mode": "auto_submit"}, consent_submit_on="2026-12-01")
        self.assertIn("apply <id> --submit --worker w1 --client nora", self.said(batch, "claim", "--worker", "w1", "--client", "nora")[1])
        self.assertEqual(self.call(batch, "release", "--worker", "w1")[0], 0)
        with unittest.mock.patch.object(batch, "_process", return_value=(0, ["NEXT: nothing"])) as started:
            self.assertEqual(self.call(batch, "run", "--step", "next")[0], 0)
        env = started.call_args[0][1]
        self.assertEqual((env["APPLYJET_CLIENT"], env["APPLYJET_WORKER"]), ("nora", f"run-{os.getpid()}-nora"))

    def test_what_is_written_at_the_end(self):
        self.person("nora", NORA)
        self.call(batch, "claim", "--worker", "w1")
        self.change("nora", OPEN_JOB, status="applied", date=TODAY, applied_at=TODAY + "T10:05:00+00:00", updated=TODAY)
        with clients.database() as s:
            self.assertEqual(s.get("nora", "applications", OPEN_JOB)["status"], "shortlisted")
        code, d = self.call(batch, "done", "--worker", "w1", "--found", "4", "--built", "1", "--applied", "2")
        self.assertEqual((code, d["status"], d["stats"]["today"]), (0, "warn", 1))  # two were sent, but only one is in the list
        self.assertIn("2 applied, but only 1 in the list", d["summary"])
        with clients.database() as s:
            self.assertEqual(s.get("nora", "applications", OPEN_JOB)["status"], "applied")
            r = s.client("nora")
            self.assertEqual((r.get("run"), r["stats"]["today"], r["stats"]["week"], s.leases()), (None, 1, 1, []))
        out = os.path.join(self.dir, "writes.json")
        code, d = self.call(batch, "report", "--out", out)
        self.assertEqual([w["path"] for w in ws.read_json(out)], ["clients/nora"])
        self.assertEqual(ws.read_json(out)[0]["data"]["stats"]["today"], 1)
        self.assertRegex(self.said(batch, "report")[1], r"Nora Byrne \(nora\): 1/3 today, 1 this week, 1 interview, 1 job for a person\. Last run \d\d:\d\d: found 4, built 1, applied 2")


WORKER = r"""
import os, sys, time
root, begin, worker, crash = sys.argv[1:]
seconds = 3 if crash else 600
sys.path.insert(0, os.path.join(root, "tools"))
import batch, clients, ws
ws.limit = {"parallel": 5, "daily_cap": 12, "same_job": 20}.get
print("ready", flush=True)
while not os.path.exists(begin):
    time.sleep(.01)
with clients.database() as s:
    cid = batch.claim(s, worker, seconds=seconds)["client"]
print(cid, flush=True)
ws.use(cid)
sys.modules.pop("tracker", None)  # a tool of the job loop is a program of its own: it reads its paths when it begins
import tracker
for n in range(6):
    apps = tracker.load()
    apps[f"{cid}-{n}"] = {"company": f"Firm {n}", "role": f"Job for {cid}", "status": "shortlisted", "fit": 80, "updated": "2026-12-23"}
    tracker.save(apps)
    with open(ws.path("jobs", f"jd_{n}.txt"), "w", encoding="utf-8") as f:
        f.write(f"For {cid}")
    if crash and n == 2:
        os._exit(9)
    with clients.database() as s, s.batch():
        batch.held(s, worker, cid, seconds)
with clients.database() as s:
    batch.finish(s, worker, cid, "done", "found 6, built 0, applied 0")
"""
RACER = r"""
import os, sys, time
root, folder, worker = sys.argv[1:]
sys.path.insert(0, os.path.join(root, "tools"))
import batch, clients, ws
for turn in range(4):
    print("ready", flush=True)
    while not os.path.exists(os.path.join(folder, f"turn-{turn}")):
        time.sleep(.002)
    with clients.database() as s:
        try:
            print("got", batch.claim(s, worker, "nora", seconds=600)["client"], flush=True)
        except ws.WsError as e:
            print("refused:", e, flush=True)
"""


class Workers(Many):
    """Real programs at the same time."""

    def begin(self, script, *words):
        return self.tool("-c", script, ROOT, *words, wait=False)

    def test_five_clients_at_the_same_time(self):
        for cid, who in FIVE.items():
            self.person(cid, who)
        owner, demo = tree(self.own), {cid: self.apps(cid) for cid in FIVE}
        start = os.path.join(self.dir, "start")
        running = [self.begin(WORKER, start, f"w{i}", "crash" if i == 3 else "") for i in range(1, 6)]
        for p in running:
            self.assertEqual(p.stdout.readline().strip(), "ready")
        write(start, "")
        ended = [self.end(p) for p in running]
        self.assertEqual([code for code, _ in ended], [0, 0, 9, 0, 0], ended)
        who = [out.split()[0] for _, out in ended]
        self.assertEqual(sorted(who), sorted(FIVE))  # everybody had one worker, nobody had two
        lost = who[2]

        def check(cid, n):
            new = {f"{cid}-{i}" for i in range(n)}
            self.assertEqual(set(self.apps(cid)), {*demo[cid], *new}, cid)
            self.assertTrue(all(self.apps(cid)[k]["role"] == f"Job for {cid}" for k in new))
            self.assertEqual({read(ws.path("jobs", f"jd_{i}.txt", cid=cid)) for i in range(n)}, {f"For {cid}"})
            with clients.database() as s:
                self.assertEqual(set(s.applications_file(cid)), {*demo[cid], *new}, cid)
        for cid in FIVE:
            if cid != lost:
                check(cid, 6)
                self.assertEqual([(status, said) for status, _, said in self.runs(cid)], [("done", "found 6, built 0, applied 0")])
        self.assertEqual(changed(owner, tree(self.own)), [])
        with clients.database() as s:
            self.assertEqual(s.applications_file("me"), {})
            for _ in range(60):
                if not clients.at_work(s.client(lost), s):
                    break
                time.sleep(.1)
            self.assertEqual(batch.claim(s, "w6", lost, any_time=True)["client"], lost)  # the time of the lost worker is over
        self.assertEqual(self.call(batch, "done", "--worker", "w6", "--found", "3")[0], 0)
        check(lost, 3)
        self.assertEqual([x[0] for x in self.runs(lost)], ["failed", "done"])

    def test_a_race_for_one_client(self):
        """Three programs ask for the same client at the same moment, four times: always exactly one gets her."""
        self.person("nora", NORA)
        running = {w: self.begin(RACER, self.dir, w) for w in ("a", "b", "c")}
        for turn in range(4):
            for p in running.values():
                self.assertEqual(p.stdout.readline().strip(), "ready")
            write(os.path.join(self.dir, f"turn-{turn}"), "")
            said = {w: p.stdout.readline().strip() for w, p in running.items()}
            won = [w for w, x in said.items() if x == "got nora"]
            self.assertEqual(len(won), 1, said)
            for w, x in said.items():
                self.assertRegex(x, "got nora" if w in won else f"refused: {won[0]} works for nora|refused: nora is not due|always faster")
            self.assertEqual(self.call(batch, "release", "--worker", won[0])[0], 0)
        self.assertEqual([self.end(p)[0] for p in running.values()], [0, 0, 0])


class Website(http.server.BaseHTTPRequestHandler):
    """/open/x is a job, /closed/x is gone, /stuck/x never answers."""
    over = threading.Event()

    def do_GET(self):
        if self.path.startswith("/stuck"):
            self.over.wait(60)
        page = ("<html><title>Marketing Coordinator</title><h1>Marketing Coordinator</h1><p>" + "We are looking for a marketing coordinator to join our team in Dublin. " * 20
                + "</p><a href='/apply'>Apply for this job</a></html>").encode()
        self.send_response(404 if self.path.startswith("/closed") else 200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, *_):
        pass


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, *_):
        """The program that asked was stopped: nothing to say."""


class Run(Many):
    """One tool for all clients at once."""

    def run_all(self, step, *words):
        code, out = self.tool("tools/batch.py", "run", "--step", step, *words, "--json")
        d = json.loads(out)
        return code, {x["client"]: x for x in d["clients"]}, d

    def test_one_stuck_page_stops_nobody(self):
        Website.over.clear()
        server = Server(("127.0.0.1", 0), Website)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(Website.over.set)
        pages = {"nora": "open", "omar": "closed", "mei": "stuck", "nora-2": "open"}
        for cid, who in FIVE.items():
            self.person(cid, who)
            if cid in pages:
                self.change(cid, OPEN_JOB, link=f"http://127.0.0.1:{server.server_address[1]}/{pages[cid]}/{cid}")
        write(ws.path(clients.APPS, cid="zofia"), "{oops")
        begin = time.monotonic()
        code, rows, d = self.run_all("open-check", "--timeout", "5")
        self.assertLess(time.monotonic() - begin, 25)  # one after the other would be longer: the stuck page alone takes 5 seconds
        self.assertEqual({c: x["result"] for c, x in rows.items()}, {"nora": "1 open", "omar": "1 closed", "mei": "1 stopped after 5 s", "nora-2": "1 open", "zofia": "left out", "me": "left out"}, d)
        self.assertEqual(code, 1)
        self.assertIn("cannot be read", rows["zofia"]["why"])
        self.assertEqual({c: self.apps(c)[OPEN_JOB].get("open_check") for c in pages}, {"nora": "open", "omar": "closed", "mei": None, "nora-2": "open"})
        self.assertIn("/stuck/mei", read(ws.path("reports", "batch_open-check.log", cid="mei")))
        with clients.database() as s:
            self.assertEqual(s.leases(), [])
            self.assertEqual(s.get("omar", "applications", OPEN_JOB)["open_check"], "closed")

    @unittest.skipUnless(os.path.exists(os.path.join(ROOT, "tools", "config.py")), "the tools for papers know clients only since tools/config.py")
    def test_papers_for_three_clients(self):
        """Three resumes built at the same moment: each has the right name and is in the right folder."""
        for cid, who in (("nora", NORA), ("omar", OMAR), ("mei", MEI)):
            self.person(cid, who)
            self.change(cid, READY_JOB, handoff=None, resume=None, ats_score=None)
            for f in os.listdir(ws.path("resumes", cid=cid)):
                os.remove(ws.path("resumes", f, cid=cid))
        owner = tree(self.own)
        code, rows, d = self.run_all("build", "--clients", "nora,omar,mei")
        self.assertEqual((code, {x["result"] for x in rows.values()}), (0, {"1 built"}), d)
        for cid, name in (("nora", "Nora-Byrne"), ("omar", "Omar-Haddad"), ("mei", "Mei-Lin")):
            self.assertEqual(os.listdir(ws.path("resumes", cid=cid)), [f"{name}-FS.docx"])
            paper = ws.path("resumes", f"{name}-FS.docx", cid=cid)
            self.assertEqual(guard.check(paper, cid)["problems"], [])
            self.assertTrue(guard.check(paper, "mei" if cid != "mei" else "nora")["problems"])
        self.assertEqual(changed(owner, tree(self.own)), [])

    def test_no_other_client_after_the_dashes(self):
        self.person("nora", NORA)
        self.person("omar", OMAR)
        for more in (["--client", "omar"], ["--client=omar"], ["--cl", "omar"]):
            code, said = self.said(batch, "run", "--step", "next", "--clients", "nora", "--", *more)
            self.assertEqual(code, 1)
            self.assertIn("can't stand after the two dashes", said)

    def test_sync_for_everybody(self):
        self.person("nora", NORA)
        self.person("omar", OMAR, status="paused")  # also for clients who are paused
        self.assertEqual(self.call(batch, "claim", "--worker", "w1", "--client", "nora")[0], 0)
        code, rows, d = self.run_all("sync")
        self.assertEqual((code, rows["nora"]["why"], rows["omar"]["result"]), (0, "w1 is at work", "ok"), d)
        with clients.database() as s:
            self.assertEqual(len(s.applications_file("omar")), 6)
        self.assertIn("no client 'ghost'", self.tool("tools/batch.py", "run", "--step", "sync", "--clients", "nora,ghost")[1])


if __name__ == "__main__":
    unittest.main()

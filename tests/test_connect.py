"""Tests of tools/connect.py, tools/netcall.py and config/crm_presets.json.

  python tests/test_connect.py             all of them (a few seconds)
  python tests/test_connect.py Trouble     one class

No internet and no real account: a web server on this computer plays HubSpot, Pipedrive and the others, and it is as strict
as their documentation says (headers, fields, types). That is the most these tests can prove. Nobody has tried a real account.
"""
import copy, csv, io, json, os, re, subprocess, sys, time, unittest
from fakes import APPS, C, HANG_UP, ROOT, Case, Request, Service, at, load, netcall  # first: it points every path to a test folder
import connect, run_schedule  # noqa: E402

KEY = "made-up-key-4711-abcdef"
ACME, BRIGHT, CEDAR = "acme-sales-manager", "brightco-account-executive", "cedar-sdr"
PRESETS = os.path.join(ROOT, "config", "crm_presets.json")
ISO = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


# ----------------------------------------------- the services, as strict as their documentation --
def bad(why):
    return 400, {"message": why}


def hubspot(web):
    stages = {"s1": "Appointment scheduled", "s2": "Qualified to buy", "s3": "Presentation scheduled", "s4": "Contract sent", "s9": "Closed lost"}

    def play(r):
        if r.headers.get("authorization") != "Bearer " + KEY:
            return 401, {"status": "error", "message": f"The key {r.headers.get('authorization', '')[7:]} is wrong", "category": "INVALID_AUTHENTICATION"}
        if (r.method, r.path) == ("GET", "/crm/pipelines/2026-09/deals/default/stages"):
            return 200, {"results": [{"id": k, "label": v, "displayOrder": 0} for k, v in stages.items()]}
        p = (r.body or {}).get("properties") or {}
        if set(r.body or {}) != {"properties"} or p.get("dealstage") not in stages or p.get("pipeline") != "default":
            return bad("PIPELINE or stage is not there")
        if (r.method, r.path) == ("POST", "/crm/objects/2026-09/deals"):
            return 201, {"id": f"90{len(web.sent('POST'))}", "properties": p}
        return (200, {"id": r.path.split("/")[-1]}) if r.method == "PATCH" and re.fullmatch(r"/crm/objects/2026-09/deals/90\d", r.path) else (404, {"message": "no"})
    return play


def pipedrive(web):
    names = ["Qualified", "Contact Made", "Demo Scheduled", "Proposal Made", "Negotiations Started"]

    def play(r):
        if r.headers.get("x-api-token") != KEY:
            return 401, {"success": False, "error": "unauthorized access"}
        if (r.method, r.path) == ("GET", "/stages"):
            return 200, {"success": True, "data": [{"id": n, "name": s, "pipeline_id": 3} for n, s in enumerate(names, 11)] if r.query.get("pipeline_id") == "3" else []}
        b = r.body
        if not isinstance(b.get("title"), str) or not isinstance(b.get("stage_id"), int) or b.get("status") not in ("open", "won", "lost"):
            return bad("Validation failed")
        if "expected_close_date" in b and not ISO.match(b["expected_close_date"]):
            return bad("expected_close_date")
        if (r.method, r.path) == ("POST", "/deals"):
            return (201, {"success": True, "data": {"id": 70 + len(web.sent("POST"))}}) if b.get("pipeline_id") == 3 else bad("pipeline_id")
        return (200, {"success": True, "data": {"id": 71}}) if r.method == "PATCH" and re.fullmatch(r"/deals/7\d", r.path) else (404, {"error": "Deal not found"})
    return play


def salesforce(web):
    def play(r):
        if r.path == "/services/oauth2/token":
            good = r.body == {"grant_type": "client_credentials", "client_id": "consumer-key", "client_secret": KEY}
            return (200, {"access_token": "short-token-99", "instance_url": web.url, "token_type": "Bearer"}) if good else (400, {"error": "invalid_client", "error_description": "invalid client credentials"})
        if r.headers.get("authorization") != "Bearer short-token-99":
            return 401, [{"message": "Session expired or invalid", "errorCode": "INVALID_SESSION_ID"}]
        miss = [k for k in ("Name", "StageName", "CloseDate") if not r.body.get(k)]
        if miss or not ISO.match(r.body["CloseDate"]) or len(r.body["Name"]) > 120:
            return 400, [{"message": f"Required fields are missing: {miss}", "errorCode": "REQUIRED_FIELD_MISSING"}]
        if (r.method, r.path) == ("POST", "/services/data/v68.0/sobjects/Opportunity"):
            return 201, {"id": f"006{len(web.log)}", "success": True, "errors": []}
        return (204, None) if r.method == "PATCH" and re.fullmatch(r"/services/data/v68.0/sobjects/Opportunity/006\d+", r.path) else (404, [{"message": "not found"}])
    return play


def zoho(web):
    def play(r):
        if r.path == "/oauth/v2/token":
            want = {"grant_type": "refresh_token", "client_id": "zoho-id", "client_secret": "zoho-secret", "refresh_token": KEY}
            return 200, {"access_token": "1000.abc", "api_domain": web.url, "token_type": "Bearer", "expires_in": 3600} if r.body == want else {"error": "invalid_code"}
        if r.headers.get("authorization") != "Zoho-oauthtoken 1000.abc":
            return 401, {"code": "INVALID_TOKEN", "message": "invalid oauth token", "status": "error"}
        d = r.body["data"][0]
        if not d.get("Deal_Name") or not d.get("Stage") or "Pipeline" in d or not ISO.match(d.get("Closing_Date", "")):
            return 202, {"data": [{"code": "INVALID_DATA", "details": {"api_name": "Stage"}, "message": "invalid data", "status": "error"}]}
        if (r.method, r.path) == ("POST", "/crm/v8/Deals"):
            return 201, {"data": [{"code": "SUCCESS", "details": {"id": f"55{len(web.log)}"}, "message": "record added", "status": "success"}]}
        return (200, {"data": [{"code": "SUCCESS", "details": {"id": "55"}, "status": "success"}]}) if r.method == "PUT" and re.fullmatch(r"/crm/v8/Deals/55\d+", r.path) else (404, {})
    return play


def airtable(web):
    def play(r):
        if r.headers.get("authorization") != "Bearer " + KEY:
            return 401, {"error": {"type": "AUTHENTICATION_REQUIRED", "message": "Authentication required"}}
        if r.body.get("typecast") is not True or "Company" not in r.body.get("fields", {}) or not isinstance(r.body["fields"].get("Fit", 0), int):
            return 422, {"error": {"type": "UNKNOWN_FIELD_NAME", "message": "Unknown field name"}}
        base = "/v0/appAAAAAAAAAAAAA1/tblBBBBBBBBBBBBB2"
        if (r.method, r.path) == ("POST", base):
            return 200, {"id": f"rec{len(web.log)}", "fields": r.body["fields"]}
        return (200, {"id": "rec"}) if r.method == "PATCH" and re.fullmatch(base + r"/rec\d+", r.path) else (404, {"error": "NOT_FOUND"})
    return play


def notion(web):
    db = "0123456789abcdef0123456789abcdef"
    props = {"Job": "title", "Company": "rich_text", "Role": "rich_text", "Stage": "status", "Applied on": "date", "Fit": "number", "Job link": "url",
             "Contact email": "email", "Place": "select", "Done": "checkbox"}

    def fits(name, v):
        t = props.get(name)
        return t and set(v) == {t} and {
            "title": lambda x: x[0]["text"]["content"], "rich_text": lambda x: x[0]["text"]["content"], "status": lambda x: x["name"], "select": lambda x: "," not in x["name"],
            "date": lambda x: ISO.match(x["start"]), "number": lambda x: isinstance(x, (int, float)), "url": lambda x: x, "email": lambda x: x}[t](v[t])

    def play(r):
        if r.headers.get("authorization") != "Bearer " + KEY or r.headers.get("notion-version") != "2026-12-01":
            return 401, {"object": "error", "code": "unauthorized", "message": "API token is invalid."}
        if (r.method, r.path) == ("GET", "/databases/" + db):
            return 200, {"object": "database", "data_sources": [{"id": "ds-1", "name": "Jobs"}]}
        if (r.method, r.path) == ("GET", "/data_sources/ds-1"):
            return 200, {"object": "data_source", "properties": {k: {"id": f"p{n}", "name": k, "type": t} for n, (k, t) in enumerate(props.items())}}
        wrong = [k for k, v in r.body["properties"].items() if not fits(k, v)]
        if wrong:
            return 400, {"object": "error", "code": "validation_error", "message": f"{wrong} is not right"}
        if (r.method, r.path) == ("POST", "/pages"):
            return (200, {"object": "page", "id": f"page-{len(web.log)}"}) if r.body["parent"] == {"type": "data_source_id", "data_source_id": "ds-1"} else bad("parent")
        return (200, {"object": "page"}) if r.method == "PATCH" and re.fullmatch(r"/pages/page-\d+", r.path) and "parent" not in r.body else (404, {"message": "Could not find page"})
    return play


def monday(web):
    types = {"name": ("Name", "name"), "text1": ("Company", "text"), "color2": ("Stage", "status"), "date3": ("Applied on", "date"), "link4": ("Job link", "link"),
             "num5": ("Fit", "numbers"), "mail6": ("Contact email", "email"), "long7": ("Notes", "long_text"), "people8": ("Owner", "people")}

    def play(r):
        if r.headers.get("authorization") != KEY or not r.headers.get("api-version"):
            return 401, {"errors": ["Not Authenticated"]}
        q, v = r.body["query"], r.body["variables"]
        if q.startswith("query"):
            return 200, {"data": {"boards": [{"columns": [{"id": k, "title": t, "type": y} for k, (t, y) in types.items()]}] if v == {"board": [123456]} else []}}
        cols = json.loads(v["values"])
        wrong = [k for k, c in cols.items() if k not in types or not {
            "text": lambda: isinstance(c, str), "status": lambda: set(c) == {"label"}, "date": lambda: ISO.match(c["date"]), "link": lambda: c["url"] and c["text"],
            "numbers": lambda: re.fullmatch(r"\d+(\.\d+)?", c), "email": lambda: c["email"] and c["text"], "long_text": lambda: c["text"]}[types[k][1]]()]
        if wrong or "name" in cols:
            return 200, {"data": {}, "errors": [{"message": f"invalid value for {wrong}", "extensions": {"code": "ColumnValueException"}}]}
        if "create_item" in q:
            return 200, {"data": {"create_item": {"id": f"32{len(web.log)}"}}} if v["board"] == 123456 and v["name"] else {"errors": [{"message": "board"}]}
        return 200, {"data": {"change_multiple_column_values": {"id": v["item"]}}} if re.fullmatch(r"32\d+", v["item"]) else {"errors": [{"message": "item"}]}
    return play


def webhook(web):
    return lambda r: (200, "accepted") if (r.method, r.path) == ("POST", "/hook/abc") and r.body["event"].startswith("application.") and r.body["id"] else (404, None)


LINKS = {"pipedrive": "https://made-up.pipedrive.com/pipeline/3", "airtable": "https://airtable.com/appAAAAAAAAAAAAA1/tblBBBBBBBBBBBBB2/viwC?blocks=hide",
         "notion": "https://www.notion.so/made-up/Jobs-0123456789abcdef0123456789abcdef?v=1", "monday": "https://made-up.monday.com/boards/123456/views/7"}
PLAY = {f.__name__: f for f in (hubspot, pipedrive, salesforce, zoho, airtable, notion, monday, webhook)}


class ConnectCase(Case):
    def app(self, pid, on=True, only=True, **more):
        """Connect one app to the test server, as the person would do it in the dashboard."""
        real = next(p for p in load(PRESETS)["presets"] if p["id"] == pid)
        p = copy.deepcopy(real)
        if p["api"]["base"].startswith("https://"):
            p["api"]["base"] = self.web.url + ("/v0" + p["api"]["base"].split("/v0", 1)[1] if pid == "airtable" else "")
        opts = {"link": LINKS.get(pid), "domain": self.web.url if pid == "salesforce" else None, "accounts": self.web.url if pid == "zoho" else None,
                "url": self.web.url + "/hook/abc" if pid == "webhook" else None, **more.pop("opts", {})}
        known = C.presets()
        C._memo["presets"] = [p, *(x for x in ([] if only else known) if x["id"] != pid)]
        conns = [] if only else C.connections()
        C.write_json(at("config.json"), {"connections": {"list": [*conns, {"id": pid, "preset": pid, "l": p["name"], "on": on, "opts": {k: v for k, v in opts.items() if v}, **more}]}})
        self.web.play = PLAY[pid](self.web)
        self.env(**{p["key_env"] or "NO_KEY_NEEDED": KEY, "SALESFORCE_CLIENT_ID": "consumer-key", "ZOHO_CLIENT_ID": "zoho-id", "ZOHO_CLIENT_SECRET": "zoho-secret"})
        return p

    def go(self, *argv):
        code, out = self.run_tool(connect.main, *argv)
        self.assertNotIn(KEY, out + self.err, "the key was printed")
        return code, out

    def js(self, *argv):
        code, out = self.go(*argv, "--json")
        return code, json.loads(out)

    def state(self):
        return load(at("connect_state.json")) if os.path.exists(at("connect_state.json")) else {}

    def change(self, aid=ACME, **fields):
        d = load(at("applications.json"))
        d[aid].update(fields)
        C.write_json(at("applications.json"), d)


# ------------------------------------------------------------------ every preset --
class Presets(ConnectCase):
    """Look, check, make, nothing new, change one: the same for every app."""

    def through(self, pid):
        with self.subTest(app=pid):
            self.setUp()
            self.app(pid)
            code, r = self.js()
            self.assertEqual((code, r["sent"], r["connections"][0]["count"]["new"]), (0, False, 3))
            self.assertEqual(self.web.log, [], "looking must not call anybody")
            code, out = self.go("--check")
            self.assertEqual(code, 0, out)
            self.assertFalse([x for x in self.web.log if x.method == "POST" and pid not in ("salesforce", "zoho", "monday")], "a check must not make anything")
            self.web.log.clear()
            code, r = self.js("--send")
            c = r["connections"][0]
            self.assertEqual((code, c.get("sent"), c.get("failed")), (0, 3, 0), r)
            ids = {k: e.get("id") for k, e in self.state()[pid].items()}
            self.assertEqual(set(ids), set(APPS))
            if pid != "webhook":
                self.assertEqual(len(set(ids.values())), 3, ids)
            self.web.log.clear()
            code, r = self.js("--send")
            self.assertEqual((code, r["connections"][0]["sent"], r["connections"][0]["count"]["same"]), (0, 0, 3))
            self.web.log.clear()
            self.change(status="interview", notes="Meeting on Monday.")
            code, r = self.js("--send")
            self.assertEqual((code, r["connections"][0]["sent"]), (0, 1), r)
            last = self.web.log[-1]
            if pid not in ("webhook", "monday"):
                self.assertTrue(last.path.endswith("/" + str(ids[ACME])), last.path)
            self.assertNotIn(KEY, json.dumps(self.state()))
            return last

    def test_all(self):
        real = load(PRESETS)["presets"]
        self.assertEqual({p["id"] for p in real}, set(PLAY), "every preset needs a service here")
        last = {pid: self.through(pid) for pid in PLAY}
        self.assertEqual(last["hubspot"].body["properties"]["dealstage"], "s3")
        self.assertIn("Meeting on Monday.", last["hubspot"].body["properties"]["description"])
        self.assertEqual((last["pipedrive"].body["stage_id"], last["pipedrive"].body["title"]), (13, "Acme Ltd - Sales Manager"))
        self.assertEqual((last["salesforce"].method, last["salesforce"].body["StageName"]), ("PATCH", "Needs Analysis"))
        self.assertEqual(last["zoho"].body["data"][0]["Stage"], "Value Proposition")
        self.assertEqual((last["airtable"].body["fields"]["Stage"], last["airtable"].body["fields"]["Fit"]), ("Interview", 80))
        self.assertEqual(last["notion"].body["properties"]["Stage"], {"status": {"name": "Interview"}})
        self.assertEqual(json.loads(last["monday"].body["variables"]["values"])["color2"], {"label": "Interview"})
        self.assertEqual((last["webhook"].body["event"], last["webhook"].body["status"], last["webhook"].body["client"]), ("application.updated", "interview", "me"))

    def test_shape(self):
        """Every place, need and stage in the file is one that the tool and the dashboard know."""
        raw = load(PRESETS)
        known = set("company role title stage stage_id status outcome date follow_up today link location source fit contact_name contact_email notes about id "
                    "remote_id client custom columns columns_json key token value label number".split())
        page = set("company role stage status outcome date follow_up link location source fit contact_name contact_email notes id".split())  # 82_cust_connect.js fill()
        for p in raw["presets"]:
            with self.subTest(app=p["id"]):
                self.assertLessEqual({"id", "name", "kind", "note", "file", "how", "needs", "key_env", "docs", "api"}, set(p))
                names = {n for m in connect.PLACE.finditer(json.dumps(p["api"])) for n in m.group(1).split("|")}
                needs, found = {n["k"] for n in p["needs"]}, set(p["api"].get("find") or {})
                for n in names:
                    a, _, b = n.partition(".")
                    self.assertTrue(n in known or a in ("opt", "env") and b in needs or a == "pick" and b in p["api"]["pick"] or a == "find" and b in found
                                    or a == "token" and b in ("instance_url", "api_domain"), n)
                self.assertLessEqual({m.group(1) for c in p["file"]["columns"] for m in connect.PLACE.finditer(c["v"])}, page)
                self.assertRegex(p["file"]["name"], r"^[a-z-]+$")
                self.assertTrue(not p["docs"] or p["docs"].startswith("https://"))
                self.assertLessEqual(set(p.get("stages") or {}), set(C.CORE))
                self.assertTrue(not p["key_env"] or C.KEY_NAME.match(p["key_env"]))
                if p["kind"] == "crm":
                    self.assertEqual(set(p["stages"]), set(C.CORE), "every main stage needs a name over there")
                self.assertFalse([w for w in re.findall(r"[^\s\"]+", json.dumps(p)) if C._SECRET.match(w)])

    def test_empty_fields_are_left_out(self):
        self.app("hubspot")
        self.js("--send", "--app", BRIGHT)
        p = self.web.log[-1].body["properties"]
        self.assertEqual(set(p), {"dealname", "pipeline", "dealstage"}, "nothing is known about this job, so nothing empty is sent")

    def test_salesforce_needs_a_day(self):
        self.app("salesforce")
        self.js("--send")
        days = {r.body["Name"]: r.body["CloseDate"] for r in self.web.sent() if "Name" in (r.body or {})}
        self.assertEqual(days, {"Acme Ltd - Sales Manager": "2026-12-17", "Bright & Co - Account Executive": "2026-12-20", "Cédar - SDR": "2026-11-02"})
        self.env(APPLYJET_TODAY="2026-12-21")
        self.assertEqual(self.js()[1]["connections"][0]["count"]["same"], 3, "a new day alone is not a change")

    def test_columns_that_are_not_there(self):
        self.app("notion")
        code, out = self.go("--check")
        self.assertEqual(code, 0)
        self.assertIn("Not there, so left out: Follow up, Found on, Contact, Notes", out)
        self.js("--send", "--app", CEDAR)
        self.assertEqual(set(self.web.log[-1].body["properties"]), {"Job", "Company", "Role", "Stage", "Applied on", "Contact email"})


# ------------------------------------------------------------------ what can go wrong --
class Trouble(ConnectCase):
    def test_wrong_key(self):
        self.app("hubspot")
        self.env(HUBSPOT_TOKEN="another-made-up-key-1")
        code, out = self.go("--send")
        self.assertEqual((code, len(self.web.log)), (1, 1), "one try is enough")
        self.assertIn("does not accept the key", out)
        self.assertNotIn("another-made-up-key-1", out)
        self.assertEqual(self.state(), {})

    def test_key_is_cleaned_from_their_answer(self):
        self.app("hubspot")
        self.web.script = [(403, {"message": f"the key {KEY} may not read deals"})]
        self.assertIn("the key [key] may not read deals", self.go("--check")[1])

    def test_no_key(self):
        self.app("hubspot")
        self.env(HUBSPOT_TOKEN=None)
        code, out = self.go("--send")
        self.assertEqual((code, self.web.log), (1, []))
        self.assertIn("HUBSPOT_TOKEN is not set", out)
        self.assertIn("Service Keys", out)
        self.assertEqual(self.go()[0], 0, "looking works without a key")

    def test_busy_then_fine(self):
        self.app("airtable")
        self.web.script = [(429, {"error": "RATE_LIMIT"}, {"Retry-After": "7"}), (429, None), (503, "<html>sorry</html>")]
        code, r = self.js("--send", "--limit", 1)
        self.assertEqual((code, r["connections"][0]["sent"], len(self.web.log)), (0, 1, 4))
        self.assertEqual(self.waits, [7.0, 4, 8])

    def test_broken_for_long(self):
        self.app("airtable")
        self.web.play = lambda r: (500, {"error": {"message": "server error"}})
        code, r = self.js("--send")
        c = r["connections"][0]
        self.assertEqual((code, c["sent"], c["failed"], len(self.web.log)), (1, 0, 3, 15))
        self.assertIn("also after 5 tries", c["items"][0]["error"])
        self.assertEqual(self.state(), {"airtable": {}}, "a clear no is not remembered as sent")

    def test_too_busy(self):
        self.app("airtable")
        self.web.play = lambda r: (429, {"error": {"message": "come back later"}}, {"Retry-After": "3600"})
        code, r = self.js("--send")
        self.assertEqual((code, len(self.web.log), self.waits), (1, 1, []))
        self.assertIn("60 minutes", r["connections"][0]["items"][0]["error"])
        self.assertTrue(r["connections"][0]["items"][0]["stopped"])

    def test_unknown_stage(self):
        self.app("hubspot", stages={"applied": "Sent CV"})
        code, out = self.go("--send")
        self.assertEqual(code, 1)
        self.assertIn("HubSpot has no stage 'Sent CV'. It has: Appointment scheduled, Qualified to buy", out)
        self.assertIn("Stage names", out)
        self.assertEqual(set(self.state()["hubspot"]), {BRIGHT, CEDAR}, "the other applications still go")
        code, out = self.go("--check")
        self.assertEqual((code, out.count("has no stage")), (1, 1))

    def test_stage_names(self):
        self.app("hubspot", stages={"applied": "s4", "rejected": "  closed LOST "})
        self.js("--send")
        got = {r.body["properties"]["dealname"]: r.body["properties"]["dealstage"] for r in self.web.sent("POST")}
        self.assertEqual(got, {"Acme Ltd - Sales Manager": "s4", "Bright & Co - Account Executive": "s1", "Cédar - SDR": "s9"}, "an id works too, and small and large letters are the same")

    def test_own_board_stages_there(self):
        """Somebody who gave the stages over there our names gets them, not the usual ones."""
        self.app("hubspot")
        real = self.web.play
        self.web.play = lambda r: (200, {"results": [{"id": "a1", "label": "Applied"}, {"id": "b1", "label": "Appointment scheduled"}, {"id": "c1", "label": "Rejected"}]}) if r.method == "GET" else (201, {"id": "1"})
        self.js("--send")
        self.assertEqual({r.body["properties"]["dealstage"] for r in self.web.sent("POST")}, {"a1", "b1", "c1"})
        self.assertTrue(real)

    def test_lost_answer(self):
        """The record may be there although nobody told us: never send it twice by itself."""
        self.app("airtable")
        self.web.script = [HANG_UP]
        code, r = self.js("--send", "--limit", 1)
        one = r["connections"][0]["items"][0]
        self.assertEqual((code, one["kind"], len(self.web.log)), (1, "lost", 1))
        self.assertIn("It may be in Airtable already", one["error"])
        self.assertTrue(self.state()["airtable"][one["app"]]["unsure"])
        code, r = self.js("--send")
        self.assertEqual((r["connections"][0]["sent"], r["connections"][0]["count"]["unsure"]), (2, 1))
        code, r = self.js("--send", "--app", one["app"], "--again")
        self.assertEqual((code, r["connections"][0]["sent"]), (0, 1))
        self.assertTrue(self.state()["airtable"][one["app"]]["id"].startswith("rec"))

    def test_lost_update_is_sent_again(self):
        self.app("airtable")
        self.js("--send")
        self.change(notes="new")
        self.web.script = [HANG_UP]
        self.assertEqual(self.js("--send")[0], 0, "changing the same record twice does no harm")

    def test_deleted_there(self):
        self.app("hubspot")
        self.js("--send")
        self.change(notes="new")
        self.web.script = [self.web.play(self.web.log[0]), (404, {"message": "resource not found"})]
        code, r = self.js("--send")
        self.assertEqual(code, 1)
        self.assertIn("It was deleted in HubSpot", r["connections"][0]["items"][0]["error"])
        code, r = self.js("--send")
        self.assertEqual((code, r["connections"][0]["sent"], r["connections"][0]["count"]["gone"]), (0, 0, 1))
        self.assertEqual(self.js("--send", "--app", ACME, "--again")[1]["connections"][0]["sent"], 1)
        self.assertIn("id", self.state()["hubspot"][ACME])

    def test_wrong_place_is_not_deleted(self):
        """404 for everything means a wrong link or a missing permission. Nothing is written off for that."""
        self.app("airtable")
        self.js("--send")
        for aid in APPS:
            self.change(aid, notes="new")
        self.web.play = lambda r: (404, {"error": "NOT_FOUND"})
        code, r = self.js("--send")
        self.assertEqual((code, r["connections"][0]["failed"]), (1, 3))
        self.assertFalse([e for e in self.state()["airtable"].values() if e.get("gone")])

    def test_error_in_a_good_answer(self):
        self.app("zoho")
        self.web.script = [self.web.play(copy_of(self.web, "/oauth/v2/token")), (200, {"data": [{"code": "INVALID_DATA", "details": {"api_name": "Stage"}, "message": "invalid data", "status": "error"}]})]
        code, r = self.js("--send", "--limit", 1)
        self.assertEqual(code, 1)
        self.assertEqual(r["connections"][0]["items"][0]["error"], "Zoho CRM said no: invalid data (Stage)")
        self.app("monday")
        self.web.script = [(200, {"errors": [{"message": "Complexity budget exhausted, reset in 20 seconds"}]})]
        code, out = self.go("--send")
        self.assertEqual(code, 1)
        self.assertIn("monday.com said no: Complexity budget exhausted", out)

    def test_sign_in_fails(self):
        self.app("zoho")
        self.env(ZOHO_CLIENT_SECRET="wrong-one")
        code, out = self.go("--send")
        self.assertEqual((code, len(self.web.log)), (1, 1))
        self.assertIn("signing in did not work: invalid_code", out)
        self.app("salesforce")
        self.env(SALESFORCE_CLIENT_ID="wrong-one")
        self.assertIn("invalid client credentials", self.go("--send")[1])

    def test_stops_after_three(self):
        d = {f"job-{n}": {"company": f"Firm {n}", "role": "Seller", "status": "applied", "date": "2026-12-10"} for n in range(9)}
        C.write_json(at("applications.json"), d)
        self.app("airtable")
        self.web.play = lambda r: (422, {"error": {"type": "UNKNOWN_FIELD_NAME", "message": "Unknown field name: Company"}})
        code, out = self.go("--send")
        self.assertEqual((code, len(self.web.log)), (1, 3))
        self.assertIn("Unknown field name: Company", out)
        self.assertEqual(out.count("Unknown field name"), 1, "the same mistake is told once")
        self.assertIn("6 left for the next run", out)

    def test_ids_survive_a_stop(self):
        self.app("airtable")
        real = self.web.play
        self.web.play = lambda r: real(r) if len(self.web.log) < 3 else (401, None)
        self.js("--send")
        self.assertEqual(len(self.state()["airtable"]), 2)
        self.web.play = real
        self.assertEqual(self.js("--send")[1]["connections"][0]["sent"], 1)

    def test_wrong_link(self):
        self.app("pipedrive", opts={"link": "https://made-up.pipedrive.com/deals"})
        code, out = self.go("--send")
        self.assertEqual((code, self.web.log), (1, []))
        self.assertIn("'Link of your pipeline page' is not the right link", out)
        code, out = self.go()
        self.assertEqual(code, 1, out)

    def test_nothing_filled_in(self):
        self.app("notion", opts={"link": ""})
        self.assertIn("First fill in (Customize > Connections > Notion): Link of the database", self.go()[1])
        code, out = self.go("--send")
        self.assertEqual((code, self.web.log), (1, []))
        self.assertIn("first fill in Link of the database", out)

    def test_board_that_is_not_there(self):
        self.app("monday", opts={"link": "https://made-up.monday.com/boards/999"})
        self.assertIn("did not send its columns list", self.go("--check")[1])
        self.app("notion")
        self.web.play = lambda r: (404, {"object": "error", "message": "Could not find database. Make sure the page is shared with your connection."})
        self.assertIn("Make sure the page is shared", self.go("--check")[1])

    def test_webhook_address_is_private(self):
        self.app("webhook")
        self.web.play = lambda r: (404, {"message": f"no flow at {self.web.url}/hook/abc"})
        for argv in ((), ("--send",)):
            self.assertNotIn("hook/abc", self.go(*argv)[1])
        # a service that names only a part of its address, as many do
        self.app("webhook", opts={"url": self.web.url + "/hook/abc?token=private-word"})
        for said in ("no flow at /hook/abc?token=private-word", "wrong token=private-word", "nothing at /hook/abc"):
            self.web.play = lambda r: (422, {"message": said})
            out = self.go("--send")[1]
            self.assertFalse([x for x in ("hook/abc", "private-word") if x in out + self.err], out)


def copy_of(web, path):
    """The request that signs in to Zoho, to get the right answer from the test service."""
    return Request("POST", path, {}, {}, {"grant_type": "refresh_token", "client_id": "zoho-id", "client_secret": "zoho-secret", "refresh_token": KEY})


# ------------------------------------------------------------------- what is sent --
class Choose(ConnectCase):
    def test_only_what_is_on(self):
        self.app("hubspot", on=False)
        code, out = self.go("--send")
        self.assertEqual((code, self.web.log), (0, []))
        self.assertIn("No app is on", out)
        self.assertEqual(self.js("--send", "--only", "hubspot")[1]["connections"][0]["sent"], 3)

    def test_unknown_app(self):
        code, out = self.go("--only", "nocrm")
        self.assertEqual(code, 1)
        self.assertIn("There is no app 'nocrm'. Known: hubspot, pipedrive", out)

    def test_which(self):
        for which, want in (("", 3), ("sent", 2), ("open", 2)):
            self.app("hubspot", opts={"which": which})
            self.assertEqual(self.js()[1]["connections"][0]["count"]["new"], want, which)

    def test_since_app_limit(self):
        self.app("hubspot")
        n = lambda *a: [i["app"] for i in self.js(*a)[1]["connections"][0]["items"]]
        self.assertEqual(n(), [BRIGHT, ACME, CEDAR], "newest change first")
        self.assertEqual(n("--since", "2026-12-01"), [BRIGHT, ACME])
        self.assertEqual(n("--since", "2026-12-11"), [BRIGHT])
        self.assertEqual(n("--app", CEDAR), [CEDAR])
        self.assertEqual(n("--limit", 1), [BRIGHT])
        self.assertIn("There is no application 'x'", self.go("--app", "x")[1])
        self.assertIn("--since needs a day", self.go("--since", "yesterday")[1])

    def test_own_stage_and_field(self):
        self.app("webhook")
        docs = load(at("config.json"))
        cols = C.defaults()["parts"]["pipeline"]["columns"]
        docs["pipeline"] = {"columns": [*cols, {"k": "phone_screen", "l": "Phone screen", "color": "teal", "base": "interview"}], "fields": [{"k": "salary", "l": "Salary", "type": "number"}]}
        C.write_json(at("config.json"), docs)
        self.change(status="interview", board_stage="phone_screen", custom={"salary": 45000})
        self.js("--send", "--app", ACME)
        b = self.web.log[-1].body
        self.assertEqual((b["stage"], b["status"], b["custom"]), ("Phone screen", "interview", {"salary": 45000}))
        self.app("hubspot")
        C.write_json(at("config.json"), {**docs, "connections": C.changed("connections")})
        self.js("--send", "--app", ACME)
        self.assertEqual(self.web.log[-1].body["properties"]["dealstage"], "s3", "an own stage goes where its main stage goes")

    def test_sources(self):
        """The tracker file, a dashboard export (new and old), a full backup and a list of documents give the same."""
        rows = [{"id": k, "company": x["company"], "role": x["role"], "stage": x["status"].capitalize(), "status": x["status"], "applied_date": x.get("date", ""),
                 "job_link": x.get("link", ""), "custom.salary": 1} for k, x in APPS.items()]
        shapes = {"lists": {"app": "ApplyJet", "kind": "lists", "datasets": {"applications": rows}},
                  "old": {"app": "ApplyJet", "exported_at": "x", "datasets": {"applications": [{**{k: v for k, v in r.items() if k != "status"}, "stage_label": "x"} for r in rows]}},
                  "backup": {"app": "ApplyJet", "kind": "everything", "version": 1, "data": {"applications": APPS, "settings": {}, "config": {}}},
                  "docs": [{"id": "applications/" + k, "data": x} for k, x in APPS.items()], "plain": APPS}
        for name, raw in shapes.items():
            with self.subTest(shape=name):
                got = connect.read_apps(raw)
                self.assertEqual(set(got), set(APPS))
                self.assertEqual((got[ACME]["status"], got[ACME].get("date"), got[ACME].get("link")), ("applied", "2026-12-10", "https://example.com/jobs/1"))
        self.assertEqual(connect.read_apps(shapes["lists"])[ACME]["custom"], {"salary": 1})
        self.app("webhook")
        C.write_json(at("export.json"), shapes["lists"])
        self.js("--send", "--from", at("export.json"))
        self.assertEqual(len(self.web.log), 3)
        C.write_json(at("empty.json"), {"hello": 1})
        self.assertIn("There are no applications in", self.go("--from", at("empty.json"))[1])

    def test_two_apps_one_broken(self):
        self.app("hubspot")
        self.app("webhook", only=False)
        real = PLAY["hubspot"](self.web)
        self.web.play = lambda r: (200, "ok") if r.path == "/hook/abc" else (500, None) if r.method == "GET" else real(r)
        code, r = self.js("--send")
        self.assertEqual(code, 1)
        self.assertIn("error", r["connections"][0])
        self.assertEqual(r["connections"][1]["sent"], 3, "the other app still gets everything")

    def test_import_file(self):
        self.app("pipedrive", opts={"which": "sent"})
        self.change(notes='=1+1, "quoted"\nsecond line')
        app = connect.choose("pipedrive")[0]
        n = connect.import_file("pipedrive", connect.pick_apps(connect.read_apps(load(at("applications.json"))), app), at("deals.csv"))
        with open(at("deals.csv"), "rb") as f:
            raw = f.read()
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
        self.assertEqual((n, raw[:3]), (2, b"\xef\xbb\xbf"))
        self.assertEqual(rows[0], ["Deal title", "Organization name", "Stage", "Status", "Expected close date", "Note"])
        self.assertEqual(rows[1], ["Acme Ltd - Sales Manager", "Acme Ltd", "Contact Made", "open", "2026-12-17", "'=1+1, \"quoted\"\nsecond line"])
        self.assertEqual(rows[2][3], "lost")


# --------------------------------------------------------------- what was sent before --
class Memory(ConnectCase):
    def test_merge(self):
        a = {"hubspot": {"x": {"id": "1", "sum": "a", "at": "2026-12-01"}, "y": {"id": "2", "at": "2026-12-05"}}}
        b = {"hubspot": {"x": {"id": "1", "sum": "b", "at": "2026-12-02"}, "y": {"id": "2", "sum": "old", "at": "2026-12-04"}}, "notion": {"x": {"id": "p", "at": "2026-12-01"}}, "updated": 5}
        m = connect.merge_state(a, b)
        self.assertEqual((m["hubspot"]["x"]["sum"], m["hubspot"]["y"], m["notion"]["x"]["id"], "updated" in m), ("b", {"id": "2", "at": "2026-12-05"}, "p", False))
        self.assertEqual(connect.merge_state(m, a), m)
        self.assertEqual(connect.merge_state({}, None), {})

    def test_a_cloud_run_makes_no_doubles(self):
        """A cloud run starts with an empty folder: the copy in the dashboard brings the ids back."""
        self.app("hubspot")
        self.js("--send")
        kept = self.state()
        os.remove(at("connect_state.json"))
        run_schedule.save_local([{"id": "schedule", "data": {"mode": "prepare"}}, {"id": "connect_state", "data": {**kept, "updated": {"seconds": 1}}}])
        self.assertEqual(self.state(), kept)
        self.assertEqual(self.js("--send")[1]["connections"][0]["count"]["same"], 3)
        os.remove(at("connect_state.json"))
        run_schedule.save_local({"connect_state": kept})
        self.assertEqual(self.state(), kept)

    def test_command_line(self):
        """The real command in its own process."""
        self.app("webhook")
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        run = lambda *a: subprocess.run([sys.executable, os.path.join(ROOT, "tools", "connect.py"), *a], capture_output=True, text=True, encoding="utf-8", env=env, cwd=at())
        r = run("--only", "webhook", "--limit", "2")
        self.assertEqual((r.returncode, self.web.log), (0, []), r.stderr)
        self.assertIn("3 new. Nothing was sent.", r.stdout)
        r = run("--only", "webhook", "--send", "--limit", "2")
        self.assertEqual((r.returncode, len(self.web.log)), (0, 2), r.stderr)
        self.assertIn("2 sent", r.stdout)

    def test_the_words_of_the_other_tools(self):
        """list, check and send work as words, --job is the same as --app, and the next command names the client."""
        self.app("webhook")
        for a, b in ((["list"], ["--list"]), (["check"], ["--check"]), (["--job", ACME], ["--app", ACME])):
            self.assertEqual(self.go(*a), self.go(*b), a)
        self.assertEqual(self.web.log, [])
        self.assertEqual(self.go("send", "--job", ACME)[0], 0)
        self.assertEqual(len(self.web.log), 1)


# --------------------------------------------------------------------------- netcall --
class Net(Case):
    def call(self, *a, **k):
        return netcall.call(k.pop("method", "POST"), self.web.url + k.pop("path", "/x"), *a, **k)

    def fails(self, kind, *a, **k):
        with self.assertRaises(netcall.CallError) as e:
            self.call(*a, **k)
        self.assertEqual(e.exception.kind, kind, str(e.exception))
        return str(e.exception)

    def test_answers(self):
        self.web.script = [(200, {"a": 1}), (200, "plain text"), (204, None), (200, "[1, 2]")]
        self.assertEqual([self.call({}, {"é": "ü"}) for _ in range(4)], [{"a": 1}, "plain text", {}, [1, 2]])
        self.assertEqual(self.web.log[0].body, {"é": "ü"})

    def test_waits(self):
        self.web.script = [(429, None, {"Retry-After": "3"}), (500, None), (503, None, {"Retry-After": "0"}), (529, None), (200, {"ok": 1})]
        told = []
        self.assertEqual(self.call(wait=lambda s, why: told.append((s, why))), {"ok": 1})
        self.assertEqual(self.waits, [3.0, 4, 0.0, 16])
        self.assertEqual([t[0] for t in told], self.waits)

    def test_waits_until_a_day(self):
        when = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(time.time() + 20))
        self.web.script = [(429, None, {"Retry-After": when}), (200, {})]
        self.call()
        self.assertTrue(15 < self.waits[0] <= 20, self.waits)

    def test_gives_up(self):
        self.web.play = lambda r: (503, {"error": "down"})
        self.assertIn("after 5 tries: down", self.fails("broken"))
        self.assertEqual((len(self.web.log), self.waits), (5, [2, 4, 8, 16]))
        self.web.play = lambda r: (429, {"error": {"message": "slow down"}}, {"Retry-After": "61"})
        self.assertIn("1 minutes: slow down", self.fails("busy"))

    def test_kinds(self):
        for status, kind in ((400, "refused"), (401, "key"), (403, "key"), (404, "missing"), (410, "missing"), (422, "refused"), (302, "address"), (308, "address")):
            self.web.script = [(status, {"message": "why"}, {"Location": "https://other.example.com/"} if 300 <= status < 400 else {})]
            self.assertIn("other.example.com" if status < 400 else "why", self.fails(kind))

    def test_redirect_is_not_followed(self):
        other = Service()
        self.addCleanup(other.close)
        self.web.script = [(307, None, {"Location": other.url + "/steal"})]
        self.fails("address", {"Authorization": "Bearer secret-1"}, {"a": 1})
        self.assertEqual(other.log, [])

    def test_addresses(self):
        for url in ("http://example.com/x", "ftp://example.com", "file:///etc/passwd", "example.com", "", None, "https://", "http://127.0.0.1.example.com/", "https://a b.com/", "https://exa\nmple.com/"):
            with self.assertRaises(netcall.CallError) as e:
                netcall.call("GET", url)
            self.assertEqual(e.exception.kind, "address", url)

    def test_nothing_there(self):
        self.web.close()
        self.assertIn("Is it running?", self.fails("unreachable"))
        self.assertEqual(self.waits, [])

    def test_lost(self):
        self.web.script = [HANG_UP, HANG_UP, (200, {"ok": 1})]
        self.assertEqual(self.call(), {"ok": 1})
        self.web.log.clear()
        self.web.script = [HANG_UP]
        self.fails("lost", again=False)
        self.assertEqual(len(self.web.log), 1)
        self.web.script = [(504, None)]
        self.fails("lost", again=False)
        self.web.script = [(504, None), (200, {"ok": 2})]
        self.assertEqual(self.call(), {"ok": 2})

    def test_too_slow(self):
        self.web.play = lambda r: (time.sleep(.6), (200, {}))[1]
        self.assertIn("no answer in time", self.fails("lost", again=False, timeout=.2))

    def test_key_never_shows(self):
        key = "abc+/=key-1234"
        self.web.script = [(400, {"error": {"message": f"bad key {key} and abc%2B%2F%3Dkey-1234"}})]
        said = self.fails("refused", {"X-Key": key}, secrets=[key])
        self.assertEqual(said.count("[key]"), 2)
        self.assertNotIn("key-1234", said)
        said = self.fails("key", {"X-Key": "line one\nline two"}, secrets=["line one\nline two"])
        self.assertNotIn("line", said)
        self.fails("key", {"X-Key": "κλειδί"})

    def test_long_address(self):
        self.call(path="/a/Zoë-Büro?x=1&y=a%20b")
        self.assertEqual((self.web.log[0].path, self.web.log[0].query), ("/a/Zo%C3%AB-B%C3%BCro", {"x": "1", "y": "a b"}))


if __name__ == "__main__":
    unittest.main()

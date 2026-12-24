"""Tests of the search: places and way of working, LinkedIn, Firecrawl, the job boards, the remote feeds and tools/find_jobs.py.

  python tests/test_search.py [-v]

Nothing goes out: every request ends in a stand-in. The answers of the feeds are in tests/fixtures/feeds/, shortened, with made-up companies.
"""
import contextlib, datetime as dt, io, json, os, sys, types, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakes import C, ROOT, Case, at, load  # noqa: E402  private folders, before a tool is loaded
import profile as P  # noqa: E402  tools/profile.py
import ats_boards, companies, find_jobs, firecrawl, linkedin_scan, open_check, remote_feeds, requests, world, ws  # noqa: E402,E401

FEEDS = os.path.join(ROOT, "tests", "fixtures", "feeds")
DAYS = (dt.date.today() - dt.date(2026, 12, 10)).days          # the jobs of the feeds are from December 2026
OMAR = {"home": "Dublin, Ireland", "places": ["Dublin, Ireland"], "rights": [{"cc": "IE", "may": True, "sponsor": True}, {"cc": "*", "may": False, "sponsor": True}]}
who = lambda **more: world.person({**OMAR, **more})
LI_CARD = ('<li><div data-entity-urn="urn:li:jobPosting:{id}"><h3 class="base-search-card__title">{title}</h3><h4 class="base-search-card__subtitle">'
           '<a href="#">{company}</a></h4><span class="job-search-card__location">{place}</span><time datetime="2026-12-19"></time></div></li>')


class Answer:
    """What requests gives back, without a network."""

    def __init__(self, body=b"", status=200):
        self.content = body.encode("utf-8") if isinstance(body, str) else body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.status_code, self.text = status, self.content.decode("utf-8")

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Error")


class Search(Case):
    def setUp(self):
        super().setUp()
        self.asked, self.play = [], lambda url, params: Answer(status=404)
        for name in ("candidates.json", "feeds.json"):
            if os.path.exists(at("jobs", name)):
                os.remove(at("jobs", name))

        def get(url, params=None, headers=None, timeout=None, **more):
            self.asked.append(types.SimpleNamespace(url=url, params=params or {}, headers=headers or {}))
            return self.play(url, params or {})

        def post(url, headers=None, json=None, timeout=None):
            self.asked.append(types.SimpleNamespace(url=url, params=json, headers=headers or {}))
            return self.play(url, json)
        for name, fn in (("requests.get", get), ("requests.post", post), ("time.sleep", lambda s: None)):
            p = mock.patch(name, fn)
            p.start()
            self.addCleanup(p.stop)
        self.env(FIRECRAWL_API_KEY=None)

    def plan(self, **plan):
        C.write_json(at("schedule.json"), {**plan, **world.old_with(plan, "Dublin, Ireland")})

    def switch(self, *off):
        for s in off:
            C.put(f"sources.sites.{s}.on", False)

    def rows(self, *rows):
        C.write_json(at("rows.json"), [{"company": f"Company {n}", "title": "Account Manager", "url": f"https://example.com/{n}", **r} for n, r in enumerate(rows)])
        return "--offline", "--import", at("rows.json")

    def find(self, *argv):
        """(exit code, the printed text or the JSON of --json)"""
        with mock.patch.object(sys, "argv", ["find_jobs.py", *map(str, argv)]):
            code, out = self.run_tool(lambda a: find_jobs.main())
        return code, json.loads(out) if "--json" in argv and code == 0 else out

    def places(self, *argv):
        code, d = self.find(*argv, "--json")
        self.assertEqual(code, 0, d)
        return sorted(j["location"] for j in d["jobs"] if not j["flags"])


class Questions(Search):
    def test_linkedin(self):
        """Three requests for a word, shared between the places; remote only asks LinkedIn for remote jobs."""
        ask = lambda **more: [[(p["location"], p["start"], p.get("f_WT")) for p in pages] for pages in linkedin_scan.asks("sales", 7, who(**more))]
        self.assertEqual(ask(), [[("Dublin, Ireland", 0, None), ("Dublin, Ireland", 25, None), ("Dublin, Ireland", 50, None)]])
        self.assertEqual(ask(places=["Berlin, Germany", "Austria"], way="remote"), [[("Berlin, Germany", 0, 2), ("Berlin, Germany", 25, 2)], [("Austria", 0, 2)]])
        self.assertEqual([len(x) for x in ask(places=["Europe"])], [1, 1, 1])
        self.assertEqual(ask(home="", places=[]), [])
        p = linkedin_scan.asks("inside sales", 2, who())[0][0]
        self.assertEqual(p, {"keywords": "inside sales", "location": "Dublin, Ireland", "f_TPR": "r172800", "start": 0})

    def test_linkedin_cards(self):
        """The place of a find is its own, never the one that was asked for. Cards with another place are only counted."""
        self.plan(places=["Berlin, Germany"], way="any")
        self.play = lambda url, params: Answer(LI_CARD.format(id=1000001, title="Account Manager", company="Acme &amp; Co", place="Berlin, Berlin, Germany")
                                               + LI_CARD.format(id=1000002, title="Account Manager", company="Bolt", place="Dublin, County Dublin, Ireland"))
        with mock.patch.object(companies, "KEYWORDS", ["account manager"]):
            code, d = self.find("--no-ats", "--json")
        self.assertEqual([(j["company"], j["location"], j["way"], j["url"]) for j in d["jobs"]], [("Acme & Co", "Berlin, Berlin, Germany", "", "https://www.linkedin.com/jobs/view/1000001")])
        self.assertEqual((d["left_out"], d["elsewhere"]), ("Left out: 1 not in a chosen place", 1))
        self.assertEqual([(a.url, a.params["location"]) for a in self.asked], [(linkedin_scan.URL, "Berlin, Germany")])
        with mock.patch.object(linkedin_scan, "keywords", lambda: ["account manager"]), mock.patch.object(sys, "argv", ["linkedin_scan.py"]):
            code, out = self.run_tool(lambda a: linkedin_scan.main())
        self.assertIn("total 1 top 0\nLeft out: 1 not in a chosen place", out)
        self.assertEqual([r["company"] for r in load(at("jobs", "linkedin_latest.json"))], ["Acme & Co"])

    def test_words_of_another_owner(self):
        """The lists of tools/companies.py are for the profile that asks for them: every other owner searches with their own words."""
        self.assertEqual(companies.keywords(), companies.KEYWORDS)
        file = at("profile", "candidate.json")
        was = load(file)
        self.addCleanup(lambda: (C.write_json(file, was), P._cache.clear()))
        for targets, words, title in (({"roles": ["Welder"], "search_keywords": ["mig welder"]}, ["mig welder"], "MIG Welder"), ({"roles": ["Welder"]}, ["Welder"], "Senior Welder"), ({}, [], "")):
            C.write_json(file, {**was, "targets": targets})
            P._cache.clear()
            self.assertEqual(companies.keywords(), words)
            self.assertFalse(companies.is_top("Google"))
            if words:
                self.assertTrue(companies.wanted(title, ats_boards.SALES, ats_boards.NOT_SALES))
                self.assertFalse(companies.wanted("Account Executive", ats_boards.SALES, ats_boards.NOT_SALES))
                self.assertEqual(companies.flags(title, "8+ years"), [])
        self.find("--no-ats", "--no-remote")
        self.assertIn("There are no search words", self.err)

    def test_firecrawl(self):
        """One search for a word. The country goes with it: without one Firecrawl searches as if from the United States."""
        me = who(places=["Berlin, Germany", "Vienna, Austria"])
        with mock.patch.object(companies, "KEYWORDS", ["inside sales", "account manager"]):
            self.assertEqual(find_jobs.firecrawl_asks(me, 0), [('site:de.linkedin.com/jobs/view "inside sales" Berlin, Germany', "Berlin, Germany", "DE"),
                                                               ('site:linkedin.com/jobs/view "account manager" Vienna, Austria', "Vienna, Austria", "AT")])
            self.assertEqual([x[2] for x in find_jobs.firecrawl_asks(me, 1)], ["AT", "DE"])
            self.assertIn('"inside sales" remote Ireland', find_jobs.firecrawl_asks(who(places=[], way="remote"), 0)[0][0])
            self.assertEqual(find_jobs.firecrawl_asks(who(home="", places=[]), 0), [])
            self.env(FIRECRAWL_API_KEY="test-key")
            self.play = lambda url, body: Answer({"data": {"web": [{"url": "https://de.linkedin.com/jobs/view/account-manager-at-acme-1234567", "title": "Acme hiring Account Manager in Berlin, Berlin, Germany"}]}})
            got = list(find_jobs.via_firecrawl(7, me))
        self.assertEqual([(j["company"], j["title"], j["location"]) for j in got], [("Acme", "Account Manager", "Berlin, Berlin, Germany")] * 2)
        body = self.asked[0].params
        self.assertEqual({k: body[k] for k in ("limit", "sources", "tbs")}, {"limit": 20, "sources": ["web"], "tbs": "qdr:w"})
        self.assertEqual({(a.params["location"], a.params["country"]) for a in self.asked}, {("Berlin, Germany", "DE"), ("Vienna, Austria", "AT")})
        firecrawl.search("sales")
        self.assertEqual(self.asked[-1].params, {"query": "sales", "limit": 20, "sources": ["web"]})

    def test_the_place_of_a_hit(self):
        hit = lambda title, slug="account-manager-at-acme-1234567": find_jobs.parse_linkedin_hit({"url": f"https://www.linkedin.com/jobs/view/{slug}", "title": title})["location"]
        for title, want in (("Acme hiring Account Manager in Dublin, County Dublin, Ireland | LinkedIn", "Dublin, County Dublin, Ireland"),
                            ("Account Manager at Acme - Munich - LinkedIn", "Munich"), ("Acme hiring Account Manager in Berlin, Berlin, Ger ...", "Berlin, Berlin"),
                            ("Acme hiring Manager in Training in Leeds, England, United Kingdom", "Leeds, England, United Kingdom"),
                            ("Acme hiring Account Manager", ""), ("Account Manager at Acme - Careers - LinkedIn", "")):
            self.assertEqual(hit(title), want, title)

    def test_by_hand(self):
        """The sites the tools cannot search: Indeed for each place, the others once for each country, an Irish site only for Ireland."""
        for s in ("workday", "irishjobs"):
            C.put(f"sources.sites.{s}.on", True)
        self.assertEqual(companies.by_hand(who(places=["Berlin, Germany", "Munich, Germany"])), [
            'Indeed (the Indeed connector): country_code DE, location "Berlin"', 'Indeed (the Indeed connector): country_code DE, location "Munich"',
            "Workday: site:myworkdayjobs.com <keyword> Germany"])
        self.assertEqual(companies.by_hand(who(way="remote")), ['Indeed (the Indeed connector): country_code IE, location "remote"',
                                                               "Workday: site:myworkdayjobs.com <keyword> remote Ireland", "IrishJobs: site:irishjobs.ie <keyword> remote Ireland"])

    def test_open_check(self):
        """The name of a company in its address, in any country."""
        for host, want in (("careers.acme.de", "acme"), ("www.acme.co.uk", "acme"), ("jobs.acme.com.au", "acme"), ("acme.ie", "acme")):
            self.assertEqual(open_check._gh_boards(host)[0], want, host)
        self.assertEqual(open_check.H["Accept-Language"], "en")


class Boards(Search):
    def test_where(self):
        w = ats_boards._where
        self.assertEqual(w("Hybrid", ["Dublin", "London, UK", "Dublin", None]), "Hybrid, Dublin; Hybrid, London, UK")
        self.assertEqual((w("OnSite", ["Berlin"]), w("on-site", ["Berlin"]), w("Remote", ["Remote - Ireland"])), ("On-site, Berlin", "On-site, Berlin", "Remote - Ireland"))
        self.assertEqual((w("Remote", []), w(None, ["Cork", "Galway"]), w("unspecified", [""])), ("Remote", "Cork; Galway", ""))
        self.assertEqual((w("", ["Kilrush"], "IE"), w("", ["Dublin"], "IE"), w("remote", [], "GE"), w("", ["Georgia"], "GE")),
                         ("Kilrush, Ireland", "Dublin", "Remote, Georgia (country)", "Georgia (country)"))

    def test_ashby(self):
        """The way that the board states counts, isRemote does not."""
        self.play = lambda url, p: Answer({"jobs": [
            {"title": "Account Executive", "location": "Dublin", "secondaryLocations": [{"location": "London"}], "workplaceType": "Hybrid", "isRemote": True, "jobUrl": "u1"},
            {"title": "Account Executive", "location": "Berlin", "isRemote": True, "jobUrl": "u2"}]})
        self.assertEqual([j["location"] for j in ats_boards.ashby("x", "X")], ["Hybrid, Dublin; Hybrid, London", "Berlin"])

    def test_lever(self):
        self.play = lambda url, p: Answer([{"text": "Account Executive", "categories": {"location": "Paris", "allLocations": ["Paris", "Lyon"]}, "country": "FR", "workplaceType": "remote", "createdAt": 1797700000000},
                                           {"text": "Account Executive", "categories": {"location": "Kilrush"}, "country": "IE", "workplaceType": "unspecified"}])
        self.assertEqual([j["location"] for j in ats_boards.lever("x", "X")], ["Remote, Paris; Remote, Lyon", "Kilrush, Ireland"])

    def test_scan(self):
        """Boards that are off are not asked. The same job at two places: the chosen one stays."""
        jobs = {"jobs": [{"title": "Account Executive", "location": {"name": p}, "absolute_url": f"https://example.com/{n}", "updated_at": dt.date.today().isoformat(), "content": "You sell."}
                         for n, p in enumerate(["Austin, TX", "Berlin, Germany; Munich, Germany"])] + [{"title": "Software Engineer", "location": {"name": "Berlin"}}]}
        self.play = lambda url, p: Answer(jobs) if "boards/cloudflare/" in url else Answer(status=404)
        self.plan(places=["Germany"], way="any")
        code, d = self.find("--no-linkedin-guest", "--json")
        self.assertEqual([(j["company"], j["location"]) for j in d["jobs"]], [("Cloudflare", "Berlin, Germany; Munich, Germany")])
        self.assertEqual(d["left_out"], "Left out: 1 not in a chosen place")
        self.assertFalse([a.url for a in self.asked if "deel" in a.url or "spotify" in a.url])
        for name in companies.OFF:
            kind, slug = name.split(":")
            self.assertIn(slug, getattr(companies, kind.upper()))


class Sieve(Search):
    def left(self, me, *jobs):
        out = {}
        return list(companies.sieve([{"company": f"C{n}", "title": "Account Manager", "text": "", **j} for n, j in enumerate(jobs)], me, out)), companies.left_text(out)

    def test_words(self):
        jobs = [{"location": x} for x in ("Cork, Ireland", "Austin, TX", "Remote, US only", "Hybrid, Dublin", "Dublin, Ireland", "Remote, Ireland")]
        got, text = self.left(who(), *jobs)
        self.assertEqual([j["location"] for j in got], ["Hybrid, Dublin", "Dublin, Ireland", "Remote, Ireland"])
        self.assertEqual(text, "Left out: 2 not in a chosen place, 1 remote, but for people elsewhere")
        got, text = self.left(who(way="onsite"), *jobs)
        self.assertEqual(([j["way"] for j in got], text), (["hybrid", ""], "Left out: 2 not in a chosen place, 2 fully remote"))
        self.assertEqual(self.left(who())[1], "")

    def test_remote_only(self):
        """No on-site or hybrid job is in the list. What nobody has read yet stays, and is not clear."""
        got, text = self.left(who(way="remote"), {"location": "Hybrid, Dublin"}, {"location": "On-site, Dublin"}, {"location": "Remote, Ireland", "text": "word " * 70 + "This is a hybrid role."},
                              {"location": "Dublin, Ireland", "text": "You lead remote teams. " * 30}, {"location": "Remote - EMEA"}, {"location": "Dublin, Ireland"},
                              {"location": "Dublin, Ireland", "text": "Acme is hiring in Dublin.", "part": True})
        self.assertEqual([(j["location"], j["way"], j["clear"]) for j in got], [("Remote - EMEA", "remote", True), ("Dublin, Ireland", "", False), ("Dublin, Ireland", "", False)])
        self.assertIn("not known yet if it is remote", got[1]["marks"])
        self.assertIn("not known yet if it is remote", got[2]["marks"])
        self.assertEqual((got[0]["remote_in"], text), ("EMEA", "Left out: 4 not remote"))

    def test_later_rules(self):
        """A job that fails a later rule stays, with the reason."""
        got, text = self.left(who(places=["Germany"]), {"location": "Berlin", "text": "Fluent German is required."}, {"location": "Berlin", "text": "We cannot offer visa sponsorship."}, {"location": "Berlin", "text": "You sell."})
        self.assertEqual([j["why"] for j in got], ["Asks for German", "No right to work in Germany yet, and it offers no sponsor", ""])
        self.assertEqual(text, "")
        self.assertIn("needs a sponsor in Germany", got[2]["marks"])

    def test_long_places(self):
        """A place text is at most 200 letters, and the places of this person stay in it."""
        lands = [l["n"] for l in world.LANDS.values() if l["n"] not in ("Ireland", "Germany")]
        got, _ = self.left(who(places=["Germany"], way="remote"), {"location": "; ".join(f"Remote, {x}" for x in [*lands, "Germany", "Ireland"])})
        self.assertLessEqual(len(got[0]["location"]), 200)
        self.assertRegex(got[0]["location"], "^Remote, Germany; Remote, Ireland; Remote, ")

    def test_flags(self):
        self.assertEqual(companies.flags("Senior Account Manager", "8+ years", "Asks for German"), ["Asks for German", "senior title", "8+ years"])
        self.assertEqual(companies.flags("Inside Sales - Nordics", "Must have the right to work without sponsorship."), [])
        self.client("nora")
        self.assertEqual(companies.flags("Inside Sales", "", "Asks for German"), ["Asks for German"])


class Feeds(Search):
    def setUp(self):
        super().setUp()
        self.play = self.feeds

    def feeds(self, url, params):
        name = "himalayas.json" if "himalayas" in url else "jobicy.json" if "jobicy" in url else "weworkremotely.rss"
        with open(os.path.join(FEEDS, name), "rb") as f:
            return Answer(f.read())

    def scan(self, me=None):
        self.said = io.StringIO()
        with contextlib.redirect_stderr(self.said):
            return list(remote_feeds.scan(DAYS, me or who(way="remote", places=[])))

    def hosts(self):
        return [a.url.split("/")[2] for a in self.asked]

    def test_what_they_say(self):
        got = {j["company"]: j for j in self.scan()}
        self.assertEqual({k: j["location"] for k, j in got.items() if k != "Harbour Apps"}, {
            "Hillgate Software": "Remote, Germany; Remote, Ireland; Remote, United Kingdom", "Lakeside Tools": "Remote, anywhere", "Orchard Data": "Remote, United States",
            "Bright & Co": "Remote, EMEA; Remote, Latin America; Remote, Canada; Remote, United States", "Cedar Cloud": "Remote, Germany; Remote, United Kingdom", "Dune Media": "Remote, anywhere",
            "Fernway Inc": "Remote", "Gull Labs": "Remote, United States", "Heron AI": "Remote, Austria; Remote, Ireland; Remote, United Kingdom", "Iris Works": "Remote, Georgia (country)"})
        self.assertGreater(len(got["Harbour Apps"]["location"]), 1000)
        for name, title, source, url, posted in (  # the address of the feed, unchanged: that is the credit they ask for
                ("Hillgate Software", "Sales Development Representative", "Himalayas", "https://himalayas.app/companies/hillgate-software/jobs/sales-development-representative?utm_source=api", "2026-12-19"),
                ("Bright & Co", "Partner Manager \u2013 EMEA", "Jobicy", "https://jobicy.com/jobs/101-partner-manager-8211-emea", "2026-12-19"),
                ("Fernway Inc", "Sales: Growth & Partner Manager", "We Work Remotely", "https://weworkremotely.com/remote-jobs/fernway-1?utm_source=rss&utm_medium=feed", "2026-12-19")):
            j = got[name]
            self.assertEqual((j["title"], j["source"], j["url"], j["posted"]), (title, source, url, posted))
        self.assertEqual((got["Hillgate Software"]["text"], got["Fernway Inc"]["text"]), ("You call new customers & book demos.", "Headquarters: Vancouver, Canada You sell & advise."))

    def test_in_find(self):
        """From the feeds to the list: open where the person is, really remote, and with a short place."""
        self.plan(places=[], way="remote")
        code, d = self.find("--no-ats", "--no-linkedin-guest", "--days", DAYS, "--json")
        self.assertEqual({j["company"] for j in d["jobs"]}, {"Hillgate Software", "Lakeside Tools", "Harbour Apps", "Bright & Co", "Fernway Inc", "Heron AI"})
        self.assertEqual(d["left_out"], "Left out: 4 remote, but for people elsewhere, 1 not remote")
        self.assertTrue(all(j["way"] == "remote" and j["clear"] and len(j["location"]) <= 200 for j in d["jobs"]))
        self.assertIn("remote area not stated", next(j for j in d["jobs"] if j["company"] == "Fernway Inc")["marks"])
        self.assertEqual(load(at("jobs", "candidates.json"))[0].keys(), d["jobs"][0].keys())

    def test_few_requests(self):
        """Himalayas up to five, the others one. The second run within six hours asks nobody."""
        first = self.scan()
        self.assertEqual((self.hosts().count("himalayas.app"), self.hosts().count("jobicy.com"), self.hosts().count("weworkremotely.com"), len(self.asked)), (5, 1, 1, 7))
        self.assertEqual({a.headers["User-Agent"] for a in self.asked}, {"ApplyJet/1.0 (job search for one person)"})
        self.assertEqual({k for a in self.asked for k in a.params}, {"q", "country", "page", "count", "geo", "tag"})
        self.assertEqual((len(self.scan()), len(self.asked)), (len(first), 7))
        m = load(at("jobs", "feeds.json"))
        for v in m["answers"].values():
            v["at"] -= remote_feeds.KEEP + 1
        C.write_json(at("jobs", "feeds.json"), m)
        self.scan()
        self.assertEqual(len(self.asked), 14)

    def test_questions(self):
        q = remote_feeds.questions
        with mock.patch.object(companies, "KEYWORDS", ["account manager", "inside sales", "sales executive"]):
            self.assertEqual([(p["q"], p["country"]) for _, p in q("himalayas", who(), 0)], [("account manager", "IE"), ("inside sales", "IE"), ("sales executive", "IE")])
            me = who(remote_from=["Ireland", "Germany", "Nigeria"])
            self.assertEqual(len({tuple(p.items()) for day in (0, 1) for _, p in q("himalayas", me, day)}), 9)
            self.assertEqual(q("jobicy", me, 0), [("https://jobicy.com/api/jobs", {"count": 100, "geo": "ireland", "tag": "sales"})])
            self.assertEqual(q("jobicy", me, 2)[0][1], {"count": 100, "tag": "sales"})                    # not a country of Jobicy
            self.assertEqual([q("jobicy", who(remote_from=[x]), 0)[0][1]["geo"] for x in ("United States", "United Kingdom", "Costa Rica")], ["usa", "uk", "costa-rica"])
            self.assertEqual(q("himalayas", who(home="", places=[]), 0)[0][1], {"q": "account manager", "page": 1})
        self.assertEqual(q("weworkremotely", who())[0][1], {})

    def test_only_for_remote_only(self):
        for way in ("any", "onsite"):
            self.assertEqual(self.scan(who(way=way)), [])
        self.switch("himalayas", "weworkremotely")
        self.scan()
        self.assertEqual(self.hosts(), ["jobicy.com"])
        self.plan(places=[], way="any")
        self.find("--no-ats", "--no-linkedin-guest")
        self.plan(places=[], way="remote")
        self.find("--no-ats", "--no-linkedin-guest", "--no-feeds")
        self.find("--offline")
        self.assertEqual(self.hosts(), ["jobicy.com"])

    def test_too_many_requests(self):
        """429: no more questions to this feed, also not in the next run. The others go on."""
        self.play = lambda url, p: Answer(status=429) if "himalayas" in url else self.feeds(url, p)
        self.assertEqual({j["source"] for j in self.scan()}, {"Jobicy", "We Work Remotely"})
        self.assertEqual(self.hosts().count("himalayas.app"), 1)
        self.assertIn("Himalayas asks for fewer requests (429): stopped", self.said.getvalue())
        self.scan()
        self.assertEqual(len(self.asked), 3)
        self.assertIn("left alone for 6 hours", self.said.getvalue())

    def test_a_feed_that_is_down(self):
        self.play = lambda url, p: Answer("<html>", 200) if "himalayas" in url else Answer(status=500) if "jobicy" in url else self.feeds(url, p)
        self.assertEqual({j["source"] for j in self.scan()}, {"We Work Remotely"})
        self.assertRegex(self.said.getvalue(), "(?s)skip Himalayas .*skip Jobicy")
        os.makedirs(at("jobs"), exist_ok=True)
        with open(at("jobs", "feeds.json"), "w") as f:
            f.write("[1")
        self.assertTrue(self.scan())


class Find(Search):
    ALL = ("Dublin, Ireland", "Cork, Ireland", "Berlin, Germany", "Remote, Ireland", "Remote, Germany", "Hybrid, Vienna, Austria")

    def test_the_settings_count(self):
        rows = self.rows(*[{"location": x} for x in self.ALL])
        self.assertEqual(self.places(*rows), ["Cork, Ireland", "Dublin, Ireland", "Remote, Ireland"])  # no place picked: the home country
        self.plan(places=["Germany", "Austria"], way="onsite")
        self.assertEqual(self.places(*rows), ["Berlin, Germany", "Hybrid, Vienna, Austria"])
        self.plan(places=["Dublin, Ireland"], way="remote")
        code, d = self.find(*rows, "--json")
        self.assertEqual((d["places"], d["way"], d["unclear"], d["by_hand"]), (["Dublin, Ireland"], "remote", 2, []))
        self.assertEqual(d["jobs"][0]["location"], "Remote, Ireland")  # the clear one first
        self.assertEqual(d["left_out"], "Left out: 2 not remote, 1 remote, but for people elsewhere")

    def test_for_one_run(self):
        self.plan(places=["Dublin, Ireland"], way="any")
        rows = self.rows(*[{"location": x} for x in self.ALL])
        self.assertEqual(self.places(*rows, "--place", "Berlin", "--place", "Austria; Cork"), ["Berlin, Germany", "Cork, Ireland", "Hybrid, Vienna, Austria", "Remote, Ireland"])
        self.assertEqual(self.places(*rows, "--way", "onsite"), ["Dublin, Ireland"])
        self.assertEqual(self.places(*rows, "--place", "Anywhere", "--way", "onsite"), ["Berlin, Germany", "Cork, Ireland", "Dublin, Ireland", "Hybrid, Vienna, Austria"])
        self.assertEqual(world.me()["places"], ["Dublin, Ireland"])
        for place, say in (("Georgia", r"Which place is 'Georgia'\? Write Georgia"), ("Zzyxburg", "Write it with its country"), ("remote", "Write it with its country")):
            code, out = self.find(*rows, "--place", place)
            self.assertEqual(code, 1)
            self.assertRegex(out, say)

    def test_through_applyjet(self):
        """`applyjet.py find` hands on only what was said: the rest of the plan stays, and nothing is printed twice."""
        import applyjet
        asked = []
        with mock.patch.object(applyjet, "tool", lambda name, *a, **k: asked.append(a) or (0, "1 found", "")):
            for args in ([], ["--any-location"], ["--place", "Berlin, Germany", "--place", "Austria", "--way", "remote"]):
                self.assertEqual(self.run_tool(applyjet.main, "find", "--offline", *args), (0, "1 found\n"))
        given = [[x for x in a if x not in ("--days", "7", "--max", "40", "--offline")] for a in asked]
        self.assertEqual(given, [[], ["--place", "Anywhere"], ["--place", "Berlin, Germany", "--place", "Austria", "--way", "remote"]])

    def test_the_old_way(self):
        """--locations and --no-remote as before, and the old fields of a plan with places abroad mean the whole plan."""
        rows = self.rows(*[{"location": x} for x in self.ALL])
        self.assertEqual(self.places(*rows, "--locations", "Dublin;Remote (Ireland);Hybrid"), ["Dublin, Ireland", "Remote, Ireland"])
        self.assertEqual(self.places(*rows, "--locations", "Dublin;Hybrid", "--no-remote"), ["Dublin, Ireland"])
        self.assertEqual(self.places(*rows, "--no-remote"), ["Cork, Ireland", "Dublin, Ireland"])
        self.plan(places=["Dublin, Ireland", "Berlin, Germany"], way="any")
        self.assertEqual(self.places(*rows, "--locations", "Dublin;Remote (Ireland);Hybrid"), ["Berlin, Germany", "Dublin, Ireland", "Remote, Ireland"])
        self.plan(places=["Germany"], way="any")
        self.assertEqual(self.places(*rows, "--locations", "Places abroad", "--no-remote"), ["Berlin, Germany"])

    def test_what_it_prints(self):
        rows = self.rows({"location": "Dublin, Ireland", "text": "word " * 70}, {"location": "Lisbon, Portugal"}, {"location": "Dublin", "text": "Fluent German is required."}, {"location": None})
        self.plan(places=["Dublin, Ireland"], way="any")
        code, out = self.find(*rows)
        self.assertRegex(out, r"^Dublin, Ireland, any way of working: 3 found, 2 without flags, 1 of them not clear yet -> jobs/candidates\.json\nLeft out: 1 not in a chosen place\. For example: Lisbon, Portugal\n\n")
        self.assertRegex(out, r"Company 2 .*\| Asks for German\n")
        self.assertRegex(out, r"Company 3 .*\| place not stated")

    def test_the_same_job_twice(self):
        """One line for a job at several places: the one that fits best."""
        self.plan(places=["Dublin, Ireland", "Berlin, Germany"], way="any")
        rows = self.rows(*[{"company": "Acme", "location": x, "text": t} for x, t in (("Lisbon, Portugal", ""), ("Berlin, Germany", "Fluent German is required."), ("Dublin, Ireland", "You sell."))])
        code, d = self.find(*rows, "--json")
        self.assertEqual([(j["location"], j["flags"]) for j in d["jobs"]], [("Dublin, Ireland", [])])

    def test_no_home(self):
        with mock.patch.object(world, "me", lambda client="": who(home="", places=[])):
            code, out = self.find("--no-ats")
        self.assertEqual((code, self.asked), (0, []))
        self.assertIn("No place to search in", self.err)

    def test_a_client(self):
        """The places of a client come from the client's own folder."""
        self.plan(places=["Berlin, Germany"], way="remote")
        home = self.client("nora")
        plan = {"places": ["Vienna, Austria"], "way": "onsite"}
        C.write_json(home("data", "settings", "schedule.json"), {**plan, **world.old_with(plan, world.home_of("nora"))})
        with mock.patch.object(find_jobs, "JOBS", home("jobs")):
            code, d = self.find(*self.rows(*[{"location": x} for x in self.ALL]), "--json")
        self.assertEqual((d["places"], d["way"], [j["location"] for j in d["jobs"]]), (["Vienna, Austria"], "onsite", ["Hybrid, Vienna, Austria"]))




if __name__ == "__main__":
    unittest.main()

"""Tests of tools/world.py: places, way of working, right to work, visa, languages and pay.

  python tests/test_world.py [-v]

The cases are in tests/fixtures/world.json; the dashboard runs the same ones (web/test/place_parity.py).
"""
import json, os, sys, time, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakes import C, ROOT, Case, at  # noqa: E402  private folders, before a tool is loaded
import clients, config, profile as P, run_schedule as RS, tracker, world as W, ws  # noqa: E402,E401

with open(os.path.join(ROOT, "tests", "fixtures", "world.json"), encoding="utf-8") as f:
    DATA = json.load(f)
PEOPLE = DATA["people"]
SECRET = "Blue-note-77"
labels = lambda places: [p["label"] for p in places]
job = lambda c: {"title": c.get("title", ""), "location": c["location"], "text": c["text"]}


class Places(unittest.TestCase):
    def test_cases(self):
        for c in DATA["places"]:
            with self.subTest(c["text"], home=c.get("home")):
                got = W.place_of(c["text"], c.get("home", ""))
                if "is" in c:
                    self.assertEqual((labels(got), [p["maybe"] for p in got]), (c["is"], [[]] * len(got)))
                    self.assertTrue(all(p["cc"] or p["area"] for p in got))
                else:
                    self.assertEqual((len(got), got[0]["cc"], got[0]["area"]), (1, "", ""))
                    self.assertEqual(sorted(labels(got[0]["maybe"])), sorted(c.get("maybe", [])))
                    self.assertEqual(got[0]["city"] or got[0]["label"], c.get("name", got[0]["city"] or got[0]["label"]))

    def test_codes(self):
        """What the labels stand for, for the ones where it matters."""
        for text, want in (("London, ON", ("CA", "ON", "London", "")), ("London", ("GB", "ENG", "London", "")), ("Atlanta, Georgia", ("US", "GA", "Atlanta", "")),
                           ("Tbilisi, Georgia", ("GE", "", "Tbilisi", "")), ("Perth, WA", ("AU", "WA", "Perth", "")), ("Remote - EMEA", ("", "", "", "EMEA")),
                           ("Casablanca, MA", ("MA", "", "Casablanca", "")), ("Ennis, Ireland", ("IE", "", "Ennis", "")), ("New Mexico", ("US", "NM", "", ""))):
            p = W.place_of(text)[0]
            self.assertEqual((p["cc"], p["st"], p["city"], p["area"]), want, text)
        self.assertEqual(W.place_of("Latin America (excluding Costa Rica), Kenya")[0]["without"], ["CR"])

    def test_every_label_reads_back(self):
        for cc, land in W.LANDS.items():
            rows = [("", ""), ("", "Zzyx"), *((st, "") for st in land.get("st", {})), *((st, "Zzyx") for st in land.get("st", {})),
                    *((st, names[0]) for names, st in map(W._town, land.get("city", [])))]
            for st, city in rows:
                p = W._place(cc, st, city)
                got = W.place_of(p["label"])
                self.assertEqual([W._same(x) for x in got], [W._same(p)], p["label"])
                self.assertLessEqual(len(p["label"]), 120)
        for a in W.AREAS:
            for p in (W._place(area=a), W._place(area=a, without=sorted(W._codes_in(a))[:2])):
                self.assertEqual([W._same(x) for x in W.place_of(p["label"])], [W._same(p)], p["label"])

    def test_every_other_name(self):
        """München, NYC and Deutschland too."""
        for cc, land in W.LANDS.items():
            for x in land.get("a", []):
                self.assertEqual([p["cc"] for p in W.place_of(x)], [cc], x)
            for names, st in map(W._town, land.get("city", [])):
                for x in names[1:]:
                    self.assertEqual([(p["cc"], p["city"]) for p in W.place_of(f"{x}, {W._land(cc)}")], [(cc, names[0])], x)

    def test_the_list(self):
        path = os.path.join(ROOT, "config", "places.json")
        self.assertLess(os.path.getsize(path), 60000)
        self.assertEqual(len(W.LANDS), 250)
        towns = sum(len(l.get("city", [])) for l in W.LANDS.values())
        self.assertGreater(towns, 900)
        self.assertEqual(sorted(W.AREAS), sorted("EU EEA EUROPE DACH NORDICS BENELUX BALTICS CEE UKI MENA GCC APAC ANZ ASIA AFRICA NAMER LATAM AMERICAS EMEA ANY".split()))
        self.assertEqual({k for k, l in W.LANDS.items() if l.get("li")}, set("GB IE DE NL FR ES PT PL US CA AU IN AE SG".split()))
        self.assertEqual({k for k, l in W.LANDS.items() if l.get("st")}, {"US", "CA", "AU", "GB"})
        for cc, l in W.LANDS.items():
            self.assertRegex(cc, "^[A-Z]{2}$")
            self.assertIn(l["cont"], ("eur", "asi", "afr", "nam", "sam", "oce", "ant"))
            self.assertLessEqual(set(l.get("lang", [])), set(W.LANGS), cc)
            self.assertLessEqual({st for _, st in map(W._town, l.get("city", []))} - {""}, set(l.get("st", {})), cc)
            self.assertEqual(len(set(l.get("city", []))), len(l.get("city", [])), cc)
        for a, x in W.AREAS.items():
            self.assertLessEqual(set(x["top"]), W._codes_in(a), a)
            self.assertLessEqual(len(x["top"]), 5)
        for key, kinds in W._NAMES.items():                # a name with several meanings says which one is usual, or that it is not clear
            own = {m[1:] for m in kinds}
            own = {m for m in own if m[2] or not any(n[2] and n[:2] == m[:2] for n in own)}
            self.assertTrue(len(own) == 1 or key in W.SAME, key)

    def test_inside_and_touches(self):
        for a, b, want in DATA["inside"]:
            self.assertEqual(W.inside(a, b), want, (a, b))
        for a, b, want in DATA["touches"]:
            self.assertEqual((W.touches(a, b), W.touches(b, a)), (want, want), (a, b))
        for cc in W.LANDS:
            self.assertTrue(W.inside(W._place(cc), "Anywhere"))

    def test_country_of_an_application(self):
        for text, want in DATA["lands"]:
            self.assertEqual(W.land_code(text), want, text)

    def test_strange_texts(self):
        for x in (None, 0, "", " ", ",", ";;;", "(((", "))", "/", "the", "or", "and and and", "Remote" * 400, "a" * 5000, "Berlin " * 800, "\U0001f30d", "\x00", "€", "東京", "Москва",
                  "Co.", "County", "excluding", "Berlin, excluding", "Europe except", "Europe (excluding", "St.", "'", "U.S.", "- - -", "MO", "Remote, MO", "IN", "in"):
            for p in W.place_of(x):
                self.assertEqual(set(p) - {"without"}, {"cc", "st", "city", "area", "label", "maybe", "text"})
            W.fits({"title": x, "location": x, "text": x}, PEOPLE["Omar"])

    def test_fast(self):
        towns = [c.split("|")[0].split("@")[0] for l in W.LANDS.values() for c in l.get("city", [])]
        texts = [f"Hybrid, {a}, {b}" for a, b in zip(towns, reversed(towns))][:1000]
        W._pieces.cache_clear()
        t = time.perf_counter()
        for x in texts:
            W.place_of(x)
        self.assertLess(time.perf_counter() - t, 1.5)      # about 0.15 s; the computer may be busy
        long = ("We are a remote-first company and we hire in many places. You must be based in Europe. Fluent English and good French required. "
                "Salary: €45,000 to €55,000 a year. We cannot offer visa sponsorship. ") * 60
        t = time.perf_counter()
        W.fits({"title": "AE", "location": "Remote", "text": long}, PEOPLE["Omar"])
        self.assertLess(time.perf_counter() - t, 3)


class Jobs(unittest.TestCase):
    def test_few_office_jobs(self):
        """What a company says about its few offices does not make a remote job an office job."""
        for text, ways in (("We are 1200 colleagues with very few office-based roles.", ["remote"]), ("There are no office based roles.", ["remote"]),
                           ("This is an office-based role.", ["onsite"])):
            self.assertEqual(W.way_of_working({"title": "", "location": "Remote, EMEA", "text": text})["ways"], ways, text)

    def test_cases(self):
        left = 0
        for c in DATA["jobs"]:
            who = {**PEOPLE[c["who"]], **c.get("changes", {})}
            with self.subTest(who=c["who"], location=c["location"], text=c["text"][-60:], title=c["title"]):
                got = W.fits(job(c), who)
                self.assertEqual("sent" if got["send"] else "kept" if got["ok"] else "out", c["is"], got)
                self.assertEqual((got["why"], [m for m in got["marks"] if m != got["why"]]), (c["why"], c["marks"]))
                self.assertEqual(bool(got["step"]), c["is"] == "out")
                self.assertTrue(not got["why"] or got["why"] in got["marks"])
                short = W.fits_place({**job(c), "text": ""}, who)
                self.assertEqual({k: short[k] for k in c["page"]}, c["page"])
                left += not got["send"]
        self.assertGreater(left, 31)

    def test_what_a_row_keeps(self):
        got = W.fits({"title": "AE", "location": "Remote - EMEA", "text": "You sell."}, PEOPLE["Omar"])
        self.assertEqual({k: got[k] for k in ("way", "remote_in", "works_in", "step")}, {"way": "remote", "remote_in": "EMEA", "works_in": "IE", "step": 0})
        got = W.fits({"title": "AE", "location": "Hybrid, Dublin 2", "text": "You sell."}, PEOPLE["Omar"])
        self.assertEqual((got["way"], got["remote_in"], got["works_in"]), ("hybrid", "", "IE"))
        self.assertEqual(W.fits({"title": "AE", "location": "Dublin", "text": "You sell."}, PEOPLE["Omar"])["way"], "")
        self.assertEqual(W.fits({"title": "AE", "location": "Remote", "text": "You sell."}, PEOPLE["Mei"])["remote_in"], "")

    def test_nobody_knows_where_they_live(self):
        nobody = {"places": [], "rights": []}
        got = W.fits({"title": "", "location": "Dublin", "text": "You sell."}, nobody)
        self.assertEqual((got["ok"], got["send"], got["why"]), (True, False, "home not noted"))
        self.assertFalse(W.fits({"title": "", "location": "Remote", "text": "You sell."}, nobody)["send"])

    def test_sponsor_words(self):
        for text, offer, must, hard in (
                ("Unfortunately, we can't sponsor visas.", "no", [], []), ("Visa sponsorship available for the right person.", "yes", [], []),
                ("This role is not eligible for visa sponsorship.", "no", [], []), ("We're proud sponsors of the local rugby team.", "", [], []),
                ("You will secure sponsorship deals for our events.", "", [], []), ("Must have existing right to work in the UK or EU.", "", ["GB", "EU"], []),
                ("You must have a valid work permit.", "", ["IE"], []), ("Right to work checks are done before you start.", "", [], []),
                ("We hire regardless of citizenship.", "", [], []), ("Customs clearance experience is a plus.", "", [], []),
                ("Must be a U.S. citizen, U.S. permanent resident, or authorized to work in the U.S.", "", ["US"], []),
                ("British citizenship is required for this role.", "", [], [["citizen", "GB"]]), ("SC clearance is required.", "", [], [["clearance", ""]]),
                ("Must hold EU citizenship or Stamp 4.", "", [], [["permit", "Stamp 4"]])):
            self.assertEqual(W.sponsor_words(text, "IE"), {"offer": offer, "must": must, "hard": hard}, text)

    def test_language_asked(self):
        for title, text, must, nice in (
                ("", "Fluency in English and German is required.", [["English"], ["German"]], []), ("", "Knowledge of French would be beneficial.", [], ["French"]),
                ("", "Languages: English (fluent), German (C1), Spanish (nice to have).", [["English"], ["German"]], ["Spanish"]),
                ("", "Must speak one of: Swedish, Danish, Norwegian.", [["Swedish", "Danish", "Norwegian"]], []), ("", "You do not need to speak German.", [], []),
                ("", "English and one other European language (French, German, Italian) required.", [["French", "German", "Italian"]], []),
                ("", "German speaking customers in the DACH region.", [], []), ("", "Fluent English is a must, any other language is an advantage.", [["English"]], []),
                ("SDR (German or Dutch speaking)", "", [["German", "Dutch"]], []), ("Account Manager - French Market", "", [], []), ("Customer Success with Italian", "", [["Italian"]], [])):
            self.assertEqual(W.language_asked({"title": title, "location": "", "text": text}), {"must": must, "nice": nice}, title + text)

    def test_pay_of(self):
        year = lambda low, high, cur="EUR": {"low": low, "high": high, "currency": cur, "period": "year"}
        for text, want in (
                ("€45k - €55k", year(45000, 55000)), ("50.000 € - 60.000 € brutto pro Jahr", year(50000, 60000)), ("CHF 110'000 - 130'000", year(110000, 130000, "CHF")),
                ("Compensation: 65-75k EUR", year(65000, 75000)), ("From €40k", year(40000, None)), ("INR 12-15 LPA", year(1200000, 1500000, "INR")),
                ("Earn €60,000 OTE (€30,000 basic)", year(30000, 30000)), ("OTE: £70k uncapped", year(70000, 70000, "GBP")), ("$90,000 USD", year(90000, 90000, "USD")),
                ("$25-$30/hr", {"low": 25, "high": 30, "currency": "USD", "period": "hour"}), ("€1,000 signing bonus, €3,000 a month", {"low": 3000, "high": 3000, "currency": "EUR", "period": "month"}),
                ("Budget of $5M and €10,000 bonus", None), ("You close deals of €20,000 to €100,000 a year", None), ("Company size: 50,000 employees", None), ("€25", None), ("", None)):
            self.assertEqual(W.pay_of(text, "IE"), want, text)
        self.assertEqual([W.pay_of("$90,000", cc)["currency"] for cc in ("CA", "AU", "US", "IE", "")], ["CAD", "AUD", "USD", "USD", "USD"])

    def test_paper_moving_and_search(self):
        for who, where, paper, moving in DATA["paper"]:
            x = {"title": "", "location": where, "text": "You sell."}
            self.assertEqual((W.paper(x, PEOPLE[who]), W.relocates(x, PEOPLE[who])), (paper, moving), (who, where))
            self.assertEqual(W.paper(x, {**PEOPLE[who], "page": "Letter"}), "Letter")
            self.assertFalse(W.relocates(x, {**PEOPLE[who], "relocate": False}))
        for places, way, rows in DATA["search"]:
            who, seen = {**PEOPLE["Omar"], "places": places, "way": way}, []
            for day in range(1, 5):
                got = [[x["text"], x["cc"], x["li"], x["remote"]] for x in W.search_at(who, day)]
                self.assertLessEqual(len(got), 3)
                seen += [x for x in got if x not in seen]
            self.assertEqual(sorted(seen, key=str), sorted(rows, key=str))


class Forms(unittest.TestCase):
    def test_cases(self):
        for c in DATA["forms"]:
            with self.subTest(c["question"], who=c["who"], location=c["location"]):
                got = W.form_answer(c["question"], job(c), PEOPLE[c["who"]])
                if c.get("none"):
                    self.assertIsNone(got)
                    continue
                self.assertEqual(got["answer"], c["answer"], got)
                for k in ("about", "country"):
                    self.assertEqual(got[k], c.get(k, got[k]), got)

    def test_stops(self):
        for c in DATA["stops"]:
            with self.subTest(c["field"]):
                self.assertEqual(W.form_stops([c["field"]], job(c), PEOPLE[c["who"]]), [c["reason"]] if c["reason"] else [])

    def test_no_line_is_never_yes(self):
        empty = {"home": "Cork, Ireland", "rights": [], "answers": {}, "relocate": False}
        for q in ("Are you authorised to work in Ireland?", "Do you have the right to work in the UK?", "Are you an EU citizen?", "Do you have a permanent right to work?",
                  "Do you need visa sponsorship?", "Are you willing to relocate?", "Are you allowed to work without sponsorship?"):
            self.assertIsNone(W.form_answer(q, {"title": "", "location": "Cork", "text": "x"}, empty)["answer"], q)

    def test_own_answers_count_at_home_only(self):
        who = {**PEOPLE["Omar"], "answers": {"Permanent / unrestricted right to work": "Yes", "Right to work even without sponsorship": "Yes (he said so)"}}
        dublin, berlin = ({"title": "", "location": x, "text": "x"} for x in ("Dublin", "Berlin, Germany"))
        for q, at_home in (("Do you have a permanent right to work?", "Yes"), ("Are you authorised to work without sponsorship?", "Yes"), ("Do you need sponsorship?", "Yes")):
            self.assertEqual(W.form_answer(q, dublin, who)["answer"], at_home, q)
            self.assertEqual(W.form_answer(q, berlin, who)["answer"], "Yes" if "need" in q else "No", q)

    def test_a_visa_itself_is_for_the_person(self):
        who, dublin = {"home": "Dublin, Ireland", "rights": [{"cc": "IE", "may": True, "sponsor": False}]}, {"title": "", "location": "Dublin, Ireland", "text": "x"}
        for q in ("Do you need a visa?", "Do you have a visa?", "Do you require a work permit?", "Do you need a visa to work in Ireland?", "Are you an EU national?"):
            got = W.form_answer(q, dublin, who)
            self.assertTrue(got and got["answer"] is None, (q, got))

    def test_more_than_yes(self):
        """The words after Yes or No have to be true as well."""
        dublin = {"title": "", "location": "Dublin, Ireland", "text": "x"}
        who = lambda sponsor: {"home": "Dublin, Ireland", "rights": [{"cc": "IE", "may": True, "sponsor": sponsor}]}
        field = lambda text: [{"type": "radio", "group": "Are you authorised to work in Ireland?", "chosen": text}]
        self.assertEqual(W.form_stops(field("Yes, without sponsorship"), dublin, who(False)), [])
        self.assertEqual(W.form_stops(field("Yes, but I need sponsorship"), dublin, who(True)), [])
        self.assertTrue(W.form_stops(field("Yes, without sponsorship"), dublin, who(True)))
        self.assertTrue(W.form_stops(field("Yes, but I need sponsorship"), dublin, who(False)))


class Checked(unittest.TestCase):
    """Words of real postings and forms that were read wrongly once. Each table: what must hold for all of its texts."""
    ANY = {"home": "Dublin, Ireland", "places": ["Anywhere"], "remote_from": ["Ireland"], "languages": ["English"],
           "rights": [{"cc": "IE", "may": True, "sponsor": True}, {"cc": "*", "may": False, "sponsor": True}]}
    HOME = {**ANY, "way": "remote"}
    TEXAS = {**ANY, "way": "remote", "home": "Austin, TX", "remote_from": ["United States"], "rights": [{"cc": "US", "may": True, "sponsor": False, "citizen": True}]}

    def fit(self, who, where, text, title="Account Executive"):
        got = W.fits({"title": title, "location": where, "text": text}, who)
        return "sent" if got["send"] else "kept" if got["ok"] else "out", got

    def all_are(self, want, who, where, texts, why="", title="Account Executive"):
        for text in texts:
            with self.subTest(text, where=where):
                is_, got = self.fit(who, where, text, title)
                self.assertIn(is_, want.split(), got)
                self.assertIn(why, got["why"], got)

    def test_office_days(self):
        self.all_are("out", self.HOME, "Remote, Ireland", (
            "Hybrid role, 3 days in the office. Optional health insurance.", "3 days a week in the office. Benefits: optional pension.",
            "You can choose your equipment. 3 days a week in the office.", "Three days per week in our Dublin office. You may choose which days.",
            "You will be expected to attend the Dublin office every Tuesday and Thursday.", "We work from our Cork office 60% of the time.", "Work model: Hybrid",
            "Expect to be on-site at least 8 days per month.", "You are required to be in the office Monday to Wednesday.",
            "Candidates must be able to commute daily to our Dublin 2 office.", "This position is based in our Galway office.",
            "Remote during onboarding only, afterwards on-site in Dublin.", "Sorry, remote work is not possible for this role.",
            "The job is performed in person at our Dublin headquarters.", "Workplace type: On-site", "You choose which 3 days a week you are in the office.",
            "<p>Location: <b>Hybrid</b></p><p>You are 3&nbsp;days in the office</p>"), "Not remote")
        self.all_are("out", self.HOME, "Remote", ("3 jours par semaine au bureau.", "2 Tage pro Woche im Büro.", "Dos días por semana en la oficina.", "Modèle hybride."), "Not remote")
        self.all_are("kept", self.HOME, "Remote, Ireland", ("You are required to visit our office when the team asks for it.",), "office")

    def test_no_office_days(self):
        self.all_are("sent", self.HOME, "Remote, Ireland", (
            "We sell software for the hybrid workplace.", "Our customers use hybrid work environments.", "Expect one day per quarter in the office.",
            "You get 5 days training in the office in your first month.", "This role can be remote or hybrid. Hybrid staff come in 2 days a week.",
            "3 days in the office or fully remote, up to you.", "You do not need to be in the office 5 days a week.", "Our office hours are Monday to Friday, 9 to 5.",
            "We have an office in Dublin and you are welcome to drop in.", "Cycle to work scheme and commuter tickets.", "We meet in person twice a year.",
            "Remote work is not possible from outside Ireland.", "You get 25 days of annual leave and an office budget.", "Attendance at the office is optional."))

    def test_remote_for_whom(self):
        self.all_are("out", self.HOME, "Remote", (
            "US-based candidates only.", "U.S. only", "USA only.", "Location: United States", "Remote (US)", "We are only able to hire in the United Kingdom.",
            "We are hiring in the US for this position.", "Home-based within the United Kingdom.", "This is a UK-based remote role.", "Residents of Ireland are not eligible.",
            "We do not have an entity in Ireland and cannot employ there.", "This role can be performed from any US state except California.",
            "Du musst deinen Wohnsitz in Deutschland haben.", "Debes residir en España.", "Vous devez résider en France.",
            "Must be located in&nbsp;the&nbsp;United&nbsp;States"), "Remote, but")
        for title in ("Account Executive - US Only", "Account Executive (Remote, UK only)", "Account Executive (US Remote)"):
            self.all_are("out", self.HOME, "Remote", ("You sell our software.",), "Remote, but only for", title)
        self.all_are("out kept", self.HOME, "remote - us", ("You sell our software.",))
        self.all_are("out", self.TEXAS, "Remote", ("We cannot hire in TX, CA or NY.",), "Remote, but not for people in Texas")
        self.all_are("out", self.TEXAS, "Remote US (excluding TX)", ("You sell our software.",), "Remote, but not for people in Texas")
        self.all_are("sent", self.TEXAS, "Remote", ("We cannot hire in CA or NY.", "This role can be performed from any US state except California."))

    def test_open_to_all(self):
        self.all_are("sent", self.HOME, "Remote", (
            "Compensation for candidates based in the US is $100,000.", "For candidates based in California, our privacy notice applies.",
            "Health insurance is available for US employees. You can live anywhere.", "Our product is available in the UK and US.",
            "We are a US-based company.", "Our US-based team will support you.", "You sell to customers in Germany only."))
        self.all_are("sent", self.HOME, "Remote", ("You sell our software.",), title="Account Executive, US Market")

    def test_closed_jobs(self):
        self.all_are("out", self.ANY, "New York, NY", (
            "U.S. Citizenship required.", "US CITIZENS ONLY", "Must be a U.S. Citizen or National.", "us citizenship required", "Citizenship: United States",
            "Applicants must be US persons as defined by ITAR.", "Only USC or GC.", "US citizens only"), "Asks for")
        for where, text in (("Singapore", "Singaporeans only."), ("Singapore", "Singapore Citizens and PRs only."), ("Singapore", "PR or Citizen of Singapore only."),
                            ("Riyadh, Saudi Arabia", "This role is open to Saudis only."), ("Dubai, UAE", "this vacancy is for UAE Nationals"), ("Dubai, UAE", "Emiratis only."),
                            ("Kuwait City, Kuwait", "GCC nationals only."), ("Auckland, New Zealand", "New Zealand citizens or residents only."), ("Lagos, Nigeria", "Nigerians only.")):
            self.all_are("out", self.ANY, where, (text,), "Asks for")
        lagos = {"home": "Lagos, Nigeria", "places": ["Anywhere"], "way": "remote", "remote_from": ["Nigeria"], "languages": ["English"],
                 "rights": [{"cc": "NG", "may": True, "sponsor": False, "citizen": True}, {"cc": "*", "may": False, "sponsor": True}]}
        self.all_are("out", lagos, "Remote", ("Remote role. US citizens or green card holders only.", "Must hold a green card.", "Stamp 4 holders only.",
                                              "Applicants must be U.S. citizens or lawful permanent residents.", "US citizens only."), "Asks for")
        nora = {**self.ANY, "rights": [{"cc": "EU", "may": True, "sponsor": False, "citizen": True}, {"cc": "*", "may": False, "sponsor": True}]}
        self.all_are("sent", nora, "Dublin, Ireland", ("Irish or EU citizens only.",))
        self.all_are("sent", {**lagos, "rights": [*lagos["rights"], {"cc": "SA", "may": True, "sponsor": False, "citizen": True}, {"cc": "KW", "may": True, "sponsor": False}], "remote_from": ["Kuwait"], "home": "Kuwait City, Kuwait"}, "Kuwait City, Kuwait; Remote", ("GCC nationals only.",))

    def test_open_jobs(self):
        self.all_are("sent", self.ANY, "Toronto, ON", (
            "You must be able to work with US citizens abroad.", "Customers include government cleared contractors.",
            "Canadian citizens and permanent residents will be given preference.", "You manage our German national accounts, strong skills required.",
            "Knowledge of Irish employment law is required.", "Polish your pitch: strong communication required.", "You must have proficiency in Excel; proficiency in Dutch, a plus"))

    def test_no_sponsor(self):
        texts = ("Visa sponsorship: No", "Visa Sponsorship: Not available", "Visa sponsorship available: No", "H-1B sponsorship: No", "Visa sponsorship - not provided",
                 "Visa support: no", "No relocation or visa support.", "We do not provide visa support", "We do not provide immigration support.",
                 "Applicants who need visa sponsorship now or in the future should not apply.", "W2 only, no C2C, no H1B.", "Visa sponsorship available? No", "Visa sponsorship\nNo")
        for text in texts:
            self.assertEqual(W.sponsor_words(text, "US")["offer"], "no", text)
        self.all_are("out", self.ANY, "Berlin, Germany", texts, "No right to work in Germany yet, and it offers no sponsor")
        for text in ("Visa sponsorship: yes", "If you do not have a work permit, we sponsor your visa.", "We offer visa sponsorship, no prior experience needed."):
            self.assertEqual(W.sponsor_words(text, "US")["offer"], "yes", text)

    def test_right_to_work_asked(self):
        for where, text in (("Sydney, Australia", "You must have full working rights in Australia."), ("Sydney, Australia", "Must have Australian working rights."),
                            ("Berlin, Germany", "EU work permit is a must."), ("Berlin, Germany", "Eine gültige Arbeitserlaubnis für Deutschland ist erforderlich.")):
            self.all_are("out", self.ANY, where, (text,), "Asks for the right to work in")

    def test_languages(self):
        for text in ("FLUENT GERMAN REQUIRED", "german native speaker", "Sehr gute Deutschkenntnisse.", "Languages: German, English", "Je spreekt vloeiend Nederlands.", "JLPT N1."):
            self.all_are("out", self.ANY, "Dublin", (text,), "Asks for")
        for title in ("German Customer Support Agent", "SDR - Nordic languages: Swedish", "Nordic speaking SDR"):
            self.all_are("out", self.ANY, "Dublin", ("You sell our software.",), "Asks for", title)
        for text in ("Deutschkenntnisse von Vorteil.", "Languages: English, German (nice to have)", "Languages: English. German is a plus."):
            self.all_are("sent", self.ANY, "Dublin", (text,))

    def test_pay(self):
        who = {**self.ANY, "min_pay": {"amount": 32000, "currency": "EUR", "period": "year"}}
        self.all_are("sent", who, "Dublin", ("Gym membership (€480 per year)", "Bonus of up to €5,000 per year.", "Bonus of up to €20,000 per year.", "Phone and internet: €50 per month",
                                             "Save €20,000 a year on software with us."))
        self.all_are("out", who, "Dublin", ("Basic €30,000 + commission, OTE €45,000", "Salary: €7,000 a year"), "Pays up to EUR")
        self.assertEqual(W.pay_of("Basic €30,000 + commission, OTE €45,000", "IE")["high"], 30000)
        self.assertIsNone(W.pay_of("Salary €30,000+ depending on experience", "IE")["high"])

    def test_only_an_area(self):
        for places, where, visa in ((["Europe"], "Europe", "all"), (["Anywhere"], "Europe", "may_work"), (["Anywhere"], "APAC", "all"), (["GCC"], "GCC", "all"), (["Anywhere"], "EMEA", "all"), (["GCC"], "Gulf region", "all")):
            is_, got = self.fit({**self.ANY, "places": places, "visa": visa}, where, "We are not able to sponsor visas.")
            self.assertEqual(is_, "kept", got)
            self.assertRegex(got["why"], "^says only .*, not the country$")

    def test_a_short_text_is_no_posting(self):
        for jd in (".", "\u200b", "Enable JavaScript to view this page"):
            got = W.fits({"role": "AE", "location": "Remote, Ireland", "jd": jd}, self.HOME)
            self.assertEqual((got["ok"], got["send"]), (True, False), jd)
            self.assertIn("posting not read yet", got["marks"])
        self.assertTrue(W.fits({"role": "AE", "location": "Remote, Ireland", "jd": "You sell our software to small firms. " * 8}, self.HOME)["send"])

    def test_html_in_a_field(self):
        row = {"role": "AE", "location": "Remote, Ireland", "jd": "<p>Location: <b>Hybrid</b></p><p>You are 3&nbsp;days in the office</p>" + "<p>You sell our software.</p>" * 10}
        self.assertFalse(W.fits(row, self.HOME)["ok"])
        self.assertFalse(W.fits({**row, "jd": row["jd"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")}, self.HOME)["ok"])
        self.assertEqual(W.job_of({"role": "R&amp;D", "jd": "pay &lt; 5 and a < b"})["title"], "R&D")

    # ---- forms
    def ask(self, q, where="Dublin, Ireland", who=None):
        got = W.form_answer(q, {"title": "", "location": where, "text": "x"}, who or self.ANY)
        return got and got["answer"]

    def test_the_opposite_question(self):
        for q in ("Can you confirm that you do not require visa sponsorship now or in the future?", "I do not require sponsorship", "Can you confirm that you will not require sponsorship?",
                  "I do not need sponsorship to work in Ireland", "No sponsorship needed"):
            self.assertEqual(self.ask(q), "No", q)
            self.assertEqual(self.ask(q, who={**self.ANY, "rights": [{"cc": "IE", "may": True, "sponsor": False}]}), "Yes", q)
        for q in ("Is there any restriction on your right to work in the UK?", "Do you lack the right to work in the UK?", "I do not have the right to work in the UK",
                  "Are you unable to work in the UK without a permit?", "Do you not need sponsorship?", "I am not a US citizen", "Are you not willing to relocate?"):
            self.assertIsNone(self.ask(q, "London", {**self.ANY, "relocate": True}), q)
        said = [W.form_answer(q, W.job_of({"location": "Dublin, Ireland"}), PEOPLE["Omar"]) for q in ("I will not require sponsorship in Germany", "Are you authorised to work outside Ireland?", "Do you hold dual citizenship?")]
        self.assertEqual([(x["answer"], x["country"]) for x in said], [("No", "DE"), (None, ""), (None, "")])
        self.assertEqual(self.ask("Please note that we do not sponsor visas. Will you require sponsorship?"), "Yes")
        self.assertEqual(self.ask("Are you authorised to work in Ireland? If not, please tell us more."), "Yes")

    def test_limits_of_the_right(self):
        citizen = {**self.ANY, "rights": [{"cc": "EU", "may": True, "sponsor": False, "citizen": True}]}
        for q in ("Are there any restrictions on your right to work in Germany?", "Is your right to work time limited?", "Does your right to work have an expiry date?", "When does your visa expire?"):
            self.assertIsNone(self.ask(q, "Berlin, Germany", citizen), q)
        self.assertEqual(self.ask("Do you have an unrestricted right to work in Germany?", "Berlin, Germany", citizen), "Yes")

    def test_the_country_as_an_adjective(self):
        for q, cc in (("Do you hold a German work permit?", "DE"), ("Do you hold a Canadian work permit?", "CA"), ("Do you hold a valid Dutch work permit?", "NL"), ("Do you hold a Swiss work permit?", "CH"),
                      ("Do you have a Kenyan work permit?", "KE")):
            got = W.form_answer(q, {"title": "", "location": "Dublin, Ireland", "text": "x"}, self.ANY)
            self.assertEqual((got["country"], got["answer"]), (cc, "No"), q)
        self.assertIsNone(self.ask("Do you hold a Ruritanian work permit?"))
        self.assertEqual(self.ask("Do you hold a valid work permit?"), "Yes")

    WORDS = ("Do you have full working rights in Australia?", "Do you have a green card?", "Employment authorization", "Do you hold settled status?", "Are you authorized to work full time in the United States?",
             "Do you hold a British or EU passport?", "Do you have leave to remain in the UK?", "Can you legally accept a job in the US?", "Haben Sie eine Arbeitserlaubnis für Deutschland?",
             "Êtes-vous autorisé à travailler en France ?", "¿Tienes permiso de trabajo en España?", "Are you authorised to work in the UK?", "Do you hold an active security clearance?")

    def test_a_yes_that_was_there_already(self):
        berlin = {"title": "", "location": "New York, NY", "text": "x"}
        for q in self.WORDS:
            f = {"type": "radio", "group": q, "label": "Yes", "value": True, "options": ["Yes", "No"], "chosen": "Yes"}
            self.assertEqual(len(W.form_stops([f], berlin, self.ANY)), 1, q)
        for q in ("Do you have a valid passport?", "Are you able to work full time?", "What is your current status?", "Do you have experience with visa payments?", "Did you live in a green house?"):
            self.assertIsNone(W.form_answer(q, berlin, self.ANY), q)

    def test_only_true_and_false_count(self):
        for bad in ("false", "no", 1, None):
            who = {**self.ANY, "rights": [{"cc": "DE", "may": bad, "sponsor": "false"}, {"cc": "*", "may": True, "sponsor": False}]}
            self.assertIsNone(self.ask("Are you allowed to work in Germany?", "Berlin, Germany", who), bad)
        who = {**self.ANY, "rights": [{"cc": "DE", "may": True, "sponsor": "false", "citizen": "no"}]}
        self.assertIsNone(self.ask("Do you need sponsorship?", "Berlin, Germany", who))
        self.assertIsNone(self.ask("Are you a German citizen?", "Berlin, Germany", who))


class Settings(Case):
    def test_another_plan(self):
        """me(plan=): the settings of the person with a plan that is not in the files, old or new."""
        self.assertEqual((W.me(plan={"places": ["Austria"], "way": "remote"})["places"], W.me(plan={"places": ["Austria"], "way": "remote"})["way"]), (["Austria"], "remote"))
        self.assertEqual(W.me(plan={"locations": ["Remote (Germany)"], "remote_ok": True})["way"], "remote")
        self.assertEqual(W.me(plan={"places": ["Austria"]})["rights"], W.me()["rights"])

    def test_settle(self):
        for c in DATA["settle"]:
            with self.subTest(c["saved"]):
                before = json.dumps(c["saved"])
                got = W.settle(c["saved"], c["home"])
                self.assertEqual(json.dumps(c["saved"]), before)          # the saved one is not touched
                if c.get("same"):
                    self.assertEqual(got, c["saved"])
                    continue
                self.assertEqual((got.get("places"), got["way"]), (c["places"], c["way"]))
                if c["places"] is None:
                    continue
                if c.get("back"):
                    self.assertEqual(W.old_fields(got["places"], got["way"], c["home"]), {k: c["saved"][k] for k in ("locations", "remote_ok")})
                self.assertEqual(W.settle({**got, **W.old_with(got, c["home"])}, c["home"])["places"], c["places"])  # saved and read again

    def test_a_saved_plan_with_only_remote_ok(self):
        """What was saved long ago as one switch does not take away the places of the profile."""
        file = at("profile", "candidate.json")
        with open(file, encoding="utf-8") as f:
            was = json.load(f)
        self.addCleanup(lambda: (C.write_json(file, was), P._cache.clear()))
        C.write_json(file, {**was, "schedule": {"locations": ["Dublin"], "remote_ok": True}})
        P._cache.clear()
        C.write_json(at("schedule.json"), {"remote_ok": False, "daily_target": 3})
        plan = RS.effective()[0]
        job = lambda where: RS.job_ok({"role": "Account Executive", "location": where}, plan)[0]
        self.assertEqual([job(x) for x in ("Dublin", "Cork, Ireland", "Remote, Ireland")], [True, False, False], plan)

    def test_there_and_back(self):
        for home in ("Dublin, Ireland", "Leeds, United Kingdom", "Toronto, ON", "Austin, TX", "Tbilisi, Georgia"):
            for places in ([], [home], [home, "Germany"], ["Europe"], ["Germany", "Paris, France"], ["Anywhere"], [W._land(W.place_of(home)[0]["cc"])]):
                for way in ("any", "onsite", "remote"):
                    doc = {"places": places, "way": way}
                    self.assertEqual({k: W.settle({**doc, **W.old_with(doc, home)}, home)[k] for k in doc}, doc, home)

    def test_old_fields(self):
        for c in DATA["old_fields"]:
            self.assertEqual(W.old_fields(c["places"], c["way"], c["home"]), {k: c[k] for k in ("locations", "remote_ok")}, c)

    def test_shape(self):
        ok = {"places": ["Berlin, Germany", "Europe", "Georgia (country)"], "way": "remote", "remote_from": ["Ireland"], "visa": "sponsor", "languages": ["German", "Deutsch"],
              "min_pay": {"amount": 32000, "currency": "EUR", "period": "year"}, "old_was": {"locations": [], "remote_ok": True}}
        self.assertEqual((P.schedule_problems(ok), P.schedule_problems(P.SCHEDULE_DEFAULT)), ([], []))
        self.assertLessEqual(set(ok), set(RS.normalise(ok)))
        for bad, words in (({"places": ["Georgia"]}, "Georgia, US or Georgia"), ({"places": ["Ennis"] * 13}, "12 is the most"), ({"places": "Berlin"}, "list"), ({"places": ["Birr"]}, "country"),
                           ({"remote_from": ["Berlin, Germany"]}, "not a country"), ({"way": "home"}, "any, onsite, remote"), ({"visa": "x"}, "may_work"), ({"languages": ["Klingon"]}, "not known"),
                           ({"min_pay": {"amount": "5"}}, "min_pay"), ({"min_pay": 5}, "min_pay"), ({"old_was": 1}, "programs only")):
            self.assertRegex("; ".join(P.schedule_problems(bad)), words, bad)
        for several in ("Berlin, Munich", "Berlin, Germany, Austria"):        # a comma does not part two places
            self.assertIn("semicolon", "; ".join(P.schedule_problems({"places": [several]})), several)
        self.assertEqual(W.rights_problems(PEOPLE["Omar"]["rights"]), [])
        for bad in ({"cc": "XX", "may": True}, {"cc": "IE"}, {"cc": "IE", "may": "yes"}, {"cc": "IE", "may": True, "note": "x" * 201}, "IE"):
            self.assertTrue(W.rights_problems([bad]), bad)
        self.assertTrue(W.rights_problems([{"cc": "IE", "may": True}] * 2))

    def test_command_line_values(self):
        for key, text, want in (("places", "Berlin, Germany; austria", ["Berlin, Germany", "Austria"]), ("remote_from", "Ireland", ["Ireland"]), ("languages", "Deutsch, English", ["German", "English"]),
                                ("min_pay", "32000 EUR year", {"amount": 32000, "currency": "EUR", "period": "year"}), ("min_pay", "0", {"amount": 0, "currency": "EUR", "period": "year"}),
                                ("min_pay", "45.000 EUR", {"amount": 45000, "currency": "EUR", "period": "year"}), ("min_pay", "45k EUR", {"amount": 45000, "currency": "EUR", "period": "year"}),
                                ("min_pay", "17.50 EUR hour", {"amount": 17.5, "currency": "EUR", "period": "hour"}), ("min_pay", "", None), ("places", "", []), ("way", "remote", "remote"), ("locations", "Dublin, Cork", ["Dublin", "Cork"])):
            self.assertEqual(clients._schedule_value(key, text), want, (key, text))
        with self.assertRaises(ws.WsError):
            clients._schedule_value("min_pay", "a lot")

    def test_settings_of_the_page(self):
        C.save("profile", {"rights": [{"cc": "DE", "may": True}], "relocate": True})
        self.assertEqual(C.problems(), [])
        C._memo.clear()
        got = W.me()
        self.assertEqual((got["rights"], got["relocate"]), ([{"cc": "DE", "may": True}], True))
        for part, bad in (("profile", {"rights": [{"cc": "Germany", "may": True}]}), ("resume", {"page": "A5"}), ("layout", {"views": "board"})):
            C.save(part, bad)
            C._memo.clear()
            self.assertTrue(C.problems(), bad)
            C.save(part, None)
        C._memo.clear()
        C.save("layout", {"views": ["list", "board"], "kpis": {"order": ["offer"]}})
        self.assertEqual(C.problems(), [])


class Me(Case):
    def me(self, change=None, plan=None, cid="nora"):
        home = self.client(cid)
        with open(home("profile", "candidate.json"), encoding="utf-8") as f:
            c = {k: v for k, v in json.load(f).items() if not (change and k in change and change[k] is None)}
        C.write_json(home("profile", "candidate.json"), {**c, **{k: v for k, v in (change or {}).items() if v is not None}})
        if plan:
            C.write_json(ws.path("data", "settings", "schedule.json"), plan)
        P._cache.clear()
        return W.me(cid)

    def test_owner(self):
        self.env(APPLYJET_PROFILE=os.path.join(ROOT, "profile.example"))
        got = W.me()
        self.assertEqual(set(got), {"home", "places", "way", "remote_from", "visa", "languages", "min_pay", "rights", "relocate", "answers", "page"})
        self.assertEqual([(x["cc"], x["may"], x["sponsor"], x["citizen"]) for x in got["rights"]], [("IE", True, False, False), ("GB", True, False, False), ("*", False, True, False)])
        self.assertEqual((got["home"], got["places"], got["way"], got["remote_from"], got["visa"], got["languages"], got["relocate"], got["page"]),
                         ("Dublin, Ireland", ["Dublin, Ireland"], "any", ["Ireland"], "all", ["English"], False, "auto"))
        self.assertEqual(got["min_pay"], {"amount": 45000, "currency": "EUR", "period": "year"})

    def test_a_client_has_only_their_own(self):
        got = self.me({"rights": None, "form_answers": {}, "min_salary": None, "languages": None})
        self.assertEqual((got["rights"], got["relocate"], got["min_pay"], got["home"], got["languages"]), ([], False, None, "Cork, Ireland", ["English"]))
        self.assertIsNone(W.may_work("IE", got))
        for q in ("Are you authorised to work in Ireland?", "Are you authorised to work in India?", "Are you an Indian citizen?"):
            self.assertIsNone(W.form_answer(q, {"title": "", "location": "Cork", "text": "x"}, got)["answer"], q)
        fit = W.fits({"title": "", "location": "Cork", "text": "You sell."}, got)
        self.assertEqual((fit["ok"], fit["send"], fit["why"]), (True, False, "right to work in Ireland not noted"))

    def test_two_old_answers_are_one_line(self):
        answers = {"Holds a visa, even without sponsorship": "No", "Authorised to work in Ireland": "Yes (Stamp 4)", "Requires sponsorship now or in future": "No"}
        got = self.me({"rights": [], "form_answers": answers})
        self.assertEqual(got["rights"], [{"cc": "IE", "may": True, "sponsor": False, "citizen": False, "note": ""}])
        self.assertIsNone(W.may_work("DE", got))
        for a, want in (({"Authorised to work in Ireland": "Yes"}, None), ({"Authorised to work in Germany": "Yes"}, []), ({"Requires sponsorship": "No"}, [])):
            line = W.rights_of([], a, "Cork, Ireland")
            self.assertEqual(line[0]["sponsor"] if line and want is None else line, want)
        self.assertEqual(W.rights_of([{"cc": "DE", "may": True}], answers, "Cork, Ireland"), [{"cc": "DE", "may": True}])

    def test_plan_of_a_client(self):
        plan = {"places": ["Germany"], "way": "remote", "min_pay": {"amount": 0, "currency": "EUR", "period": "year"}, "languages": ["Irish"], "remote_from": ["Spain"], "visa": "may_work"}
        got = self.me(plan={**plan, **W.old_with(plan, "Cork, Ireland")})
        self.assertEqual({k: got[k] for k in plan}, {**plan, "min_pay": None})

    def test_old_plan_of_a_client(self):
        got = self.me(plan={"locations": ["Cork", "Remote (Ireland)", "Hybrid"], "remote_ok": False})
        self.assertEqual((got["places"], got["way"]), (["Cork, Ireland"], "onsite"))
        got = W.settle(RS.normalise({**P.SCHEDULE_DEFAULT, "locations": ["Cork"]}), "Cork, Ireland")     # laid over the start values
        self.assertEqual((got["places"], got["way"]), (["Cork, Ireland"], "any"))

    def test_the_note_stays_with_the_person(self):
        rights = [{"cc": "IE", "may": True, "sponsor": True, "citizen": False, "note": SECRET}, {"cc": "*", "may": False, "sponsor": True, "citizen": False, "note": SECRET}]
        home = self.me({"rights": rights})
        self.assertEqual(home["rights"][0]["note"], SECRET)
        out = []
        for where in ("Cork", "Berlin, Germany", "Remote", "Georgia"):
            for text in ("You sell.", "We cannot sponsor visas.", "EU citizens only.", ""):
                x = {"title": "AE", "location": where, "text": text}
                out += [W.fits(x, home), W.fits_place(x, home), W.paper(x, home), W.relocates(x, home)]
                for q in ("Are you authorised to work in Ireland?", "Do you need sponsorship?", "Permanent right to work in Germany?", "Are you an Irish citizen?"):
                    out += [W.form_answer(q, x, home), W.form_stops([{"type": "text", "label": q, "value": "Maybe"}], x, home)]
        out += [W.search_at(home), *map(W.show_rights, home["rights"])]
        tracker.save({"a": {"company": "A", "role": "AE", "location": "Berlin, Germany", "status": "shortlisted", "jd": "You sell."}})
        for argv in (["me"], ["me", "--json"], ["check", "--id", "a"], ["check", "--id", "a", "--json"], ["form", "--id", "a", "Do you need sponsorship?"], ["place", "Berlin"]):
            code, text = self.run_tool(W.main, *argv)
            out.append(text + self.err)
        self.assertNotIn(SECRET, json.dumps(out, ensure_ascii=False))
        self.assertIn("needs a sponsor", out[-6])


class CommandLine(Case):
    def setUp(self):
        super().setUp()
        self.client()
        C.write_json(ws.path("data", "settings", "schedule.json"), {"places": ["Cork, Ireland", "Germany"], "way": "any", **W.old_with({"places": ["Cork, Ireland", "Germany"]}, "Cork, Ireland")})
        os.makedirs(ws.path("jobs"), exist_ok=True)
        with open(ws.path("jobs", "jd_b.txt"), "w", encoding="utf-8") as f:
            f.write("You sell our software. EU citizens only.")
        tracker.save({"a": {"company": "A", "role": "AE", "location": "Cork", "status": "shortlisted", "jd": "You sell our software."},
                      "b": {"company": "B", "role": "AE", "location": "Berlin, Germany", "status": "shortlisted", "jd_file": "jobs/jd_b.txt"},
                      "c": {"company": "C", "role": "AE", "location": "Cork", "status": "shortlisted"}, "d": {"company": "D", "role": "AE", "location": "Paris", "status": "shortlisted"}})

    def test_check(self):
        for i, send, code, words in (("b", 0, 1, "LEFT OUT: Asks for EU citizenship"), ("c", 0, 0, "FOR THE PERSON: "), ("c", 1, 1, "posting not read yet"), ("d", 0, 1, "Paris, France is not a chosen place")):
            got, text = self.run_tool(W.main, "check", "--id", i, *["--send"] * send)
            self.assertEqual(got, code, text)
            self.assertIn(words, text)
            self.assertIn("Paper: A4", text)
        code, text = self.run_tool(W.main, "check", "--id", "a", "--json")
        self.assertLessEqual({"ok", "send", "why", "marks", "way", "remote_in", "works_in", "paper", "relocation"}, set(json.loads(text)))
        with self.assertRaises(ws.WsError):
            W.main(["check", "--id", "zzz"])

    def test_place_and_form(self):
        self.assertEqual(self.run_tool(W.main, "place", "Berlin, DE")[1].strip(), "Berlin, Germany")
        self.assertEqual(self.run_tool(W.main, "place", "Newcastle")[1].strip(), "not clear: Newcastle upon Tyne, United Kingdom or Newcastle, Australia")
        self.assertEqual(self.run_tool(W.main, "place", "Various")[1].strip(), "no place is stated")
        self.assertEqual(json.loads(self.run_tool(W.main, "place", "Cork", "--json")[1])["places"][0]["cc"], "IE")
        self.assertIsNone(json.loads(self.run_tool(W.main, "form", "--id", "b", "Are you allowed to work in Germany?", "--json")[1])["answer"])
        self.assertIn("something else", self.run_tool(W.main, "form", "--id", "a", "What is your favourite colour?")[1])


if __name__ == "__main__":
    unittest.main()

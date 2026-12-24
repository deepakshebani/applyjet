"""Tests of the resume and letter format: tools/docstyle.py with the two Word builders, and the same numbers in the dashboard.

  python tests/test_format.py [-v]

APPLYJET_PAGE_JS = another folder with the dashboard's js files, to compare the numbers with that version.
"""
import json, os, re, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PAGE_JS = os.environ.get("APPLYJET_PAGE_JS")  # read before fakes.py clears the environment
from fakes import C, ROOT, Case, at  # noqa: E402
import docx  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
import ats_hound  # noqa: E402
import docstyle  # noqa: E402
import guard  # noqa: E402
import keyword_score  # noqa: E402
import letter2docx  # noqa: E402
import md2docx_v7  # noqa: E402
import resume_audit  # noqa: E402
import world  # noqa: E402

PAGE = os.path.join(PAGE_JS or os.path.join(ROOT, "web", "src", "js"), "36_md_docx.js")
MD = """# OLD HEADLINE

## Professional Summary

Sells software to **small shops** in Dublin.

## Key Skills

- **Sales:** discovery calls, demos

## Work Experience

**Sales Adviser**
Acme | Dublin, Ireland | May 2023 – Present

- Sold 40 plans a month.
- Trained two people.

## Selected Projects

- A shop finder

## Education & Certifications

- BSc in Business | Eastwall University | 2022

## Volunteering

- Food bank, Saturdays

## Key Optimizations Summary

- only a note
"""
LETTER = "Nora Byrne\nDublin, Ireland\n\n20 December 2026\n\nDear Hiring Team,\n\nI sell\nsoftware.\n\nBest regards,\nNora Byrne\n"


class FormatCase(Case):
    def setUp(self):
        super().setUp()
        for d in ("resumes", "resumes_md"):
            os.makedirs(at(d), exist_ok=True)
        for name, text in (("Acme_v8.md", MD), ("Acme_AE_CoverLetter.md", LETTER)):
            with open(at("resumes_md", name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        self.patch(C, "home", lambda *p: at(*p))  # the files of this test go to the temporary folder

    def patch(self, *a):
        p = mock.patch.object(*a)
        p.start()
        self.addCleanup(p.stop)

    def resume(self, code="ACM", **k):
        self.path, _ = md2docx_v7.build("Acme_v8", code, **k)
        return docx.Document(self.path)

    def letter(self, **k):
        self.path = letter2docx.build(at("resumes_md", "Acme_AE_CoverLetter.md"), "ACM", **k)
        return docx.Document(self.path)

    def heads(self, d):
        size = docx.shared.Pt(docstyle.spec().size["h"])
        return [p.text for p in d.paragraphs[2:] if p.runs and p.runs[0].bold and p.runs[0].font.size == size and p.style.name == "Normal"]


cm = lambda x: round(x.cm, 2)
pt = lambda p: p.runs[0].font.size.pt


class Standard(FormatCase):
    """With nothing changed the files are as they always were (the comparison with 228 real files was done by hand)."""

    def test_resume(self):
        d = self.resume()
        s, P = d.sections[0], d.paragraphs
        self.assertEqual(os.path.basename(self.path), "Nora-Byrne-ACM.docx")
        self.assertEqual([cm(x) for x in (s.page_width, s.page_height, s.top_margin, s.bottom_margin, s.left_margin, s.right_margin)], [21.0, 29.7, 1.5, 1.5, 1.7, 1.7])
        self.assertEqual((P[0].text, pt(P[0]), P[1].text, pt(P[1])), ("NORA BYRNE", 20, "Dublin, Ireland  |  +353 1 555 0100  |  nora@example.com  |  linkedin.com/in/example  |  example.com", 9.5))
        self.assertEqual(self.heads(d), ["PROFESSIONAL SUMMARY", "KEY SKILLS", "WORK EXPERIENCE", "SELECTED PROJECTS", "EDUCATION & CERTIFICATIONS", "VOLUNTEERING"])
        self.assertEqual((d.styles["Normal"].font.name, d.styles["Normal"].font.size.pt, d.styles["Normal"].paragraph_format.line_spacing), ("Calibri", 10.5, None))
        text = "\n".join(p.text for p in P)
        self.assertIn("Acme  |  Dublin, Ireland\tMay 2023 – Present", text)
        for gone in ("OLD HEADLINE", "only a note", "Optimizations"):
            self.assertNotIn(gone, text)
        self.assertEqual((d.core_properties.author, d.core_properties.title), ("Nora Byrne", "Resume - Nora Byrne"))

    def test_letter(self):
        d = self.letter()
        s = d.sections[0]
        self.assertEqual(os.path.basename(self.path), "Nora-Byrne-Letter-ACM.docx")
        self.assertEqual([cm(x) for x in (s.page_width, s.page_height, s.top_margin, s.left_margin)], [21.0, 29.7, 2.2, 2.4])
        self.assertEqual((d.styles["Normal"].font.name, d.styles["Normal"].font.size.pt), ("Calibri", 11))
        self.assertEqual([p.text for p in d.paragraphs], ["Nora Byrne\nDublin, Ireland", "20 December 2026", "Dear Hiring Team,", "I sell software.", "Best regards,\nNora Byrne"])
        self.assertEqual(cm(self.letter(page="Letter").sections[0].page_width), 21.59)


class ByJob(FormatCase):
    """The paper and "Open to relocation" follow the job: tools/world.py says it, the builders do it."""
    JOBS = {"Berlin, Germany": "A4", "New York, NY": "Letter", "Toronto, ON": "Letter", "Dublin, Ireland": "A4", "": "A4"}

    def test_paper(self):
        for place, want in self.JOBS.items():
            job = {"title": "Sales Rep", "location": place, "text": ""}
            page = world.paper(job, world.me())
            for d in (self.resume(page=page), self.letter(page=page)):
                self.assertEqual((page, (cm(d.sections[0].page_width), round(d.sections[0].page_height.cm, 2))), (want, docstyle.PAPER[want]), place)
        self.assertEqual((cm(self.resume().sections[0].page_width), cm(self.letter().sections[0].page_width)), (21.0, 21.0))

    def test_paper_picked_by_hand_counts_for_every_job(self):
        for hand in ("Letter", "A4"):
            C.put("resume.page", hand)
            self.assertEqual({world.paper({"title": "Rep", "location": x, "text": ""}, world.me()) for x in self.JOBS}, {hand})
            self.assertEqual(cm(self.letter().sections[0].page_width), docstyle.PAPER[hand][0])

    def test_applyjet_says_it_to_the_builders(self):
        import applyjet
        me = {**world.me(), "relocate": True}
        with mock.patch.object(world, "me", lambda client="": me):
            said = {x: applyjet.for_names({"company": "Acme", "role": "Rep", "location": x})[4:] for x in ("Boston, MA", "Berlin, Germany", "Dublin, Ireland", "Remote, Germany")}
        self.assertEqual(said, {"Boston, MA": ["--page", "Letter", "--relocate"], "Berlin, Germany": ["--page", "A4", "--relocate"],
                                "Dublin, Ireland": ["--page", "A4"], "Remote, Germany": ["--page", "A4"]})
        self.assertEqual(applyjet.for_names({}), [])

    def test_a_private_note_stops_the_papers(self):
        """A note of "Right to work" is for the person only: also in the owner's own resume and letter."""
        import applyjet
        path = at("note.docx")
        for text, want in (("Sold software in Dublin.", "PASS"), ("May stay with the family permit until 2028.", "FAIL"), ("Holds a green card.", "FAIL")):
            d = docx.Document(); d.add_paragraph(text); d.save(path)
            with mock.patch.object(world, "me", lambda client="": {"rights": [{"cc": "IE", "may": True, "note": "family permit until 2028"}]}):
                self.assertEqual(applyjet.gate_clean(path, "")[0], want, text)
                self.assertEqual(bool(applyjet.private_words(text)), want == "FAIL", text)

    def test_open_to_relocation(self):
        say = lambda place: world.relocates({"title": "Rep", "location": place, "text": ""}, world.me())
        self.assertFalse(say("Berlin, Germany"))  # it is off at the start
        C.put("profile.relocate", True)
        self.assertEqual([say(x) for x in ("Berlin, Germany", "Cork, Ireland", "Remote (Germany)", "")], [True, False, False, False])
        line = "Dublin, Ireland  |  +353 1 555 0100  |  nora@example.com  |  linkedin.com/in/example  |  example.com"
        self.assertEqual([self.resume(relocate=x).paragraphs[1].text for x in (False, True)], [line, line + "  |  Open to relocation"])
        C.put("resume.contact", ["email", "city"])
        C.put("resume.contact_sep", " · ")
        self.assertEqual(self.resume(relocate=True).paragraphs[1].text, "nora@example.com · Dublin, Ireland · Open to relocation")
        self.assertFalse(guard.permission_in(docstyle.contact_line(True)))

    def test_command_line(self):
        code, out = self.run_tool(md2docx_v7.main, "Acme_v8", "ACM", "--page", "Letter", "--relocate")
        d = docx.Document(at("resumes", "Nora-Byrne-ACM.docx"))
        self.assertEqual((code, cm(d.sections[0].page_width), d.paragraphs[1].text.endswith("Open to relocation")), (0, 21.59, True), out)
        self.patch(C, "find", lambda p: at("resumes_md", p))
        self.assertEqual(self.run_tool(letter2docx.main, "Acme_AE_CoverLetter.md", "ACM", "--page", "Letter", "--relocate")[0], 0)
        d = docx.Document(at("resumes", "Nora-Byrne-Letter-ACM.docx"))
        self.assertEqual((cm(d.sections[0].page_width), "relocation" in "".join(p.text for p in d.paragraphs)), (21.59, False))


class Words(Case):
    """Permission, places and thin resumes: no country is taken for granted."""

    def test_permission_of_any_country(self):
        for say in ("Stamp 4", "US citizen", "U.S. citizen", "Indian citizen", "German passport", "UAE national, in Dubai", "citizen of New Zealand", "Green card holder",
                    "settled status", "Canadian permanent resident", "H-1B", "No visa needed", "authorised to work in Germany", "EU Blue Card", "residence permit",
                    "Fully authorised to live and work in Ireland", "I will need a sponsor in Germany", "full working rights in Australia", "ILR", "Stamp-4", "US person", "PR holder in Singapore",
                    "Critical Skills permit", "Holds an employment pass", "Employment pass", "Arbeitserlaubnis vorhanden", "Permis de travail"):
            self.assertTrue(guard.permission_in("Sells software. " + say), say)
        for say in ("Canadian National Railway", "American National Bank", "Canadian national and local accounts", "US national campaigns", "good corporate citizen", "senior citizen care",
                    "sponsored products", "EUR 5,000 of sponsorship for an event", "Open to relocation", "Citizens Information", "advisable",
                    "Trained US personnel", "Free to work in teams", "Found a sponsor for the event", "Wrote PR for holders of a card", "Entitled to a bonus"):
            self.assertEqual(guard.permission_in("Sells software. " + say), "", say)

    def test_private_note(self):
        C.write_json(at("config.json"), {"profile": {"rights": [{"cc": "DE", "may": False, "sponsor": True, "citizen": False, "note": "Asked the consulate, answer in May"}]}})
        C._memo.clear()
        self.assertEqual(guard.notes_in("I asked the consulate, answer in May."), ["Asked the consulate, answer in May"])
        self.assertEqual(guard.notes_in("Asked the customers in May."), [])
        for note, there in (("Asylum", True), ("Spouse visa", True), ("Germany", False), ("yes", False), ("Ask later", False), ("Software", False)):  # Software stands in facts.md
            C.write_json(at("config.json"), {"profile": {"rights": [{"cc": "DE", "may": False, "sponsor": True, "citizen": False, "note": note}]}})
            C._memo.clear()
            self.assertEqual(guard.notes_in(f"Managed accounts. {note}: Germany, yes, software. Ask later."), [note] if there else [], note)

    def test_place_words(self):
        self.assertEqual(keyword_score.job_place("Sales Rep\nAcme | Munich, Germany (hybrid)\nSource: x"), " Munich, Germany (hybrid)")
        self.assertEqual(keyword_score.job_place("Sales Rep\n\nLocation: Austin, TX\n"), "Austin, TX")
        got = keyword_score.extract("Sales Rep\nLocation: Munich, Germany\n" + "Munich Germany Dublin Ireland logistics " * 4)
        self.assertEqual([w for w in got if w in ("munich", "germany", "dublin", "ireland", "logistics")], ["logistics"])

    def test_audit(self):
        md = at("Audit_v8.md")
        with open(md, "w", encoding="utf-8") as f:
            f.write("## Professional Summary\n\nSells software.\n\n## Work Experience\n\n**Sales Adviser**\nAcme | Dublin, Ireland | May 2023 – Present\n- Sold 40 plans.\n")
        for place, want in (("Munich, Germany", "two pages is normal"), ("Austin, TX", "one or two pages are normal"), ("Dublin, Ireland", "two pages is normal")):
            town = place.split(",")[0]
            r = resume_audit.audit(md, f"Sales Adviser {town}\nLocation: {place}\nWe sell.", f"Sales Adviser {town}", at("profile", "facts.md"))
            said = " ".join(r["fixes"])
            self.assertIn(want, said, place)
            self.assertNotIn("Use the JD title words", said, place)
        with open(md, "a", encoding="utf-8") as f:
            f.write("- Green card holder.\n")
        self.assertTrue(any("visa or work permission" in x for x in resume_audit.audit(md, "Sales Adviser", "", at("profile", "facts.md"))["red_flags"]))

    def test_own_town(self):
        where = lambda text, home: dict((n, ok) for n, ok, _ in ats_hound.completeness(text, home)[1])["Location"]
        self.assertEqual([where("Berlin | nora@example.com", x) for x in ("Berlin, Germany", "Dublin, Ireland", "")], [True, False, False])


class Changed(FormatCase):
    def test_templates(self):
        for name, font, sizes, margins, left, caps, line in (("modern", "Arial", [20, 9, 12, 10.5], [1.5, 1.8], True, False, None), ("compact", "Calibri", [16, 9, 11, 10.5], [1.2, 1.4], False, True, 1.0)):
            C.put("resume.template", name)
            d = self.resume()
            s, P = d.sections[0], d.paragraphs
            job = next(p for p in P if p.text == "Sales Adviser")
            head = P[2]
            self.assertEqual(([pt(P[0]), pt(P[1]), pt(head), pt(job)], d.styles["Normal"].font.name, [cm(s.top_margin), cm(s.left_margin)]), (sizes, font, margins))
            self.assertEqual((P[0].alignment is None, head.text), (left, "PROFESSIONAL SUMMARY" if caps else "Professional Summary"))
            self.assertEqual(d.styles["Normal"].paragraph_format.line_spacing, line)
            self.assertEqual(cm(self.letter().sections[0].page_width), 21.0)
        C.put("resume.template", "classic")
        self.assertEqual(C.saved(), {})

    def test_paper_colour_line_and_space(self):
        for k, v in (("page", "Letter"), ("heading_line", False), ("color", "1f4e79"), ("space", "airy"), ("size.body", 11), ("margin.side", 2.5)):
            C.put("resume." + k, v)
        d = self.resume()
        head, bullet = d.paragraphs[2], next(p for p in d.paragraphs if p.style.name == "List Bullet")
        self.assertEqual((cm(d.sections[0].page_width), cm(d.sections[0].left_margin)), (21.59, 2.5))
        self.assertEqual((str(head.runs[0].font.color.rgb), head._p.pPr.find(qn("w:pBdr"))), ("1F4E79", None))
        self.assertEqual((round(head.paragraph_format.space_before.pt, 1), pt(bullet), d.styles["Normal"].paragraph_format.line_spacing), (11.2, 11, 1.3))
        self.assertEqual(self.letter().styles["Normal"].font.size.pt, 11.5)

    def test_sections(self):
        S = C.get("resume.sections")
        by = {s["k"]: dict(s) for s in S}
        by["projects"]["on"], by["experience"]["l"] = False, "Work History"
        C.save("resume", {"sections": [by[k] for k in ("experience", "summary", "education", "certifications", "skills", "projects")]})
        self.assertEqual(self.heads(self.resume()), ["WORK HISTORY", "PROFESSIONAL SUMMARY", "EDUCATION & CERTIFICATIONS", "KEY SKILLS", "VOLUNTEERING"])
        by["education"]["on"] = False  # the heading has both: it stays while one of them is on
        C.save("resume", {"sections": list(by.values())})
        self.assertIn("EDUCATION & CERTIFICATIONS", self.heads(self.resume()))
        by["certifications"]["on"] = False
        C.save("resume", {"sections": list(by.values())})
        self.assertNotIn("EDUCATION & CERTIFICATIONS", self.heads(self.resume()))

    def test_name_and_contact_line(self):
        C.put("resume.contact", ["email", "city", "phone"])
        C.put("resume.contact_sep", " · ")
        C.put("profile.name", "Nora O'Brien")
        d = self.resume()
        self.assertEqual([p.text for p in d.paragraphs[:2]], ["NORA O'BRIEN", "nora@example.com · Dublin, Ireland · +353 1 555 0100"])
        self.assertEqual((d.core_properties.author, os.path.basename(self.path)), ("Nora O'Brien", "Nora-Byrne-ACM.docx"))

    def test_file_names(self):
        name = lambda *a: docstyle.file_name(*a)
        for pattern, args, want in (
                ("{name}-{company}-{role}", ("MH-SDR", "MintHaven (UK)", "Sales Development Rep"), "Nora-Byrne-MintHaven-UK-Sales-Development-Rep.docx"),
                ("{company} {date}", ("MH-SDR", "Cédar & Söhne", ""), "Cedar-and-Sohne-SDR-2026-12-20.docx"),
                ("{name}_{code}_{role}", ("MH-SDR", "MintHaven", "Rep"), "Nora-Byrne-MH-Rep.docx"),
                ("CV {name}", ("MH", "MintHaven", "Rep"), "CV-Nora-Byrne-MH.docx"),  # never one name for all companies
                ("../{code}/..\\x", ("MH", "MintHaven", "Rep"), "MH-x.docx")):
            C.save("resume", {"file_name": pattern})
            self.assertEqual(name("resume", *args), want)
        C.save("resume", {"letter_name": "Letter {company}"})
        self.assertEqual((name("letter", "MH", "MintHaven", ""), name("resume", "MH", "MintHaven", "")), ("Letter-MintHaven.docx", "Nora-Byrne-MH.docx"))
        self.assertTrue(any("needs {code} or {company}" in p for p in C.problems({"resume": {**C.cfg("resume"), "file_name": "CV"}})))

    def test_bad_values_never_break_a_file(self):
        C.write_json(at("config.json"), {"resume": {"size": {"body": "big", "name": -4}, "margin": None, "page": "A0", "space": "x", "color": "red", "sections": "no", "font": ""}})
        d = self.resume()
        self.assertEqual((pt(d.paragraphs[0]), cm(d.sections[0].page_width), d.styles["Normal"].font.name, len(self.heads(d))), (20, 21.0, "Calibri", 6))

    def test_command(self):
        code, out = self.run_tool(docstyle.main)
        self.assertEqual(code, 0)
        self.assertIn("Resume   Calibri 10.5 pt, A4, margins 1.5 and 1.7 cm, lines 1.15", out)
        self.assertEqual(json.loads(self.run_tool(docstyle.main, "--json")[1])["files"]["letter"], "Nora-Byrne-Letter-ACM.docx")


class SameAsThePage(unittest.TestCase):
    """The dashboard makes Word files too, so its numbers must be the same."""

    def setUp(self):
        with open(PAGE, encoding="utf-8") as f:
            self.js = f.read()
        if "const TEMPLATES=" not in self.js:
            self.skipTest("this version of the page has no templates yet")

    def value(self, name):
        """The value of `const name=...;` in the page, as Python data."""
        text = re.search(r"const %s=(.+?);\n" % name, self.js, re.S)[1]
        text = re.sub(r'([{,]\s*)([A-Za-z_]\w*)\s*:', r'\1"\2":', text)
        return json.loads(re.sub(r"(?<![\d.])\.(\d)", r"0.\1", text))

    def test_numbers(self):
        self.assertEqual({k: tuple(v) for k, v in self.value("PAPER").items()}, docstyle.PAPER)
        self.assertEqual({k: tuple(v) for k, v in self.value("SPACE").items()}, docstyle.SPACE)
        self.assertEqual({k: tuple(v) for k, v in self.value("GAP").items()}, docstyle.GAP)
        self.assertIn("more=letter?%s:0" % str(docstyle.LETTER["margin"]).lstrip("0"), self.js)
        self.assertIn("z.lp=z.li+%s" % str(docstyle.LETTER["size"]).lstrip("0"), self.js)

    def test_templates(self):
        self.assertEqual({t["id"]: t["v"] for t in self.value("TEMPLATES")}, {t: docstyle.template(t) for t in docstyle.TEMPLATES})

    def test_words_of_the_sections(self):
        words = dict(re.findall(r"(\w+):/(.+?)/i", re.search(r"const WORDS=(.+?);\n", self.js)[1]))
        self.assertEqual(words, docstyle.WORDS)
        self.assertEqual(re.search(r"const STOP=/\^(.+?)/i", self.js)[1], docstyle.STOP.pattern)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""rights.py: the right to work, and every place where the page shows where a job is, with real clicks and typing.

  python web/test/rights.py                      build, then every part at 1280 and at 390
  python web/test/rights.py --no-build --w 390 --part list | old | private | client | apps | place | paper      one size, one part

list = Your profile > Right to work and its sheet, old = the two old standard answers, private = where the note may not go, client = a client's own
list and the hint in Clients, place = a corrected place, the list and the card Country, apps = filters, cards, drawer, Analytics and downloads, paper = paper and "Open to relocation" in the Word files.
The people are made up. The places themselves are checked by place_parity.py, the Word files against the tools by docx_parity.py.
"""
import argparse, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import build, session

ap = argparse.ArgumentParser()
ap.add_argument("--w", type=int, default=0)
ap.add_argument("--no-build", action="store_true")
ap.add_argument("--part", default="list,old,private,client,apps,place,paper")
A = ap.parse_args()
bad, at = [], ""
if not A.no_build:
    build()
EVERY = "Every other country"
SECRET = "Permit ends in May, tell nobody"


def ok(name, cond, x=""):
    print(("ok   " if cond else "FAIL ") + at + name + ("" if cond else "   " + str(x)[:600]))
    if not cond:
        bad.append(at + name)


class Page:
    def __init__(self, t):
        self.t, self.p = t, t.page

    def text(self, sel):
        return self.t.js("s=>{const e=document.querySelector(s);return e&&e.getClientRects().length?e.innerText.replace(/\\s+/g,' ').trim():''}", sel)

    def list(self, sel):
        return self.t.js("s=>[...document.querySelectorAll(s)].filter(e=>e.getClientRects().length).map(e=>e.innerText.replace(/\\s*\\n\\s*/g,': ').trim())", sel)

    def rows(self):
        return self.list('[data-act="rt-edit"].irow')

    def edit(self, cc):
        self.p.locator(f'[data-act="rt-edit"][data-arg="{cc}"]').click()
        self.t.wait(250)

    def country(self, text):
        self.p.locator("#rtC").fill("")
        self.p.locator("#rtC").press_sequentially(text)

    def sw(self, k, on):
        b = self.p.locator(f'#ajSheetB [data-chg="rt-sw"][data-arg="{k}"]')
        if b.is_checked() != on:
            b.click()

    def sws(self):
        return [self.p.locator(f'#ajSheetB [data-chg="rt-sw"][data-arg="{k}"]').is_checked() for k in ("may", "sponsor", "citizen")]

    def save(self):
        self.p.locator('[data-act="rt-save"]').click()
        self.t.wait(300)

    def shut(self):
        self.p.locator("#ajSheet [data-act=sheet-x]").first.click()
        self.t.wait(300)

    def err(self):
        return self.text("#rtE")

    def up(self):
        return self.t.js("document.querySelector('#ajSheet').classList.contains('on')")

    def undo(self):
        self.p.locator("#toasts button", has_text="Undo").last.click()
        self.t.wait(300)

    def value(self, sub):
        return self.text(f'[data-cust="profile"][data-cust-sub="{sub}"] .val')

    def wrote(self, end):
        w = [x for x in self.t.js("__writes.splice(0)") if x[1].endswith(end)]
        return w[-1] if w else None

    def finish(self):
        ok("nothing sideways", self.t.js("document.documentElement.scrollWidth<=innerWidth"))
        ok("no errors on the page", not self.t.errors(), self.t.errors())


def part_list(w):
    with session(w=w, rebuild=False) as t:
        s, p = Page(t), t.page
        t.go("set/profile")
        ok("the row stands directly above Standard answers", t.js("[...document.querySelectorAll('#v-set [data-cust=profile][data-cust-sub]')].map(b=>b.dataset.custSub).filter(Boolean)") == ["facts", "rules", "projects", "rights", "answers"])
        ok("its value names where they may work", s.value("rights") == "Ireland, United Kingdom", s.value("rights"))
        move = p.locator('[data-f="profile.relocate"]')
        ok("Open to relocation is off, under the contact details", not move.is_checked() and t.js("document.querySelector('[data-f=\"profile.relocate\"]').closest('.grp').querySelector('h3').textContent") == "Contact details")
        move.click(); t.wait(250); d = s.wrote("config/profile"); ok("the switch is saved", d and d[2].get("relocate") is True, d)
        p.locator('[data-f="profile.relocate"]').click(); t.wait(250); d = s.wrote("config/profile"); ok("off again = nothing changed", d and "relocate" not in (d[2] if len(d) > 2 else {}), d)
        p.locator('[data-cust-sub="rights"]').click(); t.wait(300)
        ok("the title", s.text("#custTitle") == "Right to work", s.text("#custTitle"))
        first = ["Ireland: May work there", "United Kingdom: May work there", EVERY + ": May not work there yet, needs a sponsor"]
        ok("one row for a line", s.rows() == first, s.rows())
        ok("the sentence below", "Forms get the answer for the country of the job. A country that is not noted is never answered with yes." in s.text("#custPage, .custpage, #v-set"), "")
        ok("nothing is written by looking", s.wrote("profile") is None)

        # the sheet: what is wrong with the country
        s.edit(""); ok("a new line: not allowed, needs a sponsor", s.sws() == [False, True, False] and s.text("#ajSheet h2") == "Add a country", s.sws())
        ok("no Remove for a new line", p.locator('[data-act="rt-del"]').count() == 0)
        s.save(); ok("empty box", s.err() == "Type a country first.", s.err())
        for typed, says in (("Atlantis", "That is not a country."), ("Berlin", "That is not a country."), ("Texas", "Write the country: United States."), ("ireland", "Ireland is already there."), ("Europe", "That is not a country.")):
            s.country(typed); s.save(); ok(f"{typed}: {says}", s.err() == says and s.up(), s.err())
        s.country("ger"); l = s.list("#rtS button"); ok("suggestions, countries only", l and l[0] == "Germany" and len(l) <= 6, l)
        h = t.js("Math.min(...[...document.querySelectorAll('#rtS button')].map(b=>b.getBoundingClientRect().height))"); ok("rows big enough to tap", h >= (44 if w < 861 else 32), h)
        s.country("eu"); l = s.list("#rtS button"); ok("the European Union is offered", l[:1] == ["European Union"], l)
        s.country("ire"); ok("a country that is there is not offered", "Ireland" not in s.list("#rtS button"), s.list("#rtS button"))
        s.country("ger"); p.locator("#rtS button", has_text="Germany").first.click(); t.wait(60)
        ok("a tap fills the box", p.locator("#rtC").input_value() == "Germany" and s.list("#rtS button") == [])
        s.sw("citizen", True); ok("a citizen may work there and needs no sponsor", s.sws() == [True, False, True], s.sws())
        s.sw("sponsor", True); ok("a sponsor: then no citizen", s.sws() == [True, True, False], s.sws())
        s.sw("sponsor", False); p.locator("#rtN").fill(SECRET); s.save()
        d = s.wrote("config/profile"); want = {"cc": "DE", "may": True, "sponsor": False, "citizen": False, "note": SECRET}
        ok("saved, before Every other country", d and [x["cc"] for x in d[2]["rights"]] == ["IE", "GB", "DE", "*"] and d[2]["rights"][2] == want, d)
        ok("the sheet is shut and the row is there", not s.up() and "Germany: May work there" in s.rows(), s.rows())
        ok("the note stands only in the sheet", SECRET not in t.js("document.querySelector('#v-set').innerText"))
        t.go("set/profile"); ok("more than two: a number", s.value("rights") == "3 countries", s.value("rights")); t.go("set/profile/rights")

        # change, all four texts, remove, undo
        s.edit("DE"); ok("the sheet shows the line", p.locator("#rtC").input_value() == "Germany" and p.locator("#rtN").input_value() == SECRET and s.sws() == [True, False, False], s.sws())
        for sw, says in (([True, True], "May work there, needs a sponsor later"), ([False, True], "May not work there yet, needs a sponsor"), ([False, False], "May not work there")):
            s.sw("may", sw[0]); s.sw("sponsor", sw[1]); s.save(); ok(says, "Germany: " + says in s.rows(), s.rows()); s.edit("DE")
        s.country("EEA"); s.save(); ok("a line can get another country", "EEA: May not work there" in s.rows() and not any(x.startswith("Germany") for x in s.rows()), s.rows())
        s.edit("EEA"); b = p.locator('[data-act="rt-del"]'); b.click(); ok("Remove asks once more", s.up() and "again" in b.inner_text(), b.inner_text()); b.click(); t.wait(300)
        ok("removed", s.rows() == first, s.rows()); s.undo(); ok("Undo brings it back", len(s.rows()) == 4, s.rows())
        s.wrote("x"); s.edit("*"); ok("Every other country opens too", p.locator("#rtC").input_value() == EVERY); s.p.locator('[data-act="rt-del"]').click(); s.p.locator('[data-act="rt-del"]').click(); t.wait(300)
        ok("without a line it is left to a person", s.rows()[-1] == EVERY + ": Not noted: left to a person", s.rows())
        s.edit("*"); s.country("every"); p.locator("#rtS button").first.click(); s.save(); d = s.wrote("config/profile"); ok("and can be noted again", d and d[2]["rights"][-1]["cc"] == "*", d)
        s.edit(""); s.country("Georgia"); s.save(); ok("Georgia is the country", any(x.startswith("Georgia") for x in s.rows()) and t.js("cfg('profile').rights.some(x=>x.cc==='GE')"), s.rows())
        s.edit("GE"); ok("and its name reads back", p.locator("#rtC").input_value().startswith("Georgia")); s.save(); ok("saved without a complaint", not s.up(), s.err())
        s.shut() if s.up() else None
        s.edit("GB"); p.keyboard.press("Escape"); t.wait(300); ok("Escape shuts it", not s.up())

        # sixty lines
        t.js("cfgSet('profile',{rights:Object.keys(World.LANDS).filter(c=>c!=='DE').slice(0,60).map(cc=>({cc,may:false,sponsor:true,citizen:false,note:''}))})"); t.wait(200)
        ok("a long list shows 20", len(s.rows()) == 21, len(s.rows())); s.edit(""); s.country("Germany"); s.save(); ok("60 is the most", s.err() == "60 countries is the most.", s.err()); s.shut()
        s.finish()


def part_old(w):
    """the answers of before are read as one line for the home country, until it has a line"""
    old = [{"q": "Authorised to work in Ireland (now)", "a": "Yes (own permission)"}, {"q": "Notice period", "a": "4 weeks"}, {"q": "Requires sponsorship now or later", "a": "Yes"}, {"q": "Would you need sponsorship later?", "a": "No"}]
    with session(w=w, rebuild=False) as t:
        s, p = Page(t), t.page
        t.js("""l=>claude.use('db').then(d=>d.doc('workflow/answers').update({items:l})).then(()=>cfgSet('profile',{rights:[]}))""", old); t.wait(400); t.js("__writes.splice(0)")
        t.go("set/profile"); ok("the home country by its old answers", s.value("rights") == "Ireland" and s.value("answers") == "4 items", [s.value("rights"), s.value("answers")])
        t.go("set/profile/rights"); ok("one line, and Every other country not noted", s.rows() == ["Ireland: May work there, needs a sponsor later", EVERY + ": Not noted: left to a person"], s.rows())
        ok("it says where the line comes from", "Ireland is read from the standard answers." in s.text("#v-set"))
        s.edit("IE"); ok("no Remove for a line that is only read", p.locator('[data-act="rt-del"]').count() == 0 and s.sws() == [True, True, False], s.sws()); s.shut()
        t.go("set/profile/answers"); ok("the answers still stand there", len(s.list('.qarow')) == 4)
        ok("reading saves nothing", t.js("__writes.length") == 0, t.js("__writes"))
        t.go("set/profile/rights"); s.edit(""); s.country("France"); s.save(); d = s.wrote("config/profile")
        ok("another country saves the home line too", d and [(x["cc"], x["may"], x["sponsor"]) for x in d[2]["rights"]] == [("IE", True, True), ("FR", False, True)], d)
        t.go("set/profile/answers"); l = s.list(".qarow"); ok("then the two old ones are gone, the others stay", [x.split(": ")[0] for x in l] == ["Notice period", "Would you need sponsorship later?"], l)
        ok("they stay in the document", len(t.js("__fakeDb.workflow.answers.items")) == 4)
        p.locator(".qarow").nth(1).click(); t.wait(250); ok("the right one opens", p.locator("#anQ").input_value() == "Would you need sponsorship later?", p.locator("#anQ").input_value())
        p.locator("#anA").fill("Ask me"); p.locator('[data-act="an-save"]').click(); t.wait(300); l = t.js("__fakeDb.workflow.answers.items.map(x=>x.a)"); ok("and is the one that is saved", l == ["Yes (own permission)", "4 weeks", "Yes", "Ask me"], l)
        p.locator(".qarow").nth(0).click(); t.wait(250); b = p.locator('[data-act="an-del"]'); b.click(); b.click(); t.wait(300); l = t.js("__fakeDb.workflow.answers.items.map(x=>x.q)"); ok("Delete takes the right one", "Notice period" not in l and len(l) == 3, l)
        t.go("set/profile"); ok("the number counts what is shown", s.value("answers") == "1 item", s.value("answers"))
        t.js("cfgSet('profile',{rights:[{cc:'FR',may:true,sponsor:false,citizen:true,note:''}]})"); t.wait(200); t.go("set/profile/answers"); ok("without a line for home they show again", len(s.list(".qarow")) == 3, s.list(".qarow"))
        s.finish()


def part_private(w):
    """the note, and the list, stay out of the page's AI, setup files, exports for others and paper"""
    with session(w=w, rebuild=False) as t:
        s, p = Page(t), t.page
        t.js("n=>cfgSet('profile',{relocate:true,rights:[{cc:'IE',may:true,sponsor:true,citizen:false,note:n},{cc:'DE',may:true,sponsor:false,citizen:false,note:''}]})", SECRET); t.wait(200)
        t.go("set/backup"); p.locator('[data-act="bk-save"]').click(); t.wait(300); f = t.js("__saved[__saved.length-1].text")
        ok("the setup file has the list without the note", SECRET not in f and [x["cc"] for x in json.loads(f)["config"]["profile"]["rights"]] == ["IE", "DE"], f[:300])
        t.js("f=>cfgImport(JSON.parse(f))", f); ok("loading it keeps the note that is here", t.js("cfg('profile').rights[0].note") == SECRET, t.js("cfg('profile').rights"))
        ok("a line in the file that is new here comes in", t.js("""async f=>{const o=JSON.parse(f);o.config.profile.rights.push({cc:'FR',may:false,sponsor:true,citizen:false});await cfgImport(o);return cfg('profile').rights.map(x=>x.cc).join()}""", f) == "IE,DE,FR")
        t.js("__samples.splice(0)"); t.js("""async()=>{for(const id of cfgItems('prompt').map(x=>x.id))try{window.__txt=(window.__txt||'')+JSON.stringify(promptText(id,{}))}catch(e){}}""")
        ok("no prompt has it", t.js("n=>!String(window.__txt||'').includes(n)&&String(window.__txt||'').length>2000", SECRET), t.js("String(window.__txt||'').length"))
        for ds in ("applications", "contacts", "summary"):
            t.js("d=>openExport(d,{per:'all'},'json')", ds); t.wait(150); p.locator('[data-act="xp-go"]').click(); t.wait(300)
        ok("no list to download has it", t.js("n=>__saved.filter(x=>!/setup/.test(x.filename)).length>=2&&!__saved.some(x=>x.text&&x.text.includes(n))", SECRET), t.js("__saved.map(x=>x.filename)"))
        ok("not on paper", t.js("""n=>{const r=resumes[0],l=[...FMT.blocks(r.md,'resume',FMT.look(r)),...FMT.blocks('Dear all,\\n\\nHello','letter',FMT.look(r))];return!JSON.stringify(l).includes(n)&&!/right to work|sponsor/i.test(JSON.stringify(l))}""", SECRET))
        s.finish()


def part_client(w):
    with session(w=w, q="clients", rebuild=False) as t:
        s, p = Page(t), t.page
        t.js("claude.use('db').then(d=>Promise.all([d.doc('clients/nora').update({permission:'EU passport, seen on paper'}),d.doc('clients/nora/config/profile').update({contact:[{field:'city',value:'Dublin, Ireland'}]})]))"); t.wait(300)
        t.go("clients"); t.wait(500); p.locator('[data-act="cl-info"][data-arg="nora"]').click(); t.wait(500)
        ok("the hint in Clients", "Where they may work" in s.text("#ajSheetB"), s.text("#ajSheetB")[:300])
        ok("it holds nobody back", t.js("clReady(clGet('nora'))") is True and "Before work can start" not in s.text("#ajSheetB"))
        ok("the box Work permission is gone", "Work permission" not in s.text("#ajSheetB") and p.locator('#ajSheetB [data-arg="permission"]').count() == 0)
        p.locator('[data-act="cl-fix"][data-to="set/profile/rights"]').click(); t.wait(900)
        ok("Add it opens Right to work of that client", s.text("#custTitle") == "Right to work" and t.js("clientId") == "nora", s.text("#custTitle"))
        ok("a client gets nothing of the owner", s.rows() == [EVERY + ": Not noted: left to a person"], s.rows())
        ok("the old text stands above", s.text(".rt-old") == "Noted before: EU passport, seen on paper", s.text(".rt-old"))
        t.js("__writes.splice(0)"); s.edit(""); s.country("eu"); p.locator("#rtS button", has_text="European Union").click(); s.sw("citizen", True); p.locator("#rtN").fill(SECRET); s.save()
        d = t.js("__writes.splice(0)"); ok("saved with the client only", [x[1] for x in d] == ["clients/nora/config/profile"] and d[0][2]["rights"][0]["cc"] == "EU", d)
        ok("the old text is gone", s.text(".rt-old") == "" and s.rows()[0] == "European Union: May work there", s.rows())
        t.go("set/profile"); ok("the row says it", s.value("rights") == "European Union", s.value("rights")); ok("relocation is the client's own, off", not p.locator('[data-f="profile.relocate"]').is_checked())
        t.go("set/backup"); p.locator('[data-act="bk-save"]').click(); t.wait(300); ok("no note in the client's setup file", SECRET not in t.js("__saved[__saved.length-1].text"))
        t.js("openClient('')"); t.wait(700); t.go("set/profile"); ok("the owner's list is as it was", s.value("rights") == "Ireland, United Kingdom", s.value("rights"))
        t.js("delete clNums.nora"); t.go("clients"); t.wait(700); p.locator('[data-act="cl-info"][data-arg="nora"]').click(); t.wait(600); ok("the hint is gone", "Where they may work" not in s.text("#ajSheetB"), s.text("#ajSheetB")[:300]); s.shut()
        ok("old answers of a client count too", t.js("""async()=>{const d=await claude.use('db');await d.doc('clients/omar/workflow/answers').set({kind:'answers',items:[{q:'Authorised to work in Ireland',a:'No'},{q:'Requires sponsorship',a:'Yes'}]});return(await clRead('omar')).rights}""") is True)
        t.js("openClient('omar')"); t.wait(800); t.go("set/profile/rights"); ok("read as his line", s.rows()[0] == "Ireland: May not work there yet, needs a sponsor", s.rows())
        t.go("set/profile"); ok("then it is None yet", s.value("rights") == "None yet", s.value("rights"))
        s.finish()


PLACES = """()=>{const a=__fakeDb.applications,put={app001:{location:'Berlin, Germany',way:'hybrid',marks:['needs a sponsor in Germany','pay not stated']},app002:{location:'Remote (EMEA)'},app004:{location:'Austin, TX',way:'onsite'},
  app005:{location:'Hybrid, Munich, Germany'},app008:{location:''},app012:{location:'Head office'},app014:{location:'Remote (Ireland)'},app016:{location:'Dublin 2, County Dublin, Ireland',marks:'broken'}};
  return claude.use('db').then(d=>Promise.all(Object.entries(put).map(([id,v])=>d.doc('applications/'+id).update(v))))}"""


def part_apps(w):
    phone = w < 861
    with session(w=w, rebuild=False) as t:
        s, p = Page(t), t.page
        t.js(PLACES); t.wait(500)
        line = lambda i: t.js("i=>placeLine(rows.find(r=>r.id===i))", i)
        want = {"app001": "Berlin, Germany · Hybrid", "app002": "EMEA · Remote", "app003": "Remote", "app004": "Austin, United States", "app005": "Munich, Germany · Hybrid", "app006": "Cork", "app007": "Dublin", "app008": "", "app012": "Head office", "app014": "Remote", "app016": "Dublin 2"}
        for i, x in want.items():
            ok(f"{i}: {x or 'nothing'}", line(i) == x, line(i))
        t.go("board/list"); ok("the list shows it", all(x in s.text("#apList") for x in ("Berlin, Germany", "Hybrid")), s.text("#apList")[:300])
        t.js("goApps({company:'Quillmark'},'board')"); t.wait(300); ok("the card shows it", all(x in s.text("#apOne") + s.text("#apCols") for x in ("Berlin, Germany", "Hybrid")), s.text("#apOne"))
        t.js("goApps({},'list')"); t.wait(200)
        p.locator('[data-act="ap-filter"]').click(); t.wait(300); box = "#ajSheetB" if phone else "#apPanel"
        opts = lambda k: t.js("s=>[...document.querySelector(s).options].map(o=>o.text)", f'{box} [data-ff="{k}"]')
        ok("Country: those that occur, Not stated last", opts("cc") == ["All", "EMEA", "Germany", "Ireland", "United States", "Not stated"], opts("cc"))
        ok("Way of working", opts("way") == ["All", "On-site", "Hybrid", "Remote"], opts("way"))
        n = lambda: t.js("rows.filter(r=>matchF(r,ui.f)).map(r=>r.id).sort()")
        p.locator(f'{box} [data-ff="cc"]').select_option(label="Germany"); t.wait(200); ok("Germany", n() == ["app001", "app005"], n())
        p.locator(f'{box} [data-ff="way"]').select_option(label="Remote"); t.wait(200); ok("Germany and Remote: nothing", n() == [], n())
        p.locator(f'{box} [data-ff="cc"]').select_option(label="Not stated"); p.locator(f'{box} [data-ff="way"]').select_option(label="All"); t.wait(200); ok("Not stated", n() == ["app008", "app012"], n())
        ok("the button counts one filter", s.text("#apFbtns .ap-n") == "1" or phone, s.text("#apFbtns"))
        p.locator(f'{box} [data-ff="cc"]').select_option(label="Ireland"); p.locator(f'{box} [data-ff="way"]').select_option(label="Remote"); t.wait(200); ok("remote in Ireland", n() == ["app003", "app014"], n())
        p.locator(f"{box} [data-apsave] input").fill("Remote at home"); p.locator(f"{box} [data-apsave] button").click(); t.wait(300)
        if phone:
            p.locator("#apShow").click(); t.wait(300)
        t.js("AP.set({cc:'',way:''})"); t.wait(150); p.locator('[data-act="ap-saved"]', has_text="Remote at home").click(); t.wait(200); ok("a saved filter keeps both", n() == ["app003", "app014"], n())
        p.locator('[data-act="ap-clear"]').first.click(); t.wait(200); ok("Clear takes both away", len(n()) == 26 and t.js("ui.f.cc+ui.f.way") == "", t.js("ui.f"))

        t.js("openDrawer('app001')"); t.wait(500); ok("the marks stand under the place", s.text(".dw-marks") == "Needs a sponsor in Germany · pay not stated" and t.js("document.querySelector('.dw-marks').previousElementSibling.textContent.includes('Berlin')"), s.text(".dw-marks"))
        t.js("openDrawer('app016')"); t.wait(500); ok("no marks, no line; a broken value is left out", p.locator(".dw-marks").count() == 0); p.locator('[data-act="dw-x"]').click(); t.wait(400)

        t.go("ana"); t.js("AJ.reportPeriod&&0"); t.wait(400); l = s.list("#byLand .splitrow .t"); ok("Analytics has the card Country", l and l[0] == "Ireland" and "Germany" in l, l)
        p.locator("#byLand .splitrow", has_text="Germany").click(); t.wait(300); ok("a tap opens the list", "Quillmark" in s.text("#ajSheet") and "Germany" in s.text("#ajSheet h2"), s.text("#ajSheet")[:200])
        go = p.locator("#ajSheet button", has_text="Applications")
        if go.count():
            go.last.click(); t.wait(400); ok("and goes on to the filtered applications", t.js("ui.f.cc") == "DE" and n() and set(n()) <= {"app001", "app005"}, [t.js("ui.f"), n()])
        t.js("goApps({},'list')")

        t.js("openExport('applications',{per:'all'},'csv')"); t.wait(200); p.locator('[data-act="xp-go"]').click(); t.wait(300); f = t.js("__saved[__saved.length-1].text").lstrip("\ufeff").split("\r\n"); head = f[0].split(",")
        ok("CSV: Country and Way of working after Location", head[head.index("Location"):][:3] == ["Location", "Country", "Way of working"], head)
        ok("CSV: the values", any('"Berlin, Germany",Germany,Hybrid,' in x for x in f) and any('"Austin, TX",United States,On-site,' in x for x in f), f[1:3])
        t.js("openExport('applications',{per:'all'},'json')"); t.wait(200); p.locator('[data-act="xp-go"]').click(); t.wait(300); j = json.loads(t.js("__saved[__saved.length-1].text"))["datasets"]["applications"]; o = {x["id"]: x for x in j}
        ok("JSON: the same names as the tools", (o["app002"]["country"], o["app002"]["way_of_working"], o["app008"]["country"], o["app008"]["way_of_working"]) == ("EMEA", "Remote", "", ""), o["app002"])
        s.shut(); s.finish()


def part_place(w):
    """a corrected place takes the way, the area and the marks of the old one along; the list and Analytics say it well"""
    with session(w=w, rebuild=False) as t:
        s, p = Page(t), t.page
        t.go("ana"); p.locator("#rpPer").select_option("all"); t.wait(200)
        t.js("()=>claude.use('db').then(d=>Promise.all(rows.map(r=>d.doc('applications/'+r.id).update({location:'Dublin, Ireland'}))))"); t.wait(500)
        ok("one country: no card Country", not s.text("#byLand") and not p.locator("#alH").is_visible() and s.list("#srcDonut .t") != [], s.text("#byLand"))
        t.js("()=>claude.use('db').then(d=>d.doc('applications/'+rows.find(r=>r.date).id).update({location:''}))"); t.wait(400); ok("one country and a job without a place: neither", not p.locator("#alH").is_visible(), s.text("#byLand"))
        t.js("()=>claude.use('db').then(d=>d.doc('applications/app001').update({date:rows.find(r=>r.date).date,status:'applied',location:'Berlin, Germany'}))"); t.wait(400)
        ok("two countries: the card is there", "Germany" in s.text("#byLand") and p.locator("#alH").is_visible(), s.text("#byLand"))

        old = {"location": "Remote - EMEA", "way": "remote", "remote_in": "EMEA", "marks": ["remote area not stated"]}
        t.js("d=>claude.use('db').then(x=>x.doc('applications/app001').update(d))", old); t.wait(400); t.js("goApps({way:'remote'},'list')"); t.wait(300)
        has = lambda: t.js("rows.filter(r=>matchF(r,ui.f)).some(r=>r.id==='app001')")
        ok("before: remote", has() and t.js("placeLine(rows.find(r=>r.id==='app001'))") == "EMEA · Remote")
        t.js("openDrawer('app001')"); t.wait(500); ok("the mark stands in the drawer", s.text(".dw-marks") == "Remote area not stated")
        t.js("__writes.splice(0)"); t.js("document.getElementById('d-location').closest('details').open=true"); box = p.locator("#d-location"); box.fill("Hybrid, Berlin, Germany"); box.press("Tab"); t.wait(100)
        p.locator('#drawer button:visible, .drawer button:visible').filter(has_text="Save").last.click(); t.wait(500)
        d = s.wrote("applications/app001"); d = d and d[2]
        ok("saved with an empty way, area and marks", d and d["location"] == "Hybrid, Berlin, Germany" and (d.get("way"), d.get("remote_in"), d.get("marks")) == ("", "", []), d)
        ok("the page works them out again", t.js("(r=>[placeLine(r),World.wayOf(r),World.areaOf(r)])(rows.find(r=>r.id==='app001'))") == ["Berlin, Germany · Hybrid", "hybrid", ""] and not has() and p.locator(".dw-marks").count() == 0, s.text(".dw-marks"))
        s.undo(); d = s.wrote("applications/app001"); d = d and d[2]
        ok("Undo brings all four back", d and {k: d.get(k) for k in old} == old and has(), d)
        t.js("__writes.splice(0)"); n = p.locator("#d-source"); n.fill("Referral"); n.press("Tab"); t.wait(100); p.locator('#drawer button:visible, .drawer button:visible').filter(has_text="Save").last.click(); t.wait(400)
        d = s.wrote("applications/app001"); d = d and d[2]; ok("another box leaves them alone", d and d.get("source") == "Referral" and not {"way", "remote_in", "marks"} & set(d), d)
        t.js("AJT.closeAll()"); t.wait(300)

        # the place is readable in the list, whatever the title is
        t.js(PLACES); t.js("()=>claude.use('db').then(d=>d.doc('applications/app001').update({role:'Senior Business Development Representative for the German speaking market'}))"); t.wait(500); t.js("goApps({},'list')"); t.wait(300)
        cut = t.js("""()=>{const o=[];document.querySelectorAll('#apList [data-open]').forEach(e=>{const r=rows.find(x=>x.id===(e.dataset.open));if(!r||!e.getClientRects().length)return;const all=placeLine(r);if(!all)return;for(const l of all.split(' · ')){
          const w=document.createTreeWalker(e,4);let n,ok=false;while(n=w.nextNode()){const i=n.data.indexOf(l);if(i<0)continue;const g=document.createRange();g.setStart(n,i);g.setEnd(n,i+l.length);const a=[...g.getClientRects()];let b=n.parentElement,fine=true;while(b&&b.id!=='apList'){const c=b.getBoundingClientRect();if(getComputedStyle(b).overflow!=='visible'&&a.some(q=>q.right>c.right+1||q.bottom>c.bottom+3))fine=false;b=b.parentElement}ok=ok||fine}
          if(!ok)o.push(r.id+': '+l)}});return[...new Set(o)]}""")
        ok("every place in the list can be read", cut == [], cut)
        ok("the list is fine", t.js("Object.values(AJT.audit()).flat().length") == 0, t.js("AJT.audit()"))
        s.finish()
    with session(w=w, q="clients", rebuild=False) as t:
        s, p = Page(t), t.page
        t.js("claude.use('db').then(d=>d.doc('clients/lena').set({id:'lena',name:'Lena Berg',status:'active',created:nowISO()}))"); t.wait(400); t.go("clients"); t.wait(500); t.js("clInfo('lena')"); t.wait(600)
        g = t.js("[...document.querySelectorAll('#ajSheetB .grp')].map(e=>e.innerText)"); stop = next((x for x in g if x.startswith("Before work can start")), ""); hint = next((x for x in g if x.startswith("Still missing")), "")
        ok("what blocks and what can wait stand apart", "agreed" in stop and "Where they may work" not in stop and "Where they may work" in hint and "agreed" not in hint and g.index(hint) == g.index(stop) + 1, g[:3])
        s.finish()


def part_paper(w):
    with session(w=w, rebuild=False) as t:
        s, p = Page(t), t.page
        t.js(PLACES); t.wait(400)
        t.go("set/resume"); ok("the row says By country", "By country" in s.text('[data-cust-sub="page"]'), s.text('[data-cust-sub="page"]'))
        t.go("set/resume/page"); pick = '[aria-label="Paper"]'; ok("three kinds of paper", s.list(pick + " button") == ["By country", "A4", "US Letter"] and s.list(pick + ' [aria-pressed="true"]') == ["By country"], s.list(pick + " button"))
        look = lambda i: t.js("i=>{const r=resumes.find(r=>r.company===i),l=FMT.look(r);return[l.page,l.relocate,FMT.blocks(r.md,'resume',l).find(b=>b.t==='contact').x.split(/\\s\\s[|·]\\s\\s/).pop()]}", i)
        ok("a job in Texas: US Letter", look("Northgate")[0] == "Letter", look("Northgate")); ok("a job in Berlin: A4", look("Quillmark")[0] == "A4", look("Quillmark"))
        t.go("set/profile"); p.locator('[data-f="profile.relocate"]').click(); t.wait(250)
        ok("Open to relocation, last on the contact line", look("Quillmark")[1:] == [True, "Open to relocation"] and look("Northgate")[1] is True, look("Quillmark"))
        ok("not at home and not for a remote job", look("Bluepost")[1] is False and look("Orchardly")[1] is False and "relocation" not in look("Bluepost")[2], [look("Bluepost"), look("Orchardly")])
        ok("never on a letter", "relocation" not in json.dumps(t.js("FMT.blocks('Dear all,\\n\\nHello','letter',FMT.look(resumes.find(r=>r.company==='Quillmark')))")))
        t.go("res"); t.js("resOpen(resumes.find(r=>r.company==='Northgate').id)"); t.wait(400); p.locator('[data-act="res-pv"][data-arg="page"]').click(); t.wait(500)
        r = t.js("(e=>e?[parseFloat(e.style.width)/parseFloat(e.style.height),e.textContent.includes('Open to relocation')]:null)(document.querySelector('#resPv .dx-page'))")
        if r:
            ok("the preview has the same paper and line", abs(r[0] - 21.59 / 27.94) < .01 and r[1], r)
        else:
            ok("the reading view has the line", "Open to relocation" in s.text("#resPv"), s.text("#resPv")[:200])
        size = "async i=>{const r=resumes.find(r=>r.company===i),b=await buildDocx(r.md,'resume',r),z=await(window.JSZip?JSZip.loadAsync(b):0);return b.size}"
        ok("the Word file is made", t.js(size, "Northgate") > 4000)
        t.go("set/resume/page"); p.locator(pick + " button", has_text="A4").click(); t.wait(300); ok("A4 for everybody when he picks it", look("Northgate")[0] == "A4", look("Northgate"))
        p.locator(pick + " button", has_text="By country").click(); t.wait(300); ok("and back", look("Northgate")[0] == "Letter")
        s.finish()


for size in ([A.w] if A.w else [1280, 390]):
    for part in A.part.split(","):
        at = f"{size} {part}: "
        try:
            globals()["part_" + part](size)
        except Exception as e:
            ok("ran to the end", False, re.sub(r"\s+", " ", str(e)))
print("\nEverything passed" if not bad else f"\n{len(bad)} wrong:\n  " + "\n  ".join(bad))
sys.exit(1 if bad else 0)

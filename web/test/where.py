#!/usr/bin/env python3
"""where.py: places anywhere in the world, with real clicks and typing: Schedule > Plan > Where, Find jobs, and the words on other screens.

  python web/test/where.py                       build, then every part at 1280 and at 390
  python web/test/where.py --no-build --w 390 --part plan | pick | old | client | find | hits | words      one size, one part

The people are made up. What a text means is checked by web/test/place_parity.py; here it is the page: buttons, messages, Undo, what is saved.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import build, session

ap = argparse.ArgumentParser()
ap.add_argument("--w", type=int, default=0)
ap.add_argument("--no-build", action="store_true")
ap.add_argument("--part", default="plan,pick,old,client,find,hits,words")
A = ap.parse_args()
bad, at = [], ""
if not A.no_build:
    build()


def ok(name, cond, x=""):
    print(("ok   " if cond else "FAIL ") + at + name + ("" if cond else "   " + str(x)[:500]))
    if not cond:
        bad.append(at + name)


class Plan:
    """the group Where, used like a person does"""
    def __init__(self, t):
        self.t, self.p = t, t.page

    def text(self, sel):
        return self.t.js("s=>{const e=document.querySelector(s);return e&&e.getClientRects().length?e.innerText.replace(/\\s+/g,' ').trim():''}", sel)

    def list(self, sel):
        return self.t.js("s=>[...document.querySelectorAll(s)].filter(e=>e.getClientRects().length).map(e=>e.innerText.trim())", sel)

    def chips(self, box="schPlaces"):
        return self.list(f"#{box} .sch-nm")

    def open(self, form):
        if not self.p.locator("#" + form).is_visible():
            self.p.locator(f'[data-act="sch-add"][data-arg="{form}"]').click()

    def type(self, form, text, enter=True):
        self.open(form)
        box = self.p.locator(f"#{form} input").first
        box.fill("")
        box.press_sequentially(text)
        if enter:
            box.press("Enter")

    def err(self, form):
        return " ".join(self.list(f"#{form} .sch-err")).strip()

    def saved(self):
        """what the last save wrote. The page waits 0.6 seconds for more changes"""
        self.t.wait(1000)
        w = [x for x in self.t.js("__writes.splice(0)") if x[1].endswith("settings/schedule")]
        return w[-1][2] if w else None

    def focus(self):
        return self.t.js("(e=>[e.dataset.act||'',e.dataset.arg||e.id||''].join(' '))(document.activeElement)")

    def close(self, form):
        if self.p.locator("#" + form).is_visible():
            self.p.locator(f"#{form} input").first.press("Escape")

    def more(self):
        if not self.p.locator("#schMore").is_visible():
            self.p.locator("#schMoreH button").click()


def plan(w):
    with session(w=w, rebuild=False) as t:
        s, p = Plan(t), t.page
        t.go("sched/plan")
        ok("the plan of today reads as Dublin, any way", s.chips() == ["Dublin, Ireland"] and s.list('#schWay [aria-pressed="true"]') == ["Any"], s.chips())
        ok("nothing is written by looking", t.js("__writes.length") == 0)
        ok("the sentence for any way", s.text("#schPlacesF") == "Jobs in these places. Remote jobs count when they are open there and can be done from Ireland.", s.text("#schPlacesF"))
        ok("More is folded and says what is set", not p.locator("#schMore").is_visible() and s.text("#schMoreH small") == "English, from EUR 45,000 a year", s.text("#schMoreH small"))
        ok("job types stand alone in their group", "Place" not in s.text("#schJobsH") and p.locator("#schWhere").count() == 1)

        # adding
        s.type("schAddPlace", "", True); ok("empty box", s.err("schAddPlace") == "Type a place first.", s.err("schAddPlace"))
        s.type("schAddPlace", "b", False); ok("one letter: nothing below", s.list("#schPlaceS button") == [])
        s.type("schAddPlace", "berl", False); l = s.list("#schPlaceS button"); ok("suggestions, six at most", l and l[0] == "Berlin, Germany" and len(l) <= 6, l)
        h = t.js("Math.min(...[...document.querySelectorAll('#schPlaceS button')].map(b=>b.getBoundingClientRect().height))"); ok("rows big enough to tap", h >= (44 if w < 861 else 32), h)
        p.locator("#schPlaceS button", has_text="Berlin, Germany").click(); t.wait(60)
        ok("a tap adds Berlin and closes the form", s.chips() == ["Dublin, Ireland", "Berlin, Germany"] and not p.locator("#schAddPlace").is_visible(), s.chips())
        ok("the focus is on Add a place", s.focus() == "sch-add schAddPlace", s.focus())
        d = s.saved(); ok("saved with the old fields", d and d["places"] == ["Dublin, Ireland", "Berlin, Germany"] and d["way"] == "any" and d["locations"] == ["Dublin", "Remote (Ireland)", "Hybrid"] and d["old_was"] == {"locations": d["locations"], "remote_ok": True}, d)
        ok("the group says Saved", s.text('[data-sign="where"]') == "Saved", s.text('[data-sign="where"]'))
        s.type("schAddPlace", "Europe"); s.type("schAddPlace", "anywhere"); ok("Europe and Anywhere with Enter", s.chips()[2:] == ["Europe", "Anywhere"], s.chips())
        s.type("schAddPlace", "berlin"); ok("twice the same", s.err("schAddPlace") == "Berlin, Germany is already there." and len(s.chips()) == 4, s.err("schAddPlace"))
        s.type("schAddPlace", "remote"); ok("remote is not a place", s.err("schAddPlace") == "Pick the way of working below.", s.err("schAddPlace"))
        s.type("schAddPlace", "x", False); ok("the message goes when he types", s.err("schAddPlace") == "")

        # an unknown town
        s.type("schAddPlace", "ballygowan"); ok("an unknown town asks for its country", s.text("#schLandL") == "Country of Ballygowan" and s.focus().endswith("schLandT") and s.list("#schAddPlace button[type=submit]") == ["Add"], [s.text("#schLandL"), s.focus()])
        p.keyboard.press("Enter"); ok("the country box is empty", s.err("schAddPlace") == "Type a country first.", s.err("schAddPlace"))
        p.keyboard.type("Atlantis"); p.keyboard.press("Enter"); ok("no such country", s.err("schAddPlace") == "That is not a country.", s.err("schAddPlace"))
        p.locator("#schLandT").fill(""); p.keyboard.type("irel"); ok("countries only", s.list("#schLandS button") == ["Ireland"], s.list("#schLandS button"))
        p.locator("#schLandS button").first.click(); t.wait(60); ok("added with its country", s.chips()[-1] == "Ballygowan, Ireland" and not p.locator("#schAddPlace").is_visible(), s.chips())
        s.type("schAddPlace", "zzyx"); p.locator("#schAddPlaceT").fill("cork"); ok("another town: the country box goes", not p.locator("#schLandB").is_visible() and "Cork, Ireland" in s.list("#schPlaceS button"))
        p.keyboard.press("Escape"); ok("Escape closes and the focus goes back", not p.locator("#schAddPlace").is_visible() and s.focus() == "sch-add schAddPlace", s.focus())

        # two meanings
        s.type("schAddPlace", "georgia", False); l = s.list("#schPlaceS button"); ok("Georgia offers both", l[:2] == ["Georgia (country)", "Georgia, US"], l)
        p.keyboard.press("Enter"); ok("Enter does not guess", s.err("schAddPlace") == "There is more than one. Pick one." and len(s.chips()) == 5, s.err("schAddPlace"))
        p.locator("#schPlaceS button", has_text="Georgia, US").click(); t.wait(60); ok("the state is added", s.chips()[-1] == "Georgia, US", s.chips())
        s.type("schAddPlace", "geor", False); p.keyboard.press("ArrowDown"); ok("arrow down goes to the suggestions", s.focus().startswith("sug "), s.focus())
        p.keyboard.press("ArrowUp"); ok("arrow up goes back to the box", s.focus().endswith("schAddPlaceT"), s.focus()); s.close("schAddPlace")

        # twelve
        for x in ("Paris", "Madrid", "Rome", "Vienna", "Austin, TX", "Toronto"):
            s.type("schAddPlace", x)
        ok("twelve places", len(s.chips()) == 12, s.chips())
        s.type("schAddPlace", "Oslo"); ok("the 13th is refused", s.err("schAddPlace") == "12 places is the most." and len(s.chips()) == 12, s.err("schAddPlace")); s.close("schAddPlace")
        ok("nothing sideways", t.js("document.documentElement.scrollWidth<=innerWidth"))

        # remove and undo
        p.locator('#schPlaces [aria-label="Remove Berlin, Germany"]').click(); t.wait(60)
        ok("the x takes Berlin away, the focus goes to the next one", "Berlin, Germany" not in s.chips() and s.focus() == "sch-x Europe", s.focus())
        ok("the toast says so", "Berlin, Germany removed" in s.text("#toasts"), s.text("#toasts"))
        p.locator("#toasts button", has_text="Undo").last.click(); t.wait(60); ok("Undo puts it back where it was", s.chips()[1] == "Berlin, Germany", s.chips())
        for x in s.chips()[1:]:
            p.locator(f'#schPlaces [aria-label="Remove {x}"]').click()
        p.locator('#schPlaces [aria-label="Remove Dublin, Ireland"]').click(); t.wait(60)
        ok("no place", s.chips() == [] and s.text("#schPlacesF") == "No place picked: all of Ireland counts.", s.text("#schPlacesF"))
        d = s.saved(); ok("saved as the whole country", d and d["places"] == [] and d["locations"] == ["Ireland", "Remote (Ireland)", "Hybrid"], d)
        s.type("schAddPlace", "Berlin"); s.type("schAddPlace", "Dublin")

        # the three ways
        p.locator("#schWay button", has_text="On-site or hybrid").click(); s.more(); t.wait(60)
        ok("on-site or hybrid", s.text("#schPlacesF") == "Jobs in these places. No remote jobs." and s.list('#schWay [aria-pressed="true"]') == ["On-site or hybrid"], s.text("#schPlacesF"))
        ok("then nobody asks where he works from", not p.locator("#schFromB").is_visible())
        d = s.saved(); ok("saved for older pages too", d and d["way"] == "onsite" and d["remote_ok"] is False and d["locations"] == ["Dublin", "Hybrid"], d)
        p.locator("#schWay button", has_text="Remote only").click(); t.wait(60)
        ok("remote only", s.text("#schPlacesF") == "Only remote jobs that are open in these places and can be done from Ireland.", s.text("#schPlacesF"))
        d = s.saved(); ok("remote only is saved", d and d["way"] == "remote" and d["locations"] == ["Remote (Ireland)"] and d["remote_ok"] is True, d)
        r = t.js("(l=>[l.length,Math.max(...l.map(b=>b.top))-Math.min(...l.map(b=>b.top)),Math.min(...l.map(b=>b.height))])([...document.querySelectorAll('#schWay button')].map(b=>b.getBoundingClientRect()))"); ok("three buttons in one row", r[0] == 3 and r[1] < 1 and r[2] >= (44 if w < 861 else 32), r)

        # remote from
        ok("remote from: the home country, not to be taken away", s.chips("schFrom") == ["Ireland"] and p.locator("#schFrom .sch-x").count() == 0, s.chips("schFrom"))
        s.type("schAddFrom", "Berlin"); ok("a town is not a country", s.err("schAddFrom") == "That is not a country.", s.err("schAddFrom"))
        s.type("schAddFrom", "ireland"); ok("the home country is there already", s.err("schAddFrom") == "Ireland is already there.", s.err("schAddFrom"))
        s.type("schAddFrom", "usa"); s.type("schAddFrom", "Georgia"); t.wait(60)
        ok("two more", s.chips("schFrom") == ["Ireland", "United States", "Georgia (country)"], s.chips("schFrom"))
        ok("the sentence names them", s.text("#schPlacesF").endswith("can be done from Ireland, the United States or Georgia (country)."), s.text("#schPlacesF"))
        d = s.saved(); ok("remote_from is saved", d and d["remote_from"] == ["Ireland", "United States", "Georgia (country)"], d)
        for x in ("Georgia (country)", "United States"):
            p.locator(f'#schFrom [aria-label="Remove {x}"]').click()
        d = s.saved(); ok("only home again is no choice", d and d["remote_from"] == [] and s.chips("schFrom") == ["Ireland"], d)

        # visa, languages
        p.locator("#schVisa select").select_option("sponsor"); d = s.saved(); ok("visa", d and d["visa"] == "sponsor" and "only with a sponsor" in s.text("#schMoreH small"), d)
        ok("English from the profile, not to be taken away", s.chips("schLang") == ["English"] and p.locator("#schLang .sch-x").count() == 0, s.chips("schLang"))
        s.type("schAddLang", "Klingon"); ok("not in the list", s.err("schAddLang") == "That language is not in the list.", s.err("schAddLang"))
        s.type("schAddLang", "english"); ok("English is there", s.err("schAddLang") == "English is already there.", s.err("schAddLang"))
        s.type("schAddLang", "Deutsch"); s.type("schAddLang", "fren", False); p.locator("#schLangS button", has_text="French").click(); t.wait(60)
        ok("German and French", s.chips("schLang") == ["English", "German", "French"], s.chips("schLang"))
        p.locator('#schLang [aria-label="Remove English"]').click(); d = s.saved(); ok("languages are saved", d and d["languages"] == ["German", "French"], d)

        # pay
        pay = p.locator("#schPay input")
        ok("lowest pay from the profile", pay.input_value() == "45,000" and "From the profile" in s.text("#schPay"), s.text("#schPay"))
        pay.fill("lots"); pay.press("Tab"); ok("no number", s.text("#schPayE") == "Type a number." and s.saved() is None, s.text("#schPayE"))
        for typed, want in (("32k", 32000), ("32.500", 32500), ("EUR 41,000", 41000)):
            pay.fill(typed); pay.press("Tab"); d = s.saved(); ok(f"{typed} is {want}", d and d["min_pay"] == {"amount": want, "currency": "EUR", "period": "year"}, d)
        ok("shown as a number", pay.input_value() == "41,000" and "from EUR 41,000 a year" in s.text("#schMoreH small"), [pay.input_value(), s.text("#schMoreH small")])
        p.locator("#schPay select").nth(0).select_option("USD"); p.locator("#schPay select").nth(1).select_option("hour"); pay.fill("15.50"); pay.press("Tab")
        d = s.saved(); ok("currency and time", d and d["min_pay"] == {"amount": 15.5, "currency": "USD", "period": "hour"}, d)
        pay.fill(""); pay.press("Tab"); d = s.saved(); ok("empty: no lowest pay", d and d["min_pay"]["amount"] == 0 and "Every pay counts" in s.text("#schPay") and "any pay" in s.text("#schMoreH small"), d)
        pay.fill("20"); pay.press("Tab"); want = s.saved()

        # after loading again. The fake database starts from nothing, so the saved document is put there like the real one gives it
        t.page.goto(t.url); t.ready(); t.js("d=>dbRef.doc('settings/schedule').set(d)", want); t.go("sched/plan")
        ok("after loading again: the same", s.chips() == ["Berlin, Germany", "Dublin, Ireland"] and s.list('#schWay [aria-pressed="true"]') == ["Remote only"], s.chips())
        ok("More is folded again", not p.locator("#schMore").is_visible() and s.text("#schMoreH small") == "German, French, from USD 20 an hour, only with a sponsor", s.text("#schMoreH small"))
        ok("no error on the page", t.errors() == [])

        # a refused save
        t.js("__writes.splice(0);__fakeFail=true"); s.type("schAddPlace", "Lisbon"); t.wait(1000)
        ok("a refused save puts the old places back", s.chips() == ["Berlin, Germany", "Dublin, Ireland"] and "Couldn't save" in s.text("#toasts"), s.chips()); t.js("__fakeFail=false"); t.errors()
    with session(w=w, q="readonly", rebuild=False) as t:
        s = Plan(t); t.go("sched/plan"); s.more(); t.wait(60)
        n = t.js("[...document.querySelectorAll('#schWhere :is(button,input,select)')].filter(e=>e.getClientRects().length&&!e.disabled).map(e=>e.dataset.act)")
        ok("view only: only More works", n == ["sch-fold"] and s.chips() == ["Dublin, Ireland"], n)
        ok("view only: nothing written", t.js("__writes.length") == 0 and t.errors() == [])


EDGES = """([box,sug])=>{const b=document.querySelector(box).getBoundingClientRect(),l=[...document.querySelectorAll(sug+' .sug-b')].map(e=>e.getBoundingClientRect());return l.length?[b.left-l[0].left,l[0].right-b.right,b.width]:null}"""


def pick(w):
    """Enter while the right suggestion stands below, and where the suggestions stand"""
    with session(w=w, rebuild=False) as t:
        s, p = Plan(t), t.page
        inside = lambda e: e and e[0] <= 0.6 and e[1] <= 0.6
        t.go("sched/plan")
        s.type("schAddPlace", "toron")
        ok("Enter on the start of a town keeps the suggestion", s.list("#schPlaceS button") == ["Toronto, ON"] and s.text("#schLandL") == "Country of Toron" and s.focus().endswith("schLandT"), [s.list("#schPlaceS button"), s.text("#schLandL")])
        ok("and says what to do", s.text("#schPlaceH") == "Pick one, or add its country.", s.text("#schAddPlace"))
        p.keyboard.type("can"); ok("it stays while he types the country", "Toronto, ON" in s.list("#schPlaceS button") and "Canada" in s.list("#schLandS button") and s.text("#schPlaceH") != "", s.list("#schAddPlace .sug-b"))
        p.mouse.move(2, 2); t.wait(400); ok("nothing sideways, everything big enough", t.js("Object.values(AJT.audit()).flat().length") == 0, t.js("AJT.audit()"))
        p.locator("#schPlaceS button", has_text="Toronto, ON").click(); t.wait(60)
        ok("one tap gives Toronto", s.chips() == ["Dublin, Ireland", "Toronto, ON"] and not p.locator("#schAddPlace").is_visible(), [s.chips(), s.err("schAddPlace")])
        s.type("schAddPlace", "ballygowan"); ok("no suggestion: only the country is asked", s.list("#schPlaceS button") == [] and s.text("#schPlaceH") == "" and s.text("#schLandL") == "Country of Ballygowan", s.text("#schAddPlace"))
        p.keyboard.type("ireland"); p.keyboard.press("Enter"); t.wait(60); ok("a town that is not in the list still works", s.chips()[-1] == "Ballygowan, Ireland", s.chips())
        s.type("schAddPlace", "toron"); p.keyboard.type("ireland"); p.keyboard.press("Enter"); t.wait(60); ok("so does its own country beside a suggestion", s.chips()[-1] == "Toron, Ireland", s.chips())
        s.type("schAddPlace", "toron"); s.close("schAddPlace"); s.open("schAddPlace"); ok("closed and opened again: empty", s.text("#schPlaceH") == "" and s.list("#schAddPlace .sug-b") == [] and not p.locator("#schLandB").is_visible(), s.text("#schAddPlace"))
        s.type("schAddPlace", "berl", False); e = t.js(EDGES, ["#schAddPlaceT", "#schPlaceS"]); f = t.js("(a=>[a.left])(document.querySelector('#schAddPlace .toolbar').getBoundingClientRect())")
        form = t.js("(a=>[a.left,a.right])(document.querySelector('#schAddPlace .toolbar').getBoundingClientRect())"); row = t.js("(a=>[a.left,a.right])(document.querySelector('#schPlaceS .sug-b').getBoundingClientRect())")
        ok("the suggestions end where the box and its button end", abs(form[0] - row[0]) < 1 and abs(form[1] - row[1]) < 1, [form, row]); s.close("schAddPlace")

        s.more(); s.type("schAddLang", "germ"); t.wait(60); ok("one language fits: Enter takes it", "German" in s.chips("schLang"), [s.chips("schLang"), s.err("schAddLang")]); s.close("schAddLang")
        s.type("schAddLang", "s"); s.type("schAddLang", "sw"); l = s.list("#schLangS button"); ok("several: pick one", len(l) > 1 and s.err("schAddLang") == "Pick one.", [l, s.err("schAddLang")])
        s.type("schAddLang", "Klingon"); ok("none: not in the list", s.err("schAddLang") == "That language is not in the list.", s.err("schAddLang")); s.close("schAddLang")
        s.type("schAddFrom", "germ"); t.wait(60); ok("a country the same way", "Germany" in s.chips("schFrom"), [s.chips("schFrom"), s.err("schAddFrom")]); s.close("schAddFrom")
        s.type("schAddFrom", "mal"); ok("several countries: pick one", len(s.list("#schFromS button")) > 1 and s.err("schAddFrom") == "Pick one.", [s.list("#schFromS button"), s.err("schAddFrom")]); s.close("schAddFrom")

        t.go("set/profile/rights"); p.locator('[data-act="rt-edit"][data-arg=""]').click(); t.wait(300); p.locator("#rtC").press_sequentially("germ")
        e = t.js(EDGES, ["#rtC", "#rtS"]); ok("in the sheet they end at the box", inside(e), e)
        p.locator('[data-act="rt-save"]').click(); t.wait(100); ok("Save on the start of a country: pick one", s.text("#rtE") == "Pick one.", s.text("#rtE"))
        ok("no error on the page", t.errors() == [])


def old(w):
    """documents of an older page, there and back"""
    with session(w=w, rebuild=False) as t:
        s, p = Plan(t), t.page
        put = lambda d: (t.js("d=>dbRef.doc('settings/schedule').set(d)", d), t.wait(150), t.js("__writes.splice(0)"))
        base = {"enabled": True, "days": ["mon"], "slots": [{"start": "09:00", "end": "17:00"}], "daily_target": 4, "locations_custom": ["Ennis"]}
        t.go("sched/plan")
        for name, d, chips, way in (("Dublin, Ennis and remote", {"locations": ["Dublin", "Remote (Ireland)", "Ennis"], "remote_ok": True}, ["Dublin, Ireland", "Ennis, Ireland"], "Any"),
                                    ("no remote", {"locations": ["Cork", "Hybrid"], "remote_ok": False}, ["Cork, Ireland"], "On-site or hybrid"),
                                    ("only remote", {"locations": ["Remote (Ireland)"], "remote_ok": True}, ["Ireland"], "Remote only"),
                                    ("anywhere in Ireland", {"locations": ["Anywhere in Ireland", "Remote (Ireland)"], "remote_ok": True}, ["Ireland"], "Any")):
            put({**base, **d}); ok("old: " + name, s.chips() == chips and s.list('#schWay [aria-pressed="true"]') == [way], [s.chips(), s.list('#schWay [aria-pressed="true"]')])
        put({**base, "locations": ["Dublin", "Remote (Ireland)", "Hybrid"], "remote_ok": True})
        s.type("schAddPlace", "Berlin"); d = s.saved()
        ok("an older page sees only Dublin, and its own list stays", d and d["locations"] == ["Dublin", "Remote (Ireland)", "Hybrid"] and d["locations_custom"] == ["Ennis"] and d["daily_target"] == 4, d)
        put({**d, "locations": ["Dublin", "Cork", "Remote (Ireland)", "Hybrid"]})
        ok("the older page adds Cork: Berlin stays", sorted(s.chips()) == ["Berlin, Germany", "Cork, Ireland", "Dublin, Ireland"], s.chips())
        put({**d, "locations": ["Dublin", "Hybrid"], "remote_ok": False})
        ok("the older page switches remote off", s.list('#schWay [aria-pressed="true"]') == ["On-site or hybrid"] and "Berlin, Germany" in s.chips(), s.chips())
        p.locator('[data-chg="sch-num"][data-arg="daily_target"] button').last.click(); d = s.saved()
        ok("another change saves the places it shows", d and sorted(d["places"]) == ["Berlin, Germany", "Dublin, Ireland"] and d["way"] == "onsite" and d["old_was"]["locations"] == d["locations"] == ["Dublin", "Hybrid"], d)
        ok("no error on the page", t.errors() == [])


def client(w):
    with session(w=w, q="clients", rebuild=False) as t:
        s, p = Plan(t), t.page
        who = lambda c, at_: (t.js("c=>openClient(c)", c), t.wait(300), t.js("__writes.splice(0)"), t.go(at_))
        t.go("sched/plan"); s.type("schAddPlace", "Berlin"); s.more(); s.type("schAddLang", "German"); mine = s.saved()
        who("omar", "sched/plan")
        ok("a client has his own places", s.chips() == ["Dublin, Ireland"] and not p.locator("#schMore").is_visible(), s.chips())
        ok("nothing about languages and pay of the owner", s.text("#schMoreH small") == "Languages, pay and visa", s.text("#schMoreH small"))
        s.more(); ok("his home is Cork's country", s.chips("schFrom") == ["Ireland"] and s.chips("schLang") == [], s.chips("schFrom"))
        s.type("schAddPlace", "Paris"); s.type("schAddLang", "Arabic"); p.locator("#schPay input").fill("40000"); p.locator("#schPay input").press("Tab"); t.wait(1000)
        got = t.js("__writes.splice(0)"); ok("saved below his record only", got and all(x[1] == "clients/omar/settings/schedule" for x in got), [x[1] for x in got])
        d = got[-1][2]; ok("his places, languages and pay", d["places"] == ["Dublin, Ireland", "Paris, France"] and d["languages"] == ["English", "Arabic"] and d["min_pay"] == {"amount": 40000, "currency": "EUR", "period": "year"}, d)
        who("mei-lin", "sched/plan"); t.wait(200)
        ok("a client without plan and home", s.chips() == [] and s.text("#schPlacesF") == "No place picked, and no home city in the profile yet. Add a place.", [s.chips(), s.text("#schPlacesF")])
        s.type("schAddPlace", "Toronto"); d = s.saved(); ok("an older page gets no place abroad", d and d["places"] == ["Toronto, ON"] and d["remote_ok"] is False and d["locations"] == ["Places abroad"], d)
        t.go("find"); ok("Find jobs has her place", s.text("#fSum").startswith("Toronto (Canada) on "), s.text("#fSum"))
        t.go("sched/plan"); s.open("schAddPlace"); who("", "sched/plan")
        ok("back to the owner: his own, the form is closed", s.chips() == mine["places"] and not p.locator("#schAddPlace").is_visible() and "English, German" in s.text("#schMoreH small"), [s.chips(), s.text("#schMoreH small")])
        ok("no error on the page", t.errors() == [])


LINKS = """()=>[...document.querySelectorAll('#fMore a')].map(a=>a.href)"""


def find(w):
    with session(w=w, rebuild=False) as t:
        s, p = Plan(t), t.page
        put = lambda **d: (t.js("d=>dbRef.doc('settings/schedule').update({...d,...World.oldFields(d.places,d.way,World.home()),old_was:World.oldFields(d.places,d.way,World.home())})", d), t.wait(200))
        calls = lambda: t.js("__mcp.splice(0)")
        t.go("find"); p.locator("#fWhere summary").click(); t.wait(100)
        ok("the places of the plan", s.list("#fPlaces button") == ["Dublin, Ireland"] and s.text("#fSum").startswith("Dublin on Indeed"), s.text("#fSum"))
        ok("lists that only the runner reads are left out", not {"Himalayas", "Jobicy", "We Work Remotely"} & set(s.list("#fSites button")), s.list("#fSites button"))
        l = t.js(LINKS); ok("links without a way", "f_WT" not in l[0] and "location=Dublin%2C%20Ireland" in l[0] and l[1].startswith("https://ie.indeed.com/"), l)
        t.js("__mcp.splice(0)"); p.locator("#fKw").fill("account executive"); p.locator("#fGo").click(); t.wait(1200); c = calls()
        ind = [x["args"] for x in c if x["server"] == "Indeed"]; web = [x["args"] for x in c if x["server"] == "Firecrawl"]
        ok("Indeed is asked for Dublin, and for remote jobs at home", [(x["location"], x["country_code"]) for x in ind] == [("Dublin", "IE"), ("remote", "IE")], ind)
        ok("Firecrawl knows the country", web and all(x["location"] == "Ireland" for x in web) and any("site:ie.linkedin.com/jobs/view" in x["query"] for x in web), web)
        ok("jobs in Dublin fit", s.text("#fRes h2").endswith("jobs") and p.locator('[data-act="f-rest"]').count() == 0, s.text("#fRes h2"))

        # another place
        x = p.locator("#fExtra"); x.fill(""); x.press_sequentially("berl"); ok("suggestions", s.list("#fExtraS button")[0] == "Berlin, Germany" and s.text("#fExtraE") == "", s.list("#fExtraS button"))
        p.locator("#fExtraS button").first.click(); ok("a tap takes it", x.input_value() == "Berlin, Germany" and s.list("#fExtraS button") == [] and "Berlin (Germany)" in s.text("#fSum"), s.text("#fSum"))
        p.locator("#fPlaces button").first.click(); ok("Dublin off for this search", s.text("#fSum").startswith("Berlin (Germany) on"), s.text("#fSum"))
        p.locator("#fGo").click(); t.wait(1200); c = calls()
        ok("then only Germany is asked", [(x_["args"]["location"], x_["args"]["country_code"]) for x_ in c if x_["server"] == "Indeed"] == [("Berlin", "DE")] and any("site:de.linkedin.com" in x_["args"]["query"] for x_ in c if x_["server"] == "Firecrawl"), c)
        ok("a job in Dublin does not fit now", "not fit" in s.text('[data-act="f-rest"]') and not p.locator(".fd-no").count(), s.text('[data-act="f-rest"]'))
        p.locator('[data-act="f-rest"]').click(); t.wait(80); r = s.list(".fd-no"); ok("each with its reason", r and all(v == "Dublin, Ireland is not a chosen place" for v in r), r)
        ok("the open list fits the screen", t.js("Object.values(AJT.audit()).flat().length") == 0, t.js("AJT.audit()"))
        p.locator('[data-act="f-rest"]').click(); ok("and folded again", not p.locator(".fd-no").count())
        x.fill("nowhereville"); x.press("Tab"); t.wait(350); ok("an unknown place says what is missing", s.text("#fExtraE") == "Add the country of nowhereville after a comma.", s.text("#fExtraE"))
        p.locator("#fGo").click(); t.wait(300); ok("and nothing is searched for it", calls() == [] and s.focus().endswith("fExtra"), s.focus())
        x.fill(""); x.press("Tab"); t.wait(350); ok("empty again: no message", s.text("#fExtraE") == ""); ok("no place at all", s.text("#fSum") == "Pick a place or type one", s.text("#fSum"))
        p.locator("#fPlaces button").first.click()

        # the way of the plan
        put(places=["Germany", "Austin, TX"], way="remote")
        ok("remote only is said, from the plan", s.text("#fSum").endswith("Remote only, from the plan") and p.locator("#v-find .switch").count() == 0, s.text("#fSum"))
        l = t.js(LINKS); ok("LinkedIn gets the number for remote", "f_WT=2" in l[0] and "location=Germany" in l[0] and "l=remote" in l[1] and l[1].startswith("https://de.indeed.com"), l)
        p.locator("#fGo").click(); t.wait(1200); c = calls()
        ok("Indeed: remote in both countries", sorted((x_["args"]["location"], x_["args"]["country_code"]) for x_ in c if x_["server"] == "Indeed") == [("remote", "DE"), ("remote", "US")], c)
        put(places=["Europe"], way="onsite"); l = t.js(LINKS); ok("on-site or hybrid", "f_WT=1%2C3" in l[0] and s.text("#fSum").startswith("Europe on ") and s.text("#fSum").endswith("On-site or hybrid, from the plan"), [l, s.text("#fSum")])
        put(places=[], way="any"); ok("no place: the home country", s.list("#fPlaces button") == ["Ireland"], s.list("#fPlaces button"))
        ok("nothing sideways, no error", t.js("document.documentElement.scrollWidth<=innerWidth") and t.errors() == [])


# the connector gives our own list: [[role, place], ...]
GIVE = """J=>{const text=J.map(([r,l],k)=>`**Job Title:** ${r}\\n**Job Id:** z${k}\\n**Company:** Firma ${k}\\n**Location:** ${l||'N/A'}\\n**Posted on:** 2 days ago\\n**View Job URL:** https://ie.indeed.com/viewjob?jk=z${k}`).join('\\n\\n');
  mcp.callTool=async(s,n,a)=>{__mcp.push({server:s,tool:n,args:a});return s==='Indeed'?{payload:text}:{payload:{data:{web:[]}}}}}"""
LONG = "Llanfairpwllgwyngyllgogerychwyrndrobwllllantysiliogogogoch, Wales, United Kingdom"


def hits(w):
    """the list of results says what is not sure, and follows the plan"""
    with session(w=w, rebuild=False) as t:
        s, p = Plan(t), t.page
        put = lambda **d: (t.js("d=>dbRef.doc('settings/schedule').update({...d,...World.oldFields(d.places,d.way,World.home()),old_was:World.oldFields(d.places,d.way,World.home())})", d), t.wait(200))
        fits = lambda: s.list("#fRes .fd-res>.fd-list .fd-t")
        go = lambda: (p.locator("#fGo").click(), t.wait(1200))
        t.go("find"); put(places=["Anywhere"], way="remote"); t.js(GIVE, [["Account Executive", "Cork, Ireland"], ["Remote Account Executive", "Dublin, Ireland"], ["Account Manager", ""], ["Account Executive", "Hybrid, Dublin, Ireland"]])
        p.locator("#fKw").fill("account executive"); go(); l = {x.split("\n")[1].split(" ")[1]: x for x in fits()}
        ok("three stay", sorted(l) == ["0", "1", "2"], fits())
        ok("a job that may not be remote says so", l.get("0", "").endswith("Not known yet if it is remote"), l)
        ok("so does one without a place", l.get("2", "").endswith("Not known yet if it is remote"), l)
        ok("a sure one says nothing", "known" not in l.get("1", "known"), l)
        ok("the list is fine", t.js("Object.values(AJT.audit()).flat().length") == 0, t.js("AJT.audit()"))

        put(places=["Dublin, Ireland"], way="any"); t.js(GIVE, [[f"Account Executive {i}", "Dublin, Ireland"] for i in range(4)] + [["Account Executive", "Ireland"]]); t.js("__mcp.splice(0)"); go()
        n = len(t.js("__mcp.splice(0)")); ok("five fit Dublin", s.text("#fRes h2") == "5 jobs" and n > 0, s.text("#fRes h2"))
        ok("only the country is said: the row says it", any("Says only Ireland, not the town" in x for x in fits()), fits())
        put(places=["Berlin, Germany"], way="remote"); ok("the plan changed: the old list follows it", s.text("#fRes h2") == "No job fits" and s.text('[data-act="f-rest"]') == "5 more that do not fit", [s.text("#fRes h2"), s.text('[data-act="f-rest"]')])
        p.locator('[data-act="f-rest"]').click(); t.wait(80); ok("each with its reason", len(s.list(".fd-no")) == 5, s.list(".fd-no")); p.locator('[data-act="f-rest"]').click()
        put(places=["Dublin, Ireland", "Berlin, Germany"], way="any"); ok("and back", s.text("#fRes h2") == "5 jobs", s.text("#fRes h2"))
        ok("without a new search", t.js("__mcp.length") == 0)
        t.go("dash"); put(places=["Berlin, Germany"], way="any"); t.go("find"); ok("also when the plan changed on another screen", s.text("#fRes h2") == "No job fits", s.text("#fRes h2"))
        put(places=["Dublin, Ireland", "Berlin, Germany"], way="any"); p.locator("#fWhere summary").click(); p.locator("#fPlaces button").first.click(); t.wait(60)
        ok("a place switched off counts for the list too", s.text("#fRes h2") == "No job fits" and s.text("#fSum").startswith("Berlin (Germany) on"), [s.text("#fRes h2"), s.text("#fSum")])
        p.locator("#fExtra").press_sequentially("Dublin"); t.wait(60); ok("a typed place too", s.text("#fRes h2") == "5 jobs", s.text("#fRes h2")); p.locator("#fExtra").fill("")
        p.locator("#fPlaces button").nth(1).click(); t.wait(60); ok("no place at all: the list stays as the plan has it", s.text("#fRes h2") == "5 jobs", s.text("#fRes h2"))

        # sites for one country only
        irish = {"IrishJobs", "Jobs.ie"}; names = lambda: set(s.list("#fSites button"))
        p.locator("#fPlaces button").first.click(); t.wait(60); all_ = names(); ok("Dublin: the Irish sites are there", irish <= all_, all_)
        for b in s.list('#fSites [aria-pressed="true"]'):
            if b not in irish:
                p.locator("#fSites button", has_text=b).first.click()
        for b in irish:
            x = p.locator("#fSites button", has_text=b)
            if x.get_attribute("aria-pressed") == "false":
                x.click()
        ok("only those two", s.text("#fSum").startswith("Dublin on IrishJobs and Jobs.ie"), s.text("#fSum"))
        p.locator("#fPlaces button").first.click(); p.locator("#fPlaces button").nth(1).click(); t.wait(60)
        ok("Berlin: they are not offered", names() == all_ - irish and s.text("#fSum") == "Pick at least one site" and s.list('#fSites [aria-pressed="true"]') == [], [names(), s.text("#fSum")])
        p.locator("#fPlaces button").first.click(); t.wait(60); ok("Dublin again: still picked", set(s.list('#fSites [aria-pressed="true"]')) == irish, s.list('#fSites [aria-pressed="true"]'))

        # the start of a place, a name without a blank, the line on a phone held sideways
        x = p.locator("#fExtra"); x.fill(""); x.press_sequentially("toron"); x.press("Tab"); t.wait(350)
        ok("the start of a place: pick one or add the country", s.text("#fExtraE") == "Pick one, or add the country of toron after a comma." and s.list("#fExtraS button") == ["Toronto, ON"], s.text("#fExtraE")); x.fill("")
        for size in ((320, 800), (w, 844 if w < 861 else 900)):
            p.set_viewport_size({"width": size[0], "height": size[1]}); put(places=[LONG], way="any"); t.wait(100)
            r = t.js("()=>{const b=document.querySelector('#fPlaces button'),a=document.createRange();a.selectNodeContents(b);const x=a.getBoundingClientRect(),y=b.getBoundingClientRect();return[document.documentElement.scrollWidth-innerWidth,x.left-y.left,y.right-x.right,y.right-b.parentElement.getBoundingClientRect().right]}")
            ok(f"a very long name stays in its chip at {size[0]}", r[0] <= 0 and r[1] >= 0 and r[2] >= 0 and r[3] <= 0.6, r)
        put(places=["Dublin, Ireland"], way="any"); p.set_viewport_size({"width": 844, "height": 390}); t.wait(100); h = t.js("document.querySelector('#fWhere>summary').getBoundingClientRect().height")
        ok("the line that opens places is 44 high on a phone held sideways", h >= 44, h)
        ok("no error on the page", t.errors() == [])


def words(w):
    with session(w=w, rebuild=False) as t:
        s, p = Plan(t), t.page
        put = lambda places, way: (t.js("([p,w])=>dbRef.doc('settings/schedule').update({places:p,way:w,...World.oldFields(p,w,World.home()),old_was:World.oldFields(p,w,World.home())})", [places, way]), t.wait(200))
        def how():
            t.go("flow"); t.js("flow=flow.filter(d=>d.kind);renderFlow()")  # the page's own steps, not a saved text
            b = p.locator("#wfList [aria-expanded]").first
            if b.get_attribute("aria-expanded") == "false":
                b.click(); t.wait(150)
            return t.js("document.getElementById('wfList').innerText")
        for places, way, want in ((["Dublin, Ireland"], "any", "Dublin, remote too"), (["Dublin, Ireland", "Berlin, Germany"], "onsite", "Dublin and Berlin (Germany)"),
                                  (["Dublin, Ireland", "Germany", "Europe"], "remote", "3 places, remote only"), ([], "any", "All of Ireland, remote too")):
            t.go("dash"); put(places, way)
            ok("Today card: " + want, want in s.text("#tdFacts"), s.text("#tdFacts"))
            ok("How it works: " + want, want in how(), how()[:300])
        put(["Dublin, Ireland", "Berlin, Germany", "Europe"], "remote")
        r = t.js("runRequest('find')"); ok("Run now names every place", "Places: Dublin, Berlin (Germany) and Europe, remote only." in r["text"] and r["places"] == ["Dublin, Ireland", "Berlin, Germany", "Europe"] and r["way"] == "remote" and r["locations"] == ["Remote (Ireland)"] and r["remote_ok"] is True, r)
        t.js("requests.filter(r=>r.status==='pending').forEach(r=>dbRef.collection('requests').doc(r.id).delete())"); t.wait(200); t.js("__writes.splice(0)"); t.go("sched/runs"); p.locator("#runNow button").first.click(); t.wait(300)
        got = [x for x in t.js("__writes.splice(0)") if x[1].startswith("requests/")]; ok("the request is written with them", got and got[0][2]["way"] == "remote" and len(got[0][2]["places"]) == 3, got)
        t.js("__mcp.splice(0)"); t.js("ajConn.check(()=>{})"); t.wait(300); c = [x["args"] for x in t.js("__mcp.splice(0)")]
        ok("the connection test asks at home", [x.get("location") or x.get("query") for x in c] == ["Ireland", "jobs in Ireland"] and c[0]["country_code"] == "IE", c)
        ok("no error on the page", t.errors() == [])


for w in [A.w] if A.w else [1280, 390]:
    for name in A.part.split(","):
        at = f"{w} {name}: "
        globals()[name](w)
print("\nall good" if not bad else f"\n{len(bad)} failed:\n  " + "\n  ".join(bad))
sys.exit(1 if bad else 0)

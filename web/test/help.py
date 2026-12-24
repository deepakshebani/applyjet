#!/usr/bin/env python3
"""help.py: the small i beside a title and the sheet "How it works", with real clicks.

  python web/test/help.py               build, then all checks        python web/test/help.py --no-build --w 390 --theme dark

The screens that need help have one button, the others have none; every guide opens, is short, fits on the screen and changes nothing.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import build, session

ap = argparse.ArgumentParser()
ap.add_argument("--w", type=int, default=1280)
ap.add_argument("--theme", default="")
ap.add_argument("--no-build", action="store_true")
A = ap.parse_args()
bad = []
if not A.no_build:
    build()


def ok(name, cond, x=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "   " + str(x)[:500]))
    if not cond:
        bad.append(name)


# where the button stands -> the title of its guide. Every other place has no button
WANT = {"board/board": "How Applications works", "board/timeline": "How Applications works", "res/list": "How resumes work", "res/ins": "How inspiration works", "out/contacts": "How People works",
        "out/write": "How People works", "clients": "How clients work", "sched/plan": "How the plan works", "sched/runs": "How runs work", "agents": "How agents work", "set/pipeline": "How stages and fields work",
        "set/resume": "How the resume format works", "set/prompts": "How prompts work", "set/agents": "How agents and skills work", "set/connections": "How connections work",
        "set/prompts/cover_letter": "How prompts work", "set/connections/ai": "How connections work"}
NONE = ["dash", "find", "cal", "ana", "flow", "set/profile", "set/look", "set/screens", "set/backup"]
SHOWN = "[...document.querySelectorAll('.view:not([hidden]) .help')].filter(AJT.vis).length"
OPEN = "(()=>{const s=document.getElementById('ajSheet');return!!s&&s.classList.contains('on')})()"
SHEET = """(()=>{const s=document.getElementById('ajSheet'),b=document.getElementById('ajSheetB'),r=s.getBoundingClientRect();return{t:document.getElementById('ajSheetT').textContent,
  s:[...b.querySelectorAll('.howto li')].map(l=>[l.querySelector('b').textContent,l.querySelector('span').textContent]),f:(b.querySelector('.howto-f')||{}).textContent||"",
  fits:b.scrollHeight<=b.clientHeight+1&&b.scrollWidth<=b.clientWidth+1&&r.left>=0&&r.top>=0&&r.right<=innerWidth+1&&r.bottom<=innerHeight+1,w:Math.round(r.width),h:Math.round(r.height)}})()"""
PLACE = """(()=>{const b=[...document.querySelectorAll('.view:not([hidden]) .help')].find(AJT.vis),h=b.previousElementSibling,r=b.getBoundingClientRect(),g=document.createRange();g.selectNodeContents(h);const l=[...g.getClientRects()],z=l[l.length-1],k=h.getBoundingClientRect();
  return{tag:h.tagName,gap:Math.round(r.left-k.right),off:Math.round(Math.abs((r.top+r.bottom)/2-(k.top+k.bottom)/2)),text:h.textContent}})()"""

with session(w=A.w, theme=A.theme, rebuild=False) as t:
    p = t.page
    phone = A.w <= 860
    btn = lambda: p.locator(".view:not([hidden]) .help:visible")

    def clean(name):
        a = {k: v for k, v in t.js("AJT.audit()").items() if v}
        ok(name + ": nothing cut off, faint, too small or without a label", not a, a)

    def press(at):
        t.go(at)
        n = t.js(SHOWN)
        if n != 1:
            ok(at + ": one button", False, n)
            return False
        btn().click()
        t.wait(420)
        return True

    seen = set()
    for at, title in WANT.items():
        if not press(at):
            continue
        s = t.js(SHEET)
        words = [x for a in s["s"] for x in a] + [s["f"]]
        good = t.js(OPEN) and s["t"] == title and 3 <= len(s["s"]) <= 4 and all(len(l) <= 26 and 10 < len(x) <= 125 and x.endswith(".") for l, x in s["s"]) and len(s["f"]) <= 125 and s["fits"]
        ok(f"{at}: {title}", good, s)
        ok(f"{at}: plain words", not [w for w in words if "\u2014" in w or "undefined" in w or "&" in w or w != w.strip()], words)
        if title not in seen:
            seen.add(title)
            t.wait(60)
            clean(title)
        p.keyboard.press("Escape")
        t.wait(360)
        ok(f"{at}: Escape closes it and the button has the focus again", not t.js(OPEN) and t.js("document.activeElement.classList.contains('help')"))
        x = t.js(PLACE)
        ok(f"{at}: the button is right next to the title", x["tag"] in ("H1", "H2") and 0 <= x["gap"] <= 6 and x["off"] <= 3, x)
    ok("every guide was opened", seen == set(t.js("Object.values(GUIDES).map(g=>g.t)")), seen)

    for at in NONE + (["set"] if phone else []):
        t.go(at)
        ok(at + ": no button", t.js(SHOWN) == 0, t.js(SHOWN))

    # the other ways to close it
    press("sched/plan")
    p.locator("#ajSheet [data-act=sheet-x]").click(); t.wait(360)
    ok("the X closes it", not t.js(OPEN))
    press("sched/plan")
    p.mouse.click(6, 40); t.wait(360)
    ok("a click beside it closes it", not t.js(OPEN))
    w = t.js(SHEET)["w"]
    ok("narrow on a computer, the whole width on a phone", w == A.w if phone else 380 <= w <= 430, w)
    # with the keyboard only
    t.go("agents"); btn().focus(); p.keyboard.press("Enter"); t.wait(420)
    ok("Enter opens it", t.js(OPEN)); p.keyboard.press("Tab"); ok("Tab stays inside", t.js("document.getElementById('ajSheet').contains(document.activeElement)")); p.keyboard.press("Escape"); t.wait(360)
    # another sheet right after it is not narrow, and the other way round
    t.js("openSheet({title:'x',body:'<p>y</p>'})"); t.wait(420); ok("the next sheet has its own width", not t.js("document.getElementById('ajSheet').classList.contains('tip')")); t.js("closeSheet()"); t.wait(360)

    # the number of days comes from Customize
    t.js("cfgSet('pipeline',{follow_days:1})"); t.wait(200); press("board/tasks")
    ok("one day, not one days", "No answer 1 day after" in t.js(SHEET)["f"], t.js(SHEET)["f"]); p.keyboard.press("Escape"); t.wait(360)
    t.js("cfgSet('pipeline',{follow_days:null})"); t.wait(200)

    # names of one's own, as long as they can be
    for name in ("Meine laufenden Bewerbung", "Bewerbungsmanagementplan"):
        t.js("n=>cfgSet('layout',{names:{board:n,sched:n,clients:n,out:n}})", name[:24]); t.wait(200)
        for at in ("board/board", "sched/plan", "clients", "out/log"):
            t.go(at); x = t.js(PLACE)
            ok(f"{at} is called {name[:24]}", x["text"] == name[:24] and t.js(SHOWN) == 1 and t.js("document.documentElement.scrollWidth<=innerWidth+1"), x)
            clean(at + " with a long name")
    t.js("cfgReset('layout')"); t.wait(200)

    # reading a guide saves nothing
    t.js("__writes.length=0")
    for at in ("sched/runs", "set/prompts", "clients"):
        press(at); p.keyboard.press("Escape"); t.wait(360)
    ok("nothing is saved", t.js("__writes.length") == 0, t.js("__writes"))
    e = t.errors(); ok("no errors", not e, e)

# somebody who may only look, a page without data, and a client who is open
for q in ("readonly", "nodb", "clients"):
    with session(w=A.w, theme=A.theme, q=q, rebuild=False) as t:
        if q == "clients":
            t.js("openClient(clients[0].id)"); t.wait(500)
            ok("a client is open", bool(t.js("clientId")))
        for at in ("sched/plan", "res/ins", "set/prompts"):
            t.go(at); b = t.page.locator(".view:not([hidden]) .help:visible"); n = b.count()
            if n == 1:
                b.click(); t.wait(420)
            ok(f"{q}: {at}", n == 1 and t.js(OPEN) and t.js(SHEET)["t"] == WANT[at], n)
            t.page.keyboard.press("Escape"); t.wait(360)
        e = t.errors(); ok(q + ": no errors", not e, e)

print(f"\n{'all good' if not bad else str(len(bad)) + ' problems: ' + '; '.join(bad)}")
sys.exit(1 if bad else 0)

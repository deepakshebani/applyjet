#!/usr/bin/env python3
"""arrange.py: rearranging where things stand (js/84_arrange.js), with a real mouse at 1280 and a real finger at 390.

  python web/test/arrange.py                    build, then all checks at both sizes (one browser after the other)
  python web/test/arrange.py --w 390            one size        --no-build   the page that is there
  python web/test/arrange.py --shots DIR        also saves pictures, light and dark

Checks: hold and drag in every place, the order after loading the page again, Customize > Screens says the same, hide, bring back, Undo,
Reset, Escape and Done, the keyboard, that nothing opens by accident, that taps, scrolling and text selection still work, view only,
a client's view, dark theme and reduced motion.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import build, session

ap = argparse.ArgumentParser()
ap.add_argument("--w", type=int, default=0)
ap.add_argument("--no-build", action="store_true")
ap.add_argument("--shots", default="")
A = ap.parse_args()
bad = []
if not A.no_build:
    build()

ON = "document.documentElement.classList.contains('arr')"
MENU = "[...document.querySelectorAll('#nav [data-v]')].map(e=>e.dataset.v)"
BAR = "[...document.querySelectorAll('#bnav [data-v]')].map(e=>e.dataset.v)"
MORE = "[...document.querySelectorAll('#moreList [data-v]')].map(e=>e.dataset.v)"
KPIS = "[...document.querySelectorAll('#kpis [data-kpi-id]')].filter(e=>!e.hidden).map(e=>e.dataset.kpiId)"
CARDS = "[...document.querySelectorAll('#dashCards [data-card-id]')].filter(e=>!e.hidden).map(e=>e.dataset.cardId)"
VIEWS = "tabsOf('board')"
SAVED = "JSON.stringify((__fakeDb.config||{}).layout||{})"
# the made-up database forgets everything on a reload: keep the settings for the next load
KEEP = """(()=>{let v;Object.defineProperty(window,'__fakeDb',{configurable:true,get(){return v},set(x){const c=sessionStorage.getItem('keep');if(c)x.config=JSON.parse(c);v=x}})})()"""


def ok(name, cond, x=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "   " + str(x)[:400]), flush=True)
    if not cond:
        bad.append(name)


class Hand:
    """a real mouse or a real finger"""

    def __init__(self, t, finger):
        self.t, self.finger = t, finger

    def at(self, sel, fx=.5, fy=.5):
        r = self.t.js("s=>{const r=document.querySelector(s).getBoundingClientRect();return[r.left,r.top,r.width,r.height]}", sel)
        return r[0] + r[2] * fx, r[1] + r[3] * fy

    def _touch(self, kind, x=0, y=0):
        self.t.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind == "touchEnd" else [{"x": x, "y": y}]})

    def down(self, x, y):
        self.x, self.y = x, y
        if self.finger:
            self._touch("touchStart", x, y)
        else:
            self.t.page.mouse.move(x, y)
            self.t.page.mouse.down()

    def move(self, x, y, steps=12):
        for i in range(1, steps + 1):
            a, b = self.x + (x - self.x) * i / steps, self.y + (y - self.y) * i / steps
            self._touch("touchMove", a, b) if self.finger else self.t.page.mouse.move(a, b)
            self.t.wait(16)
        self.x, self.y = x, y

    def up(self):
        self._touch("touchEnd") if self.finger else self.t.page.mouse.up()

    def tap(self, sel, fx=.5, fy=.5):
        x, y = self.at(sel, fx, fy)
        self.down(x, y)
        self.t.wait(30)
        self.up()
        self.t.wait(250)

    def hold(self, sel, ms=620, fx=.5, fy=.5):
        x, y = self.at(sel, fx, fy)
        self.down(x, y)
        self.t.wait(ms)

    def drag(self, sel, to, ms=620, fx=.5, fy=.5, tx=.5, ty=.5):
        """hold a thing by a point, and take that point to the same kind of point of another thing"""
        self.hold(sel, ms, fx, fy)
        x, y = self.at(to, tx, ty) if isinstance(to, str) else to
        self.move(x, y)
        self.t.wait(120)
        self.up()
        self.t.wait(420)


def common(t, h, phone):
    """what is the same at both sizes"""
    p = t.page
    js = t.js

    # nothing changes for a normal tap, a scroll and a short press
    t.go("dash")
    h.tap("#kpis [data-kpi-id=interview]")
    ok("a normal tap on a box opens it", js("ui.view") == "board" and not js(ON), js("ui.view"))
    t.go("dash")
    js("document.querySelector('#latest .xrow').scrollIntoView({block:'center'})")
    h.tap("#latest .xrow")
    ok("a tap inside a card opens the application", js("!!document.querySelector('#drawer.on')") and not js(ON))
    t.go("dash")
    if phone:
        x, y = h.at("#dashCards [data-card-id=today]", .5, .5)
        h.down(x, y)
        h.move(x, y - 260, 10)
        h.up()
        t.wait(500)
        ok("a swipe over a card scrolls and starts nothing", js("scrollY") > 120 and not js(ON), js("scrollY"))
    else:
        p.mouse.move(700, 500)
        p.mouse.wheel(0, 300)
        t.wait(250)
        ok("the wheel scrolls", js("scrollY") > 100 and not js(ON))
        x, y = h.at("#remCard h3", .1)
        js("scrollTo(0,0)")
        x, y = h.at("#remH", .02)
        h.down(x, y)
        h.move(x + 70, y, 6)
        t.wait(600)
        ok("marking text with the mouse still works", len(js("String(getSelection())")) > 2 and not js(ON), js("String(getSelection())"))
        h.up()
        js("getSelection().removeAllRanges()")
    t.go("dash")
    h.down(*h.at("#kpis [data-kpi-id=sent]"))
    t.wait(200)
    h.move(h.x + 14, h.y + 14, 2)
    t.wait(600)
    ok("moving before the time is over is no hold", not js(ON))
    h.up()
    t.wait(300)

    # a hold starts it, the letting go opens nothing
    t.go("dash")
    h.hold("#kpis [data-kpi-id=offer]")
    ok("holding a box starts it", js(ON))
    h.up()
    t.wait(300)
    ok("letting go opens nothing", js(ON) and js("ui.view") == "dash" and js(KPIS) == ["sent", "interview", "offer", "applied"], js(KPIS))
    ok("the bar says what to do", "Drag to move, minus to hide" in js("$('arrBar').innerText") and js("$('arrReset').disabled"))
    h.tap("#kpis [data-kpi-id=sent]", .6, .6)
    ok("a tap on a box does nothing now", js("ui.view") == "dash" and js(ON))
    h.tap("#remCard", .5, .5)
    ok("a tap inside a card does nothing now", not js("!!document.querySelector('#drawer.on')") and js(ON))

    # a box and a card, in one go
    h.drag("#kpis [data-kpi-id=sent]", "#kpis [data-kpi-id=applied]")
    ok("a box moved to the end", js(KPIS) == ["interview", "offer", "applied", "sent"], js(KPIS))
    ok("saved at the drop", '"kpis":{"order":["interview","offer","applied","sent"]}' in js(SAVED), js(SAVED))
    h.tap("[data-act=arr-done]")
    ok("Done ends it", not js(ON) and not js("document.querySelectorAll('.arr-it,.arr-x,.arr-place,.arr-ghost,[inert].ch').length"))
    ok("nothing opened", js("ui.view") == "dash")
    js("scrollTo(0,0)")
    want = ["rem", "today", "latest", "inbox", "gauge", "timer"]
    if phone:
        js("document.querySelector('[data-card-id=today]').scrollIntoView({block:'start'});scrollBy(0,-90)")
        t.wait(100)
        h.hold("[data-card-id=today] h3")
        y0 = h.at("[data-card-id=rem]", .5, .5)[1]
        h.move(h.x, y0, 14)
        t.wait(200)
        h.up()
        t.wait(450)
    else:
        h.drag("[data-card-id=today]", "[data-card-id=rem]", fx=.2, fy=.1, tx=.7, ty=.1)
    got = [c for c in js(CARDS) if c != "clients"]
    ok("a card held and moved in one go", got == want, got)
    ok("no card was opened", js("ui.view") == "dash" and js(ON))
    p.keyboard.press("Escape")
    t.wait(200)
    ok("Escape ends it", not js(ON))
    ok("what is inside a card works again", js("document.querySelectorAll('#dashCards [inert]').length") == 0)

    # the same in Customize > Screens, and after loading the page again
    js("custGo('screens','cards')")
    t.wait(300)
    rows_ = js("[...document.querySelectorAll('#custBody .ordrow .switch')].map(e=>e.dataset.arg)")
    ok("Customize > Screens shows the same order of cards and boxes", [x for x in rows_ if x != "clients"] == want + ["interview", "offer", "applied", "sent"], rows_)
    js("sessionStorage.setItem('keep',JSON.stringify(__fakeDb.config||{}))")
    p.reload()
    t.ready()
    t.go("dash")
    ok("after loading the page again the order is still there", [c for c in js(CARDS) if c != "clients"] == want and js(KPIS) == ["interview", "offer", "applied", "sent"], [js(CARDS), js(KPIS)])

    # hide, undo, bring back
    js("custGo('screens','')")
    t.wait(300)
    js("document.querySelector('[data-act=arr-start]').scrollIntoView({block:'center'})")
    h.tap("[data-act=arr-start]")
    ok("Rearrange in Customize opens the Dashboard and starts it", js(ON) and js("ui.view") == "dash")
    h.tap("#kpis [data-kpi-id=offer] .arr-x")
    ok("minus hides a box", js(KPIS) == ["interview", "applied", "sent"] and "Offers" in js("$('arrHid').innerText"), js(KPIS))
    h.tap(".toast button")
    ok("Undo brings it back to its place", js(KPIS) == ["interview", "offer", "applied", "sent"] and js("$('arrHid').hidden"), js(KPIS))
    js("document.querySelector('[data-card-id=rem]').scrollIntoView({block:'center'})")
    h.tap("[data-card-id=rem] .arr-x")
    ok("minus hides a card", "rem" not in js(CARDS) and '"hidden":["rem"]' in js(SAVED), js(SAVED))
    h.tap("[data-act=arr-back][data-arg='card:rem']")
    ok("plus brings it back to its place", [c for c in js(CARDS) if c != "clients"] == want, js(CARDS))

    # the keyboard
    js("scrollTo(0,0);document.querySelector('#kpis [data-kpi-id=interview]').focus()")
    p.keyboard.press("ArrowRight")
    t.wait(150)
    ok("an arrow key moves a box and says where it is", js(KPIS)[:2] == ["offer", "interview"] and js("$('arrSay').textContent").strip() == "Interview stage, place 2 of 4", js("$('arrSay').textContent"))
    ok("it keeps the focus", js("document.activeElement.dataset.kpiId") == "interview")
    p.keyboard.press("Enter")
    ok("Enter opens nothing meanwhile", js("ui.view") == "dash" and js(ON))
    p.keyboard.press("Delete")
    t.wait(150)
    ok("Delete hides it", "interview" not in js(KPIS), js(KPIS))
    js("document.querySelector('[data-card-id=latest]').focus()")
    p.keyboard.press("ArrowUp")
    t.wait(150)
    ok("an arrow key moves a card", js("(l=>l.indexOf('latest')<l.indexOf('today'))(" + CARDS + ")") and js("document.activeElement.dataset.cardId") == "latest", js(CARDS))

    # reset
    js("$('toasts').innerHTML='';scrollTo(0,0)")
    old = js(SAVED)
    h.tap("#arrReset")
    ok("Reset asks first", js("$('arrReset').innerText") == "Tap again" and js(SAVED) == old)
    h.tap("#arrReset")
    ok("the second tap brings the standard back", js(KPIS) == ["sent", "interview", "offer", "applied"] and js(CARDS)[0] == "today" and js("$('arrReset').disabled"), js(SAVED))
    h.tap(".toast button")
    ok("Undo after Reset", js("(a=>JSON.stringify([a.cards,a.kpis]))(JSON.parse(" + SAVED + "))") == js("a=>JSON.stringify([a.cards,a.kpis])", __import__("json").loads(old)), [old, js(SAVED)])
    js("cfgReset('layout')")
    t.wait(200)
    ok("a change from elsewhere shows at once", js(KPIS)[0] == "sent" and js(ON) and js("document.querySelectorAll('#kpis .arr-x').length") == 4)

    # leaving
    js("show('cal')")
    t.wait(200)
    ok("another screen ends it", not js(ON))


def desk(t):
    p, js, h = t.page, t.js, Hand(t, False)
    common(t, h, False)
    t.go("cal")
    std = js(MENU)
    h.tap("#nav [data-v=res]")
    ok("a click in the menu opens the screen", js("ui.view") == "res")
    h.drag("#nav [data-v=find]", "#nav [data-v=cal]")
    m = js(MENU)
    ok("a menu entry held and moved", js(ON) and m.index("find") == std.index("cal"), m)
    ok("no screen opened", js("ui.view") == "res")
    h.drag("#nav [data-v=ana]", "#nav [data-v=board]", ms=20)
    m = js(MENU)
    ok("while it runs a drag starts at once", m.index("ana") == 1, m)
    ok("the Dashboard has no minus, Customize stands apart", js("!document.querySelector('#nav [data-v=dash] .arr-x')&&!document.querySelector('#nav2 .arr-x')&&!!document.querySelector('#nav2 [data-v=set]')"))
    h.tap("#nav [data-v=flow] .arr-x")
    ok("minus hides a menu entry", "flow" not in js(MENU) and "Workflow" in js("$('arrHid').innerText"))
    h.tap("#nav [data-v=agents] .arr-x")
    js("$('toasts').innerHTML=''")
    h.tap("[data-act=arr-back][data-arg='screen:flow']")
    ok("plus brings back only that one", "flow" in js(MENU) and "agents" not in js(MENU), js(MENU))
    js("document.querySelector('#nav [data-v=board]').focus()")
    p.keyboard.press("ArrowDown")
    t.wait(150)
    ok("the keyboard in the menu", js("document.activeElement.dataset.v") == "board" and js("$('arrSay').textContent").strip() == "Applications, place 4 of 10", js("$('arrSay').textContent"))
    p.keyboard.press("Home")
    m = js(MENU)
    h.tap("#nav2 [data-v=set]")
    ok("Customize opens and ends it", js("ui.view") == "set" and not js(ON))
    js("custGo('screens','')")
    t.wait(300)
    c = js("[...document.querySelectorAll('#custBody [data-chg=scr-show]')]").__len__() and js("[...document.querySelectorAll('#custBody [data-chg=scr-show]')].filter(e=>e.checked).map(e=>e.dataset.arg)")
    ok("Customize > Screens shows the same menu", c == m, [c, m])
    if js("innerHeight") >= 700 and A.shots:
        p.screenshot(path=os.path.join(A.shots, "cust-1280.png"))
    js("sessionStorage.setItem('keep',JSON.stringify(__fakeDb.config||{}))")
    p.reload()
    t.ready()
    ok("the menu after loading the page again", js(MENU) == m, js(MENU))
    # Escape during a drag puts it back
    h.hold("#nav [data-v=board]")
    h.move(*h.at("#nav [data-v=out]"))
    p.keyboard.press("Escape")
    t.wait(100)
    h.up()
    t.wait(200)
    ok("Escape during a drag puts it back", js(MENU) == m and js(ON), js(MENU))
    p.keyboard.press("Escape")
    # large text zooms the page: the held card stays under the mouse
    t.go("dash")
    js("cfgSet('look',{text:'l'})")
    t.wait(200)
    h.hold("#remCard h3")
    h.move(h.x - 260, h.y + 90)
    t.wait(150)
    g = h.at("#remCard h3")
    ok("the held card stays under the mouse, also with large text", abs(g[0] - h.x) < 14 and abs(g[1] - h.y) < 14, [g, h.x, h.y])
    p.keyboard.press("Escape")
    h.up()
    p.keyboard.press("Escape")
    js("cfgReset('look')")
    # many hidden things: the row goes sideways with a normal wheel
    t.go("dash")
    js("cfgSet('layout',{hidden:['flow','agents','ana','sched','cal','clients'],kpis:{hidden:['offer']}})")
    js("ACTS['arr-start']()")
    t.wait(200)
    faded = "(s=>s.maskImage!=='none'&&s.maskImage)(getComputedStyle($('arrHid')))"
    a = js(faded)
    p.mouse.move(*h.at("#arrHid"))
    for _ in range(8):
        p.mouse.wheel(0, 200)
        t.wait(40)
    t.wait(200)
    c = js("[...document.querySelectorAll('.arr-chip')].pop().dataset.arg")
    r = js("(b=>[document.querySelector('.arr-chip:last-child').getBoundingClientRect().right,b.right,scrollY])($('arrHid').getBoundingClientRect())")
    ok("the wheel brings the last hidden thing into view, the page stays", r[0] <= r[1] + 1 and r[2] == 0, r)
    ok("a faded edge says that more follows", a and js(faded) and a != js(faded), [a, js(faded)])
    h.tap(f"[data-act=arr-back][data-arg='{c}']")
    ok("and its plus works", c.split(":")[1] in js(KPIS), [c, js(KPIS)])
    js("cfgReset('layout')")
    t.wait(200)
    ok("nothing hidden, no faded edge", js("$('arrHid').hidden") and not js("$('arrHid').matches('.l,.r')"))
    # the shortcuts end it and then do what they always do
    p.keyboard.press("Control+k")
    t.wait(200)
    ok("Ctrl+K ends it and goes to the search", not js(ON) and js("document.activeElement.id") == "q", js("document.activeElement.id"))
    p.keyboard.press("Escape")
    js("document.activeElement.blur();ACTS['arr-start']()")
    p.keyboard.press("Control+j")
    t.wait(450)
    ok("Ctrl+J ends it and opens the Assistant", not js(ON) and js("!!document.activeElement.closest('[class*=as-]')"), js("document.activeElement.outerHTML.slice(0,120)"))
    p.keyboard.press("Escape")
    t.wait(300)
    # the row of views in Applications
    t.go("board/board")
    h.drag("[data-tab=timeline]", "[data-tab=list]")
    ok("a view of Applications moved", js(VIEWS) == ["board", "timeline", "list", "companies", "tasks"], js(VIEWS))
    js("document.querySelector('[data-tab=board]').focus()")
    p.keyboard.press("Tab")
    ok("Tab goes to the next view while it runs", js("document.activeElement.dataset.tab") == "timeline", js("document.activeElement.outerHTML.slice(0,120)"))
    p.keyboard.press("ArrowRight")
    t.wait(150)
    ok("and the arrow keys move it", js(VIEWS) == ["board", "list", "timeline", "companies", "tasks"] and js("document.activeElement.dataset.tab") == "timeline", js(VIEWS))
    p.keyboard.press("Home")
    ok("Home doesn't open another view meanwhile", js("tabOf('board')") == "board")
    p.keyboard.press("ArrowLeft")
    t.wait(150)
    ok("the open view stays", js("tabOf('board')") == "board")
    h.tap("[data-act=arr-done]")
    ok("after Done Tab stops only at the open view, as before", js("[...document.querySelectorAll('[data-tabs=board] [data-tab]')].filter(e=>e.tabIndex===0).map(e=>e.dataset.tab)") == ["board"])
    h.tap("[data-tab=timeline]")
    ok("a tap opens the view", js("tabOf('board')") == "timeline")


def phone(t):
    p, js, h = t.page, t.js, Hand(t, True)
    common(t, h, True)
    t.go("cal")
    std = js(BAR)
    h.tap("#bnav [data-v=res]")
    ok("a tap in the bar opens the screen", js("ui.view") == "res")
    h.drag("#bnav [data-v=dash]", "#bnav [data-v=sched]")
    ok("an entry of the bar held and moved", js(BAR) == ["board", "res", "sched", "dash"], js(BAR))
    ok("no screen opened", js("ui.view") == "res" and js(ON))
    h.drag("#bnav [data-v=res]", "#bMore", ms=20)
    ok("dropped on More it goes there", js(BAR) == ["board", "sched", "dash"] and "res" in js(MORE), js(BAR))
    ok("its place stays empty", js("document.querySelectorAll('#bnav .arr-place').length") == 1)
    h.tap("#bMore")
    t.wait(450)
    ok("More opens while it runs", js("!!document.querySelector('#moreSheet.open')"))
    h.drag("#moreList [data-v=cal]", "#bnav .arr-place", ms=260)
    ok("from More into the empty place", js(BAR) == ["board", "sched", "dash", "cal"], js(BAR))
    h.drag("#moreList [data-v=find]", "#bnav [data-v=sched]", ms=260)
    ok("into a full bar: the two change places", js(BAR) == ["board", "find", "dash", "cal"] and "sched" in js(MORE), js(BAR))
    ok("More is still open", js("!!document.querySelector('#moreSheet.open')") and js("ui.view") == "res")
    a = js(MORE)
    h.drag(f"#moreList [data-v={a[0]}]", f"#moreList [data-v={a[2]}]", ms=260)
    ok("a row of More moved", js(MORE)[:3] == [a[1], a[2], a[0]], [a, js(MORE)])
    ok("Customize stays the last one and has no minus", js(MORE)[-1] == "set" and not js("!!document.querySelector('#moreList [data-v=set] .arr-x')"))
    b = js(MORE)
    h.hold("#bnav [data-v=dash]", 20)
    h.move(h.x, h.y - 10, 2)
    t.wait(80)
    h.move(*h.at(f"#moreList [data-v={b[1]}]", .5, .15))
    t.wait(150)
    if A.shots:
        p.screenshot(path=os.path.join(A.shots, "tomore-390.png"))
    h.up()
    t.wait(420)
    ok("from the bar to a place in More", js(BAR) == ["board", "find", "cal"] and js(MORE)[1] == "dash", [js(BAR), js(MORE)])
    if A.shots:
        h.hold(f"#moreList [data-v={b[2]}]", 300)
        h.move(*h.at("#bnav [data-v=find]"))
        t.wait(300)
        p.screenshot(path=os.path.join(A.shots, "more-390.png"))
        p.keyboard.press("Escape")
        h.up()
        t.wait(200)
    # the first rows: the list gets shorter and the sheet's close button slides under the finger
    for i in (1, 2):
        v = js("document.querySelector('#moreList .arr-x').closest('[data-v]').dataset.v")
        h.tap(f"#moreList [data-v={v}] .arr-x")
        ok(f"hiding the top row of More leaves the sheet open ({i})", v not in js(MORE) and js("!!document.querySelector('#moreSheet.open')") and js(ON), js(MORE))
    js("cfgSet('layout',{hidden:null})")
    js("$('toasts').innerHTML=''")
    t.wait(300)
    h.tap(f"#moreList [data-v={b[2]}] .arr-x")
    ok("minus hides a row of More", b[2] not in js(MORE) and js("!$('arrHid').hidden"))
    h.tap(".toast button")
    ok("and Undo brings it back", b[2] in js(MORE), js(MORE))
    h.tap("#moreClose")
    t.wait(450)
    h.tap("#bnav [data-v=find] .arr-x")
    ok("minus hides an entry of the bar", js(BAR) == ["board", "cal"] and "find" not in js(MORE), js(BAR))
    h.tap("[data-act=arr-back][data-arg='screen:find']")
    ok("plus brings it back", js(BAR) == ["board", "find", "cal"], js(BAR))
    js("document.querySelector('#bnav [data-v=cal]').focus()")
    p.keyboard.press("ArrowLeft")
    t.wait(150)
    ok("the keyboard in the bar", js(BAR) == ["board", "cal", "find"] and js("$('arrSay').textContent").strip() == "Calendar, place 2 of 3", js("$('arrSay').textContent"))
    h.tap("[data-act=arr-done]")
    ok("Done", not js(ON))
    m, bar = js(MORE), js(BAR)
    js("custGo('screens','')")
    t.wait(300)
    got = js("[...document.querySelectorAll('#custBody select[data-chg=scr-tab]')].map(e=>e.value).filter(Boolean)")
    ok("Customize > Screens shows the same bar", got == bar, got)
    if A.shots:
        p.screenshot(path=os.path.join(A.shots, "cust-390.png"))
    js("sessionStorage.setItem('keep',JSON.stringify(__fakeDb.config||{}))")
    p.reload()
    t.ready()
    ok("bar and More after loading the page again", js(BAR) == bar and js(MORE) == m, [js(BAR), js(MORE)])
    # it also starts on a row of More, with large text (that zooms the page), and on the views of Applications
    js("cfgSet('look',{text:'l'})")
    h.tap("#bMore")
    t.wait(450)
    a = js(MORE)
    h.hold(f"#moreList [data-v={a[1]}]")
    ok("holding a row of More starts it", js(ON))
    h.move(*h.at(f"#moreList [data-v={a[3]}]"))
    t.wait(150)
    g = js("(()=>{const r=document.querySelector('.arr-ghost .tile').getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2]})()")
    ok("the held icon stays under the finger, also with large text", abs(g[0] - h.x) < 14 and abs(g[1] - h.y) < 30, [g, h.x, h.y])
    h.up()
    t.wait(400)
    ok("and it moved, nothing opened", js(MORE).index(a[1]) == 3 and js("!!document.querySelector('#moreSheet.open')"), [a, js(MORE)])
    p.keyboard.press("Escape")
    h.tap("#moreClose")
    t.wait(450)
    js("cfgReset('look')")
    t.go("board/list")
    h.drag("[data-tab=companies]", "[data-tab=board]")
    ok("a view of Applications moved with a finger", js(VIEWS)[0] == "companies" and js("tabOf('board')") == "list", js(VIEWS))
    h.tap("[data-act=arr-done]")
    # the page still scrolls while it runs, and at the edge it scrolls by itself
    t.go("dash")
    h.hold("#kpis [data-kpi-id=sent]")
    h.up()
    t.wait(200)
    js("scrollTo(0,0)")
    x, y = h.at("[data-card-id=today]", .5, .8)
    h.down(x, y)
    h.move(x, y - 220, 8)
    h.up()
    t.wait(400)
    ok("a swipe scrolls the page while it runs", js("scrollY") > 80 and js(CARDS)[0] == "today", [js("scrollY"), js(CARDS)])
    js("scrollTo(0,0)")
    t.wait(150)
    h.hold("[data-card-id=today] h3", 300)
    h.move(h.x, js("document.querySelector('#bnav').getBoundingClientRect().top") - 12, 12)
    t.wait(1500)
    ok("at the edge the page scrolls by itself", js("scrollY") > 60, js("scrollY"))
    h.up()
    t.wait(450)
    ok("and the card lands at the end", js(CARDS)[-1] == "today", js(CARDS))
    h.tap("[data-act=arr-done]")


def extras(w):
    """a client's view, view only, dark, reduced motion"""
    finger = w <= 860
    zone = "#bnav" if finger else "#nav"
    with session(w=w, q="clients", rebuild=False) as t:
        h = Hand(t, finger)
        t.js("openClient('nora')")
        t.wait(700)
        t.js("__writes.splice(0)")
        h.drag(f"{zone} [data-v=board]", f"{zone} [data-v=dash]", fy=.4, ty=.4)
        ok("a client's view: the bar says it is for everybody", t.js("$('arrFor').checkVisibility()"))
        wr = t.js("JSON.stringify(__writes)")
        ok("and it is saved with the shared settings, as in Customize", "config/layout" in wr and "clients/nora" not in wr, wr)
        t.js("openClient('')")
        t.wait(500)
        ok("another person ends it", not t.js(ON))
        ok("no errors (client)", not (e := t.errors()), e)
    with session(w=w, q="readonly", theme="dark", rebuild=False) as t:
        t.wait(400)
        h = Hand(t, finger)
        t.go("dash")
        t.js("setReadOnly()")
        h.hold("#kpis [data-kpi-id=sent]")
        h.up()
        t.wait(200)
        ok("view only: a hold starts nothing", not t.js(ON))
        t.js("custGo('screens','')")
        t.wait(200)
        ok("view only: Rearrange is off", t.js("document.querySelector('[data-act=arr-start]').disabled"))
    with session(w=w, theme="dark", rebuild=False) as t:
        h = Hand(t, finger)
        t.page.emulate_media(reduced_motion="reduce", color_scheme="dark")
        t.go("dash")
        h.drag("#kpis [data-kpi-id=sent]", "#kpis [data-kpi-id=interview]")
        ok("reduced motion: it works", t.js(KPIS)[:2] == ["interview", "sent"], t.js(KPIS))
        ok("and nothing wiggles", t.js("document.getAnimations().filter(a=>a.playState==='running').length") == 0, t.js("document.getAnimations().map(a=>a.animationName||a.constructor.name)"))
        a = {k: v for k, v in t.js("AJT.audit()").items() if v}
        ok("dark: easy to read, large enough", not a, a)
        ok("no errors (dark)", not (e := t.errors()), e)
    # the settings can hold Customize in the middle of the order, and the standard can have empty lists for the boxes and the views
    with session(w=w, rebuild=False) as t:
        h = Hand(t, finger)
        t.js("AJDEF.config.layout.kpis.order=[];AJDEF.config.layout.views=[];cfgMemo={}")
        t.go("board/board")
        t.js("ACTS['arr-start']()")
        t.go("board/board")
        h.hold("[data-tab=list]")
        h.up()
        t.wait(200)
        ok("empty lists in the standard settings: Reset is off", t.js(ON) and t.js("$('arrReset').disabled"))
        t.go("dash")
        h.hold("#kpis [data-kpi-id=sent]")
        h.up()
        t.wait(200)
        ok("and on the Dashboard too", t.js(ON) and t.js("$('arrReset').disabled"))
        t.js("cfgSet('layout',{order:['dash','board','set','find','res','out']})")
        t.wait(200)
        if finger:
            h.tap("#bMore")
            t.wait(450)
        z, box = (MORE, "#moreList") if finger else (MENU, "#nav")
        ok("Customize is the last one, whatever the settings say", t.js("screens().pop().id") == "set" and (not finger or t.js(MORE)[-1] == "set"), t.js(z))
        h.drag(f"{box} [data-v=find]", f"{box} [data-v=cal]", ms=260)
        m = t.js(z)
        ok("and dragging works", m.index("find") == m.index("cal") + 1 and not t.js("document.querySelectorAll('.arr-ghost,.arr-gap,.arr-drag,.arr-gone').length") and "find" in t.js(SAVED), m)
        ok("no errors (order)", not (e := t.errors()), e)
    # the database says no: the account may only look
    with session(w=w, rebuild=False) as t:
        h = Hand(t, finger)
        t.go("dash")
        t.js("ACTS['arr-start']();__fakeFail=true")
        t.wait(200)
        h.drag("#kpis [data-kpi-id=sent]", "#kpis [data-kpi-id=offer]", ms=260)
        t.wait(300)
        ok("a refused save ends it and puts the order back", not t.js(ON) and not t.js("canEdit") and t.js(KPIS)[0] == "sent" and not t.js("document.querySelectorAll('.arr-x').length"), t.js(KPIS))
        ok("and says why", "Couldn't save" in t.js("$('toasts').innerText"), t.js("$('toasts').innerText"))


for w in ([A.w] if A.w else [1280, 390]):
    print(f"--- {w}")
    with session(w=w, rebuild=False) as t:
        t.page.context.add_init_script(KEEP)
        (desk if w > 860 else phone)(t)
        ok("no errors", not (e := t.errors()), e)
    with session(w=w, rebuild=False) as t:
        t.go("dash")
        t.js("cfgSet('layout',{hidden:['flow','agents'],kpis:{hidden:['offer']}})")
        t.js("ACTS['arr-start']()")
        t.wait(500)
        a = {k: v for k, v in t.js("AJT.audit()").items() if v}
        ok("light: easy to read, large enough", not a, a)
        if A.shots:
            for th in ("light", "dark"):
                t.page.emulate_media(color_scheme=th)
                t.wait(300)
                t.page.screenshot(path=os.path.join(A.shots, f"arr-{w}-{th}.png"))
            h = Hand(t, w <= 860)
            h.hold("[data-card-id=rem] h3", 300)
            h.move(h.x - (0 if w <= 860 else 300), h.y + 130)
            t.wait(300)
            t.page.screenshot(path=os.path.join(A.shots, f"drag-{w}.png"))
            h.up()
    extras(w)
print("OK" if not bad else f"{len(bad)} problems:\n  " + "\n  ".join(bad))
sys.exit(1 if bad else 0)

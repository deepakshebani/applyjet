#!/usr/bin/env python3
"""harness.py: test the dashboard in a real browser with made-up data. Builds web/dist/test.html first.

  python web/test/harness.py shot --at sched/runs --w 390 --theme dark --out x.png [--full] [--big]
  python web/test/harness.py audit  [--at board,sched/plan] [--w 390]     sideways scroll, cut text, small targets, faint text, labels
  python web/test/harness.py wheel  [--at ...]                            real mouse wheel over a grid of points on every screen
  python web/test/harness.py touch  [--at ...]                            real touch swipes at phone size
  python web/test/harness.py crawl  [--at ...] [--w 390]                  clicks every control: reached? did something happen? any error?
  python web/test/harness.py selects [--at ...]                           picks every option of every drop-down
  python web/test/harness.py eval "js" [--at ...]                         run something in the page and print the result

--at takes screens as id or id/tab (ids: dash board find res out clients cal sched ana agents flow set; tabs come from the page; board/list picks an
Applications view; set/resume opens a part of Customize). Leave it out for all. Common options: --big --q "readonly&nodl" --theme light|dark
--webkit --no-build --json. Exit code 1 = problems found.

From a script:  import sys; sys.path.insert(0,"web/test"); from harness import session
                with session(w=390, q="big") as t: t.go("sched/runs"); t.page.click("#ctlRunNow"); print(t.js("__writes"), t.errors())
Only two browsers run at once on this computer (a file lock makes others wait), so close a session as soon as you can.
"""
import argparse, contextlib, functools, glob, hashlib, http.server, json, os, subprocess, sys, tempfile, threading, time, urllib.request

try:
    import msvcrt
    hold = lambda f, on: msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK if on else msvcrt.LK_UNLCK, 1)
except ImportError:  # Mac and Linux
    import fcntl
    hold = lambda f, on: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB if on else fcntl.LOCK_UN)

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.dirname(HERE)
os.environ.setdefault("APPLYJET_PROFILE", os.path.join(os.path.dirname(WEB), "profile.example"))  # the page and the tools show the same made-up person
DIST = os.path.join(WEB, "dist")
CACHE = os.path.join(tempfile.gettempdir(), "aj_cdn_cache")
CDN = ("cdnjs.cloudflare.com", "cdn.jsdelivr.net", "unpkg.com")
SCREENS = ["dash", "board", "find", "res", "out", "clients", "cal", "sched", "ana", "agents", "flow", "set"]


def build():
    if os.environ.get("AJ_NO_BUILD"):  # several tests at the same time use the page that is there
        return
    r = subprocess.run([sys.executable, os.path.join(WEB, "build.py"), "--test", "--out", os.path.join(DIST, "page.html")], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        sys.exit("BUILD FAILED\n" + r.stdout + r.stderr)


@contextlib.contextmanager
def slot(n=2, wait=1500):
    """at most n browsers at once on this computer"""
    t0 = time.time()
    while True:
        for i in range(n):
            f = open(os.path.join(tempfile.gettempdir(), f"aj_browser_{i}.lock"), "a+")
            try:
                f.seek(0)
                hold(f, True)
            except OSError:
                f.close()
                continue
            try:
                yield
            finally:
                try:
                    f.seek(0)
                    hold(f, False)
                except OSError:
                    pass
                f.close()
            return
        if time.time() - t0 > wait:
            raise SystemExit("no free browser slot")
        time.sleep(1)


def chromium():
    """the newest headless Chromium that Playwright has on this computer (None = Playwright's own choice)"""
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright")
    found = sorted(glob.glob(os.path.join(base, "chromium_headless_shell-*", "*", "chrome-headless-shell.exe")))
    return found[-1] if found else None


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def cdn(route):
    """library files are fetched once and then served from disk"""
    url = route.request.url
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, hashlib.sha1(url.encode()).hexdigest() + ".js")
    if not os.path.exists(p):
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
            body = r.read()
        with open(p, "wb") as f:
            f.write(body)
    with open(p, "rb") as f:
        route.fulfill(body=f.read(), content_type="text/javascript", headers={"access-control-allow-origin": "*"})


class Tester:
    def __init__(self, page, cdp, url=""):
        self.page, self.cdp, self.url = page, cdp, url

    def fresh(self, at=None):
        """load the page again with nothing remembered (settings, filters, open tabs), then open a screen"""
        self.page.evaluate("try{localStorage.clear()}catch(e){}")
        self.page.goto(self.url)
        self.ready()
        if at:
            self.go(at, 120)

    def ready(self):
        """wait until the made-up data is on the page"""
        for _ in range(60):
            if self.js("typeof AJT!=='undefined'&&typeof rows!=='undefined'&&(rows.length>0||/nodb|empty/.test(location.search))"):
                break
            self.wait(25)
        self.wait(90)

    def js(self, code, arg=None):
        return self.page.evaluate(code, arg)

    def errors(self):
        return self.js("__errs.splice(0)")

    def wait(self, ms=200):
        self.page.wait_for_timeout(ms)

    def go(self, at, settle=350):
        """open a screen: "sched", "sched/runs", "board/list", "set/resume", "set/prompts/cover_letter" """
        v, _, sub = at.partition("/")
        self.js("""([v,s])=>{AJT.closeAll();if(v==="set"){const[a,...b]=s.split("/");custGo(a||"",b.join("/"))}else if(v==="board"){if(s){ui.mode=s}show("board");renderBoard()}else show(v,s||undefined);scrollTo(0,0)}""", [v, sub])
        self.wait(settle)

    def places(self):
        """every screen with every tab inside it"""
        out = []
        for v in SCREENS:
            if v == "board":
                out += ["board/" + m for m in self.js("MODES")]
            elif v == "set":
                parts = self.js("CUST.map(p=>p.id)")
                out += (["set"] if self.js("innerWidth<=860") else []) + ["set/" + p for p in parts]
            else:
                tabs = self.js("v=>tabsOf(v)", v)
                out += [v + "/" + t for t in tabs] or [v]
        return out


@contextlib.contextmanager
def session(w=1280, h=None, q="", theme="", webkit=False, touch=None, rebuild=True):
    from playwright.sync_api import sync_playwright
    if rebuild:
        build()
    h = h or (844 if w <= 860 else 800)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=DIST))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with slot(), sync_playwright() as pw:
            b = pw.webkit.launch() if webkit else pw.chromium.launch(executable_path=chromium())
            try:
                phone = touch if touch is not None else w <= 860
                c = b.new_context(viewport={"width": w, "height": h}, has_touch=phone, is_mobile=phone and not webkit, color_scheme="dark" if theme == "dark" else "light", accept_downloads=False)
                for host in CDN:
                    c.route("**://" + host + "/**", cdn)
                with open(os.path.join(HERE, "probe.js"), encoding="utf-8") as f:
                    c.add_init_script("addEventListener('DOMContentLoaded',()=>{" + f.read() + "\n})")
                page = c.new_page()
                url = f"http://127.0.0.1:{srv.server_address[1]}/test.html" + ("?" + q if q else "")
                page.goto(url)
                t = Tester(page, None if webkit else c.new_cdp_session(page), url)
                t.ready()
                t.wait(300)
                yield t
            finally:
                b.close()
    finally:
        srv.shutdown()


def wheel(t, at):
    """turn a real mouse wheel over a grid of points; the page must move wherever the pointer is"""
    bad = []
    size = t.js("({w:innerWidth,h:innerHeight,x:document.querySelector('.main').getBoundingClientRect().left,max:document.documentElement.scrollHeight-innerHeight})")
    if size["max"] < 40:
        return bad
    for y in sorted({0, size["max"] // 3, 2 * size["max"] // 3, size["max"]}):
        for fx in (.12, .5, .88):
            for fy in (.3, .55, .8):
                t.js("y=>scrollTo(0,y)", y)
                x, py = size["x"] + (size["w"] - size["x"]) * fx, size["h"] * fy
                t.page.mouse.move(x, py)
                t.page.mouse.wheel(0, 240 if y < size["max"] - 40 else -240)
                for _ in range(12):
                    t.wait(16)
                    if abs(t.js("scrollY") - y) > 20:
                        break
                else:
                    bad.append(f"y={y} point {int(x)},{int(py)} over " + t.js("([x,y])=>AJT.sel(document.elementFromPoint(x,y))", [x, py]))
    return bad


def swipe(t, x, y, dy):
    """a real finger: down, ten moves, up"""
    send = lambda kind, pts: t.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": pts})
    send("touchStart", [{"x": x, "y": y}])
    for i in range(1, 11):
        send("touchMove", [{"x": x, "y": y + dy * i / 10}])
        t.wait(10)
    send("touchEnd", [])


def touch(t, at):
    """swipe up with a finger at many points: the page must move wherever the finger starts"""
    bad = []
    size = t.js("({w:innerWidth,h:innerHeight,max:document.documentElement.scrollHeight-innerHeight})")
    if size["max"] < 40:
        return bad
    for y in sorted({0, size["max"] // 3, 2 * size["max"] // 3}):
        for fx in (.2, .5, .8):
            for fy in (.38, .62):
                t.js("y=>scrollTo(0,y)", y)
                t.wait(50)
                x, py = size["w"] * fx, size["h"] * fy
                over = t.js("([x,y])=>AJT.sel(document.elementFromPoint(x,y))", [x, py])
                swipe(t, x, py, -min(200, py - 60))
                t.wait(70)
                if abs(t.js("scrollY") - y) < 20:
                    bad.append(f"y={y} finger at {int(x)},{int(py)} over {over}")
                t.js("AJT.closeAll()")
    return bad


def crawl(t, at, root=None, before=""):
    """click every control with a real mouse, each on a freshly loaded page; report the ones that can't be reached, do nothing, or raise an error"""
    bad, seen = [], set()

    def start():
        t.fresh(at)
        if before:
            t.js(before)
            t.wait(400)
        t.js("window.__opened=[];window.open=u=>{__opened.push(u);return null}")

    start()
    items = t.js("r=>AJT.controls(r)", root)
    for it in items:
        k = (it["key"], it["n"])
        if k in seen or it["off"] or (it["n"] > 2 and not it["key"].startswith("#")):
            continue
        seen.add(k)
        if it["tag"] == "a" and it["href"].startswith("https://"):
            continue
        name = f"{it['sel']} '{it['say']}'"
        if it["tag"] == "a" and it["href"] in ("#", ""):
            bad.append(name + ": link goes nowhere")
            continue
        start()
        t.errors()
        p = None
        for _ in range(30):
            p = t.js("([r,k,n])=>{const e=AJT.find(r,k,n);return e?AJT.hit(e):null}", [root, it["key"], it["n"]])
            if p:
                break
            t.wait(40)
        if not p:
            bad.append(name + ": not there after loading the page again")
            continue
        if not p["ok"]:
            bad.append(name + f": covered by {p['by']}")
            continue
        before_ = after = t.js("AJT.state()")
        t.page.mouse.click(p["x"], p["y"])
        for _ in range(16):
            t.wait(40)
            after = t.js("AJT.state()")
            if after != before_:
                break
        t.wait(80)
        if after == before_:
            on = t.js("([r,k,n])=>{const e=AJT.find(r,k,n);return!!e&&(e.getAttribute('aria-pressed')==='true'||e.getAttribute('aria-selected')==='true'||e.getAttribute('aria-current')==='page'||e.getAttribute('aria-current')==='true')}", [root, it["key"], it["n"]])
            if not on:
                bad.append(name + ": nothing happens")
        for e in t.errors():
            bad.append(name + ": ERROR " + e)
    return bad


def selects(t, at):
    bad = []
    n = t.js("[...document.querySelectorAll('.view:not([hidden]) select')].filter(AJT.vis).length")
    for i in range(n):
        info = t.js("i=>{const s=[...document.querySelectorAll('.view:not([hidden]) select')].filter(AJT.vis)[i];return s?{sel:AJT.sel(s),off:s.disabled,o:[...s.options].map(o=>o.value)}:null}", i)
        if not info:
            continue
        if not info["o"]:
            bad.append(info["sel"] + ": no options")
        if info["off"]:
            continue
        for v in info["o"][:40]:
            t.js("""([i,v])=>{const s=[...document.querySelectorAll('.view:not([hidden]) select')].filter(AJT.vis)[i];if(!s)return;s.value=v;s.dispatchEvent(new Event('input',{bubbles:true}));s.dispatchEvent(new Event('change',{bubbles:true}))}""", [i, v])
            t.wait(60)
            for e in t.errors():
                bad.append(f"{info['sel']} = {v!r}: ERROR {e}")
            t.js("AJT.closeAll()")
        t.fresh(at)
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["shot", "audit", "wheel", "touch", "crawl", "selects", "eval"])
    ap.add_argument("code", nargs="?")
    ap.add_argument("--at", default="")
    ap.add_argument("--w", type=int, default=0)
    ap.add_argument("--h", type=int, default=0)
    ap.add_argument("--q", default="")
    ap.add_argument("--big", action="store_true")
    ap.add_argument("--theme", default="")
    ap.add_argument("--root", default="", help="crawl: a CSS selector to click inside, e.g. '#drawer'")
    ap.add_argument("--before", default="", help="js to run after opening the screen, e.g. \"openDrawer('app003')\"")
    ap.add_argument("--out", default="shot.png")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--webkit", action="store_true")
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--part", default="", help="1/2 = the first half of the screens: run 1/2 and 2/2 at the same time to finish sooner")
    a = ap.parse_args()
    q = "&".join(x for x in ("big" if a.big or a.cmd in ("wheel", "touch") else "", a.q) if x)
    w = a.w or (390 if a.cmd == "touch" else 1280)
    problems = {}
    with session(w, a.h or None, q, a.theme, a.webkit, rebuild=not a.no_build) as t:
        start = t.errors()
        if start:
            problems["load"] = start
        ats = [x for x in a.at.split(",") if x] or (["dash"] if a.cmd in ("shot", "eval") else t.places())
        if a.part:
            k, n = map(int, a.part.split("/"))
            ats = ats[k - 1::n]
        for at in ats:
            t.go(at)
            if a.before:
                t.js(a.before)
                t.wait(500)
            if a.cmd == "shot":
                out = a.out if len(ats) == 1 else a.out.replace(".png", "-" + at.replace("/", "-") + ".png")
                t.page.screenshot(path=out, full_page=a.full)
                print(out)
            elif a.cmd == "eval":
                print(json.dumps(t.js(a.code), ensure_ascii=False, indent=1))
            elif a.cmd == "audit":
                r = {k: v for k, v in t.js("AJT.audit()").items() if v}
                b = t.js("AJT.boxes()")
                if b:
                    r["boxes"] = b
                if r:
                    problems[at] = r
            else:
                r = {"wheel": wheel, "touch": touch, "selects": selects}[a.cmd](t, at) if a.cmd != "crawl" else crawl(t, at, a.root or None, a.before)
                if r:
                    problems[at] = r
            e = t.errors()
            if e:
                problems.setdefault(at + " errors", []).extend(e)
    if a.cmd in ("shot", "eval") and not problems:
        return
    if a.json:
        print(json.dumps(problems, ensure_ascii=False, indent=1))
    elif not problems:
        print("OK: no problems on " + ", ".join(ats))
    else:
        for at, r in problems.items():
            print("== " + at)
            for k, v in (r.items() if isinstance(r, dict) else [("", r)]):
                for x in v:
                    print("  " + (k + ": " if k else "") + str(x))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

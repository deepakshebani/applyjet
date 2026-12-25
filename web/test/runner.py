#!/usr/bin/env python3
"""runner.py: what the page says about the cloud runner, from what the runs write in settings/cloud.

  python web/test/runner.py               build, then all checks        python web/test/runner.py --no-build --w 390 --theme dark

A run that is at work, one that was stopped, a pause, a problem and silence each have their own words, on Schedule (Runs), the Dashboard and Agents.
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


H = 60  # minutes
AGO = "m=>m===null?null:new Date(Date.now()-m*6e4).toISOString()"
SET = "([c,k])=>{const ago=" + AGO + ";cloud={ok:true,summary:'Two jobs.',...c,last_run:ago(c.last_run),last_check:ago(c.last_check),running_since:ago(c.running_since)};" \
      "cloudCtl={...CTL_DEF,...k};cloudRuns=[];cloudFire()}"
CLOCK = "m=>new Date(Date.now()-m*6e4).toLocaleTimeString('en-IE',{timeZone:appTZ(),hour:'2-digit',minute:'2-digit'})"

# what the runs wrote (minutes ago), the switches -> the state, its label, words in the text
CASES = [("nothing to do, all is well", dict(last_run=20 * H, last_check=30, running_since=None), {}, "on", "Working", "Next check"),
         ("a run is at work", dict(last_run=20 * H, last_check=40, running_since=40), {}, "busy", "At work", "At work since "),
         ("at work, and paused meanwhile", dict(last_run=20 * H, last_check=40, running_since=40), {"paused": True}, "busy", "At work", "in the run after this one"),
         ("the clock here is 3 minutes behind", dict(last_run=20 * H, last_check=0, running_since=-3), {}, "busy", "At work", "At work since "),
         ("the last run had a problem and a new one is at work", dict(last_run=2 * H, last_check=1, running_since=1, ok=False), {}, "busy", "At work", "At work since "),
         ("it never ended", dict(last_run=20 * H, last_check=20, running_since=4 * H, ok=False, summary="The run was stopped before its end."), {}, "problem", "Problem", "stopped before its end"),
         ("an old start is no work", dict(last_run=30 * H, last_check=28 * H, running_since=28 * H), {}, "silent", "Not running", "It stopped on"),
         ("paused", dict(last_run=20 * H, last_check=30, running_since=None), {"paused": True}, "paused", "Paused", "still does what you ask for"),
         ("no time, or words that are none", dict(last_run=20 * H, last_check=30, running_since=None), {}, "on", "Working", "Last check")]

with session(w=A.w, theme=A.theme, rebuild=False) as t:
    p = t.page
    for name, c, k, key, label, words in CASES:
        t.js(SET, [c, k])
        s = t.js("cloudState()")
        ok(f"{name}: {label}", (s["k"], s["l"]) == (key, label) and words in s["text"] and "undefined" not in s["text"] + s["short"] and "Invalid" not in s["text"], s)
        if key == "busy":
            ok(f"{name}: since when", t.js(CLOCK, c["running_since"]) in s["text"] and s["ok"] and not s["fix"], s)
    t.js("cloud.running_since='soon';cloudFire()")
    ok("a word that is no time", t.js("cloudState().k") == "on", t.js("cloudState()"))

    # on the screens, from the database
    now = "(async m=>{const db=await claude.use('db');await db.doc('settings/cloud').update({running_since:m===null?null:new Date(Date.now()-m*6e4).toISOString(),last_check:new Date().toISOString()})})"
    for at, box in (("sched/runs", "#runState"), ("dash", "#tdState"), ("agents", ".view:not([hidden]) .irow.inav >> nth=0")):
        t.go(at)
        t.js(now + "(25)")
        t.wait(300)
        text = p.locator(box).inner_text()
        ok(f"{at}: at work", "at work" in text.lower(), text)
        if at == "sched/runs":
            ok("sched/runs: Pause is there while it works", p.locator('#runState [data-act="run-pause"]').is_visible() and p.locator("#runState .pill").get_attribute("data-c") == "blue")
            a = {k: v for k, v in t.js("AJT.audit()").items() if v}
            ok("sched/runs: nothing cut off, faint or too small", not a, a)
        t.js(now + "(null)")
        t.wait(300)
        text = p.locator(box).inner_text()
        ok(f"{at}: done", "at work" not in text.lower(), text)
    e = t.errors()
    ok("no errors on the page", not e, e)

print(f"{len(bad)} problems" if bad else "All right")
sys.exit(bool(bad))

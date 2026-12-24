#!/usr/bin/env python3
"""tidy.py: Customize > Backup > Tidy up, with real clicks on made-up leftovers.

  python web/test/tidy.py               build, then all checks        python web/test/tidy.py --no-build --w 390

What matters most: two jobs that only look the same are never joined, nothing changes before a click, and Undo brings everything back exactly.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import build, session

ap = argparse.ArgumentParser()
ap.add_argument("--w", type=int, default=1280)
ap.add_argument("--no-build", action="store_true")
A = ap.parse_args()
bad = []
if not A.no_build:
    build()


def ok(name, cond, x=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "   " + str(x)[:500]))
    if not cond:
        bad.append(name)


# leftovers: d = days ago
MAKE = r"""async()=>{const db=await claude.use("db"),d=n=>AJD.addD(AJD.today(),-n),t=n=>new Date(Date.now()-n*864e5).toISOString(),put=(c,id,v)=>db.collection(c).doc(id).set(v);
const J=(id,company,role,status,more)=>put("applications",id,{company,role,status,...more});
/* the same job: company and role, one from LinkedIn and one from the company's own site */
await J("t1a","Harbour Foods","Sales Executive","tailored",{link:"https://www.linkedin.com/jobs/view/4012345678",notes:"From LinkedIn",created:t(9),jd:"The whole job ad",activity:[{type:"created",from:null,to:"tailored",note:"",at:t(9)}]});
await J("t1b","Harbour Foods","Sales executive ","applied",{date:d(5),notes:"Sent on their site",created:t(5),activity:[{type:"status",from:"tailored",to:"applied",note:"",at:t(5)}],email_date:d(6),email_summary:"We have your application"});
/* the same own link, other words */
await J("t2a","Quay Bank","BDR","rejected",{link:"https://quaybank.example/jobs/778812?utm_source=x",date:d(20),email_tone:"negative",email_date:d(3),email_summary:"Not this time",created:t(20)});
await J("t2b","Quay Bank Ireland","Business Development Rep","applied",{link:"https://quaybank.example/jobs/778812",date:d(20),follow_up:d(1),created:t(21),custom:{shift:"early"}});
/* these only look the same: a general careers page, two openings on one site, two places, sent twice in different months */
await J("n1a","Tara Tech","Account Manager","applied",{link:"https://taratech.example/careers/jobs/all",date:d(3)});await J("n1b","Tara Tech","Sales Engineer","applied",{link:"https://taratech.example/careers/jobs/all",date:d(3)});
await J("n2a","Liffey Media","Account Executive","shortlisted",{link:"https://liffey.example/jobs/100001"});await J("n2b","Liffey Media","Account Executive","shortlisted",{link:"https://liffey.example/jobs/100002"});
await J("n3a","Burren Labs","SDR","shortlisted",{location:"Dublin, Ireland"});await J("n3b","Burren Labs","SDR","shortlisted",{location:"Galway, Ireland"});
await J("n4a","Slaney Soft","SDR","rejected",{date:d(90)});await J("n4b","Slaney Soft","SDR","applied",{date:d(4)});
/* a rejection by email, still open; one was sent again after that mail */
await J("l1","Nore Retail","Inside Sales","applied",{date:d(15),email_tone:"negative",email_date:d(2),email_summary:"We chose somebody else"});
await J("l2","Suir Energy","Account Manager","tailored",{email_tone:"negative",email_date:d(4),email_summary:"The role is filled"});
await J("l3","Boyne Labs","SDR","applied",{date:d(1),email_tone:"negative",email_date:d(30),email_summary:"Not this time"});
await put("resumes","r-t1a",{company:"Harbour Foods",role:"Sales Executive",app_id:"t1a",md:"# x",status:"ok"});await put("outreach","o-t1a",{company:"Harbour Foods",person:"A B",app_id:"t1a",status:"sent",created:t(8)});await put("contacts","c-t1a",{name:"A B",company:"Harbour Foods",app_id:"t1a",created:t(8)});
/* old records: 70 empty mail checks, more than the page follows by itself */
for(let i=0;i<70;i++)await put("cloud_runs","old"+i,{mode:"gmail",ok:true,trigger:"schedule",started:t(9+i/20),finished:t(9+i/20),duration_min:1,summary:"Gmail scan found no new employer replies.",rejections:[],interviews:[],jobs_added:[],requests_done:0});
await put("cloud_runs","keepnew",{mode:"gmail",ok:true,trigger:"schedule",started:t(2),summary:"Gmail scan found no new employer replies."});
await put("cloud_runs","keepbad",{mode:"gmail",ok:false,trigger:"schedule",started:t(20),summary:"No access to Gmail"});
await put("cloud_runs","keepfull",{mode:"full",ok:true,trigger:"schedule",started:t(20),summary:"Nothing new today"});
await put("cloud_runs","keepfound",{mode:"gmail",ok:true,trigger:"schedule",started:t(20),summary:"No interviews, one rejection",rejections:["Nore Retail"]});
await put("requests","rq-old",{type:"find_jobs",status:"done",created:t(50),result:"x"});await put("requests","rq-new",{type:"find_jobs",status:"done",created:t(5),result:"x"});await put("requests","rq-wait",{type:"custom",text:"y",status:"pending",created:t(50)});
await put("agent_runs","ar-old",{agent:"scout",status:"done",started:t(50),ended:t(50),summary:"x"});await put("agent_events","ev-old",{agent:"scout",level:"info",status:"closed",msg:"x",ts:t(50)});await put("agent_events","ev-open",{agent:"scout",level:"bug",status:"open",msg:"still broken",ts:t(50)});
await new Promise(r=>setTimeout(r,150));__writes.length=0}"""
W = "__writes.splice(0)"
DB = "JSON.stringify(Object.fromEntries(['applications','resumes','outreach','contacts','cloud_runs','requests','agent_runs','agent_events'].map(c=>[c,Object.fromEntries(Object.entries(__fakeDb[c]).sort())])))"
with session(w=A.w, rebuild=False) as t:
    p = t.page
    tap = lambda s: (p.locator(s).first.click(), t.wait(450))
    box = lambda: t.js("(document.getElementById('tyB')||{innerText:'(closed)'}).innerText.replace(/\\s+/g,' ')")
    t.js("(" + MAKE + ")()"); before = t.js(DB)
    t.go("set/backup"); tap('[data-act="tidy"]'); f = t.js("AJ.tidy()")
    ok("a rejection by email that is still open", sorted(f["late"]) == ["l1", "l2"], f["late"])
    ok("doubles, and nothing that only looks like one", sorted(sorted(g) for g in f["twins"]) == [["t1a", "t1b"], ["t2a", "t2b"]], f["twins"])
    ok("the furthest one stays", sorted(g[0] for g in f["twins"]) == ["t1b", "t2a"], f["twins"])
    ok("all 70 empty checks, not only the last 60 runs", f["runs"] == 70, f["runs"]); ok("three finished records", f["done"] == 3, f["done"])
    ok("looking changes nothing", t.js(W) == [] and t.js(DB) == before)
    a = {k: v for k, v in t.js("AJT.audit()").items() if v}; ok("nothing cut off, faint or too small to tap", not a, a)

    # one tick off, then the button
    p.locator('.ty [data-arg="l2"][type="checkbox"]').click(); t.wait(100); ok("the button counts the ticks", "Set 1 to Rejected" in box(), box())
    tap('[data-act="ty-late"]'); d = "__fakeDb.applications."
    ok("one is Rejected, the other stays", t.js(d + "l1.status") == "rejected" and t.js(d + "l2.status") == "tailored", box()); ok("in the timeline", "rejection came by email" in t.js(f"JSON.stringify({d}l1.activity)"))
    tap('[data-act="ty-undo"]'); ok("Undo puts it back exactly", t.js(DB) == before, box()); ok("and says so", "as it was before" in box(), box())
    p.locator('.ty [data-arg="l2"][type="checkbox"]').click(); t.wait(100); tap('[data-act="ty-late"]'); ok("a job that was never sent gets no invented date", t.js(d + "l2.status") == "rejected" and not t.js(d + "l2.date"), t.js(d + "l2")); tap('[data-act="ty-undo"]')

    # doubles
    tap('[data-act="ty-twin"]'); t.wait(300); x = t.js(d + "t1b"); y = t.js(d + "t2a")
    ok("two are gone, two stay", t.js("['t1a','t1b','t2a','t2b'].filter(k=>__fakeDb.applications[k])") == ["t1b", "t2a"])
    ok("empty boxes are filled", x["link"].endswith("4012345678") and x["jd"] == "The whole job ad" and x["status"] == "applied" and "From LinkedIn" in x["notes"] and "Sent on their site" in x["notes"], x)
    ok("one history, oldest first", [q["type"] for q in x["activity"]] == ["created", "status", "note"], x["activity"]); ok("added on the first day", x["created"] < t.js("new Date(Date.now()-8*864e5).toISOString()"))
    ok("a rejected one gets no follow-up from its double", not y.get("follow_up") and y["status"] == "rejected" and y["custom"] == {"shift": "early"}, y)
    ok("resume, email and person moved along", t.js("[__fakeDb.resumes['r-t1a'].app_id,__fakeDb.outreach['o-t1a'].app_id,__fakeDb.contacts['c-t1a'].app_id]") == ["t1b"] * 3)
    tap('[data-act="ty-undo"]'); t.wait(400); ok("Undo brings both back exactly", t.js(DB) == before, t.js(W)[-3:])

    # old records
    tap('[data-act="ty-runs"]'); t.wait(500); ok("the empty checks are gone, the others stay", t.js("Object.keys(__fakeDb.cloud_runs).filter(k=>/^(old|keep)/.test(k)).sort()") == ["keepbad", "keepfound", "keepfull", "keepnew"], t.js("Object.keys(__fakeDb.cloud_runs).length"))
    tap('[data-act="ty-undo"]'); t.wait(500); ok("Undo brings all 70 back", t.js(DB) == before)
    tap('[data-act="ty-done"]'); ok("open requests and open faults stay", t.js("[!!__fakeDb.requests['rq-old'],!!__fakeDb.requests['rq-new'],!!__fakeDb.requests['rq-wait'],!!__fakeDb.agent_runs['ar-old'],!!__fakeDb.agent_events['ev-old'],!!__fakeDb.agent_events['ev-open']]") == [False, True, True, False, False, True])

    # a save that is refused, and one that is only slow
    t.js("__reset()"); t.wait(100); t.js("(" + MAKE + ")()"); before = t.js(DB); t.js("openTidy()"); t.wait(400); t.js("__fakeFail=true"); tap('[data-act="ty-twin"]'); t.wait(200)
    ok("refused: said, nothing changed", "could not be saved" in box() and t.js(DB) == before, box()); t.js("__fakeFail=false"); t.fresh("dash")
    ok("no errors", not (e := [q for q in t.errors() if "permission" not in q]), e)

    # all tidy, and with a client open only what is theirs
    t.js("openTidy()"); t.wait(400); s = box(); ok("all tidy", "All tidy" in s, s); t.js("closeSheet()")
with session(w=A.w, q="clients", rebuild=False) as t:
    t.js("(async()=>{const db=await claude.use('db');await db.doc('clients/nora/applications/z1').set({company:'Z',role:'Y',status:'applied',email_tone:'negative',email_date:AJD.today()});await db.collection('cloud_runs').doc('oldx').set({mode:'gmail',ok:true,trigger:'schedule',started:new Date(Date.now()-20*864e5).toISOString(),summary:'Nothing new'})})()"); t.wait(200)
    t.js("openClient('nora')"); t.wait(500); t.js(W); t.js("openTidy()"); t.wait(400); f = t.js("AJ.tidy()"); ok("client: her jobs, not the shared records", f == {"late": ["z1"], "twins": [], "runs": 0, "done": 0}, f)
    t.page.locator('[data-act="ty-late"]').click(); t.wait(400); w = t.js(W); ok("client: written below her record", [q[1] for q in w] == ["clients/nora/applications/z1"], w); ok("client: no errors", not (e := t.errors()), e)
print("all fine" if not bad else f"{len(bad)} failed: {bad}")
sys.exit(1 if bad else 0)

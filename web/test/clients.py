#!/usr/bin/env python3
"""clients.py: does every client stay apart? Opens the page with three made-up clients and uses it with real clicks.

  python web/test/clients.py            build, then all checks       python web/test/clients.py --w 390   the same at phone size
  python web/test/clients.py --no-build --part apart | manage | other      one part (they can run at the same time)

What matters most: whatever is changed while a client is open is written below clients/<id>/ (or to one of the lists that everybody shares),
nothing of one person is shown to another, and going back leaves the owner's data as it was.
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import build, session

ap = argparse.ArgumentParser()
ap.add_argument("--w", type=int, default=1280)
ap.add_argument("--no-build", action="store_true")
ap.add_argument("--part", default="apart,manage,other")
A = ap.parse_args()
bad = []
if not A.no_build:
    build()


def ok(name, cond, x=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "   " + str(x)[:400]))
    if not cond:
        bad.append(name)


W = "__writes.splice(0)"
ROOT_OK = ("clients/", "requests/", "settings/cloud_control", "config/look", "config/layout", "config/pipeline", "config/ai", "config/connections")
if "apart" in A.part:
    with session(w=A.w, q="clients", rebuild=False) as t:
        p = t.page
        names = "[...document.querySelectorAll('.clrow .clwho b')].map(x=>x.textContent)"
        owner = t.js("JSON.stringify([__fakeDb.applications,__fakeDb.config||{},__fakeDb.settings,__fakeDb.resumes,__fakeDb.projects,__fakeDb.workflow])")

        # the list
        t.go("clients"); t.wait(400)
        ok("three clients, the busy one first, the paused one last", t.js(names) == ["Omar Haddad", "Nora Byrne", "Mei Lin"], t.js(names))
        txt = lambda n: t.js(f"document.querySelectorAll('.clrow')[{n}].innerText").replace("\n", " ")
        ok("Nora: 2 of 4 today, 3 this week or fewer, 1 interview, 1 ready", "2 of 4 today" in txt(1) and "1 interview" in txt(1) and "1 ready to send" in txt(1), txt(1))
        ok("Omar is worked on now, 1 of 6", "Working now" in txt(0) and "1 of 6 today" in txt(0), txt(0))
        ok("Mei Lin waits for her agreement", "Agreement missing" in txt(2) and "Paused" not in txt(2), txt(2))
        ok("total of today", "3 of 10 sent today" in t.js("$('clBody').innerText"), t.js("$('clBody').innerText")[:200])
        t.js(W)

        # open Nora
        p.locator(".clgo", has_text="Nora Byrne").click(); t.wait(400)
        ok("her Dashboard opens", t.js("ui.view") == "dash" and t.js("clientId") == "nora")
        ok("the bar says who is open", p.locator("#forBar").is_visible() and "Nora Byrne" in p.locator("#forBar").inner_text())
        ok("only her six jobs", t.js("rows.length") == 6 and t.js("rows.every(r=>r.id.startsWith('nora-'))"), t.js("rows.map(r=>r.id)"))
        ok("no resumes, contacts, projects or answers of the owner", t.js("[resumes.length,contacts.length,pool.length,outreach.length,inspo.length,(flow.find(d=>d.id==='answers')||{items:[]}).items.length]") == [0] * 6, t.js("[resumes.length,contacts.length,pool.length,outreach.length,inspo.length]"))
        ok("the steps of the workflow are there", t.js("flow.filter(d=>/^s0/.test(d.id)).length") == 3)
        ok("her name and contact line", t.js("pfName()") == "Nora Byrne" and t.js("pfVal('email')") == "nora@example.com" and "Data Science" in t.js("cfg('profile').facts"))
        ok("nothing about the owner in her facts", "Morgan" not in t.js("JSON.stringify(cfg('profile'))"))
        ok("requests of others are not listed", t.js("requests.length") == 0, t.js("requests.length"))
        ok("opening wrote nothing", t.js(W) == [])

        # what is changed is written below her record
        t.js("col.doc('nora-6').update(stagePatch(rows.find(r=>r.id==='nora-6'),'applied'))"); t.wait(150)
        w = t.js(W); ok("a stage goes to her job", [x[1] for x in w] == ["clients/nora/applications/nora-6"], w)
        t.go("set/profile"); t.wait(150)
        b = p.locator("#custBody .itext input").first; b.fill("Nora B. Byrne"); b.press("Tab"); t.wait(200)
        w = t.js(W); ok("her profile goes to her settings", w and all(x[1] == "clients/nora/config/profile" for x in w), w)
        ok("Customize says what is hers", "Only for Nora" in t.js("$('custList').innerText") and "For everybody" in t.js("$('custList').innerText"), t.js("$('custList').innerText")[:200])
        t.js("cfgSet('look',{accent:'teal'})"); t.js("cfgSet('resume',{size:{body:11}})"); t.js("cfgSet('prompt.resume',{text:'Her own prompt'})"); t.wait(250)
        w = sorted(x[1] for x in t.js(W)); ok("the look is shared, resume format and prompts are hers", w == ["clients/nora/config/prompt.resume", "clients/nora/config/resume", "config/look"], w)
        t.js("dbRef.doc('settings/schedule').update({daily_target:5})"); t.js("dbRef.doc('workflow/answers').set({items:[{q:'Notice',a:'none'}]})"); t.js("dbRef.collection('workflow').doc('answers').update({kind:'answers'})"); t.wait(150)
        w = [x[1] for x in t.js(W)]; ok("plan and answers are hers, also through the shared collection", w == ["clients/nora/settings/schedule", "clients/nora/workflow/answers", "clients/nora/workflow/answers"], w)
        ok("her answers are shown", t.js("(flow.find(d=>d.id==='answers')||{items:[]}).items.length") == 1)

        # unsaved text is asked about; undo of one person is never offered to the next
        t.go("set/profile/facts"); t.wait(200); p.locator(".ctx").focus(); p.keyboard.type("Draft. ")
        t.js("openClient('')"); t.wait(200)
        ok("asks before unsaved text is lost", t.js("clientId") == "nora" and "Leave without saving" in t.js("$('ajSheetT').textContent"))
        p.locator("#ajSheetF").get_by_text("Stay").click(); t.wait(150); ok("stay keeps the text", t.js("document.querySelector('.ctx').value").find("Draft. ") >= 0)
        p.click('[data-act="ct-cancel"]'); t.js("toast('Something',()=>{window.__undone=1})"); t.wait(100)
        p.locator("#forBar button").click(); t.wait(400)
        ok("back to the owner", t.js("clientId") == "" and not p.locator("#forBar").is_visible() and t.js("rows.length") == 26, t.js("[clientId,rows.length]"))
        ok("no undo button of hers is left", "Undo" not in t.js("$('toasts').innerText"), t.js("$('toasts').innerText"))
        ok("the owner's name, format and prompt are as before", t.js("pfName()") == "Alex Morgan" and t.js("cfg('resume').size.body") != 11 and t.js("cfgItem('prompt','resume').text") != "Her own prompt")
        t.js("cfgReset('look')"); t.wait(150)
        now = t.js("JSON.stringify([__fakeDb.applications,__fakeDb.config||{},__fakeDb.settings,__fakeDb.resumes,__fakeDb.projects,__fakeDb.workflow])")
        ok("the owner's data did not change at all", now == owner, "changed")
        t.js(W)

        # the owner's own changes in shared parts are the base for clients, his profile never is
        t.js("cfgSet('resume',{size:{body:12}})"); t.js("cfgSet('prompt.resume',{text:'House prompt'})"); t.js("cfgSet('profile',{name:'Someone Else'})"); t.wait(200)
        t.js("openClient('omar')"); t.wait(400)
        ok("Omar follows the house format and prompt", t.js("cfg('resume').size.body") == 12 and t.js("cfgItem('prompt','resume').text") == "House prompt", t.js("[cfg('resume').size.body,cfgItem('prompt','resume').text]"))
        ok("Omar keeps his own name", t.js("pfName()") == "Omar Haddad")
        t.js("openClient('nora')"); t.wait(400)
        ok("Nora has her own on top", t.js("cfg('resume').size.body") == 11 and t.js("cfgItem('prompt','resume').text") == "Her own prompt")
        t.js("Promise.all([openClient('omar'),openClient('mei-lin'),openClient('')])"); t.wait(500)
        who = t.js("clientId"); ok("fast switching ends with one person", t.js("rows.length") == {"": 26, "omar": 3, "mei-lin": 0, "nora": 6}[who], [who, t.js("rows.length")])
        t.js("openClient('mei-lin',true)"); t.wait(400)
        ok("Mei Lin starts empty, with her name from the record", t.js("pfName()") == "Mei Lin" and t.js("rows.length") == 0 and t.js("(cfg('profile').contact||[]).length") == 0 and t.js("cfg('profile').facts") == "")
        t.js("openClient('',true)"); t.wait(400)
        ok("the owner's changes are back", t.js("pfName()") == "Someone Else" and t.js("cfg('resume').size.body") == 12)
        for k in ("resume", "prompt.resume", "profile"): t.js(f"cfgReset('{k}')")
        t.wait(200); t.js(W)

        # after a reload the same client is open
        t.js("openClient('nora')"); t.wait(300); p.reload(); t.wait(900)
        ok("after a reload she is still open", t.js("clientId") == "nora" and t.js("rows.length") == 6, t.js("[clientId,rows.length]"))
        t.js("openClient('',true)"); t.wait(300)

        # the switcher
        # on a phone the switch is in the More sheet, else it is the name in the sidebar
        if A.w < 861: p.locator("#bMore").click(); t.wait(400); p.locator('#moreList [data-act="who"]').click()
        else: p.locator(".me").click()
        t.wait(400)
        ok("the switcher lists you and the clients", t.js("[...document.querySelectorAll('.whorow .lab')].map(x=>x.firstChild.textContent)") == ["Alex Morgan", "Omar Haddad", "Nora Byrne", "Mei Lin"], t.js("[...document.querySelectorAll('.whorow .lab')].map(x=>x.firstChild.textContent)"))
        p.locator(".whorow", has_text="Omar").click(); t.wait(400); ok("a tap opens Omar", t.js("clientId") == "omar" and not t.js("document.querySelector('#ajSheet').classList.contains('on')"))
        t.js("openClient('',true)"); t.wait(300); t.js(W)
        ok("no errors", (e := t.errors()) == [], e)

if "manage" in A.part:
    with session(w=A.w, q="clients", rebuild=False) as t:
        p = t.page
        names = "[...document.querySelectorAll('.clrow .clwho b')].map(x=>x.textContent)"
        # add, refuse, details, agreement, pause
        t.go("clients"); p.click("#clNew"); t.wait(200); p.locator('#ajSheetF [data-act="cl-add"]').click(); t.wait(100)
        ok("a client needs a name", "needs a name" in t.js("$('ajSheetB').innerText") and t.js(W) == [])
        f = lambda k, v: (p.fill(f'#ajSheetB [data-arg="{k}"]', v), p.press(f'#ajSheetB [data-arg="{k}"]', "Tab"), t.wait(60))
        f("name", "Aoife O'Brien-Nuñez"); f("email", "nora@example.com"); ok("the same email twice is refused", "Nora Byrne already has this email" in t.js("$('ajSheetB').innerText"), t.js("$('ajSheetB').innerText"))
        f("phone", "01 555 0111"); ok("the same number twice is refused", "Nora Byrne already has this number" in t.js("$('ajSheetB').innerText"), t.js("$('ajSheetB').innerText")); f("phone", "+353 1 555 0133")
        f("email", "aoife@example.com"); p.locator('#ajSheetF [data-act="cl-add"]').click(); t.wait(400)
        w = t.js(W); ok("added below clients/", len(w) == 1 and w[0][1] == "clients/aoife-o-brien-nunez" and w[0][2]["status"] == "paused" and w[0][2]["phone"] == "+353 1 555 0133" and "consent_on" not in w[0][2], w)
        s = t.js("$('ajSheetB').innerText"); ok("her page says what is missing", all(x in s for x in ("Before work can start", "They agreed", "experience", "Which jobs")), s[:300])
        p.locator("#ajSheetB .switch").first.click(); t.wait(300); w = t.js(W); ok("agreement gets today's date, and work can start", w and w[0][2].get("consent_on") == t.js("T") and w[0][2].get("status") == "active", w)
        ok("the second agreement can now be given", p.locator("#ajSheetB .switch").nth(1).is_enabled())
        p.locator("#ajSheetB .switch").first.click(); t.wait(300); w = t.js(W); ok("taking it back takes both and pauses her", w and w[0][2].get("consent_on") is None and "consent_submit_on" in w[0][2] and w[0][2].get("status") == "paused", w)
        ok("without the agreement she can't be started", "Agreement missing" in t.js("document.querySelector('.clrow [data-c=orange]').innerText") and p.locator('#ajSheetB [data-act="cl-pause"]').is_disabled())
        p.locator("#ajSheetB .switch").first.click(); t.wait(300); t.js(W)
        p.locator('#ajSheetB [data-act="cl-pause"]').click(); t.wait(300); ok("paused", t.js("clGet('aoife-o-brien-nunez').status") == "paused")
        p.locator('#ajSheetB [data-act="cl-pause"]').click(); t.wait(300); ok("and started again", t.js("clGet('aoife-o-brien-nunez').status") == "active"); t.js(W)
        e = p.locator('#ajSheetB [data-arg="end"]'); e.fill("2020-01-01"); e.press("Tab"); t.wait(120); ok("an end before the start is refused", "before the first day" in t.js("$('ajSheetB').innerText") and t.js(W) == [])
        p.locator('#ajSheetB [data-act="cl-fix"]').first.click(); t.wait(500); ok("Add it opens her profile", t.js("clientId") == "aoife-o-brien-nunez" and t.js("ui.view") == "set", t.js("[clientId,ui.view]"))
        t.js("openClient('',true)"); t.wait(300)
        # names that mean something to the tools get another id
        for name, cid in (("Con", "client-con"), ("Demo Person", "client-demo-person")):
            t.js("closeSheet()"); t.go("clients"); p.click("#clNew"); t.wait(250); t.js(W); f("name", name); p.locator('#ajSheetF [data-act="cl-add"]').click(); t.wait(400); w = t.js(W)
            ok(f"{name} becomes {cid}", w and w[0][1] == "clients/" + cid, w); t.js("async x=>{await dbRef.all.doc('clients/'+x).delete()}", cid); t.wait(150)
        # what the tools still want is shown, without what is judged here, and it holds nobody back
        t.js("closeSheet()"); t.js("async()=>{await dbRef.all.doc('clients/omar').update({stats:{missing:['a base CV','phone number']}})}"); t.wait(300); t.js("clInfo('omar')"); t.wait(300); s = t.js("$('ajSheetB').innerText")
        ok("what the tools still want is shown", "For the tools on your computer: a base CV" in s and "phone number" not in s.split("Agreement")[0] and t.js("clReady(clGet('omar'))"), s[:300]); t.js("closeSheet()")
        n = t.js("[clCount([{status:'tailored'},{status:'tailored',handoff:'a login page'},{status:'shortlisted',handoff:'x'},{status:'dropped',date:T}],null),clCount([{status:'tailored'},{status:'applied',date:T}],null)].map(n=>[n.waiting,n.sent])"); ok("counted like the tools: waiting and sent", n == [[2, 0], [1, 1]], n)

        # work for all: only clients who are ready
        t.js("Object.keys(__fakeDb.requests).forEach(k=>delete __fakeDb.requests[k])"); t.go("clients"); t.wait(400); t.js(W); p.locator('[data-act="cl-all"]').click(); t.wait(700)
        w = t.js(W); ok("one request for each ready client", sorted(x[2].get("client", "") for x in w if x[1].startswith("requests/")) == ["nora", "omar"], w)
        ok("the runner is told to look", any(x[1] == "settings/cloud_control" and x[2]["run_now"]["mode"] == "requests" for x in w), w)
        p.locator('[data-act="cl-all"]').click(); t.wait(500); ok("not twice", not any(x[1].startswith("requests/") for x in t.js(W)))
        p.locator('.stepper[data-chg="cl-par"] [data-step="1"]').click(); t.wait(200); w = t.js(W); ok("clients at the same time", w and w[-1][1] == "settings/cloud_control" and w[-1][2]["parallel"] == 5, w)

        # a copy, then delete: everything below the client goes, nothing else
        before = t.js("JSON.stringify([__fakeDb.applications,__fakeDb['clients/omar/applications'],__fakeDb.resumes])")
        p.locator('[data-act="cl-info"][data-arg="nora"]').click(); t.wait(300); p.locator('#ajSheetB [data-act="cl-copy"]').click(); t.wait(500)
        s = t.js("(x=>({f:x.filename,d:JSON.parse(x.text)}))(__saved.pop())"); ok("the copy has everything", s["f"].startswith("ApplyJet-client-nora") and s["d"]["kind"] == "client" and len(s["d"]["data"]["applications"]) == 6 and "config" in s["d"]["data"], str(s)[:300])
        p.locator('#ajSheetB [data-act="cl-del"]').click(); t.wait(200); p.locator('[data-act="cl-del2"]').click(); t.wait(900)
        ok("deleted with everything below", t.js("Object.keys(__fakeDb).filter(k=>k.startsWith('clients/nora/')&&Object.keys(__fakeDb[k]).length)") == [] and t.js("!__fakeDb.clients.nora"))
        ok("her requests went too, Omar's stayed", t.js("Object.values(__fakeDb.requests).map(r=>r.client)") == ["omar"], t.js("Object.values(__fakeDb.requests).map(r=>r.client)"))
        ok("nobody else lost anything", t.js("JSON.stringify([__fakeDb.applications,__fakeDb['clients/omar/applications'],__fakeDb.resumes])") == before)
        ok("the list is up to date", "Nora Byrne" not in t.js(names), t.js(names))

        # back from that copy, and gone again with Undo. A file about one person never goes into the data of another
        def bring(d):
            t.js("closeSheet();openImport()"); t.wait(300); p.set_input_files("#imFile", files=[{"name": "c.json", "mimeType": "application/json", "buffer": json.dumps(d).encode()}]); t.wait(700)
            return t.js("$('imB').innerText.replace(/\\s+/g,' ')")
        own = t.js("JSON.stringify(__fakeDb.applications)"); t.js(W); x = bring(s["d"]); ok("the file shows who comes back", "1 client with 6 jobs" in x, x)
        p.locator('#ajSheetF [data-act="im-go"]').click(); t.wait(900); db = lambda k: t.js(f"JSON.stringify(__fakeDb['{k}']||{{}})")
        ok("she is back with all of it", t.js("__fakeDb.clients.nora&&__fakeDb.clients.nora.email") == "nora@example.com" and all(json.loads(db("clients/nora/" + k)) == v for k, v in s["d"]["data"].items()), db("clients/nora/applications")[:200])
        ok("nothing of hers with the owner", own == t.js("JSON.stringify(__fakeDb.applications)")); t.js("closeSheet()"); t.wait(200); ok("in the list again", "Nora Byrne" in t.js(names), t.js(names))
        x = bring(s["d"]); ok("not into the owner's data while she is here", "Open Nora Byrne on the Clients page first" in x, x)
        t.js("closeSheet();openClient('omar')"); t.wait(500); x = bring(s["d"]); ok("nor into Omar's", "This file is about Nora Byrne" in x, x)
        x = bring({"app": "ApplyJet", "kind": "everything", "version": 1, "data": {"applications": {"a1": {"company": "A", "role": "B", "status": "applied"}}}}); ok("nor the owner's backup", "a backup of your own data" in x, x)

        # Everything in one file: with a client open only about them, else the owner's with all clients in it
        t.js("closeSheet();__saved.length=0;openExport()"); t.wait(300); p.locator('[data-act="xp-all"]').click(); t.wait(600); f = t.js("(x=>({f:x.filename,d:JSON.parse(x.text)}))(__saved.pop())")
        ok("Omar's backup: only Omar", f["d"]["kind"] == "client" and f["d"]["client"]["id"] == "omar" and len(f["d"]["data"]["applications"]) == 3 and not {"requests", "cloud_runs", "agent_runs"} & set(f["d"]["data"]) and "Morgan" not in json.dumps(f["d"]), str(f)[:300])
        t.js("closeSheet();openClient('')"); t.wait(500); t.js("openExport()"); t.wait(300); p.locator('[data-act="xp-all"]').click(); t.wait(900); f = t.js("(x=>({f:x.filename,d:JSON.parse(x.text)}))(__saved.pop())")
        ok("the owner's backup: all clients in it", f["d"]["kind"] == "everything" and {"mei-lin", "nora", "omar"} <= set(f["d"]["clients"]) and f["d"]["clients"]["nora"]["data"] == s["d"]["data"] and "requests" in f["d"]["data"], str(f)[:300])
        open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dist", "backup.json"), "w", encoding="utf-8").write(json.dumps(f["d"]))
        t.js("closeSheet();openImport()"); t.wait(300); p.locator('[data-act="im-undo"]').click(); t.wait(150); p.locator('[data-act="im-undo"]').click(); t.wait(900); ok("Undo of the import takes her out again", t.js("!__fakeDb.clients.nora&&!Object.keys(__fakeDb['clients/nora/applications']||{}).length"), db("clients")[:200])
        ok("no errors", (e := t.errors()) == [], e)


if "other" in A.part:
    with session(w=A.w, q="clients&readonly", rebuild=False) as t:
        t.go("clients"); t.wait(400)
        ok("view only: nothing can be added or started", t.page.locator("#clNew").is_disabled() and t.page.locator('[data-act="cl-all"]').is_disabled())
        t.page.locator(".clgo").first.click(); t.wait(400); ok("view only: a client can be opened", t.js("clientId") == "omar")
        ok("view only: no errors", (e := t.errors()) == [], e)
    with session(w=A.w, rebuild=False) as t:
        t.go("clients"); t.wait(200); ok("without clients: one clear sentence and one button", "No clients yet" in t.js("$('clBody').innerText") and t.page.locator('#clBody [data-act="cl-new"]').is_enabled())
        t.go("dash"); ok("without clients: no card on the Dashboard", not t.page.locator("#clCard").is_visible())
        if A.w < 861: ok("without clients: no switch in the More sheet", t.page.locator('#moreList [data-act="who"]').count() == 0)
        else: t.page.locator(".me").click(); t.wait(200); ok("without clients: the name opens the profile", t.js("ui.view") == "set")
        ok("without clients: no errors", (e := t.errors()) == [], e)
    with session(w=A.w, q="nodb", rebuild=False) as t:
        t.go("clients"); t.wait(200); ok("not connected: says so", "Not connected" in t.js("$('clBody').innerText"), t.js("$('clBody').innerText")); ok("not connected: no errors", (e := t.errors()) == [], e)
print("\nFAILED: " + ", ".join(bad) if bad else "\nall fine")
sys.exit(1 if bad else 0)

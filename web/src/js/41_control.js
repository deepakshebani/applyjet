/* ---------- Schedule, tab Runs: how the cloud runner is doing, Run now, your requests and what it did ----------
   The words and the writing come from 14_cloud.js. 90_boot.js calls renderCloud, renderCtl, renderRuns and renderRequests when their data
   arrives; every box is drawn only while the screen is open. Actions start with "run-". */
(()=>{
const B=id=>document.getElementById(id);
let runsIn=false,reqIn=false,finOpen=false;const openRun=new Set();
const today=()=>dubDate(new Date());
const can=()=>!!dbRef&&canEdit;
const when=v=>{const d=new Date(v||"");return isNaN(d)?String(v||""):d.toLocaleString("en-IE",{timeZone:appTZ(),weekday:"short",day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"}).replace(/^(\w{3}),/,"$1")};
const plan=()=>window.ajSched?window.ajSched():{enabled:true};

/* ----- the runner: status, what to do, Pause or Resume (the only place for it) ----- */
function drawState(){const s=cloudState(),p=runPaused();
  const btn=dbRef&&(p||!s.fix)?`<button type="button" class="btn sm${p?"":" ghost"}" data-act="run-pause"${can()?"":" disabled"}>${ico(p?"i-play":"i-pause")}<span>${p?"Resume":"Pause"}</span></button>`:"";
  const until=p&&dbRef?`<div class="irow noic"><label class="lab" for="runUntil">Start again by itself<small>${p.until?"Clear the date to wait for Resume":"No date: it waits for Resume"}</small></label><input type="date" class="tinp" id="runUntil" data-chg="run-until" min="${addDays(today(),1)}" value="${p.until?addDays(p.until,1):""}"${can()?"":" disabled"}></div>`:"";
  cloudPaint("runState",`<div class="run-st"><div class="run-top"><span class="pill" data-c="${s.color}">${esc(s.l)}</span>${btn}</div><p>${esc(s.text)}</p>${s.fix?`<ol class="run-fix">${s.fix.map(x=>`<li>${esc(x)}</li>`).join("")}</ol><a class="btn sm" href="${RUNNER_URL}" target="_blank" rel="noopener">${ico("i-ext")}Open claude.ai/code/routines</a>`:""}${dbRef&&!plan().enabled?`<p class="sub">${clientId?"This plan":"Your plan"} is off, so it only does what you ask for here.</p>`:""}${clientId&&btn?`<p class="sub">There is one runner for everybody: Pause stops it for all clients and for you.</p>`:""}</div>${until}`)}
onAct("run-pause",async()=>{const p=runPaused();
  if(!p){if(await saveCtl({paused:true}))toast(clients.length?"Paused for everybody. Run now still works.":"Paused. Run now still works.",()=>saveCtl({paused:false}));return}
  if(p.until&&!await window.ajSchedPause(null))return;if(ctlNow().paused&&!await saveCtl({paused:false}))return;
  toast(cloudState().ok?"Running again. Next check "+nextCheckTxt():"No longer paused. It runs when the runner is back on")});
/* a day: it starts again by itself on that day (the plan keeps "pause_until", the last paused day). No day: paused until Resume */
onAct("run-until",async(el,e,v)=>{if(!runPaused())return;if(v&&v<"2020")return; /* the year is still being typed */
  if(v&&v<=today()){toast("Pick a day after today");el.value="";return}
  if(v){if(!await window.ajSchedPause(addDays(v,-1)))return;if(ctlNow().paused&&!await saveCtl({paused:false}))return;toast("It starts again on "+dubDayTxt(v))}
  else{if(!ctlNow().paused&&!await saveCtl({paused:true}))return;await window.ajSchedPause(null)}});

/* ----- Run now: one list for the whole app ----- */
function drawNow(){const ok=can();
  cloudPaint("runNow",Object.keys(RUN_KINDS).map(k=>{const K=RUN_KINDS[k],w=ok&&runWaits(k);return`<button type="button" class="irow inav" data-act="run-now" data-arg="${k}"${w?' aria-disabled="true"':""}${ok?"":" disabled"}>${Kit.icon(K)}${Kit.label({l:K.l,sub:K.note})}${w?`<span class="tag">Waiting</span>`:ico("i-play","run-go")}</button>`}).join(""));
  const f=B("runNowF"),t=!dbRef?"":cloudBusy()?"Starts after the run that is at work now.":cloudState().ok?`Starts at the next check, ${nextCheckTxt()}. The page can't start it at once.`:"The runner is off: what you press here waits until it is back.";if(f&&f.textContent!==t)f.textContent=t;
  const a=B("runAskBtn");if(a)a.disabled=!ok}
onAct("run-now",b=>queueRun(b.dataset.arg));
/* anything else, in your own words. The box is plain page markup, so typed text is never lost when live data arrives */
onAct("run-ask",b=>{const f=B("runAsk"),on=f.hidden;f.hidden=!on;b.setAttribute("aria-expanded",String(on));if(on)B("runAskT").focus()});
B("runAsk").addEventListener("submit",async e=>{e.preventDefault();const t=B("runAskT"),err=B("runAskE"),v=t.value.trim(),btn=e.target.querySelector("[type=submit]");err.hidden=!!v;if(!v){t.focus();return}if(btn.disabled)return;btn.disabled=true;
  if(await addRequest({type:"custom",text:v})){t.value="";B("runAsk").hidden=true;B("runAskBtn").setAttribute("aria-expanded","false");await queueRun("requests",false);toast(queuedMsg());B("runAskBtn").focus({preventScroll:true})}btn.disabled=false});
B("runAskT").addEventListener("input",()=>{B("runAskE").hidden=true});
B("runAsk").addEventListener("keydown",e=>{if(e.key==="Escape"){e.preventDefault();e.stopPropagation();B("runAskBtn").click();B("runAskBtn").focus({preventScroll:true})}});

/* ----- requests: what waits and what is being done, finished ones folded ----- */
const RQ={pending:["Waiting","orange"],working:["Working","blue"],done:["Done","green"],failed:["Failed","red"]};
const rqRow=r=>{const[l,c]=RQ[r.status]||[cap1(r.status)||"Unknown","gray"];
  return`<li class="run-rq"><span class="pill" data-c="${c}">${esc(l)}</span><span class="sub">${esc(r.created?agoTxt(r.created):"")}</span>${r.status==="pending"&&can()?`<button type="button" class="btn ghost sm" data-act="run-cancel" data-arg="${esc(r.id)}" aria-label="Cancel: ${esc(String(r.text||"").slice(0,60))}">Cancel</button>`:"<i></i>"}<div class="g">${fold("rq-"+r.id,esc(r.text||(r.type||"").replace(/_/g," ")||"Request"),3)}${r.result?`<p class="sub">${esc(r.result)}</p>`:""}</div></li>`};
function drawReqs(){if(!reqIn&&dbRef)return;
  const by=(a,b)=>String(b.created||"").localeCompare(String(a.created||"")),l=[...requests].sort(by),open=[...l.filter(r=>r.status==="working"),...l.filter(r=>r.status==="pending")],fin=l.filter(r=>!open.includes(r));
  const now=ctlNow().run_now,bad=fin.filter(r=>r.status==="failed").length;
  /* a run without its own line in the list: "Do everything", or "Do my requests" with nothing in it */
  const head=now&&(now.mode==="full"||!open.some(r=>r.status==="pending"))?`<li class="run-rq"><span class="pill" data-c="orange">Waiting</span><span class="sub">${esc(now.requested_at?agoTxt(now.requested_at):"")}</span>${can()?`<button type="button" class="btn ghost sm" data-act="run-cancel" data-arg="now" aria-label="Cancel this run">Cancel</button>`:"<i></i>"}<div class="g">${esc((RUN_KINDS[now.mode]||{l:RUN_MODE[now.mode]||"Run"}).l)}</div></li>`:"";
  const list=open.length||head?`<ul class="run-list">${head}${more.take("run-open",open,5,drawReqs).map(rqRow).join("")}${more.li("run-open")}</ul>`:`<p class="empty">${dbRef?"Nothing is waiting.":"Your requests show here when you are signed in to claude.ai."}</p>`;
  cloudPaint("runReqs",list+(fin.length?`<button type="button" class="irow inav noic run-fin" data-act="run-fin" aria-expanded="${finOpen}"><span class="lab">Finished</span><span class="val">${bad?`${fin.length-bad} done, ${bad} failed`:fin.length}</span>${ico("i-chev","chev")}</button>${finOpen?`<ul class="run-list">${more.take("run-done",fin,10,drawReqs).map(rqRow).join("")}${more.li("run-done")}</ul>`:""}`:""))}
onAct("run-fin",()=>{finOpen=!finOpen;drawReqs()});
/* cancel at once, with Undo. The last waiting request also takes the "Run now" note back */
onAct("run-cancel",async b=>{const id=b.dataset.arg,was=ctlNow().run_now;b.disabled=true;
  if(id==="now"){if(await saveCtl({run_now:null}))toast("Cancelled",()=>saveCtl({run_now:was}));else b.disabled=false;return}
  const r=requests.find(x=>x.id===id);if(!r)return;if(r.status!=="pending"){toast("Too late: it is being done now");return}
  if(!await cancelRequest(id)){b.disabled=false;return}
  const last=was&&was.mode!=="full"&&!requests.some(x=>x.id!==id&&x.status==="pending");if(last)await saveCtl({run_now:null});
  toast("Cancelled",async()=>{const{id:_,...doc}=r;try{await dbRef.collection("requests").doc(id).set(doc);if(last)await saveCtl({run_now:was})}catch(e){noteDenied(e);toast("Couldn't put it back: "+whyNot(e))}})});

/* ----- history: ten runs, each opens to what it found ----- */
const runEnd=r=>r.ok===false?["Problem","red"]:r.ok==null&&!r.finished&&Date.now()-new Date(r.started)<3*36e5?["Running","blue"]:["OK","green"];
const names=(l,a)=>Array.isArray(a)&&a.length?`<dt>${l}</dt><dd>${a.map(x=>esc(typeof x==="string"?x:x&&(x.company||x.title)||"")).filter(Boolean).join(", ")}</dd>`:"";
const runRow=r=>{const on=openRun.has(r.id),[l,c]=runEnd(r),sum=r.summary||"No summary",url=safeUrl(r.session_url);
  return`<li><button type="button" class="run-h" data-act="run-open" data-arg="${esc(r.id)}" aria-expanded="${on}"><span class="run-w"><b>${esc(when(r.started))}</b><span class="sub">${esc(RUN_MODE[r.mode]||cap1(r.mode)||"Run")}</span></span><span class="pill" data-c="${c}">${l}</span>${ico("i-chev","chev")}${on?"":`<span class="run-s">${esc(sum)}</span>`}</button>
   ${on?`<div class="run-d"><p>${esc(sum)}</p><dl>${names("New jobs",r.jobs_added)}${names("Interviews",r.interviews)}${names("Rejections",r.rejections)}${r.trigger?`<dt>Started by</dt><dd>${r.trigger==="manual"?"Run now":"Your plan"}</dd>`:""}${r.duration_min?`<dt>Took</dt><dd>${esc(r.duration_min)} min</dd>`:""}</dl>${url?`<a class="btn ghost sm" href="${esc(url)}" target="_blank" rel="noopener">${ico("i-ext")}Open the run log</a>`:""}</div>`:""}</li>`};
function drawRuns(){if(!runsIn)return; /* until the database answers, the list keeps "Loading" or its error text */
  const l=[...cloudRuns].sort((a,b)=>String(b.started||"").localeCompare(String(a.started||"")));
  cloudPaint("runList",l.length?more.take("run-hist",l,10,drawRuns).map(runRow).join("")+more.li("run-hist"):`<li class="empty">No runs yet. The next one shows here.</li>`)}
onAct("run-open",b=>{const k=b.dataset.arg;openRun.has(k)?openRun.delete(k):openRun.add(k);drawRuns()});

/* ----- when to draw ----- */
const all=()=>{if(!viewOn("sched"))return;drawState();drawNow();drawReqs();drawRuns()};
let q=0;const soon=()=>{if(!q)q=requestAnimationFrame(()=>{q=0;all()})};
Object.assign(window,{renderCloud:soon,renderCtl:soon,renderRuns(){runsIn=true;soon()},
  /* the requests changed: the Today card shows them too, so tell everyone who follows the runner */
  renderRequests(){reqIn=true;cloudFire()}});
document.addEventListener("aj:cloud",soon);document.addEventListener("aj:sched",soon);
document.addEventListener("aj:nodb",()=>{const u=B("runList");if(u)u.innerHTML=`<li class="empty">What the runner did shows here when you are signed in to claude.ai.</li>`;soon()});
onView("sched",all);
setInterval(all,60000);
})();

/* two small parts of the Find jobs screen that still live here: they belong in 40_find.js */
document.addEventListener("click",e=>{const q=e.target.closest("[data-fq]");if(q&&$("fKw")){$("fKw").value=q.dataset.fq;findJobs()}});
document.querySelectorAll("[data-fsrc]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.fsrc===(ui.fsrc||"both")));

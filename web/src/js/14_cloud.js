/* ---------- the cloud runner: what it said last, what it was told, and the one way to start it ----------
   The cloud task on claude.ai starts at each full hour from 8:00 to 22:00, the clock of the cloud task. It reads settings/cloud_control and the "requests"
   list first and writes settings/cloud and cloud_runs last. The page can't start it at once: it leaves a note and says honestly when it is read.
     queueRun("find"|"gmail"|"rebuild"|"requests"|"full")   every "Run now" in the app; runWaits("find") = it is already waiting
     addRequest({type,text,...})                            one job for the runner (types: find_jobs scan_gmail rebuild_resumes build_resume custom)
     cancelRequest(id)                                      take a waiting job back
     saveCtl({paused:true})                                 its switches (see CTL_DEF)
     cloudState()                                           {k,l,text,short,color,ok,fix}: how it is doing in plain words; fix = the steps that bring it back
     appTZ()  dubHourUTC("09:00","2026-07-01")              the time zone of the plan; the UTC hour of a time there on that day
   Event "aj:cloud" fires when any of this changed. */
let cloud=null,cloudCtl=null,cloudRuns=[];
/* paused: it does no work by itself, only what you ask for. daily_hour_utc: when its daily run is, set by the Schedule (-1 = the plan is off).
   check_every: how often it reads the requests, 1 = each hour, 2 = each even hour, 0 = once a day with the daily run. notify: "important" or "off".
   run_now: {mode:"full"|"requests",requested_at} = do this at the next start whatever the plan says, then set it back to null */
const CTL_DEF={paused:false,daily_hour_utc:7,check_every:1,notify:"important",run_now:null};
const ctlNow=()=>({...CTL_DEF,...(cloudCtl||{})});
const cloudFire=()=>document.dispatchEvent(new CustomEvent("aj:cloud"));
const RUN_KINDS={
  find:{l:"Find new jobs",note:"Search, score and build resumes",ico:"i-search",tile:"--blue",type:"find_jobs"},
  gmail:{l:"Check Gmail",note:"Employer replies onto the dashboard",ico:"i-mail",tile:"--red",type:"scan_gmail"},
  rebuild:{l:"Rebuild edited resumes",note:"Turn your edits into Word files",ico:"i-doc",tile:"--indigo",type:"rebuild_resumes"},
  requests:{l:"Do my requests",note:"Everything waiting in the list",ico:"i-check",tile:"--green"},
  full:{l:"Do everything",note:"Gmail, requests, new jobs and resumes",ico:"i-bolt",tile:"--orange"}};
const RUN_MODE={full:"Full run",requests:"Requests",gmail:"Gmail check"};
/* how to bring it back when it went quiet */
const RUNNER_URL="https://claude.ai/code/routines";
const RUNNER_FIX=["Open claude.ai/code/routines.","Connect GitHub again and allow your ApplyJet repo.","Turn the task Daily job hunt on."];

/* ----- the clock: the time zone of the plan, before that the one of the profile, else of this browser ----- */
const okTZ=z=>{try{return z&&typeof z==="string"&&new Intl.DateTimeFormat("en-GB",{timeZone:z})?z:""}catch(e){return""}};
const myTZ=()=>okTZ((AJDEF.schedule||{}).timezone)||okTZ(Intl.DateTimeFormat().resolvedOptions().timeZone)||"Europe/Dublin";
let planTZ="";const appTZ=()=>planTZ||(planTZ=myTZ()),setTZ=z=>{planTZ=okTZ(z)||myTZ()};
const dubHour=d=>+new Intl.DateTimeFormat("en-GB",{timeZone:appTZ(),hour:"2-digit",hourCycle:"h23"}).format(d);
const dubMin=d=>{const[h,m]=new Intl.DateTimeFormat("en-GB",{timeZone:appTZ(),hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).format(d).split(":");return h*60+ +m};
const dubDate=d=>new Intl.DateTimeFormat("en-CA",{timeZone:appTZ(),year:"numeric",month:"2-digit",day:"2-digit"}).format(d);
const dubDayTxt=v=>{const d=new Date(/^\d{4}-\d{2}-\d{2}$/.test(v)?v+"T12:00:00Z":v);return isNaN(d)?"":d.toLocaleDateString("en-IE",{timeZone:appTZ(),day:"numeric",month:"short"})};
/* in minutes: India and Nepal are not whole hours away from UTC. plan_hour() in tools/run_schedule.py finds the same hour */
function dubHourUTC(hm,day){const h=+String(hm).slice(0,2),at=new Date((day||dubDate(new Date()))+"T"+String(h).padStart(2,"0")+":00:00Z");return Math.floor((h*120-dubMin(at)+2880)%1440/60)}
function agoTxt(at){const m=Math.round((Date.now()-new Date(at))/60000);return isNaN(m)?"":m<1?"just now":m<60?m+" min ago":m<1440?Math.round(m/60)+" h ago":Math.round(m/1440)+" day"+(Math.round(m/1440)===1?"":"s")+" ago"}
/* when it reads the requests next. A waiting "Run now" is read at the next full hour, else it follows "How often it looks" */
function nextCheck(){const c=ctlNow(),d=new Date();d.setMinutes(0,0,0);let first=null;for(let i=0;i<26;i++){d.setTime(d.getTime()+36e5);const h=dubHour(d);if(h<8||h>22)continue;
    if(c.run_now||+c.check_every===1||(+c.check_every===2&&h%2===0)||(+c.check_every===0&&d.getUTCHours()===(window.ajDaily?window.ajDaily():c.daily_hour_utc)))return new Date(d);if(!first&&h===8)first=new Date(d)}return first}
const nextCheckTxt=()=>{const n=nextCheck();if(!n)return"";const t=n.toLocaleTimeString("en-IE",{timeZone:appTZ(),hour:"2-digit",minute:"2-digit"});return dubDate(n)===dubDate(new Date())?t:t+" tomorrow"};

/* ----- how it is doing ----- */
/* last sign of life: a run or a quiet check */
const cloudSeen=()=>[cloud&&cloud.last_run,cloud&&cloud.last_check,cloudRuns[0]&&(cloudRuns[0].finished||cloudRuns[0].started)].filter(Boolean).map(String).sort().pop()||"";
/* how many of its hourly starts left no sign of life since then (the one of the last 45 minutes may still be busy) */
function cloudMissed(seen){const t=new Date(seen),d=new Date(Date.now()-27e5);d.setMinutes(0,0,0);let n=0;for(let i=0;i<26&&d>t;i++){const h=dubHour(d);if(h>=8&&h<=22)n++;d.setTime(d.getTime()-36e5)}return n}
/* paused by the button ({until:""}) or up to and including a day ({until:"2026-12-28"}); null = not paused */
function runPaused(){if(ctlNow().paused)return{until:""};let u=null;try{u=window.ajSched&&window.ajSched().pause_until}catch(e){}return u&&u>=dubDate(new Date())?{until:u}:null}
/* since when a run is at work, null = none. A run says when it begins and when it ends; after 3 hours it counts as stopped (RUN_HOURS in tools/run_schedule.py) */
function cloudBusy(){const d=new Date(cloud&&cloud.running_since||""),m=(Date.now()-d)/6e4;return m>-5&&m<180?d:null}
const cloudT0=Date.now();setTimeout(()=>{if(!cloudSeen())cloudFire()},3100);
function cloudState(){const seen=cloudSeen(),p=runPaused(),is=(k,l,color,ok,text,short,fix)=>({k,l,color,ok,text,short:short||l,fix:fix||null});
  if(!seen&&window.ajDbState==="none")return is("nodb","Not connected","gray",false,"Open ApplyJet on claude.ai, signed in, to see the runner.");
  if(!seen&&Date.now()-cloudT0<3000)return is("wait","Loading","gray",true,"Loading…");
  if(!seen)return is("none","No report yet","gray",false,"It has never reported, so nothing runs by itself yet.","No report yet",RUNNER_FIX.map(x=>x.replace(" again","")));
  const busy=cloudBusy();if(busy){const t=busy.toLocaleTimeString("en-IE",{timeZone:appTZ(),hour:"2-digit",minute:"2-digit"});
    return is("busy","At work","blue",true,`At work since ${t}. What you ask for now is done in the run after this one.`,"At work since "+t)}
  if(Date.now()-new Date(seen)>26*36e5)return is("silent","Not running","red",false,`It stopped on ${dubDayTxt(seen)}, most likely because it lost access to GitHub. Nothing runs until it is back.`,"Not running since "+dubDayTxt(seen),RUNNER_FIX);
  if(p){const from=p.until?dubDayTxt(addDays(p.until,1)):"";return is("paused","Paused","orange",true,`${from?`Paused, starts again on ${from}.`:"Paused."} It still does what you ask for, at the next check: ${nextCheckTxt()}.`,from?`Paused until ${from}`:"Paused")}
  if(cloud&&cloud.ok===false)return is("problem","Problem","red",true,"The last run had a problem"+(cloud.summary?": "+cloud.summary:"."),"The last run had a problem");
  if(cloudMissed(seen)>=3)return is("late","Late","orange",true,`Last seen ${agoTxt(seen)}, although it should check every hour. Look again in an hour.`,`Late, last seen ${agoTxt(seen)}`);
  return is("on","Working","green",true,`Last check ${agoTxt(seen)}. Next check ${nextCheckTxt()}.`,"Next check "+nextCheckTxt())}
/* what to say after something was left for the runner */
const queuedMsg=()=>cloudBusy()?"Queued. It starts after the run that is at work now":cloudState().ok?`Queued for the next check, ${nextCheckTxt()}`:"Saved. It starts when the cloud runner is back on";

/* ----- writing ----- */
/* a write that gets no answer (offline) counts as failed after 15 seconds. If it does arrive later, late() reads what is saved now */
const dbAnswer=(p,late)=>{let out=false;p=Promise.resolve(p);p.then(()=>{if(out&&late)late()},()=>{});
  return Promise.race([p,new Promise((_,no)=>setTimeout(()=>{out=true;no(Object.assign(new Error("no answer, check your connection"),{code:"timeout"}))},15000))])};
const whyNot=e=>String(e&&(e.message||e.code)||"try again");
async function saveCtl(patch){if(!dbRef){toast("Sign in to claude.ai to change this");return false}if(!canEdit){roMsg();return false}const ref=dbRef.doc("settings/cloud_control");
  /* not read yet: read it first, so a switch that was set before is never put back by accident */
  if(!cloudCtl&&ref.get)try{const s=await dbAnswer(ref.get());if(!cloudCtl&&s&&s.exists)cloudCtl=s.data()}catch(e){toast("Couldn't save: "+whyNot(e));return false}
  const old=cloudCtl,mine=cloudCtl={...ctlNow(),...patch,updated:nowISO()};cloudFire();
  try{await dbAnswer(ref.set(mine),()=>ref.get&&ref.get().then(s=>{if(s&&s.exists){cloudCtl=s.data();cloudFire()}}).catch(()=>{}));return true}
  catch(e){cloudCtl=cloudCtl===mine?old:{...cloudCtl,...Object.fromEntries(Object.keys(patch).map(k=>[k,(old||CTL_DEF)[k]]))};cloudFire();noteDenied(e);toast("Couldn't save: "+whyNot(e));return false}}
/* returns the id of the new request (or true), false when it could not be saved */
async function addRequest(req){if(!dbRef){toast("Sign in to claude.ai to send requests");return false}if(!canEdit){roMsg();return false}
  try{const r=await dbAnswer(dbRef.collection("requests").add({...(clientId?{client:clientId}:{}),...req,status:"pending",created:nowISO(),result:""}));return(r&&r.id)||true}catch(e){noteDenied(e);toast("Couldn't queue it: "+whyNot(e));return false}}
async function cancelRequest(id){if(!dbRef)return false;if(!canEdit){roMsg();return false}try{await dbAnswer(dbRef.collection("requests").doc(id).delete());return true}catch(e){noteDenied(e);toast("Couldn't cancel it: "+whyNot(e));return false}}
/* the wording of each job; find follows the saved schedule */
function runRequest(kind){if(kind==="gmail")return{type:"scan_gmail",text:"Scan Gmail for employer replies and update the dashboard"};
  if(kind==="rebuild")return{type:"rebuild_resumes",text:"Rebuild every resume I edited in the app and push them to GitHub"};
  let S=null;try{S=window.ajSched&&window.ajSched()}catch(e){}S=S||{max_per_run:3,min_fit:80,mode:"prepare",job_families:[],places:[],way:"any",locations:[],remote_ok:true};const F=S.job_families||[];
  return{type:"find_jobs",text:`Find jobs and apply: up to ${S.max_per_run} jobs${S.min_fit?`, fit ${S.min_fit} or more`:""}, ${S.mode==="auto_submit"?"submit after every quality gate passes":"prepare resumes and wait for approval"}. Job types: ${F.join(", ")||"any"}. Places: ${World.planText(S,true)}.`,
    /* locations and remote_ok are what an older runner reads */
    places:(S.places||[]).slice(),way:S.way||"any",locations:(S.locations||[]).slice(),remote_ok:!!S.remote_ok,note:"apply run"}}
/* true when this kind of run is already waiting ("Do everything" covers all of them) */
function runWaits(kind){const now=ctlNow().run_now,K=RUN_KINDS[kind];if(now&&now.mode==="full")return true;if(K&&K.type)return requests.some(r=>r.status==="pending"&&r.type===K.type);return kind==="requests"&&!!now}
/* start a run at the next check. Every kind except "requests" and "full" is also a line in the requests list, so nothing gets lost
   and it can be cancelled there; the same job is never queued twice */
const runBusy=new Set();
async function queueRun(kind,say){const K=RUN_KINDS[kind];if(!K||runBusy.has(kind))return false;runBusy.add(kind);
  try{let id=null;if(K.type&&!requests.some(r=>r.status==="pending"&&r.type===K.type)){id=await addRequest(runRequest(kind));if(!id)return false}
    const cur=ctlNow().run_now,mode=kind==="full"||(cur&&cur.mode==="full")?"full":"requests",had=!!cur&&cur.mode===mode;
    if(!had&&!await saveCtl({run_now:{mode,requested_at:nowISO()}}))return false;
    const undo=async()=>{if(typeof id==="string"&&!await cancelRequest(id))return;if(!had)await saveCtl({run_now:cur||null})};
    if(say!==false)toast(K.l+": "+queuedMsg().replace(/^./,c=>c.toLowerCase()),typeof id==="string"||!had?undo:null);return true}
  finally{setTimeout(()=>runBusy.delete(kind),700)}}

/* draw a box again only when it changed: focus stays, and a picker that is open is not closed by the minute refresh */
function cloudPaint(id,html){const b=document.getElementById(id);if(!b)return;const k=html.replace(/"k\d+"/g,'"k"');if(b._k===k)return;b._k=k;redraw(b,html)}

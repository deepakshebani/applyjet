/* ---------- agents: what every agent is doing, and whether anything is wrong ----------
   Data   agRuns     collection agent_runs   {agent started ended status summary step progress processed trigger}
          agEvents   collection agent_events {agent ts level msg fix status run_id}; an "error" or "bug" is open until it is marked as fixed
          AGENTS     everybody in cfgItems("agent"), plus any id that only turns up in the runs. Always up to date: read it, don't change it
   Use    agStats("scout")    numbers of one agent: runs success avg errors bugs last
          agState("scout")    "work" now, "bad" = open problem, "ok", "none" = never ran, "off" = switched off in Customize
          agProblems()        what is open now, the same problem counted once. The red number on the menu counts these
          openAgent("scout")  the sheet of one agent
          renderAgents()      draws the screen and the open sheet; agRefresh() does the same, but only what is open
   Nothing may look alive when it isn't: a run that never reported its end is "working" for two hours, after that it is an old run.
   The picture of the office is in 45_office.js. ---------- */
const AG_NONE=[];
let agRuns=AG_NONE,agEvents=AG_NONE;
(()=>{
const at=id=>document.getElementById(id);
const phone=matchMedia("(max-width:860px)");
const STALE=2*36e5;

/* room in the picture, icon, and what it does in plain words. {scout} becomes the name it has now */
const INFO={
 coordinator:["front","i-flow","Starts every session: it picks up your requests, calls the other agents in the right order and writes a short report."],
 scout:["find","i-search","Looks for new jobs on the job sites you switched on and passes them to the {screener}."],
 screener:["find","i-check","Checks that a job is still open, new and right for you, gives it a score and passes the good ones to the {resume-writer}."],
 "resume-writer":["cv","i-edit","Writes one resume for one job, only from your real facts, and builds the Word file."],
 "resume-qa":["cv","i-shield","Checks the wording, keywords, length and layout of every resume and sends back a list of what to fix."],
 "ats-hound":["cv","i-gauge","Scores the finished resume against the job ad and lists the keywords that are missing."],
 "cover-letter-writer":["cv","i-doc","Writes a cover letter, only when the application form asks for one."],
 "apply-assistant":["apply","i-case","Fills in application forms with your standard answers. At a sign-in, a code or a CAPTCHA it stops and leaves that to you."],
 "outreach-drafter":["apply","i-send","Drafts referral asks, emails and follow-ups. You check them and send them yourself."],
 "interview-coach":["apply","i-users","Prepares likely questions, answers from your own stories and a short pitch."],
 "salary-scout":["apply","i-chart","Finds a fair salary range for a job and what to ask for."],
 "inbox-monitor":["back","i-mail","Reads employer replies in Gmail and updates your applications. It never sends or deletes anything."],
 tracker:["back","i-stack","Writes every change to the dashboard and the files, so both show the same."],
 brain:["back","i-bolt","Finds out why a run failed, repairs the cause and tests it."]};
const ROOMS=[["front","Front desk","indigo"],["find","Finding jobs","blue"],["cv","Resumes","pink"],["apply","Applying","teal"],["back","Back office","purple"],["own","Your own","gray"]];
/* what "Run now" does. kind = a run of the cloud runner. ask = the sentence that is left for it, {job} = the job that is picked,
   jobs = the stages the picker offers, best first. An agent without an entry (your own ones) gets a sentence from its name and note */
const RUN={
 coordinator:{kind:"full",say:"Does everything once: Gmail, your requests, new jobs and resumes."},
 scout:{kind:"find",say:"Finds new jobs, checks them and builds resumes for the good ones."},
 screener:{kind:"find",say:"Works as a part of the job search: new jobs are found, then checked and scored."},
 "resume-writer":{kind:"find",say:"Works as a part of the job search: new jobs that fit get a resume."},
 "inbox-monitor":{kind:"gmail",say:"Reads new employer replies and updates your applications."},
 "outreach-drafter":{mail:true,say:"Opens the email writer. Nothing is sent: you check the text and send it yourself."},
 "resume-qa":{jobs:["tailored","applied"],ask:"Check the resume for {job}: facts, wording, keywords, length and layout. Tell me what to fix."},
 "ats-hound":{jobs:["tailored","applied"],ask:"Score the resume for {job} with ATS Hound and list the missing keywords."},
 "cover-letter-writer":{jobs:["tailored","shortlisted"],ask:"Write the cover letter for {job}."},
 "apply-assistant":{jobs:["tailored","shortlisted"],ask:"Get the application for {job} ready with my standard answers. Do not send it. Leave it waiting for my OK."},
 "interview-coach":{jobs:["interview","applied"],ask:"Prepare me for the interview for {job}: likely questions, answers from my own stories and a short pitch."},
 "salary-scout":{jobs:["interview","offer","tailored","applied","shortlisted"],ask:"Find a fair salary range for {job} and tell me what to ask for."},
 tracker:{ask:"Check that the dashboard and the files show the same applications, and repair what differs."},
 brain:{ask:"Look at the failed runs and the open problems, find the cause and repair it."}};

/* ---------- reading the data ---------- */
const ms=v=>{const t=Date.parse(v);return isNaN(t)?0:t};
const evAt=e=>e.ts||e.created||"";
const runAt=r=>r.ended||r.updated||r.started||r.created||"";
const CLOSED_EV=/^(fixed|resolved|closed|done)$/i;
const isBad=e=>/^(error|bug)$/i.test(e.level||"");
const isOpen=e=>isBad(e)&&!CLOSED_EV.test(e.status||"")&&!e.fixed_at;
const isRunning=r=>!!r&&r.status==="running"&&!r.ended;
/* really at work: running, and it said so less than two hours ago */
const working=r=>isRunning(r)&&Date.now()-Math.max(ms(r.updated),ms(r.ts),ms(r.started))<STALE;
const failed=r=>!!r&&!isRunning(r)&&(/fail|error/i.test(r.status||"")||r.ok===false);
let memo=null,names=null;
/* runs and events per agent, newest first. Worked out once for every new list from the database */
function data(){if(memo&&memo.r===agRuns&&memo.e===agEvents)return memo;
  const by=(list,when)=>{const m=new Map();list.forEach(x=>{if(!x||!x.agent)return;const k=String(x.agent);m.has(k)?m.get(k).push(x):m.set(k,[x])});m.forEach(l=>l.sort((a,b)=>ms(when(b))-ms(when(a))));return m};
  names=null;return memo={r:agRuns,e:agEvents,runs:by(agRuns,r=>r.started||runAt(r)),events:by(agEvents,evAt),probs:null}}
const runsOf=id=>data().runs.get(id)||[],eventsOf=id=>data().events.get(id)||[];
function agList(){const d=data();if(names)return names;const l=cfgItems("agent").map(x=>({...x,name:x.name||x.id,on:x.on!==false}));const known=new Set(l.map(x=>x.id));
  [...d.runs.keys(),...d.events.keys()].forEach(id=>{if(!known.has(id)){known.add(id);l.push({id,name:cap1(id.replace(/[-_]+/g," ")),note:"",on:true,custom:true,guest:true})}});return names=l}
Object.defineProperty(window,"AGENTS",{get:agList,configurable:true});
const agentOf=id=>agList().find(a=>a.id===id)||null;
const nameOf=id=>(agentOf(id)||{name:cap1(String(id||"Agent").replace(/[-_]+/g," "))}).name;
const colourOf=id=>{const r=(INFO[id]||["own"])[0];return ROOMS.find(x=>x[0]===r)[2]};
const iconOf=id=>(INFO[id]||[])[1]||"i-agent";
/* a line the person wrote in Customize wins over ours */
const doesOf=a=>INFO[a.id]&&!(cfgRaw["agent."+a.id]||{}).note?INFO[a.id][2].replace(/\{([a-z-]+)\}/g,(m,id)=>nameOf(id)):a.note||(a.guest?"It has reported runs here, but it is not in your list of agents.":"No description yet. Add one in Customize.");
const keyOf=s=>{let h=5381;for(let i=0;i<s.length;i++)h=(h*33^s.charCodeAt(i))>>>0;return"p"+h.toString(36)};
/* open errors and bugs, the same one only once; and a failed last run that left no event behind */
function agProblems(){const d=data();if(d.probs)return d.probs;const m=new Map();
  d.events.forEach((list,id)=>list.filter(isOpen).forEach(e=>{const level=/bug/i.test(e.level)?"bug":"error",msg=String(e.msg||"").trim()||"Something went wrong. No details were saved.",k=keyOf(id+"|"+level+"|"+msg);
    let p=m.get(k);if(!p)m.set(k,p={key:k,agent:id,level,msg,fix:"",ts:evAt(e),ids:[],run:""});p.ids.push(e.id);if(!p.fix&&e.fix)p.fix=String(e.fix)}));
  d.runs.forEach((list,id)=>{const r=list[0];if(!failed(r)||r.fixed_at||eventsOf(id).some(e=>isBad(e)&&(e.run_id===r.id||ms(evAt(e))>=ms(r.started))))return;const k=keyOf(id+"|run|"+r.id);
    m.set(k,{key:k,agent:id,level:"error",msg:"The last run failed: "+(r.summary||r.error||r.step||"no reason was saved"),fix:String(r.fix||""),ts:runAt(r),ids:[],run:r.id})});
  return d.probs=[...m.values()].sort((a,b)=>ms(b.ts)-ms(a.ts))}
function agStats(id){const runs=runsOf(id),done=runs.filter(r=>!isRunning(r)),bad=done.filter(failed).length,time=done.filter(r=>r.started&&r.ended).map(r=>(ms(r.ended)-ms(r.started))/1000).filter(s=>s>=0),p=agProblems().filter(x=>x.agent===id);
  return{runs:runs.length,success:done.length?Math.round(100*(done.length-bad)/done.length):null,avg:time.length?Math.round(time.reduce((a,b)=>a+b,0)/time.length):null,errors:p.filter(x=>x.level==="error").length,bugs:p.filter(x=>x.level==="bug").length,last:runs[0]}}
function agState(id){const a=agentOf(id),r=runsOf(id)[0];return working(r)?"work":a&&!a.on?"off":agProblems().some(p=>p.agent===id)?"bad":r?"ok":"none"}

/* ---------- words ---------- */
/* "3 h ago", "yesterday", then the date: an old run is never "working" */
function when(v){const t=ms(v);if(!t)return"";const m=Math.round((Date.now()-t)/6e4);if(m<1)return"just now";if(m<60)return m+" min ago";const d=iso(new Date(t)),n=iso(new Date());
  if(d===n||m<720)return Math.round(m/60)+" h ago";if(d===addDays(n,-1))return"yesterday";return fmt(d)+(d.slice(0,4)===n.slice(0,4)?"":" "+d.slice(0,4))}
const howLong=s=>s<60?Math.max(1,Math.round(s))+" s":s<3600?Math.round(s/60)+" min":(s/3600).toFixed(1).replace(".0","")+" h";
const many=(n,one,more)=>n+" "+(n===1?one:more||one+"s");
const cutText=(s,n)=>{s=String(s||"").trim();return s.length>n?s.slice(0,n-1).trim()+"…":s};
/* the sign and the words for a run */
const markOf=r=>working(r)?["blue","i-play","Working"]:isRunning(r)?["gray","i-minus","No end reported"]:failed(r)?["red","!","Failed"]:/warn/i.test(r.status||"")?["orange","!","Done, with a warning"]:["green","i-check","Done"];
const markHtml=([c,i,l])=>`<span class="agm" data-c="${c}">${i.startsWith("i-")?ico(i):i}<span class="ag-visually-hidden">${esc(l)}: </span></span>`;
const saidIn=r=>working(r)?String(r.step||r.summary||"Working"):isRunning(r)?"Started, but never reported an end":String(r.summary||r.error||r.step||markOf(r)[2]);
const stepNow=r=>`${esc(cutText(saidIn(r),120))}, started ${when(r.started)}`;
const TRIGGER={schedule:"on schedule",request:"from a request",manual:"started by hand",phone:"started from the phone"};
/* no database yet, or none at all in this view */
const gone=()=>window.ajDbState==="none",loading=()=>!gone()&&agRuns===AG_NONE;
const soon=()=>cloudState().ok?`Starts at the next check, ${nextCheckTxt()}.`:"The cloud runner is not running, so this waits until it is back on.";

/* ---------- small parts ---------- */
const tile=(i,c)=>`<span class="ic agt" data-c="${c}">${ico(i)}</span>`;
const chev=()=>ico("i-chev","chev");
const head=(t,btn)=>`<div class="agh"><h2>${t}</h2>${btn||""}</div>`;
const info=(i,c,l,sub)=>`<div class="irow">${tile(i,c)}<span class="lab">${esc(l)}${sub?`<small>${esc(sub)}</small>`:""}</span></div>`;
/* draw a box only when it really changed: no flicker, and nothing that is being typed or read gets lost */
function put(id,html){const el=at(id);if(!el||el._ag===html)return;el._ag=html;redraw(el,html)}
/* sections that can be folded: open on a computer, closed on a phone, until the person decides */
const foldOn=k=>{const v=(ui.agFold||{})[k];return v===undefined?!phone.matches:!!v};
const foldHead=(k,t)=>`<h2 class="agh"><button type="button" class="agfold" data-act="ag-fold" data-arg="${k}" aria-expanded="${foldOn(k)}"><span>${t}</span>${ico("i-chev")}</button></h2>`;
const barOf=r=>{const p=Math.round(+r.progress);return p>0&&p<=100?p:0};
const bar=(p,l)=>`<span class="agbar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${p}" aria-label="${esc(l)}"><i style="width:${p}%"></i></span>`;

/* ---------- 1 right now ---------- */
function nowHtml(){
  if(gone())return head("Right now")+`<div class="grp-b">${info("i-info","gray","No live data in this view","Open ApplyJet on claude.ai, signed in, to see what the agents are doing.")}</div>`;
  if(loading())return head("Right now")+`<div class="grp-b">${info("i-clock","gray","Loading what the agents are doing")}</div>`;
  const c=cloudState(),busy=agList().filter(a=>agState(a.id)==="work"),last=agRuns.reduce((a,r)=>ms(runAt(r))>ms(a&&runAt(a))?r:a,null),week=agRuns.filter(r=>Date.now()-ms(r.started||runAt(r))<7*864e5),bad=week.filter(failed).length;
  const rows=[`<button type="button" class="irow inav" data-v="sched" data-tab-to="runs">${tile("i-bolt",c.color)}<span class="lab"><span class="agname">Cloud runner<span class="pill" data-c="${c.color}">${esc(c.k==="on"?"On":c.l)}</span></span><small>${esc(c.text)}</small></span>${chev()}</button>`];
  busy.forEach(a=>{const r=runsOf(a.id)[0],p=barOf(r);rows.push(`<button type="button" class="irow inav agbusy" data-act="ag-open" data-arg="${esc(a.id)}">${tile(iconOf(a.id),colourOf(a.id))}<span class="lab">${esc(a.name)} is working<small>${stepNow(r)}</small>${p?bar(p,a.name+" progress"):""}</span>${p?`<span class="val num">${p}%</span>`:""}${chev()}</button>`)});
  if(!busy.length)rows.push(info("i-moon","gray","No agent is working right now",last?`Last run: ${nameOf(last.agent)}, ${when(runAt(last))}`:"There are no runs yet. Open an agent below to start one."));
  if(!agProblems().length&&agRuns.length)rows.push(info("i-check","green","No open problems"));
  return head("Right now")+`<div class="grp-b">${rows.join("")}</div>${agRuns.length?`<p class="grp-f">${week.length?`${many(week.length,"run")} in the last 7 days${bad?`, ${bad} failed`:", none failed"}.`:"No runs in the last 7 days."}</p>`:""}`}

/* ---------- 2 problems ---------- */
const askText=p=>`Fix this problem of the ${nameOf(p.agent)}: ${p.msg}${p.fix?` Suggested fix: ${p.fix}`:""}`;
const asked=p=>requests.some(r=>r.status==="pending"&&r.agent==="brain"&&r.text===askText(p));
function probHtml(p,sheet){const fixer=agentOf("brain"),dis=!dbRef||!canEdit?" disabled":"",was=asked(p);
  return`<div class="agprob"><span class="agm" data-c="red" aria-hidden="true">!</span><div class="agpb"><div class="agpt">${sheet?"":`<button type="button" class="aglink" data-act="ag-open" data-arg="${esc(p.agent)}">${esc(nameOf(p.agent))}</button>`}<span>${esc([p.level==="bug"?"Bug":"",when(p.ts),p.ids.length>1?p.ids.length+" times":""].filter(Boolean).join(", "))}</span></div>
    ${fold((sheet?"s":"")+p.key,esc(p.msg),3)}${p.fix?`<div class="agfix">${fold((sheet?"sf":"f")+p.key,`<b>How to fix it:</b> ${esc(p.fix)}`,3)}</div>`:""}
    <div class="agbtns"><button type="button" class="btn ghost sm" data-act="ag-fix" data-arg="${p.key}"${dis}>Mark as fixed</button>${fixer&&fixer.on&&p.agent!=="brain"?`<button type="button" class="btn ghost sm" data-act="ag-brain" data-arg="${p.key}"${was?" disabled":dis}${was?"":` aria-label="Ask the ${esc(fixer.name)} to repair it"`}>${was?"Asked, waiting to start":"Ask the "+esc(fixer.name)}</button>`:""}</div></div></div>`}
function probsHtml(){const l=agProblems();if(!l.length)return"";
  return head("Problems",l.length>1?`<button type="button" class="btn ghost sm" data-act="ag-fixall"${!dbRef||!canEdit?" disabled":""}>Mark all as fixed</button>`:"")+`<div class="grp-b">${more.take("ag-probs",l,3,()=>put("agProbs",probsHtml())).map(p=>probHtml(p)).join("")}</div>${more.foot("ag-probs")}`}

/* ---------- 3 all agents: who works or needs a look first, then the newest run, switched off last ---------- */
const RANK={work:0,bad:1,ok:2,none:3,off:4};
/* switched on is green only while the runner can really start it */
const signHtml=a=>a.guest?"":`<span class="pill" data-c="${a.on&&cloudState().ok?"green":"gray"}">${a.on?"On":"Off"}</span>`;
function rowHtml(a){const st=agState(a.id),r=runsOf(a.id)[0],w=r?(st==="work"?"now":when(isRunning(r)?r.started:runAt(r))):gone()||loading()?"":"No run yet";
  return`<button type="button" class="irow agrow${a.on?"":" off"}" data-act="ag-open" data-arg="${esc(a.id)}"><span class="ic agt" data-c="${colourOf(a.id)}">${ico(iconOf(a.id))}${st==="bad"?`<b class="agalert"><span class="ag-visually-hidden">Has a problem. </span></b>`:""}</span>
    <span class="lab"><span class="agn">${esc(a.name)}</span><small class="agcut">${esc(a.note||doesOf(a))}</small>${r?`<span class="agsaid">${markHtml(markOf(r))}<span>${esc(saidIn(r))}</span></span>`:""}</span>
    <span class="agside">${w?`<span class="agw">${w}</span>`:""}${signHtml(a)}</span>${chev()}</button>`}
function allHtml(){const l=agList().map((a,i)=>({a,i,k:RANK[agState(a.id)],t:ms(runAt(runsOf(a.id)[0]||{}))})).sort((x,y)=>x.k-y.k||y.t-x.t||x.i-y.i).map(x=>x.a);
  return head("All agents",`<button type="button" class="btn ghost sm" data-cust="agents">Customize</button>`)+`<div class="grp-b">${more.take("ag-all",l,8,()=>put("agAll",allHtml())).map(rowHtml).join("")}</div>${more.foot("ag-all")}`}

/* ---------- 4 the office, 5 activity (everything the agents said that isn't an open problem) ---------- */
function roomHtml(){if(!foldOn("office"))return foldHead("office","Office");const l=agList();
  return foldHead("office","Office")+`<div class="grp-b">${agOffice(ROOMS.map(([k,name,c])=>({name,c,list:l.filter(a=>(INFO[a.id]||["own"])[0]===k).map(a=>{const st=agState(a.id),r=runsOf(a.id)[0];return{id:a.id,name:a.name,ico:iconOf(a.id),st,say:st==="work"?"working now":st==="off"?"switched off":(st==="bad"?"has a problem, ":"")+(r?"last run "+when(runAt(r)):"no run yet")}})})).filter(r=>r.list.length))}</div><p class="grp-f">A lit screen means it is working now. An empty chair means it is switched off.</p>`}
const EV={error:["green","i-check","Fixed"],bug:["green","i-check","Fixed"],warn:["orange","!","Warning"],warning:["orange","!","Warning"],ok:["green","i-check","Done"],info:["gray","i-info","Note"]};
const evMark=e=>EV[String(e.level||"info").toLowerCase()]||EV.info;
const notes=list=>list.filter(e=>!isOpen(e));
function feedHtml(){if(!foldOn("feed"))return foldHead("feed","Activity");const l=notes(agEvents).sort((a,b)=>ms(evAt(b))-ms(evAt(a)));
  return foldHead("feed","Activity")+(l.length?`<div class="grp-b">${more.take("ag-feed",l,5,()=>put("agFeed",feedHtml())).map(e=>`<button type="button" class="irow agline" data-act="ag-open" data-arg="${esc(e.agent)}">${markHtml(evMark(e))}<span class="lab"><span class="agcut">${esc(e.msg||"No text")}</span><small>${esc(nameOf(e.agent))}, ${when(evAt(e))}</small></span></button>`).join("")}</div>${more.foot("ag-feed")}`:`<div class="grp-b"><p class="empty">${gone()?"No live data in this view.":loading()?"Loading the activity":"Nothing here yet. What the agents report shows up here."}</p></div>`)}

/* ---------- the sheet of one agent ---------- */
let sheetId=null,draft={id:"",job:"",own:null};
const jobLabel=r=>`${r.role||"a job"} at ${r.company||"a company"}`;
function jobsFor(a){const want=(RUN[a.id]||{}).jobs;if(!want)return[];return rows.filter(r=>want.includes(r.status)).sort((x,y)=>want.indexOf(x.status)-want.indexOf(y.status)||String(lastAct(y)).localeCompare(String(lastAct(x)))).slice(0,60)}
const jobOf=a=>{const l=jobsFor(a);return l.find(r=>r.id===draft.job)||l[0]||null};
function askFor(a){const R=RUN[a.id]||{ask:`Run the agent "${a.name}"${a.note?": "+a.note:"."}`},j=jobOf(a);return R.ask.replace("{job}",()=>j?jobLabel(j):a.id==="interview-coach"?"my next interview":"the newest job")}
/* what is already in the list for this agent, so nobody starts it twice */
function waiting(a){const R=RUN[a.id]||{},p=requests.filter(r=>r.status==="pending");if(R.kind==="full"){const n=ctlNow().run_now;return n&&n.mode==="full"?[{text:"A full run"}]:[]}return p.filter(r=>R.kind?r.type===RUN_KINDS[R.kind].type:r.agent===a.id)}
function runHtml(a){if(a.guest)return"";const R=RUN[a.id]||{},wait=R.mail?[]:waiting(a),dis=!a.on||(!R.mail&&(!dbRef||!canEdit));
  const why=!a.on?"It is switched off. Switch it on in Customize first.":R.mail?"":gone()||!dbRef?"Open ApplyJet on claude.ai, signed in, to start a run.":!canEdit?"View only: your account can't start a run.":"";
  const waits=wait.length?`<button type="button" class="irow inav noic" data-v="sched" data-tab-to="runs"><span class="lab">Already waiting to start<small>${esc(wait.length>1?many(wait.length,"request")+". "+soon():(R.kind?"":cutText(wait[0].text,90)+" ")+soon())}</small></span><span class="val">Requests</span>${chev()}</button>`:"";
  if(R.kind||R.mail)return head("Run now")+`<div class="grp-b">${waits||`<div class="irow noic agrun"><span class="lab">${esc(R.say)}<small>${esc(why||(R.mail?"":soon()))}</small></span><button type="button" class="btn sm" data-act="${R.mail?"ag-mail":"ag-run"}" data-arg="${esc(R.kind||"")}"${dis?" disabled":""}>${R.mail?"Write":"Run now"}</button></div>`}</div>`;
  const jobs=jobsFor(a);
  return head("Run now")+`<div class="grp-b">${waits}${jobs.length?Kit.pick({l:"Job",drop:true,opts:jobs.map(r=>[r.id,[r.company,r.role].filter(Boolean).join(", ")||"No name"]),val:(jobOf(a)||{}).id,act:"ag-job",dis}):""}
    <div class="irow noic iarea"><label class="lab" for="agTxt">What it should do</label><textarea class="inp" id="agTxt" rows="3" maxlength="2000"${dis?" disabled":""}>${esc(draft.own??askFor(a))}</textarea></div>
    <div class="irow noic agrun"><span class="lab"><small>${esc(why||soon()+" You can cancel it in Schedule.")}</small></span><button type="button" class="btn sm" data-act="ag-ask"${dis?" disabled":""}>Run now</button></div></div>`}
function topHtml(a){const st=agState(a.id),r=runsOf(a.id)[0],p=agProblems().filter(x=>x.agent===a.id),pc=r?barOf(r):0;
  return`<div class="agwhat" tabindex="-1" autofocus>${fold("agw"+a.id,esc(doesOf(a)),4)}</div>${st==="work"?`<div class="grp-b"><div class="irow noic"><span class="lab">Working now<small>${stepNow(r)}</small>${pc?bar(pc,a.name+" progress"):""}</span>${pc?`<span class="val num">${pc}%</span>`:""}</div></div>`:""}${p.length?`<div class="agbox">${head(p.length>1?"Problems":"Problem")}<div class="grp-b">${p.map(x=>probHtml(x,true)).join("")}</div></div>`:""}`}
/* the run that is going on now is at the top of the sheet, not here again */
function runsHtml(a){const all=runsOf(a.id),l=working(all[0])?all.slice(1):all,s=agStats(a.id);if(gone()||loading())return"";
  if(!l.length)return head("Last runs")+`<div class="grp-b"><p class="empty">${all.length?"This is its first run.":"No run yet."}</p></div>`;
  return head("Last runs")+`<div class="grp-b">${more.take("ag-runs",l,5,()=>sheetId&&put("agShRuns",runsHtml(agentOf(sheetId)))).map(r=>{const t=r.started&&r.ended?(ms(r.ended)-ms(r.started))/1000:-1;
    return`<div class="irow noic agline">${markHtml(markOf(r))}<div class="lab">${fold("agr"+r.id,esc(saidIn(r)),2)}<small>${esc([when(isRunning(r)?r.started:runAt(r)),t>=0?"took "+howLong(t):"",+r.processed?many(+r.processed,"item"):"",TRIGGER[r.trigger]||String(r.trigger||"")].filter(Boolean).join(", "))}</small></div></div>`}).join("")}</div>${more.foot("ag-runs")}<p class="grp-f">${many(l.length,"run")}${s.success!=null?`, ${s.success}% went well`:""}${s.avg!=null?`, about ${howLong(s.avg)} each`:""}.</p>`}
function notesHtml(a){const l=notes(eventsOf(a.id));if(!l.length)return"";
  return head("Notes")+`<div class="grp-b">${more.take("ag-notes",l,3,()=>sheetId&&put("agShNotes",notesHtml(agentOf(sheetId)))).map(e=>`<div class="irow noic agline">${markHtml(evMark(e))}<div class="lab">${fold("age"+e.id,esc(e.msg||"No text"),2)}<small>${esc([isBad(e)?"fixed":"",when(evAt(e))].filter(Boolean).join(", "))}</small></div></div>`).join("")}</div>${more.foot("ag-notes")}`}
const setHtml=a=>`<div class="grp-b">${a.guest?"":`<button type="button" class="irow inav noic" data-cust="agents" data-cust-sub="${esc("agent."+a.id)}"><span class="lab">${a.on?"Switched on":"Switched off"}<small>Its name, instructions and the switch are in Customize</small></span><span class="val">Customize</span>${chev()}</button>`}<button type="button" class="irow inav noic" data-act="ag-chat"><span class="lab">Ask the assistant about it</span>${chev()}</button></div>`;
function drawSheet(){const a=sheetId&&agentOf(sheetId);if(!a)return;put("agShTop",topHtml(a));put("agShRun",runHtml(a));put("agShRuns",runsHtml(a));put("agShNotes",notesHtml(a));put("agShSet",setHtml(a))}
function openAgent(id){const a=agentOf(id);if(!a){toast("That agent is not in the list any more");return false}
  if(draft.id!==id)draft={id,job:"",own:null};more.reset("ag-runs");more.reset("ag-notes");
  const s=openSheet({title:a.name,body:`<div class="agsh"><div id="agShTop"></div><div id="agShRun"></div><div id="agShRuns"></div><div id="agShNotes"></div><div id="agShSet"></div></div>`,onClose:()=>{sheetId=null}});sheetId=id;drawSheet();
  /* a link in the sheet leads to another screen: close first, so the way there is free */
  s.querySelector(".agsh").addEventListener("click",e=>{if(e.target.closest("[data-cust],[data-v]"))closeSheet()});return true}

/* ---------- drawing ---------- */
function renderAgents(){put("agNow",nowHtml());put("agProbs",probsHtml());put("agAll",allHtml());put("agRoom",roomHtml());put("agFeed",feedHtml());agOfficePlay();drawSheet()}
function agRefresh(){if(viewOn("agents"))renderAgents();else drawSheet()}
let soonQ=0;const agSoon=()=>{if(!soonQ)soonQ=requestAnimationFrame(()=>{soonQ=0;agRefresh()})};
["aj:cloud","aj:rows","aj:nodb"].forEach(n=>document.addEventListener(n,agSoon));
/* a request that was left or picked up changes "waiting to start" */
onDb(db=>db.collection("requests").onSnapshot(()=>agSoon(),()=>{}));
onCfg(["agent."],()=>{names=null;agSoon()});
phone.addEventListener?.("change",agSoon);
/* "3 min ago" has to move on; nothing is drawn while the page is in the background */
setInterval(()=>{if(!document.hidden)agRefresh()},60000);
document.addEventListener("visibilitychange",()=>{if(!document.hidden)agSoon()});

/* ---------- buttons ---------- */
onAct("ag-open",b=>openAgent(b.dataset.arg));
onAct("ag-fold",b=>{const k=b.dataset.arg;ui.agFold={...(ui.agFold||{}),[k]:!foldOn(k)};saveUI();renderAgents()});
const fail=(e,what)=>{noteDenied(e);toast(what+": "+(e&&(e.message||e.code)||"try again"))};
/* the database sends the new list by itself; the copy here is changed too, so the screen is right at once */
function patchLocal(col,ids,change){const f=l=>l.map(x=>ids.has(x.id)?{...x,...change(x.id)}:x);if(col==="agent_events")agEvents=f(agEvents);else agRuns=f(agRuns);setBadge("agents",agProblems().length);agRefresh()}
async function setFixed(list,btn){if(!dbRef){toast("Sign in to claude.ai to save changes");return}if(!canEdit){roMsg();return}
  const now=nowISO(),evs=new Map(),runs=new Set(),home=btn&&btn.closest("#agProbs,#agShTop");
  list.forEach(p=>{p.ids.forEach(id=>{const e=agEvents.find(x=>x.id===id);if(e)evs.set(id,{status:e.status??null,fixed_at:e.fixed_at??null})});if(p.run)runs.add(p.run)});
  const save=undo=>Promise.all([...[...evs].map(([id,old])=>dbRef.collection("agent_events").doc(id).update(undo?old:{status:"fixed",fixed_at:now})),...[...runs].map(id=>dbRef.collection("agent_runs").doc(id).update({fixed_at:undo?null:now}))]);
  const show=undo=>{if(evs.size)patchLocal("agent_events",evs,id=>undo?evs.get(id):{status:"fixed",fixed_at:now});if(runs.size)patchLocal("agent_runs",runs,()=>({fixed_at:undo?null:now}))};
  if(btn)btn.disabled=true;
  try{await save(false)}catch(e){fail(e,"Couldn't save");if(btn)btn.disabled=!canEdit;return}
  show(false);toast(list.length>1?`${list.length} problems marked as fixed`:"Marked as fixed",()=>save(true).then(()=>show(true),e=>fail(e,"Couldn't undo")));
  /* the button is gone: go on with the next problem, or with what is left */
  if(home&&(!document.activeElement||document.activeElement===document.body)){const n=home.querySelector('[data-act="ag-fix"]')||(home.id==="agProbs"?document.querySelector("#agAll button"):home.querySelector(".agwhat"));if(n)n.focus({preventScroll:true})}}
const probOf=k=>agProblems().find(p=>p.key===k);
onAct("ag-fix",b=>{const p=probOf(b.dataset.arg);if(p)setFixed([p],b);else agRefresh()});
onAct("ag-fixall",b=>setFixed(agProblems().slice(),b));
/* leave a job for the runner; Undo takes it out of the list again as long as nobody started it */
async function leave(text,agent,extra){const from=Date.now()-1000;if(!await addRequest({type:"custom",text,agent,...(extra||{})}))return false;
  toast(`${nameOf(agent)}: ${queuedMsg().replace(/^./,c=>c.toLowerCase())}`,()=>{const r=requests.find(x=>x.status==="pending"&&x.agent===agent&&x.text===text&&ms(x.created)>=from);
    if(!r){toast("It has already started");return}dbRef.collection("requests").doc(r.id).delete().then(()=>{toast("Taken out of the list");setTimeout(agRefresh,300)},e=>fail(e,"Couldn't undo"))});setTimeout(agRefresh,300);return true}
onAct("ag-brain",async b=>{const p=probOf(b.dataset.arg);if(!p)return agRefresh();b.disabled=true;if(!await leave(askText(p),"brain"))b.disabled=!canEdit});
onAct("ag-run",async b=>{b.disabled=true;const ok=await queueRun(b.dataset.arg);if(!ok)b.disabled=!canEdit;setTimeout(agRefresh,300)});
onAct("ag-ask",async b=>{const a=agentOf(sheetId),t=at("agTxt"),text=String(t&&t.value||"").trim();if(!a)return;if(!text){toast("Write what it should do first");t&&t.focus();return}
  b.disabled=true;const j=jobOf(a);if(await leave(text,a.id,j?{application_id:j.id}:null)){draft={id:a.id,job:draft.job,own:null};if(at("agTxt"))at("agTxt").value=askFor(a)}b.disabled=!canEdit});
onAct("ag-job",(el,e,v)=>{const a=agentOf(sheetId);if(!a)return;const old=jobOf(a);draft.job=v;const now=jobOf(a);
  /* keep the person's own words, only the job in them changes */
  if(draft.own!=null)draft.own=old&&now&&draft.own.includes(jobLabel(old))?draft.own.split(jobLabel(old)).join(jobLabel(now)):draft.own;const t=at("agTxt");if(t)t.value=draft.own??askFor(a)});
document.addEventListener("input",e=>{if(e.target.id==="agTxt")draft.own=e.target.value});
onAct("ag-mail",()=>{closeSheet();openOutreach({type:"email"})});
onAct("ag-chat",()=>{const n=nameOf(sheetId);closeSheet();openAssistant(`What did the ${n} do lately, and is anything wrong with it?`)});

Object.assign(window,{agStats,agState,agProblems,openAgent,renderAgents,agRefresh,agWhen:when});
})();

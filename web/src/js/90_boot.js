/* ---------- start: draw the page, connect the database, follow live data ---------- */
/* everything that shows applications; screens that aren't open are drawn when they open. Event "aj:rows": the applications or a setting about them changed */
function renderAll(){document.dispatchEvent(new CustomEvent("aj:rows"));renderDash();renderBoard();renderBell();renderContacts();if(["ana","cal","out"].includes(ui.view))redrawView(ui.view);if(openId&&!rows.some(r=>r.id===openId))closeAll()}
function renderMe(){const n=pfName();$("meName").textContent=n;$("meRole").textContent=clientId?"Client":pf().role_line||"";$("meAv").textContent=n.split(/\s+/).map(w=>w[0]).slice(0,2).join("").toUpperCase()}
onView("ana",()=>renderAnalytics());onView("cal",()=>renderCal());onView("out",()=>renderOutreach());onView("agents",()=>renderAgents());onView("board",()=>renderBoard());
onCfg(["pipeline"],()=>{syncStages();renderAll()});onCfg(["profile"],renderMe);

applyLook();renderNav();renderMe();initTabs();tick();
{const st=cfg("layout").start;show(st&&st!=="last"?st:ui.view||"dash")}
renderAll();renderFlow();renderFLocs();
$("latest").innerHTML=`<li class="empty">Loading your applications…</li>`;


/* follow a collection: live(db,"resumes",list=>{...},"what to say when it can't be read") */
function live(q,ok,bad){q.onSnapshot(s=>{try{ok(s.docs.map(d=>docIn({id:d.id,...d.data()})))}catch(e){console.error(e)}},e=>{if(bad)bad(e)})}
const liveDoc=(ref,ok)=>ref.onSnapshot(s=>{try{ok(s.exists?s.data():null)}catch(e){console.error(e)}},()=>{});
const failIn=(id,text)=>()=>{const b=$(id);if(b)b.innerHTML=b.tagName==="UL"?`<li class="empty">${text}</li>`:`<div class="card empty">${text}</div>`};
/* follow the data of the person who is open: the owner, or a client (04_clients.js). Runs again when another person is opened */
let flowAll=[],flowOwn=null,reqAll=[],runAll=[],eventAll=[];
function dbFollow(root){const db=dbRef=clientDb(root,clientId);
  col=db.collection("applications");ccol=db.collection("contacts");sdoc=db.doc("settings/prefs");
  cfgAttach(db);
  live(col,l=>{rows=l;renderAll()},e=>toast("Couldn't load applications ("+(e&&e.code||"error")+")"));
  live(ccol,l=>{contacts=l;renderContacts()});
  liveDoc(sdoc,d=>{if(d){settings={...settings,...d};renderAll()}});
  liveDoc(db.doc("settings/crm"),d=>{crmDoc=d;if(d&&Array.isArray(d.saved_filters)){savedF=d.saved_filters.filter(x=>x&&x.id&&x.name);store.set(clientKey("aj-saved-filters"),savedF);renderBoard()}});
  live(db.collection("resumes"),l=>{resumes=l;renderResumes();renderInspo()},failIn("resList","Couldn't load resumes."));
  const agents=()=>{agRuns=runAll.filter(isMine);agEvents=eventAll.filter(isMine);setBadge("agents",AGENTS.reduce((a,x)=>{const s=agStats(x.id);return a+s.errors+s.bugs},0));if(viewOn("agents"))renderAgents()};
  live(db.collection("agent_runs"),l=>{runAll=l;agents()});
  live(db.collection("agent_events"),l=>{eventAll=l;agents()});
  liveDoc(db.doc("settings/cloud"),d=>{cloud=d;cloudFire();renderCloud()});
  liveDoc(db.doc("settings/cloud_control"),d=>{cloudCtl=d;cloudFire();renderCtl()});
  live(db.collection("cloud_runs").orderBy("started","desc").limit(60),l=>{cloudRuns=l;cloudFire();renderRuns()},failIn("runList","Couldn't load run history."));
  live(db.collection("requests"),l=>{reqAll=l;requests=l.filter(isMine);renderRequests();setBadge("sched",requests.filter(r=>r.status==="pending").length)});
  live(db.collection("outreach"),l=>{outreach=l;renderOutreach()});
  live(db.collection("inspirations"),l=>{inspo=l;renderInspo()},failIn("insList","Couldn't load inspiration resumes."));
  /* the steps are the same for everybody, the standard answers belong to the person */
  const flowNew=()=>{flow=clientId?[...flowAll.filter(d=>d.id!=="answers"),...(flowOwn?[{id:"answers",...flowOwn}]:[])]:flowAll;renderFlow();document.dispatchEvent(new CustomEvent("aj:flow"))};
  flowOwn=null;live(db.collection("workflow"),l=>{flowAll=l;flowNew()});if(clientId)liveDoc(db.doc("workflow/answers"),d=>{flowOwn=d;flowNew()});
  live(db.collection("projects"),l=>{pool=l;flowNew()});
  DBF.forEach(f=>{try{f(db)}catch(e){console.error(e)}})}
(async()=>{let root=await window.claude?.use?.("db");
  if(!root){window.ajDbState="none";document.dispatchEvent(new CustomEvent("aj:nodb"));["latest","inbox"].forEach(id=>{const b=$(id);if(b)b.innerHTML=`<li class="empty">Open ApplyJet on claude.ai, signed in, to see your applications.</li>`});return}
  dbFollow(root);
  /* the clients themselves; the one that was open last time is opened again */
  let again=ui.client||"";
  live(root.collection("clients"),l=>{clients=l.filter(c=>CL_ID.test(c.id));document.dispatchEvent(new CustomEvent("aj:clients"));
    if(clientId&&!clients.some(c=>c.id===clientId))openClient("",true);else if(again&&!clientId&&clients.some(c=>c.id===again))openClient(again,true);again=""});
  claude.use("mcp").then(m=>{mcp=m;document.dispatchEvent(new CustomEvent("aj:mcp"))});
  claude.use("downloads").then(d=>{downloads=d});
  claude.use("sample").then(s=>{aiReal=s;aiSync()})})();
aiSync();
/* people who can only look: ask up front, so nothing fails on the first save */
(async()=>{try{const u=window.claude&&window.claude.use?await window.claude.use("user"):null;if(!u)return;let w=null;
  if(typeof u.can==="function")w=await u.can("data.write");else if(typeof u.canEdit==="boolean")w=u.canEdit;if(w===false)setReadOnly()}catch(e){}})();

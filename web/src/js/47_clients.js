/* ---------- Clients: the people ApplyJet applies for besides the owner ----------
   04_clients.js holds the records and opens a client; this file draws the list, the details, the add form, the card on the Dashboard,
   the switcher (button with the name, top right) and the bar that says who is open.
     clState(c)       {k,l,color,work}: how a client is doing in plain words; work = new applications are allowed
     clNums[id]       their numbers, read from their own data when they are on the screen, three clients at a time; clNum(c) = these, or what
                      the last run wrote into the record (stats)
     clNeeds(c)       what has to be there before work can start
     clRunAll()       one request for the cloud runner per client who can work today */
const clNums={},clBusy=new Set();let clWait=[],clAt=0,clOpenId="";
const clName=c=>String(c&&(c.name||c.id)||"");
const clFirst=c=>clName(c).trim().split(/\s+/)[0];
const clGet=id=>clients.find(c=>c.id===id);
const CL_KEEP=6e4;                                   /* numbers are read again after a minute */
const CL_SETS=["applications","resumes","contacts","outreach","projects","inspirations","workflow","settings","config","files"];
const CL_LOGS=["requests","agent_runs","agent_events","cloud_runs"];   /* shared lists where a client is only a field */

function clState(c){const end=String(c.end||"").slice(0,10),s=(k,l,color,work)=>({k,l,color,work});
  if(c.status==="ended"||(end&&end<T))return s("ended",end?"Ended "+fmt(end):"Ended","gray",false);
  if(!c.consent_on)return s("ask","Agreement missing","orange",false);
  if(c.status==="paused")return s("paused","Paused","gray",false);
  if(c.run&&c.run.until&&new Date(c.run.until)>new Date())return s("busy","Working now","green",true);
  const n=end?daysBetween(T,end):99;if(n<=7)return s("soon",n===0?"Ends today":n===1?"Ends tomorrow":`Ends in ${n} days`,"orange",true);
  return s("on",end?"Until "+fmt(end):"Active","green",true)}
/* active first (busy, then by name), then paused, then ended */
const clSorted=()=>{const o={busy:0,soon:1,on:1,ask:2,paused:3,ended:4};return clients.map(c=>({c,s:clState(c)})).sort((a,b)=>o[a.s.k]-o[b.s.k]||clName(a.c).localeCompare(clName(b.c)))};
/* the first five are judged here (soft = a hint, it stops nothing); the last one is what the tools on the computer still want (stats.missing), and it holds nobody back here */
const clNeeds=c=>{const n=clNums[c.id]||{},eng=[].concat((c.stats||{}).missing||[]).map(String).filter(x=>x&&!/may work|phone|mail|\bname\b|agree|consent|fact|plan|job type/i.test(x));return[
  {k:"agree",l:"They agreed that you apply for them",ok:!!c.consent_on},
  {k:"mail",l:"Their name, email and phone number",ok:!!(c.name&&c.email&&c.phone)},
  {k:"facts",l:"Their experience, for the resume",ok:n.facts!==false,go:["set","profile"],act:"Add it"},
  {k:"plan",l:"Which jobs to look for, and how many a day",ok:n.plan!==false,go:["sched"],act:"Make the plan"},
  {k:"rights",l:"Where they may work",ok:n.rights!==false,go:["set","profile","rights"],act:"Add it",soft:true},
  {k:"eng",l:"For the tools on your computer: "+eng.join(", "),ok:!eng.length,soft:true}]};
const clReady=c=>clNeeds(c).every(x=>x.ok||x.soft);

/* ----- numbers ----- */
/* waiting: a person has to send it. The tools say so with "handoff"; for a client they have not worked for yet it is every ready resume */
function clCount(apps,S){const eng=apps.some(r=>r.handoff||r.gates),wd=(new Date().getDay()+6)%7,mon=addDays(T,-wd),n={today:0,week:0,sent:0,interview:0,offer:0,waiting:0};
  apps.forEach(r=>{const d=String(r.date||"").slice(0,10);if(SENT.has(r.status)&&d){n.sent++;if(d===T)n.today++;if(d>=mon&&d<=T)n.week++}if(r.status==="interview")n.interview++;if(r.status==="offer")n.offer++;if(eng?r.handoff&&(r.status==="tailored"||r.status==="shortlisted"):r.status==="tailored")n.waiting++});
  const day=["mon","tue","wed","thu","fri","sat","sun"][wd];n.target=S&&S.enabled!==false&&(!S.days||S.days.includes(day))&&!(S.pause_until&&S.pause_until>=T)?+S.daily_target||0:0;return n}
async function clRead(id){const at=x=>"clients/"+id+"/"+x,db=dbRef.all;const[a,s,p,w]=await Promise.all([db.collection(at("applications")).get(),...["settings/schedule","config/profile","workflow/answers"].map(x=>db.doc(at(x)).get())]);
  const S=s.exists?s.data():null,P=p.exists?p.data():null,city=((P&&P.contact||[]).find(x=>x.field==="city")||{}).value||(clGet(id)||{}).city||"";
  return{...clCount(a.docs.map(d=>d.data()),S),at:Date.now(),facts:!!(P&&String(P.facts||"").trim().length>40),plan:!!(S&&(S.job_families||[]).length),rights:World.rightsOf(P,w.exists&&w.data().items||[],city).length>0}}
const clNum=c=>clNums[c.id]&&!clNums[c.id].bad?clNums[c.id]:c.stats?{today:0,week:0,interview:0,offer:0,waiting:0,target:0,...c.stats}:null;
/* read the numbers of these clients, at most three at the same time */
function clLoad(ids){if(!dbRef)return;ids.forEach(id=>{const n=clNums[id];if(!clBusy.has(id)&&!clWait.includes(id)&&(!n||Date.now()-n.at>CL_KEEP))clWait.push(id)});
  while(clBusy.size<3&&clWait.length){const id=clWait.shift();clBusy.add(id);
    clRead(id).then(n=>{clNums[id]=n},()=>{clNums[id]={at:Date.now(),bad:true}}).finally(()=>{clBusy.delete(id);clSoon();clLoad([])})}}
let clQ=0;const clSoon=()=>{if(!clQ)clQ=requestAnimationFrame(()=>{clQ=0;renderClients();renderClCard();if(clOpenId&&!document.querySelector("#ajSheet input:focus:not([type=checkbox]),#ajSheet textarea:focus"))clInfo(clOpenId,true)})};

/* ----- the screen ----- */
const clBar=n=>{const t=+n.target||0,p=t?Math.min(100,Math.round(n.today/t*100)):n.today?100:0;return`<span class="clbar"><i style="width:${p}%"></i></span><span class="num">${n.today}${t?" of "+t:""} today</span>`};
function clRow({c,s}){const n=clNum(c),bad=!n&&clNums[c.id],w=(v,one,many)=>`<span class="cln"><b class="num">${v}</b> ${v===1?one:many}</span>`;
  return`<li class="clrow" data-k="${s.k}"><button type="button" class="clgo" data-act="cl-open" data-arg="${esc(c.id)}">${avatar(clName(c))}
    <span class="clwho"><b>${esc(clName(c))}</b><small data-c="${s.color}"><i class="cdot"></i>${esc(s.l)}</small></span>
    ${!n?`<span class="cltoday sub">${bad?"Couldn't read their numbers":"Counting…"}</span>`:`<span class="cltoday">${s.work?clBar(n):""}</span><span class="clnums">${w(n.week,"this week","this week")}${w(n.interview,"interview","interviews")}${w(n.waiting,"ready to send","ready to send")}</span>`}</button>
    <button type="button" class="ib2" data-act="cl-info" data-arg="${esc(c.id)}" aria-label="Details of ${esc(clName(c))}">${ico("i-info")}</button></li>`}
function renderClients(){const box=$("clBody");if(!box||!viewOn("clients"))return;$("clNew").disabled=!canEdit||!dbRef;$("clNew").hidden=!clients.length;
  if(!clients.length){redraw(box,`<div class="card clempty">${ico("i-case")}<h2>${window.ajDbState==="none"?"Not connected":"No clients yet"}</h2><p class="sub">${window.ajDbState==="none"?"Open ApplyJet on claude.ai, signed in, to see your clients.":"Add someone and ApplyJet finds jobs, writes resumes and keeps track for them too. Their data stays apart from yours."}</p><button class="btn" type="button" data-act="cl-new"${canEdit&&dbRef?"":" disabled"}>Add client</button></div>`);return}
  const all=clSorted(),work=all.filter(x=>x.s.work),shown=more.take("clients",all,8,renderClients);clLoad(shown.map(x=>x.c.id));
  const N=work.map(x=>clNum(x.c)).filter(Boolean),sum=k=>N.reduce((a,n)=>a+(+n[k]||0),0),par=Math.max(1,Math.min(8,+ctlNow().parallel||4)),busy=all.filter(x=>x.s.k==="busy").length;
  redraw(box,`<div class="grp"><div class="grp-b">
    ${Kit.row({ico:"i-send",tile:"--blue",l:`${sum("today")}${sum("target")?" of "+sum("target"):""} sent today`,sub:`${work.length} active ${work.length===1?"client":"clients"}${busy?`, ${busy} worked on now`:""}`,right:`<button type="button" class="btn sm" data-act="cl-all"${work.length&&canEdit?"":" disabled"}><span>Run for all</span></button>`})}
    ${Kit.step({ico:"i-agent",tile:"--purple",l:"Clients at the same time",sub:"Each one gets a worker of their own",val:par,min:1,max:8,act:"cl-par"})}</div></div>
    <ul class="cllist">${shown.map(clRow).join("")}</ul>${more.foot("clients")}`)}
/* the card on the Dashboard: only the owner sees it, and only with clients */
function renderClCard(){const b=$("clCard");if(!b)return;const list=clientId?[]:clSorted().filter(x=>x.s.work);const off=!list.length;if(b.classList.contains("none")!==off){b.classList.toggle("none",off);DASH.layout()}if(off||!viewOn("dash"))return;
  const top=list.slice(0,5);clLoad(top.map(x=>x.c.id));
  redraw($("clToday"),top.map(({c,s})=>{const n=clNum(c);return`<button type="button" class="clmini" data-act="cl-open" data-arg="${esc(c.id)}">${avatar(clName(c),true)}<span class="clwho"><b>${esc(clName(c))}</b><small data-c="${s.color}"><i class="cdot"></i>${esc(s.l)}</small></span><span class="cltoday">${n?clBar(n):""}</span></button>`}).join(""));
  $("clMore").textContent=list.length>5?`All ${list.length}`:"All clients"}

/* ----- one client: details, agreement, what is missing ----- */
let clOther=()=>"";   /* one more group of rows: their numbers in another system */
const clWhen=d=>d?"Agreed on "+fmt(d):"Not agreed yet";
function clInfo(id,again){const c=clGet(id);if(!c){closeSheet();return}const s=clState(c),n=clNums[id],miss=s.k==="ended"?[]:clNeeds(c).filter(x=>!x.ok);if(!n)clLoad([id]);
  const body=`<button type="button" class="btn wide" data-act="cl-open" data-arg="${esc(id)}">${id===clientId?"Already open":"Work for "+esc(clFirst(c))}</button>
    ${[["Before work can start",miss.filter(x=>!x.soft)],["Still missing",miss.filter(x=>x.soft)]].map(([t,l])=>!l.length?"":Kit.group(t,l.map(x=>Kit.row({l:x.l,ico:"i-bell",tile:"--orange",right:x.go?`<button type="button" class="btn ghost sm" data-act="cl-fix" data-arg="${esc(id)}" data-to="${esc(x.go.join("/"))}">${esc(x.act)}</button>`:""})))).join("")}
    ${Kit.group("Agreement",[Kit.toggle({l:"They agreed that you apply for them",sub:clWhen(c.consent_on),on:!!c.consent_on,act:"cl-set",arg:"consent_on"}),
      Kit.toggle({l:"Applications may go out without asking each time",sub:c.consent_submit_on?clWhen(c.consent_submit_on):"Off: a person presses Submit",on:!!c.consent_submit_on,act:"cl-set",arg:"consent_submit_on",dis:!c.consent_on})])}
    ${Kit.group("Details",[["name","Name"],["email","Email","email"],["phone","Phone","tel"],["city","City"],["plan","What they booked"],["start","From","date"],["end","Until","date"]].map(([k,l,t])=>Kit.text({l,type:t,val:c[k]||"",act:"cl-set",arg:k,long:true})).concat(Kit.area({l:"Notes",val:c.notes||"",act:"cl-set",arg:"notes",rows:3,max:4000})))}
    ${clOther(c)}
    <div class="grp"><div class="grp-b">${s.k==="ended"?"":Kit.button({l:c.status==="paused"?"Start again":"Pause",act:"cl-pause",arg:id,ico:c.status==="paused"?"i-play":"i-pause",dis:!canEdit||(c.status==="paused"&&!c.consent_on)})}${Kit.button({l:"Save a copy of their data",act:"cl-copy",arg:id,ico:"i-dl"})}${Kit.button({l:"Delete this client",act:"cl-del",arg:id,ico:"i-trash",bad:true,dis:!canEdit})}</div></div>`;
  if(again){const b=$("ajSheetB");if(b&&$("ajSheet").classList.contains("on"))redraw(b,body);return}
  openSheet({title:clName(c),body,onClose:()=>{clOpenId=""}});clOpenId=id}
async function clSave(id,patch,say){if(!canEdit){roMsg();return false}try{await dbRef.all.doc("clients/"+id).update({...patch,updated:nowISO()});if(say)toast(say);return true}catch(e){noteDenied(e);toast("Couldn't save: "+(e&&(e.message||e.code)||"try again"));clSoon();return false}}
const CL_MAIL=/^[^\s@<>]+@[^\s@<>]+\.[a-z]{2,}$/i;
/* what is wrong with a value, in words ("" = fine) */
function clBad(k,v,c){if(k==="name"&&!v)return"A client needs a name";if(k==="email"&&v&&!CL_MAIL.test(v))return"That isn't an email address";
  if(k==="email"&&v){const o=clients.find(x=>x.id!==(c&&c.id)&&String(x.email||"").toLowerCase()===v.toLowerCase());if(o)return clName(o)+" already has this email"}
  if(k==="phone"&&v){const end=x=>String(x||"").replace(/\D/g,"").slice(-8),o=end(v).length>6&&clients.find(x=>x.id!==(c&&c.id)&&end(x.phone)===end(v));if(o)return clName(o)+" already has this number"}
  if(k==="end"&&v&&c&&c.start&&v<c.start)return"This is before the first day";if(k==="start"&&v&&c&&c.end&&v>c.end)return"This is after the last day";return""}
onAct("cl-set",(el,e,v)=>{const id=clOpenId,k=el.dataset.arg,c=clGet(id);if(!c)return;
  if(k==="consent_on"||k==="consent_submit_on"){const p={[k]:v?T:null};if(k==="consent_on"){p.status=v?"active":"paused";if(!v)p.consent_submit_on=null}clSave(id,p,v?"Agreement saved":"Agreement taken back. No new applications for "+clFirst(c));return}
  v=String(v??"").trim();const bad=clBad(k,v,c);custErr(el,bad);if(bad||v===String(c[k]||""))return;clSave(id,{[k]:v||null},"Saved")});
onAct("cl-info",b=>clInfo(b.dataset.arg));
onAct("cl-pause",async b=>{const c=clGet(b.dataset.arg);if(!c)return;const was=c.status||"active",to=was==="paused"?"active":"paused";if(await clSave(c.id,{status:to}))toast(to==="paused"?`${clName(c)} is paused. Nothing new is sent.`:`${clName(c)} is active again`,()=>clSave(c.id,{status:was}))});
/* leave this screen for the place where something is missing, with that client open */
onAct("cl-fix",async b=>{const[v,part,...sub]=b.dataset.to.split("/");if(await openClient(b.dataset.arg)||clientId===b.dataset.arg){closeSheet();if(part)custGo(part,sub.join("/"));else show(v)}});
onAct("cl-open",async b=>{const id=b.dataset.arg||"";if(id===clientId){closeSheet();if(ui.view==="clients")show("dash");return}if(await openClient(id,b.dataset.sure==="1")){if(ui.view==="clients"&&id)show("dash");scrollTo({top:0})}});

/* ----- add a client ----- */
let clForm={};
function clNew(){clForm={start:T};const t=(k,l,type)=>Kit.text({l,type,val:clForm[k]||"",act:"cl-f",arg:k,long:true});
  openSheet({title:"Add client",body:`<div class="grp"><div class="grp-b">${t("name","Name")}${t("email","Email","email")}${t("phone","Phone","tel")}${t("city","City")}${t("end","Until","date")}</div><p class="grp-f">After the last day nothing new is sent. Leave it empty when there is no last day.</p></div>
    <div class="grp"><div class="grp-b">${Kit.toggle({l:"They agreed that you apply for them",sub:"And that you keep their details for it",on:false,act:"cl-f",arg:"consent_on"})}</div></div>`,
    foot:`<button class="btn ghost" type="button" data-act="sheet-x">Cancel</button><button class="btn" type="button" data-act="cl-add">Add</button>`})}
onAct("cl-new",()=>{if(!canEdit){roMsg();return}clNew()});
onAct("cl-f",(el,e,v)=>{const k=el.dataset.arg;clForm[k]=k==="consent_on"?(v?T:null):String(v??"").trim();if(k!=="consent_on")custErr(el,clForm[k]||k!=="name"?clBad(k,clForm[k],clForm):"")});
onAct("cl-add",async b=>{const f=clForm;document.querySelectorAll('#ajSheetB [data-chg="cl-f"]').forEach(el=>{if(el.type!=="checkbox")f[el.dataset.arg]=el.value.trim()});
  let first=null;["name","email","phone","end"].forEach(k=>{const el=document.querySelector(`#ajSheetB [data-arg="${k}"]`),bad=clBad(k,f[k]||"",f);custErr(el,bad);if(bad&&!first)first=el});if(first){first.focus();return}
  /* a few names mean something to the tools: "all" is everybody, "con" can't be a folder on Windows, "demo-" is an example */
  let base=slugOf(f.name,34)||"client";if(/^(me|all|con|prn|aux|nul|com\d|lpt\d|demo-.*)$/.test(base))base="client-"+base;let id=base,n=2;while(clGet(id))id=base+"-"+n++;
  const rec={id,name:f.name,email:f.email||null,phone:f.phone||null,city:f.city||null,status:f.consent_on?"active":"paused",start:T,end:f.end||null,consent_on:f.consent_on||null,created:nowISO(),updated:nowISO()};Object.keys(rec).forEach(k=>{if(rec[k]===null)delete rec[k]});
  b.disabled=true;try{await dbRef.all.doc("clients/"+id).set(rec);if(!clGet(id))clients=[...clients,rec];if(!viewOn("clients"))show("clients");renderClients();clInfo(id);toast(f.name+" is added")}catch(e){noteDenied(e);b.disabled=false;toast("Couldn't add the client: "+(e&&(e.message||e.code)||"try again"))}});

/* ----- a copy, and deleting ----- */
/* everything about one client: {app,kind:"client",version,exported_at,client,data:{applications:{id:doc},...}}. Export, Import and tools/db_sync.py read the same shape */
async function clCopy(c){const db=dbRef.all,out={app:"ApplyJet",kind:"client",version:1,exported_at:nowISO(),client:c,data:{}};
  for(const k of CL_SETS){const s=await db.collection("clients/"+c.id+"/"+k).get();if(s.docs.length)out.data[k]=Object.fromEntries(s.docs.map(d=>[d.id,d.data()]))}return out}
onAct("cl-copy",async b=>{const c=clGet(b.dataset.arg);if(!c)return;b.disabled=true;try{await saveFile(`ApplyJet-client-${slugOf(clName(c))||c.id}-${T}.json`,JSON.stringify(await clCopy(c),null,1))}catch(e){toast("Couldn't read their data: "+(e&&(e.message||e.code)||"try again"))}b.disabled=false});
/* the database does not delete what is below a document, so every document goes by itself; the record goes last and can be tried again */
async function clErase(id,say){const db=dbRef.all;let n=0;const wipe=async q=>{for(let i=0;i<40;i++){const l=(await q().get()).docs.map(d=>d.id);if(!l.length)return;for(let j=0;j<l.length;j+=6){await Promise.all(l.slice(j,j+6).map(x=>db.doc(q.at+"/"+x).delete()));n+=Math.min(6,l.length-j);say(n)}}};
  for(const k of CL_SETS){const at="clients/"+id+"/"+k,q=()=>db.collection(at).limit(200);q.at=at;await wipe(q)}
  for(const k of CL_LOGS){const q=()=>db.collection(k).where("client","==",id).limit(200);q.at=k;await wipe(q)}
  await db.doc("clients/"+id).delete();return n}
onAct("cl-del",b=>{const c=clGet(b.dataset.arg);if(!c)return;const n=clNums[c.id]||{};
  openSheet({title:`Delete ${clName(c)}?`,body:`<p>This deletes ${n.sent!=null?`their ${n.sent+(n.waiting||0)} applications, `:""}resumes, contacts, settings and history. It can't be undone. Save a copy first if you may need something later.</p>`,
    foot:`<button class="btn ghost" type="button" data-act="cl-copy" data-arg="${esc(c.id)}">Save a copy</button><button class="btn danger" type="button" data-act="cl-del2" data-arg="${esc(c.id)}"><span>Delete</span></button>`})});
onAct("cl-del2",async b=>{const c=clGet(b.dataset.arg);if(!c||!canEdit)return;const name=clName(c),t=b.querySelector("span");b.disabled=true;if(clientId===c.id&&!await openClient("",true)){b.disabled=false;return}
  try{await clErase(c.id,n=>{t.textContent="Deleting "+n});delete clNums[c.id];clients=clients.filter(x=>x.id!==c.id);closeSheet();renderClients();renderClCard();toast(name+" and all their data are deleted")}
  catch(e){noteDenied(e);b.disabled=false;t.textContent="Try again";toast("Not everything is deleted yet: "+(e&&(e.message||e.code)||"try again"))}});

/* ----- work for all of them ----- */
onAct("cl-par",(el,e,v)=>saveCtl({parallel:v}));
async function clRunAll(){const all=clSorted().filter(x=>x.s.work).map(x=>x.c);await Promise.all(all.filter(c=>!clNums[c.id]).map(async c=>{try{clNums[c.id]=await clRead(c.id)}catch(e){}}));
  const no=all.filter(c=>!clReady(c)),yes=all.filter(clReady);let n=0,had=0;
  for(const c of yes){if(reqAll.some(r=>r.client===c.id&&r.type==="find_jobs"&&r.status==="pending")){had++;continue}
    if(!await addRequest({type:"find_jobs",client:c.id,text:`Find jobs and apply for ${clName(c)}, following their own plan`,note:"apply run"}))return;n++}
  if(n&&!(ctlNow().run_now&&ctlNow().run_now.mode==="full"))await saveCtl({run_now:{mode:"requests",requested_at:nowISO()}});
  const miss=no.length?` ${no.map(clFirst).slice(0,3).join(", ")}${no.length>3?" and others":""} still ${no.length===1?"needs":"need"} something first.`:"";
  toast((n?`${n} ${n===1?"client":"clients"}: ${queuedMsg().replace(/^./,x=>x.toLowerCase())}.`:had?"Already waiting for the next check.":"Nobody is ready yet.")+miss)}
onAct("cl-all",async b=>{b.disabled=true;try{await clRunAll()}finally{b.disabled=false}});

/* ----- who is open: the button with the name, and the bar ----- */
onAct("who",()=>{if(!clients.length){custGo("profile");return}const all=clSorted().filter(x=>x.s.k!=="ended"),row=(id,l,sub,color)=>`<button type="button" class="irow whorow" data-act="cl-open" data-arg="${esc(id)}" aria-current="${id===clientId}">${avatar(l,true)}<span class="lab">${esc(l)}<small${color?` data-c="${color}"`:""}>${esc(sub)}</small></span>${id===clientId?ico("i-check"):""}</button>`;
  openSheet({title:"Who are you working for?",body:`<div class="grp"><div class="grp-b">${row("",ownerName(),"You")}${all.slice(0,12).map(({c,s})=>row(c.id,clName(c),s.l,s.color)).join("")}</div></div><div class="grp"><div class="grp-b">${Kit.nav({l:"All clients",ico:"i-case",tile:"--purple",act:"cl-list"})}${Kit.nav({l:clientId?"Profile of "+clFirst(clientNow()):"Your profile",ico:"i-user",tile:"--gray",act:"who-me"})}</div></div>`})});
onAct("cl-list",()=>{closeSheet();show("clients")});onAct("who-me",()=>{closeSheet();custGo("profile")});
/* the owner's name, also while a client is open */
const ownerName=()=>String(clientId?(cfgOver(cfgRepo("profile")||{},cfgBase.profile).name||"You"):pfName());
function renderFor(){const b=$("forBar");if(!b)return;const c=clientNow();b.hidden=!c;if(c)$("forName").textContent=clName(c)}
onClient(()=>{Object.values(clNums).forEach(n=>{n.at=0});renderMe();renderFor();renderClients();renderClCard()});
document.addEventListener("aj:clients",()=>{Object.entries(clNums).forEach(([id,n])=>{const c=clGet(id),k=c?JSON.stringify([c.run,c.stats,c.updated]):"";if(n.k!==undefined&&n.k!==k)n.at=0;n.k=k});renderMe();renderFor();clSoon()});
document.addEventListener("aj:cloud",()=>{if(viewOn("clients"))clSoon()});document.addEventListener("aj:nodb",()=>renderClients());
onView("clients",renderClients);onView("dash",renderClCard);

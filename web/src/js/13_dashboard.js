/* ---------- Dashboard ----------
   Markup: 10_dash.html (title, number boxes), 10b_today.html (Today card, drawn by 70_schedule.js), 10c_dash.html (the other cards).
   renderDash() draws numbers, reminders, latest, inbox and response progress; 90_boot.js calls it after every change of the data.
   Order and hidden cards and boxes come from Customize > Screens.
   AJU = small parts that Dashboard, Calendar, Analytics, search and notifications share. Any screen may use them:
     AJU.row({at,pic,t,s,end,late,say})   one row that opens something, inside <ul class="xlist"><li>...</li></ul>
     AJU.tile("interview")                the coloured icon for each kind of thing with a date (kinds: AJD.DAYK)
     AJU.appsOf({status:"interview"})     the applications that goApps() with the same filter shows, so a number always equals what a tap opens
     AJU.sheet(title,list,{note,end,f})   a sheet with the applications behind a number
     AJU.state() AJU.stateText()          "loading", "slow", "none" (no database here) or "ok", and what to tell the person ---------- */
const weekStart=d=>AJD.weekOf(d);
const AJU=(()=>{
/* the first snapshot of the database replaces this array: until then the page is still loading */
const rows0=rows;let late=false;const again=()=>{renderDash();["ana","cal"].forEach(redrawView)};
const state=()=>window.ajDbState==="none"?"none":rows!==rows0?"ok":late?"slow":"loading";
const stateText=()=>({loading:"Loading your applications…",slow:"This takes longer than usual. Check your connection, then load the page again.",none:"Open ApplyJet on claude.ai, signed in, to see your applications."})[state()]||"";
setTimeout(()=>{late=true;if(state()==="slow")again()},12000);document.addEventListener("aj:nodb",again);

const KIND={interview:["i-cal",()=>colorOf("interview")],offer:["i-star",()=>colorOf("offer")],follow:["i-clock",()=>"orange"],good:["i-check",()=>"green"],bad:["i-x",()=>"red"],mail:["i-mail",()=>"blue"],applied:["i-send",()=>colorOf("applied")]};
const kindColor=k=>KIND[k][1]();
const tile=k=>`<span class="xt" data-c="${esc(kindColor(k))}">${ico(KIND[k][0])}</span>`;
/* at = the attributes that say what a tap does; pic = HTML of the picture; t, s = the two lines; end = HTML on the right; say = what a screen reader hears */
const row=o=>`<button type="button" class="xrow${o.cls?" "+o.cls:""}" ${o.at}${o.say?` aria-label="${esc(o.say)}"`:""}>${o.pic||""}<span class="g"><span class="t">${esc(o.t)}</span>${o.s?`<span class="s">${esc(o.s)}</span>`:""}</span>${o.end?`<span class="end${o.late?" late":""}">${o.end}</span>`:""}</button>`;
const openAt=r=>`data-open="${esc(r.id)}"`;
const co=r=>String(r.company||"").trim()||"No company";
const count=(n,one,many)=>`${n} ${n===1?one:many||one+"s"}`;
const none=text=>`<li class="empty">${esc(text)}</li>`;
/* the day of an item of AJD.todo() or AJD.days(), with the hour under it: the text beside it keeps its room */
const whenOf=(x,day)=>x.timed?`<span>${esc(day)}</span><span>${esc(AJD.clock(x.at))}</span>`:esc(day);
/* a core stage takes the extra stages on top of it along (Customize > Stages), the same as goApps() does */
function appsOf(f){const p={...FBLANK,...f},core=!!p.status&&COLS.some(c=>c.base&&c.base===p.status);return rows.filter(r=>core?r.status===p.status&&matchF(r,{...p,status:""}):matchF(r,p))}

/* AJU.sheet("Interviews",list,{note:"This month",end:r=>"3 days",f:{status:"interview"}}): end = text on the right (default: the day it was sent),
   f = the same thing as a filter; when it finds exactly this list, a button opens it in Applications */
let sheetF=null;
function sheet(title,list,o){o=o||{};more.reset("appsheet");sheetF=null;if(o.f&&list.length){const l=appsOf(o.f);if(l.length===list.length&&l.every(r=>list.includes(r)))sheetF=o.f}
  const line=r=>{const k=stageKey(r),end=o.end?o.end(r):AJD.relDay(AJD.dubDay(r.date));return`<li>${row({at:`data-act="appsheet-open" data-arg="${esc(r.id)}"`,pic:avatar(r.company,1),t:co(r),s:r.role,end:`${pill(k)}${end?`<time>${esc(end)}</time>`:""}`,say:`${co(r)}, ${r.role||"no role"}, ${LABEL[k]||k}${end?", "+end:""}`})}</li>`};
  const body=()=>(o.note?`<div class="sub">${esc(o.note)}</div>`:"")+(list.length?`<ul class="xlist">${more.take("appsheet",list,12,()=>redraw($("ajSheetB"),body())).map(line).join("")}${more.li("appsheet")}</ul>`:`<p class="empty">No applications here.</p>`);
  openSheet({title:`${title} (${list.length})`,body:body(),foot:sheetF?`<button class="btn ghost" type="button" data-act="appsheet-all">Open in ${esc(screenName("board"))}</button>`:""})}
onAct("appsheet-open",b=>{const id=b.dataset.arg;closeSheet();openDrawer(id)});
onAct("appsheet-all",()=>{const f=sheetF;closeSheet();if(f)goApps(f,"list")});
return{state,stateText,kindColor,tile,row,openAt,co,count,none,whenOf,appsOf,sheet}})();

const DASH=(()=>{
const{state,stateText,tile,row,openAt,co,count,none,whenOf,appsOf,sheet}=AJU;

/* ---------- which cards, in which order ----------
   The cards stand in the page in the chosen order, so a phone, Tab and a screen reader follow it. On a computer low cards (one line high)
   are paired with each other, high ones too, and a card that is left alone gets the whole line: the grid is always full, whatever is
   hidden or moved. */
const LOW=["timer"],BIG=["today"];
/* pre = how it would look: {cards:[ids]} or {kpis:[ids]}, while something is dragged (84_arrange.js) */
function layout(pre){const grid=$("dashCards"),all=[...grid.querySelectorAll("[data-card-id]")];const show=(pre&&pre.cards||dashCards().map(c=>c.id)).map(id=>all.find(e=>e.dataset.cardId===id)).filter(e=>e&&!e.classList.contains("none"));/* "none": the card has nothing to show now (47_clients.js) */
  all.forEach(e=>{e.hidden=!show.includes(e)});if(show.some((e,i)=>grid.children[i]!==e))show.concat(all.filter(e=>e.hidden)).forEach(e=>grid.append(e));
  const lines=[],wait={};show.forEach(e=>{const k=LOW.includes(e.dataset.cardId)?"low":"high";if(wait[k]){wait[k].push(e);wait[k]=null}else lines.push(wait[k]=[e])});
  lines.forEach((l,i)=>{const big=l.findIndex(e=>BIG.includes(e.dataset.cardId));l.forEach((e,j)=>{e.style.setProperty("--at",i*2+j);e.style.setProperty("--span",l.length<2?12:big<0?6:j===big?8:4);e.style.setProperty("--span-m",l.length<2?12:6)})});
  const ks=pre&&pre.kpis?pre.kpis.map(id=>KPIS.find(k=>k.id===id)):dashKpis(),box=$("kpis"),ke=ks.map(k=>box.querySelector(`[data-kpi-id="${k.id}"]`));if(ke.some((e,i)=>box.children[i]!==e))ke.concat([...box.children].filter(e=>!ke.includes(e))).forEach(e=>box.append(e));
  box.querySelectorAll("[data-kpi-id]").forEach(e=>{const k=ks.find(x=>x.id===e.dataset.kpiId);e.hidden=!k;if(k)e.querySelector(".kl").textContent=k.l;
    /* two boxes in a line on a phone: the last one of an odd number gets the whole line */
    e.classList.toggle("wide",ks.length%2>0&&k===ks[ks.length-1])});box.hidden=!ks.length;box.style.setProperty("--n",ks.length||1);
  grid.hidden=!show.length;$("dashNone").hidden=!!show.length;$("dashNone").firstElementChild.textContent=ks.length?"Every card is hidden.":"Everything on this screen is hidden."}
onCfg(["layout"],layout);layout();

/* data-arg of a number box or a part of the progress bar: a stage, "_sent" or "awaiting" */
onAct("kpi",b=>goApps(b.dataset.arg==="awaiting"?{flag:"awaiting"}:{status:b.dataset.arg},"list"));

function draw(){const ok=state()==="ok",t=AJD.today();
  $("dashAdd").disabled=!canEdit;$("dashAdd").title=canEdit?"":"View only";
  /* number boxes. The small line says something that is not on the Today card or in the reminders */
  const put=(id,n,sub)=>{if(ok)countTo($(id),n);else{$(id).textContent="–";$(id).dataset.v=0}$(id+"-d").textContent=ok?sub:""};
  const sent=appsOf({status:"_sent"}),month=t.slice(0,7),inMonth=sent.filter(r=>AJD.dubDay(r.date).slice(0,7)===month).length;
  put("k-sent",sent.length,`${inMonth} in ${new Date(t+"T12:00:00Z").toLocaleDateString("en-IE",{month:"long"})}`);
  const iv=appsOf({status:"interview"}),ever=rows.filter(r=>["interview","offer"].includes(r.status)||AJD.reachedTo(r,"interview")).length;
  put("k-int",iv.length,ever>iv.length?`${ever} in total`:"");
  const offers=appsOf({status:"offer"});put("k-off",offers.length,offers.map(co).join(", ")||"None yet");
  const wait=appsOf({flag:"awaiting"}),first=wait.map(r=>AJD.dubDay(r.date)).filter(Boolean).sort()[0];
  put("k-wait",wait.length,first?`up to ${count(Math.max(0,AJD.dDiff(first,t)),"day")}`:"");
  ["interview","offer"].forEach(k=>{document.querySelector(`#kpis [data-kpi-id="${k}"] .ki`).dataset.c=colorOf(k)});
  reminders();latest();inbox();progress(sent,wait)}

/* reminders: the next things to do, 3 rows, then more */
function reminders(){const st=state(),l=st==="ok"?AJD.todo():[];
  redraw($("rem"),l.length?more.take("rem",l,3,reminders).map(x=>`<li>${row({at:openAt(x.r),pic:tile(x.kind),t:co(x.r),s:x.text,end:x.timed?whenOf(x,AJD.relDay(x.day)):esc(x.when),late:x.late,say:`${x.text}: ${co(x.r)}, ${x.when}`})}</li>`).join("")+more.li("rem")
    :none(st==="ok"?`Nothing to do right now. A follow-up shows here ${count(followDays(),"day")} after you apply.`:st==="loading"?"Loading…":"Interviews and follow-ups show here."))}

/* latest: the newest ones that were sent. The stage only shows when it is more than applied */
function latest(){const box=$("latest");if(state()!=="ok"){redraw(box,none(stateText()));return}
  if(!rows.length){redraw(box,`<li class="empty">No applications yet.${canEdit?` Add one with the button at the top, or bring in a list you already have.<br><button class="btn ghost sm" type="button" data-act="open-import">Bring in a file</button>`:""}</li>`);return}
  const l=rows.filter(AJD.sentDay).sort((a,b)=>AJD.sentDay(b).localeCompare(AJD.sentDay(a))||String(b.created||"").localeCompare(String(a.created||"")));
  redraw(box,l.length?more.take("latest",l,5,latest).map(r=>{const day=AJD.relDay(AJD.sentDay(r)),k=stageKey(r);
    return`<li>${row({at:openAt(r),pic:avatar(r.company,1),t:co(r),s:r.role,end:`${k==="applied"?"":pill(k)}<time>${esc(day)}</time>`,say:`${co(r)}, ${r.role||"no role"}, ${LABEL[k]||k}, sent ${day}`})}</li>`}).join("")+more.li("latest"):none("Nothing sent yet. Jobs you applied for show here."))}

/* inbox: what employers wrote, newest first */
const mailKind=r=>r.email_tone==="positive"?"good":r.email_tone==="negative"?"bad":"mail",MAIL={good:"Positive reply",bad:"Rejection",mail:"Email"};
function inbox(){const box=$("inbox"),cnt=$("inboxCount");if(state()!=="ok"){cnt.textContent="";redraw(box,none(stateText()));return}
  const day=r=>AJD.dubDay(r.email_date),l=rows.filter(r=>r.email_summary||day(r)).sort((a,b)=>day(b).localeCompare(day(a))),good=l.filter(r=>r.email_tone==="positive").length;
  cnt.textContent=l.length?`${count(l.length,"email")}, ${good} positive`:"";
  redraw(box,l.length?more.take("inbox",l,5,inbox).map(r=>{const k=mailKind(r),d=AJD.relDay(day(r));
    return`<li>${row({at:openAt(r),pic:tile(k),t:co(r),s:r.email_summary||MAIL[k],end:d?`<time>${esc(d)}</time>`:"",say:`${MAIL[k]} from ${co(r)}${d?", "+d:""}. ${r.email_summary||""}`})}</li>`}).join("")+more.li("inbox"):none("Replies from employers show here after each Gmail check."))}

/* response progress: where the sent applications are now, as a ring. A tap on a part, in the ring or beside it, shows exactly those applications */
function progress(sent,wait){const box=$("gauge"),sum=$("gaugeSum");
  if(state()!=="ok"||!sent.length){sum.textContent="";redraw(box,`<p class="empty">${esc(stateText()||"Shows how many of your applications got an answer.")}</p>`);return}
  const open=sent.filter(r=>r.status==="applied"&&!wait.includes(r)),n=k=>sent.filter(r=>r.status===k).length;
  /* "Replied" = there is an answer, but the application was not moved on yet */
  const parts=[["offer",LABEL.offer,colorOf("offer"),n("offer")],["interview",LABEL.interview,colorOf("interview"),n("interview")],["_replied","Replied","teal",open.length],["rejected",LABEL.rejected,colorOf("rejected"),n("rejected")],["awaiting","Waiting","gray",wait.length]].filter(p=>p[3]);
  const share=x=>{const p=x/sent.length*100;return p&&p<1?"<1%":Math.round(p)+"%"},back=sent.length-wait.length;sum.textContent=`${sent.length} sent`;
  const go=p=>`data-act="${p[0]==="_replied"?"dash-replied":"kpi"}" data-arg="${p[0]}"`;
  /* also the smallest part stays wide enough to see and tap, and a small gap stands between two parts */
  const size=parts.map(p=>Math.max(2.5,p[3]/sent.length*100)),all=size.reduce((a,b)=>a+b,0),gap=parts.length>1?1.4:0;let at=0;
  const ring=parts.map((p,i)=>{const w=size[i]/all*100,from=at+gap/2;at+=w;return`<circle class="arc" ${go(p)} data-c="${esc(p[2])}" cx="60" cy="60" r="52" pathLength="100" stroke-dasharray="${(w-gap).toFixed(2)} 100" stroke-dashoffset="${(-from).toFixed(2)}"/>`}).join("");
  redraw(box,`<div class="pring"><div class="td-ring"><svg viewBox="0 0 120 120" aria-hidden="true">${ring}</svg><div class="c"><b>${share(back)}</b><span>answered</span></div></div><div class="plegend">${parts.map(p=>`<button type="button" ${go(p)} aria-label="${esc(p[1])}: ${p[3]} of ${sent.length}. Show them"><i data-c="${esc(p[2])}"></i><span>${esc(p[1])}</span><b class="num">${share(p[3])}</b></button>`).join("")}</div></div>`)}
onAct("dash-replied",()=>sheet("Replied",rows.filter(r=>r.status==="applied"&&AJD.replied(r)),{note:`They answered, and the application is still in ${LABEL.applied}. Open one to move it on.`,end:r=>AJD.relDay(AJD.dubDay(r.email_date))}));

/* ---------- focus session: a small timer for applying. It counts per day and stays on this device ---------- */
let tm=store.get("jh-timer",null);if(!tm||tm.day!==T)tm={day:T,acc:0,start:null};
const ms=()=>Math.max(0,(+tm.acc||0)+(tm.start?Date.now()-tm.start:0));
const inWords=x=>{const m=Math.round(x/60000);return m<60?`${m} min`:`${Math.floor(m/60)} h${m%60?` ${m%60} min`:""}`};
function clock(){const s=Math.floor(ms()/1000),on=!!tm.start,b=$("tPlay"),none=!s&&!on;$("clock").textContent=`${pad(Math.floor(s/3600))}:${pad(Math.floor(s/60)%60)}:${pad(s%60)}`;
  /* at zero one line says what it is for; after that the time takes its place */
  $("clock").hidden=none;$("clockSub").hidden=!none;$("tStop").disabled=none;
  if(b.dataset.on!==String(on)){b.dataset.on=on;b.innerHTML=ico(on?"i-pause":"i-play");b.setAttribute("aria-label",on?"Pause":"Start")}}
/* the seconds count from the moment of the tap; nothing runs while the timer stands still */
let beat=0;const run=()=>{clearInterval(beat);beat=tm.start?setInterval(clock,1000):0;clock()};
const keep=()=>{store.set("jh-timer",tm);run()};
$("tPlay").addEventListener("click",()=>{if(tm.start){tm.acc=ms();tm.start=null}else tm.start=Date.now();keep()});
$("tStop").addEventListener("click",()=>{const old={...tm},x=ms();tm={day:T,acc:0,start:null};keep();toast(x<60000?"Timer back to zero":`You worked ${inWords(x)}. Timer back to zero`,()=>{tm=old;keep()})});
run();
return{draw,clock,layout}})();
function renderDash(){DASH.draw()}
function tick(){DASH.clock()}

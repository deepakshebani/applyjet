/* ---------- Applications: the tabs Companies, Tasks and Timeline ----------
   Each one is AP.tabs.<tab>(list,count): it draws the tab and returns the sentences for the title line. list = the applications that pass the
   filter (Companies uses it; Tasks and Timeline always look at all of them). The dates come from AJD (75_data.js).
   Tasks      = follow-ups, coming interviews and the last day to answer an offer. The red number on Applications counts what is overdue or due today.
   Timeline   = AJD.timeline(r) of every application in one list. It is worked out once and again only after the data changed.
   Open them with goApps({},"tasks"), show("board","timeline") or data-v="board" data-tab-to="timeline". */
(()=>{
const{draw,take,company,openAttr,day,date,hour,when}=AP;
const byId=id=>AJD.R().find(r=>r.id===id);
const openSet=new Set();
/* a part that opens in place: the button, and whether it is open */
const isOpen=k=>openSet.has(k);
onAct("ap-fold",b=>{const k=b.dataset.arg;isOpen(k)?openSet.delete(k):openSet.add(k);renderBoard()});

/* ---------- companies ---------- */
AP.tabs.companies=(list,count)=>{let cs=AJD.companies(list);const by=ui.f.sort;
  if(by.startsWith("company"))cs.sort((a,b)=>a.name.localeCompare(b.name,"en",{sensitivity:"base"})*(by==="company"?1:-1));else if(by==="fit")cs.sort((a,b)=>b.best-a.best);
  draw($("apCos"),cs.length?`<div class="ap-cos">${take("ap-co",cs,15).map(coCard).join("")}</div>${more.foot("ap-co")}`:AP.none("companies"));
  return[`${cs.length} compan${cs.length===1?"y":"ies"}, ${count}`]};
function coCard(c){const k="co:"+c.name.toLowerCase(),on=isOpen(k),n=c.apps.length;
  return`<section class="card ap-co"><button type="button" class="ap-coh" data-act="ap-fold" data-arg="${esc(k)}" aria-expanded="${on}">${avatar(c.name)}<span><span class="g"><b class="t">${esc(c.name)}</b><span class="s">${n} role${n===1?"":"s"}${c.last?" · last change "+esc(day(c.last,true)):""}</span></span><span class="ap-tags">${c.stages.map(x=>`<span class="ap-tag" data-c="${x.c.cn}">${esc(x.c.l)}${x.n>1?" "+x.n:""}</span>`).join("")}</span></span>${ico("i-chev","chev")}</button>${on?coBody(c,k):""}</section>`}
function coBody(c,k){const people=c.contacts.map(p=>`<button type="button" class="linkbtn" data-act="ap-person" data-arg="${esc(p.id)}">${esc(p.name||"No name")}</button>`).join("");
  return`<div class="ap-cob"><ul class="ap-in">${take(k,c.apps,6).map(r=>`<li><button type="button" class="ap-line" ${openAttr(r)}><span class="g"><b class="t">${esc(r.role||"No role")}</b><span class="s">${AP.facts(r,true)}</span></span>${pillOf(r)}</button></li>`).join("")}</ul>${more.foot(k)}
    ${people?`<div class="ap-people">${ico("i-user")}<span>${people}</span></div>`:""}<div class="toolbar"><button class="btn ghost sm" type="button" data-act="ap-colist" data-arg="${esc(c.name)}">Show in the list</button>${canEdit?`<button class="btn ghost sm" type="button" data-act="ap-addperson" data-arg="${esc(c.name)}">${ico("i-plus")}Add a person</button>`:""}</div></div>`}
onAct("ap-colist",b=>goApps({company:b.dataset.arg},"list"));
/* people live on the People screen; if its form is not there, open that screen */
const person=p=>typeof openContact==="function"?openContact(p):show("out","contacts");
onAct("ap-person",b=>{const p=AJD.C().find(x=>x.id===b.dataset.arg);if(p)person(p)});
onAct("ap-addperson",b=>{const n=b.dataset.arg,l=AJD.R().filter(r=>company(r).toLowerCase()===n.toLowerCase());person({company:n==="No company"?"":n,app_id:l.length===1?l[0].id:null})});

/* ---------- tasks ---------- */
const KIND={follow:["i-mail","orange"],interview:["i-users","indigo"],offer:["i-star","green"]};
let busy=false;
/* everything with a date that asks for something: {r,kind,day,at} */
function todo(){const t=AJD.today(),now=Date.now(),out=AJD.tasks().map(x=>({r:x.r,kind:"follow",day:x.due,at:x.due}));
  AJD.R().forEach(r=>{if(CLOSED.has(r.status))return;const iv=AJD.dubDay(r.iv_when);if(iv&&(AP.timed(r.iv_when)?new Date(r.iv_when)>now:iv>=t))out.push({r,kind:"interview",day:iv,at:String(r.iv_when)});
    const last=r.status==="offer"?AJD.dubDay(r.offer_deadline):"";if(last&&last>=t)out.push({r,kind:"offer",day:last,at:last})});
  return out.sort((a,b)=>a.day.localeCompare(b.day)||a.at.localeCompare(b.at))}
AP.badge=()=>{const t=AJD.today(),n=todo().filter(x=>x.day<=t).length;setBadge("board",n);const el=$("apTasksN");el.hidden=!n;el.textContent=n>99?"99+":n||"";el.setAttribute("aria-label",n+" due")};
function taskRow(x){const r=x.r,t=AJD.today(),late=x.day<t?AJD.dDiff(x.day,t):0,on=late?`${late} day${late===1?"":"s"} late`:when(x.at);
  const what=x.kind==="interview"?"Interview"+(r.iv_format?" · "+r.iv_format:""):x.kind==="offer"?"Last day to answer the offer":"Follow up";
  return`<li class="ap-task" data-c="${late?"red":KIND[x.kind][1]}"><div class="ap-b" role="button" tabindex="0" ${openAttr(r)}><span class="ap-ic">${ico(KIND[x.kind][0])}</span><div class="g"><div class="t">${esc(company(r))}</div><div class="s ap-what"><span>${esc(what)}</span><b>${esc(on)}</b></div><div class="s">${esc([r.role||"No role",x.kind==="interview"?r.iv_with:r.contact_name].filter(Boolean).join(" · "))}</div></div></div>
    ${canEdit?`<div class="ap-do">${x.kind==="follow"?`<button class="btn ghost sm" type="button" data-act="ap-done" data-arg="${esc(r.id)}" aria-label="Done, followed up with ${esc(company(r))}">${ico("i-check")}Done</button><button class="btn ghost sm" type="button" data-act="ap-later" data-arg="${esc(r.id)}" aria-label="Later: move the follow-up with ${esc(company(r))} to another day">${ico("i-clock")}Later</button>`:""}</div>`:""}</li>`}
AP.tabs.tasks=()=>{const t=AJD.today(),wk=AJD.addD(t,7),all=todo(),done=AJD.R().filter(r=>r.followed_up&&r.followed_up_at&&AJD.dubDay(r.followed_up_at)>=AJD.addD(t,-7)).sort((a,b)=>String(b.followed_up_at).localeCompare(String(a.followed_up_at)));
  const head=(l,n)=>`<span>${l}</span><span class="ap-num num">${n}</span>`;
  const group=(k,l,list,all="")=>list.length?`<section class="ap-group"><div class="ap-hr"><h2 class="ap-h">${head(l,list.length)}</h2>${all}</div><ul class="ap-rows">${take("ap-t-"+k,list,10).map(taskRow).join("")}</ul>${more.foot("ap-t-"+k)}</section>`:"";
  const folded=(k,l,n,rows)=>n?`<section class="ap-group"><h2 class="ap-h"><button type="button" data-act="ap-fold" data-arg="t:${k}" aria-expanded="${isOpen("t:"+k)}">${head(l,n)}${ico("i-chev","chev")}</button></h2>${isOpen("t:"+k)?`<ul class="ap-rows">${rows()}</ul>${more.foot("ap-t-"+k)}`:""}</section>`:"";
  const late=all.filter(x=>x.day<t),now=all.filter(x=>x.day===t),next=all.filter(x=>x.day>t&&x.day<=wk),later=all.filter(x=>x.day>wk);
  draw($("apTasks"),(late.length+now.length+next.length?"":`<div class="card ap-empty"><h3>Nothing to do this week</h3><p>${esc(`A follow-up shows here ${followDays()} day${followDays()===1?"":"s"} after you apply, unless you set another date in the application.`)}</p></div>`)
    +group("over","Overdue",late,canEdit&&late.length>2?`<button type="button" class="ap-all" data-act="ap-alldone"${busy?" disabled":""}>${busy?"Saving...":"Mark all as done"}</button>`:"")+group("today","Today",now)+group("week","Next 7 days",next)+folded("later","Later",later.length,()=>take("ap-t-later",later,10).map(taskRow).join(""))
    +folded("done","Done in the last 7 days",done.length,()=>take("ap-t-done",done,10).map(r=>`<li class="ap-task" data-c="green"><div class="ap-b" role="button" tabindex="0" ${openAttr(r)}><span class="ap-ic">${ico("i-check")}</span><div class="g"><div class="t">${esc(company(r))}</div><div class="s ap-what"><span>Followed up</span><b>${esc(when(r.followed_up_at))}</b></div><div class="s">${esc(r.role||"No role")}</div></div></div></li>`).join("")));
  return["The most urgent first"]};
const donePatch=(r,note)=>({followed_up:true,followed_up_at:nowISO(),activity:withAct(r,{type:"follow_up",note})});
onAct("ap-done",b=>{const r=byId(b.dataset.arg);if(r)AP.save(r.id,donePatch(r,"Followed up"),`Followed up with ${company(r)}`)});
/* old follow-ups you no longer need, in one go */
onAct("ap-alldone",async b=>{if(!tap2(b,"Tap again to confirm"))return;const t=AJD.today(),l=todo().filter(x=>x.kind==="follow"&&x.day<t);busy=true;renderBoard();
  await AP.saveAll(l.map(x=>({id:x.r.id,patch:donePatch(x.r,"Marked as done")})),`${l.length} follow-ups marked as done`);busy=false;renderBoard()});
function moveTo(id,d){const r=byId(id);closeSheet();if(r)AP.save(id,{follow_up:d,followed_up:false,activity:withAct(r,{type:"snooze",note:"Moved to "+AJD.human(d)})},`${company(r)}: follow up ${day(d,true)}`)}
/* Later: a few usual days with their date, or any other day */
onAct("ap-later",b=>{const r=byId(b.dataset.arg);if(!r)return;if(!canEdit){roMsg();return}const t=AJD.today(),due=taskDue(r)||t,ahead=due>t,from=ahead?due:t;
  const line=(n,a,z)=>{const d=AJD.addD(from,n);return`<button type="button" class="irow noic" data-act="ap-later-to" data-arg="${esc(r.id)}|${d}"><span class="lab">${ahead?z:a}</span><span class="val">${esc(date(d))}</span></button>`};
  openSheet({title:"Follow up later",body:`<p class="sub ap-who">${esc(company(r))} · ${esc(r.role||"No role")}</p>${Kit.group("",[line(1,"Tomorrow","1 day later"),line(3,"In 3 days","3 days later"),line(7,"In a week","1 week later"),line(14,"In 2 weeks","2 weeks later")])}
    <form class="ap-day" data-aplater="${esc(r.id)}" novalidate><div class="ap-f"><label class="lbl" for="apDay">Another day</label><input class="inp" type="date" id="apDay" min="${t}"></div><button class="btn" type="submit">Move</button></form>`})});
onAct("ap-later-to",b=>moveTo(...b.dataset.arg.split("|")));
document.addEventListener("submit",e=>{const f=e.target.closest("[data-aplater]");if(!f)return;e.preventDefault();const d=$("apDay").value;if(!d||d<AJD.today()){toast(d?"Pick today or a later day":"Pick a day");$("apDay").focus();return}moveTo(f.dataset.aplater,d)});

/* ---------- timeline ---------- */
let feed=null,feedDay="",kind="",words="",wait=0;onClient(()=>{feed=null;kind=words="";$("apTlQ").value=""});
document.addEventListener("aj:rows",()=>{feed=null});
/* newest first, and what comes next with the nearest first. When only the day is known it counts as the start of that day */
function events(){const t=AJD.today();if(feed&&feedDay===t)return feed;feedDay=t;const past=[],next=[];
  AJD.R().forEach((r,n)=>{const hay=(company(r)+" "+(r.role||"")).toLowerCase();AJD.timeline(r).forEach((x,i)=>(x.next?next:past).push({...x,r,hay,n,i,ms:x.timed?new Date(x.at).getTime():0,text:x.text.replace(/\b\d{4}-\d{2}-\d{2}\b/g,date)}))});
  past.sort((a,b)=>b.day.localeCompare(a.day)||b.ms-a.ms||a.n-b.n||b.i-a.i);next.sort((a,b)=>a.day.localeCompare(b.day)||a.ms-b.ms||a.n-b.n);
  return feed={past,next,kinds:Object.keys(AJD.TLK).filter(k=>past.some(x=>x.kind===k)||next.some(x=>x.kind===k))}}
const eventRow=x=>{const r=x.r,right=!x.next?hour(x.at):/today$/i.test(x.title)?"":x.late?day(x.at):when(x.at);
  return`<li class="ap-ev${x.late?" late":""}" data-c="${esc(x.color)}"><div class="ap-b" role="button" tabindex="0" ${openAttr(r)}><i class="ap-dot"></i><div class="g"><div class="t">${esc(x.title)}<span> · ${esc(company(r))}</span></div><div class="s">${esc([r.role,x.text].filter(Boolean).join(" · "))}</div></div>${right?`<span class="ap-at num">${esc(right)}</span>`:""}</div>${x.url?`<a class="ap-mv" href="${esc(safeUrl(x.url))}" target="_blank" rel="noopener" aria-label="Open the email from ${esc(company(r))}">${ico("i-ext")}</a>`:""}</li>`};
AP.tabs.timeline=()=>{const F=events(),ws=words.toLowerCase().split(/\s+/).filter(Boolean),ok=x=>(!kind||x.kind===kind)&&ws.every(w=>x.hay.includes(w));if(kind&&!F.kinds.includes(kind))kind="";
  draw($("apTlKinds"),[["","All"],...F.kinds.map(k=>[k,AJD.TLK[k]])].map(([k,l])=>`<button type="button" class="chipbtn" data-act="ap-kind" data-arg="${k}" aria-pressed="${kind===k}">${esc(l)}</button>`).join(""));
  /* overdue follow-ups are one line that opens Tasks; look for a company or only at follow-ups to see each of them */
  const sum=!ws.length&&kind!=="follow",late=F.next.filter(x=>x.late&&ok(x)),next=F.next.filter(x=>ok(x)&&!(sum&&x.late)),past=F.past.filter(ok);
  const part=(l,rows)=>`<section class="ap-part"><h2 class="ap-h">${esc(l)}</h2><ul class="ap-evs">${rows}</ul></section>`;
  let html="";const nx=take("ap-next",next,5).map(eventRow).join(""),lt=sum&&late.length?`<li class="ap-ev" data-c="red"><button type="button" class="ap-line" data-act="ap-totasks"><i class="ap-dot"></i><span class="g"><b class="t">${late.length} follow-up${late.length===1?" is":"s are"} overdue</b></span><span class="ap-at">Tasks</span>${ico("i-chev","chev")}</button></li>`:"";
  if(nx||lt)html+=part("Next",lt+nx+more.li("ap-next"));
  const days=new Map();take("ap-tl",past,30).forEach(x=>{if(!days.has(x.day))days.set(x.day,[]);days.get(x.day).push(x)});
  days.forEach((l,d)=>{html+=part(day(d),l.map(eventRow).join(""))});
  draw($("apTlList"),html?html+more.foot("ap-tl"):`<div class="card ap-empty"><p>${ws.length||kind?"Nothing matches.":"Nothing has happened yet."}</p>${ws.length||kind?`<div class="toolbar"><button class="btn ghost" type="button" data-act="ap-tlclear">Show everything</button></div>`:""}</div>`);
  return["Everything by date"]};
const tlReset=()=>{["ap-next","ap-tl"].forEach(more.reset);renderBoard()};
onAct("ap-kind",b=>{kind=kind===b.dataset.arg?"":b.dataset.arg;tlReset()});
onAct("ap-tlclear",()=>{kind="";words="";$("apTlQ").value="";tlReset()});
onAct("ap-totasks",()=>{setTab("board","tasks");scrollTo({top:0})});
$("apTlQ").addEventListener("input",e=>{clearTimeout(wait);wait=setTimeout(()=>{words=e.target.value.trim();tlReset()},160)});
$("apTlQ").addEventListener("keydown",e=>{if(e.key==="Enter")e.target.blur()});

/* hours pass and days change while the page is open */
setInterval(()=>{feed=null;renderBoard()},60000);
})();

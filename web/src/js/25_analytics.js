/* ---------- Analytics ----------
   One period at the top. Every number, bar and row below it follows that period, and a tap on it shows exactly the applications behind it.
   Markup: 13_ana.html. The numbers: AJD.report(), AJD.series() and AJD.split() in 75_data.js; nothing is counted here.
   renderAnalytics() draws the screen; it runs when the screen opens and after every change of the data.
   AJ.reportPeriod() = {per,from,to}: the export sheet opens with the period that is on the screen. ---------- */
const ANA=(()=>{
const{count,sheet,state,stateText}=AJU;
let P=Object.assign({per:"this_month",from:"",to:""},store.get("aj-report",null)),good={...P},rg=null,rep=null,bars=[],wide=0;
const keep=()=>store.set("aj-report",P);

/* ---------- the period ---------- */
/* a date field gives "" or a year like 0002 while someone is still typing */
const whole=d=>/^2\d{3}-\d\d-\d\d$/.test(String(d||""))&&AJD.dubDay(d)===d;
const wrong=()=>P.per!=="custom"?"":!whole(P.from)||!whole(P.to)?"Choose a start and an end date.":P.from>P.to?"The start date is after the end date.":"";
/* "1 to 31 Dec", "28 Nov to 23 Dec", with the year when it is not this one */
function short(a,b){const y=AJD.today().slice(0,4),end=x=>AJD.shortH(x)+(x.slice(0,4)===y?"":" "+x.slice(0,4));return a===b?end(a):a.slice(0,7)===b.slice(0,7)?`${+a.slice(8)} to ${end(b)}`:`${a.slice(0,4)===b.slice(0,4)?AJD.shortH(a):end(a)} to ${end(b)}`}
/* the same length of time before it, to compare with; all time has none */
const BEFORE={today:"yesterday",yesterday:"the day before",this_week:"last week",last_week:"the week before",this_month:"last month",last_month:"the month before"};
function before(){if(P.per==="all")return null;const to=AJD.addD(rg.from,-1);return{from:/month$/.test(P.per)?to.slice(0,8)+"01":AJD.addD(rg.from,AJD.dDiff(rg.to,rg.from)-1),to}}

/* ---------- a tap shows the list ---------- */
/* title, and what stands on the right of each row (default: the day it was sent) */
const mail=r=>AJD.relDay(AJD.dubDay(r.email_date));
const LISTS={applied:["Applications sent"],response:["Answered",mail],interviews:["Interviews",r=>AJD.relDay((AJD.ivOf(r)||{}).day||"")],offers:["Offers",mail],replies:["Emails from employers",mail],rejections:["Rejections",mail],
  avgDays:["Days to a reply",r=>count(AJD.dDiff(AJD.dubDay(r.date),AJD.dubDay(r.email_date)),"day")],added:["Jobs added",r=>AJD.relDay(AJD.dubDay(r.created))],followups:["Followed up",r=>AJD.relDay(AJD.dubDay(r.followed_up_at))],busy:["Busiest day"]};
const inRg=x=>P.per==="all"&&!x?{}:x||{from:rg.from,to:rg.to};
onAct("ana-list",b=>{const k=b.dataset.arg,L=LISTS[k];if(rep&&L)sheet(L[0],rep.lists[k],{note:k==="busy"?AJD.human(rep.busyDay):short(rg.from,rg.to),end:L[1],f:k==="busy"?{status:"_sent",from:rep.busyDay,to:rep.busyDay}:k==="applied"?{status:"_sent",...inRg()}:null})});
onAct("ana-bar",b=>{const x=bars[+b.dataset.arg];if(x)sheet(short(x.from,x.to),x.list,{note:perDay(x),f:{status:"_sent",from:x.from,to:x.to}})});
const SPLIT={src:r=>srcGroup(r.source),type:r=>roleType(r.role),cc:landKey};
const splitL=(k,v)=>k==="cc"?landL(v):v;
onAct("ana-split",b=>{const i=b.dataset.arg.indexOf("|"),k=b.dataset.arg.slice(0,i),v=b.dataset.arg.slice(i+1);if(rep)sheet(splitL(k,v),rep.lists.applied.filter(r=>SPLIT[k](r)===v),{note:"Sent "+short(rg.from,rg.to),f:{status:"_sent",[k]:v,...inRg()}})});

/* ---------- applications sent: one bar for each day, week or month ---------- */
/* what a week was made of: "Mon 3 · Tue 5" */
function perDay(x){if(x.from===x.to||AJD.dDiff(x.from,x.to)>6)return"";const n={};x.list.forEach(r=>{const d=AJD.sentDay(r);n[d]=(n[d]||0)+1});return Object.keys(n).sort().map(d=>`${cap1(AJD.WD[AJD.wdIdx(d)])} ${n[d]}`).join(" · ")}
/* the smallest step whose bars are still easy to hit: 44 px each with a finger, 26 px with a mouse. One week is always shown whole */
function plan(w){const min=innerWidth<=860||matchMedia("(pointer:coarse)").matches?44:26,room=Math.max(7,Math.floor((w+1)/min)),n=AJD.dDiff(rg.from,rg.to)+1,a=AJD.weekOf(rg.from),b=AJD.weekOf(rg.to);
  if(n<=7)return{step:"day",room,view:a===b?{from:a,to:AJD.addD(a,6)}:{from:AJD.addD(rg.to,-6),to:rg.to}};
  if(n<=14&&n<=room)return{step:"day",room,view:rg};const weeks=AJD.dDiff(a,b)/7+1;return{step:weeks<=27&&weeks<=room?"week":"month",room,view:rg}}
/* the top of the scale when there are too many bars to write a number on each */
const nice=n=>[1,2,4,6,8,10,16,20,30,40,50,60,80,100,150,200,300,400,500,1000].find(x=>x>=n)||Math.ceil(n/1000)*1000;
function chart(){const box=$("area"),w=box.clientWidth||300,{step,room,view}=plan(w),t=AJD.today();wide=w;
  bars=AJD.series(view,step);const all=bars.length;if(all>room)bars=bars.slice(-room);
  const goal=step==="day"?rep.target:step==="week"?goalTarget():0,many=bars.length>12,top=many?nice(Math.max(1,goal,...bars.map(b=>b.n))):Math.max(1,goal,...bars.map(b=>b.n)),peak=Math.max(...bars.map(b=>b.n)),each=Math.ceil(46/((w-(many?30:0))/bars.length));
  $("atH").textContent="Sent per "+step;$("atSum").innerHTML=(goal?`<i class="goalkey" aria-hidden="true"></i>Goal ${esc(goal)} a ${step}`:"")+(all>bars.length?`Last ${bars.length} months`:"");
  if(!peak){redraw(box,`<p class="empty">Nothing sent in this period.</p>`);return}
  const label=(b,i)=>step==="month"?(i%each?"":AJD.shortH(b.from).replace(/^\d+\s*/,"").slice(0,3)):step==="week"||many?(i%each?"":AJD.shortH(b.from)):bars.length<=7?cap1(AJD.WD[AJD.wdIdx(b.from)]):!i||b.from.endsWith("-01")?AJD.shortH(b.from):String(+b.from.slice(8));
  const name=b=>step==="month"?new Date(b.from+"T12:00:00Z").toLocaleDateString("en-IE",{timeZone:"UTC",month:"long",year:"numeric"}):step==="day"?AJD.human(b.from).replace(/ \d{4}$/,""):short(b.from,b.to);
  redraw(box,`<div class="bplot${many?" many":""}" style="--n:${bars.length}">${many?[top,top/2].map(v=>`<span class="bgrid" style="--v:${v/top}"><b class="num">${v}</b></span>`).join(""):""}${goal?`<span class="bgoal" style="--v:${goal/top}"></span>`:""}${bars.map((b,i)=>{const out=b.to<rg.from||b.from>rg.to,split=perDay(b);
    return`<button type="button" class="bcol${out?" out":""}${goal&&b.n>=goal?" met":""}${b.from<=t&&t<=b.to?" now":""}" data-act="ana-bar" data-arg="${i}"${b.n?"":" disabled"} aria-label="${esc(`${name(b)}: ${b.n} sent`)}"><span class="bbar">${b.from>t||many&&b.n!==peak?"":`<b class="num">${b.n}</b>`}<i style="--v:${b.n/top}"></i></span><span class="blab">${esc(label(b,i))}</span><span class="btip${i<bars.length/3?" l":i>=bars.length*2/3?" r":""}" aria-hidden="true"><b>${b.n} sent</b>${esc(name(b))}${split?`<small>${esc(split)}</small>`:""}</span></button>`}).join("")}</div>`)}
addEventListener("resize",()=>{if(viewOn("ana")&&rep)requestAnimationFrame(()=>{if($("area").clientWidth!==wide)chart()})});

/* ---------- the rest ---------- */
const big=(k,ic,color,label,n,sub)=>`<button type="button" class="kbox" data-act="ana-list" data-arg="${k}"${rep.lists[k].length?"":" disabled"}><span class="ki" data-c="${esc(color)}">${ico(ic)}</span><b class="kn num">${esc(n)}</b><span class="kl">${esc(label)}</span><span class="kd">${esc(sub)}</span></button>`;
const fact=(label,val,at)=>at?`<li><button type="button" class="factrow" ${at}><span>${esc(label)}</span><b class="num">${esc(val)}</b>${ico("i-chev","chev")}</button></li>`:`<li><div class="factrow"><span>${esc(label)}</span><b class="num">${esc(val)}</b></div></li>`;
/* where the applications went, or for which kind of job: the length is how many, the dark part is how many got an answer */
function split(id,k){const l=AJD.split(rep.lists.applied,SPLIT[k]),max=l.length?l[0].n:1;redraw($(id),l.length?more.take("ana-"+k,l,6,()=>split(id,k)).map(x=>`<li><button type="button" class="splitrow" data-act="ana-split" data-arg="${esc(k+"|"+x.k)}"><span class="t">${esc(splitL(k,x.k))}</span><span class="s num">${x.n} sent, ${x.answered} answered</span><span class="sbar" aria-hidden="true"><i style="width:${x.n/max*100}%"><i style="width:${x.answered/x.n*100}%"></i></i></span></button></li>`).join("")+more.li("ana-"+k):AJU.none("Nothing sent in this period."))}

function draw(){const sel=$("rpPer");if(!sel.options.length)sel.innerHTML=AJD.PERIODS.map(([k,l])=>`<option value="${esc(k)}">${esc(l)}</option>`).join("");
  if(!AJD.PERIODS.some(p=>p[0]===P.per))P.per="this_month";sel.value=P.per;const own=P.per==="custom",bad=wrong(),ok=state()==="ok";
  $("rpCustom").hidden=!own;[["rpFrom",P.from],["rpTo",P.to]].forEach(([id,v])=>{if(document.activeElement!==$(id)&&$(id).value!==(v||""))$(id).value=v||""});
  $("rpErr").hidden=!bad;$("rpErr").textContent=bad;["rpFrom","rpTo"].forEach(id=>$(id).setAttribute("aria-invalid",String(!!bad)));
  /* one line instead of a page of zeros while there is nothing to count */
  const note=ok?rows.length?"":"No applications yet. Your numbers show here after the first one.":stateText();$("rpNote").hidden=!note||!!bad;$("rpNote").textContent=note;$("rpBody").hidden=!!(bad||note);
  if(!bad)good={...P};rg=AJD.range(good.per,good.from,good.to);$("rpRange").textContent=bad||own||!ok?"":P.per==="all"?"since "+short(rg.from,rg.from):short(rg.from,rg.to);
  if(bad||note){rep=null;return}
  rep=AJD.report(rg);const b=before(),old=b&&AJD.report(b),than=k=>old?`${old[k]} ${BEFORE[P.per]||"before that"}`:"";
  redraw($("rpTop"),big("applied","i-send","blue","Applications sent",rep.applied,than("applied"))+big("response","i-mail","teal","Response rate",rep.response,rep.applied?`${rep.responseN} of ${rep.applied} answered`:"")
    +big("interviews","i-users",colorOf("interview"),"Interviews",rep.interviews,than("interviews"))+big("offers","i-star",colorOf("offer"),"Offers",rep.offers,than("offers")));
  chart();
  const go=(k,label,v)=>{const n=rep.lists[k].length;return fact(label,v===undefined?n:v,n?`data-act="ana-list" data-arg="${k}"`:"")};
  redraw($("rpGrid"),go("replies","Emails from employers")+go("rejections","Rejections")+go("avgDays","Days to a reply",rep.avgDays)+go("followups","Followed up")+go("added","Jobs added")+go("busy","Busiest day",rep.busyDay?`${AJD.shortH(rep.busyDay)}, ${rep.busyN} sent`:"–")
    +fact(`Days with ${rep.target} or more sent`,rep.hitTot?`${rep.hitN} of ${rep.hitTot}`:"–")+fact("People added or updated",rep.contacts,rep.contacts?'data-v="people"':""));
  split("srcDonut","src");split("byType","type");
  /* with one country it would only say again what all applications together say */
  const lands=new Set(rep.lists.applied.map(landKey));lands.delete("-");$("anaLand").hidden=lands.size<2;if(lands.size>1)split("byLand","cc")}

$("rpPer").addEventListener("change",e=>{P.per=e.target.value;if(P.per==="custom"&&!P.from&&!P.to){P.from=AJD.range("this_month").from;P.to=AJD.today()}keep();draw()});
[["rpFrom","from"],["rpTo","to"]].forEach(([id,k])=>$(id).addEventListener("change",e=>{P[k]=e.target.value;keep();draw()}));
/* the goals come from the schedule */
document.addEventListener("aj:sched",()=>redrawView("ana"));
return{draw,period:()=>({...good})}})();
function renderAnalytics(){if(viewOn("ana"))ANA.draw()}
window.AJ=Object.assign(window.AJ||{},{renderReport:renderAnalytics,reportPeriod:ANA.period});

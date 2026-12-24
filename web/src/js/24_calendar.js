/* ---------- calendar ----------
   A month of days (every day is a button), the list of the chosen day, and what comes after today. What has a date comes from AJD.days().
   renderCal() draws it; it runs when the screen opens and after every change of the data. It starts at today each time the page loads.
   Keys on a day: arrows, Home and End (week), Page Up and Page Down (month). ---------- */
const CAL=(()=>{
const{row,tile,kindColor,co,openAt,count,none,whenOf}=AJU;
const WORDS={interview:["interview"],offer:["offer deadline"],follow:["follow-up"],good:["good reply","good replies"],bad:["rejection"],mail:["email"],applied:["applied","applied"]};
/* the same in the few pixels of a day */
const TINY={...WORDS,offer:["offer"],good:["reply","replies"]};
const LEGEND={interview:"Interview",offer:"Offer",follow:"Follow-up",good:"Good reply",bad:"Rejection",mail:"Email",applied:"Applied"};
let month="",sel="";onClient(()=>{month=sel=""});
const first=d=>d.slice(0,8)+"01",long=(d,o)=>new Date(d+"T12:00:00Z").toLocaleDateString("en-IE",{timeZone:"UTC",...o});
const byKind=l=>AJD.DAYK.map(k=>({k,l:l.filter(x=>x.kind===k)})).filter(x=>x.l.length);

function day(d,list){const out=first(d)!==month,now=d===AJD.today(),on=d===sel,kinds=byKind(list);
  const words=kinds.map(x=>count(x.l.length,...WORDS[x.k])).join(", ");
  /* a computer has room for up to 3 short labels, a phone for up to 3 dots */
  const lab=kinds.slice(0,kinds.length>3?2:3).map(x=>`<i class="cev" data-c="${esc(kindColor(x.k))}">${esc(x.l.length===1?co(x.l[0].r):count(x.l.length,...TINY[x.k]))}</i>`).join("")+(kinds.length>3?`<i class="cev more">${kinds.length-2} more</i>`:"");
  return`<button type="button" class="cday${out?" out":""}${now?" now":""}${on?" sel":""}" data-act="cal-day" data-arg="${d}" aria-pressed="${on}" tabindex="${on?0:-1}" aria-label="${esc(long(d,{weekday:"long",day:"numeric",month:"long"})+(now?", today":"")+(words?". "+words:""))}"><span class="n num">${+d.slice(8)}</span><span class="cevs">${lab}</span><span class="cdots">${kinds.slice(0,3).map(x=>`<i data-c="${esc(kindColor(x.k))}"></i>`).join("")}</span></button>`}

function draw(){const t=AJD.today();if(!sel){sel=t;month=first(t)}const ok=AJU.state()==="ok",all=ok?AJD.days():new Map(),from=AJD.weekOf(month),to=AJD.addD(AJD.weekOf(AJD.monthEnd(month)),6);
  $("calTitle").innerHTML=`${esc(long(month,{month:"long"}))} <span${month.slice(0,4)===t.slice(0,4)?' class="now"':""}>${month.slice(0,4)}</span>`;$("calToday").hidden=sel===t&&month===first(t);
  let h="";const kinds=new Set();for(let d=from;d<=to;d=AJD.addD(d,1)){const l=all.get(d)||[];l.forEach(x=>kinds.add(x.kind));h+=day(d,l)}
  redraw($("calgrid"),h);$("calLegend").innerHTML=AJD.DAYK.filter(k=>kinds.has(k)).map(k=>`<span><i data-c="${esc(kindColor(k))}"></i>${LEGEND[k]}</span>`).join("");
  /* the chosen day */
  $("agTitle").textContent=sel===t?"Today":long(sel,{weekday:"long",day:"numeric",month:"long"});
  const list=()=>{const l=all.get(sel)||[];redraw($("agenda"),l.length?more.take("agenda",l,8,list).map(line).join("")+more.li("agenda"):none(ok?"Nothing on this day.":AJU.stateText()))};list();
  /* what comes after today */
  const next=[...all.keys()].filter(d=>d>t).sort().flatMap(d=>all.get(d).filter(x=>["interview","offer","follow"].includes(x.kind)));$("calSoon").hidden=!next.length;
  const soon=()=>redraw($("soonList"),more.take("soon",next,3,soon).map(x=>line(x,true)).join("")+more.li("soon"));soon()}
const line=(x,dated)=>{const at=x.timed?AJD.clock(x.at):"",day=dated===true?AJD.relDay(x.day):"",end=[day,at].filter(Boolean).join(" ")||(x.late?"Late":""),s=["applied","follow"].includes(x.kind)&&x.r.role?`${x.text} · ${x.r.role}`:x.text;return`<li>${row({at:openAt(x.r),pic:tile(x.kind),t:co(x.r),s,end:day?whenOf(x,day):esc(end),late:x.late,say:`${s}: ${co(x.r)}${end?", "+end:""}`})}</li>`};

/* choose a day; a day of another month opens that month */
function go(d,focus){if(d!==sel)more.reset("agenda");sel=d;month=first(d);draw();if(focus){const b=$("calgrid").querySelector(".sel");if(b)b.focus({preventScroll:true})}}
/* another month: today when it is in it, else its first day */
const turn=n=>{const m=n<0?first(AJD.addD(month,-1)):AJD.addD(AJD.monthEnd(month),1),t=AJD.today();go(first(t)===m?t:m)};
onAct("cal-day",b=>go(b.dataset.arg));
$("calPrev").addEventListener("click",()=>turn(-1));$("calNext").addEventListener("click",()=>turn(1));$("calToday").addEventListener("click",()=>{go(AJD.today());$("calPrev").focus({preventScroll:true})});
$("calgrid").addEventListener("keydown",e=>{const d=e.target.dataset&&e.target.dataset.arg;if(!d||e.ctrlKey||e.metaKey||e.altKey)return;const w=AJD.wdIdx(d),by={ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7,Home:-w,End:6-w}[e.key];
  if(by!==undefined){e.preventDefault();go(AJD.addD(d,by),true)}else if(e.key==="PageUp"||e.key==="PageDown"){e.preventDefault();turn(e.key==="PageUp"?-1:1);const b=$("calgrid").querySelector(".sel");if(b)b.focus({preventScroll:true})}});
return{draw}})();
function renderCal(){CAL.draw()}

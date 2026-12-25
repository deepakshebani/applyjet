/* ---------- Schedule, tab Plan (doc settings/schedule), and the Today card on the Dashboard ----------
   The plan saves by itself a moment after each change; a refused or lost write puts the old value back and says so.
   Other files use:
     ajSched()          the saved plan; before the first save, the plan the runner uses without one
     ajSchedWeekly()    the weekly goal, null when it is not set
     ajSchedPause(day)  pause up to and including that day ("2026-12-28"), null = no date. Used by the Pause button on the tab Runs
   Event "aj:sched" fires when the saved plan changed. Every save also tells the runner the UTC hour of the daily run (dubHourUTC in
   14_cloud.js). Actions start with "sch-". */
(()=>{
const WD=["mon","tue","wed","thu","fri","sat","sun"],WDN=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"];
const FAMS=["Customer Service","Data Analyst","Nurse","Office Manager","Sales Representative","Software Engineer"];   // offered to everybody; own types come behind them
const WAYS=[["any","Any"],["onsite","On-site or hybrid"],["remote","Remote only"]],VISA=[["all","Show all"],["may_work","Only with a right to work"],["sponsor","Only with a sponsor"]],PERIODS=[["year","A year"],["month","A month"],["week","A week"],["day","A day"],["hour","An hour"]];
const OWN=12,SLOTS=6,LIM={daily_target:[1,30],weekly_target:[0,150],max_per_run:[1,10],min_fit:[0,100]};
/* without a saved plan the runner follows "schedule" in profile/candidate.json: show the same, so the first change saves what is really used.
   That one is the owner's: a client starts with the plain values, and no place means the whole home country */
const PLAIN={enabled:true,timezone:myTZ(),days:WD.slice(),slots:[{start:"08:00",end:"22:00"}],daily_target:5,weekly_target:null,max_per_run:3,mode:"prepare",job_families:[],min_fit:0,pause_until:null,places:[],way:"any",remote_from:[],visa:"all",languages:[],min_pay:null};
const OWNER={...PLAIN,...(AJDEF.schedule||{})},first=()=>clientId?PLAIN:OWNER;
/* what the owner's profile says about languages and pay. The page does not have this for a client */
const usual=()=>!clientId&&AJDEF.usual||{};
const g=id=>document.getElementById(id);
const clone=o=>JSON.parse(JSON.stringify(o));
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const tidy=(x,n)=>String(x??"").replace(/[\u0000-\u001f<>]/g,"").replace(/\s+/g," ").trim().slice(0,n||40);
const uniq=a=>{const s=new Set();return a.filter(x=>{const k=x.toLowerCase();if(!x||s.has(k))return false;s.add(k);return true})};
const mins=s=>/^([01]\d|2[0-3]):[0-5]\d$/.test(s||"")?+s.slice(0,2)*60+ +s.slice(3):null;
const hhmm=m=>String(Math.floor(m/60)).padStart(2,"0")+":"+String(m%60).padStart(2,"0");
const named=(list,x)=>list.find(l=>l.toLowerCase()===x.toLowerCase());
const fam=x=>{const t=tidy(x).replace(/\s*\/\s*/g,"/");return named(FAMS,t)||t};

/* ---------- the plan ---------- */
/* any saved plan (also an old one, or one written by the tools) as this screen uses it. Missing parts are filled in like the tools do.
   Like for the tools, no day in a plan that is on means every day, and an empty weekly goal or pause means none.
   The places: World.settle reads the saved document by itself, before it is laid over the start values. The old fields locations, remote_ok
   and old_was are always made from places and way, so every save writes them together. locations_custom stays in the document as it is */
function norm(d){const FIRST=first(),m={...FIRST},home=World.home();d=World.settle(d,home);for(const k in d||{})if(d[k]!==undefined&&(d[k]!==null&&d[k]!==""||["weekly_target","pause_until","min_pay"].includes(k)))m[k]=d[k];
  const num=k=>{const v=+m[k];return Number.isFinite(v)?clamp(Math.round(v),...LIM[k]):FIRST[k]},arr=k=>Array.isArray(m[k])?m[k]:FIRST[k];
  const slots=arr("slots").map(s=>({start:String(s&&s.start||""),end:s&&s.end==="24:00"?"23:59":String(s&&s.end||"")})).filter(s=>mins(s.start)!=null&&mins(s.end)!=null).slice(0,SLOTS);
  const days=WD.filter(k=>arr("days").some(x=>String(x).toLowerCase().slice(0,3)===k)),labels=k=>uniq(arr(k).map(x=>tidy(x,120))).slice(0,OWN),pick=(k,l)=>l.some(x=>x[0]===m[k])?m[k]:l[0][0];
  const where={places:labels("places"),way:pick("way",WAYS)};
  return{enabled:m.enabled===true,timezone:okTZ(m.timezone)||FIRST.timezone,days:days.length||m.enabled!==true?days:WD.slice(),slots:slots.length?slots:clone(FIRST.slots),
    daily_target:num("daily_target"),weekly_target:num("weekly_target")||null,max_per_run:num("max_per_run"),mode:m.mode==="auto_submit"?"auto_submit":"prepare",
    job_families:uniq(arr("job_families").map(fam)),min_fit:num("min_fit"),pause_until:/^\d{4}-\d{2}-\d{2}/.test(m.pause_until||"")?m.pause_until.slice(0,10):null,
    ...where,remote_from:labels("remote_from"),visa:pick("visa",VISA),languages:uniq(arr("languages").map(World.language)).slice(0,OWN),min_pay:pay(m.min_pay),...World.oldWith(where,home)}}
function pay(p){const n=p&&+p.amount;return p&&Number.isFinite(n)&&n>=0?{amount:n,currency:/^[A-Z]{3}$/.test(p.currency)?p.currency:"EUR",period:PERIODS.some(x=>x[0]===p.period)?p.period:"year"}:null}

let st=norm(),raw=null,base=null;              // st = on the screen, raw = the saved document, base = raw as a plan (null = nothing saved)
let ref=null,stop=null,loaded=false,bad="";    // bad = why the plan could not be read
let touched=false,job=null,timer=0,last="when",lastSlot=-1,force=false,told=JSON.stringify(norm());
const eff=()=>base||norm();
const off=()=>!canEdit||!ref||!loaded;
const nodb=()=>!ref&&window.ajDbState==="none";
/* AJD (75_data.js) comes after this file: nothing is drawn before it is there */
const ready=()=>typeof AJD!=="undefined";
window.ajSched=()=>clone(eff());
window.ajSchedWeekly=()=>eff().weekly_target||null;
/* tell the rest of the app, but only when the plan is really different */
function tell(){setTZ(eff().timezone);const k=JSON.stringify(eff());if(k===told)return;told=k;document.dispatchEvent(new CustomEvent("aj:sched"));try{renderAll()}catch(e){}}

/* what is wrong with the times and days: {days:"",slots:["",...],n} */
function problems(S){const out={days:S.enabled&&!S.days.length?"Pick at least one day, or turn this off.":"",slots:S.slots.map(()=>"")};const m=S.slots.map(s=>[mins(s.start),mins(s.end)]);
  m.forEach(([a,b],i)=>{if(a==null||b==null)out.slots[i]="Pick a start and an end time.";else if(b<=a)out.slots[i]="The end must be after the start."});
  m.forEach(([a,b],i)=>m.forEach(([c,d],j)=>{if(j<=i||out.slots[i]||out.slots[j]||!(a<d&&c<b))return;const at=lastSlot===i?i:j,o=S.slots[at===i?j:i];out.slots[at]=`Overlaps with ${o.start} to ${o.end}.`}));
  out.n=(out.days?1:0)+out.slots.filter(Boolean).length;return out}
/* when the runner can start in a time: its cloud task is started at each full hour from 8:00 to 22:00 */
const starts=s=>{const a=mins(s.start),b=mins(s.end),out=[];if(a!=null&&b!=null)for(let h=Math.max(8,Math.ceil(a/60));h<=22&&h*60<b;h++)out.push(h*60);return out};
const nowMin=()=>mins(new Intl.DateTimeFormat("en-GB",{timeZone:appTZ(),hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).format(new Date()))||0;
/* applications sent per day, and in this week (Monday to Sunday), counted like the Dashboard and Analytics */
function sent(){const day={},t=AJD.today(),w=AJD.range("this_week");let week=0;for(const r of rows){if(!SENT.has(r.status)||!r.date)continue;const d=String(r.date).slice(0,10);day[d]=(day[d]||0)+1;if(d>=w.from&&d<=w.to)week++}return{day,week,today:day[t]||0,t}}
/* the next starts: [{date,i (days from today),start,end}]. Paused days and days after a reached goal are left out */
function upcoming(n,S){const out=[],c=sent();if(!S.enabled||!S.days.length)return out;const at=nowMin(),next=AJD.addD(AJD.range("this_week").to,1);
  const slots=S.slots.map(s=>({a:mins(s.start),end:s.end,h:starts(s)})).filter(x=>x.h.length).sort((x,y)=>x.a-y.a);
  let i=S.pause_until&&S.pause_until>=c.t?AJD.dDiff(c.t,S.pause_until)+1:0;if(!i&&c.today>=S.daily_target)i=1;if(S.weekly_target&&c.week>=S.weekly_target)i=Math.max(i,AJD.dDiff(c.t,next));
  for(const z=i+15;i<z&&out.length<n;i++){const date=AJD.addD(c.t,i);if(!S.days.includes(WD[AJD.wdIdx(date)]))continue;
    for(const x of slots){const h=x.h.find(v=>i>0||v>at);if(h!=null&&out.length<n)out.push({date,i,start:hhmm(h),end:x.end})}}
  return out}
const dayL=s=>new Date(s+"T12:00:00Z").toLocaleDateString("en-IE",{timeZone:"UTC",weekday:"short",day:"numeric",month:"short"}).replace(",","");
const dayWord=u=>u.i===0?"Today":u.i===1?"Tomorrow":dayL(u.date);

/* ---------- saving ---------- */
/* write a plan. The page uses it at once and goes back to the old one when the database says no or doesn't answer, also when it had
   already shown the new plan by itself. Returns null or the error */
async function put(plan){const was=[raw,base],doc={...(raw||{}),...plan,updated:nowISO(),updated_by:`dashboard (${matchMedia("(max-width:860px)").matches?"phone":"computer"})`};raw=doc;base=norm(doc);tell();
  try{await dbAnswer(ref.set(clone(doc)),listen);return null}catch(e){if(raw&&raw.updated===doc.updated){[raw,base]=was;tell()}return e}}
/* the runner's daily run starts with the first time of the plan. -1 = the plan is off */
function daily(S){if(!S.enabled)return -1;const u=upcoming(1,S)[0],l=S.slots.map(s=>({a:mins(s.start),h:starts(s)})).sort((x,y)=>x.a-y.a),f=l.find(x=>x.h.length);return dubHourUTC(hhmm(f?f.h[0]:l[0].a),u&&u.date)}
window.ajDaily=()=>clientId?ctlNow().daily_hour_utc:daily(eff());
/* the runner has one clock, and it follows the owner: the plan of a client only says what is done for them */
async function setDaily(){if(clientId)return;const h=daily(eff());if(!cloudCtl||cloudCtl.daily_hour_utc!==h)await saveCtl({daily_hour_utc:h})}
/* nothing is saved while a day or a time is wrong; a change in another group says what to fix first */
function edit(grp,fn,wait){if(off())return;fn();touched=true;last=grp;const P=problems(st);mark(grp,!P.n?"Saving…":grp==="when"?"Not saved yet":P.days?"Pick a day first":"Fix the times first",P.n?"warn":"");drawPlan();clearTimeout(timer);timer=setTimeout(save,wait||600)}
async function save(){clearTimeout(timer);timer=0;while(job)await job;if(!touched||off())return;if(problems(st).n)return;
  const grp=last;touched=false;if(base&&JSON.stringify(norm(st))===JSON.stringify(base)){mark(grp,"Saved","ok");return}
  job=put(clone(st));const e=await job;job=null;
  if(e){touched=false;clearTimeout(timer);timer=0;st=clone(eff());noteDenied(e);force=true;drawPlan();force=false;mark(grp,"Couldn't save","bad");toast(`Couldn't save: ${whyNot(e)}. The old setting is back.`);return}
  if(!touched)mark(grp,"Saved","ok");drawNote();await setDaily()}
const flush=()=>{if(timer)save()};
onClientLeave(async()=>{if(timer)await save();while(job)await job});onClient(()=>{clearTimeout(timer);timer=0;touched=false;raw=base=null;loaded=false;bad="";lastSlot=-1;st=norm();told=JSON.stringify(st);draft={};["schAddPlace","schAddFrom","schAddLang"].forEach(k=>{g(k).hidden=true});opened.more=false;mark("")});
/* the home (city of the profile, else of the client's record) came later or was changed: old fields and "no place" depend on it */
const rehome=()=>{const b=raw?norm(raw):null;if(JSON.stringify([b,World.home()])!==JSON.stringify([base,homeWas])){homeWas=World.home();base=b;if(!touched&&!job)st=clone(eff());tell()}soon()};let homeWas="";
document.addEventListener("aj:view",e=>{if(e.detail.id!=="sched")flush()});addEventListener("pagehide",flush);document.addEventListener("visibilitychange",()=>{if(document.hidden)flush()});
window.ajSchedPause=async day=>{if(off()){if(!canEdit)roMsg();else toast("Your plan isn't loaded yet. Try again in a moment.");return false}while(job)await job;
  job=put({...eff(),pause_until:day||null});const e=await job;job=null;if(e){noteDenied(e);toast("Couldn't save: "+whyNot(e));return false}st.pause_until=day||null;drawPlan();await setDaily();return true};
/* the small sign at the title of the group that was changed last */
let markT=0;function mark(grp,text,k){clearTimeout(markT);document.querySelectorAll("#v-sched [data-sign]").forEach(s=>{const on=s.dataset.sign===grp;s.textContent=on?text:"";s.dataset.k=on&&k||""});const l=g("schLive");if(l&&k)l.textContent=text;if(k==="ok")markT=setTimeout(()=>mark(""),4000)}

/* ---------- the tab Plan ---------- */
const num=(k,l,sub,by,show)=>{const h=Kit.step({l,sub,val:st[k]||0,min:LIM[k][0],max:LIM[k][1],by,act:"sch-num",arg:k,dis:off()});return show?h.replace(/(<span class="val num">)[^<]*/,(_,a)=>a+esc(show)):h};
const chip=(at,l,on,arg)=>`<button type="button" class="chipbtn" data-act="${at}" data-arg="${esc(arg||l)}" aria-pressed="${on}"${off()?" disabled":""}>${ico("i-check")}<span>${esc(l)}</span></button>`;
const xBtn=(act,l)=>`<button type="button" class="sch-x" data-act="${act}" data-arg="${esc(l)}" aria-label="Remove ${esc(l)}"${off()?" disabled":""}>${ico("i-x")}</button>`;
const addChip=(kind,l,full)=>`<button type="button" class="chipbtn sch-plus" data-act="sch-add" data-arg="${kind}" aria-expanded="${!g(kind).hidden}" aria-controls="${kind}"${off()||full?" disabled":""}>${ico(g(kind).hidden?"i-plus":"i-x")}<span>${g(kind).hidden?l:"Close"}</span></button>`;
const say=(id,t)=>{const f=g(id);if(f&&f.textContent!==t)f.textContent=t};

function drawNote(){const n=(t,x)=>`<div class="sch-note">${ico("i-info")}<span>${esc(t)}</span>${x||""}</div>`;
  cloudPaint("schNote",nodb()?n("Open ApplyJet on claude.ai, signed in, to see and change your plan."):bad?n(`Couldn't load your plan (${bad}).`,`<button type="button" class="btn ghost sm" data-act="sch-retry">Try again</button>`)
    :!canEdit?n("View only: you can see the plan but not change it."):loaded&&!base?n("Nothing is saved yet. These settings are used now; change one and it is saved."):"")}
const city=z=>z.split("/").pop().replace(/_/g," ");
/* every zone the browser knows, the ones in use first */
const zones=()=>{let l=[];try{l=Intl.supportedValuesOf("timeZone")}catch(e){}return[...new Set([st.timezone,myTZ(),Intl.DateTimeFormat().resolvedOptions().timeZone,...l])].filter(Boolean).map(z=>[z,z.replace(/_/g," ")])};
function drawWhen(){const P=problems(st),d=off();
  cloudPaint("schZone",Kit.pick({l:"Time zone",opts:zones(),val:st.timezone,act:"sch-zone",dis:d,drop:1}));
  cloudPaint("schOn",Kit.toggle({l:"Run by itself",sub:st.enabled?`On these days, ${city(st.timezone)} time`:"Off: it runs only when you press Run now",act:"sch-on",on:st.enabled,dis:d,ico:"i-bolt",tile:"--green"}));
  cloudPaint("schDays",`<div class="irow noic days-row"><div class="days" role="group" aria-label="Days">${WD.map((k,i)=>`<button type="button" data-act="sch-day" data-arg="${k}" aria-label="${WDN[i]}" aria-pressed="${st.days.includes(k)}"${d?" disabled":""}>${WDN[i][0]}</button>`).join("")}</div>${P.days?`<p class="sch-err">${P.days}</p>`:""}</div>`);
  /* the time boxes are drawn again only when their number changes, so nothing jumps while a time is being typed */
  cloudPaint("schSlots",st.slots.map((s,i)=>`<div class="irow slot noic"><button type="button" class="del" data-act="sch-slot-x" data-arg="${i}" aria-label="Remove time ${i+1}"${d||st.slots.length<2?" disabled":""}><span>${ico("i-minus")}</span></button><div class="times"><input type="time" class="tinp" step="900" data-slot="${i}" data-k="start" aria-label="Time ${i+1}, start"${d?" disabled":""}><span class="to">to</span><input type="time" class="tinp" step="900" data-slot="${i}" data-k="end" aria-label="Time ${i+1}, end"${d?" disabled":""}></div><span class="len" data-len="${i}"></span><p class="sch-err" data-serr="${i}" hidden></p></div>`).join("")
    +(st.slots.length<SLOTS?`<button type="button" class="irow ibtn noic" data-act="sch-slot-add"${d?" disabled":""}>${ico("i-plus")}<span>Add a time</span></button>`:""));
  st.slots.forEach((s,i)=>{const a=mins(s.start),b=mins(s.end),e=P.slots[i],h=starts(s),hint=e?"":!h.length?"Nothing starts in this time: the runner starts on the full hour, 8:00 to 22:00.":h[0]!==a?`Starts at ${hhmm(h[0])}, on the full hour.`:"";
    for(const k of["start","end"]){const el=document.querySelector(`#schSlots [data-slot="${i}"][data-k="${k}"]`);if(el.value!==s[k]&&(force||document.activeElement!==el))el.value=s[k];el.classList.toggle("bad",!!e);el.setAttribute("aria-invalid",String(!!e))}
    const l=document.querySelector(`#schSlots [data-len="${i}"]`),p=document.querySelector(`#schSlots [data-serr="${i}"]`);l.textContent=!e&&b>a?+((b-a)/60).toFixed(1)+" h":"";p.textContent=e||hint;p.hidden=!p.textContent;p.classList.toggle("soft",!e)});
  say("schWhenF",st.slots.length>=SLOTS?`${SLOTS} times is the most.`:"")}
function drawNext(){if(!ready()||!viewOn("sched"))return;const S=st,p=ctlNow().paused,s=cloudState(),l=p||!loaded?[]:upcoming(20,S),c=sent();
  const none=nodb()?"Your next runs show here when you are signed in to claude.ai.":!loaded?(bad?"Nothing to show.":"Loading…"):!S.enabled?"Nothing: the plan is off.":!S.days.length?"Nothing: no day is picked.":p?"Nothing while it is paused.":"Nothing in the next two weeks. The times need a full hour from 8:00 to 22:00.";
  const why=!l.length?"":S.pause_until&&S.pause_until>=c.t?`Paused until ${dubDayTxt(AJD.addD(S.pause_until,1))}.`:S.weekly_target&&c.week>=S.weekly_target?"This week's goal is reached.":c.today>=S.daily_target?"Today's goal is reached.":"";
  const link=loaded&&S.enabled&&(p||s.fix||(S.pause_until&&S.pause_until>=c.t))?`<button type="button" class="irow inav noic" data-v="sched" data-tab-to="runs"><span class="lab">${s.fix?`<b class="sch-bad">${esc(s.short)}</b><small>Nothing runs until it is back. See what to do</small>`:"Resume on the tab Runs"}</span>${ico("i-chev","chev")}</button>`:"";
  cloudPaint("schNext",(l.length?`<ul class="nextlist">${more.take("sch-next",l,3,drawNext).map(u=>`<li><span class="d">${esc(dayWord(u))}</span><span class="tm">${u.start} to ${u.end}</span></li>`).join("")}${more.li("sch-next")}</ul>`:`<p class="empty">${none}</p>`)+link);say("schNextF",why)}
function drawPlan(){if(!ready()||!viewOn("sched"))return;const d=off(),lim=cfg("resume").limits||{};drawNote();drawWhen();drawNext();
  cloudPaint("schMuch",num("daily_target","Goal a day","It stops there for the day",1)
    +num("weekly_target","Goal a week",st.weekly_target?"It stops there until Monday":`${goalNow()} is used now`,5,st.weekly_target?"":"Not set")
    +num("max_per_run","Most in one run","",1)+num("min_fit","Minimum fit",st.min_fit?"80 is a strong match":"Every fit is good enough",5,st.min_fit?"":"Any"));
  const way=(v,l,sub)=>`<button type="button" class="irow noic" data-act="sch-mode" data-arg="${v}" aria-pressed="${st.mode===v}"${d?" disabled":""}><span class="lab">${l}<small>${sub}</small></span>${ico("i-check","sch-tick")}</button>`;
  cloudPaint("schWhat",way("prepare","Prepare and wait for my OK","It builds the resume. You send the application")+way("auto_submit","Send after every check passes",`Job open, fit 4 of 5, ATS ${esc(lim.ats||85)} or more`));
  const own=st.job_families.filter(f=>!FAMS.includes(f));
  foldRow("jobs","Job types",isOpen("jobs")?st.job_families.length?"It looks only for these":"None picked: every type counts":st.job_families.join(", ")||"Every type");
  cloudPaint("schJobs",FAMS.map(f=>chip("sch-job",f,st.job_families.includes(f))).join("")+own.map(f=>`<span class="sch-own on"><span class="sch-nm">${esc(f)}</span>${xBtn("sch-job",f)}</span>`).join("")+addChip("schAddJob","Add a type",own.length>=OWN&&g("schAddJob").hidden));
  drawWhere();
  drawRunner()}
/* the group Where. The forms under the chips are in 22_sched.html, so nobody loses what they are typing when it is drawn again */
const homeL=()=>{const h=World.homeLand();return h?h.name:""};
/* what counts now for a list: the saved one, else the home country, or the languages of the profile */
const LISTS={
  places:{box:"schPlaces",form:"schAddPlace",add:"Add a place",many:"places",usual:()=>[]},
  remote_from:{box:"schFrom",form:"schAddFrom",add:"Add a country",many:"countries",usual:()=>homeL()?[homeL()]:[]},
  languages:{box:"schLang",form:"schAddLang",add:"Add a language",many:"languages",usual:()=>usual().languages||[]}};
const listOf=k=>st[k].length?st[k]:LISTS[k].usual();
/* the same as what counts without a choice is saved as no choice, so it follows the profile */
const setList=(k,l)=>{st[k]=JSON.stringify(l)===JSON.stringify(LISTS[k].usual())?[]:l;st=norm(st)};
const payNow=()=>st.min_pay||usual().min_pay||null;
const figure=n=>n.toLocaleString("en-IE",{maximumFractionDigits:2});
let draft={};
/* the small text of "More": what is set inside */
function moreTxt(){const p=payNow(),l=listOf("languages"),out=[l.join(", "),p?p.amount?`from ${p.currency} ${figure(p.amount)} ${PERIODS.find(x=>x[0]===p.period)[1].toLowerCase()}`:"any pay":"",st.visa==="all"?"":VISA.find(x=>x[0]===st.visa)[1].toLowerCase(),st.way!=="onsite"&&st.remote_from.length?"remote from "+World.names(st.remote_from):""].filter(Boolean).join(", ");
  return out?out.replace(/^./,x=>x.toUpperCase()):"Languages, pay and visa"}
function whereTxt(){const h=World.homeLand(),n=st.way!=="onsite"&&World.names(listOf("remote_from")),from=n?" and can be done from "+n:"";
  if(!st.places.length)return h?`No place picked: all of ${h.the} counts.${st.way==="onsite"?" No remote jobs.":st.way==="remote"?" Only remote jobs.":""}`:"No place picked, and no home city in the profile yet. Add a place.";
  return st.way==="onsite"?"Jobs in these places. No remote jobs.":st.way==="remote"?`Only remote jobs that are open in these places${from}.`:`Jobs in these places. Remote jobs count when they are open there${from}.`}
function drawWhere(){const d=off();
  for(const k in LISTS){const L=LISTS[k];cloudPaint(L.box,listOf(k).map(l=>`<span class="sch-own"><span class="sch-nm${st[k].length?"":" one"}">${esc(l)}</span>${st[k].length?`<button type="button" class="sch-x" data-act="sch-x" data-k="${k}" data-arg="${esc(l)}" aria-label="Remove ${esc(l)}"${d?" disabled":""}>${ico("i-x")}</button>`:""}</span>`).join("")+addChip(L.form,L.add))}
  cloudPaint("schWay",`<div class="seg ios sch-way" role="group" aria-label="Way of working">${WAYS.map(([v,l])=>`<button type="button" data-act="sch-way" data-arg="${v}" aria-pressed="${st.way===v}"${d?" disabled":""}>${l}</button>`).join("")}</div>`);
  foldRow("more","More",moreTxt());g("schFromB").hidden=st.way==="onsite";
  cloudPaint("schVisa",Kit.pick({l:"Jobs that need a visa sponsor",opts:VISA,val:st.visa,act:"sch-visa",dis:d,drop:1}));
  /* the currencies of the home and of the places first */
  const p=payNow()||{},cur=draft.currency||p.currency||(World.homeLand()||{}).cur||"EUR",near=World.searchAt({...st,home:World.home()},99).map(x=>World.LANDS[x.cc].cur),curs=[...new Set([cur,(World.homeLand()||{}).cur,...near,...World.curs()])].filter(Boolean);
  cloudPaint("schPay",Kit.text({l:"Lowest pay",sub:st.min_pay?st.min_pay.amount?"":"Every pay counts":p.amount?"From the profile":"Not set here: the profile counts",val:p.amount?figure(p.amount):"",act:"sch-pay",max:20,dis:d}).replace('autocomplete="off"','autocomplete="off" inputmode="decimal" aria-describedby="schPayE"')+'<p class="sch-err" id="schPayE" role="alert"></p>'
    +Kit.pick({l:"Currency",opts:curs,val:cur,act:"sch-cur",dis:d,drop:1})+Kit.pick({l:"For",opts:PERIODS,val:draft.period||p.period||"year",act:"sch-per",dis:d,drop:1}));
  say("schPlacesF",whereTxt())}
/* one line that opens what is under it. Job types: open on a wide screen, folded on a phone. More: folded on every screen */
const wide=matchMedia("(min-width:1181px)"),opened={more:false};
const isOpen=k=>opened[k]!==undefined?opened[k]:wide.matches;
const BOX={jobs:["schJobs","schAddJob"],more:["schMore"]};
function foldRow(k,l,sub){const on=isOpen(k),[box,form]=BOX[k];g(box).hidden=!on;if(!on&&form)g(form).hidden=true;
  cloudPaint(box+"H",`<button type="button" class="irow inav noic" data-act="sch-fold" data-arg="${k}" aria-expanded="${on}" aria-controls="${box}"><span class="lab">${l}<small>${esc(sub)}</small></span>${ico("i-chev","chev")}</button>`)}
onAct("sch-fold",b=>{const k=b.dataset.arg;opened[k]=!isOpen(k);drawPlan()});
wide.addEventListener?.("change",()=>drawPlan());
/* the weekly goal the numbers use while none is set here */
const goalNow=()=>+settings.weekly_target||15;
function drawRunner(again){if(!viewOn("sched"))return;if(again&&g("schRunner"))g("schRunner")._k=null;const c=ctlNow(),d=!dbRef||!canEdit;
  cloudPaint("schRunner",Kit.pick({l:"Checks your requests",sub:"What you send with Run now",opts:[["1","Every hour"],["2","Every 2 h"],["0","Once a day"]],val:String(c.check_every),act:"sch-every",dis:d})+Kit.toggle({l:"Phone messages",sub:"Only important news",act:"sch-notify",on:c.notify!=="off",dis:d}))}

/* ---------- what the controls do ---------- */
onAct("sch-on",(el,e,v)=>edit("when",()=>{st.enabled=v}));
onAct("sch-zone",(el,e,v)=>edit("when",()=>{st.timezone=v}));
onAct("sch-day",b=>edit("when",()=>{const k=b.dataset.arg;st.days=WD.filter(x=>x===k?!st.days.includes(k):st.days.includes(x))}));
/* a new time goes into the next free two hours (or one hour) after the last one */
onAct("sch-slot-add",()=>{const t=st.slots.map(s=>[mins(s.start),mins(s.end)]).filter(x=>x[0]!=null&&x[1]>x[0]),end=Math.max(480,...t.map(x=>x[1]));let hit=null;
  for(const len of[120,60])for(let k=0;k<30&&!hit;k++){const a=k<15?Math.ceil(end/60)*60+k*60:480+(k-15)*60;if(a+len<=1380&&!t.some(x=>a<x[1]&&x[0]<a+len))hit=[a,a+len]}
  if(!hit){toast("There is no free hour left in the day");return}
  edit("when",()=>{st.slots.push({start:hhmm(hit[0]),end:hhmm(hit[1])});lastSlot=st.slots.length-1},1200);const el=document.querySelector(`#schSlots [data-slot="${st.slots.length-1}"]`);if(el)el.focus({preventScroll:true})});
onAct("sch-slot-x",b=>{const i=+b.dataset.arg,s=st.slots[i];if(!s||st.slots.length<2)return;edit("when",()=>{st.slots.splice(i,1);lastSlot=-1});toast("Time removed",()=>edit("when",()=>{if(st.slots.length<SLOTS)st.slots.splice(i,0,s)}));const a=document.querySelector('#schSlots [data-act="sch-slot-add"]');if(a)a.focus({preventScroll:true})});
function slotTyped(e){const t=e.target,i=+t.dataset.slot,k=t.dataset.k;if(t.dataset.slot==null||!st.slots[i]||st.slots[i][k]===t.value)return;lastSlot=i;edit("when",()=>{st.slots[i][k]=t.value},1200)}
g("schSlots").addEventListener("input",slotTyped);g("schSlots").addEventListener("change",slotTyped);
onAct("sch-num",(el,e,v)=>{const k=el.dataset.arg;edit("much",()=>{st[k]=k==="weekly_target"?(v<=0?null:st[k]?v:clamp(goalNow(),1,LIM[k][1])):k==="min_fit"&&v>0&&v<50?(st[k]<50?50:0):v})});
/* sending in the person's name is a big step: say what it means first */
onAct("sch-mode",b=>{const v=b.dataset.arg;if(v===st.mode)return;if(v==="prepare"){edit("what",()=>{st.mode=v});return}const lim=cfg("resume").limits||{};
  openSheet({title:"Send without asking you?",body:`<p class="sch-p">It sends applications in your name, but only when all of this is true:</p><ul class="sch-checks">${["The job is still open, checked in the last 3 days",`The fit is 4 out of 5 or more${st.min_fit>80?` and at least ${st.min_fit}`:""}`,`The resume has ${lim.pages||2} page${lim.pages===1?"":"s"} at most, ATS score ${lim.ats||85} or more, and ${lim.keywords||95}% of the job's keywords`,"Every fact comes from your profile"].map(x=>`<li>${ico("i-check")}<span>${esc(x)}</span></li>`).join("")}</ul><p class="sch-p sub">It still stops and asks you at a sign-in, a code, a CAPTCHA or a question it can't answer.</p>`,
    foot:`<button type="button" class="btn ghost" data-act="sheet-x">Cancel</button><button type="button" class="btn" data-act="sch-auto">Yes, send for me</button>`})});
onAct("sch-auto",()=>{closeSheet();edit("what",()=>{st.mode="auto_submit"})});
onAct("sch-job",b=>edit("look",()=>{const f=b.dataset.arg,own=st.job_families.filter(x=>!FAMS.includes(x)&&x!==f);st.job_families=[...FAMS.filter(x=>x===f?!st.job_families.includes(f):st.job_families.includes(x)),...own]}));
/* places, countries and languages: the x, and Undo puts it back where it was */
onAct("sch-x",b=>{const k=b.dataset.k,l=b.dataset.arg,i=st[k].indexOf(l);if(i<0)return;edit("where",()=>setList(k,st[k].filter(x=>x!==l)));
  toast(l+" removed",()=>edit("where",()=>{const now=listOf(k).slice();if(!now.includes(l)&&now.length<OWN){now.splice(i,0,l);setList(k,now)}}));
  const box=g(LISTS[k].box),next=[...box.querySelectorAll(".sch-x")][i]||box.querySelector(".sch-plus");if(next)next.focus({preventScroll:true})});
onAct("sch-way",b=>{const v=b.dataset.arg;if(v!==st.way)edit("where",()=>{st.way=v;st=norm(st)})});
onAct("sch-visa",(el,e,v)=>edit("where",()=>{st.visa=v}));
/* "32,000", "32.000", "32k" and "15.50" are numbers; null = none */
function money(t){const m=/^[^\d]*(\d[\d.,\s]*)(k?)[^\d]*$/i.exec(t);if(!m)return null;const s=m[1].replace(/\s/g,"").replace(/[.,]$/,"");if(m[2])return Math.round(parseFloat(s.replace(",","."))*1000);
  const c=/^(.*?)(?:[.,](\d{1,2}))?$/.exec(s);return Math.round(+(c[1].replace(/[.,]/g,"")+"."+(c[2]||0))*100)/100}
onAct("sch-pay",(el,e,v)=>{const t=v.trim(),n=t?money(t):0,p=payNow()||{};if(n==null||n>1e9){g("schPayE").textContent=n==null?"Type a number.":"That is too much.";el.classList.add("bad");el.setAttribute("aria-invalid","true");return}
  g("schPay")._k=null;edit("where",()=>{st.min_pay=pay({currency:(World.homeLand()||{}).cur||"EUR",period:"year",...p,...draft,amount:n});draft={}})});
/* without an amount there is nothing to save yet: the choice waits for the number */
const payPart=(k,v)=>{const p=payNow();if(p)edit("where",()=>{st.min_pay=pay({...p,[k]:v})});else{draft[k]=v;drawPlan()}};
onAct("sch-cur",(el,e,v)=>payPart("currency",v));onAct("sch-per",(el,e,v)=>payPart("period",v));
/* "Add a place" and "Add a type" open a small form under the chips */
const SUGS={},clean=f=>{f.querySelectorAll("input").forEach(i=>{i.value=""});f.querySelectorAll("[role=alert]").forEach(p=>{p.textContent=""});if(f.id==="schAddPlace")askLand("");(SUGS[f.id]||[]).forEach(draw=>draw())};
const openAddRow=(kind,on)=>{const f=g(kind);f.hidden=!on;clean(f);if(on){f.querySelector("input").focus()}drawPlan();if(!on){const c=document.querySelector(`[data-act="sch-add"][data-arg="${kind}"]`);if(c)c.focus({preventScroll:true})}};
onAct("sch-add",b=>openAddRow(b.dataset.arg,g(b.dataset.arg).hidden));
function addOwn(kind,text){const v=tidy(text);if(!v)return"Type a name first.";
  if(kind==="schAddJob"){const f=fam(v);if(named(st.job_families,f))return f+" is already picked.";edit("look",()=>{st.job_families=[...FAMS.filter(x=>x===f||st.job_families.includes(x)),...st.job_families.filter(x=>!FAMS.includes(x)),...(FAMS.includes(f)?[]:[f])]});return""}
  return""}
/* an unknown town: ask for its country in a second box. Its button is the one of the first box, which waits.
   What stands below the first box stays there: "Toron" can be the start of Toronto, one tap takes that */
let town="";function askLand(name){town=name;g("schLandB").hidden=!name;g("schPlaceB").hidden=!!name;g("schPlaceH").textContent=name&&g("schPlaceS").firstChild?"Pick one, or add its country.":"";if(name){g("schLandL").textContent="Country of "+name;g("schLandT").value="";g("schLandE").textContent="";SUGS.schAddPlace[1]();g("schLandT").focus()}}
function addTo(k,labels){const now=listOf(k),fresh=labels.filter(l=>!now.includes(l)),L=LISTS[k];if(!fresh.length)return labels[0]+" is already there.";if(now.length+fresh.length>OWN)return`${OWN} ${L.many} is the most.`;edit("where",()=>setList(k,[...now,...fresh]));return""}
const MANY="There is more than one. Pick one.";
/* only the start of a name: one thing below the box is taken, of several the person picks */
const start=(find,v,add,no)=>{const l=find(v);return l.length>1?"Pick one.":l.length&&l[0].label!==v?add(l[0].label):no};
const landS=t=>World.suggest(t,World.home(),"land");
/* "" = added, null = the second box is open now, else what is wrong */
function addPlace(text){const v=tidy(text,120);if(!v)return"Type a place first.";if(st.places.length>=OWN)return addTo("places",[v]);const l=World.typed(v,World.home()),clear=l.filter(p=>p.cc||p.area);
  if(l.length&&clear.length===l.length)return addTo("places",l.map(p=>p.label));if(l.length>1)return"Add one place at a time.";
  if(!l.length)return/^\W*(?:remote|home ?office|hybrid|on-?site)/i.test(v)?"Pick the way of working below.":"That is not a place.";if(l[0].maybe.length)return MANY;
  askLand(l[0].label===l[0].label.toLowerCase()?l[0].label.replace(/(^|[\s-])(\p{L})/gu,(_,a,b)=>a+b.toUpperCase()):l[0].label);return null}
function addTown(text){const v=tidy(text,120);if(!v)return"Type a country first.";const p=World.landIn(v);if(!p)return start(landS,v,addTown,"That is not a country.");const label=World.labelOf({...p,city:town}),back=World.placeOf(label);return back.length===1&&back[0].cc===p.cc&&!back[0].maybe.length?addTo("places",[back[0].label]):"That is not a place."}
const addFrom=text=>{const v=tidy(text,120);if(!v)return"Type a country first.";const p=World.landIn(v);return p&&!p.st?addTo("remote_from",[p.label]):p?"That is not a country.":start(landS,v,addFrom,"That is not a country.")};
const addLang=text=>{const v=tidy(text);if(!v)return"Type a language first.";const l=World.language(v);if(!l)return start(World.suggestLang,v,addLang,"That language is not in the list.");
  /* a client's own languages are not on this page: English stands for them until something is picked, so it does not get lost */
  return addTo("languages",listOf("languages").length||l==="English"?[l]:["English",l])};
const ADD={schAddJob:t=>addOwn("schAddJob",t),schAddPlace:t=>town?addTown(g("schLandT").value):addPlace(t),schAddFrom:addFrom,schAddLang:addLang};
for(const kind in ADD){const f=g(kind);f.addEventListener("submit",e=>{e.preventDefault();if(off())return;const second=kind==="schAddPlace"&&town,err=ADD[kind](f.querySelector("input").value);if(err===null)return;
    if(err){const at=second?g("schLandB"):f;at.querySelector("[role=alert]").textContent=err;at.querySelector("input").focus()}else openAddRow(kind,false)});
  f.addEventListener("input",e=>{f.querySelectorAll("[role=alert]").forEach(p=>{p.textContent=""});if(town&&e.target.id==="schAddPlaceT")askLand("")});
  f.addEventListener("keydown",e=>{if(e.key==="Escape"){e.preventDefault();e.stopPropagation();openAddRow(kind,false)}})}
const sugFor=(kind,id,box,find)=>{(SUGS[kind]=SUGS[kind]||[]).push(sugBox(g(id),g(box),find,l=>{g(id).value=l;if(id==="schAddPlaceT")askLand("");g(kind).requestSubmit()}))};
sugFor("schAddPlace","schAddPlaceT","schPlaceS",t=>World.suggest(t,World.home()));sugFor("schAddPlace","schLandT","schLandS",landS);
sugFor("schAddFrom","schAddFromT","schFromS",landS);sugFor("schAddLang","schAddLangT","schLangS",World.suggestLang);
async function ctlSave(patch){mark("runner","Saving…");const ok=await saveCtl(patch);mark("runner",ok?"Saved":"Couldn't save",ok?"ok":"bad");if(!ok)drawRunner(true)}
onAct("sch-every",(el,e,v)=>ctlSave({check_every:+v}));
onAct("sch-notify",(el,e,v)=>ctlSave({notify:v?"important":"off"}));
onAct("sch-retry",()=>listen());

/* ---------- the Today card on the Dashboard ---------- */
const RING=2*Math.PI*52;let chartW=0;
/* seven days, drawn at the real width so text keeps its size. The dashed line is the daily goal, named above the chart */
function chart(c,goal,w){const W=Math.max(220,Math.round(w||300)),H=112,top=18,low=20,ch=H-top-low,step=W/7,bw=clamp(Math.round(step*.44),14,36),days=[...Array(7)].map((_,i)=>AJD.addD(c.t,i-6)),v=days.map(d=>c.day[d]||0),mx=Math.max(goal,...v,1),y=n=>top+ch-n/mx*ch;
  const bars=days.map((d,i)=>{const x=step*i+step/2,n=v[i],t=d===c.t,yy=y(n);return(n?`<rect class="b${t?" t":""}${n>=goal?" met":""}" x="${(x-bw/2).toFixed(1)}" y="${yy.toFixed(1)}" width="${bw}" height="${(top+ch-yy).toFixed(1)}" rx="${Math.min(6,bw/2,(top+ch-yy)/2).toFixed(1)}"/><text class="n" x="${x.toFixed(1)}" y="${(yy-5).toFixed(1)}" text-anchor="middle">${n}</text>`:`<rect class="z" x="${(x-bw/2).toFixed(1)}" y="${top+ch-3}" width="${bw}" height="3" rx="1.5"/>`)+`<text class="d${t?" t":""}" x="${x.toFixed(1)}" y="${H-4}" text-anchor="middle">${t?"Today":WDN[AJD.wdIdx(d)].slice(0,3)}</text>`}).join("");
  return{svg:`<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true"><line class="goal" x1="0" x2="${W}" y1="${y(goal).toFixed(1)}" y2="${y(goal).toFixed(1)}"/>${bars}</svg>`,
    say:days.map((d,i)=>`${d===c.t?"today":WDN[AJD.wdIdx(d)]} ${v[i]}`).join(", ")}}
function nextTxt(S){if(!S.enabled)return"Off";if(ctlNow().paused)return"Paused";const u=upcoming(1,S)[0];return u?`${dayWord(u)} ${u.start}`:"Nothing planned"}
function renderToday(){if(!ready()||!viewOn("dash"))return;const S=eff(),c=sent(),goal=S.daily_target,week=goalTarget(),s=cloudState(),no=nodb()?"Not connected":bad?"Not loaded":loaded?"":"…";
  g("tdDate").textContent=dayL(c.t);g("tdArc").setAttribute("stroke-dashoffset",(RING*(1-Math.min(1,c.today/goal))).toFixed(1));g("tdRing").classList.toggle("met",c.today>=goal);
  g("tdN").innerHTML=`${c.today}<small>/${goal}</small>`;g("tdRing").setAttribute("aria-label",`${c.today} of ${goal} applications sent today`);
  const fact=(k,v,x)=>`<button type="button" class="td-f" data-v="sched" data-tab-to="plan"><span class="k">${k}</span><span class="v" title="${esc(v)}">${esc(v)}</span>${x||""}</button>`;
  cloudPaint("tdFacts",fact("This week",`${c.week} of ${week}`,`<span class="td-bar"><i style="width:${Math.min(100,Math.round(c.week/week*100))}%"></i></span>`)+fact("Next run",no||(s.fix&&S.enabled?"Runner is off":nextTxt(S)))+fact("Places",no||World.planText(S)));
  g("tdGoal").textContent=`goal ${goal} a day`;const w=g("tdChart").clientWidth;chartW=w;const h=chart(c,goal,w);if(g("tdChart")._k!==h.svg){g("tdChart")._k=h.svg;g("tdChart").innerHTML=h.svg;g("tdChart").setAttribute("aria-label",`Applications sent in the last 7 days: ${h.say}. The goal is ${goal} a day.`)}
  const wait=!!dbRef&&runWaits("find"),b=g("tdRun");b.disabled=!dbRef||!canEdit;b.classList.toggle("ghost",wait);cloudPaint("tdRun",ico(wait?"i-check":"i-play")+`<span>${wait?"Queued":"Run now"}</span>`);
  cloudPaint("tdState",`<i class="td-dot" data-c="${s.color}"></i><span>Runner: ${esc(s.short.replace(/^./,x=>x.toLowerCase()))}${s.fix?". See what to do":""}</span>${ico("i-chev","chev")}`)}
/* already waiting: the button leads to the list where it can be cancelled */
onAct("td-run",()=>{if(runWaits("find"))show("sched","runs");else queueRun("find")});
if("ResizeObserver"in window)new ResizeObserver(()=>{const w=g("tdChart").clientWidth;if(w&&Math.abs(w-chartW)>2)soon()}).observe(g("tdChart"));

/* ---------- live data ---------- */
function listen(){bad="";if(stop)try{stop()}catch(e){}let ok=false;const slow=setTimeout(()=>{if(!ok){bad="no answer";drawPlan();renderToday()}},10000);
  const got=s=>{ok=true;clearTimeout(slow);loaded=true;bad="";raw=s&&s.exists?s.data()||{}:null;base=raw?norm(raw):null;if(!touched&&!job)st=clone(eff());tell();drawPlan();renderToday()};
  const fail=e=>{ok=true;clearTimeout(slow);bad=whyNot(e);drawPlan();renderToday()};
  try{stop=ref.onSnapshot(got,fail)}catch(e){fail(e)}drawPlan()}
onDb(d=>{ref=d.doc("settings/schedule");listen()});
document.addEventListener("aj:nodb",()=>{drawPlan();renderToday()});
/* the applications, the runner or the settings changed */
let q=0;const soon=()=>{if(!q)q=requestAnimationFrame(()=>{q=0;drawPlan();renderToday()})};
["aj:rows","aj:cloud"].forEach(n=>document.addEventListener(n,soon));onCfg(["resume"],soon);
onCfg(["profile"],rehome);document.addEventListener("aj:clients",rehome);
setInterval(()=>{drawNext();renderToday()},60000);
onView("sched",drawPlan);onView("dash",renderToday);
})();

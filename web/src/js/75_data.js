/* ---------- ApplyJet data: the only place where numbers, periods and dates are worked out. No drawing here ----------
   Other files take what they need: const{range,report}=AJD; (this file loads after 72, so earlier files use AJD.x inside functions).
   Every day is a calendar day in the time zone of the plan (appTZ in 14_cloud.js), "2026-12-20". Old or odd data (no dates, full time stamps, text in a date field) never throws.
     dubDay today addD dDiff human shortH relDay clock     days and how to write them
     range report series split hitRate                     numbers for a period
     timeline(r) steps(r)                                  one application: what happened and what is next; the stages as a line
     tasks() todo() days()                                 follow-ups; what to do next; everything with a date, by day
     companies(list) contactsIn(rg) appsIn(rg) events(r)   for lists and exports ---------- */
const AJD=(()=>{
const g=id=>document.getElementById(id);
const st0=(k,d)=>{try{const v=localStorage.getItem(k);return v==null?d:JSON.parse(v)}catch(e){return d}};
const st1=(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}};

/* ---------- days ---------- */
let dparts=null,dzone="";const zoned=()=>{const z=appTZ();if(z!==dzone){dzone=z;try{dparts=new Intl.DateTimeFormat("en-GB",{timeZone:z,year:"numeric",month:"2-digit",day:"2-digit"})}catch(e){}}return dparts};
const p2=n=>String(n).padStart(2,"0");
const DAY=/^\d{4}-\d{2}-\d{2}$/;
/* the day of anything the database may hold; "" when it isn't a date */
function dubDay(v){if(!v)return"";const s=String(v);if(DAY.test(s))return isNaN(Date.parse(s+"T12:00:00Z"))?"":s;const d=new Date(s);if(isNaN(d))return DAY.test(s.slice(0,10))&&!isNaN(Date.parse(s.slice(0,10)+"T12:00:00Z"))?s.slice(0,10):"";
  if(zoned()){const p={};for(const x of dparts.formatToParts(d))p[x.type]=x.value;return`${p.year}-${p.month}-${p.day}`}return`${d.getFullYear()}-${p2(d.getMonth()+1)}-${p2(d.getDate())}`}
const today=()=>dubDay(new Date().toISOString());
/* day arithmetic at noon UTC, so the change to summer time never moves a day */
const addD=(s,n)=>{const d=new Date(s+"T12:00:00Z");if(isNaN(d))return"";d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};
const wdIdx=s=>(new Date(s+"T12:00:00Z").getUTCDay()+6)%7;
const WD=["mon","tue","wed","thu","fri","sat","sun"];
const dDiff=(a,b)=>Math.round((Date.parse(b+"T12:00:00Z")-Date.parse(a+"T12:00:00Z"))/864e5);
/* the Monday of the week a day is in */
const weekOf=s=>addD(s,-wdIdx(s));
const monthEnd=s=>{const d=new Date(s.slice(0,8)+"01T12:00:00Z");d.setUTCMonth(d.getUTCMonth()+1);d.setUTCDate(0);return d.toISOString().slice(0,10)};
const say=(day,o)=>{try{return new Date(day+"T12:00:00Z").toLocaleDateString("en-IE",{timeZone:"UTC",...o})}catch(e){return day}};
function human(v){if(!v)return"";const s=String(v);try{if(DAY.test(s))return say(s,{weekday:"short",day:"numeric",month:"short",year:"numeric"});
  const d=new Date(s);if(isNaN(d))return s;return d.toLocaleString("en-IE",{timeZone:appTZ(),weekday:"short",day:"numeric",month:"short",year:"numeric",hour:"2-digit",minute:"2-digit"})}catch(e){return s}}
const shortH=s=>say(s,{day:"numeric",month:"short"});
/* "Today", "Tomorrow", "Yesterday", "Fri 26 Dec" within a week, "6 Jan", "6 Jan 2025" in another year */
function relDay(day){if(!day)return"";const t=today(),n=dDiff(t,day);if(!n)return"Today";if(n===1)return"Tomorrow";if(n===-1)return"Yesterday";
  return Math.abs(n)<7?say(day,{weekday:"short",day:"numeric",month:"short"}).replace(",",""):say(day,{day:"numeric",month:"short",...(day.slice(0,4)===t.slice(0,4)||Math.abs(n)<120?{}:{year:"numeric"})})}
const clock=at=>{const d=new Date(at);return isNaN(d)?"":d.toLocaleTimeString("en-IE",{timeZone:appTZ(),hour:"2-digit",minute:"2-digit"})};
const isoAt=v=>{if(!v)return"";const s=String(v);if(DAY.test(s))return s;const d=new Date(s);return isNaN(d)?s:d.toISOString()};
/* does a time stamp know the hour? */
const isTimed=v=>/T\d{2}:\d{2}/.test(String(v))&&!/T00:00(:00(\.0+)?)?$/.test(String(v));

/* ---------- live data and small rules ---------- */
const R=()=>{try{return Array.isArray(rows)?rows:[]}catch(e){return[]}};
const C=()=>{try{return Array.isArray(contacts)?contacts:[]}catch(e){return[]}};
const sched=()=>{try{return window.ajSched?window.ajSched():null}catch(e){return null}};
const inR=(d,r)=>!!d&&d>=r.from&&d<=r.to;
const pct=(a,b)=>b?Math.round(a/b*100)+"%":"–";
const SENTS=new Set(["applied","interview","offer","rejected"]);
/* an answer = yes, no or a next step. An automatic "we got your application" (tone neutral) is not an answer, so a follow-up stays due */
const replied=r=>r.email_tone==="positive"||r.email_tone==="negative"||["interview","offer","rejected"].includes(r.status);
const reachedTo=(r,k)=>actList(r).some(a=>a.type==="status"&&a.to===k);
const sentDay=r=>SENTS.has(r.status)?dubDay(r.date):"";
/* the day a follow-up is due, "" when there is none (or the date is not a date) */
const dueDay=r=>{const d=taskDue(r);return d&&DAY.test(d)?d:""};
/* the interview: {day,at,timed,past}, or null when there is no usable date. It counts as past one hour after the start */
function ivOf(r){const day=dubDay(r.iv_when);if(!day)return null;const at=String(r.iv_when),timed=isTimed(at);return{day,at,timed,past:timed?Date.parse(at)+36e5<Date.now():day<today()}}

/* ---------- periods ---------- */
const PERIODS=[["today","Today"],["yesterday","Yesterday"],["this_week","This week"],["last_week","Last week"],["this_month","This month"],["last_month","Last month"],["all","All time"],["custom","Own dates"]];
/* "all" = from the first application to today; a mistyped year before 2000 does not count */
function range(key,cf,ct){const t=today();switch(key){
  case"today":return{from:t,to:t};case"yesterday":{const y=addD(t,-1);return{from:y,to:y}}
  case"this_week":{const s=weekOf(t);return{from:s,to:addD(s,6)}}case"last_week":{const s=addD(weekOf(t),-7);return{from:s,to:addD(s,6)}}
  case"this_month":{const s=t.slice(0,8)+"01";return{from:s,to:monthEnd(s)}}case"last_month":{const s=addD(t.slice(0,8)+"01",-1).slice(0,8)+"01";return{from:s,to:monthEnd(s)}}
  case"all":{let f=t;R().forEach(r=>{[r.date,r.created].forEach(x=>{const d=dubDay(x);if(d>="2000"&&d<f)f=d})});return{from:f,to:t}}
  default:{let f=dubDay(cf)||t,to=dubDay(ct)||t;if(f>to)[f,to]=[to,f];return{from:f,to}}}}
const perSlug=(key,r)=>key==="custom"?`${r.from}-to-${r.to}`:key.replace(/_/g,"-");
const perLabel=key=>(PERIODS.find(p=>p[0]===key)||PERIODS[0])[1];
const rangeText=r=>r.from===r.to?human(r.from):`${human(r.from)} to ${human(r.to)}`;

/* ---------- the history of an application as plain events (export) ---------- */
/* derived rows only know a day: at = that day at 00:00 on the clock of the plan, never a bare date */
const dayAt=v=>DAY.test(String(v||""))?v+"T00:00:00":v;
const dayOnlyAt=a=>a.source==="derived"&&/^\d{4}-\d{2}-\d{2}T00:00:00$/.test(String(a.at||""));
function events(r){const out=actList(r).filter(a=>a.at).map(a=>({...a,day:dubDay(a.at),source:"log"}));const sent=sentDay(r),mail=dubDay(r.email_date);
  if(sent&&!out.some(a=>a.type==="status"&&a.to==="applied"))out.push({type:"status",from:null,to:"applied",at:dayAt(sent),day:sent,note:"Applied"+(r.source?" via "+r.source:""),source:"derived"});
  if(mail&&!out.some(a=>a.type==="email"&&a.day===mail))out.push({type:"email",from:null,to:null,at:dayAt(mail),day:mail,note:[r.email_tone?"Tone: "+r.email_tone:"",r.email_summary||""].filter(Boolean).join(". "),source:"derived"});
  return out.sort((a,b)=>String(a.at).localeCompare(String(b.at)))}

/* ---------- one timeline for one application ----------
   timeline(r): what happened, oldest first, then what comes next (next:true).
   {day:"2026-12-20", at, timed:true when the hour is known, kind, title, text, url, color, next, late}
   kind: added stage email interview follow note contact edit offer. color is a data-c name (blue green red orange indigo purple teal gray).
   Entries without a time take the day of the entry before them; nothing that already happened gets a day in the future. */
const TLK={added:"Added",stage:"Stages",email:"Emails",interview:"Interviews",follow:"Follow-ups",note:"Notes",contact:"People",edit:"Edits",offer:"Offers"};
const mailTitle=t=>t==="positive"?"Positive reply":t==="negative"?"Rejection email":"Email from the employer";
const mailColor=t=>t==="positive"?"green":t==="negative"?"red":"blue";
/* dates inside a note ("Follow up on 2026-12-30") in everyday form */
const noteText=n=>String(n||"").replace(/\b\d{4}-\d{2}-\d{2}\b/g,d=>dubDay(d)?shortH(d):d);
function timeline(r){const t=today(),out=[],open=!CLOSED.has(r.status);
  const raw=actList(r);let near=dubDay(raw.find(a=>dubDay(a.at))?.at)||dubDay(r.created)||dubDay(r.date)||dubDay(r.updated);
  const log=raw.map(a=>{const d=dubDay(a.at);if(d)near=d;return d?a:{...a,at:near}}).filter(a=>a.at);
  const put=(kind,at,title,text,color,x)=>{let day=dubDay(at);if(!day)return;x=x||{};const s=String(at);if(!x.next&&!x.plan&&day>t)day=t;out.push({kind,at:s,day,timed:isTimed(s),title,text:noteText(text),color,url:"",...x})};
  const mail=dubDay(r.email_date);let mailSeen=false;
  log.forEach(a=>{const n=String(a.note||"");
    if(a.type==="status"){const k=LABEL[a.stage]?a.stage:a.to;put("stage",a.at,actTo(a)||"Stage changed",n||(a.from||a.from_stage?"from "+actFrom(a):""),colorOf(k))}
    else if(a.type==="created")put("added",a.at,"Added to ApplyJet",n,"gray");
    else if(a.type==="follow_up")put("follow",a.at,"Followed up",n==="Followed up"?"":n,"green");
    else if(a.type==="follow_up_set")put("follow",a.at,"Follow-up planned",n,"gray");
    else if(a.type==="snooze")put("follow",a.at,"Follow-up moved",n,"gray");
    /* the last reply is stored on the application too: one entry for it, with its tone and link */
    else if(a.type==="email"){const last=mail&&dubDay(a.at)===mail&&!mailSeen;if(last)mailSeen=true;put("email",a.at,last?mailTitle(r.email_tone):"Email",last&&r.email_summary||n,last?mailColor(r.email_tone):"blue",last?{url:safeUrl(r.email_url)}:null)}
    else if(a.type==="contact")put("contact",a.at,"Person linked",n,"indigo");
    else if(a.type==="edit")put("edit",a.at,"Details changed",n,"gray");
    else put("note",a.at,"Note",n,"purple")});
  if(r.created&&!log.some(a=>a.type==="created"))put("added",r.created,"Added to ApplyJet",r.source?"from "+r.source:"","gray");
  if(sentDay(r)&&!log.some(a=>a.type==="status"&&a.to==="applied"))put("stage",sentDay(r),LABEL.applied||"Applied",r.source?"via "+r.source:"",colorOf("applied"),{plan:true});
  if((r.email_summary||mail)&&!mailSeen)put("email",r.email_date||r.updated||r.date||r.created,mailTitle(r.email_tone),r.email_summary,mailColor(r.email_tone),{url:safeUrl(r.email_url)});
  /* an interview or a deadline that is still to come is only shown while the application is open */
  const iv=ivOf(r);if(iv&&(iv.past||open))put("interview",iv.at,"Interview"+(r.iv_format?" · "+r.iv_format:""),r.iv_with?"with "+r.iv_with:"","indigo",{next:!iv.past});
  const od=dubDay(r.offer_deadline);if(od&&(od<t||open)){const late=od<t&&r.status==="offer"&&dDiff(od,t)<=14;put("offer",od,late?"Answer to the offer is late":od<t?"Offer deadline":"Answer the offer by","","green",{next:od>=t||late,late})}
  const due=dueDay(r);if(due)put("follow",due,due<t?"Follow-up overdue":due===t?"Follow up today":"Follow up","","orange",{next:true,late:due<t});
  out.forEach(x=>delete x.plan);
  /* same day: added first, then entries that only know the day, then by the clock */
  const rank={added:0,stage:1,email:2,interview:3},slot=a=>a.kind==="added"?0:a.timed?2:1;
  return out.map((a,i)=>[a,i]).sort(([a,i],[b,j])=>(!!a.next)-(!!b.next)||a.day.localeCompare(b.day)||slot(a)-slot(b)||(a.timed&&b.timed?Date.parse(a.at)-Date.parse(b.at)||0:(rank[a.kind]??4)-(rank[b.kind]??4))||i-j).map(x=>x[0])}

/* steps(r): the stages as a progress line. [{k,l,color,day,state:"done"|"now"|"todo"|"end"}]; "end" = rejected, dropped, closed or skipped.
   A status this app doesn't know is shown as it is, as the last step ("now"). */
function steps(r){const t=today(),cur=colOf(r),st=r.status||"shortlisted",known=CORE.includes(st),isEnd=c=>["rejected","closed"].includes(c.k);const path=COLS.filter(c=>!isEnd(c)&&(!c.off||(known&&c===cur)));
  const log=actList(r).filter(a=>a.type==="status"||a.type==="created");const past=d=>d&&d<=t?d:"";
  const dayOf=k=>log.filter(a=>(LABEL[a.stage]?a.stage:a.to)===k).map(a=>past(dubDay(a.at))).filter(Boolean).sort()[0]||past(k==="applied"?dubDay(r.date):k==="interview"?dubDay(r.iv_when):k===(path[0]||{}).k?dubDay(r.created):"");
  let at=known?path.indexOf(cur):-1;const ended=at<0;if(ended){path.forEach((c,i)=>{if(dayOf(c.k))at=i});if(SENTS.has(st))at=Math.max(at,path.findIndex(c=>c.k==="applied"))}
  const out=path.map((c,i)=>{const state=i<at||(ended&&i===at)?"done":i===at?"now":"todo";return{k:c.k,l:c.l,color:c.cn,day:state==="todo"?"":dayOf(c.k),state}});
  if(!ended)return out;const k=known?stageKey(r):st;return[...out.filter(s=>s.state==="done"),{k,l:LABEL[k]||cap1(k),color:colorOf(k),day:dayOf(k)||(st==="rejected"?past(dubDay(r.email_date)):""),state:known?"end":"now"}]}

/* ---------- what to do ---------- */
/* every follow-up with a date: kind over, today or up */
function tasks(){const t=today();return R().map(r=>{const due=dueDay(r);if(!due)return null;return{r,due,kind:due<t?"over":due===t?"today":"up"}}).filter(Boolean).sort((a,b)=>a.due.localeCompare(b.due))}
/* the next things to do, most important first: interviews and offer deadlines by date, interviews without a date, interviews that were
   (what came of it?), then follow-ups due (today first, the oldest last).
   {r,kind:"interview"|"offer"|"follow",day,at,timed,late,was,text,when} */
function todo(){const t=today(),out=[];const lateTxt=d=>{const n=dDiff(d,t);return n+(n===1?" day late":" days late")};
  R().forEach(r=>{if(CLOSED.has(r.status))return;const iv=ivOf(r);
    if(iv&&!iv.past)out.push({r,kind:"interview",rank:0,day:iv.day,at:iv.at,timed:iv.timed,text:["Interview",r.iv_format,r.iv_with?"with "+r.iv_with:""].filter(Boolean).join(" · "),when:relDay(iv.day)+(iv.timed?" "+clock(iv.at):"")});
    else if(r.status==="interview"&&!iv)out.push({r,kind:"interview",rank:1,day:"",text:"Interview",when:"No date yet"});
    else if(r.status==="interview"&&dDiff(iv.day,t)<=21)out.push({r,kind:"interview",rank:2,day:iv.day,was:true,text:"How did the interview go?",when:relDay(iv.day)});
    const od=dubDay(r.offer_deadline);if(od&&r.status==="offer"&&dDiff(od,t)<=14)out.push({r,kind:"offer",rank:0,day:od,late:od<t,text:"Answer the offer"+(r.offer_salary?" · "+r.offer_salary:""),when:od<t?lateTxt(od):relDay(od)});
    const due=dueDay(r);if(due&&due<=t)out.push({r,kind:"follow",rank:3,day:due,late:due<t,text:"Follow up",when:due<t?lateTxt(due):"Today"})});
  return out.sort((a,b)=>a.rank-b.rank||(a.rank>1?b.day.localeCompare(a.day):a.day.localeCompare(b.day)||String(a.at||"").localeCompare(String(b.at||"")))||String(a.r.company||"").localeCompare(String(b.r.company||"")))}
/* everything with a date, by day: Map("2026-12-20" -> [{r,kind,day,at,timed,late,text}]), most important kind first.
   kind: interview offer follow good (positive reply) bad (rejection) mail (other email) applied */
const DAYK=["interview","offer","follow","good","bad","mail","applied"];
function days(){const t=today(),m=new Map();const put=(day,x)=>{if(!day)return;if(!m.has(day))m.set(day,[]);m.get(day).push({day,...x})};
  R().forEach(r=>{const open=!CLOSED.has(r.status),iv=ivOf(r),od=dubDay(r.offer_deadline),due=dueDay(r);
    if(iv&&(iv.past||open))put(iv.day,{r,kind:"interview",at:iv.at,timed:iv.timed,text:["Interview",r.iv_format,r.iv_with?"with "+r.iv_with:""].filter(Boolean).join(" · ")});
    if(od&&(od<t||open))put(od,{r,kind:"offer",late:od<t&&r.status==="offer",text:"Answer the offer"});
    if(due)put(due,{r,kind:"follow",late:due<t,text:"Follow up"});
    put(dubDay(r.email_date),{r,kind:r.email_tone==="positive"?"good":r.email_tone==="negative"?"bad":"mail",text:mailTitle(r.email_tone)});
    put(dubDay(r.date),{r,kind:"applied",text:LABEL.applied||"Applied"})});
  m.forEach(l=>l.sort((a,b)=>DAYK.indexOf(a.kind)-DAYK.indexOf(b.kind)||String(a.at||"").localeCompare(String(b.at||""))||String(a.r.company||"").localeCompare(String(b.r.company||""))));return m}

/* ---------- lists ---------- */
/* contacts in a period = added, edited or last contacted in it (Contacts sheet and the Summary use this same rule) */
const contactsIn=rg=>C().filter(c=>inR(dubDay(c.created),rg)||inR(dubDay(c.updated),rg)||inR(dubDay(c.last_contact),rg));
const appsIn=rg=>R().filter(r=>inR(dubDay(r.date),rg)||inR(dubDay(r.created),rg)||inR(dubDay(r.email_date),rg)||actList(r).some(a=>inR(dubDay(a.at),rg)));
function companies(list){const m=new Map();list.forEach(r=>{const name=(r.company||"No company").trim();const k=name.toLowerCase();if(!m.has(k))m.set(k,{name,apps:[]});m.get(k).apps.push(r)});
  return[...m.values()].map(c=>{const last=c.apps.map(lastAct).sort().pop()||"";const cs=C().filter(x=>(x.company&&firstWord(x.company)===firstWord(c.name))||c.apps.some(a=>a.contact_id===x.id||x.app_id===a.id));
    return{...c,last,contacts:cs,best:Math.max(0,...c.apps.map(a=>+a.fit||0)),locs:[...new Set(c.apps.map(a=>(a.location||"").trim()).filter(Boolean))],stages:COLS.map(col=>({c:col,n:c.apps.filter(a=>colOf(a)===col).length})).filter(x=>x.n)}})
    .sort((a,b)=>b.last.localeCompare(a.last)||a.name.localeCompare(b.name))}

/* ---------- numbers for a period ---------- */
function hitRate(rg){const s=sched()||{};const wd=Array.isArray(s.days)&&s.days.length?s.days:WD.slice(0,5);const tgt=+s.daily_target||5;const t=today();const end=rg.to<t?rg.to:t;
  const cnt={};R().forEach(r=>{const d=sentDay(r);if(d)cnt[d]=(cnt[d]||0)+1});let tot=0,hit=0;
  for(let d=rg.from;d&&d<=end;d=addD(d,1)){if(!wd.includes(WD[wdIdx(d)]))continue;tot++;if((cnt[d]||0)>=tgt)hit++}return{tot,hit,tgt}}
/* report(rg): the numbers, and in lists the applications behind each of them */
function report(rg){const all=R();const applied=all.filter(r=>inR(sentDay(r),rg));
  const movedIn=(r,k)=>actList(r).some(a=>a.type==="status"&&a.to===k&&inR(dubDay(a.at),rg));
  const iv=all.filter(r=>movedIn(r,"interview")||(!reachedTo(r,"interview")&&inR(dubDay(r.iv_when),rg)));
  const off=all.filter(r=>movedIn(r,"offer")||(!reachedTo(r,"offer")&&r.status==="offer"&&inR(dubDay(r.email_date),rg)));
  const rej=all.filter(r=>movedIn(r,"rejected")||(!reachedTo(r,"rejected")&&r.email_tone==="negative"&&inR(dubDay(r.email_date),rg)));
  const rep=all.filter(r=>inR(dubDay(r.email_date),rg));
  /* how long an answer takes: only real answers, an automatic confirmation on the same day would pull it to 0 */
  const timed=rep.filter(r=>replied(r)&&r.email_tone!=="neutral"&&dubDay(r.date)&&dubDay(r.email_date)>=dubDay(r.date)),gaps=timed.map(r=>dDiff(dubDay(r.date),dubDay(r.email_date)));
  const added=all.filter(r=>inR(dubDay(r.created),rg)||actList(r).some(a=>a.type==="created"&&inR(dubDay(a.at),rg)));
  const fuIn=r=>actList(r).filter(a=>a.type==="follow_up"&&inR(dubDay(a.at),rg)).length,fu=all.filter(fuIn);
  const per={};applied.forEach(r=>{const d=sentDay(r);per[d]=(per[d]||0)+1});const busy=Object.entries(per).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]))[0];
  const hr=hitRate(rg);const answered=applied.filter(replied);
  return{applied:applied.length,interviews:iv.length,offers:off.length,rejections:rej.length,replies:rep.length,response:pct(answered.length,applied.length),responseN:answered.length,
    avgDays:gaps.length?(gaps.reduce((a,b)=>a+b,0)/gaps.length).toFixed(1):"–",gapsN:gaps.length,added:added.length,followups:fu.reduce((n,r)=>n+fuIn(r),0),
    hit:hr.tot?pct(hr.hit,hr.tot):"–",hitN:hr.hit,hitTot:hr.tot,target:hr.tgt,busy:busy?`${shortH(busy[0])} (${busy[1]})`:"–",busyDay:busy?busy[0]:"",busyN:busy?busy[1]:0,
    contacts:contactsIn(rg).length,lists:{applied,interviews:iv,offers:off,rejections:rej,replies:rep,response:answered,avgDays:timed,added,followups:fu,busy:busy?applied.filter(r=>sentDay(r)===busy[0]):[]}}}
/* applications sent per day, week or month: series(rg,"week") = [{from,to,n,list}]. The first and last step are cut to the period,
   so all bars together are exactly the applications sent in it */
function series(rg,step){const by={};R().forEach(r=>{const d=sentDay(r);if(d&&inR(d,rg))(by[d]=by[d]||[]).push(r)});const out=[];
  let d=rg.from;while(d&&d<=rg.to&&out.length<1200){let to=step==="week"?addD(weekOf(d),6):step==="month"?monthEnd(d):d;if(to>rg.to)to=rg.to;const list=[];for(let x=d;x<=to;x=addD(x,1))if(by[x])list.push(...by[x]);out.push({from:d,to,n:list.length,list});d=addD(to,1)}return out}
/* a list split by source, role type and so on, largest first: [{k,n,answered,list}] */
function split(list,key){const m=new Map();list.forEach(r=>{const k=key(r);if(!m.has(k))m.set(k,{k,n:0,answered:0,list:[]});const x=m.get(k);x.n++;x.list.push(r);if(replied(r))x.answered++});return[...m.values()].sort((a,b)=>b.n-a.n||String(a.k).localeCompare(String(b.k)))}
/* the same numbers as small boxes (export sheet) */
function reportCells(m){const cell=(k,v,s)=>`<div><div class="k">${esc(k)}</div><div class="v num">${esc(v)}</div>${s?`<div class="s">${esc(s)}</div>`:""}</div>`;
  return cell("Applied",m.applied,"applications sent")+cell("Interviews",m.interviews,"moved to interview")+cell("Offers",m.offers,"")+cell("Rejections",m.rejections,"")
    +cell("Replies",m.replies,"employer emails")+cell("Response rate",m.response,`${m.responseN} of ${m.applied} sent got an answer`)+cell("Avg days to reply",m.avgDays,m.gapsN?`from ${m.gapsN} answers`:"no answers yet")
    +cell("Target hit rate",m.hit,m.hitTot?`${m.hitN} of ${m.hitTot} scheduled days at ${m.target}/day`:"no scheduled days yet")+cell("Follow-ups done",m.followups,"")+cell("Jobs added",m.added,"shortlisted or added")
    +cell("Busiest day",m.busy,"")+cell("Contacts added or updated",m.contacts,"added, edited or last contacted")}
return{get TZ(){return appTZ()},g,st0,st1,dubDay,today,addD,wdIdx,WD,dDiff,weekOf,monthEnd,human,shortH,relDay,clock,isoAt,R,C,sched,inR,pct,SENTS,replied,reachedTo,sentDay,dueDay,ivOf,PERIODS,range,perSlug,perLabel,rangeText,dayAt,dayOnlyAt,events,TLK,timeline,steps,
  contactsIn,appsIn,companies,tasks,todo,days,DAYK,hitRate,report,series,split,reportCells};
})();

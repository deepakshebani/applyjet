/* ---------- helpers ---------- */
/* The stages. Customize > Stages can rename them, recolour, reorder, hide, and add extra ones.
   Every application keeps one of the 9 core statuses, so the cloud agents and the numbers always work.
   An extra stage sits on top of a core one: the application has status "interview" and board_stage "phone_screen".
   (The field "stage" belongs to the command line tools: never write it here.) */
const COLORS={orange:"--warn",blue:"--a",indigo:"--vio",green:"--ok",red:"--bad",gray:"--idle",purple:"--pur",teal:"--teal",pink:"--pink"};
const CORE=["shortlisted","tailored","applied","interview","offer","rejected","dropped","closed","skipped"];
const CLOSED=new Set(["rejected","dropped","closed","skipped"]);
const SENT=new Set(["applied","interview","offer","rejected"]);
const STAGES=[],COLS=[],LABEL={};
/* COLS = the board columns: k key, l name, c colour variable, cn colour name, has = statuses in it, drop = key to move a card to,
   base = the core status of an extra stage (empty for core stages), off = hidden on the board. LABEL = key to name. */
function syncStages(){const list=(cfg("pipeline").columns||[]).filter(c=>c&&c.k&&(CORE.includes(c.k)||CORE.includes(c.base)));
  CORE.slice(0,6).concat("closed").forEach(k=>{if(!list.some(c=>c.k===k)){const d=(AJDEF.config.pipeline.columns||[]).find(c=>c.k===k);if(d)list.push(d)}});
  const name=c=>String(c.l||"").trim()||c.k;const colr=c=>COLORS[c.c]?c.c:"gray";
  COLS.splice(0,COLS.length,...list.map(c=>({k:c.k,l:name(c),c:COLORS[colr(c)],cn:colr(c),has:c.base?[c.base]:c.k==="closed"?["closed","dropped","skipped"]:[c.k],drop:c.k,base:c.base||"",off:c.off===true})));
  Object.keys(LABEL).forEach(k=>delete LABEL[k]);Object.assign(LABEL,{dropped:"Dropped",skipped:"Skipped"});COLS.forEach(c=>{LABEL[c.k]=c.l});
  STAGES.splice(0,STAGES.length,...COLS.map(c=>({k:c.k,l:c.l,c:c.c,cn:c.cn})),{k:"dropped",l:"Dropped",c:"--bad",cn:"red"},{k:"skipped",l:"Skipped",c:"--idle",cn:"gray"})}
syncStages();
/* the column an application is in, and its key ("applied", "dropped", or an extra stage such as "phone_screen") */
const colOf=r=>(r.board_stage&&COLS.find(c=>c.k===r.board_stage&&c.base===r.status))||COLS.find(c=>!c.base&&c.has.includes(r.status))||COLS[0];
const stageKey=r=>{const c=colOf(r);return c.base?c.k:(r.status||"shortlisted")};
const colorOf=k=>(STAGES.find(s=>s.k===k)||{cn:"gray"}).cn;
/* extra fields the person added in Customize > Fields: [{k,l,type:"text|number|date|link|yesno|choice",opts:[]}], values in application.custom[k] */
const FIELDS=()=>(cfg("pipeline").fields||[]).filter(f=>f&&f.k&&f.l);
const followDays=()=>Math.max(1,Math.min(60,+cfg("pipeline").follow_days||7));
const $=id=>document.getElementById(id);
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pad=n=>String(n).padStart(2,"0");
const iso=d=>`${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}`;
const TODAY=new Date();TODAY.setHours(0,0,0,0);const T=iso(TODAY);
const addDays=(s,n)=>{const d=new Date(s+"T00:00:00");d.setDate(d.getDate()+n);return iso(d)};
const daysBetween=(a,b)=>Math.round((new Date(b+"T00:00:00")-new Date(a+"T00:00:00"))/864e5);
const fmt=d=>{if(!d)return"—";const t=new Date(String(d).slice(0,10)+"T00:00:00");return isNaN(t)?esc(d):t.toLocaleDateString("en-IE",{day:"numeric",month:"short"})};
const fmtDT=d=>{if(!d)return"—";const t=new Date(d);return isNaN(t)?esc(d):t.toLocaleString("en-IE",{weekday:"short",day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"})};
const srcGroup=s=>{s=(s||"").toLowerCase();if(s.includes("linkedin"))return"LinkedIn";if(s.includes("indeed"))return"Indeed";if(s.includes("irishjobs")||s.includes("jobs.ie"))return"IrishJobs / Jobs.ie";if(!s)return"Not set";return"Company site"};
/* the kind of a job by its title, for the filter on Applications and for Analytics: the first that fits */
const TYPES=[["Sales",/\b[sb]dr\b|\bsales\b|account (executive|manager)|business development/],["Marketing",/\bmarketing|\bmarketer|campaign|social media|\bbrand|\bcontent\b|\bgrowth\b|\bseo\b/],
  ["Health and care",/\bnurs(e|es|ing)\b|(?<!customer )(?<!client )\bcare\b|carer|caregiver|clinic|health(?! (and|&) safety)|medic|pharma|therap|social work|support worker|midwi|\bdent(al|ist)/],
  ["Customer service",/customer|client (service|support|success|relation|care)|\bsupport (agent|advis|represent|specialist|associate|team)|(call|contact) cent|help ?desk/],
  ["Tech and data",/engineer|developer|software|devops|\bdata\b(?! entry)|\bit\b|\bqa\b|cloud|cyber|programmer/],["Teaching",/teach|tutor|lectur|school|nursery|childcare|early years/],
  ["Hospitality",/\bcook\b|chef|kitchen|barista|hotel|waiter|waitress|housekeep|catering/],["Trades and logistics",/weld|electric|plumb|carpent|mechanic|machin|fabricat|driver|warehouse|technician|courier|forklift/],
  ["Finance",/account|financ|payroll|audit|bookkeep/],["Shops",/retail|\bshop\b|\bstore\b|supermarket|cashier/],["Office and people",/office|assistant|admin|coordinator|reception|secretar|data entry|\bhr\b|human resources|recruit/]];
const roleType=r=>{const t=(r||"").toLowerCase(),x=TYPES.find(x=>x[1].test(t));return x?x[0]:"Other"};
const HUES=[152,200,28,265,340,210,95,10,300,180];
const avatar=(name,sm)=>{const n=(name||"?").replace(/[^A-Za-z0-9 &]/g,"").trim();const w=n.split(/\s+/).filter(Boolean);const ini=((w[0]||"?")[0]+((w[1]||"")[0]||"")).toUpperCase();let h=0;for(const ch of n)h=(h*31+ch.charCodeAt(0))>>>0;return `<span class="av${sm?" sm":""}" style="background:hsl(${HUES[h%HUES.length]} 42% 32%)" aria-hidden="true">${esc(ini)}</span>`};
const followDue=r=>{if(r.status!=="applied"||!r.date)return null;if(r.email_tone==="positive"||r.email_tone==="negative")return null;return r.follow_up||addDays(r.date,followDays())};
const isDue=r=>{const f=followDue(r);return f&&f<=T&&!r.followed_up};
const fitBar=f=>f==null||f===""?"":`<span class="fitbar"><i><b style="width:${Math.max(0,Math.min(100,+f))}%"></b></i>${Math.round(+f)}</span>`;
/* pill("applied") for a status or an extra stage; pillOf(application) picks the right one */
const pill=s=>`<span class="pill p-${esc(s)}" data-c="${colorOf(s)}">${esc(LABEL[s]||s)}</span>`;
const pillOf=r=>pill(stageKey(r));
const safeUrl=u=>{u=String(u||"").trim();return /^https:\/\//i.test(u)?u:""};
const nowISO=()=>new Date().toISOString();
/* a document as it comes from the database. Other programs write there too, so text is made text and a time in milliseconds a date, once, here */
const IN_TEXT=["name","company","role","location","source","link","status","board_stage","notes","note","email","phone","person","contact_name","contact_email","email_tone","email_summary","resume","md","jd","letter","summary","text","result","subject","title"];
const IN_DAY=["date","follow_up","email_date","offer_deadline","last_contact","start","end"],IN_TIME=["created","updated","iv_when","started","finished","ended","ts","at"];
/* a day that does not exist (31 February) becomes the last day of its month: browsers disagree on what it means */
const realDay=v=>{const m=/^(\d{4}-(\d\d))-(\d\d)$/.exec(v),y=m&&+v.slice(0,4),last=m&&+m[2]>0&&+m[2]<13?new Date(Date.UTC(y<100?2000:y,+m[2],0)).getUTCDate():31;return m&&+m[3]>last?m[1]+"-"+last:v};
function docIn(d){for(const k of IN_TEXT){const v=d[k];if(v!=null&&typeof v!=="string")d[k]=Array.isArray(v)?v.filter(x=>x!=null&&typeof x!=="object").join(", "):typeof v==="object"?"":String(v)}
  for(const k of IN_DAY.concat(IN_TIME))if(typeof d[k]==="number"){const t=new Date(d[k]);d[k]=isNaN(t)?null:IN_DAY.includes(k)?t.toISOString().slice(0,10):t.toISOString()}
  for(const k of IN_DAY)if(typeof d[k]==="string")d[k]=realDay(d[k]);return d}
const cap1=s=>{s=String(s||"");return s?s[0].toUpperCase()+s.slice(1):""};
/* activity log: application.activity[] = {type, from, to, at, note}; older docs simply have no array */
const actList=r=>Array.isArray(r&&r.activity)?r.activity.filter(a=>a&&typeof a==="object"):[];
const withAct=(r,entry)=>[...actList(r),{type:"note",from:null,to:null,note:"",...entry,at:nowISO()}].slice(-300);
function lastAct(r){let m="";actList(r).forEach(a=>{if(a.at&&String(a.at)>m)m=String(a.at)});[r.email_date,r.date,r.updated,r.created].forEach(x=>{if(x&&String(x)>m)m=String(x)});return m}
const appDay=r=>r.date||String(r.created||"").slice(0,10)||lastAct(r).slice(0,10);
/* follow-up task date: an explicit follow_up wins; applied jobs without a reply get applied + the days set in Customize (7) */
function taskDue(r){if(r.followed_up||CLOSED.has(r.status))return null;if(r.follow_up)return String(r.follow_up).slice(0,10);if(r.status==="applied"&&r.date&&r.email_tone!=="positive"&&r.email_tone!=="negative")return addDays(r.date,followDays());return null}
/* what to save when an application moves to a stage (core status or extra stage) */
function stagePatch(r,key,note){const x=COLS.find(c=>c.k===key&&c.base),status=x?x.base:key;const p={status,updated:nowISO()};if(x||r.board_stage)p.board_stage=x?key:null;
  p.activity=withAct(r,{type:"status",from:r.status||"shortlisted",to:status,...(r.board_stage?{from_stage:r.board_stage}:{}),...(x?{stage:key}:{}),note:note||""});
  if(SENT.has(status)&&!r.date){p.date=T;if(status==="applied"&&!r.follow_up)p.follow_up=addDays(T,followDays())}return p}
/* the stage names in one activity entry: extra stage first, else the status */
const actFrom=a=>LABEL[a.from_stage]||LABEL[a.from]||a.from||"",actTo=a=>LABEL[a.stage]||LABEL[a.to]||a.to||"";
const store={get(k,d){try{const v=localStorage.getItem(k);return v==null?d:JSON.parse(v)}catch(e){return d}},set(k,v){try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}}};

/* live data from the database (filled by 90_boot.js) and the connections of this page */
let rows=[],contacts=[],resumes=[],requests=[],settings={weekly_target:15};
let dbRef=null,mcp=null;
/* runs when the database is connected, and again when another person is opened (then the old listeners are already stopped):
   onDb(db=>db.collection("inspirations").onSnapshot(...)) */
const DBF=[];const onDb=fn=>{DBF.push(fn);if(dbRef)fn(dbRef)};
/* one weekly goal everywhere: the saved Schedule's weekly_target when set, else settings/prefs.weekly_target */
function goalTarget(){let w=null;try{w=window.ajSchedWeekly?window.ajSchedWeekly():null}catch(e){}return +w||+settings.weekly_target||15}
let col=null,ccol=null,sdoc=null,sample=null,downloads=null,openId=null;
let ui=Object.assign({view:"dash",mode:"board",type:"All",kf:"",calM:null,calSel:T},store.get("jh-ui-v9",{}));
const FBLANK={q:"",status:"",company:"",loc:"",cc:"",way:"",src:"",type:"",fit:"",from:"",to:"",flag:"",sort:"date_desc"};
ui.f=Object.assign({},FBLANK,ui.f&&typeof ui.f==="object"?ui.f:{});
if(ui.kf){ui.f.status=ui.kf==="sent"?"_sent":ui.kf;ui.kf=""}if(ui.type&&ui.type!=="All"){ui.f.type=ui.type;ui.type="All"}
const saveUI=()=>store.set("jh-ui-v9",ui);
const upd=(id,data)=>col&&col.doc(id).update(data).catch(e=>{noteDenied(e);toast("Couldn't save: "+(e.message||e.code||"try again"))});
/* view-only people (claude.use("user") says they can't write, or a write is refused): no drag, no stage bar, form locked */
let canEdit=true;
const isDeniedErr=e=>{const c=String(e&&e.code||"").toLowerCase(),m=String(e&&e.message||"");return /permission|denied|forbidden|not_granted|unauthori[sz]ed|read.?only/.test(c)||/permission|denied|forbidden|not allowed|read.?only/i.test(m)};
function setReadOnly(){if(!canEdit)return;canEdit=false;document.documentElement.classList.add("aj-ro");try{renderAll()}catch(x){}if(openId)try{openDrawer(openId)}catch(x){}}
function noteDenied(e){if(isDeniedErr(e))setReadOnly()}
const roMsg=()=>toast("View only: your account can't change applications");


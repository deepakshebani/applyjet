/* ---------- the assistant: a chat that knows what is on the dashboard and can do things in it ----------
   openAssistant()                  opens it
   openAssistant("question")        opens it and asks; openAssistant("question",false) only puts the question in the box
   The round button is on every screen. cfg("layout").assistant===false hides it; Ctrl+J and openAssistant() still work.
   How it talks is the prompt "assistant" in Customize. What it may do, and the form of its answer, are in this file: it answers in plain
   words and may add one line  @@DO [{"do":"stage",...}].  Every step is checked and done here, and only what really happened is shown,
   with Undo. It can't delete, send, apply or sign in: for those it opens the right place.
   The chat stays in this browser tab only (sessionStorage aj-chat). ---------- */
(()=>{
const H=$("edgeH"),P=$("edgeP"),SCRIM=$("edgeScrim"),BOX=$("edgeMsgs"),IN=$("edgeIn"),GO=$("edgeGo"),SUG=$("edgeSug");
const phone=matchMedia("(max-width:860px)");
/* an error with a reason in plain words; go = a step that opens the right place instead */
const no=(t,go,l)=>Object.assign(new Error(t),{plain:true,go,l});
const why=e=>e&&e.plain?e.message:isDeniedErr(e)?"your account can only look":String(e&&(e.message||e.code)||"try again");
const cut=(s,n)=>{s=String(s??"").replace(/\s+/g," ").trim();return s.length>n?s.slice(0,n-1)+"…":s};
const title=r=>[r.company,r.role].filter(Boolean).join(", ")||"No name";

/* ---------- 1 what it knows: the data of this page in short form ---------- */
/* a1 = an application, r1 = a resume: short names for the AI. The person never sees them */
const REF={a:new Map(),r:new Map()};
const ref=(k,id)=>{const m=REF[k];if(!m.has(id))m.set(id,k+(m.size+1));return m.get(id)};
function byRef(k,v){const list=k==="a"?rows:resumes,what=k==="a"?"application":"resume";v=String(v??"").trim();const id=([...REF[k]].find(x=>x[1]===v)||[v])[0],hit=list.find(x=>x.id===id);if(hit)return hit;
  const l=list.filter(x=>v&&String(x.company||"").trim().toLowerCase()===v.toLowerCase());if(l.length===1)return l[0];throw no(l.length?`there is more than one ${what} at ${v}`:`I couldn't find that ${what}`)}
const appLine=r=>[ref("a",r.id),r.company,r.role,LABEL[stageKey(r)]||r.status,r.date&&(SENT.has(r.status)?"applied ":"dated ")+r.date,taskDue(r)&&"follow up "+taskDue(r)+(taskDue(r)<=T?" (due)":""),r.followed_up&&"followed up",r.fit&&"fit "+r.fit,r.location,r.source,r.email_date&&`reply ${r.email_date}${r.email_tone?" "+r.email_tone:""}: ${cut(r.email_summary,90)}`,r.client&&r.client!=="me"&&"for client "+r.client].filter(Boolean).join(" | ");
const resLine=r=>[ref("r",r.id),r.company,r.role,r.score&&"score "+r.score,r.status,r.jd?"job ad saved":"no job ad",r.updated&&String(r.updated).slice(0,10)].filter(Boolean).join(" | ");
const STOP=new Set("the and for with what which who when how are any all job jobs resume resumes application applications apply applied today should could would have has this that them they from about into show open next make please my you your".split(" "));
const asks=q=>{const w=(String(q).toLowerCase().match(/[\p{L}\p{N}][\p{L}\p{N}&.+'-]{2,}/gu)||[]).filter(x=>!STOP.has(x));return(...t)=>{const s=t.join(" ").toLowerCase();return w.some(x=>s.includes(x))}};
/* the applications that matter for this question: the open one, the ones it names, then what needs a hand */
function pick(q,max){const hit=asks(q),old=addDays(T,-21),W={offer:420,interview:400,tailored:200,shortlisted:120,applied:100};
  return rows.map(r=>[(r.id===openId?1000:0)+(hit(r.company,r.role)?500:0)+(W[r.status]||0)+(taskDue(r)&&taskDue(r)<=T?250:0)+(r.email_date>=old?150:0)+(+r.fit||0)/10,lastAct(r),r]).sort((a,b)=>b[0]-a[0]||String(b[1]).localeCompare(String(a[1]))).slice(0,max).map(x=>x[2])}
function openNow(){const out=["Screen: "+screenName(ui.view)+(tabsOf(ui.view).length?", tab "+tabOf(ui.view):"")+(ui.view==="set"&&(ui.cust||{}).id?", part "+ui.cust.id:"")];
  const r=openId&&rows.find(x=>x.id===openId);
  if(r){out.push("Open application: "+appLine(r));Object.entries(r).forEach(([k,v])=>{if(!["id","activity","company","role","status"].includes(k)&&v!=null&&v!==""&&typeof v!=="object")out.push(`  ${k}: ${cut(v,400)}`)});actList(r).slice(-8).forEach(a=>out.push(`  ${String(a.at||"").slice(0,10)} ${a.type}${actTo(a)?" to "+actTo(a):""}${a.note?": "+cut(a.note,200):""}`))}
  const c=ui.view==="res"&&resSel&&resumes.find(x=>x.id===resSel);
  if(c){let s="";try{if(c.jd)s=" | ATS Hound score now "+hound(qrCvText(c.md),c.jd,c.jd_title||c.role).overall}catch(e){}out.push("Open resume: "+resLine(c)+s,"Its text: "+cut(String(c.md||"").split("## Key Optimizations")[0],1800))}
  return out.join("\n")}
function numbers(){const n={};rows.forEach(r=>{const l=LABEL[stageKey(r)]||r.status||"?";n[l]=(n[l]||0)+1});const out=[`${rows.length} applications: `+Object.entries(n).map(([k,v])=>k+" "+v).join(", ")];
  try{const w=AJD.range("this_week"),S=AJD.sched()||{},sent=rows.filter(r=>r.date&&SENT.has(r.status)),by=f=>{const m={};sent.forEach(r=>{const k=f(r),x=m[k]=m[k]||[0,0];x[0]++;if(AJD.replied(r))x[1]++});return Object.entries(m).sort((a,b)=>b[1][0]-a[1][0]).slice(0,6).map(([k,x])=>`${k} ${x[1]} of ${x[0]}`).join(", ")};
    out.push(`Applied this week ${sent.filter(r=>AJD.inR(r.date,w)).length}, weekly goal ${goalTarget()}. Applied today ${sent.filter(r=>r.date===T).length}, daily goal ${S.daily_target||"not set"}`,"Replies by source: "+by(r=>srcGroup(r.source)),"Replies by kind of job: "+by(r=>roleType(r.role)))}catch(e){}return out.join("\n")}
function runner(){const c=cloudState(),n=ctlNow().run_now,wait=requests.filter(r=>r.status==="pending"),S=(()=>{try{return AJD.sched()}catch(e){return null}})();
  return[c.text,n&&n.mode?`A run is waiting for the next check, ${nextCheckTxt()}`:"",S?`Schedule: ${S.enabled?"on":"off"}, ${(S.days||[]).join(" ")}, ${(S.slots||[]).map(s=>s.start+" to "+s.end).join(" and ")}, at most ${S.max_per_run} jobs a run, fit ${S.min_fit} or more, ${S.mode==="auto_submit"?"sends after every check passes":"prepares and waits for an OK"}`:"",
    "Last runs: "+([...cloudRuns].sort((a,b)=>String(b.started).localeCompare(String(a.started))).slice(0,4).map(r=>`${String(r.started).slice(0,16).replace("T"," ")} ${r.ok===false?"problem: ":""}${cut(r.summary,220)}`).join(" / ")||"none"),"Waiting requests: "+(wait.slice(0,8).map(r=>cut(r.text,110)).join(" / ")||"none")].filter(Boolean).join("\n")}
const agentsTxt=()=>{const W={work:"working now",bad:"has a problem",ok:"fine",none:"never ran",off:"switched off"};return AGENTS.map(a=>{const r=agStats(a.id).last;return`${a.id} = ${a.name}: ${W[agState(a.id)]}${r?`, last run ${agWhen(r.ended||r.started)}: ${cut(r.summary||r.step||r.status,110)}`:""}`}).concat(agProblems().slice(0,10).map(p=>`Problem of ${p.agent}: ${cut(p.msg,200)}${p.fix?" Fix: "+cut(p.fix,160):""}`)).join("\n")};
function gist(q){const paste=aiMode()==="paste",hit=asks(q),apps=pick(q,paste?40:90),res=[...resumes].map(r=>[hit(r.company,r.role)?1:0,String(r.updated||r.created||""),r]).sort((a,b)=>b[0]-a[0]||b[1].localeCompare(a[1])).slice(0,paste?10:20).map(x=>x[2]);
  const ppl=[...contacts].map(c=>[hit(c.name,c.company)?1:0,String(c.last_contact||c.created||""),c]).sort((a,b)=>b[0]-a[0]||b[1].localeCompare(a[1])).slice(0,12).map(x=>x[2]);
  return{today:`${T}, ${new Date().toLocaleDateString("en-IE",{weekday:"long"})}`+(dbRef?canEdit?"":". This person can only look: nothing can be changed.":". No saved data is loaded in this view: nothing can be changed."),
    on_the_screen:openNow(),numbers:numbers(),applications:(rows.length>apps.length?`The ${apps.length} of ${rows.length} that matter most now\n`:"")+(apps.map(appLine).join("\n")||"none"),resumes:res.map(resLine).join("\n")||"none",
    people:ppl.map(c=>[c.name,c.role,c.company,c.last_contact&&"last contact "+String(c.last_contact).slice(0,10)].filter(Boolean).join(" | ")).join("\n")||"none",runs:runner(),agents:agentsTxt()}}

/* ---------- 2 what it may change: settings. n = [from,to,step], v = the choices, at = [settings part, path...] ---------- */
const FONTS=["Calibri","Arial","Georgia","Cambria","Garamond","Helvetica","Times New Roman","Verdana"],same=l=>Object.fromEntries(l.map(x=>[x,x]));
const SETS=()=>({
  text_size:{l:"Text size",at:["look","text"],v:{s:"small",m:"normal",l:"large"}},
  theme:{l:"Light or dark",v:{light:"light",dark:"dark",auto:"same as the device"}},
  colour:{l:"Colour",at:["look","accent"],v:{forest:"blue",ocean:"indigo",plum:"purple",ember:"orange",teal:"teal"},hex:true},
  surface:{l:"Menu look",at:["look","surface"],v:{glass:"glass",classic:"solid"}},
  spacing:{l:"Spacing on the screen",at:["look","density"],v:{cosy:"cosy",compact:"compact"}},
  first_screen:{l:"First screen",at:["layout","start"],v:{last:"the last one used",...Object.fromEntries(screens().map(s=>[s.id,s.name]))}},
  assistant_button:{l:"Assistant button",at:["layout","assistant"],on:["shown","hidden"]},
  goal_week:{l:"Weekly goal",n:[1,150,1]},goal_day:{l:"Daily goal",n:[1,30,1]},
  follow_up_days:{l:"Days until a follow-up",at:["pipeline","follow_days"],n:[1,60,1]},
  resume_template:{l:"Resume template",at:["resume","template"],v:same(["classic","modern","compact"])},
  resume_font:{l:"Resume font",at:["resume","font"],v:same(FONTS)},
  resume_page:{l:"Resume page size",at:["resume","page"],v:{auto:"by country",A4:"A4",Letter:"US Letter"}},
  resume_space:{l:"Space in the resume",at:["resume","space"],v:same(["tight","normal","airy"])},
  resume_name_place:{l:"Place of the name",at:["resume","name_align"],v:same(["left","center"])},
  resume_headings_in_capitals:{l:"Resume headings in capitals",at:["resume","heading_caps"],on:["on","off"]},
  resume_line_under_headings:{l:"Line under resume headings",at:["resume","heading_line"],on:["on","off"]},
  resume_heading_colour:{l:"Resume heading colour",at:["resume","color"],hex:"000000"},
  ...Object.fromEntries([["name",12,36],["contact",7,14],["heading",8,20],["job",8,16],["company",8,16],["body",8,14]].map(([k,a,b])=>["resume_size_"+k,{l:"Resume text size, "+k,at:["resume","size",k],n:[a,b,.5],u:" pt"}])),
  ...Object.fromEntries([["top","top and bottom"],["side","left and right"]].map(([k,l])=>["resume_margin_"+k,{l:"Resume margin "+l,at:["resume","margin",k],n:[.5,4,.1],u:" cm"}])),
  resume_max_pages:{l:"Longest resume",at:["resume","limits","pages"],n:[1,5,1],u:" pages"},
  resume_lowest_score:{l:"Lowest ATS score",at:["resume","limits","ats"],n:[50,100,1],u:"%"},
  resume_wanted_score:{l:"ATS score to aim for",at:["resume","limits","aim"],n:[50,100,1],u:"%"}});
const nowAt=(sp,name)=>name==="theme"?store.get("jh-theme","")||"auto":name==="goal_week"?goalTarget():name==="goal_day"?+(AJD.sched()||{}).daily_target||0:sp.at.slice(1).reduce((o,k)=>o==null?undefined:o[k],cfg(sp.at[0]));
const word=(sp,v)=>sp.on?sp.on[v===false?1:0]:sp.v&&sp.v[v]?sp.v[v]:sp.hex&&(v==="custom"||!sp.v)?v==="custom"?"your own colour "+(cfg("look").hex||""):"#"+String(v).replace("#",""):v+(sp.u||"");
/* the value the AI gave, made clean, or a reason why not */
function clean(sp,v){const s=String(v??"").trim(),low=s.toLowerCase(),hex=/^#?([0-9a-f]{6})$/i.exec(s);
  if(sp.hex&&hex)return sp.v?{accent:"custom",hex:"#"+hex[1].toLowerCase()}:hex[1].toUpperCase();
  if(sp.v){const k=Object.keys(sp.v).find(k=>k.toLowerCase()===low||String(sp.v[k]).toLowerCase()===low);if(k===undefined)throw no(`${sp.l} can be ${Object.values(sp.v).join(", ")}`);return k}
  if(sp.on){if(/^(true|on|yes|1|show|shown)$/.test(low))return true;if(/^(false|off|no|0|hide|hidden)$/.test(low))return false;throw no(`${sp.l} can be ${sp.on.join(" or ")}`)}
  if(sp.hex)throw no(`${sp.l} needs a colour`);
  const[a,b,by]=sp.n,n=+s.replace(/[^\d.-]/g,"");if(!s||isNaN(n)||n<a||n>b)throw no(`${sp.l} can be ${a} to ${b}${sp.u||""}`);return+(Math.round(n/by)*by).toFixed(2)}
const nest=(path,v)=>path.reduceRight((o,k)=>({[k]:o}),v);
/* the patch that puts back what was there: null = the default */
const backOf=(patch,raw)=>Object.fromEntries(Object.entries(patch).map(([k,v])=>[k,cfgIsObj(v)?backOf(v,(raw||{})[k]):raw&&raw[k]!==undefined?cfgClone(raw[k]):null]));
async function put(part,patch,t){if(!canEdit)throw no("your account can only look");const undo={cfg:part,patch:backOf(patch,cfgRaw[part])};if(!await cfgSet(part,patch))throw no("it couldn't be saved");return{t:t+(cfgCol?"":" (on this device)"),undo}}
async function goal(name,n){need();const day=name==="goal_day",key=day?"daily_target":"weekly_target",own=window.ajSchedWeekly&&window.ajSchedWeekly();
  if(!day&&!own){const old=goalTarget(),d=await sdoc.get();await(d.exists?sdoc.update({weekly_target:n}):sdoc.set({weekly_target:n}));settings={...settings,weekly_target:n};renderAll();return old}
  const at=dbRef.doc("settings/schedule"),d=await at.get();if(!d.exists)throw no("there is no saved schedule yet",{do:"open",screen:"sched",tab:"plan"},"Open "+screenName("sched"));await at.update({[key]:n,updated:nowISO(),updated_by:"dashboard (assistant)"});return+d.data()[key]||0}
async function setOne(name,value){name=String(name||"");const[kind,id]=name.split("."),sp=SETS()[name];
  if(kind==="screen_name"||kind==="screen_shown"){const s=screens(true).find(x=>x.id===id);if(!s)throw no("I don't know that screen");
    if(kind==="screen_name"){const v=cut(value,24);return put("layout",{names:{[id]:v&&v!==s.l?v:null}},`${s.name} is now called ${v||s.l}`)}
    if(s.lock)throw no(`${s.name} can't be hidden`);const on=clean({l:s.name,on:["shown","hidden"]},value),h=new Set(cfg("layout").hidden||[]);if(on===!h.has(id))return{t:`${s.name} is already ${on?"shown":"hidden"}`};on?h.delete(id):h.add(id);return put("layout",{hidden:[...h]},`${s.name}: ${on?"shown":"hidden"}`)}
  if(kind==="stage_name"){const l=cfgClone(cfg("pipeline").columns)||[],c=l.find(x=>x.k===id),v=cut(value,28);if(!c||!v)throw no("I don't know that stage");const was=c.l;c.l=v;return put("pipeline",{columns:l},`The stage ${was} is now called ${v}`)}
  if(!sp)throw no("I can't change that from here",{do:"customize",part:""},"Open "+screenName("set"));
  const v=clean(sp,value),cur=nowAt(sp,name);if(!cfgIsObj(v)&&(sp.on?v===(cur!==false):String(v)===String(cur)))return{t:`${sp.l} is already ${word(sp,v)}`};
  if(name==="theme"){const old=store.get("jh-theme","");store.set("jh-theme",v==="auto"?"":v);applyLook();return{t:`${sp.l}: ${word(sp,v)}`,undo:{theme:old}}}
  if(kind==="goal_week"||kind==="goal_day"){const old=await goal(name,v);return{t:`${sp.l}: ${v} applications`,undo:old?{goal:name,n:old}:null}}
  return put(sp.at[0],cfgIsObj(v)?v:nest(sp.at.slice(1),sp.on&&name==="assistant_button"&&v?null:v),`${sp.l}: ${cfgIsObj(v)?v.hex:word(sp,v)}`)}

/* ---------- 3 what it may do ---------- */
const need=()=>{if(!dbRef)throw no("open ApplyJet on claude.ai, signed in, to save changes");if(!canEdit)throw no("your account can only look")};
const stageOf=v=>{const s=String(v||"").trim().toLowerCase(),x=STAGES.find(x=>x.k===s)||STAGES.find(x=>x.l.toLowerCase()===s);if(!x)throw no(`there is no stage called ${cut(v,40)||"that"}`);return x};
const dayOf=v=>{const s=String(v||"").slice(0,10);if(!/^\d{4}-\d\d-\d\d$/.test(s)||iso(new Date(s+"T00:00:00"))!==s)throw no("I need a date for that");return s};
const drawApp=id=>{renderAll();if(openId===id&&$("drawer").classList.contains("on"))openDrawer(id)};
/* save a change of one application; gives back what Undo needs */
async function saveApp(r,patch){need();const was={},is={};Object.keys(patch).forEach(k=>{if(k==="activity")return;was[k]=r[k]===undefined?null:cfgClone(r[k]);if(k!=="updated")is[k]=patch[k]});
  await col.doc(r.id).update(patch);Object.assign(rows.find(x=>x.id===r.id)||r,patch);drawApp(r.id);return{app:r.id,was,is,at:patch.activity[patch.activity.length-1].at}}
const log=(r,entry,more)=>({...more,activity:withAct(r,entry),updated:nowISO()});
/* steps that only open something. shut = the chat closes too, because what opens needs its place */
const PARTS=["profile","look","screens","pipeline","resume","prompts","agents","connections","backup"];
const OPEN={
  open(a){const al=SCREEN_ALIAS[a.screen]||[a.screen,a.tab],s=screens(true).find(x=>x.id===al[0]);if(!s)throw no("I don't know that screen");const tab=al[1];
    return{l:s.name,go:()=>s.id==="board"&&MODES.includes(tab)?goApps(ui.f,tab):show(s.id,tabsOf(s.id).includes(tab)?tab:undefined)}},
  customize(a){const p=CUST.find(x=>x.id===a.part);if(a.part&&!p&&!PARTS.includes(a.part))throw no("I don't know that part of Customize");return{l:screenName("set")+(p?", "+p.l:""),go:()=>custGo(a.part||"",String(a.sub||""))}},
  open_app(a){const r=byRef("a",a.id);return{l:r.company||"the application",id:r.id,go:()=>openDrawer(r.id)}},
  open_resume(a){const r=byRef("r",a.id);return{l:`the resume for ${r.company||"this job"}`,id:r.id,go:()=>{resSel=r.id;resMode="view";resDraft=null;show("res","list");renderResumes()}}},
  open_agent(a){const x=AGENTS.find(x=>x.id===a.id||x.name.toLowerCase()===String(a.id||"").toLowerCase());if(!x)throw no("I don't know that agent");return{l:x.name,go:()=>openAgent(x.id)}},
  filter(a){const f={};if(a.status)f.status=/^_(open|sent)$/.test(a.status)?a.status:stageOf(a.status).k;if(["due","awaiting","week"].includes(a.flag))f.flag=a.flag;if(a.company)f.company=cut(a.company,80);if(a.q)f.q=cut(a.q,80);if(+a.fit)f.fit=String(+a.fit);return{l:screenName("board"),go:()=>goApps(f,"list")}},
  email(a){const r=a.id?byRef("a",a.id):null;return{l:"the email writer",id:r&&r.id,shut:true,go:()=>openOutreach({type:["email","referral","follow_up"].includes(a.type)?a.type:"email",...(r?{company:r.company,role:r.role,link:r.link,appId:r.id}:{}),...(a.name?{contactName:cut(a.name,80)}:{})})}},
  resume(a){const t=String(a.link||a.text||"").trim();return{l:screenName("res"),shut:true,go:()=>{if(phone.matches)resSel=null;show("res","list");renderResumes();const i=$("qrIn");if(!i)return;i.value=t;i.dispatchEvent(new Event("input",{bubbles:true}));i.scrollIntoView({block:"center"});i.focus({preventScroll:true})}}},
  add_form(a){return{l:"the form",shut:true,go:()=>openAdd({company:cut(a.company,120),role:cut(a.role,160),link:safeUrl(a.link),location:cut(a.location,120),source:cut(a.source,80)})}},
  export(){return{l:"Export",go:()=>(typeof openExport==="function"?openExport:AJ.openExport)()}}};
/* steps that change something: {t:"what happened",undo:{...}} */
const CHANGE={
  async stage(a){const r=byRef("a",a.id),s=stageOf(a.to);if(stageKey(r)===s.k)return{t:`${title(r)} is already in ${s.l}`};const p=stagePatch(r,s.k,cut(a.note,500)),undo=await saveApp(r,p);return{t:`${title(r)}: moved to ${s.l}${p.follow_up?", follow up on "+fmt(p.follow_up):""}`,undo}},
  async note(a){const r=byRef("a",a.id),t=String(a.text||"").trim().slice(0,2000);if(!t)throw no("the note is empty");return{t:`Note added to ${title(r)}: ${cut(t,120)}`,undo:await saveApp(r,log(r,{type:"note",note:t}))}},
  async follow_up(a){const r=byRef("a",a.id),d=dayOf(a.date);if(d<T)throw no("that day is in the past");if(CLOSED.has(r.status))throw no(`${title(r)} is closed`);return{t:`${title(r)}: follow up on ${fmt(d)}`,undo:await saveApp(r,log(r,{type:"follow_up_set",note:"Follow up on "+d},{follow_up:d,followed_up:false}))}},
  async followed_up(a){const r=byRef("a",a.id);if(r.followed_up)return{t:`${title(r)} is already marked as followed up`};return{t:`${title(r)}: marked as followed up`,undo:await saveApp(r,log(r,{type:"follow_up",note:"Followed up"},{followed_up:true,followed_up_at:nowISO()}))}},
  async add_app(a){need();const company=cut(a.company,120),role=cut(a.role,160),link=safeUrl(a.link);if(!company||!role)throw no("I need the company and the role",{...a,do:"add_form"},"Open the form");
    const d=findDup(company,role,link);if(d)throw no(`${title(d)} is already here (${LABEL[stageKey(d)]||d.status})`,{do:"open_app",id:d.id},"Open it");
    const s=stageOf(a.stage||"shortlisted"),x=COLS.find(c=>c.k===s.k&&c.base),st=x?x.base:s.k,date=SENT.has(st)?a.date?dayOf(a.date):T:null;
    const doc={company,role,location:cut(a.location,120),status:st,...(x?{board_stage:x.k}:{}),source:cut(a.source,80),date,follow_up:st==="applied"&&date?addDays(date,followDays()):null,link,resume:"",notes:"",created:nowISO(),activity:[{type:"created",from:null,to:st,...(x?{stage:x.k}:{}),note:"Added in ApplyJet",at:nowISO()}]};
    const id=((await col.add(doc))||{}).id;if(id&&!rows.some(r=>r.id===id)){rows.push({id,...doc});renderAll()}return{t:`Added ${title(doc)} (${s.l})`,...(id?{undo:{add:id},go:{do:"open_app",id},l:"Open"}:{})}},
  async run(a){need();const K=RUN_KINDS[a.kind];if(!K)throw no("I don't know that run");const from=nowISO(),old=ctlNow().run_now,had=!K.type||requests.some(r=>r.status==="pending"&&r.type===K.type);
    if(had&&old&&(old.mode==="full"||(K.type&&old.mode==="requests")||old.mode===a.kind))return{t:`${K.l}: already waiting. ${soon()}`};
    if(!await queueRun(a.kind,false))throw no("it couldn't be queued");return{t:`${K.l}: ${low(queuedMsg())}`,undo:{run:old||null,set:(ctlNow().run_now||{}).requested_at||"",type:had?"":K.type,from}}},
  async request(a){need();const text=String(a.text||"").trim().slice(0,2000),ag=AGENTS.find(x=>x.id===a.agent),from=nowISO();if(!text)throw no("there is nothing to ask for");
    if(!await addRequest({type:"custom",text,...(ag?{agent:ag.id}:{})}))throw no("it couldn't be saved");return{t:`${ag?ag.name+": ":""}${ag?low(queuedMsg()):queuedMsg()}. "${cut(text,140)}"`,undo:{type:"custom",text,from}}},
  set:a=>setOne(a.name,a.value),
  async undo(){const m=[...chat].reverse().find(m=>(m.res||[]).some(r=>r.undo));if(!m)throw no("there is nothing left to undo");const n=await undoAll(m);return{t:n===1?"One change undone":n+" changes undone"}}};
const low=s=>s.replace(/^./,c=>c.toLowerCase()),soon=()=>cloudState().ok?"Next check "+nextCheckTxt():"It starts when the cloud runner is back on";

/* ---------- Undo: r.undo says how to put one change back ---------- */
async function putBack(u){
  if(u.cfg){if(!await cfgSet(u.cfg,u.patch))throw no("it couldn't be saved");return}
  if("theme"in u){store.set("jh-theme",u.theme);applyLook();return}
  if(u.goal){await goal(u.goal,u.n);return}
  need();
  if(u.app){const r=rows.find(x=>x.id===u.app);if(!r)throw no("the application is gone");if(Object.keys(u.is).some(k=>!cfgSame(r[k]??null,u.is[k]??null)))throw no("it was changed again after that, so I left it");
    const patch={...u.was,activity:actList(r).filter(a=>a.at!==u.at)};await col.doc(r.id).update(patch);Object.assign(rows.find(x=>x.id===r.id)||r,patch);drawApp(r.id);return}
  if(u.add){const r=rows.find(x=>x.id===u.add);if(!r)return;if(actList(r).length>1||r.updated)throw no("it was changed after that, so I left it");await col.doc(u.add).delete();rows=rows.filter(x=>x.id!==u.add);renderAll();return}
  /* a run or a request: only while nobody has started it */
  const q=u.type&&requests.find(x=>x.status==="pending"&&x.type===u.type&&(!u.text||x.text===u.text)&&String(x.created)>=u.from),cur=ctlNow().run_now,mine=u.set&&cur&&cur.requested_at===u.set;
  if(!q&&!mine)throw no("it has already started");if(q)await dbRef.collection("requests").doc(q.id).delete();if(mine&&!await saveCtl({run_now:u.run}))throw no("it couldn't be saved")}
async function undoAll(m,only){let n=0;for(const r of(m.res||[]).filter((r,j)=>r.undo&&(only==null||j===only)).reverse()){try{await putBack(r.undo);r.undone=true;delete r.undo;delete r.go;delete r.bad;n++}catch(e){noteDenied(e);r.bad=why(e)}}return n}

/* ---------- 4 asking and doing ---------- */
const FORM=()=>`Write the answer first, in plain words and short. No headings, no tables, no em dashes. Use a list with "- " only when it helps.
When the person asks you to do, change or open something in the app, end with one extra line: @@DO and then a JSON list of steps (at most 12). The person never sees that line. Only these steps exist:
{"do":"open","screen":"cal","tab":""}   screens: ${screens(true).map(s=>s.id+" = "+s.name+(tabsOf(s.id).length?" (tabs "+tabsOf(s.id).join(" ")+")":s.id==="board"?" (tabs "+MODES.join(" ")+")":"")+(s.hidden?" (hidden)":"")).join(", ")}
{"do":"customize","part":"resume","sub":""}   parts: ${(CUST.length?CUST.map(p=>p.id+" = "+p.l):PARTS).join(", ")}. sub: an agent as agent.scout, a prompt by its id (${cfgItems("prompt").map(p=>p.id).join(" ")})
{"do":"open_app","id":"a1"}   {"do":"open_resume","id":"r1"}   {"do":"open_agent","id":"scout"}   {"do":"export"}
{"do":"filter","status":"interview","flag":"","company":"","q":"","fit":0}   shows a part of the applications. status: a stage, _open or _sent. flag: due, awaiting or week. fit: at least this
{"do":"stage","id":"a1","to":"interview","note":""}   stages: ${STAGES.map(s=>s.k+" = "+s.l).join(", ")}
{"do":"note","id":"a1","text":"..."}   {"do":"follow_up","id":"a1","date":"2026-12-31"}   {"do":"followed_up","id":"a1"}
{"do":"add_app","company":"...","role":"...","link":"","stage":"shortlisted","date":"","location":"","source":""}   stage applied only when the person has applied
{"do":"run","kind":"find"}   leaves a run for the next check: ${Object.entries(RUN_KINDS).map(([k,v])=>k+" = "+v.l).join(", ")}
{"do":"request","text":"...","agent":""}   leaves any other job for the next run, agent = who should do it
{"do":"email","type":"follow_up","id":"a1","name":""}   opens the email writer. type: email, referral or follow_up. Nothing is sent
{"do":"resume","link":"https://...","text":""}   puts a job link or job ad in the resume builder; the person starts it there
{"do":"set","name":"text_size","value":"l"}   changes a setting. ${Object.entries(SETS()).map(([k,s])=>`${k}: ${s.v?Object.keys(s.v).join(" ")+(s.hex?" or #rrggbb":""):s.on?"on off":s.n?s.n[0]+" to "+s.n[1]:"rrggbb"}, now ${s.on?nowAt(s,k)===false?"off":"on":nowAt(s,k)||"not set"}`).join("; ")}; screen_name.<screen>: a name; screen_shown.<screen>: on off; stage_name.<stage>: a name
{"do":"undo"}   takes back your last change
Rules: use the ids from the data (a1, r1) in steps only, never in the answer. Dates as YYYY-MM-DD. Change only what was asked. If it isn't clear which application is meant, ask and leave out @@DO. Say what you are doing ("I'll move it to Interview"), never that it is done: the app writes under your answer what really happened, with Undo.
You can't delete, send, apply, sign in, or change prompts, facts, connections and keys. Offer to open the right place instead.`;
/* earlier turns, then this question with fresh data. The turns have to alternate and start with the person */
function turns(q){const h=[];chat.slice(0,-2).slice(-12).forEach(m=>{const t=m.me?m.t:[m.t,...(m.res||[]).filter(r=>r.t).map(r=>`[The app: ${r.undone?"undone: ":""}${r.t}]`)].filter(Boolean).join("\n");if(!t||m.err)return;const role=m.me?"user":"assistant",l=h[h.length-1];l&&l.role===role?l.content+="\n"+t:h.push({role,content:t})});
  while(h.length&&h[0].role!=="user")h.shift();if(h.length&&h[h.length-1].role==="user")h.pop();
  h.push({role:"user",content:promptText("assistant",gist(q),{out:FORM()})+"\n\nQUESTION:\n"+q});return h}
const tidy=s=>String(s||"").replace(/\r/g,"").replace(/```[a-z]*\n?/gi,"").replace(/^[ \t]*[—–][ \t]+/gm,"- ").replace(/[ \t]*—[ \t]*|[ \t]+–[ \t]+/g,", ").replace(/\n{3,}/g,"\n\n").trim();
function parse(text){const s=String(text||""),i=s.indexOf("@@DO");if(i<0)return{say:tidy(s),list:[]};let v=null;try{v=aiJson(s.slice(i+4))}catch(e){}return{say:tidy(s.slice(0,i)),list:(Array.isArray(v)?v:[v]).filter(cfgIsObj),bad:v==null}}
/* it says it did something, but nothing was done: tell the person */
const CLAIM=/\bI(?:'ve| have)?(?: just| already)? (?:moved|added|changed|updated|saved|queued|sent|deleted|removed|set|marked|renamed|opened|started|submitted|logged|switched)\b|\b(?:is|are|has been|have been) now (?:moved|added|changed|updated|saved|queued|sent|deleted|removed|renamed|marked|set)\b/i;
/* do the steps one after the other. Something to open: at once on a computer; on a phone only when that was all, else as a button under the answer */
async function doSteps(list,m,now){m.res=[];let first=null;
  for(const a of list.slice(0,12)){let r;try{if(OPEN[a.do]){const g=OPEN[a.do](a);r={go:{...a,...(g.id?{id:g.id}:{})},l:"Open "+g.l};if(!first)first=[r,g]}else if(CHANGE[a.do])r=await CHANGE[a.do](a);else throw no("I can't do that from here")}
    catch(e){noteDenied(e);r={no:true,t:"Not done: "+why(e),go:e.go,l:e.l}}m.res.push(r);draw()}
  if(first&&(now||!phone.matches||(m.res.length===1&&m.t.length<=140))){const[r,g]=first;if(go(g)){r.t="Opened "+g.l;delete r.go}}}
function go(g){if(phone.matches||g.shut)close();try{g.go();return true}catch(e){console.error(e);toast("That didn't open. Try it from the menu");return false}}
let chat=[],busy=null;
async function ask(q){q=String(q||"").trim();if(!q||busy)return;if(!sample&&!/^https:\/\/\S+$/i.test(q)){IN.value=q;grow();draw();return}
  IN.value="";grow();free=false;const m={t:"",wait:true};chat.push({me:true,t:q},m);const ctl=busy=new AbortController();draw();
  try{if(/^https:\/\/\S+$/i.test(q)){m.t="The link is in the box on "+screenName("res")+". Start it there.";m.wait=false;await doSteps([{do:"resume",link:q}],m,true)}
    else{const r=await sample(turns(q),{modelTier:"default",cache:false,signal:ctl.signal,onText:({text})=>{if(busy===ctl)stream(m,text)}});if(busy!==ctl)return;
      const p=parse(r.text);m.t=p.say||(p.list.length?"":"I have no answer to that. Try it in other words.");m.wait=false;m.cut=!!r.truncated;if(p.list.length)await doSteps(p.list,m);
      if(p.bad||(!p.list.length&&CLAIM.test(m.t)))m.res=[{no:true,t:"Nothing was changed. Ask me again if something should change."}]}}
  catch(e){if(busy!==ctl)return;m.wait=false;if(e&&e.code==="cancelled")m.t=m.t||"Stopped.";else{m.t=aiErr(e);m.err=true}}
  if(busy===ctl)busy=null;keep();draw();if(!isOpen()&&!m.err&&!(m.res||[]).some(r=>/^Opened/.test(r.t||"")))fresh(true)}
function stop(){if(!busy)return;const c=busy,m=chat[chat.length-1];busy=null;c.abort();if(m&&m.wait){m.wait=false;m.t=m.t?m.t+"\n\nStopped.":"Stopped."}keep();draw()}

/* ---------- 5 drawing the chat ---------- */
/* the answer as HTML: paragraphs, lists, bold and links. Every piece goes through esc() first */
function html(t){const inl=s=>esc(s).replace(/\*\*(.+?)\*\*/g,"<b>$1</b>").replace(/\[([^\]]+)\]\((https:\/\/[^\s)]+)\)|https:\/\/(?:(?!&(?:quot|#39|[lg]t);)[^\s<])+/g,(m,l,u)=>{let end="";if(!u)m=m.replace(/[.,;:!?)]+$/,x=>{end=x;return""});const url=safeUrl((u||m).replace(/&amp;/g,"&"));return url?`<a href="${esc(url)}" target="_blank" rel="noopener">${l||esc(cut(url.replace(/^https:\/\/(www\.)?/,""),46))}</a>${end}`:m+end});
  const out=[];let li=null,p=[];const endP=()=>{if(p.length)out.push(`<p>${p.join("<br>")}</p>`);p=[]},endL=()=>{if(li)out.push(`<${li.tag}>${li.x.join("")}</${li.tag}>`);li=null},item=(tag,h)=>{endP();if(!li||li.tag!==tag){endL();li={tag,x:[]}}li.x.push(h)};
  String(t).split("\n").forEach(l=>{const s=l.trim();let m;if(!s)return endP();if(m=s.match(/^[-*•]\s+(.+)/))return item("ul",`<li>${inl(m[1])}</li>`);if(m=s.match(/^(\d{1,3})[.)]\s+(.+)/))return item("ol",`<li value="${m[1]}">${inl(m[2])}</li>`);
    endL();m=s.match(/^#{1,6}\s+(.+)/);p.push(m?`<b>${inl(m[1])}</b>`:inl(s))});endP();endL();return out.join("")}
const mark=(c,i)=>`<span class="agm" data-c="${c}" aria-hidden="true">${i==="!"?i:ico(i)}</span>`;
const doneRow=(r,i,j)=>{if(!r.t)return`<div class="as-r"><button type="button" class="btn ghost sm" data-act="as-go" data-arg="${i}:${j}">${esc(r.l)}</button></div>`;
  return`<div class="as-r${r.undone?" off":""}">${r.no?mark("orange","!"):mark(r.undone?"gray":"green",r.undone?"i-minus":"i-check")}<span class="as-rt">${esc((r.undone?"Undone: ":"")+r.t)}${r.bad?`<small>Couldn't undo: ${esc(r.bad)}</small>`:""}</span>${r.go?`<button type="button" class="btn ghost sm" data-act="as-go" data-arg="${i}:${j}">${esc(r.l||"Open")}</button>`:""}${r.undo?`<button type="button" class="btn ghost sm" data-act="as-undo" data-arg="${i}:${j}"${canEdit?"":" disabled"}>Undo</button>`:""}</div>`};
function msg(m,i){if(m.me)return`<div class="as-me"><span class="ag-visually-hidden">You: </span>${esc(m.t)}</div>`;const n=(m.res||[]).filter(r=>r.undo).length;
  return`<div class="as-ans">${m.wait&&!m.t?`<div class="as-bot as-wait"><span class="ag-visually-hidden">Working on it</span><i></i><i></i><i></i></div>`:m.t?`<div class="as-bot">${html(m.t)}${m.cut?`<p class="sub">The answer was cut off here. Ask me to go on.</p>`:""}</div>`:""}
    ${(m.res||[]).length?`<div class="as-res">${m.res.map((r,j)=>doneRow(r,i,j)).join("")}${n>1?`<div class="as-r"><button type="button" class="btn ghost sm" data-act="as-undo" data-arg="${i}:all"${canEdit?"":" disabled"}>Undo all ${n}</button></div>`:""}</div>`:""}
    ${m.err?`<div class="as-r"><button type="button" class="btn ghost sm" data-act="as-again" data-arg="${i}">Try again</button></div>`:!m.wait&&m.t.length>220?`<button type="button" class="as-copy" data-act="as-copy" data-arg="${i}">${ico("i-copy")}Copy</button>`:""}</div>`}
const aiLink=l=>`<button type="button" class="btn ghost sm" data-cust="connections" data-cust-sub="ai">${l}</button>`;
function hello(){const n=pfFirst(),paste=aiMode()==="paste";return`<div class="as-hello"><h3>Hi${n&&n!=="You"?" "+esc(n):""}</h3>${sample?`<p>Ask about your applications, resumes, replies and runs, or tell me what to change. Paste a job link to build a resume.</p>
  <p class="sub">${paste?`You use ${esc(aiName())}. For each question I give you a text to copy there, then you paste the answer back here.`:"Every change can be undone. I never send, apply or delete anything."}</p>${paste?aiLink("Change the AI"):""}`:""}</div>`}
function draw(){redraw(BOX,(chat.length?chat.map(msg).join(""):hello())+(sample?"":`<div class="as-off"><p>${esc(aiOff())}</p>${aiLink("Choose an AI")}</div>`));BOX.setAttribute("aria-busy",String(!!busy));
  IN.disabled=!sample;GO.disabled=!sample;GO.classList.toggle("stop",!!busy);GO.innerHTML=ico(busy?"i-stop":"i-send");GO.setAttribute("aria-label",busy?"Stop":"Send");$("edgeNew").hidden=!chat.length;tips();follow()}
/* while the answer comes in only its own bubble changes */
let sq=0;function stream(m,text){m.t=tidy(String(text).split("@@DO")[0].replace(/@{1,2}(?:D|DO)?$/,""));if(!sq)sq=requestAnimationFrame(()=>{sq=0;const b=[...BOX.querySelectorAll(".as-bot")].pop();if(busy&&b&&m.t&&m===chat[chat.length-1]){b.classList.remove("as-wait");b.innerHTML=html(m.t);follow()}})}
/* follow the answer down, but never past the question: a long answer is read from its start. Scrolling by hand wins */
let free=false;["wheel","touchmove"].forEach(t=>BOX.addEventListener(t,()=>{free=true},{passive:true}));
function follow(){if(free)return;const q=[...BOX.querySelectorAll(".as-me")].pop(),max=BOX.scrollHeight-BOX.clientHeight;BOX.scrollTop=q?Math.min(max,q.offsetTop-12):0}
const grow=()=>{IN.style.height="auto";IN.style.height=Math.min(IN.scrollHeight+2,phone.matches?132:180)+"px"};

/* ---------- 6 suggestions: three at most, they follow the screen. [text on the button, question]; a third value only fills the box ---------- */
const TIPS={
  dash:()=>[["What should I do today?"],["Which follow-ups are due?"],["Did anyone reply?"]],
  board:()=>[["Which ones need attention?","Which of my applications need attention, and why?"],["What should I apply to next?"],["Show my interviews","Show only the applications in the interview stage"]],
  find:()=>[["Find new jobs now"],["Which saved jobs fit me best?"],["Add a job I found","Add this job: ",1]],
  res:()=>[[`Which score below ${cfg("resume").limits.ats}%?`,`Which of my resumes score below ${cfg("resume").limits.ats}%?`],["What is my best resume for sales jobs?"],["Use Arial in my resumes"]],
  out:()=>[["Who should I contact next?"],["Write a referral ask","Open the email writer for a referral ask. Which application is best for it?"],["Which follow-ups are due?"]],
  cal:()=>[["What is coming up this week?"],["Do I have an interview to prepare?"],["Plan a follow-up","Set a follow-up for ",1]],
  sched:()=>[["When is the next run?"],["What did the last run do?"],["Check Gmail now"]],
  ana:()=>[["How is my job hunt going?"],["Which source gets the most replies?"],["Am I on track for my goal?"]],
  agents:()=>[["Is anything wrong?","Is anything wrong with the agents, and how do I fix it?"],["What did the agents do lately?"],["Find new jobs now"]],
  flow:()=>[["How does ApplyJet work?"],["What does it do without me?"],["What can I change?","What can I change in ApplyJet?"]],
  set:()=>[["Make the text bigger"],[isDark()?"Switch to light":"Switch to dark"],["Use Arial in my resumes"]]};
let tipList=[];
function tips(){const r=openId&&$("drawer").classList.contains("on")&&rows.find(x=>x.id===openId);tipList=!sample||busy||IN.value.trim()?[]:r?[["What should I do next here?","What should I do next with this application?"],["Prepare me for the interview","Prepare me for an interview for this job: likely questions and what to say"],["Follow up in 3 days","Set a follow-up for this application in 3 days"]]:(TIPS[ui.view]||TIPS.dash)();
  const h=tipList.slice(0,3).map((s,i)=>`<button type="button" class="as-tip" data-act="as-tip" data-arg="${i}">${esc(s[0])}</button>`).join("");if(SUG._h!==h){SUG._h=h;SUG.innerHTML=h;SUG.scrollLeft=0}}

/* ---------- 7 the window: a full height sheet on a phone, a card in the corner on a computer (the page stays usable) ---------- */
let from=null,still=[];
const isOpen=()=>P.classList.contains("open");
const fresh=on=>{H.classList.toggle("new",on);H.setAttribute("aria-label",on?"Open the assistant, there is a new answer":"Open the assistant")};
function open(){if(isOpen())return;from=document.activeElement;P.inert=false;P.classList.add("open");SCRIM.classList.add("on");H.setAttribute("aria-expanded","true");fresh(false);
  /* on a phone nothing behind the sheet can be reached until it closes */
  if(phone.matches){P.setAttribute("aria-modal","true");still=[...document.body.children].filter(x=>x!==P&&x!==SCRIM&&!x.inert&&!/^(ajSheet|ajScrim|toasts)$/.test(x.id)&&!/^(SCRIPT|STYLE|svg)$/.test(x.tagName));still.forEach(x=>{x.inert=true})}else P.removeAttribute("aria-modal");
  free=false;fit();draw();(phone.matches||IN.disabled?$("edgeT"):IN).focus({preventScroll:true})}
function close(){if(!isOpen())return;const inside=P.contains(document.activeElement);still.forEach(x=>{x.inert=false});still=[];P.classList.remove("open");SCRIM.classList.remove("on");P.inert=true;H.setAttribute("aria-expanded","false");
  if(inside||phone.matches){const b=from&&from!==document.body&&from.isConnected&&!P.contains(from)?from:H;b.focus({preventScroll:true})}later()}
/* the text size in Customize zooms the page: what the browser measures has to be divided by it */
const zoom=()=>+getComputedStyle(document.body).zoom||1;
/* a phone keyboard makes the visible part of the page smaller: the sheet follows it (not while the person zooms in with two fingers) */
const vv=window.visualViewport;
function fit(){const on=vv&&vv.scale<1.05&&phone.matches&&isOpen(),set=(k,v)=>on&&v>1?P.style.setProperty(k,Math.round(v/zoom())+"px"):P.style.removeProperty(k);set("--as-y",vv?vv.offsetTop:0);set("--as-b",vv?innerHeight-vv.offsetTop-vv.height:0);if(on)follow()}
if(vv){vv.addEventListener("resize",fit);vv.addEventListener("scroll",fit)}
phone.addEventListener?.("change",()=>{if(isOpen()){close();open()}});
H.addEventListener("click",open);SCRIM.addEventListener("click",close);
let y0=null;$("asTop").addEventListener("pointerdown",e=>{if(phone.matches&&!e.target.closest("button"))y0=e.clientY});addEventListener("pointerup",e=>{if(y0!=null&&e.clientY-y0>60)close();y0=null});addEventListener("pointercancel",()=>{y0=null});
/* a link in the chat to another screen: on a phone the sheet has to go first */
P.addEventListener("click",e=>{if(phone.matches&&e.target.closest("[data-cust],[data-v]"))close()});
addEventListener("keydown",e=>{if((e.ctrlKey||e.metaKey)&&!e.shiftKey&&!e.altKey&&String(e.key).toLowerCase()==="j"){e.preventDefault();isOpen()?close():open();return}
  if(e.key!=="Escape"||!isOpen()||document.querySelector(".ajsheet.on"))return;if(P.contains(document.activeElement)||!document.querySelector(".drawer.on,.modal.on,.jh-sheet.open")){e.stopPropagation();close()}},true);
$("edgeF").addEventListener("submit",e=>{e.preventDefault();busy?stop():ask(IN.value)});
IN.addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!busy)ask(IN.value)}});
IN.addEventListener("input",()=>{grow();tips()});

/* ---------- 8 the round button: never on top of something that is needed ---------- */
function button(){H.hidden=cfg("layout").assistant===false;document.body.classList.toggle("as-on",!H.hidden);later()}
/* on a phone it steps aside while the page moves down and comes back on the way up, at the top and at the end (there is room for it) */
let lastY=scrollY;addEventListener("scroll",()=>{const y=scrollY,end=document.documentElement.scrollHeight-innerHeight-y<24;if(!phone.matches||y<24||end)H.classList.remove("away");else if(Math.abs(y-lastY)>6)H.classList.toggle("away",y>lastY);if(Math.abs(y-lastY)>6)lastY=y;later()},{passive:true});
/* a bar that sticks to the bottom (Save, a selection) keeps its place: the button moves above it */
function dodge(){if(H.hidden||isOpen())return;const z=zoom(),up=parseFloat(H.style.getPropertyValue("--as-up"))||0,w=H.offsetWidth*z,x=H.offsetLeft*z,y=(H.offsetTop+up)*z;let top=Infinity;
  for(const[dx,dy]of[[3,3],[w-3,3],[w/2,w/2],[3,w-3],[w-3,w-3]])for(const e of document.elementsFromPoint(x+dx,y+dy)){if(H.contains(e)||P.contains(e)||e.closest("#toasts"))continue;const s=getComputedStyle(e);if(s.position!=="fixed"&&!(s.position==="sticky"&&s.bottom!=="auto"))continue;const r=e.getBoundingClientRect();if(r.height<innerHeight*.45&&r.top>innerHeight*.4)top=Math.min(top,r.top)}
  const n=top===Infinity?0:Math.max(0,Math.round((y+w-top)/z+12));if(n!==up)H.style.setProperty("--as-up",n+"px")}
let lt=0;function later(){clearTimeout(lt);lt=setTimeout(dodge,180)}
["click","input","change","aj:view","aj:rows"].forEach(t=>document.addEventListener(t,later));addEventListener("resize",later);

/* ---------- 9 buttons, memory, start ---------- */
const at=b=>{const[i,j]=b.dataset.arg.split(":");return[chat[+i],j]};
const back=()=>{if(isOpen()&&!P.contains(document.activeElement))(phone.matches?BOX:IN).focus({preventScroll:true})};
onAct("as-close",close);
/* a talk about one person never goes on with another */
onClientLeave(()=>stop());onClient(()=>{if(!chat.length)return;chat=[];keep();draw()});
onAct("as-new",()=>{stop();const old=chat;chat=[];keep();draw();back();toast("New chat started",()=>{chat=[...old,...chat];keep();draw()})});
onAct("as-tip",b=>{const s=tipList[+b.dataset.arg];if(!s)return;if(s[2]){IN.value=s[1];grow();tips();IN.focus();IN.setSelectionRange(s[1].length,s[1].length)}else ask(s[1]||s[0])});
onAct("as-undo",async b=>{const[m,j]=at(b);if(!m)return;b.disabled=true;await undoAll(m,j==="all"?null:+j);keep();draw();back()});
onAct("as-go",b=>{const[m,j]=at(b),r=m&&m.res[+j];if(!r||!r.go)return;try{go(OPEN[r.go.do](r.go))}catch(e){toast("Couldn't open it: "+why(e))}});
onAct("as-copy",b=>{const m=chat[+b.dataset.arg];if(m)copyText(m.t,"Answer copied")});
onAct("as-again",b=>{const i=+b.dataset.arg,q=chat[i-1];if(!q||busy)return;chat.splice(i-1,2);ask(q.t)});
const KEY="aj-chat";function keep(){try{sessionStorage.setItem(KEY,JSON.stringify(chat.filter(m=>!m.wait).slice(-40)))}catch(e){}}
try{const l=JSON.parse(sessionStorage.getItem(KEY)||"[]");if(Array.isArray(l))chat=l.filter(m=>m&&typeof m.t==="string")}catch(e){}
try{["jh-edge-chat","jh-edge-side","jh-edge-y"].forEach(k=>localStorage.removeItem(k))}catch(e){}
document.addEventListener("aj:ai",()=>{if(isOpen())draw()});document.addEventListener("aj:view",()=>{if(isOpen())tips()});onCfg(["layout"],button);
button();
window.openAssistant=(text,send)=>{open();text=typeof text==="string"?text.trim():"";if(!text)return;if(send===false||busy||!sample){IN.value=text;grow();tips()}else ask(text)};
})();

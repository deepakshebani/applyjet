/* ---------- ApplyJet settings: one store for everything the Customize screen can change ----------
   Defaults come from the repo (config/applyjet.json, prompts/, .claude/, profile/) and sit in #aj-defaults.
   The database collection "config" holds ONLY what the person changed, so better defaults still reach everyone else.
   Docs: profile, look, layout, pipeline, resume, ai, sources, connections; one doc per item: prompt.<id>, agent.<id>, skill.<id>.
   Read:   cfg("resume").size.body      cfgItem("prompt","cover_letter").text      cfgItems("agent")
   Write:  cfgSet("resume",{size:{body:11}})   null puts one value back to its default: cfgSet("layout",{names:{board:null}})
   Follow: onCfg(["resume","prompt."],fn)   ("prompt." = every prompt)
   Never store a key or password here: connections hold the NAME of an environment variable.
   When a client is open (04_clients.js) the parts in CFG_OWN are that client's own (clients/<id>/config) on top of what everybody shares;
   the profile never falls back to the owner's. All other parts stay the same for everybody. */
const AJDEF=(()=>{try{return JSON.parse(document.getElementById("aj-defaults").textContent)}catch(e){console.error("ApplyJet defaults missing",e);return{}}})();
AJDEF.config=AJDEF.config||{};["prompts","agents","skills","crms"].forEach(k=>{if(!Array.isArray(AJDEF[k]))AJDEF[k]=[]});
const CFG_PARTS=["profile","look","layout","pipeline","resume","ai","sources","connections"];
const CFG_ID=/^(?:profile|look|layout|pipeline|resume|ai|sources|connections|(?:prompt|agent|skill)\.[A-Za-z0-9_-]{1,60})$/;
const CFG_REG={prompt:[],agent:[],skill:[]};
const CFG_OWN=/^(?:profile|resume|sources|prompt\..+)$/;
const CFG_BLANK={name:"",prefix:"",contact:[],role_line:"",years:"",blurb:"",rights:[],relocate:false,facts:"",rules:"Use only the facts above. Never invent employers, job titles, dates, numbers, tools or certificates.\nWrite in plain, everyday English.\nNever write about visa, work permission, nationality, age, photo, religion or family."};
/* a name as an id: "Nuñez & Co" is "nunez-co" */
const slugOf=(s,max)=>String(s||"").normalize("NFKD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-+|-+$/g,"").slice(0,max||40).replace(/-+$/,"");
const cfgClone=o=>o===undefined?undefined:JSON.parse(JSON.stringify(o));
const cfgIsObj=o=>!!o&&typeof o==="object"&&!Array.isArray(o);
const cfgSame=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
/* defaults with the changes on top: objects merge, everything else (lists too) replaces */
function cfgOver(def,ch){if(ch===undefined||ch===null)return cfgClone(def);if(!cfgIsObj(def)||!cfgIsObj(ch))return cfgClone(ch);const o={};for(const k of new Set([...Object.keys(def),...Object.keys(ch)]))o[k]=k in ch?cfgOver(def[k],ch[k]):cfgClone(def[k]);return o}
/* apply a patch to a full copy; null = back to the default */
function cfgApply(cur,patch,def){for(const k of Object.keys(patch)){const v=patch[k],d=cfgIsObj(def)?def[k]:undefined;if(v===undefined)continue;if(v===null){if(d===undefined)delete cur[k];else cur[k]=cfgClone(d)}else if(cfgIsObj(v)&&cfgIsObj(cur[k]))cfgApply(cur[k],v,d);else cur[k]=cfgClone(v)}return cur}
/* keep only what differs from the default */
function cfgDiff(def,val){if(val===undefined||cfgSame(def,val))return undefined;if(!cfgIsObj(def)||!cfgIsObj(val))return cfgClone(val);const o={};for(const k of Object.keys(val)){const d=cfgDiff(def[k],val[k]);if(d!==undefined)o[k]=d}return Object.keys(o).length?o:undefined}

const cfgRaw=(()=>{try{const v=JSON.parse(localStorage.getItem("aj-config")||"{}"),o={};for(const k in v)if(CFG_ID.test(k)&&cfgIsObj(v[k]))o[k]=v[k];return o}catch(e){return{}}})();
let cfgMemo={},cfgCol=null,cfgReady=false;const cfgSrv={},cfgBusy={},cfgAgain={};
/* cfgWho = the open client ("" = the owner), cfgColC = their settings, cfgBase = what the owner changed in the parts a client has on their own */
let cfgWho="",cfgColC=null,cfgBase={};const cfgOwn=id=>!!cfgWho&&CFG_OWN.test(id);
const cfgRepo=id=>{const i=id.indexOf(".");if(i<0)return AJDEF.config[id]||{};return(CFG_REG[id.slice(0,i)]||[]).find(x=>x.id===id.slice(i+1))};
const cfgDefault=id=>!cfgOwn(id)?cfgRepo(id):id==="profile"?CFG_BLANK:cfgBase[id]?cfgOver(cfgRepo(id)||{},cfgBase[id]):cfgRepo(id);
function cfg(part){return cfgMemo[part]||(cfgMemo[part]=cfgOver(cfgDefault(part)||{},cfgRaw[part]))}
function cfgRegister(kind,items){CFG_REG[kind]=items;cfgMemo={}}
/* one prompt, agent or skill with its changes. custom = made by the person, changed = differs from the default */
function cfgItem(kind,id){const key=kind+"."+id;if(cfgMemo[key])return cfgMemo[key];const def=cfgDefault(key),raw=cfgRaw[key];if(!def&&!raw)return null;return cfgMemo[key]={...cfgOver(def||{},raw),id,custom:!def,changed:!!raw}}
function cfgItems(kind){const known=(CFG_REG[kind]||[]).map(x=>x.id);const mine=[...new Set([...Object.keys(cfgRaw),...Object.keys(cfgBase)])].filter(k=>k.startsWith(kind+".")).map(k=>k.slice(kind.length+1)).filter(id=>!known.includes(id)).sort();return[...known,...mine].map(id=>cfgItem(kind,id)).filter(Boolean)}
function cfgNewId(kind,name){const base=slugOf(name)||kind;let id=base,n=2;while(cfgItem(kind,id))id=base+"-"+n++;return id}
/* no id: is anything changed at all */
const cfgChanged=id=>id?!!cfgRaw[id]:Object.keys(cfgRaw).length>0;

function onCfg(ids,fn){document.addEventListener("aj:config",e=>{const ch=e.detail.ids;if(!ids||ch.some(c=>ids.some(i=>i.endsWith(".")?c.startsWith(i):c===i))){try{fn(ch)}catch(x){console.error(x)}}})}
function cfgFire(ids){cfgMemo={};if(!cfgWho)try{localStorage.setItem("aj-config",JSON.stringify(cfgRaw))}catch(e){}document.dispatchEvent(new CustomEvent("aj:config",{detail:{ids}}))}
/* one write at a time per doc; changes made meanwhile go out in the next write */
function cfgPush(id){const at=cfgOwn(id)?cfgColC:cfgCol;if(!at)return Promise.resolve();if(cfgBusy[id]){cfgAgain[id]=true;return cfgBusy[id]}
  const run=async()=>{do{cfgAgain[id]=false;const d=cfgRaw[id],ref=at.doc(id);if(d)await ref.set({...d,updated:new Date().toISOString()});else if(cfgSrv[id])await ref.delete();if(d)cfgSrv[id]=cfgClone(d);else delete cfgSrv[id]}while(cfgAgain[id])};
  return cfgBusy[id]=run().finally(()=>{delete cfgBusy[id]})}
async function cfgSave(id,next,say){
  if(!canEdit){roMsg();return false}
  if(next&&JSON.stringify(next).length>200000){toast("That text is too long to save");return false}
  const prev=cfgRaw[id];if(cfgSame(prev,next))return true;
  if(next)cfgRaw[id]=next;else delete cfgRaw[id];cfgFire([id]);
  try{await cfgPush(id);if(say)toast(cfgCol?say:say+" on this device");return true}
  catch(e){if(cfgSrv[id])cfgRaw[id]=cfgClone(cfgSrv[id]);else delete cfgRaw[id];cfgFire([id]);noteDenied(e);toast("Couldn't save: "+(e&&(e.message||e.code)||"try again"));return false}}
/* save a change. say = the toast shown when it worked (leave out for small steps like a switch) */
function cfgSet(id,patch,say){if(!CFG_ID.test(id))return Promise.reject(new Error("Unknown setting "+id));const def=cfgDefault(id)||{};return cfgSave(id,cfgDiff(def,cfgApply(cfgOver(def,cfgRaw[id]),patch,def)),say)}
/* back to the default. For an item the person made, this deletes it */
function cfgReset(id,say){return cfgSave(id,undefined,say)}
/* the private notes of the right to work (profile.rights) leave with no setup file. Loading a file keeps the notes that are here */
const cfgNoNotes=c=>{const l=c.profile&&c.profile.rights;if(Array.isArray(l))l.forEach(x=>{if(cfgIsObj(x))delete x.note});return c};
function cfgOldNotes(v){const old=cfg("profile").rights||[];if(Array.isArray(v.rights))v.rights.forEach(x=>{const o=cfgIsObj(x)&&!x.note&&old.find(y=>y&&y.cc===x.cc);if(o)x.note=o.note||""});return v}
/* the whole setup in one object (Customize > Backup); with a client open only what is theirs */
const cfgExport=()=>({app:"ApplyJet",kind:"setup",version:1,saved:new Date().toISOString(),...(cfgWho?{client:cfgWho}:{}),config:cfgNoNotes(cfgClone(cfgWho?Object.fromEntries(Object.entries(cfgRaw).filter(([id])=>CFG_OWN.test(id))):cfgRaw))});
async function cfgImport(o){if(!cfgIsObj(o)||o.app!=="ApplyJet"||o.kind!=="setup"||!cfgIsObj(o.config))throw new Error("This isn't an ApplyJet setup file");
  const ids=Object.keys(o.config).filter(k=>CFG_ID.test(k)&&cfgIsObj(o.config[k])&&(!cfgWho||CFG_OWN.test(k)));if(!ids.length)throw new Error("The file has no settings in it");
  let n=0;for(const id of ids){const v=cfgClone(o.config[id]);delete v.updated;if(id==="profile")cfgOldNotes(v);const def=cfgDefault(id)||{};if(await cfgSave(id,cfgDiff(def,cfgOver(def,v))))n++}return n}
/* wait until everything that was changed is saved (before another person's settings are opened) */
const cfgIdle=()=>Promise.allSettled(Object.values(cfgBusy));
/* follow the database: called by the boot script, and again each time another person is opened (db: clientDb in 04_clients.js) */
function cfgAttach(db){const who=db.client||"",moved=who!==cfgWho,own=id=>CFG_OWN.test(id);
  /* the owner's changes in the parts a client has on their own become the base below the client's; going back they are the owner's again */
  if(moved){const ids=Object.keys(cfgRaw).filter(own);if(!cfgWho)cfgBase=Object.fromEntries(ids.map(id=>[id,cfgRaw[id]]));
    ids.forEach(id=>{delete cfgRaw[id];delete cfgSrv[id]});if(!who){Object.assign(cfgRaw,cfgBase);cfgBase={}}cfgWho=who}
  cfgCol=db.all.collection("config");cfgColC=who?db.collection("config"):null;cfgReady=false;
  /* bring one set of changes (box) in line with the documents; live = this set is also written from here */
  const merge=(box,docs,ok,live)=>{const ch=[];
    for(const id in docs)if(ok(id)&&!(live&&cfgBusy[id])){if(live)cfgSrv[id]=docs[id];if(!cfgSame(box[id],docs[id])){box[id]=cfgClone(docs[id]);ch.push(id)}}
    for(const id of Object.keys(box))if(ok(id)&&!docs[id]&&!(live&&cfgBusy[id])){delete box[id];if(live)delete cfgSrv[id];ch.push(id)}return ch};
  const follow=(ref,fn)=>ref.onSnapshot(s=>{const docs={};s.docs.forEach(d=>{if(CFG_ID.test(d.id)){const v={...d.data()};delete v.updated;docs[d.id]=v}});
    const ch=fn(docs),first=!cfgReady;cfgReady=true;if(ch.length||first)cfgFire(ch)},()=>{cfgReady=true});
  if(!who)follow(cfgCol,d=>merge(cfgRaw,d,()=>true,true));
  else{follow(cfgCol,d=>[...merge(cfgRaw,d,id=>!own(id),true),...merge(cfgBase,d,id=>own(id)&&id!=="profile",false)]);follow(cfgColC,d=>merge(cfgRaw,d,own,true))}
  if(moved)cfgFire([...CFG_PARTS,...["prompt","agent","skill"].flatMap(k=>cfgItems(k).map(x=>k+"."+x.id))])}

/* ---------- screens: the menu, the phone tab bar, the More sheet and Customize are all drawn from this list ----------
   l = name, tab = short name under a tab icon, ico = icon, tico = icon in the tab bar, tile = colour of the icon tile, lock = can't be hidden, note = what it is for */
const SCREENS=[
 {id:"dash",l:"Dashboard",tab:"Home",ico:"i-grid",tico:"i-home",tile:"--blue",lock:true,note:"Today, reminders and replies"},
 {id:"board",l:"Applications",tab:"Apps",ico:"i-board",tile:"--blue",note:"Every job, its stage and its timeline"},
 {id:"find",l:"Find jobs",tab:"Find",ico:"i-search",tile:"--teal",note:"Search job sites and score a job link"},
 {id:"res",l:"Resumes",ico:"i-doc",tile:"--orange",note:"Build, score and edit resumes"},
 {id:"out",l:"People",ico:"i-users",tile:"--green",note:"Contacts, emails and referral asks"},
 {id:"clients",l:"Clients",ico:"i-case",tile:"--purple",note:"Apply for other people too, each with their own data"},
 {id:"cal",l:"Calendar",ico:"i-cal",tile:"--red",note:"Interviews and follow-ups by date"},
 {id:"sched",l:"Schedule",ico:"i-clock",tile:"--indigo",note:"When ApplyJet works, and what it did"},
 {id:"ana",l:"Analytics",ico:"i-chart",tile:"--indigo",note:"Numbers and reports"},
 {id:"agents",l:"Agents",ico:"i-agent",tile:"--purple",note:"The helpers and what each one is doing"},
 {id:"flow",l:"Workflow",ico:"i-flow",tile:"--gray",note:"How ApplyJet works, step by step"},
 {id:"set",l:"Customize",ico:"i-gear",tile:"--gray",lock:true,note:"Make ApplyJet yours"}];
/* screens that became a tab of another screen: old links, saved views and the assistant still work */
const SCREEN_ALIAS={ctl:["sched","runs"],people:["out","contacts"],ins:["res","ins"]};
/* screens in the person's own order, with their own names; hidden ones only when asked for. Customize is always the last one */
function screens(all){const L=cfg("layout"),ord=Array.isArray(L.order)?L.order:[];const pos=id=>{const i=id==="set"?-1:ord.indexOf(id);return i<0?ord.length+SCREENS.findIndex(s=>s.id===id):i};
  return SCREENS.map(s=>({...s,name:String(L.names&&L.names[s.id]||"").trim()||s.l,named:!!(L.names&&L.names[s.id]),hidden:!s.lock&&(L.hidden||[]).includes(s.id)})).sort((a,b)=>pos(a.id)-pos(b.id)).filter(s=>all||!s.hidden)}
const screenName=id=>(screens(true).find(s=>s.id===id)||{}).name||id;

/* ---------- the cards on the Dashboard: order and hidden ones come from Customize > Screens ----------
   Each one is an element with data-card-id="<id>" (the number boxes: data-kpi-id="<id>") in 10_dash.html. */
const CARDS=[
 {id:"today",l:"Today",note:"Today's target, next run and the last 7 days"},
 {id:"clients",l:"Clients today",note:"How far each client is today; shown when you have clients"},
 {id:"rem",l:"Reminders",note:"Next interview and follow-ups"},
 {id:"latest",l:"Latest applications",note:"The newest jobs you applied for"},
 {id:"inbox",l:"Inbox replies",note:"What employers answered"},
 {id:"gauge",l:"Response progress",note:"Replied, rejected and waiting"},
 {id:"timer",l:"Focus session",note:"A timer for applying"}];
const KPIS=[{id:"sent",l:"Applications sent"},{id:"interview",l:"Interview stage"},{id:"offer",l:"Offers"},{id:"applied",l:"Awaiting reply"}];
function dashCards(all){const C=cfg("layout").cards||{},ord=C.order||[],pos=id=>{const i=ord.indexOf(id);return i<0?ord.length+CARDS.findIndex(c=>c.id===id):i};
  return CARDS.map(c=>({...c,hidden:(C.hidden||[]).includes(c.id)})).sort((a,b)=>pos(a.id)-pos(b.id)).filter(c=>all||!c.hidden)}
/* a list in the person's own order; what is new since then comes after it */
const inOrder=(list,ord)=>{const pos=id=>{const i=(ord||[]).indexOf(id);return i<0?(ord||[]).length+list.findIndex(x=>x.id===id):i};return list.slice().sort((a,b)=>pos(a.id)-pos(b.id))};
const dashKpis=all=>{const K=cfg("layout").kpis||{},h=K.hidden||[];return inOrder(KPIS,K.order).map(k=>({...k,hidden:h.includes(k.id)})).filter(k=>all||!k.hidden)};
/* the row of views in Applications: only their order can change */
const VIEWS=[{id:"board",l:"Board"},{id:"list",l:"List"},{id:"companies",l:"Companies"},{id:"tasks",l:"Tasks"},{id:"timeline",l:"Timeline"}];
const appViews=()=>inOrder(VIEWS,cfg("layout").views);

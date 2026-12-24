/* ---------- one application: the drawer ----------
   openDrawer(id)                       opens it; when it is open already it is brought up to date. In markup: data-open="<id>"
   closeAll()                           closes the window on top (#modal: add form, contact, export); without one, the drawer
   patchApp(id,patch,msg,undoPrev)      saves fields of an application. undoPrev = the old values, or a function that gives them: adds an Undo
   resumeFor(r)                         the resume of an application: the linked one, else the same company and role
   syncContactLink(id,old,now,company)  keeps contact.app_id in step with application.contact_id
   From top to bottom: head, stages, the next step, timeline, details in folded groups, and a Save bar that shows when something was changed.
   Only the details are a form. Live data (event aj:rows) redraws the parts around it and never touches a box that is in use or was changed.
   Text that was typed is never lost: closing asks first, and when the drawer has to close by itself the text comes back the next time. */
const nKey=s=>String(s||"").toLowerCase().replace(/[^a-z0-9]+/g,"");
function resumeFor(r){let list=[];try{list=Array.isArray(resumes)?resumes:[]}catch(e){return null}if(!r||!list.length)return null;
  if(r.resume_id){const x=list.find(y=>y.id===r.resume_id);if(x)return x}
  const co=nKey(r.company),ro=nKey(r.role);if(!co)return null;const same=list.filter(x=>nKey(x.company)===co);
  return same.find(x=>nKey(x.role)===ro)||same.find(x=>{const k=nKey(x.role);return ro&&k&&(ro.includes(k)||k.includes(ro))})||(same.length===1?same[0]:null)}
async function syncContactLink(appId,oldCid,newCid,company){if(!ccol||(oldCid||null)===(newCid||null))return;
  try{if(oldCid){const o=contacts.find(x=>x.id===oldCid);if(o&&o.app_id===appId)await ccol.doc(oldCid).update({app_id:null,updated:nowISO()})}
    if(newCid){const c=contacts.find(x=>x.id===newCid);if(c&&c.app_id!==appId){const p={app_id:appId,updated:nowISO()};if(!c.company&&company)p.company=company;await ccol.doc(newCid).update(p)}}}
  catch(e){toast("Linked on the application, but the contact couldn't be updated ("+(e.message||e.code||"error")+")")}}

const DW=(()=>{
const box=$("drawer"),shade=$("scrim"),win=$("modal"),phone=matchMedia("(max-width:860px)");
const on=()=>box.classList.contains("on"),winOn=()=>win.classList.contains("on");
const app=()=>openId?rows.find(r=>r.id===openId)||null:null;
const has=v=>v!=null&&String(v).trim()!=="";
/* ended = rejected, closed, dropped, skipped, or an extra stage that sits on one of them */
const isEnd=k=>{const c=COLS.find(x=>x.k===k);return CLOSED.has(c&&c.base||k)};
let ask=null,busy=false,later=null,fail="",kept=false,opener=null,openKey=null,jdOpen=false,going="";
const drafts=new Map();

/* ---------- saving ---------- */
/* the one write to an application: gives "" when it worked, else the reason */
async function write(id,patch){if(!col)return"Sign in to claude.ai to save changes";if(!canEdit)return"Your account can only view this";
  try{await col.doc(id).update(patch)}catch(e){noteDenied(e);return isDeniedErr(e)?"Your account can only view this":String(e.message||e.code||"try again")}
  const r=rows.find(x=>x.id===id);if(r)Object.assign(r,patch);return""}
/* what puts an application back: the old values, and the history without the lines this change added. Call it before saving */
function undoOf(r,patch){const id=r.id,old=Object.fromEntries(Object.keys(patch).map(k=>[k,r[k]===undefined?null:r[k]])),n=actList(r).length;const mine=actList(patch).slice("activity" in patch?Math.min(n,299):0);
  return()=>{const x=rows.find(y=>y.id===id);return"activity" in patch&&x?{...old,activity:actList(x).filter(a=>!mine.some(m=>m.at===a.at&&m.type===a.type))}:old}}
async function patch(id,p,msg,undoPrev){if(!canEdit&&col){roMsg();return false}
  const why=await write(id,p);if(why){toast(col?"Couldn't save: "+why:why);return false}
  if(msg)toast(msg,undoPrev?async()=>{const e=await write(id,typeof undoPrev==="function"?undoPrev():undoPrev);if(e)toast("Couldn't undo: "+e);else renderAll()}:undefined);return true}
/* a change from a button: saved at once, with undo */
async function quick(p,msg){const r=app();if(!r)return false;p.updated=nowISO();const ok=await patch(r.id,p,msg,undoOf(r,p));if(ok)renderAll();land();return ok}

/* ---------- dates in words ---------- */
const dayOf=v=>{const m=/^\d{4}-\d{2}-\d{2}/.exec(String(v??""));return m?m[0]:""};
const plain=d=>new Date(d+"T12:00:00Z").toLocaleDateString("en-IE",{timeZone:"UTC",weekday:"short",day:"numeric",month:"short",...(d.slice(0,4)===AJD.today().slice(0,4)?{}:{year:"numeric"})}).replace(",","");
const dName=(d,cap)=>{if(!d)return"";const n=AJD.dDiff(AJD.today(),d);if(isNaN(n))return String(d);const s=n===0?"today":n===1?"tomorrow":n===-1?"yesterday":plain(d);return cap?cap1(s):s};
const onDay=d=>(/^(today|tomorrow|yesterday)$/.test(dName(d))?"":"on ")+dName(d);
const days=n=>Math.abs(n)+" day"+(Math.abs(n)===1?"":"s");
const away=d=>{const n=AJD.dDiff(AJD.today(),d);return Math.abs(n)<2?dName(d):n>0?"in "+days(n):days(n)+" ago"};
const clock=d=>d.toLocaleTimeString("en-IE",{hour:"2-digit",minute:"2-digit"});
/* a saved moment as the value of a date and time box */
const localDT=v=>{const s=String(v||"");if(/^\d{4}-\d{2}-\d{2}$/.test(s))return s+"T00:00";if(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(s))return s;const d=new Date(s);return s&&!isNaN(d)?`${iso(d)}T${pad(d.getHours())}:${pad(d.getMinutes())}`:""};
/* the interview in words. Older ones hold a day without a time, or just a sentence */
function ivAt(r){const s=String(r.iv_when||"").trim();if(!s)return null;const only=/^\d{4}-\d{2}-\d{2}$/.test(s),d=new Date(only?s+"T23:59":s);if(isNaN(d))return{txt:s,day:"",past:false};
  return{txt:dName(iso(d),true)+(only?"":", "+clock(d)),day:iso(d),past:d<new Date()}}

/* ---------- drawing ---------- */
/* draw a part again only when it changed; the keyboard stays where it was */
function put(el,h){if(!el||el._h===h)return;const t=document.activeElement===$("dwTitle")&&el.contains($("dwTitle"));el._h=h;redraw(el,h);if(t)$("dwTitle").focus({preventScroll:true})}
const btn=(act,l,o={})=>`<button type="button" class="btn${o.main?"":" ghost"}${o.sm?" sm":""}" data-act="${act}"${o.arg!=null?` data-arg="${esc(o.arg)}"`:""}${o.save&&!canEdit?" disabled":""}>${o.ico?ico(o.ico):""}<span>${esc(l)}</span></button>`;
const linkBtn=(u,l,main)=>`<a class="btn${main?"":" ghost sm"}" href="${esc(u)}" target="_blank" rel="noopener"><span>${esc(l)}</span>${ico("i-ext")}</a>`;
/* the job ad has one button. It sits at the top; while applying is the next step it sits in that card instead */
const adInCard=r=>r.status==="tailored"&&!!safeUrl(r.link);

/* what the tools found in the posting: "needs a sponsor in Germany" */
const marksOf=r=>{const l=(Array.isArray(r.marks)?r.marks:[]).filter(x=>typeof x==="string"&&x.trim());return l.length?`<small class="dw-marks">${esc(cap1(l.join(" · ")))}</small>`:""};
const head=r=>`${avatar(r.company)}<div class="g"><h2 id="dwTitle" tabindex="-1"${String(r.role||"").length>60?' class="long"':""}>${esc(r.role||"No role yet")}</h2><div class="sub">${esc([r.company,r.location].filter(has).join(" · ")||"No company yet")}</div>${marksOf(r)}</div>
  <button class="iconbtn" type="button" data-act="dw-x" aria-label="Close">${ico("i-x")}</button>`;
function top(r){const tags=(has(r.fit)&&!isNaN(+r.fit)?`<span class="tag">Fit ${Math.round(+r.fit)}</span>`:"")+(has(r.source)?`<span class="tag src">${esc(r.source)}</span>`:"");
  const ad=adInCard(r)?"":safeUrl(r.link)?linkBtn(safeUrl(r.link),"Open job ad"):canEdit?btn("dw-field",has(r.link)?"Check the job link":"Add job link",{arg:"link",sm:1,ico:"i-link"}):"";
  return(canEdit?"":`<p class="dwinfo">${ico("i-eye")}<span>View only: you can read everything here, but not change it.</span></p>`)+(tags||ad?`<div class="dwtop"><div class="dwtags">${tags}</div>${ad}</div>`:"")}

/* the stages: done, now, still to come. Every other step is a button that moves the application there */
function strip(r){const end=CLOSED.has(r.status),k=stageKey(r);const list=AJD.steps(end?{...r,board_stage:null}:r).filter(s=>s.state==="end"||!isEnd(s.k));
  return list.map(s=>{const e=s.state==="end";if(e){s.k=k;s.l=LABEL[k]||k;s.color=colorOf(k)}const nm=`<span class="nm">${esc(s.l)}</span><span class="dy">${s.day?esc(AJD.shortH(s.day)):""}</span>`,dot=`<span class="sd">${s.state==="done"?ico("i-check"):e?ico("i-x"):""}</span>`;
    return`<li class="${s.state}" data-c="${s.color}">${s.state==="now"?`<div class="stp" aria-current="step">${dot}${nm}</div>`:`<button type="button" class="stp" data-act="${e?"dw-end":"dw-step"}" data-arg="${esc(s.k)}"${canEdit?"":" disabled"} aria-label="${esc(e?s.l+". Change how it ended":(s.state==="done"?s.l+(s.day?", "+AJD.shortH(s.day):"")+". Move back here":"Move to "+s.l))}">${dot}${nm}</button>`}</li>`}).join("")}
const endBtn=r=>btn("dw-end",CLOSED.has(r.status)?"Change":"Close application",{sm:1,save:1});

/* ---------- the one next step, from the status ---------- */
const mailCtx=(r,type)=>{const c=contacts.find(x=>x.id===r.contact_id)||{};return{type,company:r.company||"",role:r.role||"",link:r.link||"",appId:r.id,contactName:r.contact_name||c.name||"",contactEmail:r.contact_email||c.email||""}};
const askedCloud=r=>{const c=nKey(r.company),o=nKey(r.role);return requests.find(q=>q.type==="build_resume"&&["pending","working"].includes(q.status)&&(q.job?q.job.app_id===r.id||(nKey(q.job.company)===c&&nKey(q.job.role)===o):!!c&&!!o&&nKey(q.text).includes(o)&&nKey(q.text).includes(c)))};
/* the open stage it was in before it ended */
function openStage(r){for(const a of actList(r).slice().reverse()){if(a.type!=="status")continue;const k=[a.from_stage,a.from].find(x=>x&&LABEL[x]&&!isEnd(x));if(k)return k}return r.date?"applied":resumeFor(r)?"tailored":"shortlisted"}
const lastMove=r=>actList(r).filter(a=>a.type==="status").pop()||{};
/* their answer came after the last plan to follow up: then the answer decides what is next */
const answered=r=>{if(!["positive","negative"].includes(r.email_tone))return false;const p=actList(r).filter(a=>["follow_up_set","snooze","follow_up"].includes(a.type)).pop();return!p||AJD.dubDay(p.at)<dayOf(r.email_date)};
/* the follow-up email was written (the writer was opened from here, or there is a draft since the day came): then ask if it went out */
const wrote=new Map();
const written=(r,due)=>{const last=f=>actList(r).filter(f).map(a=>String(a.at||"")).sort().pop()||"";const w=[wrote.get(r.id)||"",last(a=>a.type==="email"&&(/^follow-up draft/i.test(a.note||"")||(!!due&&due<=AJD.today()&&/^gmail draft/i.test(a.note||""))))].sort().pop();return!!w&&w>last(a=>["follow_up","follow_up_set","snooze","status"].includes(a.type))};
function nextStep(r){const t=AJD.today(),st=r.status||"shortlisted",rz=resumeFor(r),applied=dayOf(r.date),sent=applied?`You applied ${onDay(applied)}${AJD.dDiff(applied,t)>1?", "+away(applied):""}.`:"The day you applied isn't filled in.";
  if(CLOSED.has(st)){const k=stageKey(r),m=lastMove(r),d=(m.stage||m.to)===k||m.to===st?AJD.dubDay(m.at):"";
    return{c:colorOf(k),i:"i-flag",t:(LABEL[k]||cap1(k))+(d?" "+dName(d):""),s:d&&has(m.note)?m.note:st==="rejected"&&has(r.email_summary)?r.email_summary:"",b:[btn("dw-open","Open again as "+(LABEL[openStage(r)]||"Applied"),{save:1,ico:"i-refresh"})]}}
  if(st==="offer"){const d=dayOf(r.offer_deadline),late=d&&d<t;
    return{c:late?"red":"green",i:"i-star",t:d?(late?"The answer was due "+dName(d):"Answer the offer "+(/^t/.test(dName(d))?dName(d):"by "+dName(d))):"You have an offer",s:d?(Math.abs(AJD.dDiff(t,d))>1?cap1(away(d))+".":""):"Add the day you have to answer by, so it shows in your calendar.",f:[["Salary",r.offer_salary],["Place",r.offer_location]],
      b:[btn("dw-field",d&&has(r.offer_salary)?"Change":d?"Add the salary":"Add the date",{arg:d?"offer_salary":"offer_deadline",main:!d,save:1})]}}
  if(st==="interview"){const v=ivAt(r),prep=(main)=>btn("dw-prep","Prepare",{main,ico:"i-spark"});
    if(!v)return{c:"indigo",i:"i-cal",t:"When is the interview?",s:has(r.email_summary)?"They wrote: "+r.email_summary:"Add the date, so it shows in your calendar.",b:[btn("dw-field","Add the date",{arg:"iv_when",main:1,save:1}),prep()]};
    const f=[["How",r.iv_format],["With",r.iv_with]],low=v.day?v.txt.replace(/^(Today|Tomorrow|Yesterday)/,x=>x.toLowerCase()):v.txt;
    if(v.past)return{c:"indigo",i:"i-cal",t:"How did it go?",s:`The interview was ${low}. Write down what they said, then plan what comes next.`,f,b:[btn("dw-note","Add a note",{main:1,save:1}),btn("dw-mail","Write a thank you",{arg:"follow_up"}),btn("dw-field","Plan the next one",{arg:"iv_when",save:1})]};
    return{c:"indigo",i:"i-cal",t:"Interview "+low,s:v.day&&AJD.dDiff(t,v.day)>1?cap1(away(v.day))+".":"",f,b:[prep(1),btn("dw-field","My notes",{arg:"notes"}),btn("dw-field","Change",{arg:"iv_when",save:1})]}}
  if(st==="applied"){const due=taskDue(r),again=CLOSED.has(lastMove(r).from),mail=(l,main=1)=>btn("dw-mail",l,{arg:"follow_up",main,ico:"i-mail"}),date=l=>btn("dw-date",l,{save:1});
    if(answered(r)&&r.email_tone==="positive")return{c:"green",i:"i-mail",t:"They answered",s:r.email_summary,b:[btn("dw-step","Move to "+LABEL.interview,{arg:"interview",main:1,save:1}),btn("dw-mail","Write back",{arg:"follow_up"}),date("Plan a follow-up")]};
    if(answered(r)&&r.email_tone==="negative"&&!again)return{c:"red",i:"i-mail",t:"They said no",s:r.email_summary,b:[btn("dw-step","Mark as "+LABEL.rejected,{arg:"rejected",main:1,save:1}),date("Plan a follow-up")]};
    if(r.followed_up){const d=AJD.dubDay(r.followed_up_at)||dayOf(r.followed_up);return{c:"blue",i:"i-clock",t:"Waiting for their answer",s:(d?`You followed up ${onDay(d)}. `:"You followed up. ")+(applied?sent:""),b:[date("Follow up again"),btn("dw-mail","Write an email",{arg:"follow_up"})]}}
    if(written(r,due))return{c:"blue",i:"i-mail",t:"Did you send the email?",s:"Once it is sent, mark it here. Then the reminder goes away.",b:[btn("dw-fu","Mark as followed up",{main:1,save:1,ico:"i-check"}),mail("Write the email",0),date("Change the date")]};
    if(!due)return{c:"blue",i:"i-clock",t:"Waiting for their answer",s:sent,b:[btn("dw-date","Plan a follow-up",{main:1,save:1}),btn("dw-mail","Write an email",{arg:"follow_up"})]};
    const late=due<t;return{c:late?"red":due===t?"orange":"blue",i:"i-clock",t:late?"Follow up now":"Follow up "+onDay(due),s:(late?`Planned for ${dName(due)}, ${days(AJD.dDiff(due,t))} late. `:"")+sent,b:[mail("Write the email"),btn("dw-fu","Mark as followed up",{save:1}),date("Change the date")]}}
  if(st==="tailored"){const h=String(r.handoff||""),m=/^(READY_TO_SUBMIT|WAITING)\s*:?\s*([\s\S]*)$/.exec(h),wait=m&&m[1]==="WAITING",ad=safeUrl(r.link);
    return{c:wait?"orange":"blue",i:"i-send",t:wait?"Your turn":"Apply for this job",s:wait&&has(m[2])?m[2]:(ad?"Open the job ad, apply on their site, then mark it here.":"There is no job link that opens yet. Add it, or mark the job once you have applied.")+(rz||has(r.resume)?"":" No resume is linked yet."),
      b:[ad?linkBtn(ad,"Open job ad",1):btn("dw-field","Add job link",{arg:"link",main:1,save:1}),btn("dw-step","Mark as "+LABEL.applied.toLowerCase(),{arg:"applied",save:1,ico:"i-check"}),rz?btn("dw-word","Word file",{ico:"i-dl"}):""]}}
  if(rz)return{c:"orange",i:"i-doc",t:"The resume is ready",s:"Read it once, then move this job on.",b:[btn("dw-res","Open resume",{main:1}),btn("dw-step","Move to "+LABEL.tailored,{arg:"tailored",save:1})]};
  const q=askedCloud(r),cs=cloudState();
  return{c:"orange",i:"i-doc",t:"Build the resume",s:q?`You left this for the cloud runner ${onDay(AJD.dubDay(q.created))}. ${q.status==="working"?"It is being worked on.":cs.ok?"Next check "+nextCheckTxt()+".":"It is switched off, so nothing happens until it is back on."}`:"Make one that fits this job before you apply.",
    b:[btn("dw-build","Build it now",{main:1}),q?"":btn("dw-cloud","Leave it for the cloud",{save:1})]}}
function nextCard(r,n){const f=(n.f||[]).filter(x=>has(x[1]));
  return`<div class="dwn"><span class="ic">${ico(n.i)}</span><div class="g"><span class="k">${CLOSED.has(r.status)?"Ended":"Next step"}</span><h3 id="dwNextT" tabindex="-1">${esc(n.t)}</h3>${has(n.s)?fold("dw-next:"+r.id,esc(n.s),4):""}</div></div>
  ${f.length?`<dl class="dwfacts">${f.map(x=>`<div><dt>${esc(x[0])}</dt><dd>${esc(x[1])}</dd></div>`).join("")}</dl>`:""}${has(r.warning)?`<p class="dwinfo warn">${ico("i-info")}<span>${esc(r.warning)}</span></p>`:""}<div class="dwacts">${n.b.join("")}</div>`}

/* ---------- timeline: what comes next on top, then the newest first ---------- */
function tlRow(x){const n=AJD.dDiff(AJD.today(),x.day),at=x.timed&&(x.kind==="interview"||Math.abs(n)<2)?", "+clock(new Date(x.at)):"";
  const gone=x.kind==="contact"&&/^unlinked/i.test(x.text);let text=x.kind==="added"&&/^(added in applyjet|seeded)$/i.test(x.text)?"":x.text.replace(/\b\d{4}-\d{2}-\d{2}\b/g,d=>dName(d));if(x.kind==="contact")text=text.replace(/^(un)?linked ?/i,"");
  /* a planned follow-up can be ticked off here; for an applied job the next step card has that button */
  const tick=x.next&&x.kind==="follow"&&(app()||{}).status!=="applied"?btn("dw-fu","Mark as done",{sm:1,save:1}):"";const gap=x.next&&n!==0?(x.late?days(n)+" late":Math.abs(n)>1?away(x.day):""):"";
  return`<li class="${x.next?"next":""}${x.late?" late":""}" data-c="${x.late?"red":x.color}"><div class="r"><b>${esc(gone?"Person removed":x.title)}</b><time datetime="${esc(x.day)}">${esc(dName(x.day,true)+at)}</time></div>${gap?`<div class="s">${gap}</div>`:""}${text?(text.length>140?fold("dw-tl:"+openId+x.at,esc(text),3):`<div class="s">${esc(text)}</div>`):""}${x.url?`<a class="s" href="${esc(x.url)}" target="_blank" rel="noopener">Open the email</a>`:""}${tick}</li>`}
function drawTime(){const r=app();if(!r)return;const all=AJD.timeline(r),list=all.filter(x=>x.next).concat(all.filter(x=>!x.next).reverse()),show=more.take("dw-tl",list,6,drawTime);
  put($("dwTL"),show.length?`<ol class="dwt">${show.map(tlRow).join("")}</ol>${more.foot("dw-tl")}`:`<p class="empty">Nothing yet. Notes and stage changes show here.</p>`)}

/* ---------- details: folded groups of boxes ---------- */
const PRIO={high:"high",med:"med",medium:"med",low:"low",normal:"",none:""};
const yes=v=>v===true||/^(true|yes|1)$/i.test(String(v??""));
const jdText=r=>has(r.jd)?String(r.jd):String((resumeFor(r)||{}).jd||"");
const cField=name=>name.startsWith("custom.")?FIELDS().find(f=>"custom."+f.k===name):null;
/* the value of a box, from the application */
function valueOf(r,name){const cf=cField(name);if(cf){const v=(r.custom||{})[cf.k];return cf.type==="yesno"?(yes(v)?"1":""):cf.type==="date"?dayOf(v):v==null?"":String(v)}
  switch(name){case"fit":return has(r.fit)&&!isNaN(+r.fit)?String(Math.round(+r.fit)):"";case"priority":return PRIO[r.priority]??String(r.priority||"");case"iv_when":return localDT(r.iv_when);
    case"follow_up":return dayOf(r.follow_up)||taskDue(r)||"";case"date":case"email_date":case"offer_deadline":return dayOf(r[name]);case"jd":return jdText(r)}
  return r[name]==null?"":String(r[name])}
/* the choices of a drop-down. A saved value that isn't in the list stays as a choice */
function optsOf(r,name){const cf=cField(name),two=l=>l.map(x=>[String(x),String(x)]);let l=[];
  if(cf)l=[["","Not set"],...two(cf.opts||[])];
  else if(name==="priority")l=[["","None"],["high","High"],["med","Medium"],["low","Low"]];
  else if(name==="iv_format")l=[["","Not set"],...two(["Phone","Video","On-site","Assessment / task"])];
  else if(name==="email_tone")l=[["","Not set"],["positive","Positive"],["neutral","Neutral"],["negative","Negative"]];
  else if(name==="contact_id")l=[["","Nobody"],...contacts.slice().sort((a,b)=>String(a.name||"").localeCompare(String(b.name||""))).map(c=>[c.id,(c.name||"No name")+(c.company?", "+c.company:"")])];
  else if(name==="resume_id"){const a=resumeFor({...r,resume_id:""}),nm=x=>(x.company||"No company")+(x.role?", "+x.role:"");l=[["",a?"Automatic: "+nm(a):"None"],...resumes.slice().sort((x,y)=>nm(x).localeCompare(nm(y))).map(x=>[x.id,nm(x)])]}
  const v=valueOf(r,name);if(v&&!l.some(o=>o[0]===v))l.push([v,name==="contact_id"?"Removed contact":name==="resume_id"?"Removed resume":v]);return l}
const row=(name,label,ctl,cls)=>`<div class="irow noic dwf${cls?" "+cls:""}"><label class="lab" for="d-${esc(name)}">${esc(label)}</label>${ctl}<div class="err" id="d-${esc(name)}-e" hidden></div></div>`;
const inp=(name,label,type="text",at="")=>row(name,label,`<input class="tinp" id="d-${esc(name)}" name="${esc(name)}" type="${type}" autocomplete="off"${type==="text"||type==="url"?' maxlength="500"':""}${type==="url"?' inputmode="url" autocapitalize="off" spellcheck="false"':""}${at}>`+(name==="link"?`<button type="button" class="dwmini" data-act="dw-copylink" aria-label="Copy the job link">${ico("i-copy")}</button>`:type==="url"||name==="resume"?`<a class="dwmini" data-opens="${esc(name)}" target="_blank" rel="noopener" aria-label="Open ${esc(label)}" hidden>${ico("i-ext")}</a>`:""));
const sel=(name,label)=>row(name,label,`<span class="selw"><select class="sel" id="d-${esc(name)}" name="${esc(name)}"></select>${ico("i-chev")}</span>`);
const area=(name,label,max=20000)=>row(name,label,`<textarea class="inp" id="d-${esc(name)}" name="${esc(name)}" rows="2" maxlength="${max}"></textarea>`,"tall");
const cust=f=>{const n="custom."+f.k;return f.type==="yesno"?row(n,f.l,`<input type="checkbox" class="switch" id="d-${esc(n)}" name="${esc(n)}">`,"yn"):f.type==="choice"?sel(n,f.l):inp(n,f.l,{number:"number",date:"date",link:"url"}[f.type]||"text",f.type==="number"?' step="any"':"")};
const score=r=>{const z=resumeFor(r);return z&&has(z.score)&&!isNaN(+z.score)?Math.round(+z.score):has(r.ats_score)&&!isNaN(+r.ats_score)?Math.round(+r.ats_score):null};
const NAMES={role:"role",company:"company",location:"place",link:"job link",source:"source",fit:"fit",priority:"priority",date:"applied on",resume_id:"resume",resume:"resume file",contact_name:"contact name",contact_email:"contact email",iv_when:"interview date",iv_format:"interview type",iv_with:"interviewer",email_date:"email date",email_tone:"their answer",email_summary:"email",offer_salary:"salary",offer_deadline:"offer date",offer_location:"offer place",offer_notes:"offer notes",notes:"notes",jd:"job ad text"};
const GROUPS=[
  {k:"job",l:"Job",i:"i-case",c:"--blue",b:()=>inp("role","Role")+inp("company","Company")+inp("location","Place")+inp("link","Job link","url")+inp("source","Source")+inp("fit","Fit, 0 to 100","number",' min="0" max="100" inputmode="numeric"')+sel("priority","Priority")+inp("date","Applied on","date")+inp("follow_up","Follow up on","date"),
    sum:r=>[has(r.date)?"Applied "+AJD.shortH(dayOf(r.date)):"",taskDue(r)?"follow up "+AJD.shortH(taskDue(r)):""].filter(Boolean).join(", ")},
  {k:"res",l:"Resume and letter",i:"i-doc",c:"--indigo",b:()=>sel("resume_id","Resume")+`<div id="dwResA"></div>`+inp("resume","File or link"),
    sum:r=>{const z=resumeFor(r),s=score(r);return z?(s!=null?"Score "+s+"%":z.role||"Linked"):has(r.resume)?"File saved":""},
    a:r=>{const z=resumeFor(r),s=score(r),lim=+((cfg("resume")||{}).limits||{}).ats||85,letter=has((z||{}).letter);
      return(s!=null?`<div class="irow noic dwf"><span class="lab">ATS score</span><span class="val num" data-c="${s>=lim?"green":"orange"}">${s}%</span></div>`:"")
        +(letter||has(r.letter)||r.letter_needed?`<div class="irow noic dwf"><span class="lab">Cover letter</span><span class="val">${letter?"Written":has(r.letter)?esc(safeUrl(r.letter)?"Written":String(r.letter).split(/[\\/]/).pop()):"Needed, not written yet"}</span></div>`:"")
        +`<div class="dwbtns">${z?btn("dw-res","Open resume",{sm:1})+btn("dw-word","Word file",{sm:1,ico:"i-dl"}):btn("dw-build","Build a resume",{sm:1})}${letter?btn("dw-letter","Copy the letter",{sm:1,ico:"i-copy"}):safeUrl(r.letter)?linkBtn(safeUrl(r.letter),"Open the letter"):""}</div>`}},
  {k:"ppl",l:"People",i:"i-users",c:"--green",b:()=>sel("contact_id","Contact")+inp("contact_name","Name")+inp("contact_email","Email","email",' inputmode="email" autocapitalize="off" maxlength="200"')+`<div id="dwPplA"></div>`,
    sum:r=>r.contact_name||(contacts.find(c=>c.id===r.contact_id)||{}).name||r.contact_email||"",
    a:r=>{const c=contacts.find(x=>x.id===r.contact_id);return`<div class="dwbtns">${btn("dw-mail","Write an email",{arg:"email",sm:1,ico:"i-mail"})}${btn("dw-mail","Ask for a referral",{arg:"referral",sm:1})}${btn("dw-person",c?"Edit contact":has(r.contact_name)?"Save as a contact":"Add a contact",{sm:1,save:1})}</div>`}},
  {k:"iv",l:"Interview",i:"i-cal",c:"--purple",b:()=>inp("iv_when","Date and time","datetime-local")+sel("iv_format","How")+inp("iv_with","With"),sum:r=>{const v=ivAt(r);return v?v.txt:""}},
  {k:"mail",l:"Last email",i:"i-mail",c:"--teal",b:()=>inp("email_date","Date","date")+sel("email_tone","Their answer")+area("email_summary","What they wrote")+`<div id="dwMailA"></div>`,
    sum:r=>[{positive:"Positive",negative:"Negative",neutral:"Neutral"}[r.email_tone]||(has(r.email_summary)?"Email":""),has(r.email_date)?AJD.shortH(dayOf(r.email_date)):""].filter(Boolean).join(", "),
    a:r=>safeUrl(r.email_url)?`<div class="dwbtns">${linkBtn(safeUrl(r.email_url),"Open the email")}</div>`:""},
  {k:"off",l:"Offer",i:"i-star",c:"--orange",b:()=>inp("offer_salary","Salary")+inp("offer_deadline","Answer by","date")+inp("offer_location","Place")+area("offer_notes","Notes"),sum:r=>[r.offer_salary,has(r.offer_deadline)?"by "+AJD.shortH(dayOf(r.offer_deadline)):""].filter(has).join(", ")},
  {k:"more",l:"More",i:"i-more",c:"--gray",b:()=>FIELDS().map(cust).join("")+area("notes","Notes")+`<div class="dwjd" id="dwJd"></div><div id="dwJdE" hidden>${area("jd","Job ad text",60000)}</div>`,
    sum:r=>{const n=FIELDS().filter(f=>f.type==="yesno"?yes((r.custom||{})[f.k]):has((r.custom||{})[f.k])).length;return cap1([n?n+(n===1?" field":" fields"):"",has(r.notes)?"notes":"",jdText(r)?"job ad":""].filter(Boolean).join(", "))}}];
const ACTBOX={res:"dwResA",ppl:"dwPplA",mail:"dwMailA"};
const jdView=r=>{const t=jdText(r);return`<span class="lab">Job ad text</span>${t?fold("dw-jd:"+r.id,esc(t),5):`<p class="sub">Keep the text of the ad here. You still have it when the page is gone.</p>`}${canEdit?btn("dw-jd",t?"Change the text":"Add the text",{sm:1}):""}`};
const shell=()=>`<header class="dh" id="dwHead"></header>
<div class="db" id="dwBody"><div id="dwTop"></div>
  <section class="dwc"><div class="dwc-h"><h3 id="dwStageT">Stage</h3><span id="dwEnd"></span></div><ol class="dws" id="dwSteps" aria-labelledby="dwStageT"></ol></section>
  <section class="dwc" id="dwNext" aria-label="Next step"></section>
  <section class="dwc"><div class="dwc-h"><h3>Timeline</h3></div>
    <form id="dNoteForm"><label class="lbl" for="d-note">Add a note</label><div class="dwadd"><textarea class="inp" id="d-note" rows="1" maxlength="500" enterkeyhint="done"></textarea><button class="btn ghost" type="submit">Add</button></div></form><div id="dwTL"></div></section>
  <section class="grp"><h3 class="grp-h">Details</h3><form class="grp-b" id="dform" novalidate>${GROUPS.map(g=>`<details class="dwg" id="dwg-${g.k}"${g.k==="job"?" open":""}><summary class="irow"><span class="ic" style="background:var(${g.c})">${ico(g.i)}</span><span class="lab">${g.l}</span><span class="val" id="dws-${g.k}"></span>${ico("i-chev","chev")}</summary><div class="dwg-b">${g.b()}</div></details>`).join("")}</form></section>
  <div class="grp-b">${Kit.button({l:"Delete this application",act:"dw-del",bad:true,ico:"i-trash"})}</div></div>
<div class="dwsave" id="dwSave" role="group" aria-label="Changes that aren't saved" hidden></div>`;

/* ---------- the boxes ---------- */
const boxes=()=>[...box.querySelectorAll("#dform [name]")];
const read=el=>el.type==="checkbox"?(el.checked?"1":""):el.value;
const setBox=(el,v)=>{if(el.type==="checkbox")el.checked=v==="1";else el.value=v;look(el)};
/* text boxes are as tall as their text, so there is never a second scroll area under the finger */
const GROW=!(window.CSS&&CSS.supports&&CSS.supports("field-sizing","content"));
const grow=el=>{if(!GROW||el.tagName!=="TEXTAREA"||!el.offsetParent)return;el.style.height="auto";el.style.height=el.scrollHeight+2+"px"};
/* half a date, or letters in a number box: the browser gives no value for it, so it needs its own check */
const half=el=>!!(el.validity&&el.validity.badInput);
function look(el){el.toggleAttribute("data-empty",el.type!=="checkbox"&&!read(el)&&!half(el));grow(el)}
const typed=()=>boxes().filter(el=>read(el)!==(el.dataset.init??"")||half(el));
const noteText=()=>(($("d-note")||{}).value||"").trim();
const unsaved=()=>typed().length>0||!!noteText();
/* bring the boxes up to date. A box that was changed keeps its text; a box with the cursor in it is left alone until the cursor leaves */
function fill(all){const r=app();if(!r)return;boxes().forEach(el=>{
    if(el.tagName==="SELECT"){const h=optsOf(r,el.name).map(o=>`<option value="${esc(o[0])}">${esc(o[1])}</option>`).join("");if(el._h!==h&&(all||document.activeElement!==el)){const v=el.value,d=el.dataset.init!=null&&v!==el.dataset.init;el._h=h;el.innerHTML=h;setBox(el,d?v:valueOf(r,el.name));if(!d)el.dataset.init=read(el)}}
    const v=valueOf(r,el.name),clean=read(el)===(el.dataset.init??"")&&!half(el);
    if(all||(clean&&document.activeElement!==el)){if(all||read(el)!==v){setBox(el,v);el.dataset.init=read(el)}}else if(!clean&&read(el)===v)el.dataset.init=v;
    el.disabled=!canEdit});
  box.querySelectorAll("[data-opens]").forEach(a=>{const u=safeUrl(valueOf(r,a.dataset.opens));a.hidden=!u;if(u)a.href=u;else a.removeAttribute("href")});
  const cp=box.querySelector('[data-act="dw-copylink"]');if(cp)cp.hidden=!has(r.link)}

/* ---------- the Save bar ---------- */
function bar(){const b=$("dwSave");if(!b)return;const n=typed().length,note=!!noteText(),save=(l="Save")=>`<button class="btn" type="submit" form="dform" data-main${busy?" disabled":""}>${busy?"Saving…":l}</button>`,drop=btn("dw-drop","Discard");let h="";
  if(busy)h=`<p class="t">Saving…</p>${save()}`;
  else if((n||note)&&!canEdit)h=`<p class="t err" role="alert">Not saved: your account can only view this.</p>${btn("dw-mine","Copy my text")}${drop}`;
  else if(fail&&(n||note))h=`<p class="t err" role="alert">${esc(fail)}</p>${drop}${save("Try again")}`;
  else if(ask&&(n||note))h=`<p class="t" role="status"><b>${n?"Save your changes first?":"Add your note first?"}</b></p>${btn("dw-keep","Keep editing")}${drop}${save()}`;
  else if(n)h=`<p class="t" role="status">${n===1?"1 change":n+" changes"} not saved${kept?" from last time":""}</p>${drop}${save()}`;
  b.hidden=!h;b.classList.toggle("ask",!!(ask&&!busy&&!fail&&canEdit));put(b,h)}
/* a message under a box (the element with the same id and "-e"); fix = the same address with https://, offered as a button */
function setErr(el,say,fix){const e=$(el.id+"-e");if(!e)return;e.className="err";e.hidden=!say;e.innerHTML=say?`<span>${esc(say)}</span>${fix?btn("box-fix","Use https:// instead",{arg:el.id,sm:1}):""}`:"";if(fix)e.dataset.fix=fix;
  if(say){el.setAttribute("aria-invalid","true");el.setAttribute("aria-describedby",e.id)}else{el.removeAttribute("aria-invalid");el.removeAttribute("aria-describedby")}}
function wrong(el){const v=read(el).trim(),bad=half(el);
  if(el.name==="role"&&!v)return["Fill in the role."];if(el.name==="company"&&!v)return["Fill in the company."];
  if(el.name==="fit"&&(bad||(v&&(isNaN(+v)||+v<0||+v>100))))return["Use a number from 0 to 100."];
  if(bad)return[el.type==="number"?"Use a number.":"Finish the date, or clear it."];
  if(el.type==="email"&&v&&!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v))return["This email address isn't complete."];
  if(el.type==="url"&&v){const c=httpsCheck(v);if(!c.ok)return[c.say,c.fix]}return null}
function toSave(el){const v=read(el),t=v.trim(),cf=cField(el.name);if(cf)return cf.type==="yesno"?v==="1":t===""?null:cf.type==="number"?+t:t;
  switch(el.name){case"fit":return t===""?null:Math.round(+t);case"iv_when":return t===""?null:new Date(t).toISOString();case"notes":case"email_summary":case"offer_notes":case"jd":return v}return t===""?null:t}
function goBox(name){const el=$("d-"+name);if(!el)return;if(name==="jd")jdEdit(true);const g=el.closest("details");if(g)g.open=true;if(el.type==="url"&&read(el)){const w=wrong(el);if(w)setErr(el,...w)}
  setTimeout(()=>{(el.closest(".irow")||el).scrollIntoView({block:"center",behavior:reduce?"auto":"smooth"});el.focus({preventScroll:true})},20)}
function jdEdit(o){jdOpen=o;const a=$("dwJd"),b=$("dwJdE");if(a)a.hidden=o;if(b)b.hidden=!o;if(o)grow($("d-jd"))}
async function save(){const r=app();if(!r||busy)return false;const els=typed(),note=noteText();if(!els.length&&!note){ask=null;bar();return true}
  let first=null;els.forEach(el=>{const w=wrong(el);setErr(el,...(w||[""]));if(w&&!first)first=el});
  if(first){ask=null;fail="";bar();goBox(first.name);return false}
  const id=r.id,sent=new Map(els.map(el=>[el,read(el)])),p={},said=[];els.forEach(el=>{const cf=cField(el.name);if(cf)p.custom={...(r.custom||{}),...(p.custom||{}),[cf.k]:toSave(el)};else p[el.name]=toSave(el)});
  /* the tools wrote these for the old place: empty, the page works them out from the new one until the tools have read the job ad again */
  if("location" in p)for(const[k,none]of[["way",""],["remote_in",""],["marks",[]]])if(r[k]&&r[k].length)p[k]=none;
  const linked="contact_id" in p,who=linked&&contacts.find(c=>c.id===p.contact_id);let act=actList(r);const add=e=>{act=withAct({activity:act},e)};
  if("follow_up" in p){p.followed_up=false;add({type:"follow_up_set",note:p.follow_up?"for "+AJD.human(p.follow_up):"no date"})}
  if(linked){const was=contacts.find(c=>c.id===r.contact_id);add({type:"contact",note:who?"Linked "+(who.name||"contact"):"Unlinked "+((was&&was.name)||"contact")})}
  els.forEach(el=>{const n=el.name,cf=cField(n);if(n==="follow_up"||n==="contact_id"||(linked&&/^contact_/.test(n)))return;said.push(cf?cf.l:NAMES[n]||n)});
  if(said.length)add({type:"edit",note:cap1(said.join(", "))});if(note)add({type:"note",note});
  p.activity=act;p.updated=nowISO();const back=undoOf(r,p),oldC=r.contact_id||null,co=p.company||r.company;
  busy=true;fail="";bar();const why=await write(id,p);busy=false;
  if(why){ask=null;later=null;fail="Couldn't save: "+why+". Your text is still here.";if(openId===id)bar();return false}
  sent.forEach((v,el)=>{el.dataset.init=v;delete el.dataset.was});kept=false;if(note&&noteText()===note){$("d-note").value="";grow($("d-note"))}
  if(linked)await syncContactLink(id,oldC,p.contact_id,co);jdEdit(false);
  toast("Saved",async()=>{const e=await write(id,back());if(e){toast("Couldn't undo: "+e);return}if(linked)await syncContactLink(id,p.contact_id,oldC,co);renderAll()});
  renderAll();return true}
/* throw away what was typed */
function drop(){typed().forEach(el=>{setBox(el,el.dataset.init??"");setErr(el,"");delete el.dataset.was});const n=$("d-note");if(n){n.value="";grow(n)}fail="";kept=false;jdEdit(false);fill();bar()}
const mine=()=>typed().filter(el=>!half(el)).map(el=>[el.name,read(el)]).concat(noteText()?[["note",$("d-note").value]]:[]);

/* ---------- open, bring up to date, close ---------- */
const seen=el=>!!el&&(el.checkVisibility?el.checkVisibility({visibilityProperty:true}):el.getClientRects().length>0);
/* what can hold the keyboard: the element itself, or the first such thing in it (a row of a table can't) */
const KEYS='a[href],button,input,select,textarea,summary,[tabindex]:not([tabindex="-1"])',holder=el=>el.matches(KEYS)?el:el.querySelector(KEYS);
function centre(){const s=$("dwSteps"),c=s&&s.querySelector(".now,.end");if(c)s.scrollLeft=Math.max(0,c.offsetLeft-(s.clientWidth-c.offsetWidth)/2)}
function sync(all){const r=app();if(!r||!$("dwHead"))return;const stage=stageKey(r);
  put($("dwHead"),head(r));put($("dwTop"),top(r));put($("dwEnd"),endBtn(r));put($("dwSteps"),strip(r));const n=nextStep(r);$("dwNext").dataset.c=n.c;put($("dwNext"),nextCard(r,n));drawTime();fill(all);
  GROUPS.forEach(g=>{$("dws-"+g.k).textContent=g.sum(r);if(g.a)put($(ACTBOX[g.k]),g.a(r))});put($("dwJd"),jdView(r));
  box.querySelectorAll("#dNoteForm textarea,#dNoteForm button,[data-act=dw-del]").forEach(el=>{el.disabled=!canEdit});
  if(all||box._stage!==stage){box._stage=stage;centre()}bar()}
function draw(id){const was=on();if(openId)keep();openId=id;ask=later=null;busy=kept=jdOpen=false;fail="";more.reset("dw-tl");
  box.removeAttribute("aria-label");box.setAttribute("aria-labelledby","dwTitle");box.innerHTML=shell();sync(true);
  const d=drafts.get(id);if(d){drafts.delete(id);d.forEach(([n,v])=>{const el=n==="note"?$("d-note"):$("d-"+n);if(!el)return;if(n==="note"){el.value=v;grow(el)}else setBox(el,v);if(n==="jd")jdEdit(true)});kept=true;bar()}
  if(!was){const a=document.activeElement;opener=a&&a!==document.body&&!box.contains(a)&&!win.contains(a)?a:null;openKey=id}
  if(winOn())shutWin();box.classList.add("on");shade.classList.add("on");$("dwBody").scrollTop=0;box.classList.remove("scrolled");
  boxes().forEach(grow);centre();setTimeout(()=>{if(on()&&openId===id&&!winOn()&&!over())$("dwTitle").focus({preventScroll:true})},30)}
function open(id){if(!rows.some(r=>r.id===id)){if(rows.length)toast("That application isn't on the dashboard any more");return}
  if(on()&&openId===id){sync();return}leave(()=>draw(id))}
/* keep what was typed for the next time this application is opened */
function keep(){const m=openId?mine():[];if(m.length)drafts.set(openId,m)}
clientAsk(()=>drafts.size||on()&&openId&&mine().length?"You changed an application and did not save it. That text will be lost.":"");onClient(()=>{drafts.clear();wrote.clear()});
function shut(){if(on()){keep();box.classList.remove("on");if(!winOn())shade.classList.remove("on");ask=null;
    const o=opener,k=openKey&&CSS.escape(openKey);opener=openKey=null;const t=seen(o)?o:k?[...document.querySelectorAll(`[data-open="${k}"],[data-card="${k}"]`)].filter(x=>seen(x)&&!box.contains(x)).map(holder).find(Boolean):null;
    if(t)setTimeout(()=>{if(!on()&&!winOn()&&!over())t.focus({preventScroll:true})},30)}openId=null}
function shutWin(){win.classList.remove("on");if(!on())shade.classList.remove("on");ADD.keep()}
/* every way out of the drawer comes through here: something typed and not saved asks first, then goes on */
function leave(go){if(!on()){go();return}if(busy){later=go;return}if(!unsaved()){go();return}ask={go,from:document.activeElement};fail="";bar();const b=$("dwSave").querySelector("[data-main]")||$("dwSave").querySelector("button");if(b)b.focus()}
function stay(){const f=ask&&ask.from;ask=null;bar();if(f&&f.isConnected&&f!==document.body)f.focus({preventScroll:true});else land(true)}
function all(){if(winOn()){shutWin();if(on()&&app())return}shut();shade.classList.remove("on")}
/* after a button is gone from the card, the keyboard goes on from the next step */
function land(force){if(on()&&!winOn()&&!over()&&(force||!document.activeElement||document.activeElement===document.body||!seen(document.activeElement)))($("dwNextT")||$("dwTitle")).focus({preventScroll:true})}
/* the assistant, a sheet or the menu on top of us handles its own keys */
const over=()=>document.querySelector("#ajSheet.on,.edge-p.open,#moreSheet.open")||(document.activeElement&&document.activeElement.closest('[role="dialog"]:not(#drawer):not(#modal)'));

/* ---------- buttons ---------- */
onAct("dw-x",()=>leave(shut));
onAct("dw-keep",stay);
onAct("dw-drop",()=>{const g=ask&&ask.go;ask=null;drop();if(g)g();else land(true)});
onAct("dw-mine",()=>copyText(typed().map(el=>`${(box.querySelector(`label[for="${CSS.escape(el.id)}"]`)||{}).textContent||el.name}: ${read(el)}`).concat(noteText()?["Note: "+noteText()]:[]).join("\n"),"Your text is copied"));
onAct("box-fix",b=>{const el=$(b.dataset.arg),e=$(b.dataset.arg+"-e");if(!el||!e||!e.dataset.fix)return;el.value=e.dataset.fix;setErr(el,"");el.dispatchEvent(new Event("input",{bubbles:true}));el.focus({preventScroll:true})});
onAct("dw-field",b=>goBox(b.dataset.arg));
onAct("dw-note",()=>{const n=$("d-note");n.scrollIntoView({block:"center",behavior:reduce?"auto":"smooth"});n.focus({preventScroll:true})});
onAct("dw-jd",()=>goBox("jd"));
onAct("dw-copylink",()=>{const r=app();if(r)copyText(String(r.link||""),"Job link copied")});
onAct("dw-step",b=>{const r=app();if(r&&setStatus(r.id,b.dataset.arg,""))land()});
onAct("dw-open",()=>{const r=app();if(r&&setStatus(r.id,openStage(r),"Opened again"))land()});
onAct("dw-fu",()=>{const r=app();if(r)quick({followed_up:true,followed_up_at:nowISO(),activity:withAct(r,{type:"follow_up",note:"Followed up"})},"Marked as followed up")});
/* how it ended: one tap, with a reason if there is one */
onAct("dw-end",()=>{const r=app();if(!r)return;const now=CLOSED.has(r.status)?stageKey(r):"",say={rejected:"They said no",closed:"The job is gone or filled",dropped:"You pulled out",skipped:"Not worth applying"};
  const list=["rejected","closed","dropped","skipped"].concat(COLS.filter(c=>c.base&&CLOSED.has(c.base)&&(!c.off||c.k===now)).map(c=>c.k));
  openSheet({title:now?"How did it end?":"Close this application",body:`<div><label class="lbl" for="dwWhy">Reason (optional)</label><input class="inp" id="dwWhy" maxlength="300" autocomplete="off" enterkeyhint="done" style="width:100%"></div>
    <div class="grp-b">${list.map((k,i)=>`<button type="button" class="irow noic" data-act="dw-ended" data-arg="${esc(k)}" aria-pressed="${k===now}"${i===0?" autofocus":""}><i class="tdot" data-c="${colorOf(k)}" style="background:var(--c)"></i><span class="lab">${esc(LABEL[k]||k)}${say[k]?`<small>${say[k]}</small>`:""}</span>${k===now?ico("i-check"):""}</button>`).join("")}</div><p class="sub" style="margin:0">It stays on the dashboard, and you can open it again.</p>`})});
onAct("dw-ended",b=>{const r=app(),why=(($("dwWhy")||{}).value||"").trim();closeSheet();if(!r)return;if(stageKey(r)===b.dataset.arg){if(why)quick({activity:withAct(r,{type:"note",note:why})},"Reason added");return}if(setStatus(r.id,b.dataset.arg,why))land()});
/* another day for the follow-up */
onAct("dw-date",()=>{const r=app();if(!r)return;const t=AJD.today(),due=taskDue(r)||AJD.addD(t,followDays());
  openSheet({title:"Follow up on",body:`<div class="grp-b">${[["Tomorrow",1],["In 3 days",3],["In a week",7],["In 2 weeks",14]].map(([l,n],i)=>{const d=AJD.addD(t,n);return`<button type="button" class="irow noic" data-act="dw-day" data-arg="${d}"${i===0?" autofocus":""}><span class="lab">${l}</span><span class="val">${esc(plain(d))}</span></button>`}).join("")}</div>
    <div><label class="lbl" for="dwDate">Another day</label><input class="inp" type="date" id="dwDate" value="${esc(due<t?t:due)}" min="${t}" style="width:100%"></div>`,foot:btn("dw-day","Save this day",{main:1})})});
onAct("dw-day",b=>{const r=app(),d=b.dataset.arg||dayOf($("dwDate").value);if(!r)return;if(!d){$("dwDate").focus();return}closeSheet();
  quick({follow_up:d,followed_up:false,activity:withAct(r,{type:taskDue(r)?"snooze":"follow_up_set",note:(taskDue(r)?"to ":"for ")+AJD.human(d)})},"Follow up "+onDay(d))});
/* out of the drawer: the email writer, the resume, the quick resume */
onAct("dw-mail",b=>{const r=app(),type=b.dataset.arg;if(r)leave(()=>{const c=mailCtx(app()||r,type);if(type==="follow_up"&&r.status==="applied")wrote.set(r.id,nowISO());shut();openOutreach(c)})});
onAct("dw-res",()=>{const z=resumeFor(app());if(z)leave(()=>{shut();resSel=z.id;if(typeof resMode!=="undefined")resMode="view";if(typeof resDraft!=="undefined")resDraft=null;show("res","list");renderResumes()})});
onAct("dw-word",async()=>{const z=resumeFor(app());if(!z)return;try{await needDocx()}catch(e){}downloadResume(z)});
onAct("dw-letter",()=>{const z=resumeFor(app());if(z)copyText(String(z.letter||""),"Letter copied")});
onAct("dw-build",()=>{const r=app();if(r)leave(()=>{const link=safeUrl(r.link),jd=jdText(r).length>=300?jdText(r):"";shut();
  if(typeof quickResume==="function"){quickResume({link,jd,company:r.company||"",role:r.role||"",appId:r.id});return}
  show("res","list");const q=$("qrIn");if(!q)return;q.value=[link,jd].filter(Boolean).join("\n\n")||[r.role,r.company].filter(has).join(" at ");q.dispatchEvent(new Event("input",{bubbles:true}));setTimeout(()=>{q.scrollIntoView({block:"center"});q.focus({preventScroll:true})},60)})});
onAct("dw-cloud",async b=>{const r=app();if(!r)return;b.disabled=true;const link=safeUrl(r.link);
  if(await addRequest({type:"build_resume",text:`Build a tailored resume for ${r.role||"this job"} at ${r.company||"this company"}${r.location?" ("+r.location+")":""}.${link?" Link: "+link:""}`,job:{app_id:r.id,company:r.company||"",role:r.role||"",location:r.location||"",link,source:r.source||""}}))toast(queuedMsg());
  b.disabled=false;setTimeout(()=>{sync();land()},150)});
onAct("dw-prep",()=>{const r=app();if(!r)return;if(typeof window.openAssistant==="function")window.openAssistant(`Help me prepare for my interview for ${r.role} at ${r.company}. What will they ask, and what should I say?`);else goBox("notes")});
onAct("dw-person",()=>{const r=app();if(!r)return;const c=contacts.find(x=>x.id===r.contact_id);openContact(c||{name:r.contact_name||"",email:r.contact_email||"",company:r.company||"",app_id:r.id},true)});
onAct("dw-del",async b=>{const r=app();if(!r)return;if(!canEdit){roMsg();return}if(!col){toast("Sign in to claude.ai to save changes");return}if(!tap2(b,"Tap again to delete"))return;const{id,...copy}=r;b.disabled=true;going=id;
  try{await col.doc(id).delete()}catch(e){b.disabled=false;going="";noteDenied(e);toast("Couldn't delete: "+(e.message||e.code||"try again"));return}
  drop();shut();drafts.delete(id);rows=rows.filter(x=>x.id!==id);renderAll();
  toast(`Deleted ${r.role||"the application"}${r.company?" at "+r.company:""}`,()=>col.doc(id).set(copy).then(()=>{if(!rows.some(x=>x.id===id))rows=[...rows,{id,...copy}];renderAll()},e=>{noteDenied(e);toast("Couldn't put it back: "+(e.message||e.code||"try again"))}))});

/* ---------- typing ---------- */
box.addEventListener("input",e=>{const el=e.target;if(el.id==="d-note"){grow(el);fail="";ask=null;bar();return}if(!el.name||!el.closest("#dform"))return;
  /* picking a contact fills in the name and email, unless something else was typed there */
  if(el.name==="contact_id"){const c=contacts.find(x=>x.id===el.value)||{},old=contacts.find(x=>x.id===(el.dataset.was??el.dataset.init))||{};["name","email"].forEach(k=>{const i=$("d-contact_"+k);if(!i.value.trim()||i.value===(old[k]||""))setBox(i,c[k]||"")});el.dataset.was=el.value}
  setErr(el,"");look(el);fail="";ask=null;bar();
  /* an applied job always has a follow-up date: say what an empty box means */
  if(el.name==="follow_up"&&!read(el)){const r=app(),h=$("d-follow_up-e");if(r&&r.status==="applied"&&r.date&&!half(el)){h.hidden=false;h.className="err hint";h.textContent=`Empty means ${days(followDays())} after you applied.`}}});
box.addEventListener("change",e=>{const el=e.target;if(el.name&&el.type==="url"&&el.closest("#dform")&&read(el)!==el.dataset.init){const w=wrong(el);if(w)setErr(el,...w)}});
box.addEventListener("focusout",e=>{const el=e.target;if(el.name&&el.closest("#dform")){const was=el.hasAttribute("data-half"),now=half(el);look(el);if(now)setErr(el,...wrong(el));else if(was)setErr(el,"");el.toggleAttribute("data-half",now);if(now||was)bar()}
  setTimeout(()=>{if(on())fill()},0)});
box.addEventListener("toggle",e=>{if(e.target.open)e.target.querySelectorAll("textarea").forEach(grow)},true);
box.addEventListener("submit",async e=>{e.preventDefault();
  if(e.target.id==="dform"){const g=ask&&ask.go;const ok=await save();if(ok){const n=g||later;later=null;ask=null;if(n)n();else{bar();land()}}return}
  if(e.target.id!=="dNoteForm")return;const r=app(),b=$("d-note"),note=noteText();if(!r)return;if(!note){b.focus();return}
  const s=e.target.querySelector("button");s.disabled=true;const p={activity:withAct(r,{type:"note",note}),updated:nowISO()};
  if(await patch(r.id,p,"Note added",undoOf(r,p))){if(noteText()===note)b.value="";grow(b);renderAll()}s.disabled=!canEdit;bar();if(on()&&canEdit)b.focus({preventScroll:true})});
/* Enter adds the note, Shift and Enter makes a new line */
box.addEventListener("keydown",e=>{if(e.key==="Enter"&&e.target.id==="d-note"&&!e.shiftKey&&!e.isComposing){e.preventDefault();e.target.form.requestSubmit()}});
document.addEventListener("keydown",e=>{if(e.key==="Enter"&&e.target.id==="dwWhy"&&!e.isComposing){e.preventDefault();const b=document.querySelector("#ajSheetB [data-act=dw-ended]");if(b)b.focus()}});
/* a wheel over a number box scrolls the drawer, it never changes the number */
box.addEventListener("wheel",()=>{const a=document.activeElement;if(a&&a.type==="number"&&box.contains(a))a.blur()},{passive:true});
box.addEventListener("scroll",e=>{if(e.target.id==="dwBody")box.classList.toggle("scrolled",e.target.scrollTop>4)},{capture:true,passive:true});

/* ---------- live data, other screens, keys, the dark area ---------- */
document.addEventListener("aj:rows",()=>{if(!on())return;if(app())sync();else if(openId&&openId!==going)toast("This application was removed")});
/* another screen was opened from on top of the drawer: get out of its way, and keep what was typed */
document.addEventListener("aj:view",()=>{if(!on())return;if(unsaved())toast("Your changes are kept. Open the application again to save them.");shut()});
/* everything that can hold the keyboard. What is inside a folded group doesn't count */
const inShut=el=>{for(let d=el.closest("details:not([open])");d;d=d.parentElement&&d.parentElement.closest("details:not([open])"))if(!(el.tagName==="SUMMARY"&&el.parentElement===d))return true;return false};
const stops=root=>[...root.querySelectorAll("a[href],button,input,select,textarea,summary")].filter(el=>!el.disabled&&el.type!=="hidden"&&el.tabIndex>=0&&seen(el)&&!inShut(el));
/* Ctrl K goes to the search box, unless 23_search.js already took the key */
addEventListener("keydown",e=>{if(!e.defaultPrevented&&(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();if(!on()&&!winOn()&&!over()&&$("q"))$("q").focus()}});
document.addEventListener("keydown",e=>{if(e.defaultPrevented)return;
  if(e.key!=="Escape"&&e.key!=="Tab"||over())return;const root=winOn()?win:on()?box:null;if(!root)return;
  if(e.key==="Escape"){if(winOn())shutWin();else if(ask)stay();else leave(shut);return}
  const f=stops(root),a=document.activeElement;if(!f.length){e.preventDefault();return}const first=f[0],last=f[f.length-1];
  if(!root.contains(a)||a===document.body){e.preventDefault();(e.shiftKey?last:first).focus()}
  else if(e.shiftKey&&(a===first||(a.tabIndex<0&&!f.some(x=>x.compareDocumentPosition(a)&4)))){e.preventDefault();last.focus()}
  else if(!e.shiftKey&&a===last){e.preventDefault();first.focus()}});
shade.addEventListener("click",()=>{if(winOn())shutWin();else leave(shut)});
/* #modal belongs to several forms: remember where the keyboard was when one opens, and go back there when it closes */
let winFrom=null,winWas=false;
new MutationObserver(()=>{const o=winOn();if(o===winWas)return;winWas=o;if(o){const a=document.activeElement;winFrom=a&&a!==document.body&&!win.contains(a)?a:null;return}
  const t=winFrom;winFrom=null;setTimeout(()=>{if(winOn()||over())return;const a=document.activeElement;if(a&&a!==document.body&&seen(a)&&!win.contains(a))return;if(seen(t))t.focus({preventScroll:true});else land(true)},30)}).observe(win,{attributes:true,attributeFilter:["class"]});
new MutationObserver(()=>{if(!on()&&openId){keep();openId=null}}).observe(box,{attributes:true,attributeFilter:["class"]});
win.addEventListener("click",e=>{if(e.target.closest("[data-close]"))shutWin()});
/* the page stops scrolling while a layer is open (61_drawer.css); --sbw is the width of its scroll bar, so nothing jumps sideways */
const room=()=>{if(!on()&&!winOn())root.style.setProperty("--sbw",Math.max(0,innerWidth-root.clientWidth)+"px")};
if(window.ResizeObserver)new ResizeObserver(room).observe(document.body);addEventListener("resize",room);room();
/* phone: pull the head down to close */
let pull=null;
box.addEventListener("pointerdown",e=>{if(!phone.matches||!e.target.closest(".dh")||e.target.closest("button,a"))return;pull={y:e.clientY,t:Date.now(),d:0};try{box.setPointerCapture(e.pointerId)}catch(x){}});
box.addEventListener("pointermove",e=>{if(!pull)return;pull.d=Math.max(0,e.clientY-pull.y);box.style.transition="none";box.style.transform=`translateY(${pull.d}px)`});
["pointerup","pointercancel"].forEach(n=>box.addEventListener(n,()=>{if(!pull)return;const p=pull;pull=null;box.style.transition=box.style.transform="";if(n==="pointerup"&&(p.d>110||(p.d>36&&Date.now()-p.t<260)))leave(shut)}));
return{open,all,patch,setErr,dName,isEnd};
})();
function openDrawer(id){DW.open(id)}
function closeAll(){DW.all()}
function patchApp(id,patch,msg,undoPrev){return DW.patch(id,patch,msg,undoPrev)}

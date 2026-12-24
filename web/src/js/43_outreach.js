/* ---------- People > Write and Log ----------
   Write is the only email writer of the app: a cold email, a referral ask or a follow-up. It makes drafts. It never sends anything.
   Log keeps what was drafted, sent and answered (collection "outreach") and puts the same in the history of the application.
   For other files:
     openOutreach({type,appId})   opens the writer with everything filled in. type: "email" | "referral" | "follow_up".
                                  Not on the dashboard yet? Give company, role and link instead of appId. contactName and contactEmail are optional
     isTop("Google")              a big company, where a referral helps most
     outreach                     the log from the database (90_boot.js fills it): {type, company, role, link, app_id, person, profile, email,
                                  subject, body | note + message, status: "drafted" | "sent" | "replied", draft_url, created, updated, sent_at, replied_at}
     renderOutreach()             draw the open tab again */
let outreach=[];
const TOPCO=["google","microsoft","amazon","ibm","intel","oracle","sap","cisco","siemens","bosch","samsung","sony","toyota","volvo","airbus","boeing","maersk","dhl","nestlé","unilever","coca-cola","pepsico","procter","danone","ikea","walmart","carrefour","nike","adidas","pfizer","novartis","roche","bayer","johnson & johnson","hsbc","allianz","axa","deloitte","marriott","hilton"];  // a general example
const TOP_RE=new RegExp("(^|[^a-z])("+TOPCO.map(t=>t.replace(/[.*+?^${}()|[\]\\]/g,"\\$&")).join("|")+")([^a-z]|$)","i");
const isTop=company=>TOP_RE.test(String(company||""));

const Wr=(()=>{
const ROWS=15,MAIL=/^[^\s@]+@[^\s@]+\.[^\s@]+$/,DOCX="application/vnd.openxmlformats-officedocument.wordprocessingml.document",GMAIL="https://mail.google.com/mail/u/0/#drafts";
const TYPE={email:"Cold email",referral:"Referral ask",follow_up:"Follow-up"},STAT={drafted:["Drafted","gray"],sent:["Sent","blue"],replied:["Replied","green"]};
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k),typeOf=o=>own(TYPE,o.type)?o.type:"email",statOf=o=>own(STAT,o.status)?o.status:"drafted";
const tidy=s=>String(s??"").replace(/\s+/g," ").trim(),low=s=>tidy(s).toLowerCase();
const plain=s=>String(s||"").replace(/\r/g,"").replace(/\s*—\s*/g,", ").replace(/ – /g,", ").trim();
/* the one place that knows where the log is kept */
const ocol=()=>dbRef&&dbRef.collection("outreach");
const first=outreach;let slow=false;

/* ----- what is in the form (W) and the drafts (D), one for each type and application. Kept in this browser ----- */
const EMPTY={type:"email",appId:"",company:"",role:"",link:"",name:"",email:"",profile:"",head:"",res:"",say:""},ME=["company","role","link","name","email","profile","head"];
let D={},W={...EMPTY},mine={};
function readKept(){const old=store.get(clientKey("aj-write"),null)||{};D=old.d&&typeof old.d==="object"?old.d:{};W={...EMPTY};Object.keys(EMPTY).forEach(k=>{if(old.w&&typeof old.w[k]==="string")W[k]=old.w[k]});W.type=typeOf(W);mine=old.own&&typeof old.own==="object"?old.own:{}}
readKept();
let busy=null,saving=false,fail="",tell="",hunt=null,seek=false;
const slot=()=>W.type+"|"+(W.appId||"own"),cur=()=>D[slot()]||{},set=(s,p)=>{D[s]={...D[s],...p,at:nowISO()}};
let kT=0;const keepNow=()=>{clearTimeout(kT);kT=0;const l=Object.keys(D).sort((a,b)=>String(D[b].at).localeCompare(String(D[a].at)));l.slice(12).forEach(k=>delete D[k]);store.set(clientKey("aj-write"),{w:W,own:mine,d:D})},keep=()=>{clearTimeout(kT);kT=setTimeout(keepNow,300)};
/* another person has their own texts; what is being written stops */
onClientLeave(()=>{if(busy){busy.abort();busy=null}keepNow()});onClient(()=>{fail=tell="";hunt=null;saving=false;readKept()});
const app=()=>W.appId?rows.find(r=>r.id===W.appId):null,entry=id=>id?outreach.find(o=>o.id===id):null;
/* the person on an application */
const personOn=r=>{const c=contacts.find(x=>x.id===r.contact_id)||{};return{name:tidy(r.contact_name||c.name),email:tidy(r.contact_email||c.email)}};
function fill(o){if(busy)busy.abort();if(!W.appId)ME.forEach(k=>{mine[k]=W[k]});const r=o.appId&&rows.find(x=>x.id===o.appId),on=r?personOn(r):{name:"",email:""};
  /* another person than the one on the application never gets that address */
  const who=o.contactName||o.contactEmail?{name:tidy(o.contactName),email:tidy(o.contactEmail)||(low(o.contactName)===low(on.name)?on.email:"")}:on;
  W={...EMPTY,type:own(TYPE,o.type)?o.type:W.type,appId:r?r.id:"",company:tidy(r?r.company:o.company),role:tidy(r?r.role:o.role),link:safeUrl(r?r.link:o.link),...who};
  fail=tell="";hunt=null;keep()}
function open(o){o=o||{};
  /* only a type: the job that is in the form stays */
  if(!o.appId&&!o.company&&!o.contactName&&!o.contactEmail){if(own(TYPE,o.type)){if(busy)busy.abort();W.type=o.type;fail=tell="";keep()}show("out","write");return}
  fill(o);
  /* a job that isn't on the dashboard: an old draft for another job goes */
  if(!W.appId&&(o.company||o.contactName)){const d=cur();if(coKey(d.co)!==coKey(W.company)||low(d.job)!==low(W.role))delete D[slot()]}
  show("out","write");scrollTo({top:0})}

/* ----- the resume that goes with it ----- */
const files=()=>resumes.filter(r=>r&&r.md);
const guess=()=>{if(W.type!=="email"||!W.company)return"";const z=resumeFor(app()||{company:W.company,role:W.role});return z&&z.md?z.id:""};
const resId=()=>W.res==="none"?"":W.res&&files().some(r=>r.id===W.res)?W.res:guess();

/* ----- the text ----- */
const site=()=>pfVal("linkedin").replace(/^https?:\/\/(www\.)?/i,"").replace(/\/$/,"");
const sign=()=>["Best regards,",pfName()==="You"?"":pfName(),pfVal("phone"),pfVal("email"),site()].filter(Boolean).join("\n");
const BYE=/^((best|kind|warm|warmest|many|with|sincere) )*(regards|wishes|thanks|thank you|thanks again|cheers|sincerely|yours|yours sincerely|yours faithfully|all the best|best|talk soon)?$/i;
/* the signature is added here, so a goodbye and a name from the AI go */
function unsign(t){const L=t.trim().split("\n"),bits=[pfName(),pfVal("phone"),pfVal("email"),site(),pfFirst()].filter(Boolean).map(x=>new RegExp(x.replace(/[.*+?^${}()|[\]\\]/g,"\\$&"),"gi"));
  const gone=l=>BYE.test(bits.reduce((s,x)=>s.replace(x," "),l).replace(/https?:\/\/(www\.)?/gi," ").replace(/[^\p{L}\p{N}]+/gu," ").trim());while(L.length>1&&gone(L[L.length-1]))L.pop();return L.join("\n").trim()}
/* the answer: "Subject: ..." and then the email. Also takes {"subject","body"} from another AI */
function read(t){t=String(t||"").replace(/^\s*```[a-z]*[ \t]*\n?/i,"").replace(/\n?```\s*$/,"").trim();if(t[0]==="{")try{const j=aiJson(t);if(j&&j.body)return{subject:tidy(plain(j.subject)),body:plain(j.body)}}catch(e){}
  const L=t.split("\n"),i=L.slice(0,6).findIndex(x=>/^[\s*#>]*subject\b[^:]{0,12}:/i.test(x));if(i<0)return{subject:"",body:plain(t)};
  return{subject:tidy(plain(L[i].replace(/^[^:]*:/,"").replace(/[*"“”]/g,""))),body:plain(L.slice(i+1).join("\n").replace(/^[\s*]*(email|body|message)\s*:?\**\s*\n/i,""))}}
/* what the AI needs to know about this job */
function facts(){const r=app()||{},ref=W.type==="referral",z=resId(),v={company:W.company,role:W.role,job_link:W.link,today:T,things_to_mention:W.say};
  if(ref)v.person=W.name?W.name+(W.head?` (${W.head})`:""):"an employee, name not known";else{v.name=W.name;v.resume_attached=z?"yes, as a Word file":"no, do not say that one is attached"}
  if(W.type==="follow_up"){v.applied=r.date||"";const iv=r.status==="interview"||r.status==="offer";
    v.situation=[iv?"after an interview"+(r.iv_when?" on "+String(r.iv_when).slice(0,10):""):"",r.email_tone==="positive"&&r.email_summary?"they wrote: "+r.email_summary:"",r.followed_up?"already followed up once"+(r.followed_up_at?" on "+String(r.followed_up_at).slice(0,10):""):""].filter(Boolean).join("; ")}
  else if(["applied","interview"].includes(r.status))v.already_applied="yes"+(r.date?", on "+r.date:"");
  if(r.jd)v.posting=String(r.jd).slice(0,4000);return v}
const MAILOUT='Plain text, no JSON. The first line is "Subject: " and the subject, 3 to 6 words. Then an empty line. Then the email. End with the last sentence of the email: no "Best regards", no name, no phone number, because the app adds the signature. No brackets to fill in. If you do not know the name, start with "Hi there,".';
async function write(){if(busy){busy.abort();return}
  if(!W.company){fail="Pick a job, or type a company first.";form();$(W.appId?"owApp":"owCo").focus();return}
  if(!sample){fail=aiOff();form();return}
  const s=slot(),was=D[s],ref=W.type==="referral",co=W.company,job=W.role,ctl=busy=new AbortController();fail=tell="";
  const stop=new Promise((_,no)=>ctl.signal.addEventListener("abort",()=>no({code:"cancelled"}))),o={modelTier:"default",cache:false,signal:ctl.signal};
  const log=was&&entry(was.logId),keepLog=log&&statOf(log)==="drafted"?{logId:log.id}:{},done=p=>{D[s]={...keepLog,...p,co,job,at:nowISO()}};
  form();const R=$("owR").getBoundingClientRect();if(R.top>innerHeight*.6&&aiMode()!=="paste")$("owR").scrollIntoView({behavior:"smooth",block:"start"});
  try{if(ref){const a=await Promise.race([sample.json(promptText("referral",facts(),{out:'JSON only: {"note": "about 280 characters, never more than 300", "message": "90 words or fewer"}'}),o),stop]);if(!a||!(a.note||a.message))throw{code:"bad_answer"};done({note:plain(a.note),message:plain(a.message)})}
    else{let q=0;const a=await Promise.race([sample(promptText(W.type==="email"?"cold_email":"follow_up",facts(),{out:MAILOUT}),{...o,onText:x=>{if(q||busy!==ctl)return;q=requestAnimationFrame(()=>{q=0;if(busy===ctl){done(read(x.text));if(slot()===s)form()}})}}),stop]);
      const m=read(a&&a.text);if(!m.body)throw{code:"bad_answer"};done({subject:m.subject||(job?job+" role":"Application"),body:unsign(m.body)+"\n\n"+sign()})}}
  catch(e){if(was)D[s]=was;else delete D[s];if(!e||!e.code)console.error(e);fail=e&&e.code==="cancelled"?"":aiErr(e)}
  finally{if(busy===ctl)busy=null;keep();draw()}}

/* ----- Gmail draft, and the log ----- */
const b64=blob=>new Promise((ok,no)=>{const f=new FileReader();f.onload=()=>ok(String(f.result).split(",")[1]);f.onerror=()=>no({code:"file"});f.readAsDataURL(blob)});
/* the draft as it is now: the same text and address again would only make a second copy in Gmail */
const mark=()=>[W.email,cur().subject||"",cur().body||"",resId()].join("\u0001");
const docOf=()=>{const d=cur();return{type:W.type,company:W.company,role:W.role,link:W.link,app_id:W.appId||"",person:tidy(W.name),profile:W.profile,email:W.type==="referral"?"":tidy(W.email),...(W.type==="referral"?{note:d.note||"",message:d.message||""}:{subject:d.subject||"",body:d.body||""})}};
const canLog=()=>!!dbRef&&canEdit;
async function gmail(){const s=slot(),w=docOf(),sig=mark(),z=files().find(r=>r.id===resId());
  if(w.email&&!MAIL.test(w.email)){tell=note("Check the email address, or leave it empty.","red");form();$("owMail").focus();return}
  saving=true;tell="";form();
  try{const a={subject:w.subject,body:w.body};if(w.email)a.to=[w.email];
    if(z){let f=resumeFile(z,"resume");if(!/\.docx$/i.test(f))f+=".docx";let file;try{await needDocx();file=await buildDocx(z.md,"resume",z)}catch(e){throw{code:"file"}}a.attachments=[{content:await b64(file),filename:f,mimeType:DOCX}]}
    const{data}=await mcpAsk("Gmail","create_draft",a,{wait:90000}),url=safeUrl(data.viewUrl||data.view_url)||GMAIL,at=nowISO();set(s,{saved:sig,url});
    tell=note(`Draft saved in Gmail. ${w.email?"Read it and send it yourself.":"Add the address there, then send it yourself."} <a href="${esc(url)}" target="_blank" rel="noopener">Open the draft</a>`,"green");
    if(canLog())try{const o=entry(D[s].logId);if(o&&statOf(o)==="drafted")await ocol().doc(o.id).update({...w,draft_url:url,updated:at});else set(s,{logId:(await ocol().add({...w,status:"drafted",draft_url:url,created:at,updated:at})).id});
      await hist(w.app_id,{type:"email",note:`${TYPE[w.type]} drafted in Gmail${w.person?" for "+w.person:""}${w.subject?": "+w.subject:""}`})}
    catch(e){noteDenied(e);toast("The draft is in Gmail, but it couldn't be added to the log")}}
  catch(e){const c=mcpCode(e);tell=note(c==="file"?"Couldn't make the Word file of the resume. Try again, or pick None under Attach a resume.":esc(mcpMsg(e,"Gmail"))+(["server_unavailable","upstream_error","timeout"].includes(c)?" Look in your Gmail drafts first: it may be there already.":"")+" "+mcpHelp(e),"red")}
  finally{saving=false;keep();form()}}
/* the same line in the history of the application. Gives back an undo */
async function hist(id,line,extra){const r=id&&rows.find(x=>x.id===id);if(!r||!col||!canEdit)return null;const activity=withAct(r,line),was=Object.fromEntries(Object.keys(extra||{}).map(k=>[k,r[k]===undefined?null:r[k]])),at=activity[activity.length-1].at;
  return await patchApp(id,{...extra,activity,updated:nowISO()})?()=>col.doc(id).update({...was,activity:ppUnlog(id,at),updated:nowISO()}):null}
/* drafted, sent or replied: in the log, on the application and on the contact, with one undo for all of it. fresh = the log row was made just now */
async function setStat(o,to,fresh){const was=statOf(o),t=typeOf(o),at=nowISO();if(was===to&&!fresh)return;if(!canLog()){roMsg();return}
  const back={status:was,sent_at:o.sent_at||null,replied_at:o.replied_at||null,updated:o.updated||at};
  try{await ocol().doc(o.id).update({status:to,updated:at,...(to==="sent"?{sent_at:o.sent_at||at,replied_at:null}:to==="replied"?{replied_at:at}:{sent_at:null,replied_at:null})})}
  catch(e){noteDenied(e);toast(isDeniedErr(e)?"View only: your account can't change the log":"Couldn't save it. Try again.");draw();return}
  const who=o.person?" to "+o.person:"",r=o.app_id&&rows.find(x=>x.id===o.app_id);let h=null,c=null,cWas=null;
  if(to==="sent"&&was==="drafted")h=await hist(o.app_id,t==="follow_up"?{type:"follow_up",note:"Follow-up sent"+who}:t==="referral"?{type:"note",note:`Asked ${o.person||"someone"} for a referral`}:{type:"email",note:"Cold email sent"+who+(o.subject?": "+o.subject:"")},t==="follow_up"?{followed_up:true,followed_up_at:at}:null);
  else if(to==="replied")h=await hist(o.app_id,{type:"email",note:(o.person||o.company||"They")+" replied"});
  else if(to==="drafted"&&t==="follow_up"&&r&&r.followed_up)h=await hist(o.app_id,{type:"note",note:"Follow-up not sent yet"},{followed_up:false,followed_up_at:null});
  if(to!=="drafted"&&ccol&&(o.person||o.email)){c=Ppl.find({name:o.person,email:o.email,company:o.company});if(c&&!(c.last_contact>=T)){cWas=c.last_contact||null;await ccol.doc(c.id).update({last_contact:T,updated:at}).catch(noteDenied)}else c=null}
  toast(to==="drafted"?"Back to drafted":"Marked as "+to,async()=>{try{if(fresh)await ocol().doc(o.id).delete();else await ocol().doc(o.id).update(back);if(h)await h();if(c)await ccol.doc(c.id).update({last_contact:cWas})}catch(e){noteDenied(e);toast("Couldn't undo it. Try again.")}})}
/* he sent it himself, in Gmail or on LinkedIn */
async function sent(){const s=slot(),w=docOf(),o=entry(cur().logId),at=nowISO();if(!canLog()||saving)return;saving=true;form();
  try{if(o){await ocol().doc(o.id).update(w);await setStat({...o,...w},"sent")}else{const id=(await ocol().add({...w,status:"drafted",draft_url:cur().url||"",created:at,updated:at})).id;set(s,{logId:id});await setStat({...w,id,status:"drafted"},"sent",true)}}
  catch(e){noteDenied(e);toast(isDeniedErr(e)?"View only: your account can't change the log":"Couldn't save it. Try again.")}
  finally{saving=false;keep();form()}}

/* ----- drawing: Write ----- */
const note=(html,c)=>`<div class="fd-note" data-c="${c}">${ico("i-info")}<div>${html}</div></div>`;
const put=(b,h)=>{if(b.owHtml!==h){b.owHtml=h;redraw(b,h)}};
const val=(i,v)=>{if(i!==document.activeElement&&i.value!==v)i.value=v};
const opts=(s,h,v)=>{if(s.owHtml!==h){s.owHtml=h;s.innerHTML=h}if(s.value!==v)s.value=v};
const grow=t=>{if(t.offsetParent===null)return;t.style.height="auto";t.style.height=t.scrollHeight+2+"px"};
function jobOpts(){const t=r=>[r.company,r.role].filter(Boolean).join(" · ")||"No name",o=r=>`<option value="${esc(r.id)}">${esc(t(r))}</option>`,by=(a,b)=>String(appDay(b)).localeCompare(String(appDay(a))),l=rows.slice().sort(by);
  const due=W.type==="follow_up"?l.filter(isDue):[],shut=r=>CLOSED.has(r.status)||r.status==="rejected",G=[["Follow-up due",due],["Active",l.filter(r=>!shut(r)&&!due.includes(r))],["Closed",l.filter(shut)]];
  /* the applications may still be loading: show the one that was picked */
  return`<option value="">Another job</option>`+(W.appId&&!l.some(r=>r.id===W.appId)?o({id:W.appId,company:W.company,role:W.role}):"")+G.map(([n,g])=>g.length?`<optgroup label="${n}">${g.map(o).join("")}</optgroup>`:"").join("")}
function resOpts(){const l=files().slice().sort((a,b)=>String(a.company||"").localeCompare(String(b.company||""))),o=r=>`<option value="${esc(r.id)}">${esc([r.company,r.role].filter(Boolean).join(" · ")||"Resume")}</option>`;return`<option value="none">None</option>`+l.map(o).join("")}
/* one line above the button: what went wrong, or a better way */
function hint(){const r=app(),tip=t=>`<p class="ow-tip">${t}</p>`,to=(t,l)=>`<button type="button" class="foldbtn" data-act="w-to" data-arg="${t}">${l}</button>`;
  if(fail)return note(esc(fail),"red");if(!sample)return note(esc(aiOff())+" You can still type the text yourself.","gray");
  if(W.type==="follow_up"&&r&&["shortlisted","tailored"].includes(r.status))return tip(`You haven't applied for this job yet. ${to("email","Write a cold email instead")}`);
  if(W.type==="email"&&isTop(W.company))return tip(`At a big company a referral works better. ${to("referral","Ask for a referral instead")}`);return""}
/* things that are easy to miss in the text */
function checks(d){const t=d.body||"",gap=(t.match(/\[[^\]\n]{2,40}\]/)||[])[0],out=[];if(busy||W.type==="referral")return"";
  if(!resId()&&/\b(attached|attaching|i've attached|attachment)\b/i.test(t))out.push("The text says something is attached, but no resume is picked.");if(gap)out.push(`Fill in ${gap} first.`);return out.length?note(esc(out.join(" ")),"orange"):""}
function form(){if(!viewOn("out")||tabOf("out")!=="write")return;const root=$("ow");
  if(W.appId&&rows.length&&!app()){const s=slot();W.appId="";if(D[s]){D[slot()]=D[s];delete D[s]}}
  const ref=W.type==="referral",d=cur(),o=entry(d.logId),r=app();
  $("owType").querySelectorAll("[data-pick]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.pick===W.type)));
  opts($("owApp"),jobOpts(),W.appId);opts($("owRes"),resOpts(),resId()||"none");
  root.querySelectorAll("[data-own]").forEach(x=>{x.hidden=!!W.appId});root.querySelectorAll("[data-mail]").forEach(x=>{x.hidden=ref});root.querySelectorAll("[data-ref]").forEach(x=>{x.hidden=!ref});
  root.querySelectorAll("[data-w]").forEach(i=>val(i,W[i.dataset.w]));root.querySelectorAll("[data-t]").forEach(i=>{val(i,d[i.dataset.t]||"");i.readOnly=!!busy;if(i.tagName==="TEXTAREA")grow(i)});
  put($("owHint"),hint());
  const go=$("owGo");go.classList.toggle("ghost",!!busy);put(go,busy?`<i class="fd-spin" aria-hidden="true"></i><span>Stop writing</span>`:`${ico("i-spark")}<span>${d.body||d.note?"Write it again":"Write it"} with ${esc(aiName())}</span>`);
  $("owH").textContent="Draft"+(W.name?` for ${tidy(W.name)}`:W.company?` for ${W.company}`:"");
  const n=(d.note||"").length,c=$("owCount");c.textContent=n?`${n} of 300`:"";c.dataset.c=n>300?"red":"gray";
  const has=ref?!!(d.note||d.message):!!(d.body||"").trim(),same=d.saved&&d.saved===mark(),gone=o&&statOf(o)!=="drafted";
  root.querySelectorAll(`[data-act="w-copy"]`).forEach(b=>{b.disabled=!!busy||!d[b.dataset.arg]});
  const sv=$("owSave");sv.disabled=!mcp||!has||!!busy||saving||!!same;put(sv,`${ico(same?"i-check":"i-mail")}<span>${saving?"Saving":same?"Saved in Gmail":d.saved?"Save as a new Gmail draft":"Save as Gmail draft"}</span>`);
  const st=$("owSent");st.disabled=!has||!!busy||saving||!canLog()||!!gone;put(st,`${gone?ico("i-check"):""}<span>${gone?STAT[statOf(o)][0]:"I sent it"}</span>`);
  const who=tidy(W.name),add=has&&!busy&&who&&canLog()&&(same||gone)&&contacts.length+1&&!Ppl.find({name:who,email:W.email,company:W.company});
  put($("owSt"),checks(d)+tell+(!ref&&!mcp&&has?note("Gmail isn't connected in this view. Copy the text instead.","gray"):"")+(gone?`<p class="sub">Marked as ${statOf(o)}${o.sent_at?" on "+fmt(o.sent_at):""}. It is in the log.</p>`:"")+(add?`<button type="button" class="btn ghost sm" data-act="w-keep">${ico("i-user")}<span>Save ${esc(who)} to contacts</span></button>`:""));
  side();waitRes()}
/* resumes have no event of their own: look again until they are in */
const res0=resumes;let rT=0;function waitRes(){if(resumes!==res0||!dbRef||rT)return;rT=setTimeout(()=>{rT=0;form()},1200)}
/* find someone: LinkedIn itself, or public profiles with Firecrawl */
const liUrl=(kw,net)=>`https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(kw)}${net?`&network=${encodeURIComponent(JSON.stringify([net]))}`:""}&origin=FACETED_SEARCH`;
function side(){const co=W.company,ref=W.type==="referral",L=[["Recruiters",()=>liUrl(co+" recruiter talent acquisition","")],["Your connections",()=>liUrl(co,"F")],["Their connections",()=>liUrl(co,"S")]];
  $("owFindT").textContent=co?`Find someone at ${co}`:"Find someone to write to";
  put($("owLi"),(co?"":`<p class="sub">Pick a job or type a company first.</p>`)+`<div class="toolbar">${L.map(([l,u])=>co?`<a class="btn ghost sm" href="${esc(u())}" target="_blank" rel="noopener">${l}${ico("i-ext")}</a>`:`<button type="button" class="btn ghost sm" disabled>${l}${ico("i-ext")}</button>`).join("")}</div>
    <button type="button" class="btn ghost sm" data-act="w-find"${!co||!mcp||seek?" disabled":""}>${seek?`<i class="fd-spin" aria-hidden="true"></i>`:ico("i-search")}<span>${seek?"Searching":ref?"Show colleagues here":"Show recruiters here"}</span></button>${mcp?"":`<p class="sub">Searching here needs the Firecrawl connector.</p>`}`);
  put($("owPpl"),!hunt?"":hunt.html||`<ul class="ow-ppl">${hunt.l.map((p,i)=>`<li><div><b>${esc(p.name)}</b><span class="sub">${esc(p.headline)}</span></div><a class="btn ghost sm" href="${esc(p.url)}" target="_blank" rel="noopener">Profile${ico("i-ext")}</a><button type="button" class="btn sm" data-act="w-use" data-arg="${i}">Use</button></li>`).join("")}</ul>`)}
/* "Sarah Byrne - Recruiter - Acme | LinkedIn" */
const profile=w=>{const url=safeUrl(w.url).split("?")[0],t=tidy(w.title).replace(/\s*[|-]\s*LinkedIn.*$/i,"").split(/\s+[-–|]\s+/);return/linkedin\.com\/in\//i.test(url)&&t[0]&&t[0].length<60?{name:t[0],headline:t.slice(1).join(" · ")||tidy(w.description).slice(0,120),url}:null};
async function find(){const co=W.company,ref=W.type==="referral",at=Find.home(),q=x=>`"${String(x).replace(/"/g,"")}"`;if(!co||seek)return;seek=true;hunt=null;side();
  const words=ref?[...new Set([W.role,...Find.words()].filter(Boolean))].slice(0,4).map(q):['"talent acquisition"',"recruiter",'"talent partner"'];
  try{const l=(await fireSearch(`site:linkedin.com/in ${q(co)} (${words.join(" OR ")}) ${at}`,10)).map(profile).filter(Boolean);hunt=l.length?{l}:{html:`<p class="sub">No public profiles found. Try the LinkedIn buttons.</p>`}}
  catch(e){hunt={html:note(esc(mcpMsg(e,"Firecrawl"))+" "+mcpHelp(e),"orange")}}
  finally{seek=false;side()}}

/* ----- drawing: Log ----- */
let filt="all";
const day=o=>o.sent_at||o.created||o.updated,when=o=>day(o)?fmt(day(o)):"";
/* a row that opens one log entry. Also used on the card of a contact */
const line=o=>Kit.nav({act:"l-open",arg:o.id,l:TYPE[typeOf(o)],sub:o.subject||"",val:`${STAT[statOf(o)][0]} ${when(o)}`.trim()});
function logRow(o){const st=statOf(o),who=o.person||o.company||"No name";
  return`<li class="ol-row"><button type="button" class="fd-t" data-act="l-open" data-arg="${esc(o.id)}"><b>${esc(who)}</b><span>${esc([TYPE[typeOf(o)],o.person?o.company:"",o.role].filter(Boolean).join(" · "))}</span></button><span class="ol-d">${when(o)}</span>
    <span class="selw ol-st" data-c="${STAT[st][1]}"><select class="sel" data-chg="l-stat" data-arg="${esc(o.id)}" aria-label="Status of ${esc(who)}"${canLog()?"":" disabled"}>${Object.keys(STAT).map(k=>`<option value="${k}"${k===st?" selected":""}>${STAT[k][0]}</option>`).join("")}</select>${ico("i-chev")}</span></li>`}
function logList(){const b=$("oLog"),bar=$("olBar"),off=window.ajDbState==="none",go=`<button type="button" class="btn ghost sm" data-act="l-new">${ico("i-edit")}<span>Write one</span></button>`;
  const l=outreach.slice().sort((a,b)=>String(day(b)||"").localeCompare(String(day(a)||""))),n=k=>l.filter(o=>statOf(o)===k).length,s=filt==="all"?l:l.filter(o=>statOf(o)===filt);bar.hidden=!l.length;
  put(bar,[["all","All",l.length],...Object.keys(STAT).map(k=>[k,STAT[k][0],n(k)])].map(([k,t,c])=>`<button type="button" class="chipbtn" data-act="l-show" data-arg="${k}" aria-pressed="${k===filt}">${t} ${c}</button>`).join(""));
  put(b,outreach===first?`<div class="card empty">${off?"Open ApplyJet on claude.ai, signed in, to see your log.":slow?"The log is not loading. Check your connection and open ApplyJet again.":"Loading the log"}</div>`
    :!l.length?`<div class="card empty ol-none"><p>Nothing here yet. Drafts you save and messages you sent show up here.</p>${go}</div>`
    :!s.length?`<div class="card empty">${filt==="replied"?"No replies yet.":filt==="sent"?"Nothing marked as sent yet.":"No drafts waiting."}</div>`
    :`<ul class="card ol-list">${more.take("ol",s,ROWS,logList).map(logRow).join("")}${more.li("ol")}</ul>`)}
function openLog(id){const o=entry(id);if(!o)return;const st=statOf(o),t=typeOf(o),r=o.app_id&&rows.find(x=>x.id===o.app_id),url=safeUrl(o.draft_url),k=esc(o.id),ref=t==="referral";
  const text=ref?[["Note",o.note],["Message",o.message]].filter(x=>x[1]):[["",o.body||o.note]].filter(x=>x[1]);
  openSheet({title:o.person||o.company||TYPE[t],body:`<p class="fd-co">${esc([TYPE[t],o.role,o.person?o.company:""].filter(Boolean).join(" · "))}</p>
    <ol class="ol-line">${[["Drafted",o.created,1],["Sent",o.sent_at,st!=="drafted"],["Replied",o.replied_at,st==="replied"]].map(([l,d,on])=>`<li${on?' class="on"':""}><b>${l}</b><span>${on&&d?fmt(d):on?"":"Not yet"}</span></li>`).join("")}</ol>
    ${o.subject?`<div><span class="lbl">Subject</span><p class="ol-sub">${esc(o.subject)}</p></div>`:""}${text.map(([l,x],i)=>`<div>${l?`<span class="lbl">${l}</span>`:""}${fold("ol:"+o.id+i,esc(x),8)}<button type="button" class="foldbtn" data-act="l-copy" data-arg="${k}|${i}">Copy ${l?"the "+l.toLowerCase():"the text"}</button></div>`).join("")}
    <div class="grp-b fd-next">${r?Kit.nav({act:"l-app",arg:r.id,ico:"i-case",l:"Application",sub:r.role||"",val:LABEL[stageKey(r)]||r.status}):""}${o.email?`<button type="button" class="irow inav" data-act="pp-copy" data-arg="${esc(o.email)}">${Kit.icon({ico:"i-mail",tile:"--green"})}${Kit.label({l:"Email address",sub:o.email})}${ico("i-copy","chev")}</button>`:""}${safeUrl(o.profile)?`<a class="irow inav" href="${esc(safeUrl(o.profile))}" target="_blank" rel="noopener">${Kit.icon({ico:"i-user",tile:"--indigo"})}${Kit.label({l:"LinkedIn profile"})}${ico("i-ext","chev")}</a>`:""}${url&&st==="drafted"?`<a class="irow inav" href="${esc(url)}" target="_blank" rel="noopener">${Kit.icon({ico:"i-ext",tile:"--orange"})}${Kit.label({l:"Open the draft in Gmail"})}${ico("i-ext","chev")}</a>`:""}${Kit.button({act:"l-del",arg:o.id,l:"Delete from the log",bad:true,dis:!canLog()})}</div>`,
    foot:`<button type="button" class="btn ghost" data-act="sheet-x">Close</button><button type="button" class="btn" data-act="l-next" data-arg="${k}">${st==="drafted"?"Open in Write":"Write a follow-up"}</button>`})}
async function drop(b){const o=entry(b.dataset.arg);if(!o||!tap2(b,"Tap again to delete"))return;const{id,...copy}=o;b.disabled=true;
  try{await ocol().doc(id).delete();closeSheet();toast("Deleted from the log",()=>ocol().doc(id).set(copy).catch(e=>{noteDenied(e);toast("Couldn't undo it. Try again.")}))}
  catch(e){b.disabled=false;noteDenied(e);toast(isDeniedErr(e)?"View only: your account can't change the log":"Couldn't delete it. Try again.")}}

const draw=()=>{if(!viewOn("out"))return;const t=tabOf("out");if(t==="write")form();else if(t==="log")logList()};

/* ----- taps and typing ----- */
$("ow").addEventListener("input",e=>{const i=e.target,w=i.dataset.w,t=i.dataset.t;if(!w&&!t)return;
  if(w){W[w]=i.value;if(w==="name")W.profile=W.head="";if(w==="company")hunt=null;fail=""}else{set(slot(),{[t]:i.value,co:W.company,job:W.role});if(i.tagName==="TEXTAREA")grow(i)}
  tell="";keep();form()});
addEventListener("resize",()=>{if(viewOn("out")&&tabOf("out")==="write")$("ow").querySelectorAll("textarea[data-t]").forEach(grow)});
const type=t=>{if(busy)busy.abort();W.type=t;fail=tell="";hunt=null;keep();form()};
onAct("w-type",(el,e,v)=>type(v));onAct("w-to",b=>type(b.dataset.arg));
onAct("w-app",(el,e,v)=>{if(v)fill({type:W.type,appId:v});else{if(busy)busy.abort();ME.forEach(k=>{W[k]=typeof mine[k]==="string"?mine[k]:""});W.appId="";W.res="";fail=tell="";hunt=null;keep()}form();if(!v)$("owCo").focus()});
onAct("w-res",(el,e,v)=>{W.res=v;tell="";keep();form()});
onAct("w-write",write);onAct("w-draft",gmail);onAct("w-sent",sent);onAct("w-find",find);
onAct("w-copy",b=>{const k=b.dataset.arg;copyText(cur()[k]||"",{subject:"Subject copied",body:"Email copied",note:"Note copied",message:"Message copied"}[k])});
onAct("w-use",b=>{const p=hunt&&hunt.l&&hunt.l[+b.dataset.arg];if(!p)return;if(p.name!==W.name)W.email="";Object.assign(W,{name:p.name,profile:p.url,head:p.headline});keep();form();toast(W.type==="referral"?p.name+" is in. Now write the ask.":p.name+" is in. Add the email address if you have it.")});
onAct("w-keep",()=>openContact({name:tidy(W.name),email:tidy(W.email),company:W.company,role:"",linkedin:W.profile,app_id:W.appId||null}));
onAct("l-show",b=>{filt=b.dataset.arg;more.reset("ol");logList()});
onAct("l-stat",(el,e,v)=>{const o=entry(el.dataset.arg);if(o)setStat(o,v)});
onAct("l-open",b=>openLog(b.dataset.arg));onAct("l-del",drop);
onAct("l-new",()=>show("out","write"));
onAct("l-copy",b=>{const[id,i]=b.dataset.arg.split("|"),o=entry(id);if(o)copyText(typeOf(o)==="referral"?[o.note,o.message].filter(Boolean)[+i]:o.body||o.note)});
onAct("l-app",b=>{const id=b.dataset.arg;closeSheet();openDrawer(id)});
/* a draft goes back into the writer with its text; after a sent message comes the follow-up */
onAct("l-next",b=>{const o=entry(b.dataset.arg);if(!o)return;const d=statOf(o)==="drafted";closeSheet();open({type:d?typeOf(o):"follow_up",appId:o.app_id,company:o.company,role:o.role,link:o.link,contactName:o.person,contactEmail:o.email});
  if(d&&(o.body||o.note||o.message)){W.profile=o.profile||"";D[slot()]={subject:o.subject||"",body:typeOf(o)==="referral"?"":o.body||o.note||"",note:typeOf(o)==="referral"?o.note||"":"",message:o.message||"",logId:o.id,url:o.draft_url||"",co:W.company,job:W.role,at:nowISO()};keep();form()}});

["aj:ai","aj:mcp","aj:nodb"].forEach(n=>document.addEventListener(n,draw));
onCfg(["ai","profile"],draw);
onDb(()=>setTimeout(()=>{if(outreach===first){slow=true;draw()}},15000));
return{open,draw,line}})();
const openOutreach=o=>Wr.open(o),renderOutreach=()=>Wr.draw();

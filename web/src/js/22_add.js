/* ---------- add an application by hand ----------
   openAdd({company,role,link,location,source,status,date,fit,notes,jd})  opens the form; every value is optional, status can be an extra stage
                                    in markup: data-open-add, or data-open-add="shortlisted" to start on that stage
   findDup(company,role,link)       the application that is already on the dashboard for this job, or null
   httpsCheck(text)                 {ok:true,url} for a link that can be saved, else {ok:false,say,fix}: what is wrong, and the address with https://
   Closing the form by accident (X, Escape, the dark area) keeps what was typed for the next time. Cancel clears it. */
const dupKey=s=>String(s||"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
/* does the address belong to one job? A general careers page (/careers/jobs/all) doesn't: many jobs can share it, so there only company and role count.
   The same rule is in tools/db.py (own_page) */
const ownPage=u=>{const m=String(u||"").toLowerCase().match(/^(?:https?:\/\/)?(?:www\.)?([^/?#]+)([^?#]*)(\?[^#]*)?(#.*)?$/);if(!m)return false;const[,h,p,q="",f=""]=m,s=p+q+(/^#[!/]/.test(f)?f:"");
  return/^(to\.indeed\.com|lnkd\.in|grnh\.se|bit\.ly|t\.co)$/.test(h)?p.length>4:/\d{4,}/.test(s)||/(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{5,}/.test(s)||/(^|\/)(?!page\/)[^/]*\/\d+\/?$/.test(p)
    ||/[?&](jk|vjk|\w*jid|\w*job\w*|id|req\w*|vacancy\w*|posting\w*|position\w*|pid|oid)=[^&]{2,}/.test(q)||p.split("/").some(x=>x.split(/[-_+]|%20/).filter(w=>/[a-z]{2}/.test(w)).length>2)};
const dupLink=u=>{u=safeUrl(u);if(!ownPage(u))return"";u=u.toLowerCase().replace(/^https:\/\/(www\.)?/,"").split("#")[0];const li=u.match(/linkedin\.com\/jobs\/view\/(?:[^/?]*-)?(\d{6,})/);return li?"li"+li[1]:u.replace(/[?&](utm_[a-z]+|trk|ref|refid|trackingid|src|source)=[^&]*/g,"").replace(/[?/]+$/,"")};
function findDup(company,role,link){const l=link?dupLink(link):"",c=dupKey(company),r=dupKey(role);return rows.find(x=>(l&&x.link&&dupLink(x.link)===l)||(c&&r&&dupKey(x.company)===c&&dupKey(x.role)===r))||null}
function httpsCheck(text){const s=String(text||"").trim();if(!s)return{ok:true,url:""};
  const full=u=>{try{return!/\s/.test(u)&&/\.[a-z0-9-]{2,}$/i.test(new URL(u).hostname)}catch(e){return false}};
  if(/^https:\/\//i.test(s))return full(s)?{ok:true,url:s}:{ok:false,say:"This link isn't complete."};
  const fix="https://"+s.replace(/^(http:)?\/\//i,"");if(/^http:\/\//i.test(s)&&full(fix))return{ok:false,say:"This link starts with http://. Only https:// links can be opened from here.",fix};
  if(!/^[a-z][a-z0-9+.-]*:(?!\d)/i.test(s)&&full(fix))return{ok:false,say:"The start of the link is missing.",fix};
  return{ok:false,say:"Paste the whole link. It starts with https://."}}

const ADD=(()=>{
const win=$("modal"),NAMES=["role","company","link","status","date","location","source","fit","notes"];
/* live = the form is open and not saved yet; start = what it opened with; draft = what was typed the last time; extra = the ad text that came along */
let live=false,start={},draft=null,extra="",dupId="",busy=false;onClient(()=>{live=false;draft=null;extra=dupId=""});
clientAsk(()=>draft||live?"You started to add an application. It will be lost.":"");
const el=k=>$("a-"+k),val=k=>(el(k)?el(k).value:"").trim();
const all=()=>Object.fromEntries(NAMES.map(k=>[k,val(k)]));
const core=k=>{const c=COLS.find(x=>x.k===k);return c&&c.base||k};
const row=(k,label,ctl,cls)=>`<div class="irow noic dwf${cls?" "+cls:""}" id="a-${k}-r"><label class="lab" for="a-${k}">${label}</label>${ctl}<div class="err" id="a-${k}-e" hidden></div></div>`;
const inp=(k,label,at)=>row(k,label,`<input class="tinp" id="a-${k}" autocomplete="off" ${at||'type="text" maxlength="500"'}>`);
/* the stages that show on the board, open ones first; a hidden one only when the form was opened for it */
function stages(now){const l=COLS.filter(c=>!c.off||c.k===now).map(c=>c.k);if(!l.includes(now))l.push(now);const o=k=>`<option value="${esc(k)}"${k===now?" selected":""}>${esc(LABEL[k]||k)}</option>`;
  return`<optgroup label="Open">${l.filter(k=>!DW.isEnd(k)).map(o).join("")}</optgroup><optgroup label="Ended">${l.filter(DW.isEnd).map(o).join("")}</optgroup>`}

function form(d,last){win.innerHTML=`<div class="mh"><h2 id="mTitle">Add application</h2><button class="iconbtn" type="button" data-close aria-label="Close">${ico("i-x")}</button></div>
<form class="mbody" id="addForm" novalidate><p class="dwinfo warn" id="a-off" hidden></p>
  ${last?`<p class="dwinfo">${ico("i-back")}<span>This is what you typed last time.</span><button type="button" class="btn ghost sm" data-act="add-clear">Clear</button></p>`:""}
  <div class="grp-b">${inp("role","Role")}${inp("company","Company")}${inp("link","Job link",'type="url" inputmode="url" autocapitalize="off" spellcheck="false" maxlength="2000"')}</div>
  <div id="a-dup" role="status"></div>
  <details class="dwg grp-b" id="a-more"><summary class="irow noic"><span class="lab">More</span><span class="val" id="a-sum"></span>${ico("i-chev","chev")}</summary><div class="dwg-b">${row("status","Stage",`<span class="selw"><select class="sel" id="a-status">${stages(d.status)}</select>${ico("i-chev")}</span>`)}${inp("date","Applied on",'type="date"')}${inp("location","Place")}${inp("source","Source")}${inp("fit","Fit, 0 to 100",'type="number" min="0" max="100" inputmode="numeric"')}${row("notes","Notes",`<textarea class="inp" id="a-notes" rows="2" maxlength="20000"></textarea>`,"tall")}</div></details>
  <p class="err" id="a-fail" role="alert" hidden></p>
  <div class="dwfoot"><button class="btn ghost" type="button" data-act="add-cancel">Cancel</button><button class="btn" type="submit" id="a-go">Add application</button></div></form>`;
  NAMES.forEach(k=>{if(k!=="status")el(k).value=d[k]==null?"":String(d[k])});dupId="";busy=false;live=true;start=all();state();check();
  if(val("link"))linkSay();win.scrollTop=0;win.classList.add("on");$("scrim").classList.add("on");
  setTimeout(()=>{if(live)(["role","company","link"].map(el).find(x=>!x.value)||$("a-go")).focus({preventScroll:true})},60)}
function open(pre){if(!pre||typeof pre!=="object"||pre instanceof Event)pre={};const job=["role","company","link"].some(k=>pre[k]),last=!job&&draft?draft:null;
  const d={status:"applied",date:T,location:pfVal("city"),...(last||{}),...Object.fromEntries(NAMES.filter(k=>pre[k]!=null&&pre[k]!=="").map(k=>[k,pre[k]]))};
  if(!LABEL[d.status])d.status="applied";if(pre.board_stage&&LABEL[pre.board_stage])d.status=pre.board_stage;d.date=/^\d{4}-\d{2}-\d{2}/.test(String(d.date||""))?String(d.date).slice(0,10):"";
  extra=String(pre.jd||"");form(d,!!last)}

/* what the folded part holds, whether it can be saved, and whether this job is already here */
function state(){if(!$("addForm"))return;const st=val("status"),sent=SENT.has(core(st)),d=val("date");el("date-r").hidden=!sent;
  $("a-sum").textContent=[(LABEL[st]||"")+(sent&&d?" "+DW.dName(d):""),val("location"),val("source"),val("fit")?"fit "+val("fit"):"",val("notes")?"notes":""].filter(Boolean).join(", ");
  const why=!col?"Sign in to claude.ai to save applications.":!canEdit?"Your account can only view this dashboard.":"";$("a-off").hidden=!why;$("a-off").textContent=why;
  const go=$("a-go"),l=busy?"Adding…":dupId?"Add anyway":"Add application";go.disabled=!!why||busy;if(go.textContent!==l)go.textContent=l}
function check(){if(!$("addForm"))return;const c=httpsCheck(val("link")),d=findDup(val("company"),val("role"),c.ok?c.url:c.fix||""),id=d?d.id:"";if(id===dupId)return;dupId=id;
  $("a-dup").innerHTML=d?`<div class="dwinfo warn">${ico("i-info")}<span><b>You already have this one</b><br>${esc([d.role,d.company].filter(Boolean).join(" at "))}: ${esc(LABEL[stageKey(d)]||"")}${d.date?(stageKey(d)==="applied"?" ":", applied ")+esc(DW.dName(String(d.date).slice(0,10))):""}</span><button type="button" class="btn ghost sm" data-act="add-open" data-arg="${esc(d.id)}">Open it</button></div>`:"";state()}
const wrong=k=>{const x=el(k),t=val(k);if(k==="role"&&!t)return["Fill in the role."];if(k==="company"&&!t)return["Fill in the company."];
  if(k==="link"){const c=httpsCheck(t);return c.ok?null:[c.say,c.fix]}
  if(k==="fit"&&(x.validity.badInput||(t&&(+t<0||+t>100))))return["Use a number from 0 to 100."];
  if(k==="date"&&x.validity.badInput)return["Finish the date, or clear it."];return null};
const linkSay=()=>{const w=wrong("link");DW.setErr(el("link"),...(w||[""]))};

async function save(){if(busy||!live||!col||!canEdit)return;let first=null;["role","company","link","date","fit"].forEach(k=>{const w=wrong(k);DW.setErr(el(k),...(w||[""]));if(w&&!first)first=el(k)});
  if(first){const m=first.closest("details");if(m)m.open=true;first.focus();first.closest(".irow").scrollIntoView({block:"nearest"});return}
  const v=all(),st=core(v.status),step=st===v.status?{}:{board_stage:v.status},date=SENT.has(st)&&v.date?v.date:null,now=nowISO();
  const doc={company:v.company,role:v.role,location:v.location,status:st,...step,source:v.source,date,follow_up:st==="applied"&&date?addDays(date,followDays()):null,link:v.link,resume:"",notes:v.notes,...(v.fit===""?{}:{fit:Math.round(+v.fit)}),...(extra?{jd:extra}:{}),
    created:now,activity:[{type:"created",from:null,to:st,...(step.board_stage?{stage:v.status}:{}),note:"by hand",at:now}]};
  busy=true;$("a-fail").hidden=true;state();let ref;
  try{ref=await col.add(doc)}catch(e){busy=false;noteDenied(e);const f=$("a-fail");if(f&&live){f.textContent="Couldn't add it: "+(isDeniedErr(e)?"your account can only view this dashboard":e.message||e.code||"try again")+". Your text is still here.";f.hidden=false;state();f.scrollIntoView({block:"nearest"})}else toast("Couldn't add it: "+(e.message||e.code||"try again"));return}
  busy=false;const here=live;live=false;draft=null;if(here)closeAll();const id=ref&&ref.id;
  toast(`Added ${v.role} at ${v.company}`,id?()=>col.doc(id).delete().then(()=>{rows=rows.filter(r=>r.id!==id);renderAll()},e=>{noteDenied(e);toast("Couldn't undo: "+(e.message||e.code||"try again"))}):undefined)}
/* the form is closing: remember it when something was typed */
function keep(){if(!live||!$("addForm"))return;live=false;const v=all();draft=!busy&&NAMES.some(k=>v[k]!==start[k])&&(v.role||v.company||v.link||v.notes)?v:null}

onAct("add-cancel",()=>{live=false;draft=null;closeAll()});
onAct("add-clear",()=>{live=false;draft=null;open()});
onAct("add-open",b=>openDrawer(b.dataset.arg));
document.addEventListener("click",e=>{const b=e.target.closest("[data-open-add]");if(b)open(b.dataset.openAdd?{status:b.dataset.openAdd}:null)});
win.addEventListener("submit",e=>{if(e.target.id==="addForm"){e.preventDefault();save()}});
win.addEventListener("input",e=>{if(!e.target.closest("#addForm"))return;DW.setErr(e.target,"");$("a-fail").hidden=true;check();state()});
win.addEventListener("change",e=>{if(e.target.id==="a-link")linkSay()});
document.addEventListener("aj:rows",()=>{if(live){check();state()}});
return{open,keep};
})();
function openAdd(pre){ADD.open(pre)}

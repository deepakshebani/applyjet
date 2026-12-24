/* ---------- People > Contacts ----------
   Everyone you are in touch with, one row for each person: saved contacts (collection "contacts") and people who are only written
   on an application. A contact keeps app_id, its application. Applications point back with contact_id.
   For other files:
     openContact(contact)                            a saved contact (it has an id): its card, with Edit and Write
     openContact(contact,true)                       the same person, straight to the form
     openContact({name,email,company,role,app_id})   no id: a new contact with these boxes filled in
     contactApps(contact)                            the applications of this person first, then the others at the same company
     renderContacts()                                draw the list again
     coKey("HubSpot Ireland Ltd")                    gives "hubspot": to compare company names
     ppUnlog(id,at)                                  the history of an application without the entry of that moment, for an undo */
const firstWord=s=>String(s||"").toLowerCase().trim().split(/\s+/)[0]||"";
const CO_TAIL=new Set("ltd limited inc incorporated llc llp plc gmbh ag bv nv sa sarl group holdings corp corporation co company ireland irl emea uk europe eu international global".split(" ")),CO_KEYS=new Map();
function coKey(name){const s=String(name||"");let k=CO_KEYS.get(s);if(k==null){const w=s.toLowerCase().normalize("NFKD").replace(/\p{M}/gu,"").replace(/\([^)]*\)/g," ").split(/[^\p{L}\p{N}]+/u).filter(Boolean);k=w.filter((x,i)=>!i||!CO_TAIL.has(x)).join("");CO_KEYS.set(s,k)}return k}
const ppUnlog=(id,at)=>actList(rows.find(r=>r.id===id)).filter(a=>a.at!==at);

const Ppl=(()=>{
const ROWS=15,MAIL=/^[^\s@]+@[^\s@]+\.[^\s@]+$/,NODB="Open ApplyJet on claude.ai, signed in, to ";
const tidy=s=>String(s??"").replace(/\s+/g," ").trim(),low=s=>tidy(s).toLowerCase();
/* "contacts" is replaced when the data arrives: still the first empty list means still loading */
const first=contacts;let q="",slow=false,F=null;onClient(()=>{q="";F=null});

/* ----- who is who ----- */
const keys=p=>({n:low(p.name),f:firstWord(p.name),e:low(p.email),c:coKey(p.company)});
/* the same person: one name at one company, or one email address. An address like jobs@ with another first name is somebody else */
const same=(a,b)=>!!(a.n&&a.n===b.n&&(!a.c||!b.c||a.c===b.c))||!!(a.e&&a.e===b.e&&(!a.f||!b.f||a.f===b.f));
const onApp=r=>({name:r.contact_name,email:r.contact_email,company:r.company});
/* this application has the name of the person on it, without a link */
const named=(r,k)=>!r.contact_id&&!!(r.contact_name||r.contact_email)&&same(k,keys(onApp(r)));
const newest=(a,b)=>String(appDay(b)).localeCompare(String(appDay(a)));
/* {key, c: the saved contact or null, k, name, email, role, company, twins: the same person saved again, apps: their applications} */
function people(){const out=[],byId=new Map();
  contacts.forEach(c=>{const k=keys(c);let p=out.find(x=>same(x.k,k));if(p)p.twins.push(c);else out.push(p={key:c.id,c,k,name:tidy(c.name),email:tidy(c.email),role:tidy(c.role),company:tidy(c.company),twins:[],apps:[]});byId.set(c.id,p)});
  rows.forEach(r=>{let p=r.contact_id&&byId.get(r.contact_id);
    if(!p&&(r.contact_name||r.contact_email)){const k=keys(onApp(r));p=out.find(x=>same(x.k,k));if(!p)out.push(p={key:"app:"+r.id,c:null,k,name:tidy(r.contact_name),email:"",role:"",company:tidy(r.company),twins:[],apps:[]})}
    if(p){p.apps.push(r);if(!p.email)p.email=tidy(r.contact_email)}});
  contacts.forEach(c=>{const r=c.app_id&&rows.find(x=>x.id===c.app_id),p=byId.get(c.id);if(r&&!p.apps.includes(r))p.apps.push(r)});
  out.forEach(p=>{p.apps.sort(newest);if(!p.company&&p.apps[0])p.company=tidy(p.apps[0].company)});
  return out.sort((a,b)=>(a.name||a.email).localeCompare(b.name||b.email,"en",{sensitivity:"base"}))}
const personOf=key=>people().find(p=>p.key===key||p.twins.some(t=>t.id===key));
/* the saved contact with this name, email and company, or nothing */
const find=who=>{const k=keys(who);return contacts.find(c=>same(k,keys(c)))};
function appsOf(c){const k=keys(c),own=[],more=[];rows.forEach(r=>{if((c.id&&r.contact_id===c.id)||(c.app_id&&r.id===c.app_id)||named(r,k))own.push(r);else if(k.c&&k.c===coKey(r.company))more.push(r)});return[...own.sort(newest),...more.sort(newest)]}

/* ----- the list ----- */
const put=(b,h)=>{if(b.ppHtml!==h){b.ppHtml=h;redraw(b,h)}};
function row(p){const n=esc(p.name||p.email),b=p.c?["pp-write","Write",`Write to ${n}`]:["pp-save","Save",`Save ${n}`];
  return`<li class="pp-row">${avatar(p.name||p.email,1)}<button type="button" class="fd-t" data-act="pp-open" data-arg="${esc(p.key)}"><b>${n}</b><span>${esc([p.role,p.company].filter(Boolean).join(" · ")||p.email||"No company yet")}</span></button><button type="button" class="btn ghost sm" data-act="${b[0]}" data-arg="${esc(p.key)}" aria-label="${b[2]}"${!p.c&&!canEdit?" disabled":""}>${b[1]}</button></li>`}
const list=(id,l,title)=>l.length?`<section class="grp">${title?`<h3 class="grp-h">${title}</h3>`:""}<ul class="card pp-list">${more.take(id,l,ROWS,draw).map(row).join("")}${more.li(id)}</ul></section>`:"";
function draw(){const b=$("cgrid");if(!b||!viewOn("out")||tabOf("out")!=="contacts")return;
  const off=window.ajDbState==="none",all=contacts===first?[]:people(),w=low(q).split(" ").filter(Boolean);
  const l=all.filter(p=>{const t=low([p.name,p.company,p.role,p.email,p.c&&p.c.phone,p.c&&p.c.notes].join(" "));return w.every(x=>t.includes(x))}),mine=l.filter(p=>p.c),rest=l.filter(p=>!p.c);
  $("ppFind").hidden=all.length<6&&!q;$("ppAdd").disabled=!canEdit;
  put(b,contacts===first?`<div class="card empty">${off?NODB+"see your contacts.":slow?"Your contacts are not loading. Check your connection and open ApplyJet again.":"Loading your contacts"}</div>`
    :!all.length?`<div class="card empty">No contacts yet. Add a recruiter or a hiring manager. People you write on an application show up here too.</div>`
    :!l.length?`<div class="card empty">Nobody found for “${esc(tidy(q))}”.</div>`
    :`<div class="pp-all">${list("pp",mine,rest.length&&mine.length?"Saved":"")}${list("ppa",rest,"Only on applications")}</div>`)}

/* ----- one person ----- */
const copyRow=(l,v)=>`<button type="button" class="irow noic inav pp-copy" data-act="pp-copy" data-arg="${esc(v)}">${Kit.label({l})}<span class="val">${esc(v)}</span>${ico("i-copy","chev")}</button>`;
function card(key){const p=personOf(key);if(!p){draw();return}const c=p.c||{},li=safeUrl(c.linkedin),k=esc(p.key);
  const facts=[p.email&&copyRow("Email",p.email),c.phone&&copyRow("Phone",c.phone),li&&`<a class="irow noic inav" href="${esc(li)}" target="_blank" rel="noopener">${Kit.label({l:"LinkedIn"})}<span class="val">Open profile</span>${ico("i-ext","chev")}</a>`,c.last_contact&&Kit.row({l:"Last contact",right:`<span class="val">${fmt(c.last_contact)}</span>`})].filter(Boolean);
  const apps=()=>{const other=p.company?appsOf({company:p.company}).filter(r=>!p.apps.includes(r)):[],l=[...p.apps,...other];
    return l.length?Kit.group("Applications",more.take("ppapps",l,5,()=>{const x=$("ppApps");if(x)redraw(x,apps())}).map(r=>Kit.nav({act:"pp-app",arg:r.id,l:r.role||"No role",sub:p.apps.includes(r)?r.company||"":"Another job at "+r.company,val:LABEL[stageKey(r)]||r.status})))+more.foot("ppapps"):""};
  const msgs=outreach.filter(o=>same(p.k,keys({name:o.person,email:o.email,company:o.company}))).sort((a,b)=>String(b.created||"").localeCompare(String(a.created||""))).slice(0,3);
  more.reset("ppapps");
  openSheet({title:p.name||p.email,body:`<div class="pp-form pp-card"><p class="fd-co">${esc([p.role,p.company].filter(Boolean).join(" · ")||"No company yet")}</p>
    ${p.twins.length?`<div class="fd-note" data-c="orange">${ico("i-info")}<div>This person is saved ${p.twins.length+1} times. <button type="button" class="foldbtn" data-act="pp-merge" data-arg="${k}"${canEdit?"":" disabled"}>Merge into one</button></div></div>`:""}
    ${facts.length?Kit.group("",facts):`<p class="sub">No email or phone number yet.</p>`}${c.notes?fold("pp:"+c.id,esc(c.notes),4):""}
    <div id="ppApps">${apps()}</div>${msgs.length?Kit.group("Emails",msgs.map(Wr.line)):""}</div>`,
    foot:(p.c?`<button class="btn ghost" type="button" data-act="pp-edit" data-arg="${k}"${canEdit?"":" disabled"}>Edit</button>`:`<button class="btn ghost" type="button" data-act="pp-save" data-arg="${k}"${canEdit?"":" disabled"}><span>Save contact</span></button>`)+`<button class="btn" type="button" data-act="pp-write" data-arg="${k}">Write</button>`})}
/* the writer, with this person filled in. Somebody you already applied with gets a follow-up */
function write(p){const r=p.apps.find(x=>!CLOSED.has(x.status)&&x.status!=="rejected")||p.apps[0];closeSheet();
  openOutreach({type:r&&["applied","interview","offer"].includes(r.status)?"follow_up":"email",appId:r?r.id:"",company:r?r.company:p.company,role:r?r.role:"",link:r?r.link||"":"",contactName:p.name,contactEmail:p.email})}

/* ----- the form ----- */
const box=(id,l,v,o)=>`<div class="irow noic itext"><label class="lab" for="${id}">${l}</label><input class="tinp" id="${id}" type="${o&&o.t||"text"}" value="${esc(v||"")}" maxlength="${o&&o.max||120}" autocomplete="off"${o&&o.x||""}></div>`;
function jobs(company,sel){const k=coKey(company),t=r=>[r.company,r.role].filter(Boolean).join(" · ")||"No name",o=r=>`<option value="${esc(r.id)}"${r.id===sel?" selected":""}>${esc(t(r))}</option>`,l=rows.slice().sort((a,b)=>t(a).localeCompare(t(b))),A=k?l.filter(r=>coKey(r.company)===k):[],B=l.filter(r=>!A.includes(r));
  return`<option value="">None</option>${A.length?`<optgroup label="${esc(company)}">${A.map(o).join("")}</optgroup><optgroup label="Other companies">${B.map(o).join("")}</optgroup>`:B.map(o).join("")}`}
function form(c){if(!canEdit){roMsg();return}c=c||{};F={c:c.id?c:null,ok:new Set(),ask:""};
  openSheet({title:c.id?"Edit contact":"New contact",onClose:()=>{F=null},body:`<form id="ppForm" class="pp-form" autocomplete="off" novalidate>
    <div class="grp-b">${box("ppName","Name",c.name)}${box("ppCo","Company",c.company,{x:' list="ppCos"'})}${box("ppRole","Their role",c.role)}${box("ppMail","Email",c.email,{t:"email",max:160,x:' autocapitalize="off" spellcheck="false"'})}</div>
    <datalist id="ppCos">${[...new Set(rows.map(r=>tidy(r.company)).filter(Boolean))].sort().map(x=>`<option value="${esc(x)}">`).join("")}</datalist>
    <details class="more-d"${[c.phone,c.linkedin,c.app_id,c.last_contact,c.notes].some(Boolean)?" open":""}><summary>Phone, LinkedIn, application, notes</summary><div class="grp-b">${box("ppTel","Phone",c.phone,{t:"tel",max:40})}${box("ppLi","LinkedIn",c.linkedin,{t:"url",max:300,x:' autocapitalize="off" spellcheck="false"'})}
      <div class="irow noic"><label class="lab" for="ppJob">Application</label><span class="selw"><select class="sel" id="ppJob">${jobs(c.company,c.app_id)}</select>${ico("i-chev")}</span></div>
      ${box("ppLast","Last contact",/^\d{4}-\d{2}-\d{2}/.test(c.last_contact||"")?String(c.last_contact).slice(0,10):"",{t:"date",x:` max="${T}"`})}
      <div class="irow noic iarea"><label class="lab" for="ppNotes">Notes</label><textarea class="inp" id="ppNotes" rows="3" maxlength="4000">${esc(c.notes||"")}</textarea></div></div></details>
    <div id="ppErr" role="alert"></div>${c.id?`<div class="grp-b">${Kit.button({act:"pp-del",l:"Delete contact",bad:true})}</div>`:""}</form>`,
    foot:`<button class="btn ghost" type="button" data-act="sheet-x">Cancel</button><button class="btn" type="submit" form="ppForm" id="ppOk">Save</button>`})}
const say=(html,c)=>{const b=$("ppErr");if(!b)return;b.innerHTML=html?`<div class="fd-note" data-c="${c||"red"}">${ico("i-info")}<div>${html}</div></div>`:"";if(html)b.scrollIntoView({block:"nearest"})};
const bad=(text,id)=>{say(esc(text));const i=id&&$(id);if(i){const d=i.closest("details");if(d)d.open=true;i.classList.add("bad");i.focus()}};
/* something to think about first: the button says what a second tap does. true = wait for that tap */
function ask(code,html,label){if(F.ok.has(code))return false;F.ask=code;say(html,"orange");$("ppOk").textContent=label;return true}
/* take this person off an application */
const letGo=(r,c)=>({contact_id:null,...(low(r.contact_name)===low(c.name)?{contact_name:null}:{}),...(c.email&&low(r.contact_email)===low(c.email)?{contact_email:null}:{})});
/* the applications follow the contact: the chosen one points to it, the one chosen before lets go, a corrected name or email is corrected there too */
async function follow(id,old,d){const k=old&&keys(old);
  for(const r of rows.slice()){const on=r.contact_id===id,p={};let note="";
    if(r.id===d.app_id&&!on){const o=contacts.find(x=>x.id===r.contact_id),swap=o||(tidy(r.contact_name)&&!same(keys(onApp(r)),keys(d)));p.contact_id=id;note="Linked "+d.name+(swap?" instead of "+(o&&o.name||r.contact_name||"another person"):"");
      if(swap||!r.contact_name)p.contact_name=d.name;if(swap||(!r.contact_email&&d.email))p.contact_email=d.email||null;
      if(o&&o.app_id===r.id)await ccol.doc(o.id).update({app_id:null,updated:d.updated})}
    else if(on&&old&&r.id===old.app_id&&r.id!==d.app_id){Object.assign(p,letGo(r,old));note="Unlinked "+d.name}
    else if(old&&(on||named(r,k))){if(old.name!==d.name&&low(r.contact_name)===low(old.name))p.contact_name=d.name;if(old.email&&low(old.email)!==low(d.email)&&low(r.contact_email)===low(old.email))p.contact_email=d.email||null}
    if(Object.keys(p).length&&!await patchApp(r.id,{...p,...(note?{activity:withAct(r,{type:"contact",note})}:{}),updated:d.updated}))return}}
async function save(){const f=F;if(!f)return;if(f.ask){f.ok.add(f.ask);f.ask=""}say("");
  document.querySelectorAll("#ppForm .bad").forEach(x=>x.classList.remove("bad"));
  if(!ccol){bad(NODB+"save contacts.");return}
  const v=id=>tidy($(id).value);let li=v("ppLi").replace(/^http:/i,"https:");if(li&&!/^https:/i.test(li))li="https://"+li;
  const d={name:v("ppName"),company:v("ppCo"),role:v("ppRole"),email:v("ppMail"),phone:v("ppTel"),linkedin:li,app_id:$("ppJob").value||null,notes:$("ppNotes").value.trim(),last_contact:$("ppLast").value||null,updated:nowISO()},old=f.c,k=keys(d);
  if(!d.name)return bad("Add a name.","ppName");if(d.email&&!MAIL.test(d.email))return bad("Check the email address.","ppMail");if(li&&!/^https:\/\/[^\s/]+\.\S+$/i.test(li))return bad("Check the LinkedIn address.","ppLi");
  const twin=contacts.find(x=>x.id!==(old&&old.id)&&same(k,keys(x))&&!(old&&same(keys(old),keys(x))));
  if(twin&&ask("twin"+twin.id,`${esc(twin.name)}${twin.company?" at "+esc(twin.company):""} is already in your contacts. <button type="button" class="foldbtn" data-act="pp-open" data-arg="${esc(twin.id)}">Open it</button>`,"Save anyway"))return;
  const r=d.app_id&&rows.find(x=>x.id===d.app_id),o=r&&r.contact_id!==(old&&old.id)&&(contacts.find(x=>x.id===r.contact_id)||(tidy(r.contact_name)&&!same(keys(onApp(r)),k)&&!(old&&same(keys(onApp(r)),keys(old)))&&{name:r.contact_name}));
  if(o&&ask("swap"+r.id,`${esc(r.role||"This job")} at ${esc(r.company||"this company")} is linked to ${esc(o.name||"another person")}. Save again to put ${esc(d.name)} there instead.`,"Replace"))return;
  const b=$("ppOk");b.disabled=true;
  try{let id=old&&old.id;if(id)await ccol.doc(id).update(d);else id=(await ccol.add({...d,created:d.updated})).id;await follow(id,old,d);if(F===f)closeSheet();toast("Saved "+d.name)}
  catch(e){b.disabled=false;b.textContent="Save";noteDenied(e);if(F===f)bad(isDeniedErr(e)?"View only: your account can't change contacts.":"Couldn't save it. Try again.")}}

/* ----- save, delete, merge: each with undo ----- */
const undoing=fn=>async()=>{try{await fn()}catch(e){noteDenied(e);toast("Couldn't undo it. Try again.")}};
const failed=(e,what)=>{noteDenied(e);toast(isDeniedErr(e)?"View only: your account can't change contacts":what+" Try again.")};
/* change some applications and remember how to put them back */
async function change(l,patch,note){const back=[];for(const r of l){const p=patch(r),old=Object.fromEntries(Object.keys(p).map(k=>[k,r[k]===undefined?null:r[k]])),activity=withAct(r,{type:"contact",note});if(await patchApp(r.id,{...p,activity,updated:nowISO()}))back.push({id:r.id,old,at:activity[activity.length-1].at})}
  return async()=>{for(const x of back)await col.doc(x.id).update({...x.old,activity:ppUnlog(x.id,x.at),updated:nowISO()})}}
/* a person from an application becomes a contact, linked to every application with that name */
async function keep(p,b){if(!canEdit){roMsg();return}if(!ccol){toast(NODB+"save contacts");return}
  if(!p.name){form({email:p.email,company:p.company,app_id:p.apps[0].id});return}
  const at=nowISO();b.disabled=true;
  try{const id=(await ccol.add({name:p.name,company:p.company,role:"",email:p.email,phone:"",linkedin:"",app_id:p.apps[0].id,notes:"",last_contact:null,created:at,updated:at})).id;
    const back=await change(p.apps,()=>({contact_id:id}),"Linked "+p.name);closeSheet();toast("Saved "+p.name,undoing(async()=>{await ccol.doc(id).delete();await back()}))}
  catch(e){b.disabled=false;failed(e,"Couldn't save it.")}}
/* the name goes from the applications too, or the person would still be in the list. The history of each one keeps it */
async function drop(c,b){if(!ccol)return;if(!tap2(b,"Tap again to delete"))return;const{id,...copy}=c,k=keys(c);b.disabled=true;
  try{await ccol.doc(id).delete();const back=await change(rows.filter(r=>r.contact_id===id||named(r,k)),r=>letGo(r,c),"Contact deleted: "+[c.name,c.email].filter(Boolean).join(", "));
    closeSheet();toast("Deleted "+(c.name||"the contact"),undoing(async()=>{await ccol.doc(id).set(copy);await back()}))}
  catch(e){b.disabled=false;failed(e,"Couldn't delete it.")}}
/* one person saved twice: the first one gets what it misses, the others go */
async function merge(p,b){if(!canEdit){roMsg();return}const c=p.c,fill={},was={};b.disabled=true;
  p.twins.forEach(t=>["role","company","email","phone","linkedin","app_id","last_contact","notes"].forEach(f=>{const now=f in fill?fill[f]:c[f];if(t[f]&&!now)fill[f]=t[f];else if(f==="notes"&&t[f]&&!String(now).includes(t[f]))fill[f]=now+"\n"+t[f]}));
  Object.keys(fill).forEach(f=>{was[f]=c[f]===undefined?null:c[f]});const ids=p.twins.map(t=>t.id);
  try{await ccol.doc(c.id).update({...fill,updated:nowISO()});const back=await change(rows.filter(r=>ids.includes(r.contact_id)),()=>({contact_id:c.id}),"Linked "+c.name);for(const t of p.twins)await ccol.doc(t.id).delete();
    closeSheet();toast("Merged into one",undoing(async()=>{for(const{id,...copy}of p.twins)await ccol.doc(id).set(copy);await ccol.doc(c.id).update(was);await back()}))}
  catch(e){b.disabled=false;failed(e,"Couldn't merge them.")}}

/* ----- taps ----- */
const on=(name,fn)=>onAct(name,(b,e)=>{const p=personOf(b.dataset.arg);if(p)fn(p,b,e);else draw()});
on("pp-write",write);on("pp-save",keep);on("pp-merge",merge);on("pp-edit",p=>form(p.c));
onAct("pp-open",b=>card(b.dataset.arg));
onAct("pp-add",()=>{const w=tidy(q);form(w&&!personOf(w)&&!/@/.test(w)?{name:w}:{})});
onAct("pp-app",b=>{const id=b.dataset.arg;closeSheet();openDrawer(id)});
onAct("pp-copy",b=>copyText(b.dataset.arg));
onAct("pp-del",b=>{if(F&&F.c)drop(F.c,b)});
$("ppQ").addEventListener("input",e=>{q=e.target.value;more.reset("pp");more.reset("ppa");draw()});
document.addEventListener("submit",e=>{if(e.target.id==="ppForm"){e.preventDefault();save()}});
/* another answer in the form: forget the question that was open */
document.addEventListener("input",e=>{if(!F||!e.target.closest("#ppForm"))return;if(F.ask||F.ok.size){F.ask="";F.ok.clear();say("");$("ppOk").textContent="Save"}e.target.classList.remove("bad")});
document.addEventListener("change",e=>{if(F&&e.target.id==="ppCo"){const s=$("ppJob");s.innerHTML=jobs(tidy(e.target.value),s.value)}});
/* old copies of other screens still use this one */
document.addEventListener("click",e=>{const b=e.target.closest("[data-cedit]");if(b)card(b.dataset.cedit)});

onView("out",draw);
document.addEventListener("aj:nodb",draw);
onDb(()=>setTimeout(()=>{if(contacts===first){slow=true;draw()}},15000));
return{draw,find,appsOf,open:(c,edit)=>{if(c&&c.id&&!edit)card(c.id);else form(c)}}})();
const contactApps=c=>Ppl.appsOf(c||{}),renderContacts=()=>Ppl.draw(),openContact=(c,edit)=>Ppl.open(c,edit===true);

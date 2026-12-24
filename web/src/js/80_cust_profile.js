/* ---------- Customize > Your profile ----------
   Name, contact details, the facts and rules every AI text follows (settings doc "profile"), the projects for resumes (collection
   "projects") and the standard answers for application forms (doc workflow/answers). The cloud runner reads all of them.
   Where the person may work is a list of its own (profile.rights: {cc,may,sponsor,citizen,note}); the note and the list go to no AI text,
   no resume and no setup file. Pages: facts, rules, projects, projects/<id>, rights, answers. */
(()=>{
const FIELD=[["city","City and country","text"],["phone","Phone","tel"],["email","Email","email"],["linkedin","LinkedIn","text"],["website","Website","text"],["github","GitHub","text"]];
const listOf=n=>n+(n===1?" item":" items");
const projects=()=>[...pool].sort((a,b)=>(a.order||0)-(b.order||0)||String(a.name).localeCompare(String(b.name)));
const ansDoc=()=>flow.find(d=>d.id==="answers"||d.kind==="answers");
const answers=()=>{const d=ansDoc();return d&&Array.isArray(d.items)?d.items:[]};
/* the answers to show, each with its place in the document: the two old ones about work go as soon as the home country has a line */
const answersOn=()=>{const cc=World.homeCc(World.home()),L=cc&&(pf().rights||[]).some(x=>x&&x.cc===cc);return answers().map((x,i)=>({x,i})).filter(({x})=>!(L&&World.oldAnswer(x&&x.q,cc)))};
/* write to the database with a plain message when it can't */
async function dbDo(fn,say,undo){if(!dbRef){toast("Sign in to claude.ai to save this");return false}if(!canEdit){roMsg();return false}
  try{const r=await fn(dbRef);if(say)toast(say,undo);return r||true}catch(e){noteDenied(e);toast("Couldn't save: "+(e&&(e.message||e.code)||"try again"));return false}}

function main(box){const who=clientId?String(clientNow().name||"this client").split(" ")[0]:"you",c=k=>pfVal(k),n=projects().length,a=answersOn().length,f=String(pf().facts||""),r=String(pf().rules||"");
  redraw(box,Kit.group(clientId?"About "+who:"About you",[
      Kit.text({l:"Name",val:pfName()==="You"?"":pfName(),act:"pf-name",max:80}),
      Kit.text({l:"Line under your name",f:"profile.role_line",max:60,long:true}),
      Kit.text({l:"Name in file names",f:"profile.prefix",act:"pf-prefix",max:60})])
    +Kit.group("Contact details",FIELD.map(([k,l,t])=>Kit.text({l,val:c(k),act:"pf-contact",arg:k,type:t,max:120,long:true})).concat(Kit.toggle({l:"Open to relocation",sub:"On the resume for jobs in another country",f:"profile.relocate"})),"Choose which ones go on the resume in Resume format.")
    +Kit.group("What the AI knows about "+who,[
      subRow("profile","facts",{l:"Facts",sub:"Jobs, results, tools, education",val:Math.round(f.length/6).toLocaleString("en-IE")+" words",ico:"i-user",tile:"--blue"}),
      subRow("profile","rules",{l:"Rules",sub:"What it must and must not write",val:Math.round(r.length/6).toLocaleString("en-IE")+" words",ico:"i-shield",tile:"--red"}),
      subRow("profile","projects",{l:"Projects",sub:"Picked for a resume when they fit the job",val:dbRef?listOf(n):"",ico:"i-stack",tile:"--indigo"}),
      subRow("profile","rights",{l:"Right to work",sub:"By country",val:rightsVal(),ico:"i-globe",tile:"--teal"}),
      subRow("profile","answers",{l:"Standard answers",sub:"For application forms",val:dbRef?listOf(a):"",ico:"i-check",tile:"--green"})],
      "Resumes, letters, emails and forms use only what is written here."))}

/* the name also gives the name in file names, as long as that one was not changed by hand */
const slug=s=>String(s||"").normalize("NFKD").replace(/[\u0300-\u036f]/g,"").replace(/[^A-Za-z0-9]+/g,"-").slice(0,60).replace(/^-+|-+$/g,"");
onAct("pf-name",async(el,e,v)=>{v=String(v).replace(/\s+/g," ").trim();if(!v){custErr(el,"A name is needed for resumes and emails.");return}custErr(el);if(v===pfName())return;
  const auto=slug(pfName())===pf().prefix;await cfgSet("profile",{name:v,...(auto?{prefix:slug(v)}:{})},"Name saved")});
onAct("pf-prefix",(el,e,v)=>{const s=slug(v);if(!s){custErr(el,"Use letters and numbers.");return}custErr(el);el.value=s;if(s!==pf().prefix)cfgSet("profile",{prefix:s},"Saved")});
onAct("pf-contact",(el,e,v)=>{const k=el.dataset.arg;v=String(v).trim().slice(0,120);
  if(k==="email"&&v&&!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v)){custErr(el,"That isn't an email address.");return}
  if(k==="phone"&&v&&(v.replace(/\D/g,"").length<6||/[^\d\s()+.-]/.test(v))){custErr(el,"That isn't a phone number.");return}
  if(["linkedin","website","github"].includes(k)){v=v.replace(/^https?:\/\/(www\.)?/i,"").replace(/\/+$/,"");if(v&&!/^[^\s/]+\.[^\s/]{2,}(\/\S*)?$/.test(v)){custErr(el,"That isn't a web address.");return}el.value=v}
  custErr(el);const l=cfgClone(pf().contact||[]),i=l.findIndex(x=>x.field===k);if(v===pfVal(k))return;if(!v){if(i>=0)l.splice(i,1)}else if(i>=0)l[i].value=v;else l.push({field:k,value:v});cfgSet("profile",{contact:l},"Saved")});

const textPage=(box,k,l,note)=>custText(box,{key:"profile."+k,l,text:String(pf()[k]||""),rows:18,max:40000,note,save:v=>cfgSet("profile",{[k]:v.trim()===String(AJDEF.config.profile[k]||"").trim()?null:v},l+" saved"),
  reset:pf()[k]!==AJDEF.config.profile[k]?async()=>{const old=pf()[k];await cfgSet("profile",{[k]:null});toast(l+" are back to the original",()=>cfgSet("profile",{[k]:old}))}:null});

/* ---------- projects ---------- */
function noData(box,what){box.innerHTML=`<div class="card empty">${window.ajDbState==="none"?"Open ApplyJet on claude.ai, signed in, to see your "+what+".":"Loading your "+what+"…"}</div>`}
function projList(box){if(!dbRef)return noData(box,"projects");const P=projects();
  redraw(box,(P.length?`<div class="grp-b">${more.take("cust-proj",P,20,renderCust).map((p,i)=>ordRow({id:p.id,l:p.name||"No name",sub:[p.source,p.when].filter(Boolean).join(" · "),first:i===0,last:i===P.length-1,mv:"pj-move",go:["profile","projects/"+p.id]})).join("")}</div>${more.foot("cust-proj")}`:`<div class="card empty">No projects yet. Add work you can show: what you did, and what came out of it.</div>`)
    +`<div class="toolbar"><button class="btn" type="button" data-act="pj-add"${canEdit?"":" disabled"}>${ico("i-plus")}Add a project</button></div><p class="grp-f">Projects higher in the list are looked at first. Only the ones that fit the job go on a resume.</p>`)}
function projPage(box,id){const p=pool.find(x=>x.id===id);if(!p)return dbRef?(box.innerHTML=`<div class="card empty">This project is gone.</div>`):noData(box,"projects");
  const t=(k,l,o)=>Kit.text({l,val:p[k]||"",act:"pj-set",arg:id+"|"+k,long:true,...o});
  redraw(box,Kit.group("",[t("name","Name",{max:90}),t("source","Where",{max:60}),t("when","When",{max:40}),t("link","Link",{type:"url",max:300}),
      Kit.area({l:"What you did and what came out of it",val:p.summary||"",act:"pj-set",arg:id+"|summary",rows:5,max:1500}),
      Kit.text({l:"Good for jobs in",sub:"Separate with commas",val:(p.use_for||[]).join(", "),act:"pj-set",arg:id+"|use_for",max:200,long:true})],"True facts only. A resume line is written from this text.")
    +Kit.group("",[Kit.button({l:"Delete this project",act:"pj-del",arg:id,bad:true,dis:!canEdit})]))}
onAct("pj-set",(el,e,v)=>{const[id,k]=el.dataset.arg.split("|"),p=pool.find(x=>x.id===id);if(!p)return;v=String(v).trim();
  if(k==="name"&&!v){custErr(el,"A project needs a name.");return}if(k==="link"&&v&&!safeUrl(v)){custErr(el,"A link starts with https://");return}custErr(el);
  const val=k==="use_for"?v.split(",").map(s=>s.trim()).filter(Boolean).slice(0,12):v;if(cfgSame(p[k]??"",val))return;dbDo(db=>db.doc("projects/"+id).update({[k]:val}),"Saved")});
onAct("pj-add",async()=>{const r=await dbDo(db=>db.collection("projects").add({name:"New project",order:projects().reduce((m,p)=>Math.max(m,+p.order||0),0)+1,source:"",summary:"",use_for:[],when:"",link:""}));if(r&&r.id)custGo("profile","projects/"+r.id)});
onAct("pj-move",async b=>{ordFocus(b);const P=projects(),i=P.findIndex(p=>p.id===b.dataset.arg),N=moveIn(P,i,+b.dataset.dir);const ch=N.map((p,j)=>[p,j+1]).filter(([p,o])=>+p.order!==o);ch.forEach(([p,o])=>{p.order=o});renderCust();
  dbDo(async db=>{for(const[p,o]of ch)await db.doc("projects/"+p.id).update({order:o})})});
onAct("pj-del",async b=>{if(!tap2(b,"Tap again to delete"))return;const id=b.dataset.arg,p=pool.find(x=>x.id===id);if(!p)return;const{id:_,...old}=p;custGo("profile","projects");
  dbDo(db=>db.doc("projects/"+id).delete(),`Deleted "${p.name}"`,()=>dbDo(db=>db.doc("projects/"+id).set(old),"It is back"))});

/* ---------- right to work ----------
   One line for a country, for the EU, the EEA, or "*" = every country without a line. While nothing is saved, the two old standard answers
   are read as a line for the home country; the first change here saves that line too. */
const ELSE="Every other country",RT_MAX=60;
const ccL=cc=>cc==="*"?ELSE:landL(cc);
const inText=cc=>cc==="*"?ELSE:World.the(cc);
const rights=()=>{const l=World.rightsOf(pf(),answers(),World.home());return[...l.filter(x=>x.cc!=="*"),...l.filter(x=>x.cc==="*")]};
/* what is saved now, or would be saved: values nobody gave are left out */
const rightsRaw=()=>(pf().rights||[]).length?cfgClone(pf().rights):rights().map(x=>Object.fromEntries(Object.entries(x).filter(([,v])=>v!==null)));
const mayText=x=>!x||typeof x.may!=="boolean"?"Not noted: left to a person":x.may?"May work there"+(x.sponsor?", needs a sponsor later":""):x.sponsor?"May not work there yet, needs a sponsor":"May not work there";
function rightsVal(){const l=rights(),y=l.filter(x=>x.may===true).map(x=>ccL(x.cc));return!l.length?"Not noted":!y.length?"None yet":y.length>2?y.length+" countries":y.join(", ")}
function rightsPage(box){const L=rights(),own=L.filter(x=>x.cc!=="*"),old=clientId&&!L.length&&String(clientNow().permission||"").trim(),read=L.length&&!(pf().rights||[]).length;
  const row=(cc,x)=>`<button type="button" class="irow inav noic" data-act="rt-edit" data-arg="${esc(cc)}"><span class="lab">${esc(ccL(cc))}<small>${esc(mayText(x))}</small></span>${ico("i-chev","chev")}</button>`;
  redraw(box,(old?`<p class="grp-f rt-old">Noted before: ${esc(old)}</p>`:"")+`<div class="grp"><div class="grp-b">${more.take("cust-rights",own,20,renderCust).map(x=>row(x.cc,x)).join("")}${row("*",L.find(x=>x.cc==="*"))}</div>${more.foot("cust-rights")}</div>`
    +`<div class="toolbar"><button class="btn" type="button" data-act="rt-edit" data-arg=""${canEdit?"":" disabled"}>${ico("i-plus")}Add a country</button></div>
    <p class="grp-f">Forms get the answer for the country of the job. A country that is not noted is never answered with yes.${read?` ${esc(ccL(L[0].cc))} is read from the standard answers.`:""}</p>`)}
/* the code for what is typed in the box, or what is wrong with it */
function rtRead(t){const q=World.fold(t);if(!q)return{bad:"Type a country first."};if(q===World.fold(ELSE))return{cc:"*"};
  const a=World.typed(t,"").filter(p=>p.area&&!(p.without||[]).length);if(a.length===1&&(a[0].area==="EU"||a[0].area==="EEA"))return{cc:a[0].area};
  const p=World.landIn(t);return!p?{bad:"That is not a country."}:p.st?{bad:`Write the country: ${ccL(p.cc)}.`}:{cc:p.cc}}
const rtSugs=(t,cc)=>{const q=World.fold(t),there=new Set(rights().map(x=>ccL(x.cc)));there.delete(cc&&ccL(cc));
  return[...[["European Union","eu"],["EEA","european economic area"],[ELSE,"other country"]].filter(l=>l.some(w=>World.fold(w).startsWith(q))).map(l=>({label:l[0]})),...World.suggest(t,World.home(),"land")].filter(x=>!there.has(x.label)).slice(0,6)};
const rtSw=k=>document.querySelector(`#ajSheetB [data-chg="rt-sw"][data-arg="${k}"]`);
onAct("rt-edit",b=>{const cc=b.dataset.arg,x=rights().find(l=>l.cc===cc),dis=canEdit?"":" disabled",v=x||{may:false,sponsor:true},stored=(pf().rights||[]).some(l=>l&&l.cc===cc),sw=(k,l)=>Kit.toggle({l,on:v[k]===true,act:"rt-sw",arg:k});
  openSheet({title:cc?ccL(cc):"Add a country",body:`<div class="rt-c"><label class="lbl" for="rtC">Country</label><input class="inp" id="rtC" maxlength="80" autocomplete="off" value="${esc(cc?ccL(cc):"")}"${dis}><div class="sug" id="rtS"></div><div class="err" id="rtE" role="alert" hidden></div></div>
    ${Kit.group("",[sw("may","May work there"),sw("sponsor","Needs a sponsor, now or later"),sw("citizen","Citizen")])}
    <div class="rt-c"><label class="lbl" for="rtN">Note</label><textarea class="inp" id="rtN" rows="2" maxlength="200"${dis}>${esc(v.note||"")}</textarea><p class="grp-f">Never on a resume or letter</p></div>`,
    foot:`${stored&&canEdit?`<button class="btn ghost bad" type="button" data-act="rt-del" data-arg="${esc(cc)}"><span>Remove</span></button>`:""}<button class="btn ghost" type="button" data-act="sheet-x">Cancel</button><button class="btn" type="button" data-act="rt-save" data-arg="${esc(cc)}"${dis}>Save</button>`});
  sugBox($("rtC"),$("rtS"),t=>rtSugs(t,cc),l=>{$("rtC").value=l;$("rtE").hidden=true})});
/* a citizen may work there and needs no sponsor, so these three never say two things at once */
onAct("rt-sw",(el,e,v)=>{const k=el.dataset.arg;if(k==="citizen"&&v){rtSw("may").checked=true;rtSw("sponsor").checked=false}else if(k==="may"?!v:v&&k==="sponsor")rtSw("citizen").checked=false});
const rtPut=(l,say,undo)=>cfgSet("profile",{rights:[...l.filter(x=>x.cc!=="*"),...l.filter(x=>x.cc==="*")]}).then(ok=>{if(ok)toast(say,undo);return ok});
onAct("rt-save",async b=>{const was=b.dataset.arg,r=rtRead($("rtC").value),l=rightsRaw(),at=l.findIndex(x=>x&&x.cc===was),say=t=>{$("rtE").textContent=t;$("rtE").hidden=false;$("rtC").focus()};
  if(r.bad)return say($("rtS").firstChild&&!World.typed($("rtC").value,"").some(p=>p.cc||p.area)?"Pick one.":r.bad);if(r.cc!==was&&l.some(x=>x&&x.cc===r.cc))return say(`${cap1(inText(r.cc))} is already there.`);if(at<0&&l.length>=RT_MAX)return say(`${RT_MAX} countries is the most.`);
  const x={cc:r.cc,may:rtSw("may").checked,sponsor:rtSw("sponsor").checked,citizen:rtSw("citizen").checked,note:$("rtN").value.trim().slice(0,200)};if(at<0)l.push(x);else l[at]=x;b.disabled=true;if(await rtPut(l,"Saved"))closeSheet();else b.disabled=false});
onAct("rt-del",async b=>{if(!tap2(b,"Tap again"))return;const old=cfgClone(pf().rights||[]),cc=b.dataset.arg;closeSheet();rtPut(old.filter(x=>x&&x.cc!==cc),`${ccL(cc)} removed`,()=>rtPut(old,"It is back"))});

/* ---------- standard answers ---------- */
function ansPage(box){if(!dbRef)return noData(box,"answers");const A=answersOn();
  redraw(box,(A.length?`<div class="grp-b">${more.take("cust-ans",A,30,renderCust).map(({x,i})=>`<button type="button" class="irow inav noic qarow" data-act="an-edit" data-arg="${i}"><span class="lab">${esc(x.q)}<small>${esc(x.a)}</small></span>${ico("i-chev","chev")}</button>`).join("")}</div>${more.foot("cust-ans")}`:`<div class="card empty">No answers yet. Add what application forms keep asking.</div>`)
    +`<div class="toolbar"><button class="btn" type="button" data-act="an-edit" data-arg="-1"${canEdit?"":" disabled"}>${ico("i-plus")}Add an answer</button></div>`)}
const saveAns=(items,say,undo)=>dbDo(db=>db.doc("workflow/answers").set({...(({id,...d})=>d)(ansDoc()||{}),kind:"answers",items}),say,undo);
onAct("an-edit",b=>{const i=+b.dataset.arg,x=answers()[i]||{q:"",a:""},dis=canEdit?"":" disabled";
  openSheet({title:i<0?"New answer":"Standard answer",body:`<div><label class="lbl" for="anQ">Question</label><input class="inp" id="anQ" maxlength="200" value="${esc(x.q)}"${dis}></div><div><label class="lbl" for="anA">Your answer</label><textarea class="inp" id="anA" rows="4" maxlength="2000"${dis}>${esc(x.a)}</textarea><div class="err" id="anErr" role="alert" hidden></div></div>`,
    foot:`${i>=0&&canEdit?`<button class="btn ghost bad" type="button" data-act="an-del" data-arg="${i}"><span>Delete</span></button>`:""}<button class="btn ghost" type="button" data-act="sheet-x">Cancel</button><button class="btn" type="button" data-act="an-save" data-arg="${i}"${dis}>Save</button>`})});
onAct("an-save",async b=>{const i=+b.dataset.arg,q=$("anQ").value.trim(),a=$("anA").value.trim();if(!q||!a){$("anErr").textContent=q?"Write your answer.":"Write the question.";$("anErr").hidden=false;(q?$("anA"):$("anQ")).focus();return}
  const l=cfgClone(answers());if(i<0)l.push({q,a});else l[i]={...l[i],q,a};b.disabled=true;if(await saveAns(l,"Saved"))closeSheet();else b.disabled=false});
onAct("an-del",async b=>{if(!tap2(b,"Tap again"))return;const old=cfgClone(answers()),l=old.slice();l.splice(+b.dataset.arg,1);closeSheet();saveAns(l,"Answer deleted",()=>saveAns(old,"It is back"))});

custPart({id:"profile",own:true,l:"Your profile",lc:"Profile",group:1,order:1,ico:"i-user",tile:"--blue",note:"Who you are. Resumes, letters, emails and forms are written from this.",notec:"Who this client is. Their resumes, letters, emails and forms are written from this.",val:()=>pfName(),live:["profile"],on:["aj:flow","aj:nodb"],reset:["profile"],
  title:s=>({facts:"Facts",rules:"Rules",projects:"Projects",rights:"Right to work",answers:"Standard answers"})[s]||(s.startsWith("projects/")?(pool.find(p=>"projects/"+p.id===s)||{}).name||"Project":""),
  render(box,sub){if(sub==="facts")textPage(box,"facts","Facts","The only facts the AI may use. Keep them true: job titles, dates, numbers, tools.");
    else if(sub==="rules")textPage(box,"rules","Rules","Added to every resume, letter and email the AI writes.");
    else if(sub==="projects")projList(box);else if(sub.startsWith("projects/"))projPage(box,sub.slice(9));else if(sub==="rights")rightsPage(box);else if(sub==="answers")ansPage(box);else main(box)}});
})();

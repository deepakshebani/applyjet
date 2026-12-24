/* ---------- Customize > Agents and skills ----------
   Every agent and skill can be switched off, get other instructions, or be added. They start as text files in the repo
   (.claude/agents/<id>.md and .claude/skills/<id>/SKILL.md); a change is saved in the settings docs agent.<id> and skill.<id>.
   The cloud runner and the command line read them at the start of a run (tools/config.py). This page never runs them.
   Pages: "" = both lists, "agent.scout" or "skill.cv-forge" = one of them.
   The big text box is made once, when its page opens. Live updates only draw what is around it, so typing stays fast and nothing typed is lost.
   drafts[key] = text that isn't saved yet. It is also kept on this device, and leaving the page with unsaved text asks first. */
(()=>{
const KIND={agent:{h:"Agents",a:"an agent",foot:"Each one does one job. The Coordinator starts all the others."},skill:{h:"Skills",a:"a skill",foot:"The know-how that agents use."}};
/* what stops when it is switched off */
const OFF={
 "agent.coordinator":"Runs stop: it is the one that starts all the others.","agent.client-worker":"Nobody works for your clients.",
 "agent.scout":"No new jobs are found.",
 "agent.screener":"New jobs aren't checked or scored, so no resumes are built for them.",
 "agent.resume-writer":"No tailored resumes are written.",
 "agent.resume-qa":"Resumes aren't checked, and an unchecked resume is never sent.",
 "agent.ats-hound":"Resumes get no score, and a resume without a score is never sent.",
 "agent.cover-letter-writer":"Jobs that ask for a cover letter have to wait.",
 "agent.apply-assistant":"No forms are filled in: you apply yourself.",
 "agent.inbox-monitor":"Employer replies aren't read, so they don't show up here.",
 "agent.tracker":"Results aren't saved, so this dashboard stops changing.",
 "agent.outreach-drafter":"Runs don't draft emails or referral asks.",
 "agent.interview-coach":"Runs don't prepare you for interviews.",
 "agent.salary-scout":"Runs don't look up salaries.",
 "agent.brain":"Failed runs aren't repaired by themselves.",
 "skill.cv-forge":"The resume writer works without its writing rules.",
 "skill.ats-hound":"Resumes get no ATS score.",
 "skill.job-eval":"Jobs don't get a score from 1 to 5."};
const offWord=key=>OFF[key]||"It isn't used.";
const itemOf=key=>{const i=key.indexOf("."),k=key.slice(0,i);return KIND[k]?cfgItem(k,key.slice(i+1)):null};
const nameOf=x=>String(x.name||"").trim()||x.id;
const newText=key=>{const r=cfgRaw[key];return!!(r&&"text"in r)};
/* the page that is open now, "" when it is the list or another screen */
const openKey=()=>viewOn("set")&&(ui.cust||{}).id==="agents"?ui.cust.sub||"":"";

/* ---------- unsaved text ---------- */
const drafts={},from={};
{const d=store.get("aj-drafts",{});for(const k in d)if(/^(agent|skill)\../.test(k)&&d[k]&&typeof d[k].t==="string"){drafts[k]=d[k].t;from[k]=String(d[k].f??"")}}
const keep=()=>store.set("aj-drafts",Object.fromEntries(Object.keys(drafts).map(k=>[k,{t:drafts[k],f:from[k]}])));
const drop=key=>{delete drafts[key];delete from[key];keep()};
const dirty=key=>drafts[key]!=null&&drafts[key]!==String((itemOf(key)||{}).text??"");
addEventListener("pagehide",keep);document.addEventListener("visibilitychange",()=>{if(document.hidden)keep()});

/* ---------- both lists ---------- */
function row(k,x){const key=k+"."+x.id,off=x.on===false,sign=dirty(key)?["Not saved","orange"]:x.custom?["Yours","blue"]:newText(key)?["Changed","blue"]:null;
  return`<div class="irow noic ag-row"><button type="button" class="ag-open" data-cust="agents" data-cust-sub="${esc(key)}"><span class="lab">${esc(nameOf(x))}<small${off?' data-c="orange"':""}>${esc(off?"Off. "+offWord(key):x.note||"")}</small></span>${sign?`<span class="pill" data-c="${sign[1]}">${sign[0]}</span>`:""}${ico("i-chev","chev")}</button><input type="checkbox" class="switch" data-chg="ag-on" data-arg="${esc(key)}" aria-label="Use ${esc(nameOf(x))}"${off?"":" checked"}${canEdit?"":" disabled"}></div>`}
const originals=()=>["agent","skill"].flatMap(k=>cfgItems(k).filter(x=>!x.custom&&x.changed).map(x=>k+"."+x.id));
function lists(b){const part=k=>Kit.group(KIND[k].h,[...more.take("ag-"+k,cfgItems(k),8,()=>renderCust()).map(x=>row(k,x)),more.foot("ag-"+k),canEdit?Kit.button({l:"Add "+KIND[k].a,ico:"i-plus",act:"ag-add",arg:k}):""],KIND[k].foot);
  redraw(b,part("agent")+part("skill")+(canEdit&&originals().length?Kit.group("",[Kit.button({l:"Put all originals back",act:"ag-orig",bad:true})],"Texts and switches go back to how ApplyJet came. What you added yourself stays."):""))}
/* a switch says what stops, because a run that quietly does less is hard to notice */
onAct("ag-on",async(el,e,v)=>{const key=el.dataset.arg,x=itemOf(key);if(!x)return;const was=cfgClone(cfgRaw[key]);if(await cfgSet(key,{on:v})&&!v)toast(`${nameOf(x)} is off. ${offWord(key)}`,()=>cfgSave(key,was))});
onAct("ag-orig",async b=>{if(!tap2(b,"Tap again to put them back"))return;const old=originals().map(k=>[k,cfgClone(cfgRaw[k])]);let n=0;for(const[k]of old)if(await cfgReset(k))n++;else break;if(n)toast("All originals are back",()=>old.forEach(([k,v])=>cfgSave(k,v)))});

/* ---------- add one ---------- */
const typed={agent:{},skill:{}};
onAct("ag-add",b=>{const k=b.dataset.arg,t=typed[k],box=(id,f,l,max)=>`<div><label class="lbl" for="${id}">${l}</label><input class="inp" id="${id}" data-k="${f}" maxlength="${max}" autocomplete="off" value="${esc(t[f]||"")}"${f==="name"?" autofocus":""}></div>`;
  openSheet({title:"Add "+KIND[k].a,wide:true,body:`<form class="cx-form" id="agAdd" data-kind="${k}" novalidate>${box("agName","name","Name",40)}${box("agNote","note","What it does, in one line",120)}<div><label class="lbl" for="agText">Instructions</label><textarea class="inp" id="agText" data-k="text" rows="9">${esc(t.text||"")}</textarea></div><p class="err" id="agErr" role="alert" hidden></p><p class="sub">Write it the way you would explain it to a person: what it gets, what to do, what to hand back. The cloud runner and the command line read it at the start of their next run.</p></form>`,
    foot:`<button class="btn ghost" type="button" data-act="sheet-x">Cancel</button><button class="btn" type="submit" form="agAdd">Add</button>`})});
/* what was typed stays there when the sheet is closed by accident */
document.addEventListener("input",e=>{const f=e.target.closest&&e.target.closest("#agAdd");if(f&&e.target.dataset.k)typed[f.dataset.kind][e.target.dataset.k]=e.target.value});
document.addEventListener("submit",async e=>{if(e.target.id!=="agAdd")return;e.preventDefault();const k=e.target.dataset.kind,v=id=>$(id).value.trim(),bad=(m,id)=>{$("agErr").textContent=m;$("agErr").hidden=false;$(id).focus()};
  const name=v("agName"),text=v("agText");if(!name)return bad("Give it a name.","agName");if(cfgItems(k).some(x=>nameOf(x).toLowerCase()===name.toLowerCase()))return bad(`There is already ${KIND[k].a} with that name.`,"agName");if(!text)return bad("Write the instructions.","agText");
  const id=cfgNewId(k,name);if(await cfgSave(k+"."+id,{name,note:v("agNote"),text,on:true},name+" added")){typed[k]={};closeSheet();custGo("agents",k+"."+id)}});

/* ---------- one of them ---------- */
const LONG=560;let open=false,saving=false;
/* newer browsers make the box as tall as its text by themselves; for the others it is measured */
const sized=!!(window.CSS&&CSS.supports&&CSS.supports("field-sizing","content"));
function fit(all){const t=$("agBox");if(!t)return;if(!sized&&(all||t.scrollHeight>t.clientHeight+1)){if(all)t.style.height="auto";t.style.height=t.scrollHeight+"px"}if(!all)return;
  const long=t.scrollHeight>LONG;$("agCard").classList.toggle("cut",long&&!open);const m=$("agLong");m.hidden=!long;m.textContent=open?"Show less":"Show all";m.setAttribute("aria-expanded",String(open))}
function page(b,key){const x=itemOf(key);if(!x){b.innerHTML=`<div class="card empty">This one isn't here any more.</div>`;return}
  let t=$("agBox");if(!t||t.dataset.key!==key){open=false;b.innerHTML=`<div id="agTop"></div><section class="ag-card" id="agCard"><div class="ag-h" id="agH"></div><div class="ag-cut"><textarea class="ag-box" id="agBox" data-key="${esc(key)}" spellcheck="false" autocapitalize="off" autocomplete="off"></textarea></div><button type="button" class="ag-all" id="agLong" data-act="ag-all" aria-controls="agBox" hidden></button></section><div id="agEnd"></div>`;t=$("agBox");t.value=drafts[key]??x.text??""}
  t.readOnly=!canEdit;if(!dirty(key)){if(drafts[key]!=null)drop(key);if(t.value!==String(x.text??""))t.value=x.text??""}
  const off=x.on===false,foc=document.activeElement,mid=foc&&$("agTop").contains(foc)&&foc.matches("input:not([type=checkbox])")&&foc.value!==foc.defaultValue;
  const line=(f,l,max)=>`<div class="irow noic iarea ag-in"><label class="lab" for="ag-${f}">${l}</label><input class="inp" id="ag-${f}" value="${esc(x[f]||"")}" data-chg="ag-meta" data-arg="${f}" maxlength="${max}" autocomplete="off"${canEdit?"":" disabled"}></div>`;
  const more=String(x.long||"").trim();
  if(!mid)redraw($("agTop"),Kit.group("",[x.custom?line("name","Name",40)+line("note","What it does",120):"",Kit.toggle({l:x.custom?"Use it":x.note||"Use it",sub:(off?"Off. ":"When off: ")+offWord(key),on:!off,act:"ag-on",arg:key})])+(more&&more!==x.note?`<div class="ag-more sub">${fold("ag-"+key,esc(more),2)}</div>`:""));
  $("agTop").classList.toggle("off",off);head();fit(true);
  redraw($("agEnd"),x.custom&&canEdit?Kit.group("",[Kit.button({l:"Delete "+nameOf(x),act:"ag-del",bad:true})]):"")}
/* the bar on top of the text. It stays in view while a long text scrolls under it */
function head(){const t=$("agBox");if(!t)return;const key=t.dataset.key,x=itemOf(key)||{},d=dirty(key),b=(act,l,cls,i)=>`<button type="button" class="btn sm${cls||" ghost"}" data-act="${act}"${saving?" disabled":""}>${i?ico(i):""}<span>${l}</span></button>`;$("agCard").classList.toggle("dirty",d);
  redraw($("agH"),`<label class="lab" for="agBox">Instructions${d?`<small data-c="orange" role="status">${from[key]===String(x.text??"")?"Not saved yet":"Not saved. It was also changed on another device: Save keeps yours, Cancel takes the other one"}</small>`:""}</label><span class="ag-b">${d?b("ag-cancel","Cancel")+b("ag-save","Save"," main"):(open&&!$("agLong").hidden?b("ag-all","Show less"):"")+(newText(key)&&!x.custom&&canEdit?b("ag-reset","Reset"):"")+b("ag-copy","Copy","",open?"":"i-copy")}</span>`)}
const show1=on=>{open=on;fit(true);head()};
onAct("ag-all",()=>{const was=open;show1(!open);if(was){const c=$("agCard");if(c.getBoundingClientRect().top<0)c.scrollIntoView({block:"start"});const a=$("agLong");if(!a.hidden)a.focus({preventScroll:true})}});
document.addEventListener("focusin",e=>{if(e.target.id==="agBox"&&!open)show1(true)});
addEventListener("resize",()=>{if($("agBox")&&openKey())fit(true)});
/* typing: only the first and the last difference change anything on the page */
document.addEventListener("input",e=>{const t=e.target;if(t.id!=="agBox")return;const key=t.dataset.key,saved=String((itemOf(key)||{}).text??""),was=drafts[key]!=null;if(t.value===saved){if(was)drop(key)}else{if(!was)from[key]=saved;drafts[key]=t.value}fit();if(was!==(drafts[key]!=null))head()});
document.addEventListener("keydown",e=>{if(e.target.id==="agBox"&&(e.ctrlKey||e.metaKey)&&!e.altKey&&e.key.toLowerCase()==="s"){e.preventDefault();if(dirty(e.target.dataset.key))save()}});
async function save(){const t=$("agBox"),key=t&&t.dataset.key;if(!key||saving)return false;if(!dirty(key))return true;const text=drafts[key],x=itemOf(key)||{};if(!text.trim()){toast(x.custom?"The instructions can't be empty":"The instructions can't be empty. Cancel, or switch it off instead");return false}
  saving=true;head();const ok=await cfgSet(key,{text},nameOf(x)+" saved");saving=false;if(ok&&drafts[key]===text)drop(key);else if(ok)from[key]=text;if($("agBox")&&$("agBox").dataset.key===key)head();return ok}
onAct("ag-save",()=>save());
onAct("ag-cancel",()=>{const t=$("agBox"),key=t.dataset.key,was=drafts[key],f=from[key];drop(key);t.value=(itemOf(key)||{}).text??"";fit(true);head();toast("Your changes are gone",()=>{drafts[key]=was;from[key]=f;keep();const n=$("agBox");if(n&&n.dataset.key===key){n.value=was;fit(true);head()}else if(viewOn("set"))renderCust()})});
onAct("ag-copy",()=>copyText($("agBox").value,"Instructions copied"));
onAct("ag-reset",async b=>{if(!tap2(b,"Tap again"))return;const key=$("agBox").dataset.key,was=cfgClone(cfgRaw[key]);if(await cfgSet(key,{text:null}))toast("The original instructions are back",()=>cfgSave(key,was))});
onAct("ag-meta",(el,e,v)=>{const key=$("agBox").dataset.key,f=el.dataset.arg,x=itemOf(key);v=v.trim();if(f==="name"&&!v){el.value=x.name||"";toast("It needs a name");return}cfgSet(key,{[f]:v})});
onAct("ag-del",async b=>{if(!tap2(b,"Tap again to delete"))return;const key=$("agBox").dataset.key,x=itemOf(key),was=cfgClone(cfgRaw[key]);if(await cfgReset(key)){drop(key);custGo("agents","");toast(nameOf(x)+" deleted",()=>cfgSave(key,was))}});

/* ---------- leaving with unsaved text ---------- */
let going=null,pass=false;
const LEAVE='[data-v]:not([data-v="set"]),[data-go]:not([data-go="set"]),[data-cust],[data-act="cust-back"],[data-kf]';
document.addEventListener("click",e=>{if(pass)return;const key=openKey();if(!key||!dirty(key))return;const b=e.target.closest(LEAVE);if(!b||b.disabled||(b.dataset.cust==="agents"&&b.dataset.custSub===key))return;
  e.preventDefault();e.stopImmediatePropagation();going={b,cust:b.dataset.cust,sub:b.dataset.custSub||"",v:b.dataset.v||b.dataset.go,tab:b.dataset.tabTo};
  openSheet({title:"Save your changes?",body:`<p>The instructions of ${esc(nameOf(itemOf(key)))} have changes that aren't saved yet.</p>`,foot:`<button class="btn ghost" type="button" data-act="ag-leave" data-arg="drop">Don't save</button><button class="btn" type="button" data-act="ag-leave" data-arg="save" autofocus>Save</button>`,onClose:()=>{going=null}})},true);
onAct("ag-leave",async b=>{const g=going,key=openKey();if(b.dataset.arg==="save"){if(!await save())return}else if(key)drop(key);closeSheet();if(!g)return;
  pass=true;try{if(g.b.isConnected)g.b.click();else if(g.cust!=null)custGo(g.cust,g.sub);else if(g.v)show(g.v,g.tab);else custBack()}finally{pass=false}});
/* left some other way (search, an opened application): the text is safe, say so */
let last="";document.addEventListener("aj:view",e=>{if(e.detail.id!=="set"&&last&&dirty(last)){keep();toast(`Your text for ${nameOf(itemOf(last))} isn't saved yet. You find it in Customize`)}if(e.detail.id!=="set")last=""});

custPart({id:"agents",l:"Agents and skills",group:3,order:3,ico:"i-agent",tile:"--purple",note:"The cloud runner and the command line work with these. This page keeps them, it doesn't run them.",live:["agent.","skill."],
  val(){const l=[...cfgItems("agent"),...cfgItems("skill")],off=l.filter(x=>x.on===false).length,ch=["agent","skill"].reduce((n,k)=>n+cfgItems(k).filter(x=>x.custom||newText(k+"."+x.id)).length,0);return[off&&off+" off",ch&&ch+" changed"].filter(Boolean).join(", ")},
  title:sub=>{const x=itemOf(sub);return x?nameOf(x):"Agents and skills"},
  render(b,sub){last=sub;sub?page(b,sub):lists(b)}});
})();

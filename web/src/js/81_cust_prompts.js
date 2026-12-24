/* ---------- Customize > Prompts ----------
   The texts the AI works with: read, change, try out, put back, and add your own. Saved as cfg docs prompt.<id> {text} (own ones also name, note).
   Open one: custGo("prompts","cover_letter"). The page is the only scroller: the box grows with its text, long ones start cut with "Show all text".
   Text that isn't saved yet is a draft: live changes never touch it, a reload keeps it, and leaving asks first. */
(()=>{
const NEW="+new",KEY="aj-prompt-drafts",LONG=1.25;
const drafts={},read=()=>{Object.keys(drafts).forEach(k=>delete drafts[k]);const v=store.get(clientKey(KEY),{});if(cfgIsObj(v))for(const k in v)if(cfgIsObj(v[k])&&typeof v[k].text==="string")drafts[k]=v[k]};read();onClient(read);
const keep=()=>store.set(clientKey(KEY),drafts);
const blank={id:NEW,name:"",note:"",text:"",custom:true};
const item=id=>id===NEW?blank:cfgItem("prompt",id);
const orig=id=>cfgDefault("prompt."+id)||null;
let at="",caret=false,wide=new Set(),slow=0,drawn=null,next=null,tryApp="",saving="";
const box=()=>$("prText"),fld=k=>document.querySelector(`#custBody [data-pr-f="${k}"]`);

/* ---- the places in a prompt that ApplyJet fills in ---- */
const WHAT={role:"The job title",company:"The company",job:"The link to the job ad",name:"Their name, when it is known",person:"Their name and headline",situation:"Where things stand",applied:"The day you applied",signature:"Your name and contact details"};
const PASTE={humanise:["What the check found","The text to rewrite"],jd_analysis:["The job ad"],inspiration_analysis:["The resume to learn from"]};
const OWN=["{{role}}","{{company}}","{{job link}}","{{name}}","{{applied}}"];
/* the first word decides, like in promptText (03_prompts.js) */
const keyOf=s=>s.slice(2,-2).toLowerCase().replace(/[^a-z0-9]+/g," ").trim().split(" ")[0];
const places=t=>{const seen=new Set();return(String(t).match(/\{\{[^{}\n]*\}\}/g)||[]).map(raw=>({raw,key:keyOf(raw)})).filter(p=>p.key&&!seen.has(p.key)&&seen.add(p.key))};
const pastes=t=>String(t).match(/<<<PASTE[\s\S]*?>>>/g)||[];
const answerKeys=t=>[...new Set([...String(t).matchAll(/"([a-z_]+)"\s*:/g)].map(m=>m[1]))];
const answerPart=t=>(String(t).match(/(?:Return|Answer with) JSON only:?\s*(?:\{\n[\s\S]*?\n\}|\{[^\n]*\})/)||[""])[0];
/* every place the prompt should have: [{raw,what,gone}] */
function wanted(id,text){const o=orig(id),have=places(text),n=pastes(text).length;
  if(!o)return[...OWN.map(raw=>({raw,key:keyOf(raw)}))].map(p=>({raw:p.raw,what:WHAT[p.key]||"",on:have.some(h=>h.key===p.key)}));
  return[...places(o.text).map(p=>({raw:p.raw,what:WHAT[p.key]||"Filled in by ApplyJet",gone:!have.some(h=>h.key===p.key)})),
    ...pastes(o.text).map((raw,i)=>({raw,what:((PASTE[id]||[])[i]||"The text to work on")+" goes here",gone:i>=n}))]}
/* what is wrong with the text, as HTML */
function warnings(id,text){const o=orig(id),out=[];if(!text.trim())return[id===NEW||!o?"":"The text is empty."].filter(Boolean);
  if(o){const gone=wanted(id,text).filter(p=>p.gone);if(gone.length)out.push(`Missing: ${gone.map(p=>`<b>${esc(p.raw)}</b>`).join(", ")}. ApplyJet can't fill in ${gone.length===1?"this part":"these parts"} any more. Tap ${gone.length===1?"it":"one"} in the list below to put it back.`);
    const keys=answerKeys(o.text),lost=keys.filter(k=>!answerKeys(text).includes(k));if(lost.length)out.push(`Missing from the answer format: <b>${lost.slice(0,6).map(k=>esc(k)).join(", ")}${lost.length>6?" and more":""}</b>. ApplyJet may not be able to read the answer.${answerPart(o.text)?` <button type="button" class="foldbtn" data-act="pr-format">Put the original format back</button>`:""}`)}
  const known=new Set([...Object.keys(WHAT),...(o?places(o.text).map(p=>p.key):[])]);const odd=places(text).filter(p=>!known.has(p.key));if(odd.length)out.push(`ApplyJet has nothing to fill in for ${odd.map(p=>`<b>${esc(p.raw)}</b>`).join(", ")}.`);
  const d=drafts[id];if(d&&d.base!==undefined&&d.base!==(item(id)||blank).text&&d.text!==(item(id)||blank).text)out.push("This prompt was also changed somewhere else. Save keeps your text, Cancel shows the other one.");
  return out}

/* ---- drafts ---- */
const saved=id=>{const p=item(id)||blank;return{text:p.text||"",name:p.name||"",note:p.note||"",custom:!!p.custom}};
function dirty(id){const d=drafts[id];if(!d)return false;const s=saved(id);return d.text!==s.text||(s.custom&&(d.name!==s.name||d.note!==s.note))}
/* cheap enough to run on every key: only looks at what is on the screen */
function typedNow(){const t=box();if(!t)return;const s=saved(at),n=fld("name"),o=fld("note"),d={text:t.value,name:n?n.value:s.name,note:o?o.value:s.note};
  const had=drafts[at];d.base=had&&had.base!==undefined?had.base:s.text;drafts[at]=d;if(!dirty(at))delete drafts[at];
  bar();grow(t);clearTimeout(slow);slow=setTimeout(()=>{keep();side()},350)}
function bar(){const b=document.querySelector(".pr-bar");if(b)b.hidden=!(canEdit&&dirty(at))}
/* the box grows with its text (browsers without field-sizing need a little help) */
const grows=!!(window.CSS&&CSS.supports&&CSS.supports("field-sizing","content"));
function grow(t,all){if(grows||!t)return;if(all){const y=scrollY;t.style.height="auto";t.style.height=t.scrollHeight+"px";if(scrollY!==y)scrollTo({top:y})}else if(t.scrollHeight>t.clientHeight+1)t.style.height=t.scrollHeight+"px"}
function cut(){const t=box(),w=t&&t.closest(".pr-box");if(!w)return;w.classList.add("cut");grow(t,true);const long=!wide.has(at)&&t.scrollHeight>t.clientHeight*LONG;w.classList.toggle("cut",long)}
function showAll(){const w=document.querySelector(".pr-box.cut");if(!w)return;wide.add(at);w.classList.remove("cut");const t=box();t.scrollTop=0;grow(t,true)}
/* warnings, places and the buttons on top; never the text itself */
function side(){const t=box();if(!t)return;const p=item(at)||blank,text=t.value,o=orig(at);
  const w=$("prWarn"),W=warnings(at,text),h=W.map(x=>`<p>${x}</p>`).join("");if(w.dataset.h!==h){w.dataset.h=h;w.innerHTML=h}
  /* the box can be long: the bar at the bottom says that something needs a look */
  const st=$("prState"),sh=W.length?`<button type="button" class="foldbtn" data-act="pr-look">Check ${W.length} thing${W.length===1?"":"s"}</button>`:"Not saved";if(st&&st.dataset.h!==sh){st.dataset.h=sh;st.innerHTML=sh}
  const L=wanted(at,text),ph=L.length?`<section class="grp"><h3 class="grp-h">${o?"Filled in by ApplyJet":"Parts ApplyJet can fill in"}</h3><div class="grp-b">${L.map(x=>`<div class="pr-place${x.gone?" gone":""}"><button type="button" class="chipbtn" data-act="pr-put" data-arg="${esc(x.raw)}"${canEdit?"":" disabled"}>${esc(x.raw)}</button><span class="lab">${esc(x.gone?"Missing: "+x.what[0].toLowerCase()+x.what.slice(1):x.what)}</span></div>`).join("")}</div>${canEdit?`<p class="grp-f">Tap one to put it where the cursor is.</p>`:""}</section>`:"";
  const q=$("prPlaces");if(q.dataset.h!==ph){q.dataset.h=ph;redraw(q,ph)}
  document.querySelectorAll('[data-act="pr-try"],[data-act="pr-copy"]').forEach(b=>{b.disabled=!text.trim()});
  const rs=document.querySelector('[data-act="pr-reset"]');if(rs)rs.hidden=!canEdit||!o||(!p.changed&&!dirty(at))}

/* ---- the list ---- */
const nav=(id,o,sign)=>`<button type="button" class="irow inav" data-cust="prompts" data-cust-sub="${esc(id)}">${Kit.icon(o)}${Kit.label(o)}${sign}${ico("i-chev","chev")}</button>`;
const sign=p=>dirty(p.id)?`<span class="pill" data-c="orange">Not saved</span>`:p.changed&&!p.custom?`<span class="pill" data-c="blue">Changed</span>`:"";
const row=p=>nav(p.id,{l:p.name||"No name",sub:p.note,ico:p.custom?"i-edit":p.ico||"i-edit",tile:p.custom?"--green":"--purple"},sign(p));
function list(){const L=cfgItems("prompt"),mine=L.filter(p=>p.custom);return Kit.group("",L.filter(p=>!p.custom).map(row))
  +(mine.length||canEdit?Kit.group("Your own",[...mine.map(row),canEdit?nav(NEW,{l:"Add a prompt",ico:"i-plus",tile:"--blue"},dirty(NEW)?`<span class="pill" data-c="orange">Not saved</span>`:""):""],mine.length?"":"For anything you often ask an AI: it can fill in the job and the company for you."):"")}

/* ---- one prompt ---- */
function open(b,id){const p=item(id);at=id;caret=false;
  if(!p){b.innerHTML=`<div class="card empty">This prompt is gone. It was deleted, maybe on another device.</div>`;return}
  const d=drafts[id]||p,ro=canEdit?"":" readonly",own=!!p.custom;
  b.innerHTML=`<div class="pr-top">${p.note&&!own?`<p class="pr-note">${esc(p.note)}</p>`:""}<button type="button" class="btn ghost sm" data-act="pr-try">${ico("i-play")}Try it</button><button type="button" class="btn ghost sm" data-act="pr-copy">${ico("i-copy")}Copy</button>${canEdit?own?id===NEW?"":`<button type="button" class="btn ghost sm" data-act="pr-del"><span>Delete</span></button>`:`<button type="button" class="btn ghost sm" data-act="pr-reset" hidden><span>Reset to the original</span></button>`:""}</div>
  ${own?`<section class="grp"><div class="grp-b">${[["name","Name",60],["note","What it is for",120]].map(([k,l,m])=>`<div class="irow noic itext"><label class="lab" for="pr_${k}">${l}</label><input id="pr_${k}" class="tinp" type="text" maxlength="${m}" autocomplete="off" data-pr-f="${k}" value="${esc(d[k]||"")}"${canEdit?"":" disabled"}></div>`).join("")}</div></section>`:""}
  <div class="pr-warn" id="prWarn" role="status"></div>
  ${own?`<h3 class="grp-h pr-lab">Text</h3>`:""}<div class="pr-box"><textarea class="pr-text" id="prText" aria-label="Text of the prompt" rows="6" spellcheck="${String(d.text||"").length<8000}" autocapitalize="sentences"${ro}></textarea><div class="pr-more"><button type="button" class="btn sm" data-act="pr-all">Show all text</button></div></div>
  <div id="prPlaces"></div>
  <div class="pr-bar" role="group" aria-label="Your changes" hidden><span id="prState">Not saved</span><button type="button" class="btn ghost sm" data-act="pr-cancel">Cancel</button><button type="button" class="btn sm" data-act="pr-save">Save</button></div>`;
  const t=box();t.value=d.text||"";cut();bar();side();if(id===NEW&&canEdit&&!custPhone.matches)fld("name").focus({preventScroll:true})}
/* live change: the text only follows when nothing is being changed here */
function follow(){const t=box();if(!t)return;if(!dirty(at)&&saving!==at){const s=saved(at);delete drafts[at];if(t.value!==s.text){t.value=s.text;cut()}["name","note"].forEach(k=>{const f=fld(k);if(f&&f.value!==s[k]&&document.activeElement!==f)f.value=s[k]})}bar();side()}

async function save(){const id=at,d=drafts[id],p=item(id);if(!p||!dirty(id))return true;
  if(!d.text.trim()){toast(p.custom?"Write the text first":"The text is empty. Reset puts the original back.");box()&&box().focus();return false}
  if(p.custom&&!d.name.trim()){toast("Give it a name first");fld("name")&&fld("name").focus();return false}
  /* the draft stays until the save has really worked: when it is refused, the text is still here */
  const to=id===NEW?cfgNewId("prompt",d.name):id;saving=id;let ok=false;try{ok=await cfgSet("prompt."+to,p.custom?{name:d.name.trim(),note:d.note.trim(),text:d.text,on:true}:{text:d.text},"Saved")}finally{saving=""}
  if(!ok){drafts[id]={...d,base:undefined};keep();if(at===id&&box()){bar();side()}return false}
  delete drafts[id];keep();if(id===NEW){if(at===NEW&&(ui.cust||{}).sub===NEW)custGo("prompts",to)}else if(at===id)follow();return true}
function drop(id){delete drafts[id];keep()}
onAct("pr-save",async b=>{b.disabled=true;try{await save()}finally{b.disabled=false}});
onAct("pr-cancel",()=>{const id=at,old=drafts[id];drop(id);const back=()=>{drafts[id]=old;keep();if(viewOn("set")&&(ui.cust||{}).sub===id){$("custBody").dataset.at="";renderCust()}else custGo("prompts",id)};
  if(id===NEW)custBack();else follow();toast("Your changes are gone",back)});
onAct("pr-look",()=>{const w=$("prWarn");if(w)w.scrollIntoView({block:"center",behavior:matchMedia("(prefers-reduced-motion:reduce)").matches?"auto":"smooth"})});
onAct("pr-all",()=>{showAll();box().focus({preventScroll:true})});
onAct("pr-copy",()=>{const t=box();if(t)copyText(t.value,"Prompt copied")});
onAct("pr-reset",async b=>{if(!tap2(b,"Tap again to reset"))return;b.querySelector("span").textContent="Reset to the original";const id=at,key="prompt."+id,old=cfgClone(cfgRaw[key]),d=drafts[id];drop(id);if(await cfgReset(key)){follow();toast("The original text is back",()=>{if(d){drafts[id]=d;keep()}cfgSave(key,old).then(()=>{if(at===id&&box()){box().value=(drafts[id]||saved(id)).text;cut();bar();side()}})})}});
onAct("pr-del",async b=>{if(!tap2(b,"Tap again to delete"))return;const id=at,key="prompt."+id,old=cfgClone(cfgRaw[key]);drop(id);if(await cfgReset(key)){toast("Deleted "+(old&&old.name||"the prompt"),()=>cfgSave(key,old));custGo("prompts","")}});
/* put a place, or the answer format, where the cursor is (at the end when the text was never touched) */
function put(x){const t=box();if(!t||t.readOnly)return;showAll();if(!caret)t.setSelectionRange(t.value.length,t.value.length);t.focus({preventScroll:true});
  const s=t.selectionStart,b=t.value[s-1],a=t.value[t.selectionEnd];x=(s&&b&&!/\s|["'(]/.test(b)?" ":"")+x+(a&&/\w/.test(a)?" ":"");
  let ok=false;try{ok=document.execCommand("insertText",false,x)}catch(e){}if(!ok){t.setRangeText(x,t.selectionStart,t.selectionEnd,"end");typedNow()}clearTimeout(slow);keep();side()}
onAct("pr-put",b=>put(b.dataset.arg));
onAct("pr-format",()=>{const o=orig(at),x=o&&answerPart(o.text),t=box();if(!x||!t)return;showAll();t.setSelectionRange(t.value.length,t.value.length);caret=true;t.focus({preventScroll:true});put((t.value.endsWith("\n")||!t.value?"":"\n\n")+x)});

/* ---- try it: the finished text for a real application, with what is in the box now ---- */
const apps=()=>[...rows].filter(r=>r.company||r.role).sort((a,b)=>lastAct(b).localeCompare(lastAct(a))).slice(0,40);
function finished(){const id=at,t=box(),key="prompt."+id,r=apps().find(x=>x.id===tryApp)||apps()[0]||{company:"Example Company",role:"Account Manager"};
  const cv=resumes.find(x=>x.company===r.company&&x.role===r.role&&x.md)||resumes.find(x=>x.md)||{};
  const vars={role:r.role||"",company:r.company||"",job_link:safeUrl(r.link),name:r.contact_name||"",applied:r.date?fmt(r.date):"",signature:[pfName(),pfLine(" · ")].filter(Boolean).join("\n")};
  const paste=id==="jd_analysis"?[r.jd||"(the text of the job ad)"]:id==="humanise"?["(what the check found)",cv.md||"(your text)"]:id==="inspiration_analysis"?["(the resume to learn from)"]:["(your text)"];
  /* promptText reads the saved prompt: show it the text in the box for this one call */
  const was=cfgMemo[key];cfgMemo[key]={...(cfgItem("prompt",id)||blank),text:t?t.value:saved(id).text};
  try{const need=new Set([...places(cfgMemo[key].text).map(p=>p.key)]);for(const k of Object.keys(vars))if(!vars[k]&&!need.has(k.split("_")[0]))delete vars[k];return promptText(id,vars,{paste})}finally{if(was)cfgMemo[key]=was;else delete cfgMemo[key]}}
function drawTry(){const b=$("ajSheetB"),q=b&&b.querySelector("[data-try]");if(!q)return;const L=apps();if(!L.some(r=>r.id===tryApp))tryApp=(L[0]||{}).id||"";
  redraw(q,L.length?Kit.group("",[Kit.pick({l:"Job",act:"pr-app",val:tryApp,opts:L.map(r=>[r.id,[r.company,r.role].filter(Boolean).join(", ")]),drop:true,dis:false})]):`<p class="sub pr-p">You have no applications yet, so this shows an example job.</p>`);
  const s=q.querySelector("select");if(s)s.disabled=false;$("prOut").textContent=finished()}
onAct("pr-try",()=>{openSheet({title:"Try it",wide:true,body:`<p class="sub pr-p">This is what the AI gets. Copy it into any AI to see what it answers.</p><div data-try></div><p class="pr-try" id="prOut"></p>`,foot:`<button type="button" class="btn" data-act="pr-trycopy">${ico("i-copy")}Copy</button>`});drawTry()});
onAct("pr-app",(el,e,v)=>{tryApp=v;drawTry()});
onAct("pr-trycopy",()=>copyText($("prOut").textContent,"Copied. Paste it into your AI."));

/* ---- leaving with text that isn't saved: ask first ---- */
const here=()=>viewOn("set")&&(ui.cust||{}).id==="prompts"&&!!at&&(ui.cust||{}).sub===at&&!!box();
document.addEventListener("click",e=>{const b=e.target.closest&&e.target.closest('[data-cust],[data-v],[data-go],[data-act="cust-back"],[data-kf]');if(!b||b.disabled||!here()||!canEdit||!dirty(at)||b.closest("#ajSheet"))return;
  if(b.dataset.cust==="prompts"&&b.dataset.custSub===at)return;e.preventDefault();e.stopPropagation();if(window.closeMore)closeMore(false);
  const o={...b.dataset},p=item(at)||blank;next=()=>o.cust!==undefined?custGo(o.cust,o.custSub||""):o.v||o.go?show(o.v||o.go,o.tabTo):o.kf!==undefined&&b.isConnected?b.click():custBack();
  openSheet({title:"Save your changes?",body:`<p class="sub pr-p">${p.name?`You changed the prompt ${esc(p.name)}.`:"Your new prompt isn't saved."} Close this to keep editing.</p>`,foot:`<button type="button" class="btn ghost" data-act="pr-leave" data-arg="drop">Don't save</button><button type="button" class="btn" data-act="pr-leave" data-arg="save">Save</button>`})},true);
onAct("pr-leave",async b=>{const go=next;next=null;if(b.dataset.arg==="save"){const ok=await save();closeSheet();if(!ok)return}else{const id=at,old=drafts[id];drop(id);closeSheet();if(old)toast("Not saved",()=>{drafts[id]=old;keep();custGo("prompts",id)})}if(go)go()});

/* ---- the part ---- */
custPart({id:"prompts",l:"Prompts",group:3,order:2,ico:"i-spark",tile:"--purple",note:"What the AI is told for each job. Change the words, not your facts: those are in Your profile.",live:["prompt.","profile"],
  val:()=>{const L=cfgItems("prompt"),n=L.filter(p=>p.changed&&!p.custom).length,m=L.filter(p=>p.custom).length;return[n?n+" changed":"",m?m+" added":""].filter(Boolean).join(", ")},
  title:sub=>sub===NEW?"New prompt":(item(sub)||{}).name||"Prompt",
  render(b,sub){const re=drawn!==null&&drawn!==canEdit;drawn=canEdit;if(!sub){at="";redraw(b,list());return}
    if(at!==sub||!box()||re){if(re&&at===sub&&box())typedNow();open(b,sub)}else if(!item(sub)&&!dirty(sub))open(b,sub);else follow()}});
document.addEventListener("input",e=>{if(e.target.id==="prText"||(e.target.dataset&&e.target.dataset.prF))typedNow()});
document.addEventListener("focusin",e=>{if(e.target.id==="prText"){showAll()}});
document.addEventListener("selectionchange",()=>{if(document.activeElement&&document.activeElement.id==="prText")caret=true});
/* a tap on a place must not take the cursor out of the text */
document.addEventListener("mousedown",e=>{if(e.target.closest&&e.target.closest('[data-act="pr-put"],[data-act="pr-format"],[data-act="fmt-part"]'))e.preventDefault()});
addEventListener("resize",()=>{if(here())grow(box(),true)});
document.addEventListener("aj:rows",()=>{if(drawn!==null&&drawn!==canEdit&&viewOn("set")&&(ui.cust||{}).id==="prompts")renderCust()});
})();

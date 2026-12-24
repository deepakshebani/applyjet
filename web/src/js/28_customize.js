/* ---------- Customize: one list of settings, like Settings on an iPhone ----------
   Every part adds itself with custPart({...}); this file only draws the list, the page around a part, Back and Reset.
     id, l          its name in the list
     group, order   which block of the list it sits in, and where
     ico, tile      icon and tile colour
     note           one short line at the top of its page
     val()          short current value shown in the list ("Blue", "2 changed"); optional
     live           settings that redraw it: ["look"] or ["prompt."] for every prompt
     on             other events that redraw it: ["aj:flow"]; optional
     reset          settings the Reset button puts back; leave out for no Reset button
     own            true when a client has these settings on their own (see CFG_OWN in 00_config.js); the others are the same for everybody
     lc, notec      name and note while a client is open; optional
     title(sub)     page title when a sub page is open; optional
     render(box,sub)  draws the page. Use redraw(box,html) so focus is kept. sub is the open sub page or ""; "projects/p1" is one level deeper
   Open a part from anywhere: custGo("prompts","cover_letter") or <button data-cust="prompts" data-cust-sub="cover_letter">.
   Helpers for parts: custText (one long text with Save), custErr (a message under a row), ordRow (a row with up, down and a switch), swatchRow. */
const CUST=[];
function custPart(p){CUST.push(p);CUST.sort((a,b)=>a.group-b.group||a.order-b.order);const again=()=>{if(viewOn("set"))renderCust()};if(p.live)onCfg(p.live,again);(p.on||[]).forEach(ev=>document.addEventListener(ev,again))}
const custL=p=>clientId&&p.lc||p.l,custNote=p=>clientId&&p.notec||p.note||"";
const custPhone=matchMedia("(max-width:860px)");
/* the open part: what was opened, or the first one on a wide screen */
const custPartNow=()=>CUST.find(p=>p.id===(ui.cust||{}).id)||(custPhone.matches?null:CUST[0])||null;
function custGo(id,sub){ui.cust={id:id||"",sub:sub||""};saveUI();if(viewOn("set"))renderCust();else show("set");scrollTo({top:0});const h=$("custTitle");if(id&&h&&(custPhone.matches||sub))h.focus({preventScroll:true})}
/* one level up: "projects/p1" to "projects", "projects" to the part, the part to the list */
function custBack(){const c=ui.cust||{},sub=c.sub||"",cut=sub.lastIndexOf("/"),up=cut>0?sub.slice(0,cut):"";custGo(sub?c.id:"",up);
  const b=document.querySelector(sub?`#custBody [data-cust-sub="${CSS.escape(sub)}"]`:`#custList [data-cust="${CSS.escape(c.id||"")}"]`);if(b){b.focus({preventScroll:true});b.scrollIntoView({block:"nearest"})}}
function renderCust(){const v=$("v-set");if(!v)return;const p=custPartNow(),sub=p&&(ui.cust||{}).id===p.id?(ui.cust||{}).sub||"":"";v.classList.toggle("part-on",!!(p&&(ui.cust||{}).id));
  const groups=clientId?[[`Only for ${clientNow().name||clientId}`,CUST.filter(x=>x.own)],["For everybody",CUST.filter(x=>!x.own)]]:[...new Set(CUST.map(x=>x.group))].map(g=>["",CUST.filter(x=>x.group===g)]);
  redraw($("custList"),groups.map(([l,list])=>`${l?`<h3 class="grp-h">${esc(l)}</h3>`:""}<div class="grp-b">${list.map(x=>{let val="";try{val=x.val?x.val():""}catch(e){}return`<button type="button" class="irow inav" data-cust="${esc(x.id)}" aria-current="${p&&p.id===x.id}">${Kit.icon(x)}<span class="lab">${esc(custL(x))}</span>${val?`<span class="val">${esc(val)}</span>`:""}${ico("i-chev","chev")}</button>`}).join("")}</div>`).join(""));
  const pane=$("custPane");pane.hidden=!p;if(!p)return;
  const back=!!(ui.cust||{}).id,cut=sub.lastIndexOf("/");$("custBack").hidden=!(back&&(sub||custPhone.matches));$("custBackL").textContent=cut>0?p.title&&p.title(sub.slice(0,cut))||custL(p):sub?custL(p):screenName("set");
  $("custTitle").textContent=sub&&p.title&&p.title(sub)||custL(p);const note=sub?"":clientId&&!p.own?"The same for everybody. "+custNote(p):custNote(p);$("custNote").textContent=note;$("custNote").hidden=!note;const h=$("custHelp");h.dataset.arg="set."+p.id;h.hidden=!GUIDES[h.dataset.arg];
  const ch=!sub&&(p.reset||[]).some(id=>id.endsWith(".")?Object.keys(cfgRaw).some(k=>k.startsWith(id)):cfgChanged(id));$("custReset").hidden=!ch||!canEdit;
  const body=$("custBody");if(body.dataset.at!==p.id+"/"+sub){body.innerHTML="";body.dataset.at=p.id+"/"+sub}
  try{p.render(body,sub)}catch(e){console.error(e);body.innerHTML=`<div class="card empty">This part couldn't open. Reload the page and try again.</div>`}}
document.addEventListener("click",e=>{const b=e.target.closest("[data-cust]");if(b&&!b.disabled)custGo(b.dataset.cust,b.dataset.custSub||"")});
onAct("cust-back",()=>custBack());
onAct("cust-reset",async b=>{const p=custPartNow();if(!p||!tap2(b,"Tap again to reset"))return;const ids=(p.reset||[]).flatMap(id=>id.endsWith(".")?Object.keys(cfgRaw).filter(k=>k.startsWith(id)):[id]).filter(cfgChanged);const old=ids.map(id=>[id,cfgClone(cfgRaw[id])]);
  for(const id of ids)await cfgReset(id);renderCust();toast(p.l+" is back to the default",()=>{old.forEach(([id,v])=>cfgSave(id,v))})});
/* a text that was changed and not saved is drawn again, with the note that says so */
onView("set",()=>{if(custTextNow&&custDraft[custTextNow.key]!==undefined)$("custBody").innerHTML="";renderCust()});
clientAsk(()=>Object.keys(custDraft).length?"You changed a text in Customize and did not save it. It will be lost.":"");
onClient(()=>{Object.keys(custDraft).forEach(k=>delete custDraft[k]);const b=$("custBody");if(b)b.innerHTML=""});
custPhone.addEventListener?.("change",()=>{if(viewOn("set"))renderCust()});

/* a row that opens a sub page: subRow("profile","projects",{l,sub,val,ico,tile}) */
const subRow=(part,sub,o)=>`<button type="button" class="irow inav${o.ico?"":" noic"}" data-cust="${esc(part)}" data-cust-sub="${esc(sub)}">${o.dot?`<i class="cdot" data-c="${esc(o.dot)}"></i>`:Kit.icon(o)}${Kit.label(o)}${o.val?`<span class="val">${esc(o.val)}</span>`:""}${ico("i-chev","chev")}</button>`;
/* a message under a row, until the next good value: custErr(element,"That isn't an email address"); no text = take it away */
function custErr(el,msg){const r=el.closest(".irow");if(!r)return;const n=r.nextElementSibling;if(n&&n.classList.contains("rowerr"))n.remove();if(msg){r.insertAdjacentHTML("afterend",`<div class="err rowerr" role="alert">${esc(msg)}</div>`);el.setAttribute("aria-invalid","true")}else el.removeAttribute("aria-invalid")}
/* the message goes while he types, not when he leaves the box: a button below would jump up from under the click */
document.addEventListener("input",e=>{const t=e.target;if(t.getAttribute&&t.getAttribute("aria-invalid")&&t.closest("#custBody"))custErr(t)});
/* a row in a list with an order: ordRow({id,l,sub,ico,tile,dot,on,lock,first,last,mv:"action",sw:"action",go:["part","sub"]}).
   mv gets (button) with data-arg = id and data-dir = -1 or 1; sw gets (element,event,value) */
function ordRow(o){const dis=!canEdit;const lab=`<span class="lab">${esc(o.l)}${o.sub?`<small>${esc(o.sub)}</small>`:""}</span>`;
  const head=(o.dot?`<i class="cdot" data-c="${esc(o.dot)}"></i>`:Kit.icon(o))+lab;
  return`<div class="irow ordrow${o.ico||o.dot?"":" noic"}${o.on===false?" isoff":""}">${o.go?`<button type="button" class="ordgo" data-cust="${esc(o.go[0])}" data-cust-sub="${esc(o.go[1])}">${head}${ico("i-chev","chev")}</button>`:head}
  ${o.mv?`<span class="ordb"><button type="button" data-act="${esc(o.mv)}" data-arg="${esc(o.id)}" data-dir="-1" aria-label="Move ${esc(o.l)} up"${dis||o.first?" disabled":""}>${ico("i-up")}</button><button type="button" data-act="${esc(o.mv)}" data-arg="${esc(o.id)}" data-dir="1" aria-label="Move ${esc(o.l)} down"${dis||o.last?" disabled":""}>${ico("i-down")}</button></span>`:""}
  ${o.sw?`<input type="checkbox" class="switch" data-chg="${esc(o.sw)}" data-arg="${esc(o.id)}" aria-label="Show ${esc(o.l)}"${o.on===false?"":" checked"}${dis||o.lock?" disabled":""}>`:""}</div>`}
/* move one item in a list; returns the new list */
function moveIn(list,i,dir){const l=list.slice(),j=i+dir;if(i<0||j<0||j>=l.length)return l;[l[i],l[j]]=[l[j],l[i]];return l}
/* after a move the same button keeps the focus, so it can be tapped again and again; at the end of the list the other one gets it */
function ordFocus(b){const{act,arg,dir}=b.dataset;requestAnimationFrame(()=>{const f=d=>document.querySelector(`[data-act="${act}"][data-arg="${CSS.escape(arg)}"][data-dir="${d}"]`);const x=[f(dir),f(-dir)].find(n=>n&&!n.disabled);if(x)x.focus({preventScroll:true})})}
/* colours to choose from: swatchRow([["blue","Blue"],...],"blue","action",arg) */
const swatchRow=(list,val,act,arg)=>`<div class="irow noic swrow"><div class="swatches" role="group" aria-label="Colour">${list.map(([k,l])=>`<button type="button" class="sw" data-act="${esc(act)}" data-arg="${esc(k)}"${arg!=null?` data-of="${esc(arg)}"`:""} data-c="${esc(k)}" aria-pressed="${k===val}"${canEdit?"":" disabled"}><span></span>${esc(l)}</button>`).join("")}</div></div>`;

/* ---------- a page with one long text ----------
   custText(box,{key,l,text,rows,max,note,above,save:async v=>true|false,reset:async()=>{}})
   What was typed is kept until it is saved or thrown away, also when he looks at another page or live data arrives. reset only when there is something to put back. */
const custDraft={};let custTextNow=null;
function custText(box,o){custTextNow=o;const d=custDraft[o.key],t=box.querySelector(".ctx");
  if(t&&t.dataset.key===o.key&&(document.activeElement===t||d!==undefined)){custTextSync();return}
  box.innerHTML=`${o.above||""}${d!==undefined?`<div class="schro">${ico("i-bell")}<span>You changed this text but did not save it yet.</span></div>`:""}${o.note?`<p class="sub ctnote">${esc(o.note)}</p>`:""}<textarea id="custTxt" class="inp ctx" aria-label="${esc(o.l)}" data-key="${esc(o.key)}" rows="${o.rows||16}" maxlength="${o.max||60000}"${canEdit?"":" readonly"}>${esc(d!==undefined?d:o.text)}</textarea>
  <div class="toolbar ctbar"><button class="btn" type="button" data-act="ct-save"><span>Save</span></button><button class="btn ghost" type="button" data-act="ct-cancel">Undo changes</button><button class="btn ghost" type="button" data-act="ct-grow" id="ctGrow">Expand</button><button class="btn ghost" type="button" data-act="ct-copy">Copy</button>${o.reset&&canEdit?`<button class="btn ghost" type="button" data-act="ct-reset"><span>Back to the original</span></button>`:""}<span class="sub num" id="ctN"></span></div>`;custTextSync()}
function custTextSync(){const t=document.querySelector("#custBody .ctx"),o=custTextNow;if(!t||!o)return;const same=t.value===o.text;$("ctN").textContent=t.value.length.toLocaleString("en-IE")+" characters";
  const s=document.querySelector('[data-act="ct-save"]'),c=document.querySelector('[data-act="ct-cancel"]');s.disabled=same||!t.value.trim()||!canEdit;c.hidden=same;const big=t.classList.contains("full");$("ctGrow").hidden=!big&&t.scrollHeight<=t.clientHeight+4;$("ctGrow").textContent=big?"Shrink":"Expand"}
/* the whole text at once instead of a box that scrolls */
onAct("ct-grow",()=>{const t=document.querySelector("#custBody .ctx");if(!t)return;const on=t.classList.toggle("full");t.style.height=on?t.scrollHeight+4+"px":"";custTextSync();if(!on)t.scrollIntoView({block:"nearest"})});
document.addEventListener("input",e=>{if(!e.target.matches||!e.target.matches("#custBody .ctx")||!custTextNow)return;const v=e.target.value;if(v===custTextNow.text)delete custDraft[custTextNow.key];else custDraft[custTextNow.key]=v;custTextSync()});
onAct("ct-save",async b=>{const o=custTextNow,t=document.querySelector("#custBody .ctx");if(!o||!t)return;const v=t.value;b.disabled=true;const ok=await o.save(v);if(ok){delete custDraft[o.key];o.text=v;if(document.activeElement===t)t.blur();renderCust()}else custTextSync()});
onAct("ct-cancel",()=>{const o=custTextNow,was=custDraft[o.key];delete custDraft[o.key];$("custBody").innerHTML="";renderCust();toast("Changes undone",()=>{custDraft[o.key]=was;$("custBody").innerHTML="";renderCust()})});
onAct("ct-copy",()=>{const t=document.querySelector("#custBody .ctx");if(t)copyText(t.value)});
onAct("ct-reset",async b=>{if(!tap2(b,"Tap again to replace your text"))return;const o=custTextNow;delete custDraft[o.key];await o.reset();$("custBody").innerHTML="";renderCust()});

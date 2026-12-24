/* ---------- the kit: small shared parts every screen uses, so they look and behave the same ----------
   Buttons:   data-act="name" + onAct("name",(button,event)=>{...}). data-arg carries one value.
   Settings:  Kit.toggle/pick/step/text/area/color write straight to the settings store: f:"resume.size.body" (doc id, then the path).
   Lists:     more.take(id,list,n,redraw) + more.foot(id): the first n rows, then one Show more button. No scroll boxes inside the page.
   Long text: fold(key,html,lines): cut to a few lines with Show more. */
const ico=(id,cls)=>`<svg class="ico${cls?" "+cls:""}" aria-hidden="true"><use href="#${id}"/></svg>`;
const ACTS={};
const onAct=(name,fn)=>{ACTS[name]=fn};
document.addEventListener("click",e=>{const b=e.target.closest("[data-act]");if(!b||b.disabled||b.getAttribute("aria-disabled")==="true")return;const f=ACTS[b.dataset.act];if(f)f(b,e);else console.error("No action for "+b.dataset.act)});

/* read and write "resume.size.body" or "prompt.resume:text" style paths. An item id has a dot in it, so its path starts after ":" */
const cfgSplit=f=>{const i=f.indexOf(":");if(i>0)return[f.slice(0,i),f.slice(i+1).split(".")];const p=f.split(".");return[p[0],p.slice(1)]};
const cfgFull=id=>id.includes(".")?cfgItem(id.slice(0,id.indexOf(".")),id.slice(id.indexOf(".")+1))||{}:cfg(id);
const cfgGet=f=>{const[id,p]=cfgSplit(f);return p.reduce((o,k)=>o==null?undefined:o[k],cfgFull(id))};
const cfgPut=(f,v,say)=>{const[id,p]=cfgSplit(f);const o={};let c=o;p.slice(0,-1).forEach(k=>{c=c[k]={}});c[p[p.length-1]]=v;return cfgSet(id,o,say)};

const Kit={
  /* a titled group of rows, like a section in iPhone Settings. title and foot are plain text; rows are HTML from the builders below */
  group(title,rows,foot,id){const r=[].concat(rows).filter(Boolean).join("");return`<section class="grp"${id?` id="${esc(id)}"`:""}>${title?`<h3 class="grp-h">${esc(title)}</h3>`:""}<div class="grp-b">${r}</div>${foot?`<p class="grp-f">${esc(foot)}</p>`:""}</section>`},
  icon(o){return o.ico?`<span class="ic" style="background:var(${esc(o.tile||"--blue")})">${ico(o.ico)}</span>`:""},
  label(o,forId){return`<${forId?`label for="${forId}"`:"span"} class="lab">${esc(o.l)}${o.sub?`<small>${esc(o.sub)}</small>`:""}</${forId?"label":"span"}>`},
  /* any row: right = HTML on the right side */
  row(o){return`<div class="irow${o.ico?"":" noic"}${o.wrap?" wrap":""}${o.cls?" "+esc(o.cls):""}">${Kit.icon(o)}${Kit.label(o)}${o.right||""}</div>`},
  /* a row that opens something. act + arg, or v = a screen id */
  nav(o){return`<button type="button" class="irow inav${o.ico?"":" noic"}" ${o.v?`data-v="${esc(o.v)}"`:`data-act="${esc(o.act)}"`}${o.arg!=null?` data-arg="${esc(o.arg)}"`:""}>${Kit.icon(o)}${Kit.label(o)}${o.val?`<span class="val">${esc(o.val)}</span>`:""}${ico("i-chev","chev")}</button>`},
  /* a row that is a button, blue text; o.bad = red */
  button(o){return`<button type="button" class="irow ibtn noic${o.bad?" bad":""}" data-act="${esc(o.act)}"${o.arg!=null?` data-arg="${esc(o.arg)}"`:""}${o.dis?" disabled":""}>${o.ico?ico(o.ico):""}<span>${esc(o.l)}</span></button>`},
  /* on/off switch. f = where it is saved; on overrides what is shown; act instead of f = your own handler (event "change" is not needed) */
  toggle(o){const id="k"+(Kit.n=(Kit.n||0)+1),on=o.on!==undefined?o.on:!!cfgGet(o.f);return`<div class="irow${o.ico?"":" noic"}">${Kit.icon(o)}${Kit.label(o,id)}<input type="checkbox" class="switch" id="${id}"${o.f?` data-f="${esc(o.f)}"`:""}${o.act?` data-chg="${esc(o.act)}"`:""}${o.arg!=null?` data-arg="${esc(o.arg)}"`:""}${on?" checked":""}${o.dis||!canEdit?" disabled":""}></div>`},
  /* choose one of a few: up to 4 short options become a segmented control, more become a drop-down */
  pick(o){const val=String(o.val!==undefined?o.val:cfgGet(o.f)??"");const opts=o.opts.map(x=>Array.isArray(x)?x:[x,x]);const dis=o.dis||!canEdit;const at=`${o.f?` data-f="${esc(o.f)}"`:""}${o.act?` data-chg="${esc(o.act)}"`:""}${o.arg!=null?` data-arg="${esc(o.arg)}"`:""}`;
    if(!o.drop&&opts.length<=4&&opts.every(x=>String(x[1]).length<=11))return`<div class="irow wrap${o.ico?"":" noic"}">${Kit.icon(o)}${Kit.label(o)}<div class="seg ios" role="group" aria-label="${esc(o.l)}"${at}>${opts.map(x=>`<button type="button" data-pick="${esc(x[0])}" aria-pressed="${String(x[0])===val}"${dis?" disabled":""}>${esc(x[1])}</button>`).join("")}</div></div>`;
    const id="k"+(Kit.n=(Kit.n||0)+1);return`<div class="irow${o.ico?"":" noic"}">${Kit.icon(o)}${Kit.label(o,id)}<span class="selw"><select id="${id}" class="sel"${at}${dis?" disabled":""}>${opts.map(x=>`<option value="${esc(x[0])}"${String(x[0])===val?" selected":""}>${esc(x[1])}</option>`).join("")}</select>${ico("i-chev")}</span></div>`},
  /* number with - and + */
  step(o){const v=+(o.val!==undefined?o.val:cfgGet(o.f))||0,dis=o.dis||!canEdit;const b=(d,i,t)=>`<button type="button" data-step="${d}" aria-label="${t} ${esc(o.l)}"${dis||(d<0?v<=o.min:v>=o.max)?" disabled":""}>${ico(i)}</button>`;
    return`<div class="irow${o.ico?"":" noic"}">${Kit.icon(o)}${Kit.label(o)}<span class="val num">${esc(v+(o.unit||""))}</span><span class="stepper"${o.f?` data-f="${esc(o.f)}"`:""}${o.act?` data-chg="${esc(o.act)}"`:""}${o.arg!=null?` data-arg="${esc(o.arg)}"`:""} data-min="${o.min}" data-max="${o.max}" data-by="${o.by||1}" data-val="${v}">${b(-1,"i-minus","Less")}${b(1,"i-plus","More")}</span></div>`},
  /* one line of text; saved when the person leaves the box. long:true = label above the box on a phone */
  text(o){const id="k"+(Kit.n=(Kit.n||0)+1),v=o.val!==undefined?o.val:cfgGet(o.f)??"";return`<div class="irow noic itext${o.long?" ilong":""}">${Kit.label(o,id)}<input id="${id}" class="tinp" type="${esc(o.type||"text")}" value="${esc(v)}"${o.f?` data-f="${esc(o.f)}"`:""}${o.act?` data-chg="${esc(o.act)}"`:""}${o.arg!=null?` data-arg="${esc(o.arg)}"`:""} maxlength="${o.max||200}" autocomplete="off"${o.type==="url"?' inputmode="url"':""}${o.dis||!canEdit?" disabled":""}></div>`},
  /* a long text */
  area(o){const id="k"+(Kit.n=(Kit.n||0)+1),v=o.val!==undefined?o.val:cfgGet(o.f)??"";return`<div class="irow noic iarea">${Kit.label(o,id)}<textarea id="${id}" class="inp" rows="${o.rows||6}"${o.f?` data-f="${esc(o.f)}"`:""}${o.act?` data-chg="${esc(o.act)}"`:""}${o.arg!=null?` data-arg="${esc(o.arg)}"`:""} maxlength="${o.max||60000}" spellcheck="${o.spell===false?"false":"true"}"${o.dis||!canEdit?" disabled":""}>${esc(v)}</textarea></div>`},
  color(o){const id="k"+(Kit.n=(Kit.n||0)+1),v=String(o.val!==undefined?o.val:cfgGet(o.f)||"");return`<div class="irow${o.ico?"":" noic"}">${Kit.icon(o)}${Kit.label(o,id)}<input id="${id}" type="color" class="colr" value="${/^#[0-9a-f]{6}$/i.test(v)?v:"#007aff"}"${o.f?` data-f="${esc(o.f)}"`:""}${o.act?` data-chg="${esc(o.act)}"`:""}${!canEdit?" disabled":""}></div>`}
};
/* every kit control saves here. A control with act (data-chg) calls that action with (element, event, value) instead */
function kitSave(el,v,e){const chg=el.dataset.chg;if(chg){const f=ACTS[chg];if(f)f(el,e,v);else console.error("No action for "+chg);return}
  const f=el.dataset.f;if(!f)return;const cur=cfgGet(f);if(typeof cur==="number"&&typeof v==="string"&&v.trim()!==""&&!isNaN(+v))v=+v;if(cfgSame(cur,v))return;cfgPut(f,v)}
document.addEventListener("change",e=>{const t=e.target;if(!t.matches||!t.matches("[data-f],[data-chg]"))return;if(t.matches("input.switch,input[type=checkbox]"))kitSave(t,t.checked,e);else if(t.matches("select,input,textarea"))kitSave(t,t.value,e)});
document.addEventListener("click",e=>{const p=e.target.closest("[data-pick]");if(p){const g=p.closest("[data-f],[data-chg]");if(!g||p.disabled)return;g.querySelectorAll("[data-pick]").forEach(b=>b.setAttribute("aria-pressed",String(b===p)));kitSave(g,p.dataset.pick,e);return}
  const s=e.target.closest("[data-step]");if(s&&!s.disabled){const g=s.closest(".stepper[data-val]");if(!g)return;const by=+g.dataset.by||1,v=Math.max(+g.dataset.min,Math.min(+g.dataset.max,Math.round((+g.dataset.val+by*+s.dataset.step)*100)/100));g.dataset.val=v;kitSave(g,v,e)}});
/* keep focus on the same control after a panel is drawn again: redraw(el,html) */
function redraw(box,html){if(!box)return;const a=document.activeElement;let key=null,sel=null;if(a&&box.contains(a)){const g=a.closest("[data-f],[data-chg],[data-act]")||a;key=[g.dataset.f||"",g.dataset.chg||"",g.dataset.act||"",g.dataset.arg||"",a.dataset.pick||"",a.dataset.step||"",a.dataset.dir||"",a.id&&!/^k\d+$/.test(a.id)?a.id:""].join("|");try{sel=[a.selectionStart,a.selectionEnd]}catch(x){}}
  box.innerHTML=html;if(key==null||key==="|||||||")return;for(const el of box.querySelectorAll("button,input,select,textarea")){const g=el.closest("[data-f],[data-chg],[data-act]")||el;if([g.dataset.f||"",g.dataset.chg||"",g.dataset.act||"",g.dataset.arg||"",el.dataset.pick||"",el.dataset.step||"",el.dataset.dir||"",el.id&&!/^k\d+$/.test(el.id)?el.id:""].join("|")===key){if(!el.disabled)el.focus({preventScroll:true});if(sel&&sel[0]!=null)try{el.setSelectionRange(sel[0],sel[1])}catch(x){}break}}}

/* ---------- long lists: first n rows, then "Show more". Stays open when live data redraws the list ---------- */
const more=(()=>{const st={},fn={},info={};
  return{
    take(id,list,n,again){if(again)fn[id]=again;const lim=Math.max(n,st[id]||0);info[id]={total:list.length,n,shown:Math.min(lim,list.length)};return list.slice(0,lim)},
    foot(id){const i=info[id];if(!i||i.total<=i.n)return"";const left=i.total-i.shown;return`<div class="morebar">${left>0?`<button type="button" class="btn ghost sm" data-act="more" data-arg="${esc(id)}">Show more (${left})</button>`:""}${i.shown>i.n?`<button type="button" class="btn ghost sm" data-act="less" data-arg="${esc(id)}">Show less</button>`:""}</div>`},
    /* the same button inside a <ul>, or a <tr> of a table with this many columns */
    li(id){const f=more.foot(id);return f?`<li class="morerow">${f}</li>`:""},
    tr(id,cols){const f=more.foot(id);return f?`<tr class="morerow"><td colspan="${cols}">${f}</td></tr>`:""},
    reset(id){delete st[id]},
    _open(id){const i=info[id];if(!i)return;st[id]=i.shown+Math.max(20,i.n);fn[id]&&fn[id]()},
    _less(id){delete st[id];fn[id]&&fn[id]()}}})();
onAct("more",b=>{const id=b.dataset.arg;more._open(id)});
onAct("less",b=>{const id=b.dataset.arg;more._less(id);const f=document.querySelector(`[data-act="more"][data-arg="${CSS.escape(id)}"]`);if(f){f.focus({preventScroll:true});f.scrollIntoView({block:"nearest"})}});

/* ---------- long text: a few lines, then "Show more" (the button appears only when text is cut) ---------- */
const foldOpen=new Set();
const fold=(key,html,lines)=>`<div class="fold${foldOpen.has(key)?" on":""}" data-fold="${esc(key)}"><div class="fold-b" style="--lines:${lines||3}">${html}</div><button type="button" class="foldbtn" data-act="fold" aria-expanded="${foldOpen.has(key)}" hidden>${foldOpen.has(key)?"Show less":"Show more"}</button></div>`;
onAct("fold",b=>{const f=b.closest("[data-fold]"),k=f.dataset.fold,on=!foldOpen.has(k);on?foldOpen.add(k):foldOpen.delete(k);f.classList.toggle("on",on);b.textContent=on?"Show less":"Show more";b.setAttribute("aria-expanded",String(on))});
function syncFolds(){document.querySelectorAll(".view:not([hidden]) [data-fold],.drawer.on [data-fold],.modal.on [data-fold],.ajsheet.on [data-fold]").forEach(f=>{const t=f.firstElementChild,b=f.lastElementChild;const cut=f.classList.contains("on")||t.scrollHeight>t.clientHeight+2;if(b.hidden===cut)b.hidden=!cut})}
let foldQ=0;const foldSoon=()=>{if(!foldQ)foldQ=requestAnimationFrame(()=>{foldQ=0;syncFolds()})};
new MutationObserver(foldSoon).observe(document.documentElement,{childList:true,subtree:true,attributes:true,attributeFilter:["hidden","class"]});addEventListener("resize",foldSoon);

/* ---------- a sheet: slides up on a phone, a centred card on a computer. One at a time ----------
   openSheet({title,body,foot,wide,tip,onClose}) returns the sheet element (tip = a narrow card for a few lines); closeSheet() closes it.
   Escape, the dark area, the X and a swipe down all close it. Focus stays inside and goes back where it was. */
let sheetBack=null,sheetDone=null;
function sheetEl(){let s=document.getElementById("ajSheet");if(s)return s;const w=document.createElement("div");w.innerHTML=`<div class="jh-scrim" id="ajScrim"></div><div class="ajsheet" id="ajSheet" role="dialog" aria-modal="true" aria-labelledby="ajSheetT" inert><div class="grabber" aria-hidden="true"></div><div class="sheet-h"><h2 id="ajSheetT"></h2><button class="ib2" type="button" data-act="sheet-x" aria-label="Close">${ico("i-x")}</button></div><div class="ajsheet-b" id="ajSheetB"></div><div class="ajsheet-f" id="ajSheetF"></div></div>`;
  while(w.firstChild)document.body.appendChild(w.firstChild);s=document.getElementById("ajSheet");document.getElementById("ajScrim").addEventListener("click",()=>closeSheet());
  let y0=null;s.addEventListener("pointerdown",e=>{if(e.target.closest(".grabber,.sheet-h")&&!e.target.closest("button"))y0=e.clientY});addEventListener("pointerup",e=>{if(y0!=null&&e.clientY-y0>60)closeSheet();y0=null});
  document.addEventListener("keydown",e=>{if(!s.classList.contains("on"))return;if(e.key==="Escape"){e.stopPropagation();closeSheet();return}if(e.key==="Tab"){const f=[...s.querySelectorAll("button,input,select,textarea,a[href],summary")].filter(x=>!x.disabled&&x.offsetParent!==null);if(!f.length)return;const a=f[0],z=f[f.length-1];if(e.shiftKey&&document.activeElement===a){e.preventDefault();z.focus()}else if(!e.shiftKey&&document.activeElement===z){e.preventDefault();a.focus()}}},true);return s}
function openSheet(o){const s=sheetEl(),was=s.classList.contains("on");if(was&&sheetDone){const d=sheetDone;sheetDone=null;d()}if(!was)sheetBack=document.activeElement;sheetDone=o.onClose||null;
  document.getElementById("ajSheetT").textContent=o.title||"";document.getElementById("ajSheetB").innerHTML=o.body||"";const f=document.getElementById("ajSheetF");f.innerHTML=o.foot||"";f.hidden=!o.foot;s.classList.toggle("wide",!!o.wide);s.classList.toggle("tip",!!o.tip);
  s.inert=false;s.classList.add("on");document.getElementById("ajScrim").classList.add("on");document.getElementById("ajSheetB").scrollTop=0;setTimeout(()=>{if(!s.contains(document.activeElement)){const a=s.querySelector("[autofocus]")||s.querySelector(".ajsheet-b button,.ajsheet-b input,.ajsheet-b select,.ajsheet-b textarea")||s.querySelector("button");a&&a.focus({preventScroll:true})}},60);return s}
function closeSheet(){const s=document.getElementById("ajSheet");if(!s||!s.classList.contains("on"))return;s.classList.remove("on");s.inert=true;document.getElementById("ajScrim").classList.remove("on");const d=sheetDone;sheetDone=null;if(d)d();const b=sheetBack;sheetBack=null;if(b&&b.isConnected&&b.focus)b.focus({preventScroll:true})}
onAct("sheet-x",()=>closeSheet());

/* ---------- small helpers ---------- */
/* delete and reset need two taps: if(!tap2(button,"Tap again to delete"))return; */
function tap2(b,ask){if(b.dataset.sure==="1"){delete b.dataset.sure;return true}const t=b.querySelector("span")||b,old=t.textContent;b.dataset.sure="1";t.textContent=ask||"Tap again to confirm";setTimeout(()=>{if(b.dataset.sure==="1"){delete b.dataset.sure;t.textContent=old}},3500);return false}
async function copyText(text,okMsg){try{await navigator.clipboard.writeText(text);toast(okMsg||"Copied");return true}catch(e){openSheet({title:"Copy this text",body:`<p class="sub">Copying is blocked in this view. The text is selected: press Ctrl+C, or hold it and choose Copy.</p><textarea class="inp" id="ajCopy" rows="10" readonly aria-label="Text to copy">${esc(text)}</textarea>`});const t=document.getElementById("ajCopy");t.focus();t.select();return false}}
const DL_MSG={declined:"Download cancelled",cancelled:"Download cancelled",rate_limited:"Another download is still waiting. Try again in a moment.",too_large:"That file is too large.",rejected_extension:"This file type can't be saved here.",extension_not_enabled:"This file type can't be saved here.",host_unavailable:"This app can't save files. Open ApplyJet in a browser."};
/* save a file the person asked for (text, Blob or bytes) */
async function saveFile(filename,data){if(!downloads){toast("Saving files isn't available in this view");return false}try{const r=await downloads.save({filename,data});toast((r&&r.status==="delivered"?"Sent ":"Saved ")+filename);return true}catch(e){const c=e&&e.code;toast(DL_MSG[c]||"Couldn't save the file"+(c?" ("+c+")":""));return false}}
/* load a library the first time it is needed */
const libs={};
function needLib(name,src,test){if(test())return Promise.resolve(test());if(!libs[name])libs[name]=new Promise((ok,no)=>{const s=document.createElement("script");s.src=src;s.onload=()=>test()?ok(test()):no(Object.assign(new Error(name+" didn't load"),{code:"no_lib"}));s.onerror=()=>{delete libs[name];s.remove();no(Object.assign(new Error(name+" didn't load"),{code:"no_lib"}))};document.head.appendChild(s)});return libs[name]}
const needDocx=()=>needLib("docx","https://cdn.jsdelivr.net/npm/docx@8.5.0/build/index.umd.js",()=>window.docx&&window.docx.Packer?window.docx:null);
const needXlsx=()=>needLib("xlsx","https://cdnjs.cloudflare.com/ajax/libs/xlsx/0.18.5/xlsx.full.min.js",()=>window.XLSX||null);

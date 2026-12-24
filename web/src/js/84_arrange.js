/* ---------- rearrange the app where things stand, like the home screen of an iPhone ----------
   Press and hold a menu entry, an entry of the phone bar or of the More sheet, a number box, a card or a view of Applications, or tap
   Rearrange in Customize > Screens. Then drag to move, minus to hide, plus to bring back. Done, Escape or another screen ends it.
   Everything is saved with cfgSet("layout",...), the same settings as Customize > Screens, so both always show the same.
     ZONES        the places with things that can move. A thing is named kind:id, for example "screen:board" or "card:rem"
     change(fn)   does something to the order and lets everything glide from where it was to where it is now
     lift, aim, drop   one drag. While it lasts only the page is changed (preview); drop() saves
   With a finger the page must not scroll while something is dragged: that is the only time touchmove is stopped. css: 66_arrange.css ---------- */
(()=>{
const HOLD=450,GRAB=170,MAXTABS=4;
const ZONES={
  menu:{box:$("nav"),at:"[data-v]",key:"v",kind:"screen",axis:"y",scroll:()=>document.querySelector(".side")},
  bar:{box:$("bnav"),at:"[data-v]",key:"v",kind:"screen"},
  more:{box:$("moreList"),at:"[data-v]",key:"v",kind:"screen",scroll:()=>$("moreSheet")},
  kpis:{box:$("kpis"),at:"[data-kpi-id]",key:"kpiId",kind:"box",page:true},
  cards:{box:$("dashCards"),at:"[data-card-id]",key:"cardId",kind:"card",page:true},
  views:{box:document.querySelector('[data-tabs="board"]'),at:"[data-tab]",key:"tab",kind:"view",axis:"x",scroll:()=>ZONES.views.box}};
Object.entries(ZONES).forEach(([k,z])=>{z.name=k});
let on=false,where="",hold=null,drag=null,down=false,deaf=false,mute=0,byTouch=false;

const lay=()=>cfg("layout"),save=patch=>cfgSet("layout",patch);
const calm=()=>matchMedia("(prefers-reduced-motion:reduce)").matches;
/* the text size in Customize zooms the page: what the browser measures has to be divided by it */
const zoomOf=()=>+getComputedStyle(document.body).zoom||1;
const sheetOpen=()=>$("moreSheet").classList.contains("open");
const seen=e=>e.getClientRects().length>0;
const idOf=(z,e)=>e.dataset[z.key],keyOf=(z,e)=>z.kind+":"+idOf(z,e);
const all=z=>[...z.box.querySelectorAll(z.at)];
/* the things of a place that can be seen now */
const items=z=>z.name==="more"&&!sheetOpen()?[]:all(z).filter(seen);
const shown=()=>Object.values(ZONES).filter(z=>items(z).length);
const idsOf=z=>items(z).map(e=>idOf(z,e));
const lockedId=(kind,id)=>kind==="view"||kind==="screen"&&!!(SCREENS.find(s=>s.id===id)||{}).lock;
const nameOf=(kind,id)=>kind==="screen"?screenName(id):((kind==="box"?KPIS:kind==="card"?CARDS:VIEWS).find(x=>x.id===id)||{}).l||id;
/* the thing under a finger, the mouse or the focus: {z,el} */
function find(t){if(!t||!t.closest)return null;for(const z of Object.values(ZONES))if(z.box.contains(t)){const el=t.closest(z.at);if(el&&z.box.contains(el)&&seen(el))return{z,el}}return null}
function findKey(key){for(const z of shown())for(const el of items(z))if(keyOf(z,el)===key)return{z,el};return null}

/* ---------- the settings ---------- */
const fullOrder=()=>screens(true).map(s=>s.id).filter(id=>id!=="set");
/* put the visible ones in a new order; the hidden ones between them keep their places */
const weave=(full,seq)=>{const l=seq.slice();return full.map(id=>seq.includes(id)?l.shift():id)};
/* the standard order is not saved, so better defaults still arrive */
const orNull=(ids,std)=>cfgSame(ids,std.map(x=>x.id))?null:ids;
const orderPatch=ids=>({order:orNull(ids,SCREENS.filter(s=>s.id!=="set"))});
const patchOf={
  menu:ids=>orderPatch(weave(fullOrder(),ids)),
  more:ids=>orderPatch(weave(fullOrder(),ids.filter(id=>id!=="set"))),
  bar:ids=>({tabs:ids}),
  kpis:ids=>({kpis:{order:orNull(weave(dashKpis(true).map(k=>k.id),ids),KPIS)}}),
  cards:ids=>({cards:{order:orNull(weave(dashCards(true).map(c=>c.id),ids),CARDS)}}),
  views:ids=>({views:orNull(ids,VIEWS)})};
const tabIds=()=>navTabs().map(s=>s.id);
/* from the bar to More, at a place in its list (or where its order puts it); from More to the bar */
function toMore(id,at){const p={tabs:tabIds().filter(x=>x!==id)};if(at==null||id==="set")return p;
  const list=screens().map(s=>s.id).filter(x=>x!=="set"&&!p.tabs.includes(x)&&x!==id),full=fullOrder().filter(x=>x!==id);
  const i=list[at]!==undefined?full.indexOf(list[at]):list.length?full.indexOf(list[list.length-1])+1:full.length;full.splice(i,0,id);return{...p,...orderPatch(full)}}
function toBar(id,at){const t=tabIds();if(t.length<MAXTABS)t.splice(Math.min(at,t.length),0,id);else t[Math.min(at,MAXTABS-1)]=id;return{tabs:t}}
const HIDE={screen:[()=>lay().hidden||[],h=>({hidden:h})],box:[()=>(lay().kpis||{}).hidden||[],h=>({kpis:{hidden:h}})],card:[()=>(lay().cards||{}).hidden||[],h=>({cards:{hidden:h}})]};
function setHidden(key,off){const[kind,id]=key.split(":"),[get,put]=HIDE[kind],h=get().filter(x=>x!==id);if(off)h.push(id);return save(put(h))}
/* what Reset puts back: the order and the hidden ones of what is on the screen now */
function standard(){const n=shown().map(z=>z.name),has=(...l)=>l.some(x=>n.includes(x)),dash=ui.view==="dash",p={};
  if(has("menu","bar","more"))Object.assign(p,{order:null,hidden:null});if(has("bar"))p.tabs=null;if(dash)Object.assign(p,{cards:{order:null,hidden:null},kpis:{order:null,hidden:null}});if(has("views"))p.views=null;return p}
const isStandard=()=>cfgSame(cfgApply(cfgClone(lay()),standard(),cfgDefault("layout")),lay());
const before=(p,was)=>Object.fromEntries(Object.keys(p).map(k=>[k,p[k]===null?(was||{})[k]??null:before(p[k],(was||{})[k])]));

/* ---------- moving on the screen ---------- */
/* the middle of everything that can be seen: a middle does not change while a thing wiggles */
function spots(){const m=new Map();shown().forEach(z=>items(z).forEach(e=>{const r=(drag&&drag.el===e&&drag.ghost||e).getBoundingClientRect();m.set(keyOf(z,e),[r.left+r.width/2,r.top+r.height/2])}));return m}
function glide(from,skip){if(calm())return;const z0=zoomOf();shown().forEach(z=>items(z).forEach(e=>{if(e===skip)return;const a=from.get(keyOf(z,e)),r=e.getBoundingClientRect();
  if(!a){e.animate([{scale:.5,opacity:0},{scale:1,opacity:1}],{duration:260,easing:"cubic-bezier(.32,.72,0,1)"});return}
  const x=(a[0]-r.left-r.width/2)/z0,y=(a[1]-r.top-r.height/2)/z0;if(Math.abs(x)+Math.abs(y)>2)e.animate([{translate:`${x}px ${y}px`},{translate:"0px 0px"}],{duration:280,easing:"cubic-bezier(.32,.72,0,1)"})}))}
function change(fn){const from=spots(),r=fn();dress();glide(from);return r}
/* put the elements of a place in this order. The one that is held (keep) never leaves the page, else a finger would lose it */
function put(z,ids,keep){if(!cfgSame(idsOf(z),ids)){const by=new Map(items(z).map(e=>[idOf(z,e),e])),els=ids.map(id=>by.get(id)),k=els.indexOf(keep);
    els.slice(0,k).forEach(e=>z.box.insertBefore(e,keep));let p=keep;els.slice(k+1).forEach(e=>{p.after(e);p=e})}
  if(z.page)DASH.layout({[z.name]:ids})}
/* do something that changes the height of the page, and keep this element where it is */
function steady(el,fn){const y=el&&el.isConnected?el.getBoundingClientRect().top:null;fn();if(y!=null&&seen(el))scrollBy({top:el.getBoundingClientRect().top-y,behavior:"instant"})}

/* ---------- start, end and the bar ---------- */
const bar=document.createElement("div");bar.className="arrbar";bar.id="arrBar";bar.hidden=true;bar.tabIndex=-1;bar.setAttribute("role","region");bar.setAttribute("aria-label","Rearrange");
bar.innerHTML=`<p class="arr-t">Drag to move, minus to hide<small id="arrFor" hidden>The same for everybody</small></p><div class="arr-hid" id="arrHid" role="group" aria-label="Hidden" hidden></div>
  <div class="arr-b"><button type="button" class="btn ghost sm" id="arrReset" data-act="arr-reset"><span>Reset</span></button><button type="button" class="btn sm" data-act="arr-done">Done</button></div><p class="visually-hidden" id="arrSay" aria-live="polite"></p>
  <p id="arrHow" hidden>Arrow keys move it, Delete hides it</p>`;
const top0=document.querySelector(".top");top0.before(bar);
/* the hidden ones: a normal wheel moves the row sideways, and a faded edge says that more follows */
const hid=$("arrHid"),edges=()=>{const max=hid.scrollWidth-hid.clientWidth;hid.classList.toggle("l",max>3&&hid.scrollLeft>3);hid.classList.toggle("r",max>3&&hid.scrollLeft<max-3)};
hid.addEventListener("wheel",e=>{if(e.ctrlKey||Math.abs(e.deltaX)>=Math.abs(e.deltaY)||hid.scrollWidth<=hid.clientWidth)return;e.preventDefault();hid.scrollLeft+=e.deltaY*(e.deltaMode?32:1)},{passive:false});
hid.addEventListener("scroll",edges,{passive:true});addEventListener("resize",edges);
const say=t=>{const s=$("arrSay");s.textContent=s.textContent===t?t+" ":t};
const sayPlace=key=>{const f=findKey(key),n=nameOf(...key.split(":"));if(!f){say(n+", in More");return}const l=items(f.z);say(`${n}, place ${l.indexOf(f.el)+1} of ${l.length}`)};
function drawBar(){const h=screens(true).filter(s=>s.hidden).map(s=>["screen:"+s.id,s.name,s.ico]);
  if(ui.view==="dash")h.push(...dashKpis(true).filter(k=>k.hidden).map(k=>["box:"+k.id,k.l]),...dashCards(true).filter(c=>c.hidden&&!ZONES.cards.box.querySelector(`[data-card-id="${c.id}"]`).classList.contains("none")).map(c=>["card:"+c.id,c.l]));
  hid.hidden=!h.length;redraw(hid,h.length?`<span class="sub">Hidden</span>`+h.map(([k,l,i])=>`<button type="button" class="arr-chip" data-act="arr-back" data-arg="${esc(k)}" aria-label="Show ${esc(l)}">${i?ico(i):""}<span>${esc(l)}</span>${ico("i-plus","arr-plus")}</button>`).join(""):"");
  $("arrFor").hidden=!clientId;edges();const b=$("arrReset");b.disabled=isStandard();if(b.disabled&&b.dataset.sure){delete b.dataset.sure;b.firstElementChild.textContent="Reset"}}
/* the minus, the wiggle and the focus. Runs again after every redraw of the menu */
function dress(){if(!on)return;Object.values(ZONES).forEach(z=>all(z).forEach(e=>{const id=idOf(z,e);e.classList.add("arr-it");
    if(!lockedId(z.kind,id)&&!e.querySelector(":scope>.arr-x"))e.insertAdjacentHTML("beforeend",`<span class="arr-x" aria-hidden="true">${ico("i-minus")}</span>`);
    e.setAttribute("aria-describedby","arrHow");if(z.kind==="view")e.tabIndex=0;/* else Tab reaches only the open view */
    /* a card is held as one thing: what is inside rests until Done */
    if(z.kind==="card"){e.tabIndex=0;[...e.children].forEach(c=>{if(!c.classList.contains("arr-x"))c.inert=true})}}));
  /* the bar always shows its four places */
  const b=ZONES.bar.box,n=MAXTABS-all(ZONES.bar).length,m=$("bMore");b.querySelectorAll(".arr-place").forEach(e=>e.remove());for(let i=0;i<n;i++)m.insertAdjacentHTML("beforebegin",`<span class="arr-place" aria-hidden="true"></span>`);
  drawBar()}
function undress(){document.querySelectorAll(".arr-x,.arr-place").forEach(e=>e.remove());document.querySelectorAll(".arr-it").forEach(e=>{e.classList.remove("arr-it");e.removeAttribute("aria-describedby");if(e.dataset.tab)e.tabIndex=e.dataset.tab===tabOf("board")?0:-1;if(e.dataset.cardId){e.removeAttribute("tabindex");[...e.children].forEach(c=>{c.inert=false})}})}
function start(el){if(on||!canEdit)return on;const h=top0.offsetHeight;
  steady(el&&find(el)&&find(el).z.page?el:null,()=>{on=true;where=ui.view;root.classList.add("arr");if(h)bar.style.minHeight=h+"px";bar.hidden=false;dress()});
  try{getSelection().removeAllRanges()}catch(e){}say("Rearrange. Arrow keys move, Delete hides, Escape ends.");return true}
function stop(focus){if(!on)return;if(drag)drop(false);cancelHold();if(down)deaf=true;const a=document.activeElement,line=bar.getBoundingClientRect().bottom;
  steady(ui.view===where?[...items(ZONES.kpis),...items(ZONES.cards)].find(e=>e.getBoundingClientRect().bottom>line+20):null,()=>{on=false;undress();root.classList.remove("arr");bar.hidden=true});
  $("arrSay").textContent="";if(focus&&(bar.contains(a)||a===document.body)){const h=document.querySelector(".view:not([hidden]) .head h1");if(h){h.tabIndex=-1;h.focus({preventScroll:true})}}}
onAct("arr-start",()=>{show("dash");if(start())bar.focus({preventScroll:true})});
onAct("arr-done",()=>stop(true));

/* ---------- hide, bring back, reset ---------- */
function hide(z,el){const key=keyOf(z,el),id=idOf(z,el),l=nameOf(z.kind,id);if(lockedId(z.kind,id)){say(l+" can't be hidden");return}
  const had=el===document.activeElement,i=items(z).indexOf(el);change(()=>setHidden(key,true));toast(l+" is hidden",()=>change(()=>setHidden(key,false)));
  if(had){const n=items(z)[i]||items(z)[i-1];(n||bar).focus({preventScroll:true})}}
onAct("arr-back",b=>{const key=b.dataset.arg,kb=b.matches(":focus-visible");change(()=>setHidden(key,false));const f=findKey(key);sayPlace(key);
  if(f){if(f.z.page||kb)f.el.scrollIntoView({block:"nearest",behavior:calm()?"auto":"smooth"});if(kb)f.el.focus({preventScroll:true})}
  /* on a phone it can be in More, which is closed: the button nods */
  else if(!calm()&&$("bMore"))$("bMore").animate([{scale:1},{scale:1.18},{scale:1}],{duration:360,easing:"ease-out"})});
onAct("arr-reset",b=>{if(!tap2(b,"Tap again"))return;b.firstElementChild.textContent="Reset";const p=standard(),old=before(p,cfgClone(lay()));change(()=>save(p));toast("Back to the standard order",()=>change(()=>save(old)))});

/* ---------- one drag ---------- */
/* where the held thing would stand at each place of its zone. Measured once, so what is under the finger always gives the same answer */
function measure(z,el){const ids=idsOf(z),me=idOf(z,el),rest=ids.filter(x=>x!==me),out=[];
  ids.forEach((_,i)=>{const o=[...rest.slice(0,i),me,...rest.slice(i)];/* Customize stays the last one in More */if(z.name==="more"&&o.includes("set")&&o[o.length-1]!=="set"&&!cfgSame(o,ids))return;
    put(z,o,el);const r=el.getBoundingClientRect(),b=z.box.getBoundingClientRect();out.push({ids:o,x:r.left-b.left+z.box.scrollLeft,y:r.top-b.top,w:r.width,h:r.height})});
  put(z,ids,el);return out}
function lift(z,el,p){const r=el.getBoundingClientRect(),phone=z.name==="bar"||z.name==="more";
  const d=drag={z,el,x:p.x,y:p.y,x0:p.x,y0:p.y,touch:p.touch,minus:p.minus,id:idOf(z,el),ids:idsOf(z),rx:p.rx,ry:p.ry,moved:false,to:"",act:null,phone};
  if(d.rx===undefined){d.rx=Math.min(1,Math.max(0,(p.x-r.left)/r.width));d.ry=Math.min(1,Math.max(0,(p.y-r.top)/r.height))}
  root.classList.add("arr-on");el.style.animation="none";el.getAnimations().forEach(a=>a.cancel());
  /* the cards get lower when it starts: bring the held one back under the finger, with some room above when the page can't scroll that far */
  if(z.page){const off=()=>{const b=el.getBoundingClientRect();return b.top+d.ry*b.height-p.y};if(Math.abs(off())>2)scrollBy({top:off(),behavior:"instant"});if(off()<-2){d.pad=el.closest(".view");d.pad.style.paddingTop=-off()/zoomOf()+"px"}}
  d.slots=measure(z,el);d.now=d.slots.findIndex(s=>cfgSame(s.ids,d.ids));
  if(phone){const S=screens().find(s=>s.id===d.id),g=d.ghost=document.createElement("div");g.className="arr-ghost";g.setAttribute("aria-hidden","true");g.innerHTML=`<span class="tile" style="--tile:var(${S.tile})">${ico(S.ico)}</span><b>${esc(S.name)}</b>`;document.body.append(g);el.classList.add("arr-gone");
    /* the rows of More as they are now: where a thing from the bar would go in. Room for one more row is there from the start, so the sheet keeps its height */
    if(sheetOpen()){if(z.name==="bar"){d.gap=document.createElement("div");rest(d.gap)}const t=$("moreList").getBoundingClientRect().top;d.rows=items(ZONES.more).filter(e=>idOf(ZONES.more,e)!=="set").map(e=>{const b=e.getBoundingClientRect();return b.top+b.height/2-t})}}
  else el.classList.add("arr-drag");
  d.raf=requestAnimationFrame(frame)}
function frame(){const d=drag;if(!d)return;if(d.moved){roll(d);aim(d)}carry(d);d.raf=requestAnimationFrame(frame)}
const inside=(r,x,y,m)=>x>=r.left-m&&x<=r.right+m&&y>=r.top-m&&y<=r.bottom+m;
/* the edge of what scrolls: the page for boxes and cards, else the menu, the sheet or the row of views */
function roll(d){const z=d.phone&&sheetOpen()?ZONES.more:d.z,s=z.scroll&&z.scroll(),v=(a,b,p)=>p<a+48?-Math.min(14,(a+48-p)/3):p>b-48?Math.min(14,(p-b+48)/3):0;
  if(z.page){const n=ZONES.bar.box,b=seen(n)?n.getBoundingClientRect().top:innerHeight,y=v(bar.getBoundingClientRect().bottom,b,d.y);if(y)scrollBy({top:y,behavior:"instant"})}
  else if(s&&z.name!=="bar"){const r=s.getBoundingClientRect();if(z.axis==="x"){if(s.scrollWidth>s.clientWidth)s.scrollLeft+=v(r.left,r.right,d.x)}else if(s.scrollHeight>s.clientHeight+1&&inside(r,d.x,d.y,0))s.scrollTop+=v(r.top,r.bottom,d.y)}}
/* where it would go now. d.act = the change to save, null = nothing */
function aim(d){const barR=ZONES.bar.box.getBoundingClientRect();
  if(d.phone){const overBar=inside(barR,d.x,d.y,14),m=$("bMore").getBoundingClientRect(),overMore=overBar&&d.x>=m.left-4;
    if(d.z.name==="bar"){
      if(overMore)return preview(d,"tomore",()=>{$("bMore").classList.add("arr-over");d.act=()=>leaveBar(d.id)});
      if(!overBar&&sheetOpen()&&inside($("moreSheet").getBoundingClientRect(),d.x,d.y,0)){const y=d.y-$("moreList").getBoundingClientRect().top,i=d.rows.filter(c=>c<y).length;
        return preview(d,"row"+i,()=>{const at=items(ZONES.more).filter(e=>idOf(ZONES.more,e)!=="set")[i];if(at)at.before(d.gap);d.gap.className="arr-gap to";d.act=()=>leaveBar(d.id,i)})}
      if(!overBar)return preview(d,"back",()=>{})}
    else{if(overBar){if(overMore)return preview(d,"back",()=>{});
        const n=tabIds().length,w=(m.right-barR.left)/(MAXTABS+1),i=Math.min(n,MAXTABS-1,Math.max(0,Math.floor((d.x-barR.left)/w)));
        return preview(d,"bar"+i,()=>{const b=items(ZONES.bar)[i];if(n<MAXTABS){const e=ZONES.bar.box.querySelector(".arr-place");if(b)b.before(e);e.classList.add("arr-over")}else b.classList.add("arr-swap");d.act=()=>save(toBar(d.id,i))})}
      if(!inside($("moreSheet").getBoundingClientRect(),d.x,d.y,0))return preview(d,"back",()=>{})}}
  /* the place where the held point would be nearest to the finger */
  const b=d.z.box.getBoundingClientRect(),sx=d.z.box.scrollLeft,far=s=>Math.hypot(d.z.axis==="y"||d.z.name==="more"?0:b.left-sx+s.x+d.rx*s.w-d.x,d.z.axis==="x"?0:b.top+s.y+d.ry*s.h-d.y);
  let best=d.now;d.slots.forEach((s,i)=>{if(far(s)<far(d.slots[best])-.5)best=i});d.now=best;const ids=d.slots[best].ids;
  preview(d,"at"+best,()=>{put(d.z,ids,d.el);if(!cfgSame(ids,d.ids))d.act=()=>save(patchOf[d.z.name](ids))},true)}
/* show it: take the last preview away, make the new one, and let the others glide */
function preview(d,to,fn,own){if(d.to===to)return;const from=spots();d.to=to;d.act=null;clear();if(!own)put(d.z,d.ids,d.el);fn();glide(from,d.el)}
const rest=g=>{const l=items(ZONES.more),s=l.find(e=>idOf(ZONES.more,e)==="set");g.className="arr-gap";if(s)s.before(g);else l[l.length-1].after(g)};
function clear(){document.querySelectorAll(".arr-gap").forEach(e=>drag&&drag.gap===e?rest(e):e.remove());document.querySelectorAll(".arr-over,.arr-swap").forEach(e=>e.classList.remove("arr-over","arr-swap"));const m=$("bMore");if(m)ZONES.bar.box.querySelectorAll(".arr-place").forEach(e=>m.before(e))}
/* keep it under the finger */
function carry(d){const k=zoomOf();if(d.ghost){d.ghost.style.translate=`${d.x/k}px ${d.y/k}px`;return}
  const r=d.el.getBoundingClientRect(),w=d.el.offsetWidth*k,h=d.el.offsetHeight*k,t=d.t||[0,0],b=d.z.box.getBoundingClientRect(),keep=(v,a,z)=>Math.max(a,Math.min(z,v));
  let x=d.x-d.rx*w-(r.left+r.width/2-t[0]*k-w/2),y=d.y-d.ry*h-(r.top+r.height/2-t[1]*k-h/2);
  if(d.z.axis==="y"){x=0;y=keep(d.y-d.ry*h,b.top-6,b.bottom-h+6)-(d.y-d.ry*h)+y}if(d.z.axis==="x"){y=0;x=keep(d.x-d.rx*w,b.left-6,b.right-w+6)-(d.x-d.rx*w)+x}
  d.t=[x/k,y/k];d.el.style.translate=`${d.t[0]}px ${d.t[1]}px`}
/* the last one stays: a bar with nothing in it is no bar */
function leaveBar(id,at){if(tabIds().length<2){toast("One screen has to stay in the bar");return}save(toMore(id,at))}
function drop(ok){const d=drag;if(!d)return;cancelAnimationFrame(d.raf);const act=ok&&d.moved?d.act:null,from=spots();drag=null;clear();if(!act)put(d.z,d.ids,d.el);
  if(d.ghost)d.ghost.remove();d.el.classList.remove("arr-drag","arr-gone");d.el.style.translate=d.el.style.animation="";root.classList.remove("arr-on");if(d.pad)d.pad.style.paddingTop="";
  if(act){act();dress();sayPlace(d.z.kind+":"+d.id)}glide(from)}

/* ---------- the finger and the mouse ---------- */
function cancelHold(){if(hold){clearTimeout(hold.t);hold=null}}
document.addEventListener("pointerdown",e=>{down=true;deaf=false;clearTimeout(mute);byTouch=e.pointerType!=="mouse";cancelHold();if(drag){drop(false);return}if(e.button||!e.isPrimary||!canEdit||e.ctrlKey||e.target.closest("input,textarea,select"))return;
  const f=find(e.target);if(!f)return;const p={x:e.clientX,y:e.clientY,touch:byTouch,minus:!!e.target.closest(".arr-x")},r=f.el.getBoundingClientRect();p.rx=(p.x-r.left)/r.width;p.ry=(p.y-r.top)/r.height;
  hold={f,p,id:e.pointerId,t:0};if(on&&f.z.name!=="bar"&&!byTouch)return;/* a mouse drags at once */
  hold.t=setTimeout(()=>{const h=hold;if(!h||!h.f.el.isConnected)return;hold=null;if(!on&&!start(h.f.el))return;lift(h.f.z,h.f.el,h.p)},on?GRAB:HOLD)},true);
document.addEventListener("pointermove",e=>{if(hold&&e.pointerId===hold.id){const far=Math.hypot(e.clientX-hold.p.x,e.clientY-hold.p.y);
    if(on&&(!byTouch||hold.f.z.name==="bar")){if(far>4){const h=hold;cancelHold();lift(h.f.z,h.f.el,h.p)}}else if(far>8)cancelHold()}
  if(drag){drag.x=e.clientX;drag.y=e.clientY;if(Math.hypot(drag.x-drag.x0,drag.y-drag.y0)>4)drag.moved=true}},true);
/* the click that follows letting go belongs to the drag or the minus: by then something else can stand under the finger, like the close button of More */
const hush=()=>{deaf=true;clearTimeout(mute);mute=setTimeout(()=>{deaf=false},400)};
const up=()=>{down=false;const h=hold,d=drag;cancelHold();if(deaf||d||h&&on&&h.p.minus)hush();if(d){if(d.moved){frameNow(d);drop(true)}else{drop(false);if(d.minus&&on)hide(d.z,d.el)}}else if(h&&on&&h.p.minus)hide(h.f.z,h.f.el)};
const frameNow=d=>{aim(d);carry(d)};
document.addEventListener("pointerup",up,true);document.addEventListener("pointercancel",()=>{down=false;cancelHold();drop(false)},true);
addEventListener("blur",()=>{cancelHold();drop(false)});
addEventListener("scroll",()=>{if(hold&&!on)cancelHold()},{passive:true,capture:true});
Object.values(ZONES).forEach(z=>z.box.addEventListener("touchmove",e=>{if(drag&&e.cancelable)e.preventDefault()},{passive:false}));
addEventListener("contextmenu",e=>{if(byTouch&&(drag||on&&find(e.target)))e.preventDefault()},true);
/* while it runs a tap on a thing does nothing else. Any other button ends it and does what it always does */
addEventListener("click",e=>{const block=()=>{e.preventDefault();e.stopImmediatePropagation()};if(deaf){deaf=false;block();return}if(!on||!e.target.closest)return;const t=e.target;
  if(t.closest("#arrBar,#toasts,#bMore,#moreClose,#moreScrim"))return;if(find(t)){block();return}if(t.closest("button,a,input,select,textarea,summary,label,[role=button]"))stop()},true);

/* ---------- the keyboard ---------- */
addEventListener("keydown",e=>{if(!on)return;if(e.key==="Escape"){e.preventDefault();e.stopImmediatePropagation();if(drag)drop(false);else stop(true);return}
  /* the search and the Assistant: end it first, the key then does what it always does */
  if((e.ctrlKey||e.metaKey)&&!e.shiftKey&&!e.altKey&&/^[kj]$/i.test(e.key)){stop();return}
  const f=find(e.target);if(!f||e.target!==f.el||e.ctrlKey||e.metaKey||e.altKey)return;const dir={ArrowUp:-1,ArrowLeft:-1,ArrowDown:1,ArrowRight:1}[e.key];
  if(dir)step(f.z,f.el,dir);else if(e.key==="Delete"||e.key==="Backspace")hide(f.z,f.el);else if(e.key!=="Enter"&&e.key!==" "&&!(f.z.kind==="view"&&/^(Home|End)$/.test(e.key)))return;e.preventDefault();e.stopImmediatePropagation()},true);
function step(z,el,dir){const ids=idsOf(z),id=idOf(z,el),key=keyOf(z,el),i=ids.indexOf(id),j=i+dir,end=z.name==="more"&&ids.includes("set")?ids.length-1:ids.length;let act=null;
  /* past the end of the bar is More, and before the first row of More is the bar */
  if(z.name==="bar"&&j>=ids.length)act=()=>leaveBar(id);else if(z.name==="more"&&j<0)act=()=>save(toBar(id,MAXTABS-1));
  else if(id!=="set"||z.name==="bar"){if(j>=0&&j<end){const l=ids.slice();l.splice(i,1);l.splice(j,0,id);act=()=>{if(z.page)put(z,l,el);save(patchOf[z.name](l))}}}
  if(act)change(act);const n=findKey(key);const to=n?n.el:$("bMore");if(to){to.focus({preventScroll:true});to.scrollIntoView({block:"nearest",inline:"nearest"})}sayPlace(key)}

/* ---------- what else can happen meanwhile ---------- */
/* new settings from another device, or the menu was drawn again: the drag is over, the rest goes on */
document.addEventListener("aj:nav",()=>{if(!on)return;if(drag&&!drag.el.isConnected){const d=drag;cancelAnimationFrame(d.raf);drag=null;clear();if(d.ghost)d.ghost.remove();root.classList.remove("arr-on")}dress()});
document.addEventListener("aj:view",e=>{if(on&&e.detail.id!==where)stop()});
onClient(()=>stop());
/* a save was refused and the page is view only now (setReadOnly) */
document.addEventListener("aj:rows",()=>{if(on&&!canEdit)stop()});
/* the row of views in Applications follows the settings */
function views(){const b=ZONES.views.box,l=appViews().map(v=>b.querySelector(`[data-tab="${v.id}"]`));if(l.some((e,i)=>b.children[i]!==e))l.forEach(e=>b.append(e))}
onCfg(["layout"],()=>{views();dress()});views();
})();

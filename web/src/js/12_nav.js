/* ---------- navigation ----------
   The sidebar, the phone tab bar and the More sheet are drawn from screens() (00_config.js), so names, order and hidden screens
   from Customize show everywhere at once. Open a screen with show("res") or any [data-v="res"]; a tab inside it with show("res","ins")
   or data-v="res" data-tab-to="ins". A screen draws itself with onView("res",fn): fn runs when the screen opens. */
const VIEW_FN={};
const onView=(id,fn)=>{(VIEW_FN[id]=VIEW_FN[id]||[]).push(fn)};
const viewOn=id=>ui.view===id;
/* draw a screen again if it is the open one (use after live data changed) */
function redrawView(id){if(ui.view===id)(VIEW_FN[id]||[]).forEach(f=>{try{f()}catch(e){console.error(e)}})}

function show(v,tab){if(SCREEN_ALIAS[v]){tab=tab||SCREEN_ALIAS[v][1];v=SCREEN_ALIAS[v][0]}if(!document.getElementById("v-"+v)){v="dash";tab=null}
  const same=ui.view===v;ui.view=v;saveUI();document.querySelectorAll(".view").forEach(s=>s.hidden=s.id!=="v-"+v);
  if(tab)setTab(v,tab,true);syncNav();redrawView(v);document.dispatchEvent(new CustomEvent("aj:view",{detail:{id:v}}));setTimeout(drawTopo,30);if(!same||!tab)scrollTo({top:0})}
document.addEventListener("click",e=>{const n=e.target.closest("[data-v],[data-go]");if(!n||n.disabled)return;show(n.dataset.v||n.dataset.go,n.dataset.tabTo)});

/* ---------- tabs inside a screen ----------
   <div class="seg ios tabs" data-tabs="sched"><button data-tab="plan">Plan</button><button data-tab="runs">Runs</button></div>
   <div data-panel="sched:plan">...</div><div data-panel="sched:runs">...</div>   The open tab is remembered. onTab("sched",fn) runs fn(tab). */
const TAB_FN={};
const onTab=(s,fn)=>{(TAB_FN[s]=TAB_FN[s]||[]).push(fn)};
const tabsOf=s=>[...document.querySelectorAll(`[data-tabs="${s}"] [data-tab]`)].map(b=>b.dataset.tab);
const tabOf=s=>{const l=tabsOf(s),t=(ui.tabs||{})[s];return l.includes(t)?t:l[0]||""};
function setTab(s,t,quiet){const l=tabsOf(s);if(!l.length)return;if(!l.includes(t))t=l[0];ui.tabs={...(ui.tabs||{}),[s]:t};saveUI();
  document.querySelectorAll(`[data-tabs="${s}"] [data-tab]`).forEach(b=>{const on=b.dataset.tab===t;b.setAttribute("aria-selected",String(on));b.setAttribute("aria-pressed",String(on));b.tabIndex=on?0:-1});
  document.querySelectorAll(`[data-panel^="${s}:"]`).forEach(p=>{p.hidden=p.dataset.panel!==s+":"+t});
  (TAB_FN[s]||[]).forEach(f=>{try{f(t)}catch(e){console.error(e)}});if(!quiet&&viewOn(s))redrawView(s)}
document.addEventListener("click",e=>{const b=e.target.closest("[data-tabs] [data-tab]");if(b)setTab(b.closest("[data-tabs]").dataset.tabs,b.dataset.tab)});
document.addEventListener("keydown",e=>{const b=e.target.closest&&e.target.closest("[data-tabs] [data-tab]");if(!b||!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;const s=b.closest("[data-tabs]").dataset.tabs,l=tabsOf(s),i=l.indexOf(b.dataset.tab);
  const n=e.key==="Home"?0:e.key==="End"?l.length-1:(i+(e.key==="ArrowRight"?1:-1)+l.length)%l.length;e.preventDefault();setTab(s,l[n]);const x=document.querySelector(`[data-tabs="${s}"] [data-tab="${CSS.escape(l[n])}"]`);x&&x.focus()});
const initTabs=()=>new Set([...document.querySelectorAll("[data-tabs]")].map(b=>b.dataset.tabs)).forEach(s=>setTab(s,tabOf(s),true));

/* ---------- the menu ---------- */
/* the red number on a menu item: setBadge("sched",2). 0 hides it */
const BADGE={};
function setBadge(id,n){BADGE[id]=+n||0;syncBadges()}
function syncBadges(){const tabs=navTabs().map(s=>s.id);document.querySelectorAll("[data-badge]").forEach(b=>{const id=b.dataset.badge;const n=id==="_more"?Object.keys(BADGE).filter(k=>!tabs.includes(k)).reduce((a,k)=>a+BADGE[k],0):BADGE[id]||0;b.hidden=!n;b.textContent=n>99?"99+":n||"";if(n)b.setAttribute("aria-label",n+" waiting")})}
/* the (up to 4) screens in the phone tab bar */
function navTabs(){const all=screens(),want=(cfg("layout").tabs||[]).map(id=>all.find(s=>s.id===id)).filter(Boolean);const l=[...new Set(want)].slice(0,4);if(!l.length)l.push(all.find(s=>s.id==="dash"));return l}
const navLinks=()=>(cfg("layout").links||[]).filter(l=>l&&String(l.name||"").trim()&&safeUrl(l.url));
function renderNav(){const all=screens(),tabs=navTabs(),inBar=tabs.map(s=>s.id),set=all.find(s=>s.id==="set"),main=all.filter(s=>s.id!=="set");
  const bd=id=>`<span class="badge num" data-badge="${id}" hidden></span>`;
  /* a long name of one's own is cut with dots: the whole name shows under the mouse */
  const tip=n=>String(n).length>20?` title="${esc(n)}"`:"";
  const item=s=>`<button type="button" data-v="${s.id}"${tip(s.name)}>${ico(s.ico)}<span class="nl">${esc(s.name)}</span>${bd(s.id)}</button>`;
  $("nav").innerHTML=main.map(item).join("");
  $("nav2").innerHTML=item(set)+`<button type="button" data-open-export>${ico("i-dl")}<span class="nl">Export</span></button>`+navLinks().map(l=>`<a href="${esc(safeUrl(l.url))}" target="_blank" rel="noopener"${tip(l.name)}>${ico("i-ext")}<span class="nl">${esc(l.name)}</span></a>`).join("");
  $("bnav").innerHTML=tabs.map(s=>`<button type="button" data-v="${s.id}">${ico(s.tico||s.ico)}<span>${esc(s.named?s.name:s.tab||s.name)}</span><b class="tb" data-badge="${s.id}" hidden></b></button>`).join("")
    +`<button type="button" id="bMore" aria-haspopup="dialog" aria-controls="moreSheet" aria-expanded="false">${ico("i-more")}<span>More</span><b class="tb" data-badge="_more" hidden></b></button>`;
  const row=(at,s,tag)=>`<${tag||"button"} ${at}><span class="tile" style="--tile:var(${s.tile})">${ico(s.ico)}</span><span class="lbl2">${esc(s.name)}</span>${s.id?bd(s.id):""}${ico("i-chev","chev")}</${tag||"button"}>`;
  /* the phone has no name in the top bar: with clients, the first row says who he works for and opens the switcher */
  $("moreList").innerHTML=(clients.length?row('type="button" data-act="who"',{tile:"--purple",ico:"i-user",name:"Working for "+(clientId?clientNow().name||clientId:"you")}):"")+all.filter(s=>!inBar.includes(s.id)).map(s=>row(`type="button" data-v="${s.id}"`,s)).join("")+row('type="button" data-open-export',{tile:"--indigo",ico:"i-dl",name:"Export"})
    +navLinks().map(l=>row(`href="${esc(safeUrl(l.url))}" target="_blank" rel="noopener"`,{tile:"--gray",ico:"i-ext",name:l.name},"a")).join("");
  /* a renamed screen also gets its new name as the page title */
  all.concat(screens(true).filter(s=>s.hidden)).forEach(s=>{const h=document.querySelector(`#v-${s.id} .head h1`);if(!h)return;if(h.dataset.d==null)h.dataset.d=h.textContent;h.textContent=s.named?s.name:h.dataset.d});
  syncNav();syncBadges();document.dispatchEvent(new CustomEvent("aj:nav"))}
function syncNav(){document.querySelectorAll("[data-v]").forEach(b=>{const id=(SCREEN_ALIAS[b.dataset.v]||[b.dataset.v])[0];b.setAttribute("aria-current",id===ui.view?"page":"false")});const m=$("bMore");if(m)m.setAttribute("aria-current",navTabs().some(s=>s.id===ui.view)?"false":"page")}
onCfg(["layout"],renderNav);
let navWho="";const navClients=()=>{const k=clientId+"|"+!!clients.length+"|"+(clientId?clientNow().name:"");if(k!==navWho){navWho=k;renderNav()}};document.addEventListener("aj:clients",navClients);onClient(navClients);

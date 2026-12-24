/* ---------- Applications: the filter, the board and the list ----------
   The screen "board" has five tabs (MODES). This file draws the title line, the filter, Board and List; Companies, Tasks and Timeline
   are in 76_crm.js. renderBoard() draws only the open tab, and nothing when another screen is open, so it is cheap to call.
   Open it from anywhere:  goApps({status:"interview"},"list")   goApps({flag:"due"})   goApps({company:"Acme"})   goApps({},"tasks")
   The filter is ui.f (blank one: FBLANK): q = words, status = a stage key, "_sent", "_open", or "interview*" for a stage together with the
   extra stages on top of it, company, loc, cc = a country ("DE", an area, "-" = not stated), way = onsite | hybrid | remote, src, type, fit = at least, from, to, flag = due | awaiting | week, sort = "date_desc", "fit", ...
   matchF(r,f) tells whether one application passes. Always change the filter with AP.set({...}).
   Stages come from COLS (Customize > Stages): c.off = not on the board, c.base = an extra stage on top of a core status.
   AP = the small parts this file shares with 76_crm.js. */
const MODES=["board","list","companies","tasks","timeline"];
let savedF=[],crmDoc=null;const savedLocal=()=>{const l=store.get(clientKey("aj-saved-filters"),[]);savedF=Array.isArray(l)?l:[]};savedLocal();onClient(savedLocal);
/* "Dublin 2, County Dublin, Ireland" becomes Dublin 2; uniqCI = sorted, without doubles, whatever the capitals */
const locCity=s=>String(s||"").split(",")[0].replace(/\s+/g," ").trim();
const WAY_L={onsite:"On-site",hybrid:"Hybrid",remote:"Remote"};
/* the country of an application as a filter value, and its name */
const landKey=r=>World.landOf(r).code||"-";
const landL=k=>k==="-"?"Not stated":World.labelOf(World.AREAS[k]?{area:k}:{cc:k});
/* the place on a card: the town, the country when it is not the home country, and Remote or Hybrid */
function placeLine(r){const p=World.placeOf(r.location)[0],first=locCity(r.location),w=World.wayOf(r),known=p&&(p.cc||p.area),land=known&&p.cc!==World.homeCc(World.home())?World.landOf(r).name:"";
  const town=!known?first.replace(/\b(?:fully|100%|remote|hybrid|on-?site|in office)\b/gi,"").replace(/^[\s(),;:/-]+|[\s(,;:/-]+$/g,""):p.city?(first.toLowerCase().startsWith(p.city.toLowerCase())?first:p.city):p.st?World.labelOf(p).split(",")[0]:"";
  return[[town,land].filter(Boolean).join(", ")||(known&&!w?World.landOf(r).name:""),w==="remote"||w==="hybrid"?WAY_L[w]:""].filter(Boolean).join(" · ")}
const uniqCI=a=>{const m=new Map();a.filter(Boolean).forEach(x=>{const k=x.toLowerCase();if(!m.has(k))m.set(k,x)});return[...m.values()].sort((x,y)=>x.localeCompare(y,"en",{sensitivity:"base"}))};

function matchF(r,f){
  if(f.q){const hay=[r.company,r.role,r.notes,r.location,r.source,r.contact_name,r.contact_email,r.email_summary,...Object.values(Object(r.custom))].join(" ").toLowerCase();
    if(!f.q.toLowerCase().split(/\s+/).filter(Boolean).every(w=>hay.includes(w)))return false}
  if(f.status&&!AP.inStage(r,f.status))return false;
  if(f.company&&AP.company(r).toLowerCase()!==f.company.trim().toLowerCase())return false;
  if(f.loc&&locCity(r.location).toLowerCase()!==locCity(f.loc).toLowerCase())return false;
  if(f.cc&&landKey(r)!==f.cc)return false;
  if(f.way&&World.wayOf(r)!==f.way)return false;
  if(f.src&&srcGroup(r.source)!==f.src)return false;
  if(f.type&&roleType(r.role)!==f.type)return false;
  if(f.fit&&!(+r.fit>=+f.fit))return false;
  if(f.from||f.to){const d=appDay(r);if(!d||(f.from&&d<f.from)||(f.to&&d>f.to))return false}
  if(f.flag==="due"){const d=taskDue(r);if(!d||d>AJD.today())return false}
  if(f.flag==="awaiting"&&!(r.status==="applied"&&r.email_tone!=="positive"&&r.email_tone!=="negative"))return false;
  if(f.flag==="week"){const t=AJD.today();if(!(SENT.has(r.status)&&r.date&&r.date>=AJD.addD(t,-AJD.wdIdx(t))))return false}
  return true}

/* a sort is a field, or a field with _asc or _desc. Dates, fit and emails start with the newest or highest, the rest from the start. No value = last */
const SORT_BY={date:r=>r.date||"",activity:r=>lastAct(r),fit:r=>r.fit==null||r.fit===""?"":+r.fit,company:r=>String(r.company||"").trim(),stage:r=>COLS.indexOf(colOf(r)),source:r=>r.source?srcGroup(r.source):"",follow:r=>taskDue(r)||"",email:r=>String(r.email_date||"")};
const sortUp=k=>!["date","activity","fit","email"].includes(k);
const sortParts=how=>{const[k,dir]=String(how||"").split("_");return SORT_BY[k]?{k,up:dir?dir==="asc":sortUp(k)}:{k:"date",up:false}};
const sortName=(k,up)=>k==="date"?(up?"date_asc":"date_desc"):up===sortUp(k)?k:k+(up?"_asc":"_desc");
function sortRows(list,how){const{k,up}=sortParts(how),v=new Map(list.map(r=>[r,SORT_BY[k](r)]));
  return list.slice().sort((a,b)=>{const x=v.get(a),y=v.get(b);if(x===""||y==="")return(x==="")-(y==="");const c=typeof x==="number"?x-y:x.localeCompare(y,"en",{sensitivity:"base"});return(up?c:-c)||String(b.created||"").localeCompare(String(a.created||""))})}

const AP=(()=>{
const phone=matchMedia("(max-width:860px)");
const company=r=>String(r.company||"").trim()||"No company";
const nApps=n=>`${n} application${n===1?"":"s"}`;

/* ---------- stages in a filter ---------- */
/* can this column hold anything that passes the stage filter? */
const colIn=(c,s)=>!s||(s==="_sent"?c.has.some(k=>SENT.has(k)):s==="_open"?c.has.some(k=>!CLOSED.has(k)):s.endsWith("*")?c.k===s.slice(0,-1)||c.base===s.slice(0,-1):c.k===s||(c.k==="closed"&&["dropped","skipped"].includes(s)));
const inStage=(r,s)=>s==="_sent"?SENT.has(r.status):s==="_open"?!CLOSED.has(r.status):["dropped","skipped"].includes(s)?r.status===s:colIn(colOf(r),s);
/* one stage is picked, not a group such as Sent */
const oneStage=()=>!!ui.f.status&&!ui.f.status.startsWith("_");

/* ---------- drawing ---------- */
/* put html in a box only when it changed, and keep the keyboard focus on the same control */
function draw(box,html){if((box.apHtml||"")===html)return;const a=document.activeElement;let s="";
  if(a&&a!==box&&box.contains(a))s=a.tagName+[...a.attributes].filter(x=>x.name.startsWith("data-")).map(x=>`[${x.name}="${CSS.escape(x.value)}"]`).join("");
  box.innerHTML=html;box.apHtml=html;if(!s)return;const n=box.querySelector(s)||(a.dataset.act==="more"&&box.querySelector(`[data-act="less"][data-arg="${CSS.escape(a.dataset.arg)}"]`));if(n)n.focus({preventScroll:true})}
/* the first n rows and a Show more button. A new filter starts at the first n again */
const lists=new Set();
const take=(id,list,n)=>{lists.add(id);return more.take(id,list,n,renderBoard)};
/* rows that go on to the side fade at the edge where more is waiting */
let edgeQ=0;
const edges=()=>{if(!edgeQ)edgeQ=requestAnimationFrame(()=>{edgeQ=0;document.querySelectorAll("#v-board .ap-side").forEach(e=>{const max=e.scrollWidth-e.clientWidth;e.classList.toggle("l",max>3&&e.scrollLeft>3);e.classList.toggle("r",max>3&&e.scrollLeft<max-3)})})};
document.addEventListener("scroll",e=>{if(e.target.classList&&e.target.classList.contains("ap-side"))edges()},{passive:true,capture:true});
addEventListener("resize",()=>{fitTable();edges()});
/* bring the pressed chip of a sideways row into view, without moving the page */
function reveal(box){const b=box.querySelector('[aria-pressed="true"]');if(!b)return;const p=box.getBoundingClientRect(),r=b.getBoundingClientRect();if(r.left<p.left+16||r.right>p.right-32)box.scrollBy({left:r.left-p.left-(p.width-r.width)/2,behavior:reduce?"auto":"smooth"})}

/* ---------- nothing to show ---------- */
const card0=(title,text,buttons)=>`<div class="card ap-empty">${title?`<h3>${esc(title)}</h3>`:""}${text?`<p>${esc(text)}</p>`:""}${buttons?`<div class="toolbar">${buttons}</div>`:""}</div>`;
const none=what=>card0("",`No ${what} match this filter.`,`<button class="btn ghost" type="button" data-act="ap-clear">Clear filter</button>`);
const rows0=rows;let slow=false;setTimeout(()=>{slow=true;renderBoard()},12000);
/* one card instead of the whole screen: still loading, no database, or no applications at all */
function blank(){if(rows.length)return"";
  if(window.ajDbState==="none")return card0("Your applications are not here","Open ApplyJet on claude.ai, signed in, to see your applications.");
  if(rows===rows0)return card0("",slow?"This takes longer than usual. Check your connection, then load the page again.":"Loading your applications…");
  const find=`<button class="btn ghost" type="button" data-v="find">${ico("i-search")}Find jobs</button>`;
  return canEdit?card0("No applications yet","Add one yourself, bring in a list you already have, or find a job first.",`<button class="btn" type="button" data-open-add>${ico("i-plus")}Add application</button><button class="btn ghost" type="button" data-act="open-import">${ico("i-ul")}Bring in a file</button>${find}`)
    :card0("No applications yet","They show here when the owner adds them.",find)}

/* ---------- dates in words ---------- */
/* "Today", "Tomorrow", "Fri 26 Dec", with the year when it is another year. low = inside a sentence: "today" */
const day=(v,low)=>{const t=AJD.today(),d=AJD.dubDay(v);if(!d)return"";const w=d===t?"Today":d===AJD.addD(t,1)?"Tomorrow":d===AJD.addD(t,-1)?"Yesterday":"";return w?(low?w.toLowerCase():w):date(d)};
/* always the date itself: "Wed 23 Dec" */
const date=d=>{const x=new Date(d+"T12:00:00Z");return isNaN(x)?d:x.toLocaleDateString("en-IE",{timeZone:"UTC",weekday:"short",day:"numeric",month:"short",...(d.slice(0,4)===AJD.today().slice(0,4)?{}:{year:"numeric"})}).replace(",","")};
const timed=v=>/T\d{2}:\d{2}/.test(String(v))&&!/T00:00:00$/.test(String(v))&&!isNaN(new Date(v));
const hour=v=>timed(v)?new Date(v).toLocaleTimeString("en-IE",{timeZone:AJD.TZ,hour:"2-digit",minute:"2-digit"}):"";
const when=(v,low)=>[day(v,low),hour(v)].filter(Boolean).join(", ");

/* ---------- one application: card, row and table line ---------- */
const openAttr=r=>`data-open="${esc(r.id)}" aria-label="Open ${esc(r.role||"application")} at ${esc(company(r))}"`;
const shown=()=>FIELDS().filter(f=>f.show);
/* the value of an extra field, safe to put in the page */
function fieldVal(r,f){const v=Object(r.custom)[f.k];if(v==null||v==="")return"";if(f.type==="yesno")return v===true||/^(yes|true|1)$/i.test(v)?"Yes":"No";if(f.type==="date")return fmt(v);
  if(f.type==="link"&&safeUrl(v))return`<a href="${esc(safeUrl(v))}" target="_blank" rel="noopener" aria-label="${esc(f.l)} of ${esc(company(r))}">Open</a>`;return esc(v)}
const fieldLines=r=>{const l=shown().map(f=>[f.l,fieldVal(r,f)]).filter(x=>x[1]);return l.length?`<div class="ap-xs">${l.map(([a,b])=>`<div><span>${esc(a)}</span> ${b}</div>`).join("")}</div>`:""};
/* only what needs attention: another stage name than the column, priority, a follow-up, the next interview, the last day for an offer */
function tags(r,key){const t=AJD.today(),due=taskDue(r),o=[],tag=(c,x)=>`<span class="ap-tag" data-c="${c}">${esc(x)}</span>`,pr={high:["red","High priority"],med:["orange","Medium priority"],low:["gray","Low priority"]}[r.priority];
  if(key&&stageKey(r)!==key)o.push(pillOf(r));if(pr)o.push(tag(...pr));
  if(due&&due<=t)o.push(tag("orange",due<t?"Follow-up overdue":"Follow up today"));
  if(r.iv_when&&!CLOSED.has(r.status)&&AJD.dubDay(r.iv_when)>=t)o.push(tag("indigo","Interview "+when(r.iv_when,true)));
  if(r.status==="offer"&&AJD.dubDay(r.offer_deadline)>=t)o.push(tag("green","Answer by "+day(r.offer_deadline,true)));
  return o.length?`<div class="ap-tags">${o.join("")}</div>`:""}
const mailLine=r=>(r.email_summary?`<div class="ap-mail" data-c="${r.email_tone==="positive"?"green":r.email_tone==="negative"?"red":"gray"}">${ico("i-mail")}<span>${esc(r.email_summary)}</span></div>`:"")+(r.warning?`<div class="ap-mail" data-c="orange">${ico("i-info")}<span>${esc(r.warning)}</span></div>`:"");
const facts=r=>[placeLine(r),r.date?fmt(r.date):""].filter(Boolean);
/* parts in one line while they fit; a part that does not fit goes below, so the place can always be read (css .ap-two) */
const parts=l=>`<span>${l.filter(Boolean).map(x=>`<span>${esc(x)}</span>`).join(" ")}</span>`;
const moveBtn=r=>canEdit?`<button type="button" class="ap-mv" data-act="ap-move" data-arg="${esc(r.id)}" aria-label="Move ${esc(company(r))} to another stage" title="Move to another stage">${ico("i-swap")}<span>Move</span></button>`:"";
/* the stage in the list; tapping it moves the application */
const stageBtn=r=>canEdit?`<button type="button" class="ap-st" data-act="ap-move" data-arg="${esc(r.id)}" aria-label="${esc(LABEL[stageKey(r)]||stageKey(r))}. Move ${esc(company(r))} to another stage">${pillOf(r)}</button>`:pillOf(r);
/* a card on the board (computer). key = the column it is in */
const cardHtml=(r,key)=>`<div class="kc" data-card="${esc(r.id)}"${canEdit?' draggable="true"':""}><div class="kc-b" role="button" tabindex="0" ${openAttr(r)}><div class="kc-h">${avatar(r.company,1)}<b>${esc(company(r))}</b></div><div class="kc-r">${esc(r.role||"No role")}</div>
  <div class="kc-m"><span>${esc(facts(r).join(" · "))}</span>${fitBar(r.fit)}</div>${tags(r,key)}${mailLine(r)}</div>${fieldLines(r)}${moveBtn(r)}</div>`;
/* a row (phone). key = the stage named above the rows; without it each row carries its own stage */
const rowHtml=(r,key)=>`<li class="ap-row" data-card="${esc(r.id)}"><div class="ap-b" role="button" tabindex="0" ${openAttr(r)}>${avatar(r.company)}<div class="g"><div class="t">${esc(company(r))}</div><div class="s">${esc(r.role||"No role")}</div><div class="s ap-two ap-wr">${parts([...facts(r).flatMap(x=>x.split(" · ")),r.fit!=null&&r.fit!==""?"Fit "+Math.round(+r.fit):""])}</div>${tags(r,key)}${mailLine(r)}</div></div>${key?moveBtn(r):stageBtn(r)}${fieldLines(r)}</li>`;

/* ---------- the filter ---------- */
const SORT_L={date_desc:"Newest applied",date_asc:"Oldest applied",activity:"Last activity",fit:"Highest fit",company:"Company A to Z",follow:"Follow-up date",
  activity_asc:"Oldest activity",fit_asc:"Lowest fit",company_desc:"Company Z to A",follow_desc:"Latest follow-up",stage:"First stage",stage_desc:"Last stage",email:"Newest email",email_asc:"Oldest email",source:"Source A to Z",source_desc:"Source Z to A"};
const QUICK=[["status:_open","Active"],["flag:due","Follow-up due"],["flag:awaiting","No reply yet"],["status:_sent","Sent"],["flag:week","Sent this week"],["fit:85","Fit 85+"]];
const PANEL=["q","company","loc","cc","way","src","type","fit","from","to"];
const fKey=f=>JSON.stringify(Object.keys(FBLANK).filter(k=>k!=="sort"&&f&&f[k]).map(k=>[k,String(f[k])]));
const NOF=fKey({});
let typing=0,look="";
/* every change of the filter goes through here */
function set(p){clearTimeout(typing);ui.f={...ui.f,...p};lists.forEach(more.reset);
  /* phone board: leave a stage that has nothing for the new filter */
  if(ui.col&&!rows.some(r=>colOf(r).k===ui.col&&matchF(r,{...ui.f,status:""})))ui.col="";
  saveUI();renderBoard()}
/* everything off, or a whole filter at once. The sorting stays unless the new one brings its own */
const setAll=f=>set({...FBLANK,sort:ui.f.sort,...f});

function drawFilter(cols,cnt,on,all){const f=ui.f,cur=fKey(f),n=PANEL.filter(k=>f[k]).length,st=$("apStages"),qk=$("apPresets");
  draw(st,(all?`<button type="button" class="ap-chip" data-act="ap-stage" data-arg="" aria-pressed="${!f.status}">All</button>`:"")
    +cols.map(c=>`<button type="button" class="ap-chip" data-act="ap-stage" data-arg="${esc(c.k)}" data-c="${c.cn}" aria-pressed="${on(c)}"><i class="ap-dot"></i><b class="num">${cnt(c)}</b><span>${esc(c.l)}</span></button>`).join(""));
  draw($("apFbtns"),`<button type="button" class="btn ghost sm" data-act="ap-filter"${phone.matches?' aria-haspopup="dialog"':` aria-expanded="${!!ui.fmore}" aria-controls="apPanel"`}>${ico("i-search")}Filter${n?`<span class="ap-n">${n}</span>`:""}</button>${cur===NOF?"":`<button type="button" class="btn ghost sm" data-act="ap-clear">Clear</button>`}`);
  draw(qk,savedF.map(x=>`<span class="lchip"><button class="chipbtn" type="button" data-act="ap-saved" data-arg="${esc(x.id)}" aria-pressed="${fKey(x.f)===cur}">${esc(x.name)}</button>${canEdit?`<button type="button" class="lchip-x" data-act="ap-unsave" data-arg="${esc(x.id)}" aria-label="Delete the saved filter ${esc(x.name)}">${ico("i-x")}</button>`:""}</span>`).join("")
    +QUICK.map(([k,l])=>{const[a,b]=k.split(":");return`<button class="chipbtn" type="button" data-act="ap-quick" data-arg="${k}" aria-pressed="${f[a]===b}">${esc(l)}</button>`}).join(""));
  const now=[ui.mode,cur,ui.col].join();if(phone.matches&&look!==now){look=now;reveal(st);reveal(qk)}
  const p=$("apPanel"),open=!phone.matches&&!!ui.fmore;p.hidden=!open;if(!open)p.textContent="";else if(!p.firstChild)p.innerHTML=panel("apf-");syncPanel()}
/* search, sort and the other filters: on a computer under the buttons, on a phone in a sheet. p = start of the ids */
function panel(p){const fld=(k,l,x)=>`<div class="ap-f ap-f-${k}"><label class="lbl" for="${p+k}">${l}</label>${x}</div>`,pick=(k,l)=>fld(k,l,`<select class="inp" id="${p+k}" data-ff="${k}"></select>`),date=(k,l)=>fld(k,l,`<input class="inp" type="date" id="${p+k}" data-ff="${k}">`);
  return fld("q","Search",`<input class="inp" type="search" id="${p}q" data-ff="q" autocomplete="off" enterkeyhint="search">`)+pick("sort","Sort")+pick("company","Company")+pick("loc","Place")+pick("cc","Country")+pick("way","Way of working")+pick("src","Source")+pick("type","Kind of role")+pick("fit","Fit")+date("from","Applied from")+date("to","Applied to")
    +`<form class="ap-save" data-apsave hidden><div class="ap-f"><label class="lbl" for="${p}name">Save this filter as</label><input class="inp" id="${p}name" maxlength="30" autocomplete="off"></div><button class="btn ghost" type="submit">Save</button></form>`}
const setOpts=(el,opts,val)=>{if(val&&!opts.some(o=>o[0]===val))opts.push([val,SORT_L[val]||val]);const h=opts.map(([v,l])=>`<option value="${esc(v)}">${esc(l)}</option>`).join("");if(el.apHtml!==h){el.innerHTML=h;el.apHtml=h}el.value=val};
/* the boxes follow the filter; one that is being typed in is left alone */
function syncPanel(){const f=ui.f,cur=fKey(f),els=[...document.querySelectorAll("[data-ff]")],go=$("apShow");if(!els.length)return;
  if(go){const n=rows.filter(r=>matchF(r,f)).length;go.textContent=n?`Show ${nApps(n)}`:"Nothing matches"}
  const same=(l,v)=>l.find(x=>x.toLowerCase()===v.toLowerCase())||v,list=(l,first)=>[["",first],...l.map(x=>[x,x])],cos=uniqCI(rows.map(company)),locs=uniqCI(rows.map(r=>locCity(r.location)));
  const O={sort:()=>[Object.entries(SORT_L).slice(0,6),f.sort||"date_desc"],company:()=>[list(cos,"All"),same(cos,f.company)],loc:()=>[list(locs,"All"),same(locs,locCity(f.loc))],cc:()=>[[["","All"],...[...new Set([...rows.map(landKey),...(f.cc?[f.cc]:[])])].map(k=>[k,landL(k)]).sort((a,b)=>(a[0]==="-")-(b[0]==="-")||a[1].localeCompare(b[1],"en"))],f.cc],way:()=>[[["","All"],...Object.entries(WAY_L)],f.way],
    src:()=>[list(uniqCI(rows.map(r=>srcGroup(r.source))),"All"),f.src],
    type:()=>[list([...TYPES.map(x=>x[0]).sort(),"Other"].filter(k=>k===f.type||rows.some(r=>roleType(r.role)===k)),"All"),f.type],fit:()=>[[["","Any"],...[60,70,80,85,90].map(n=>[String(n),n+" or more"])],String(f.fit||"")]};
  els.forEach(el=>{const k=el.dataset.ff;if(O[k])setOpts(el,...O[k]());else if(document.activeElement!==el)el.value=f[k]||""});
  document.querySelectorAll("[data-apsave]").forEach(x=>{x.hidden=!canEdit||cur===NOF||savedF.some(s=>fKey(s.f)===cur)})}
onAct("ap-filter",()=>{if(phone.matches){openSheet({title:"Search and filter",body:`<div class="ap-panel">${panel("aps-")}</div>`,foot:`<button class="btn ghost" type="button" data-act="ap-clear">Clear</button><button class="btn" type="button" id="apShow" data-act="ap-show" autofocus></button>`});syncPanel();return}
  ui.fmore=!ui.fmore;saveUI();renderBoard();if(ui.fmore)$("apf-q").focus({preventScroll:true})});
onAct("ap-show",()=>closeSheet());
onAct("ap-clear",()=>{setAll({});document.querySelectorAll("input[data-ff]").forEach(x=>{x.value=""})});
onAct("ap-quick",b=>{const[k,v]=b.dataset.arg.split(":");set({[k]:ui.f[k]===v?"":v})});
onAct("ap-stage",b=>{const k=b.dataset.arg;
  if(phone.matches&&ui.mode==="board"){ui.col=k;if(oneStage())ui.f.status=k;saveUI();renderBoard();return}
  set({status:ui.f.status.replace("*","")===k?"":k})});
document.addEventListener("input",e=>{const q=e.target.closest&&e.target.closest('[data-ff="q"]');if(q){clearTimeout(typing);typing=setTimeout(()=>set({q:q.value.trim()}),160)}});
document.addEventListener("change",e=>{const x=e.target.closest&&e.target.closest("[data-ff]");if(!x||x.dataset.ff==="q")return;const f={...ui.f,[x.dataset.ff]:x.value};
  if(f.from&&f.to&&f.from>f.to){[f.from,f.to]=[f.to,f.from];x.blur();toast("The first date was after the second, so they were swapped")}set(f)});
document.addEventListener("keydown",e=>{if(e.key==="Enter"&&e.target.matches&&e.target.matches('[data-ff="q"]')){e.preventDefault();set({q:e.target.value.trim()});if(phone.matches){e.target.blur();closeSheet()}}});

/* ---------- saved filters: settings/crm, field saved_filters. Without a database they stay on this device ---------- */
async function saveFilters(next,say,undo){const before=savedF;const put=l=>{savedF=l;store.set(clientKey("aj-saved-filters"),l);renderBoard()};put(next);
  if(dbRef)try{await dbRef.doc("settings/crm").set({...(crmDoc||{}),saved_filters:next,updated:nowISO()})}catch(e){put(before);noteDenied(e);toast("Couldn't save the filter: "+(e.message||e.code||"try again"));return false}
  toast(say+(dbRef?"":" on this device"),undo);return true}
onAct("ap-saved",b=>{const x=savedF.find(s=>s.id===b.dataset.arg);if(x)setAll(fKey(x.f)===fKey(ui.f)?{}:x.f)});
onAct("ap-unsave",b=>{const x=savedF.find(s=>s.id===b.dataset.arg),before=savedF;if(x)saveFilters(savedF.filter(s=>s!==x),`Deleted the filter "${x.name}"`,()=>saveFilters(before,`The filter "${x.name}" is back`))});
document.addEventListener("submit",e=>{const fm=e.target.closest("[data-apsave]");if(!fm)return;e.preventDefault();const inp=fm.querySelector("input"),name=inp.value.replace(/\s+/g," ").trim().slice(0,30);
  if(!name){toast("Give the filter a name");inp.focus();return}const rest=savedF.filter(x=>x.name.toLowerCase()!==name.toLowerCase());if(rest.length>=12){toast("You can keep 12 saved filters. Delete one first.");return}
  const f=Object.fromEntries(Object.keys(FBLANK).filter(k=>ui.f[k]&&!(k==="sort"&&ui.f[k]===FBLANK.sort)).map(k=>[k,ui.f[k]]));
  inp.value="";saveFilters([{id:"f"+Date.now().toString(36),name,f},...rest],`Saved the filter "${name}"`)});

/* ---------- board ---------- */
const board=$("apCols");let boardX=0;
board.addEventListener("scroll",()=>{if(board.firstChild)boardX=board.scrollLeft},{passive:true});
/* cols = the columns to show; now = the one stage on the screen of a phone */
function drawBoard(list,cols,now){const one=now||(cols.length===1?cols[0]:null),mine=c=>list.filter(r=>colOf(r)===c),nil=!list.length&&fKey(ui.f)!==NOF;
  $("apBwrap").hidden=nil||!!one;$("apOne").hidden=!nil&&!one;
  if(nil){draw(board,"");draw($("apOne"),none("applications"))}
  else if(one){const l=mine(one),id="ap-col-"+one.k;draw(board,"");
    draw($("apOne"),!l.length?card0("",`Nothing in ${one.l}.`):(now?`<ul class="ap-rows">${take(id,l,10).map(r=>rowHtml(r,one.k)).join("")}</ul>`:`<div class="ap-grid">${take(id,l,12).map(r=>cardHtml(r,one.k)).join("")}</div>`)+more.foot(id))}
  else{draw($("apOne"),"");draw(board,cols.map(c=>{const id="ap-col-"+c.k,l=take(id,mine(c),10);return`<section class="ap-col" data-col="${esc(c.k)}" data-c="${c.cn}" aria-label="${esc(c.l)}"><h3><i class="ap-dot"></i><span>${esc(c.l)}</span></h3>${l.map(r=>cardHtml(r,c.k)).join("")||`<p class="ap-nil">${canEdit?"Drop a card here":"Empty"}</p>`}${more.foot(id)}</section>`}).join(""));if(board.scrollLeft!==boardX)board.scrollLeft=boardX}
  const hid=list.filter(r=>colOf(r).off&&!cols.includes(colOf(r))&&colOf(r)!==now).length;
  draw($("apHid"),hid?`<div class="ap-note"><span>${nApps(hid)} in stages that are hidden on the board.</span><button type="button" class="linkbtn" data-act="ap-inlist">Show in the list</button><button type="button" class="linkbtn" data-cust="pipeline">Choose stages</button></div>`:"")}
onAct("ap-pan",b=>{const w=board.firstElementChild?board.firstElementChild.offsetWidth+12:240;board.scrollBy({left:+b.dataset.arg*w*2,behavior:reduce?"auto":"smooth"})});
onAct("ap-inlist",()=>setTab("board","list"));

/* drag and drop on a computer. Near the left or right edge the board moves along. New data waits until the card is dropped */
let dragId=null,missed=false,panT=0,panV=0;const dropOn=c=>board.querySelectorAll(".over").forEach(x=>x!==c&&x.classList.remove("over"));
const dragEnd=()=>{if(!dragId)return;dragId=null;panV=0;dropOn();board.querySelectorAll(".dragging").forEach(x=>x.classList.remove("dragging"));if(missed){missed=false;renderBoard()}};
board.addEventListener("dragstart",e=>{const c=e.target.closest(".kc");if(!c||!canEdit){e.preventDefault();return}dragId=c.dataset.card;e.dataTransfer.effectAllowed="move";e.dataTransfer.setData("text/plain",dragId);requestAnimationFrame(()=>c.classList.add("dragging"))});
board.addEventListener("dragover",e=>{if(!dragId)return;const c=e.target.closest(".ap-col"),b=board.getBoundingClientRect();panV=e.clientX<b.left+60?-1:e.clientX>b.right-60?1:0;
  if(panV&&!panT)panT=setInterval(()=>{if(panV)board.scrollLeft+=panV*12;else{clearInterval(panT);panT=0}},16);if(!c)return;e.preventDefault();dropOn(c);c.classList.add("over")});
board.addEventListener("dragleave",e=>{if(!board.contains(e.relatedTarget)){panV=0;dropOn()}});
board.addEventListener("drop",e=>{const c=e.target.closest(".ap-col"),r=rows.find(x=>x.id===dragId);if(!c||!r)return;e.preventDefault();const to=COLS.find(x=>x.k===c.dataset.col);dragEnd();
  /* compare columns, not statuses: a stage and the extra stage on top of it have the same status */
  if(to&&colOf(r)!==to)setStatus(r.id,to.drop)});
addEventListener("dragend",dragEnd);addEventListener("pointerdown",dragEnd,true);

/* the sheet with the stages, on a phone and on a computer */
onAct("ap-move",b=>{const r=rows.find(x=>x.id===b.dataset.arg);if(!r)return;if(!canEdit){roMsg();return}const cur=stageKey(r),colK=k=>COLS.find(c=>c.k===k)||{};
  const ends=s=>CLOSED.has(s.k)||CLOSED.has(colK(s.k).base);
  const line=s=>`<button type="button" class="irow noic" data-act="ap-to" data-arg="${esc(r.id)}|${esc(s.k)}" data-c="${s.cn}"${s.k===cur?' aria-current="true" autofocus':""}><i class="ap-dot"></i><span class="lab">${esc(s.l)}${colK(s.k).off?"<small>Hidden on the board</small>":""}</span>${s.k===cur?ico("i-check"):""}</button>`;
  openSheet({title:"Move to another stage",body:`<p class="sub ap-who">${esc(company(r))} · ${esc(r.role||"No role")}</p>${Kit.group("",STAGES.filter(s=>!ends(s)).map(line))}${Kit.group("Ended",STAGES.filter(ends).map(line))}`})});
onAct("ap-to",b=>{const[id,k]=b.dataset.arg.split("|");closeSheet();setStatus(id,k)});

/* ---------- list ---------- */
function table(list){const s=sortParts(ui.f.sort),xs=shown(),t=AJD.today();
  const th=(k,l,cls)=>`<th scope="col"${cls?` class="${cls}"`:""}${s.k===k?` aria-sort="${s.up?"ascending":"descending"}"`:""}><button type="button" data-act="ap-sort" data-arg="${k}">${l}${s.k===k?ico(s.up?"i-up":"i-down"):""}</button></th>`;
  const due=r=>{const d=taskDue(r);return r.followed_up?"Done":!d?"":d<t?`<span class="ap-late">${fmt(d)}, overdue</span>`:d===t?`<span class="ap-late">Today</span>`:fmt(d)};
  return`<div class="ap-table ap-side"><table><thead><tr>${th("company","Company")}${th("stage","Stage")}${th("fit","Fit")}${th("source","Source","c-src")}${th("date","Applied")}${th("follow","Follow up")}${xs.map(f=>`<th scope="col">${esc(f.l)}</th>`).join("")}${th("email","Latest email","c-mail")}</tr></thead><tbody>${list.map(r=>`<tr data-open="${esc(r.id)}"><td><button type="button" class="ap-name" ${openAttr(r)}>${avatar(r.company,1)}<span class="g"><b class="t">${esc(company(r))}</b><span class="s ap-two">${parts([r.role||"No role",placeLine(r)])}</span></span></button></td>
    <td>${stageBtn(r)}</td><td>${fitBar(r.fit)}</td><td class="c-src">${r.source?esc(srcGroup(r.source)):""}</td><td class="num">${r.date?fmt(r.date):""}</td><td class="num">${due(r)}</td>${xs.map(f=>`<td>${fieldVal(r,f)}</td>`).join("")}<td class="c-mail">${mailLine(r)}</td></tr>`).join("")}</tbody></table></div>`}
/* a table that does not fit drops Source, then Latest email. Only when it is still too wide (many extra fields) it scrolls sideways; its header then no longer stays in view */
function fitTable(){const w=document.querySelector("#apList .ap-table");if(!w||!w.offsetParent)return;const steps=["nosrc","nomail","wide"];w.classList.remove(...steps);for(const s of steps){if(w.firstElementChild.offsetWidth<=w.clientWidth+1)break;w.classList.add(s)}}
function drawList(list){draw($("apList"),!list.length?none("applications"):(phone.matches?`<ul class="ap-rows">${take("ap-list",list,25).map(r=>rowHtml(r)).join("")}</ul>`:table(take("ap-list",list,25)))+more.foot("ap-list"));fitTable()}
/* a column header: first the usual way round, then the other way */
onAct("ap-sort",b=>{const k=b.dataset.arg,s=sortParts(ui.f.sort);set({sort:sortName(k,s.k===k?!s.up:sortUp(k))})});

/* ---------- the whole screen ---------- */
const BOXES={board:["apCols","apOne","apHid"],list:["apList"],companies:["apCos"],tasks:["apTasks"],timeline:["apTlList"]};
function drawAll(){if(dragId){missed=true;return}const f=ui.f,mode=MODES.includes(ui.mode)?ui.mode:"board";if(tabOf("board")!==mode)setTab("board",mode,true);
  const nothing=blank(),say=[];$("apBlank").hidden=!nothing;$("apAll").hidden=!!nothing;draw($("apBlank"),nothing);
  for(const m in BOXES)if(nothing||m!==mode)BOXES[m].forEach(id=>draw($(id),""));
  if(nothing)say.push("Every job and where it stands");
  else{if(oneStage()&&!["dropped","skipped"].includes(f.status)&&!COLS.some(c=>c.k===f.status.replace("*","")))f.status="";
    const list=sortRows(rows.filter(r=>matchF(r,f)),f.sort),any={...f,status:""},n=new Map();rows.forEach(r=>{if(matchF(r,any)){const c=colOf(r);n.set(c,(n.get(c)||0)+1)}});
    /* stages hidden in Customize are not on the board unless you filter on one; elsewhere they show as long as something is in them */
    const cnt=c=>n.get(c)||0,on=c=>oneStage()&&colIn(c,f.status),vis=COLS.filter(c=>!c.off||on(c)),hits=vis.filter(c=>colIn(c,f.status)),cols=hits.length?hits:COLS.filter(c=>colIn(c,f.status));
    const solo=phone.matches&&mode==="board",chips=solo?(oneStage()?vis:cols):mode==="board"?vis:COLS.filter(c=>vis.includes(c)||cnt(c));
    /* phone board, one stage at a time: the stage filter, else the last one picked, else the first with something in it */
    const now=solo?chips.find(on)||chips.find(c=>c.k===ui.col)||chips.find(cnt)||chips[0]:null;
    const filter=["board","list","companies"].includes(mode);$("apFilters").hidden=!filter;if(filter)drawFilter(chips,cnt,now?c=>c===now:on,!solo);
    const count=list.length===rows.length?nApps(rows.length):`${list.length} of ${nApps(rows.length)}`;
    if(mode==="board"){drawBoard(list,cols,now);say.push(count);if(canEdit&&!now&&cols.length>1&&list.length)say.push("Drag a card to another stage")}
    else if(mode==="list"){drawList(list);say.push(count)}
    else say.push(...AP.tabs[mode](list,count))}
  if(!canEdit)say.push("View only for your account");$("apNew").hidden=!canEdit||window.ajDbState==="none";
  const line=say.length>1?say.map(x=>x+".").join(" "):say[0]||"";if($("apSum").textContent!==line)$("apSum").textContent=line;edges()}
phone.addEventListener("change",()=>renderBoard());

/* save changes to applications: [{id,patch},...]. One is shown at once and put back when the save is refused; more are saved a few at a time.
   say = the message when it worked, with Undo */
async function saveAll(list,say){if(!canEdit){roMsg();return false}if(!col){toast("Sign in to claude.ai to save changes");return false}
  const at=nowISO(),todo=[];list.forEach(({id,patch})=>{const r=rows.find(x=>x.id===id),next={...patch,updated:at};if(r)todo.push({id,next,prev:Object.fromEntries(Object.keys(next).map(k=>[k,r[k]===undefined?null:r[k]]))})});
  if(!todo.length)return false;const one=todo.length===1,show=(l,k)=>{l.forEach(x=>{const r=rows.find(y=>y.id===x.id);if(r)Object.assign(r,x[k])});renderAll()};
  /* k = "next" (the change) or "prev" (undo). Stops at the first save that is refused */
  const write=async(l,k)=>{const ok=[];if(one)show(l,k);
    for(let i=0;i<l.length;i+=5){const part=l.slice(i,i+5),res=await Promise.allSettled(part.map(async x=>col.doc(x.id).update(x[k]))),good=part.filter((x,n)=>res[n].status==="fulfilled"),bad=res.find(x=>x.status==="rejected");ok.push(...good);if(!one)show(good,k);
      if(bad){const e=bad.reason||{};if(one)show(l,k==="next"?"prev":"next");noteDenied(e);return{ok,why:e.message||e.code||"try again"}}}
    return{ok}};
  const done=await write(todo,"next"),n=done.ok.length,part=n?`Saved ${n} of ${todo.length}, then it stopped: `:"Couldn't save: ";
  toast(done.why?part+done.why:say,n?async()=>{const u=await write(done.ok,"prev");if(u.why)toast("Couldn't undo: "+u.why)}:undefined);return!done.why}
const save=(id,patch,say)=>saveAll([{id,patch}],say);

return{phone,company,nApps,inStage,draw,take,none,card0,openAttr,facts,day,date,hour,when,timed,set,setAll,drawAll,save,saveAll,cardHtml,
  /* filled by 76_crm.js: tabs.tasks(list,count) draws the tab and returns the sentences for the title line; badge() counts what is due */
  tabs:{},badge(){}}})();

/* a card of one application as HTML */
const card=(r,key)=>AP.cardHtml(r,key);
function renderBoard(){AP.badge();if(viewOn("board"))AP.drawAll()}

/* the open tab is remembered by 12_nav.js (ui.tabs.board); ui.mode is the same thing under its older name */
if(!(ui.tabs||{}).board)ui.tabs={...(ui.tabs||{}),board:MODES.includes(ui.mode)?ui.mode:"board"};
onTab("board",t=>{ui.mode=t;saveUI()});

/* open Applications with a filter from anywhere. A core stage takes its extra stages along, so the numbers are the same as on the Dashboard */
function goApps(f,mode){const p={...(f||{})};if(COLS.some(c=>c.base&&c.base===p.status))p.status+="*";
  if(mode&&MODES.includes(mode))ui.mode=mode;else if(Object.values(p).some(Boolean)&&(AP.phone.matches||["tasks","timeline"].includes(ui.mode)))ui.mode="list";
  AP.setAll(p);show("board")}
/* for every screen: [data-kf] opens Applications with that stage, [data-open] and [data-card] open one application. A button or link inside such a row does its own thing */
document.addEventListener("click",e=>{const k=e.target.closest("[data-kf]");if(k){goApps({status:k.dataset.kf==="sent"?"_sent":k.dataset.kf},"list");return}
  const o=e.target.closest("[data-open],[data-card]");if(!o)return;const inner=e.target.closest("a,button,input,select,textarea,label,summary");if(inner&&inner!==o&&o.contains(inner))return;openDrawer(o.dataset.open||o.dataset.card)});
document.addEventListener("keydown",e=>{const t=e.target;if((e.key==="Enter"||e.key===" ")&&t.matches&&t.matches("[data-kf],[data-open],[data-card],.cell[data-day]")&&!t.matches("button,a,input,select,textarea,summary")){e.preventDefault();t.click()}});

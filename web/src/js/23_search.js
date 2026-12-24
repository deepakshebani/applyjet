/* ---------- search (the box in the top bar) and notifications (the bell) ----------
   Search finds applications, companies, people, resumes, screens and parts of Customize: best first, at most 8 rows, then
   "Show all in Applications". Ctrl K opens it; arrow keys, Enter and Escape work. Nothing is saved.
   The bell lists what needs attention, one row for each application: AJD.todo() (interviews and offers of the next 7 days, follow-ups),
   good replies of the last 3 days, and a cloud runner that stopped. renderBell() draws it; 90_boot.js calls it after every change of the data. ---------- */
(()=>{
const box=$("qBox"),inp=$("q"),pop=$("results"),clear=$("qx"),MAX=8;
const{row,co,count,appsOf}=AJU;
let acts=[],at=0;
const low=s=>String(s||"").toLowerCase();
/* how well one text fits: the whole text, its start, the start of a word, anywhere */
function fit(text,q){const t=low(text);if(!t)return 0;if(t===q)return 120;const i=t.indexOf(q);return i<0?0:i===0?100:/[\p{L}\p{N}]/u.test(t[i-1])?60:80}
/* main = the names, more = other text (notes and so on); every word has to be somewhere */
function score(q,ws,main,extra){const s=Math.max(0,...main.map(x=>fit(x,q)));if(s)return s;const m=low(main.join(" "));if(ws.every(w=>m.includes(w)))return 50;const all=m+" "+low((extra||[]).join(" "));return ws.every(w=>all.includes(w))?20:0}
/* found only in the notes, the email or the place: show where */
const WHERE=[["notes","Notes"],["email_summary","Email"],["contact_name","Person"],["contact_email","Email address"],["location","Place"],["source","Source"]];
function where(r,ws){const names=low([r.company,r.role].join(" ")),w=ws.find(x=>!names.includes(x));if(!w)return"";
  for(const[k,l]of WHERE){const t=String(r[k]||"").replace(/\s+/g," "),i=low(t).indexOf(w);if(i>=0)return`${l}: ${i>28?"…":""}${t.slice(Math.max(0,i-24),i+56)}`}return""}
const best=(l,cap)=>l.filter(x=>x.s).sort((a,b)=>b.s-a.s||(b.late||"").localeCompare(a.late||"")||a.t.localeCompare(b.t)).map((x,i)=>i<cap?x:{...x,extra:true});
const sq=(id,c)=>`<span class="xt" data-c="${c||"gray"}">${ico(id)}</span>`;

function find(q){const ws=q.split(/\s+/).filter(Boolean),G=[];const add=(id,l,items,cap)=>{const b=best(items,cap);if(b.length)G.push({id,l,items:b,s:b[0].s})};
  /* the same rule as the Applications screen, so "Show all" opens exactly this number */
  const apps=appsOf({q});
  add("apps",screenName("board"),apps.map(r=>{const s=score(q,ws,[r.company,r.role])||20;return{s,late:(CLOSED.has(r.status)?"0":"1")+lastAct(r),t:co(r),sub:s===20&&where(r,ws)||r.role||"",pic:avatar(r.company,1),end:pillOf(r),go:()=>openDrawer(r.id)}}),5);
  const cos=new Map();rows.forEach(r=>{const k=low(co(r)).trim();if(!r.company)return;if(!cos.has(k))cos.set(k,{name:co(r),n:0});cos.get(k).n++});
  add("cos","Companies",[...cos.values()].filter(c=>c.n>1).map(c=>({s:score(q,ws,[c.name]),t:c.name,sub:count(c.n,"application"),pic:avatar(c.name,1),go:()=>goApps({company:c.name},"list")})),2);
  add("people",screenName("out"),contacts.map(c=>({s:score(q,ws,[c.name,c.company],[c.role,c.email,c.notes]),t:c.name||"Unnamed",sub:[c.role,c.company].filter(Boolean).join(" · "),pic:avatar(c.name,1),go:()=>{show("people");openContact(c)}})),2);
  add("res",screenName("res"),resumes.map(r=>({s:score(q,ws,[r.company,r.role]),late:String(r.updated||r.created||""),t:r.company||r.role||"Resume",sub:r.role||"",pic:sq("i-doc","orange"),go:()=>{resSel=r.id;resMode="view";resDraft=null;show("res",tabsOf("res")[0]);renderResumes()}})),2);
  const go=[];screens(true).forEach(s=>{go.push({s:score(q,ws,[s.name,s.l,s.tab],[s.note]),t:s.name,sub:s.hidden?"Not in the menu":s.note,pic:sq(s.ico,"blue"),go:()=>show(s.id)});
    document.querySelectorAll(`[data-tabs="${s.id}"] [data-tab]`).forEach(b=>{const l=b.textContent.trim();go.push({s:Math.max(0,score(q,ws,[l])-1),t:l,sub:s.name,pic:sq(s.ico,"blue"),go:()=>show(s.id,b.dataset.tab)})})});
  [["Export","Save your data as a file","i-dl",()=>AJ.openExport(),["download","excel","csv","save"]],["Bring in a file","Add applications from a list","i-ul",()=>openImport(),["import","upload","csv","excel"]],["Light or dark","Change the look of the page","i-moon",()=>$("themeBtn").click(),["theme","dark mode"]]]
    .concat(canEdit?[["Add application","A job you applied for or want to","i-plus",()=>openAdd(),["new"]],["Tidy up","Join doubles, remove old records","i-check",()=>openTidy(),["clean","duplicates","doubles","junk"]]]:[]).forEach(([t,sub,i,fn,words])=>go.push({s:score(q,ws,[t],words),t,sub,pic:sq(i,"blue"),go:fn}));
  add("go","Go to",go,3);
  const cu=CUST.map(p=>({s:score(q,ws,[p.l],[p.note]),t:p.l,sub:p.note||"",pic:sq(p.ico||"i-gear"),go:()=>custGo(p.id)})),has=id=>CUST.some(p=>p.id===id),part=id=>(CUST.find(p=>p.id===id)||{}).l||"";
  [["prompt","prompts",x=>x],["agent","agents",x=>"agent."+x],["skill","agents",x=>"skill."+x]].forEach(([kind,p,sub])=>{if(has(p))cfgItems(kind).forEach(x=>cu.push({s:score(q,ws,[x.name],[x.note]),t:x.name||x.id,sub:part(p),pic:sq(x.ico||"i-gear"),go:()=>custGo(p,sub(x.id))}))});
  add("set",screenName("set"),cu,2);
  return{G:G.sort((a,b)=>b.s-a.s),n:apps.length}}

function draw(){const q=low(inp.value).replace(/\s+/g," ").trim();clear.hidden=!inp.value;$("qKey").hidden=!!inp.value;if(!q){shut();return}
  const{G,n}=find(q);let left=MAX;
  /* first every kind up to its share, then fill the 8 rows with what is left over */
  G.forEach(g=>{g.show=g.items.filter(x=>!x.extra).slice(0,left);left-=g.show.length});G.forEach(g=>{const m=g.items.slice(g.show.length,g.show.length+left);g.show.push(...m);left-=m.length});
  acts=[];let html="";const opt=(x,cls)=>{acts.push(x.go);const i=acts.length-1;return row({cls,at:`role="option" id="qo${i}" data-qo="${i}" tabindex="-1" aria-selected="false"`,pic:x.pic,t:x.t,s:x.sub,end:x.end})};
  G.filter(g=>g.show.length).forEach((g,i)=>{html+=`<div role="group" aria-labelledby="qg${i}"><div class="qh" id="qg${i}">${esc(g.l)}</div>${g.show.map(x=>opt(x)).join("")}</div>`});
  const apps=G.find(g=>g.id==="apps"),shown=apps?apps.show.length:0;
  if(n>shown||n&&!shown)html+=opt({t:`Show all ${n} in ${screenName("board")}`,go:()=>goApps({q},"list")},"qall");
  pop.innerHTML=html||`<p class="empty">${AJU.state()==="ok"?`Nothing found for "${esc(inp.value.trim())}"`:esc(AJU.stateText())}</p>`;pop.scrollTop=0;pop.hidden=false;inp.setAttribute("aria-expanded","true");size();mark(0)}
/* the list ends above the keyboard and the tab bar */
function size(){if(pop.hidden)return;const v=window.visualViewport,h=v?v.height+v.offsetTop:innerHeight,bar=$("bnav"),end=v&&v.height<innerHeight-120||getComputedStyle(bar).display==="none"?h-12:bar.getBoundingClientRect().top-8;pop.style.maxHeight=Math.max(180,Math.min(560,end-pop.getBoundingClientRect().top))+"px"}
function mark(i){const o=[...pop.querySelectorAll("[data-qo]")];if(!o.length){inp.removeAttribute("aria-activedescendant");return}at=(i+o.length)%o.length;o.forEach((b,j)=>b.setAttribute("aria-selected",String(j===at)));inp.setAttribute("aria-activedescendant",o[at].id);
  const b=o[at],t=b.offsetTop,e=t+b.offsetHeight;if(t<pop.scrollTop+30)pop.scrollTop=Math.max(0,t-34);else if(e>pop.scrollTop+pop.clientHeight)pop.scrollTop=e-pop.clientHeight+6}
function shut(){pop.hidden=true;pop.innerHTML="";acts=[];inp.setAttribute("aria-expanded","false");inp.removeAttribute("aria-activedescendant")}
function empty(){inp.value="";clear.hidden=true;$("qKey").hidden=false;shut()}
function run(i){const f=acts[i];if(!f)return;empty();inp.blur();f()}
inp.addEventListener("input",draw);inp.addEventListener("focus",()=>{if(inp.value&&pop.hidden)draw()});
inp.addEventListener("keydown",e=>{if(e.isComposing)return;
  if(e.key==="ArrowDown"||e.key==="ArrowUp"){if(pop.hidden){draw();return}e.preventDefault();mark(at+(e.key==="ArrowDown"?1:-1))}
  else if(e.key==="Enter"){e.preventDefault();if(!pop.hidden)run(at)}
  else if(e.key==="Escape"){e.stopPropagation();if(inp.value)empty();else inp.blur()}});
clear.addEventListener("click",()=>{empty();inp.focus()});
/* a mouse button on a result must not take the focus out of the box before the click arrives */
pop.addEventListener("mousedown",e=>e.preventDefault());
pop.addEventListener("click",e=>{const b=e.target.closest("[data-qo]");if(b)run(+b.dataset.qo)});
pop.addEventListener("pointermove",e=>{const b=e.pointerType==="mouse"&&e.target.closest("[data-qo]");if(b&&+b.dataset.qo!==at){at=+b.dataset.qo;pop.querySelectorAll("[data-qo]").forEach(x=>x.setAttribute("aria-selected",String(x===b)));inp.setAttribute("aria-activedescendant",b.id)}});
document.addEventListener("click",e=>{if(!pop.hidden&&!e.target.closest("#qBox"))shut()});
box.addEventListener("focusout",e=>{if(e.relatedTarget&&!box.contains(e.relatedTarget))shut()});
box.addEventListener("click",e=>{if(e.target===box)inp.focus()});
document.addEventListener("keydown",e=>{if((e.ctrlKey||e.metaKey)&&!e.shiftKey&&!e.altKey&&low(e.key)==="k"&&!e.defaultPrevented){e.preventDefault();if(!document.querySelector('[aria-modal="true"]:is(.on,.open)')){inp.focus();inp.select()}}});
/* new data while the list is open */
document.addEventListener("aj:rows",()=>{if(!pop.hidden)setTimeout(()=>{if(!pop.hidden){const i=at;draw();mark(Math.min(i,acts.length-1))}},0)});
if(window.visualViewport)visualViewport.addEventListener("resize",size);addEventListener("resize",size);
})();

const BELL=(()=>{
const btn=$("bell"),pop=$("bellPop"),dot=$("bellDot"),SEEN="aj-bell-seen";let sigs=[];
const{row,tile,co,openAt,whenOf}=AJU;
function items(){if(AJU.state()!=="ok")return[];const out=[],by=new Map(),t=AJD.today();
  /* the most important reason comes first; a second one for the same application is not a new row */
  const put=(r,x)=>{if(by.has(r.id))return;by.set(r.id,1);out.push({...x,at:openAt(r),t:co(r),sig:[r.id,x.k,x.day].join("|")})};
  const todo=AJD.todo(),fu=todo.filter(x=>x.kind==="follow");
  todo.filter(x=>x.kind!=="follow"&&!(x.day&&AJD.dDiff(t,x.day)>7)).forEach(x=>put(x.r,{k:x.kind,day:x.day,s:x.text,end:x.timed?whenOf(x,AJD.relDay(x.day)):esc(x.when),late:x.late}));
  rows.filter(r=>{const d=AJD.dubDay(r.email_date);return r.email_tone==="positive"&&d&&AJD.dDiff(d,t)<=3&&!CLOSED.has(r.status)}).sort((a,b)=>AJD.dubDay(b.email_date).localeCompare(AJD.dubDay(a.email_date)))
    .forEach(r=>{const d=AJD.dubDay(r.email_date);put(r,{k:"good",day:d,s:r.email_summary||"Positive reply",end:esc(AJD.relDay(d))})});
  const rest=fu.filter(x=>!by.has(x.r.id));
  if(rest.length>3){const late=rest.filter(x=>x.late).length;out.push({k:"follow",at:'data-act="bell-due"',t:`${rest.length} follow-ups due`,s:late?`${late} late`:"All for today",sig:"due|"+rest.map(x=>x.r.id).sort().join(",")})}
  else rest.forEach(x=>put(x.r,{k:"follow",day:x.day,s:x.text,end:esc(x.when),late:x.late}));
  const st=cloudState();if(["silent","problem"].includes(st.k))out.push({ico:st.color,at:'data-v="sched" data-tab-to="runs"',t:st.k==="silent"?"The cloud runner stopped":"The cloud runner has a problem",s:st.text,sig:"cloud|"+st.k+"|"+cloudSeen().slice(0,10)});
  return out}
const seen=()=>{const l=store.get(clientKey(SEEN),[]);return Array.isArray(l)?l:[]};
function draw(){const l=items();sigs=l.map(x=>x.sig);if(!pop.hidden)store.set(clientKey(SEEN),sigs);const old=seen(),n=sigs.filter(s=>!old.includes(s)).length;
  dot.hidden=!n;btn.setAttribute("aria-label",n?`Notifications, ${n} new`:"Notifications");
  redraw(pop,`<h3 id="bellH">Needs attention</h3>${l.length?`<ul class="xlist">${more.take("bell",l,6,draw).map(x=>`<li>${row({at:x.at,pic:x.ico?`<span class="xt" data-c="${esc(x.ico)}">${ico("i-info")}</span>`:tile(x.k),t:x.t,s:x.s,end:x.end||"",late:x.late})}</li>`).join("")}${more.li("bell")}</ul>`:`<p class="empty">${esc(AJU.stateText()||"All caught up")}</p>`}`)}
function set(on,back){pop.hidden=!on;btn.setAttribute("aria-expanded",String(on));if(on){more.reset("bell");draw();pop.scrollTop=0}else if(back)btn.focus({preventScroll:true})}
btn.addEventListener("click",()=>set(pop.hidden));
onAct("bell-due",()=>goApps({flag:"due"},"tasks"));
/* a tap on a row or outside closes it. The path of the click still knows a button (Show more) that was drawn again meanwhile */
document.addEventListener("click",e=>{if(pop.hidden)return;const p=e.composedPath();if(p.includes(btn))return;if(!p.includes(pop)||e.target.closest(".xrow"))set(false)});
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&!pop.hidden)set(false,true)});
$("bellPop").parentElement.addEventListener("focusout",e=>{if(!pop.hidden&&e.relatedTarget&&!e.relatedTarget.closest(".bellbox"))set(false)});
["aj:cloud","aj:nodb"].forEach(n=>document.addEventListener(n,draw));
return{draw}})();
function renderBell(){BELL.draw()}

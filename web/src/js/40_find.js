/* ---------- Find jobs, and everything that asks a connector ----------
   One search asks every site that is on and makes one list without doubles.
   Places, the way of working and job types come from the Schedule (ajSched), what they mean from World (05_places.js), sites from Customize > Connections > Job sites (settings "sources"):
     kind "indeed" = the Indeed connector, one call for each place
     kind "web"    = Firecrawl searches that one website, last 7 days, one call for each country; with "cc" only for a place in that country
     kind "feed"   = lists of remote jobs that only the runner can read: they are left out here
   For other files:
     findJobs("account executive")          searches; without words it takes what is in the box
     renderFLocs()                          draw the search form again
     Find.home()                            the country he looks in, "" when nothing is known
     mcpAsk("Indeed","search_jobs",{...})   asks a connector: gives {data,text}, throws {code,message}
     mcpMsg(error,"Gmail")  mcpHelp(error)  what went wrong and what to do, in plain words; a link when claude.ai settings can fix it
     fireSearch(query,limit,{tbs})          a web search with Firecrawl: gives [{url,title,description}] */
const MCP_SAY={
  needs_reauth:s=>`${s} needs to be connected again. Go to Settings, Connectors on claude.ai and sign in to ${s}.`,
  server_not_connected:s=>`${s} is not connected. Add it on claude.ai under Settings, Connectors.`,
  selection_required:s=>`You have more than one ${s} connected. Pick one when Claude asks, then try again.`,
  not_in_manifest:s=>`${s} is off for this page. Turn it on in the page's permissions, then try again.`,
  not_granted:s=>`This page may not use ${s} yet. Allow it in the page's permissions, then try again.`,
  blocked_by_policy:s=>`Your organisation does not allow ${s} on this page.`,
  rate_limited:s=>`${s} is busy. Wait a minute, then try again.`,
  no_credits:s=>`${s} has no credits left. Add credits, or wait until they renew.`,
  timeout:s=>`${s} took too long. Try again.`,
  server_unavailable:s=>`${s} is not available right now. Try again in a few minutes.`,
  upstream_error:s=>`${s} is not available right now. Try again in a few minutes.`,
  no_mcp:()=>"Connectors don't work in this view. Open ApplyJet on claude.ai, signed in."};
/* some services hide the real reason in the text of a general error */
const mcpCode=e=>{const c=String(e&&e.code||""),m=String(e&&e.message||"");if(c&&c!=="tool_error")return c;
  return/\b402\b|payment required|(not enough|insufficient|out of|no) credits/i.test(m)?"no_credits":/\b429\b|rate.?limit|too many requests/i.test(m)?"rate_limited":/\b401\b|unauthori[sz]ed/i.test(m)?"needs_reauth":c};
const mcpMsg=(e,s)=>{const c=mcpCode(e);if(MCP_SAY[c])return MCP_SAY[c](s);const m=String(e&&e.message||"").replace(/\s+/g," ").trim().slice(0,140).replace(/[.\s]+$/,"");
  return`${s} didn't work${m?": "+m:c?" ("+c+")":""}. Try again.`};
const mcpHelp=e=>["needs_reauth","server_not_connected"].includes(mcpCode(e))?`<a href="https://claude.ai/settings/connectors" target="_blank" rel="noopener">Open connector settings</a>`:"";

async function mcpAsk(server,tool,args,o){o=o||{};if(!mcp)throw{code:"no_mcp"};let tm;const late=new Promise((_,no)=>{tm=setTimeout(()=>no({code:"timeout"}),o.wait||60000)});
  try{const r=await Promise.race([mcp.callTool(server,tool,args,{cache:o.cache||false}),late])||{};let d=r.payload;
    const text=typeof d==="string"?d:d&&typeof d.result==="string"?d.result:((r.content||[]).find(c=>c&&c.type==="text")||{}).text||"";
    if(r.isError)throw{code:"tool_error",message:text};
    if(typeof d==="string"&&/^\s*[{[]/.test(d))try{d=JSON.parse(d)}catch(e){}
    return{data:d&&typeof d==="object"?d:{},text}}
  finally{clearTimeout(tm)}}

async function fireSearch(query,limit,extra){
  /* Firecrawl wants to know the goal. It gets a general one: nothing about the person */
  const base={query,limit,sources:["web"],objective:"Find public pages that match the search words.",...extra};let r;
  /* "instant" = web results only, at the flat price */
  try{r=await mcpAsk("Firecrawl","firecrawl_search",{...base,lane:"instant",domainTools:false,highlights:false})}
  catch(e){if(!/unrecogni|unknown|additional|unexpected|not allowed/i.test(e&&e.message||""))throw e;r=await mcpAsk("Firecrawl","firecrawl_search",base)}
  const d=r.data.data||r.data,web=Array.isArray(d)?d:d.web;return(Array.isArray(web)?web:[]).filter(w=>w&&w.url)}

const Find=(()=>{
const MAX=6,ROWS=15,WEEK=7*864e5;
/* errors that will be the same for every call to that connector: don't ask it again in this search */
const HARD=new Set(["needs_reauth","server_not_connected","selection_required","not_in_manifest","not_granted","blocked_by_policy","no_credits","no_mcp"]);
const tidy=s=>String(s??"").replace(/\s+/g," ").trim(),low=s=>tidy(s).toLowerCase();
const and=l=>l.length<2?l.join(""):l.slice(0,-1).join(", ")+" and "+l[l.length-1];
const some=(l,n)=>l.length>n?and([...l.slice(0,n-1),(l.length-n+1)+" more"]):and(l);
const jobsN=n=>n+(n===1?" job":" jobs");

/* what was picked last time. Kept in this browser only */
/* the words, the sites and the last list belong to the person who is open */
const readP=()=>{const was=store.get(clientKey("aj-find"),null)||{};return{kw:tidy(was.kw),off:[].concat(was.off||(clientId?[]:store.get("aj-floc-off",[]))||[]),extra:tidy(was.extra),sites:was.sites&&typeof was.sites==="object"?was.sites:{},sig:String(was.sig||""),hide:was.hide===true}};
const P=readP();
const keep=()=>store.set(clientKey("aj-find"),P);
/* the last search: {kw,at,jobs,notes,stopped}. Whether a job fits is asked when the list is drawn, see fitNow() */
let last=null;const readLast=()=>{last=store.get(clientKey("aj-find-last"),null);if(!last||!Array.isArray(last.jobs)||Date.now()-new Date(last.at)>WEEK)last=null};readLast();
let run=null,known=false,want=false,rest=false;   // rest = the jobs that do not fit are open

/* ----- job types, places, sites ----- */
/* what to search for a job type of the Schedule; a type that isn't here is searched by its own name */
const WORDS={"sdr/bdr":"sales development representative","customer success":"customer success manager","hr":"human resources","qa":"quality assurance","pa":"personal assistant","it support":"it support technician"};
const types=()=>{let l=[];try{l=window.ajSched().job_families||[]}catch(e){}return l.map(t=>({l:String(t),w:WORDS[low(t)]||low(t)}))};
/* the places: those of the plan, without one the whole home country, and what is in the box "Another place" */
const planL=()=>{const S=World.plan(),h=World.homeLand();return S.places.length?S.places:h?[h.name]:[]};
/* the box: {l:[labels],bad:"what is wrong"} */
function extra(){const t=P.extra;if(!t)return{l:[],bad:""};const l=World.typed(t,World.home());if(l.length&&l.every(p=>p.cc||p.area))return{l:l.map(p=>p.label),bad:""};
  return{l:[],bad:l.some(p=>p.maybe.length)?"There is more than one. Pick one.":l.length?`Add the country of ${l[0].label} after a comma.`:"That is not a place."}}
const chosen=()=>[...new Set([...planL().filter(l=>!P.off.includes(l)),...extra().l])];
/* every place to search in, see World.searchAt. An area is searched in its main countries */
const places=()=>{const l=chosen();return l.length?World.searchAt({...World.plan(),places:l},99):[]};
const wayTxt=()=>({remote:"Remote only, from the plan",onsite:"On-site or hybrid, from the plan"})[World.plan().way]||"";
const sites=()=>(cfg("sources").sites||[]).filter(s=>s&&s.id&&s.l&&(s.kind==="indeed"||(s.kind!=="feed"&&s.domain)));
/* chips switch a site on or off for this search only. When the sites in Customize change, those choices are dropped */
const sig=()=>sites().map(s=>s.id+(s.on?"+":"-")).join();
const siteOn=s=>P.sig===sig()&&s.id in P.sites?P.sites[s.id]===true:!!s.on;
/* a site for one country is only offered when a place in that country is picked */
const sitesAt=pl=>sites().filter(s=>!s.cc||!pl.length||pl.some(p=>p.cc===s.cc));
const via=s=>s.kind==="indeed"?"Indeed":"Firecrawl";

/* ----- reading the answers ----- */
function dayOf(text){const s=low(text);if(!s)return"";if(/just posted|just now|today|hour|minute|second/.test(s))return T;if(/yesterday/.test(s))return addDays(T,-1);
  const m=s.match(/(\d+)\+?\s*(day|week|month)s?\b/);if(m)return addDays(T,-m[1]*{day:1,week:7,month:30}[m[2]]);const d=new Date(text);return isNaN(d)||d.getFullYear()<2000?"":iso(d)}
/* Indeed answers with blocks of text: **Job Title:** ... **Company:** ... */
const readIndeed=text=>String(text||"").split(/\n\s*\n(?=\s*\*\*Job Title)/).map(b=>{const g=k=>tidy((b.match(new RegExp("\\*\\*"+k+":\\*\\*[ \\t]*([^\\n]*)","i"))||[])[1]).replace(/^n\/?a$/i,"");
  return{role:g("Job Title"),jid:g("Job Id"),company:g("Company"),place:g("Location"),day:dayOf(g("Posted on")),type:g("Job Type"),pay:g("Compensation"),url:safeUrl((g("View Job URL").match(/https:\/\/[^\s)\]]+/)||[])[0])}}).filter(j=>j.role);
/* a web result: the title and the address say which job it is. Pages that only list jobs are left out */
const LISTING=/\b\d[\d,.]*\+?\s.{0,60}\b(jobs|vacancies)\b|\bjobs (in|at|near|for)\b|\b(job search|all jobs|open positions|current openings|careers? (at|home|page))\b/i;
const nice=s=>{try{s=decodeURIComponent(s)}catch(e){}return tidy(String(s||"").replace(/[-_+]+/g," ")).replace(/(^|\s)\p{Ll}/gu,m=>m.toUpperCase())};
const halves=t=>{const m=t.match(/^Job Application for (.+) at (.+)$/i)||t.match(/^(.+) (?:@|at) (.+)$/)||t.match(/^(.+) [-–|] (.+)$/);return m?[m[1],m[2]]:[t,""]};
/* the first text like "Austin, TX" or "Dublin, County Dublin, Ireland" with a town that is in the list, also when it is not where he looked */
const placeIn=d=>(d.match(/\p{Lu}[\p{L}' -]+(?:, \p{Lu}[\p{L}' ]+){1,2}/gu)||[]).find(x=>{const l=World.placeOf(x);return l.length===1&&World.known(l[0])})||"";
const townIn=(all,g)=>{const x=g.towns.find(t=>all.includes(low(t)));return x?x+", "+g.name:""};
/* g = one country of the search: {name,cc,li,towns} */
function readWeb(w,g){const url=safeUrl(w.url);let u;try{u=new URL(url)}catch(e){return null}
  const host=u.hostname.replace(/^www\./,""),path=u.pathname.split("/").filter(Boolean),d=tidy(w.description),land=g.name.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");let role="",company="",where="",m;
  const t=tidy(w.title).replace(/\s*[|·]\s*(LinkedIn|IrishJobs|Jobs\.ie|Greenhouse|Lever|Ashby|Workday)\b.*$/i,"").replace(/\s*(\.\.\.|…)$/,"");
  if(/(^|\.)linkedin\.com$/.test(host)){if(!/^\/jobs\/view\//.test(u.pathname))return null;const s=(path[2]||"").match(/^(.+)-at-(.+)-\d{6,}$/);
    if(m=t.match(/^(.+?) (?:is )?hiring (?:an? )?(.+) in (.+)$/i)||t.match(/^(.+?) (?:is )?hiring (?:an? )?(.+)$/i))[,company,role,where]=m;
    else{[role,company]=halves(t);if(!company&&s){role=role||nice(s[1]);company=nice(s[2])}}}
  else if(/(^|\.)(greenhouse\.io|lever\.co|ashbyhq\.com)$/.test(host)){if(path.length<2)return null;company=path[0]==="embed"?"":nice(path[0]);const[a,b]=halves(t);if(b&&coKey(a)===coKey(company))role=b;else{role=a;company=b||company}}
  else if(/(^|\.)myworkdayjobs\.com$/.test(host)){const i=path.indexOf("job");if(i<0)return null;company=nice(host.split(".")[0]);role=/^(workday|careers?)?$/i.test(t)?nice(path[path.length-1].replace(/_[^_]*$/,"")):t;if(path.length>i+2)where=nice(path[i+1])}
  else if(/(^|\.)(irishjobs|jobs)\.ie$/.test(host)){const i=path.indexOf("job");if(i<0||!path[i+1])return null;role=nice(path[i+1]);company=nice((path[i+2]||"").replace(/-?job\d+$/i,""))}
  else{if(LISTING.test(t))return null;[role,company]=halves(t)}
  role=tidy(role);if(!role)return null;
  /* only the start of the text tells the age: further on it can be about the company */
  const age=(d.match(/^(?:posted )?(\d+\+? (?:minute|hour|day|week)s? ago|today|yesterday|[A-Z][a-z]{2,8} \d{1,2}, \d{4}|\d{1,2} [A-Z][a-z]{2,8} \d{4})/i)||[])[1];
  const all=low(t+" "+d);where=tidy(where)||placeIn(d)||(d.match(new RegExp("\\p{Lu}[\\p{L}.' -]+(?: \\d{1,2})?, (?:(?:(?:County|Co\\.?) )?\\p{Lu}[\\p{L} ]+, )?"+land,"u"))||[])[0]||townIn(all,g)||(all.includes(low(g.name))?g.name:"");
  return{role,company:tidy(company),place:where,day:dayOf(age),url,text:d.replace(/^[^·]{0,30}ago\s*[·—-]\s*/,"").slice(0,400)}}

/* the same job has the same link (a general careers page doesn't count, see ownPage), or the same company and role */
function linkKey(url){let u;try{u=new URL(safeUrl(url))}catch(e){return""}const h=u.hostname.replace(/^www\./,"");const jk=/(^|\.)indeed\.com$/.test(h)&&(u.searchParams.get("jk")||u.searchParams.get("vjk"));if(jk)return"indeed "+jk;
  const li=/(^|\.)linkedin\.com$/.test(h)&&u.pathname.match(/(\d{6,})\/?$/);if(li)return"linkedin "+li[1];
  [...u.searchParams.keys()].forEach(k=>{if(/^(utm_|trk|tracking|ref|src|source|from|gh_src|lever-|fbclid|gclid)/i.test(k))u.searchParams.delete(k)});return ownPage(url)?h+u.pathname.replace(/\/+$/,"")+u.search:""}
function oneList(found){const by=new Map(),out=[];
  for(const j of found){const ks=[linkKey(j.url),j.company&&coKey(j.company)+"|"+low(j.role).replace(/[^\p{L}\p{N}]+/gu," ").trim()].filter(Boolean);let o=ks.map(k=>by.get(k)).find(Boolean);
    if(o){if(!o.sites.includes(j.site))o.sites.push(j.site);for(const k in j)if(!o[k])o[k]=j[k]}else{o={...j,sites:[j.site]};delete o.site;out.push(o)}ks.forEach(k=>by.set(k,o))}
  /* newest first. A web result without a date is from the last 7 days: it goes in the middle of that week */
  const rank=j=>j.day||addDays(T,-4);return out.sort((a,b)=>rank(b).localeCompare(rank(a)))}

/* ----- the search ----- */
async function search(words){const box=$("fKw");if(typeof words==="string")box.value=words;P.kw=tidy(box.value).slice(0,120);keep();form();
  if(!P.kw){box.focus();toast("Type a job title first");return}
  const other=extra();if(other.bad){$("fWhere").open=true;form(false,true);$("fExtra").focus();return}
  const plan={...World.plan(),places:chosen()},pl=places().slice(0,MAX),on=sitesAt(pl).filter(siteOn);
  if(!pl.length||!on.length){$("fWhere").open=true;form(true);return}
  if(!mcp){want=!known;state();return}
  if(run)run.off=true;
  const kw=P.kw,exact=types().some(t=>t.w===low(kw)),me=run={off:false,done:0,sites:on.map(s=>({l:s.l,via:via(s),need:0,did:0,n:0,st:"wait",err:null}))},tasks=[],found=[],dead={};
  /* web sites get one question for each country, with all its towns in it. A search that is not only for remote jobs asks for the remote ones
     of the home country too, as the towns alone would not bring them */
  const lands=new Map(),far=plan.way==="remote",hcc=World.homeCc(plan.home);pl.forEach(p=>{const g=lands.get(p.cc)||{name:p.name,cc:p.cc,li:p.li,towns:[],all:false};if(p.town||p.state)g.towns.push(p.town||p.state);else g.all=true;lands.set(p.cc,g)});
  const here=lands.get(hcc),also=plan.way==="any"&&here&&!here.all,q=x=>/\s/.test(x)?`"${x}"`:x,isHome=g=>also&&g===here;
  const asks=[...new Map((far?pl.map(p=>({at:"remote",cc:p.cc})):[...pl.map(p=>({at:p.at,cc:p.cc})),...(also?[{at:"remote",cc:hcc}]:[])]).map(a=>[a.at+a.cc,a])).values()];
  on.forEach((s,i)=>{const st=me.sites[i],add=go=>{tasks.push({st,go});st.need++};
    if(s.kind==="indeed")asks.forEach(a=>add(async()=>readIndeed((await mcpAsk("Indeed","search_jobs",{search:kw,location:a.at,country_code:a.cc})).text)));
    else lands.forEach(g=>{if(s.cc&&s.cc!==g.cc)return;const dom=String(s.domain).replace(/^https?:\/\//,"").replace(/\/+$/,"").replace(/^www\./,"").replace(/^(?:ie\.)?(?=linkedin\.com)/,g.li?g.li+".":"");
      const w=far?["remote"]:g.all?[]:[...g.towns,...(isHome(g)?["remote"]:[])].map(q);
      add(async()=>(await fireSearch(`site:${dom} ${exact?q(kw):kw}${w.length>1?` (${w.join(" OR ")})`:w.length?" "+w[0]:""} ${g.name}`,15,{tbs:"qdr:w",location:g.name})).map(r=>readWeb(r,g)).filter(Boolean))})});
  const end=stopped=>{if(run!==me)return;me.off=true;run=null;const by=new Map();
    me.sites.forEach(s=>{if(!s.err)return;const m=mcpMsg(s.err,s.via),x=by.get(m)||{who:[],m,help:mcpHelp(s.err)};x.who.push(s.l);by.set(m,x)});
    const jobs=oneList(found).slice(0,80);rest=false;
    last={kw,at:nowISO(),jobs,notes:[...by.values()],stopped:!!stopped,none:me.sites.every(s=>s.err)};store.set(clientKey("aj-find-last"),last);more.reset("find");more.reset("findno");state();results()};
  me.stop=()=>end(true);results();state();
  let i=0;const worker=async()=>{while(!me.off&&i<tasks.length){const{st,go}=tasks[i++];if(st.st==="wait")st.st="run";tick();
    try{if(dead[st.via])throw dead[st.via];const got=await go();if(me.off)return;st.n+=got.length;found.push(...got.map(j=>({...j,site:st.l})))}
    catch(e){if(me.off)return;if(HARD.has(mcpCode(e)))dead[st.via]=e;else if(!e||!e.code)console.error(e);st.err=e||{}}
    me.done++;if(++st.did===st.need)st.st=st.err?"bad":"ok";tick()}};
  me.all=tasks.length;tick();await Promise.all([worker(),worker(),worker()]);end(false)}

/* ----- drawing ----- */
const chip=(act,arg,l,on)=>`<button type="button" class="chipbtn" data-act="${act}" data-arg="${esc(arg)}" aria-pressed="${on}">${esc(l)}</button>`;
/* the form: chips, the one line that says where it looks, and the links that open the same search elsewhere */
/* what is wrong with "Another place". While he is typing nothing is wrong yet */
function sayExtra(now){const x=extra().bad;if(now===true||!x||document.activeElement!==$("fExtra"))$("fExtraE").textContent=x&&$("fExtraS").firstChild?x.replace(/^Add the/,"Pick one, or add the"):x}
function form(ask,say){if(!$("fTypes"))return;const ty=types(),pl=places(),S=sitesAt(pl),on=S.filter(siteOn),kw=low($("fKw").value);
  redraw($("fTypes"),ty.map(t=>chip("f-type",t.w,t.l,t.w===kw)).join(""));$("fTypes").hidden=!ty.length;
  redraw($("fPlaces"),planL().map(l=>chip("f-place",l,l,!P.off.includes(l))).join("")||`<span class="sub">No place in the plan yet.</span>`);
  sayExtra(say);
  redraw($("fSites"),S.map(s=>chip("f-site",s.id,s.l,siteOn(s))).join("")||`<span class="sub">${sites().length?"None of your sites is for this place.":"No sites yet."} Add one under Manage sites.</span>`);
  const miss=!pl.length?"Pick a place or type one":!on.length?"Pick at least one site":"",sum=$("fSum");sum.textContent=miss||`${some(chosen().map(l=>World.short(l)),3)} on ${some(on.map(s=>s.l),3)}${wayTxt()?". "+wayTxt():""}`;sum.classList.toggle("bad",!!miss);if(miss&&ask)toast(miss);
  $("fNote").textContent=pl.length>MAX?`Only the first ${MAX} places are searched at once.`:on.some(s=>s.kind!=="indeed")?"Firecrawl searches every site except Indeed. Each site uses a few of your Firecrawl credits.":"";
  $("fGo").disabled=known&&!mcp;links();
  /* the list below follows the places and the way that stand here */
  const now=JSON.stringify(fitPlan());if(now!==drawn&&last&&!run&&viewOn("find")){more.reset("find");more.reset("findno");results()}}
/* the same search on the job sites themselves, at the first place: works without any connector */
function outside(){const kw=tidy($("fKw").value)||(types()[0]||{w:"jobs"}).w,p=places()[0]||{text:"",at:"",cc:"US",name:""},way=World.plan().way,e=encodeURIComponent,sub=[kw,p.text].filter(Boolean).join(", ");
  /* f_WT: 1 on-site, 2 remote, 3 hybrid */
  return[{l:"LinkedIn",sub,url:`https://www.linkedin.com/jobs/search/?keywords=${e(kw)}${p.text?"&location="+e(p.text):""}&f_TPR=r604800${way==="remote"?"&f_WT=2":way==="onsite"?"&f_WT=1%2C3":""}`},
    {l:"Indeed",sub,url:`https://${{US:"www",GB:"uk"}[p.cc]||p.cc.toLowerCase()}.indeed.com/jobs?q=${e(kw)}&l=${e(way==="remote"?"remote":p.at)}&fromage=7`}]}
const noConn=()=>known&&!mcp;
function links(){redraw($("fMore"),Kit.group("",[...(noConn()?[]:outside().map(o=>`<a class="irow inav" href="${esc(o.url)}" target="_blank" rel="noopener">${Kit.icon({ico:"i-search",tile:o.l==="Indeed"?"--indigo":"--blue"})}${Kit.label({l:"Same search on "+o.l,sub:o.sub})}${ico("i-ext","chev")}</a>`)),
    Kit.nav({act:"f-score",ico:"i-gauge",tile:"--green",l:"Score a job link",sub:"Paste a link: see if it fits and get a resume for it"})]));
  if(noConn())state()}
const stepText={wait:"waiting",run:"searching",bad:"didn't work"};
const step=s=>`<li data-c="${s.st==="ok"?"green":s.st==="bad"?"red":"gray"}">${s.st==="run"?`<i class="fd-spin" aria-hidden="true"></i>`:ico(s.st==="ok"?"i-check":s.st==="bad"?"i-x":"i-clock")}<span>${esc(s.l)}: ${s.st==="ok"||s.n?jobsN(s.n):stepText[s.st]}</span></li>`;
/* only the parts that change, so the Stop button stays under the finger */
function tick(){const b=$("fState").querySelector(".fd-run");if(!b||!run)return;b.querySelector(".fd-steps").innerHTML=run.sites.map(step).join("");b.querySelector(".fd-bar i").style.width=Math.max(4,Math.round(run.done/(run.all||1)*100))+"%"}
const note=(html,c)=>`<div class="fd-note" data-c="${c}">${ico("i-info")}<div>${html}</div></div>`;
/* the line between the form and the list: progress, what went wrong, or no connector */
function state(){const b=$("fState");if(!b)return;
  if(run){b.innerHTML=`<div class="card fd-run"><div class="fd-runh"><b>Searching</b><button type="button" class="btn ghost sm" data-act="f-stop">${ico("i-stop")}<span>Stop</span></button></div><div class="fd-bar" aria-hidden="true"><i></i></div><ul class="fd-steps"></ul></div>`;tick();return}
  redraw(b,noConn()?note(`Search needs the Indeed and Firecrawl connectors, and they don't work in this view. Open ApplyJet on claude.ai, signed in, or use the same search on:<div class="toolbar">${outside().map(o=>`<a class="btn ghost sm" href="${esc(o.url)}" target="_blank" rel="noopener">${esc(o.l)}${ico("i-ext")}</a>`).join("")}</div>`,"orange")
    :want?note("Connecting to the job sites. The search starts by itself.","gray"):(last&&last.notes||[]).map(n=>note(`<b>${esc(and(n.who))}:</b> ${esc(n.m)} ${n.help||""}`,"orange")).join(""))}

/* is this job already on the dashboard? Looked up once for each change of the applications */
let dupRows=null;const dups=new Map();
function dupOf(j){if(dupRows!==rows){dupRows=rows;dups.clear()}const k=j.url+j.company+j.role;if(!dups.has(k))dups.set(k,findDup(j.company,j.role,j.url));return dups.get(k)}
const ago=j=>{if(!j.day)return Date.now()-new Date(last.at)<864e5?"This week":"";const n=daysBetween(j.day,T);return n<1?"Today":n===1?"Yesterday":n<30?n+" days ago":"30+ days ago"};
/* the town, abroad with its country */
const town=j=>{const l=/remote|hybrid/i.test(j.place)?[]:World.placeOf(j.place);return l.length===1&&l[0].cc&&l[0].city?World.short(l[0].label):j.place.split(",")[0]};
const have=d=>`<button type="button" class="fd-have" data-act="f-have" data-arg="${esc(d.id)}" data-c="${colorOf(stageKey(d))}">On your dashboard: ${esc(LABEL[stageKey(d)]||d.status||"")}</button>`;
const addBtn=(j,i,big)=>`<button type="button" class="btn${big?"":" ghost sm"}" data-act="f-add" data-arg="${i}"${!canEdit||j.added?" disabled":""}>${ico(j.added?"i-check":"i-plus")}<span>${j.added?"Added":"Add"}</span></button>`;
const openLink=(j,big)=>safeUrl(j.url)?`<a class="btn ghost${big?"":" sm"}" href="${esc(safeUrl(j.url))}" target="_blank" rel="noopener">Open${ico("i-ext")}</a>`:"";
/* does a job fit the places that are picked now and the way of the plan? {no:"why not"} or {hint:"what is not sure"}. Only the place and the way are
   known here: the short text of a search says no more. With every place switched off it stays as the plan has it */
const fitPlan=()=>{const l=chosen();return{...World.plan(),places:l.length?l:planL()}};let drawn="";
const fitNow=(j,plan)=>{const f=World.fitsPlace({title:j.role,location:j.place},plan),why=cap1(f.why);return f.ok?{no:"",hint:f.clear?"":why}:{no:why,hint:""}};
function row({j,i,d,no,hint}){return`<li class="fd-row">${avatar(j.company||j.role,1)}<button type="button" class="fd-t" data-act="f-job" data-arg="${i}"><b>${esc(j.role)}</b><span>${esc([j.company||"Company not given",town(j)].filter(Boolean).join(" · "))}</span>${no||hint?`<span class="fd-no">${esc(no||hint)}</span>`:""}</button>
  <div class="fd-x"><span class="fd-m">${esc([j.sites.join(", "),ago(j)].filter(Boolean).join(" · "))}</span><span class="fd-a">${d?have(d):addBtn(j,i)}${openLink(j)}</span></div></li>`}
function results(){const b=$("fRes");if(!b)return;if(!last||run){b.innerHTML="";return}
  const plan=fitPlan();drawn=JSON.stringify(plan);
  const all=last.jobs.map((j,i)=>({j,i,d:dupOf(j),...fitNow(j,plan)})),old=all.filter(x=>x.d).length,show=P.hide?all.filter(x=>!x.d):all,list=show.filter(x=>!x.no),off=show.filter(x=>x.no),fit=all.filter(x=>!x.no).length;
  if(!all.length){b.innerHTML=last.none?"":`<div class="card empty">${last.stopped?"Stopped before a job was found.":`No jobs found for “${esc(last.kw)}”. Try fewer words, another place or more sites.`}</div>`;return}
  redraw(b,`<section class="fd-res"><div class="fd-h"><div><h2>${fit?jobsN(fit):"No job fits"}</h2><p class="sub">“${esc(last.kw)}”, ${last.at.slice(0,10)===nowISO().slice(0,10)?"today "+new Date(last.at).toLocaleTimeString("en-IE",{hour:"2-digit",minute:"2-digit"}):fmtDT(last.at)}${last.stopped?", stopped early":""}</p></div>${old?`<label class="fd-hide"><span>Hide the ${old} you already have</span><input type="checkbox" class="switch" data-chg="f-hide"${P.hide?" checked":""}></label>`:""}</div>
    ${list.length?`<ul class="card fd-list">${more.take("find",list,ROWS,results).map(row).join("")}${more.li("find")}</ul>`:fit?`<div class="card empty">All of them are already on your dashboard.</div>`:""}
    ${off.length?`<div class="grp-b"><button type="button" class="irow inav noic" data-act="f-rest" aria-expanded="${rest}"><span class="lab">${off.length} more that ${off.length===1?"does":"do"} not fit</span>${ico("i-chev","chev")}</button>${rest?`<ul class="fd-list">${more.take("findno",off,ROWS,results).map(row).join("")}${more.li("findno")}</ul>`:""}</div>`:""}</section>`)}

/* ----- one job ----- */
const jobOf=b=>last&&last.jobs[+b.dataset.arg];
let shown=null;
function openJob(i){const j=last.jobs[i],d=dupOf(j),top=isTop(j.company);shown=j;const tags=[j.sites.join(", "),ago(j),j.type,j.pay,top&&"Top company"].filter(Boolean);
  openSheet({title:j.role,onClose:()=>{shown=null},body:`<p class="fd-co">${esc([j.company||"Company not given",j.place].filter(Boolean).join(" · "))}</p><div class="toolbar">${tags.map(t=>`<span class="tag">${esc(t)}</span>`).join("")}</div><div id="fJd"></div>
    <div class="grp-b fd-next">${Kit.nav({act:"f-resume",arg:i,ico:"i-doc",tile:"--orange",l:"Build a resume for this job"})}${Kit.nav({act:"f-mail",arg:i,ico:top?"i-users":"i-mail",tile:"--green",l:top?"Ask for a referral":"Write a cold email",sub:top?"Works best at a big company":""})}</div>`,
    foot:openLink(j,1)+(d?have(d):addBtn(j,i,1))});jobText(j)}
async function jobText(j){const show=h=>{const b=$("fJd");if(b&&shown===j)b.innerHTML=h};const text=()=>fold("find:"+j.url,esc(j.jd||j.text),10);
  if(j.jd||!j.jid||!mcp){show(j.jd||j.text?text():`<p class="sub">Open the job to read the whole ad.</p>`);return}
  show(`<p class="sub" role="status">Loading the job ad</p>`);
  try{const r=await mcpAsk("Indeed","get_job_details",{job_id:j.jid},{cache:{staleTime:300000}});j.jd=r.text.replace(/\*\*/g,"").replace(/\n{3,}/g,"\n\n").trim().slice(0,12000);show(j.jd?text():`<p class="sub">Open the job to read the whole ad.</p>`)}
  catch(e){show(`<p class="sub">Couldn't load the job ad. ${esc(mcpMsg(e,"Indeed"))}</p>`)}}
/* put a link, and the job ad when we have it, in the quick resume on Resumes */
function toQuick(text){closeSheet();show("res");const q=$("qrIn");if(!q){if(text)copyText(text.split("\n")[0],"Link copied. Paste it in Resumes.");return}
  const p=q.closest("[data-panel]");if(p){const[s,t]=p.dataset.panel.split(":");show(s,t)}
  for(let d=q.closest("details");d;d=d.parentElement&&d.parentElement.closest("details"))d.open=true;
  if(text){q.value=text;q.dispatchEvent(new Event("input",{bubbles:true}))}q.scrollIntoView({block:"center"});q.focus({preventScroll:true})}
async function add(j,b){if(!canEdit){roMsg();return}if(!col){toast("Open ApplyJet on claude.ai, signed in, to save jobs");return}
  if(!j.company){closeSheet();openAdd({role:j.role,location:j.place,link:j.url,source:j.sites[0],status:"shortlisted"});return}
  const at=nowISO();b.disabled=true;
  try{const ref=await col.add({company:j.company,role:j.role,location:j.place,status:"shortlisted",source:j.sites[0],link:safeUrl(j.url),date:null,notes:[j.type,j.pay].filter(Boolean).join(" · "),...(j.jd?{jd:j.jd}:{}),created:at,updated:at,activity:[{type:"created",from:null,to:"shortlisted",note:"Found on "+j.sites.join(" and "),at}]});
    j.added=true;closeSheet();results();toast(`Added ${j.company} to ${LABEL.shortlisted}`,()=>col.doc(ref.id).delete().then(()=>{delete j.added;results()},e=>{noteDenied(e);toast("Couldn't undo it. Try again.")}))}
  catch(e){b.disabled=false;noteDenied(e);toast(isDeniedErr(e)?"View only: your account can't add jobs":"Couldn't add it. Try again.")}}

onAct("f-type",b=>search(b.dataset.arg));
onAct("f-stop",()=>{if(run)run.stop()});
onAct("f-place",b=>{const l=b.dataset.arg;P.off=P.off.includes(l)?P.off.filter(x=>x!==l):[...P.off,l];keep();form()});
onAct("f-site",b=>{const s=sites().find(x=>x.id===b.dataset.arg);if(!s)return;const on=siteOn(s);if(P.sig!==sig()){P.sig=sig();P.sites={}}P.sites[s.id]=!on;keep();form()});
onAct("f-hide",(b,e,v)=>{P.hide=v;keep();more.reset("find");more.reset("findno");results()});
onAct("f-rest",()=>{rest=!rest;results()});
onAct("f-job",b=>openJob(+b.dataset.arg));
onAct("f-have",b=>{const id=b.dataset.arg;closeSheet();openDrawer(id)});
onAct("f-add",b=>{const j=jobOf(b);if(j)add(j,b)});
onAct("f-score",()=>toQuick(""));
onAct("f-resume",b=>{const j=jobOf(b);if(j)toQuick(j.url+(j.jd&&j.jd.length>=300?"\n\n"+j.jd:""))});
onAct("f-mail",b=>{const j=jobOf(b);if(!j)return;const d=dupOf(j);closeSheet();openOutreach({type:isTop(j.company)?"referral":"email",company:j.company,role:j.role,link:j.url,appId:d?d.id:""})});
$("fForm").addEventListener("submit",e=>{e.preventDefault();if(!extra().bad)$("fExtraS").innerHTML="";search()});
$("fKw").addEventListener("input",()=>form());
$("fExtra").addEventListener("input",e=>{P.extra=tidy(e.target.value);keep();form()});/* leaving the box draws nothing at once: the button he presses at that moment must stay where it is */
$("fExtra").addEventListener("change",()=>setTimeout(sayExtra,250));
sugBox($("fExtra"),$("fExtraS"),t=>World.suggest(t,World.home()),l=>{$("fExtra").value=P.extra=l;keep();form(false,true);$("fExtra").focus()});
$("fKw").value=P.kw||(types()[0]||{w:""}).w;$("fExtra").value=P.extra;

const all=()=>{form();state();results()};
const seen=()=>{known=true;if(viewOn("find"))all();if(want){want=false;if(mcp)search();else state()}};
onView("find",all);
document.addEventListener("aj:mcp",seen);document.addEventListener("aj:nodb",seen);
document.addEventListener("aj:sched",()=>{if(!P.kw&&!$("fKw").value)$("fKw").value=(types()[0]||{w:""}).w;form()});
document.addEventListener("aj:rows",()=>{if(viewOn("find"))results()});
onCfg(["sources","profile"],()=>form());document.addEventListener("aj:clients",()=>{if(viewOn("find"))form()});
/* for the writer: the country he looks in, and the search words of his job types */
const home=()=>(places()[0]||World.homeLand()||{name:""}).name,words=()=>types().map(t=>t.w);
return{search,form,home,words}})();
const findJobs=words=>Find.search(words),renderFLocs=()=>Find.form();

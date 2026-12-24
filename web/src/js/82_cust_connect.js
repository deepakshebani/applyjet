/* ---------- Customize > Connections: AI, CRM and other apps, job sites, links in the menu ----------
   What this page can do: use the claude.ai connectors it was published with, save and read files, copy text, keep settings.
   It can't call any other address. Automatic sync with a CRM is tools/connect.py, run by the cloud runner or a computer;
   tools/ai.py does the same for other AI models. Here the person only fills in what those tools need.
   Pages: "" ai apps apps.<id> sites links. Settings: ai, sources.sites, layout.links, connections.list.
   In connections.list, opts.which says which applications the sync tool sends: "" = all, sent = applied and later, open = not rejected or closed.
   Never keep a key: keyName() takes only the name of a variable and refuses anything that looks like a key.

   ajConn: the claude.ai connectors, for every screen.
     ajConn.read()             looks which connectors are there, without asking the person for anything
     ajConn.state("Gmail")     ready, ask (asks the first time), again (sign in again), off (not connected), no (not allowed), err (had a problem), none (not in this view)
     ajConn.has("Gmail")       may it work? false until read() has looked once
     ajConn.why(error,"Gmail",wrote)   a plain sentence for an error; wrote = the call saves something, so it may have worked after all
     ajConn.sheet(title,csv)   makes a Google Sheet from CSV text: {url,title} or {err:"what went wrong"} */
const ajConn=(()=>{
const LIST=[{s:"Indeed",use:"Finds jobs on Indeed",test:h=>["search_jobs",{search:"sales",location:h.name,country_code:h.cc}]},
  {s:"Firecrawl",use:"Searches other job sites and reads job pages",test:h=>["firecrawl_search",{query:"jobs in "+h.name,limit:1,sources:["web"]}]},
  {s:"Gmail",use:"Saves email drafts"},{s:"Google Drive",use:"Makes Google Sheets"}];
const now={},at={t:0,run:null};
const set=(s,v)=>{now[s]=v};
const state=s=>!mcp?"none":now[s]||"ask";
const has=s=>at.t>0&&["ready","ask","again","err"].includes(state(s));
const HOW="claude.ai, Settings, Connectors";
/* what an error says about the connector itself */
const FROM={needs_reauth:"again",server_not_connected:"off",server_not_found:"off",not_in_manifest:"off",selection_required:"ask",not_granted:"no",consent_required:"no",approval_required:"no",blocked_by_policy:"no",self_only:"no",capability_disabled:"none",capability_removed:"none"};
function why(e,s,wrote){const c=e&&e.code;if(c&&FROM[c])set(s,FROM[c]);
  return({no_mcp:`${s} isn't available in this view. Open ApplyJet on claude.ai, signed in.`,
    needs_reauth:`Sign in to ${s} again: ${HOW}.`,server_not_connected:`${s} isn't connected. Add it in ${HOW}, then reload this page.`,server_not_found:`${s} isn't connected. Add it in ${HOW}, then reload this page.`,
    not_in_manifest:`This version of ApplyJet isn't set up for ${s} yet.`,selection_required:`You have more than one ${s} connector. Choose one when claude.ai asks, then try again.`,
    not_granted:`You didn't allow ${s} for this page. Try again and choose Allow.`,consent_required:`You didn't allow ${s} for this page. Try again and choose Allow.`,approval_required:`claude.ai is waiting for your OK to use ${s}. Allow it, then try again.`,
    blocked_by_policy:`Your account's rules don't allow ${s} here.`,self_only:"Only the owner of this page can do that.",capability_disabled:"Connectors are turned off in this view.",capability_removed:"Connectors are turned off in this view.",
    rate_limited:"Too many requests. Try again in a minute.",cancelled:"Cancelled",user_changed:"You signed in with another account. Reload the page.",response_too_large:`${s} sent back too much. Try something smaller.`,
    tool_error:`${s} said no${e&&e.message?": "+String(e.message).slice(0,200):"."}`}[c])
    ||(wrote&&(c==="server_unavailable"||c==="upstream_error")?`${s} didn't answer. Look there before you try again: it may be saved already.`:c==="server_unavailable"||c==="upstream_error"?`${s} didn't answer. Try again in a moment.`:`${s} didn't work${c?" ("+c+")":""}. Try again.`)}
/* listTools() never asks the person. A connector that is missing from its answer is not connected */
async function read(force){if(!mcp||typeof mcp.listTools!=="function")return;if(at.run)return at.run;if(!force&&Date.now()-at.t<30000)return;
  at.run=(async()=>{try{const r=await mcp.listTools(),l=r&&Array.isArray(r.servers)?r.servers:null;if(l)LIST.forEach(c=>{const x=l.find(v=>v&&v.server===c.s);
      if(!x||(Array.isArray(x.tools)&&!x.tools.length))set(c.s,"off");else if(x.authStatus==="needs_reauth")set(c.s,"again");else if(x.authStatus==="connected"){if(now[c.s]!=="no"||force)set(c.s,"ready")}else if(now[c.s]!=="ready"&&now[c.s]!=="no")set(c.s,"ask")})}
    catch(e){const c=e&&e.code;if(FROM[c]==="none")LIST.forEach(k=>set(k.s,"none"))}finally{at.t=Date.now();at.run=null}})();return at.run}
async function call(s,tool,input,wrote){if(!mcp)throw{code:"no_mcp"};const r=await mcp.callTool(s,tool,input,{cache:false});if(r&&r.isError)throw{code:"tool_error",message:(Array.isArray(r.content)&&(r.content.find(c=>c&&c.type==="text")||{}).text)||""};set(s,"ready");return r}
/* one small search, in the home country, with each connector that can only read. Gmail and Google Drive can only save here, so they are never tried */
async function check(step){await read(true);const h=World.homeLand()||{name:"Ireland",cc:"IE"};for(const c of LIST)if(c.test&&state(c.s)!=="off"&&state(c.s)!=="none"){step(c.s);try{await call(c.s,...c.test(h))}catch(e){why(e,c.s);if(!FROM[e&&e.code])set(c.s,"err")}}step("")}
const linkOf=p=>{if(typeof p==="string")try{p=JSON.parse(p)}catch(e){return safeUrl(p)}p=p&&(p.file||p)||{};const u=[p.viewUrl,p.view_url,p.webViewLink,p.alternateLink,p.url].map(safeUrl).find(Boolean);return u||(/^[\w-]{10,}$/.test(String(p.id||""))?`https://docs.google.com/spreadsheets/d/${p.id}/edit`:"https://drive.google.com/drive/recent")};
async function sheet(title,csv){if(new Blob([csv]).size>9e5)return{err:"That is too much for one Google Sheet. Choose a shorter period, or save an Excel file and open it in Google Sheets."};
  try{const r=await call("Google Drive","create_file",{title:String(title).slice(0,180),textContent:csv,contentMimeType:"text/csv"});return{title,url:linkOf(r.payload)}}catch(e){return{err:why(e,"Google Drive",true)}}}
return{LIST,state,has,read,why,check,sheet};
})();

/* a folded part of a page that stays open when live data draws the page again */
const ajFoldOpen=new Set();
const ajFold=(id,title,html,val)=>`<details class="cx-det" data-det="${esc(id)}"${ajFoldOpen.has(id)?" open":""}><summary><span class="lab">${esc(title)}</span>${val?`<span class="val">${esc(val)}</span>`:""}${ico("i-chev","chev")}</summary><div class="cx-in">${html}</div></details>`;
document.addEventListener("toggle",e=>{const d=e.target;if(d&&d.matches&&d.matches("details[data-det]"))d.open?ajFoldOpen.add(d.dataset.det):ajFoldOpen.delete(d.dataset.det)},true);

(()=>{
const go=sub=>custGo("connections",sub);
const nav=o=>`<button type="button" class="irow inav${o.ico?"":" noic"}" data-cust="connections" data-cust-sub="${esc(o.sub)}">${Kit.icon(o)}${Kit.label({l:o.l,sub:o.note})}${o.val?`<span class="val">${esc(o.val)}</span>`:""}${ico("i-chev","chev")}</button>`;
const words=(t,c)=>`<p class="cx-say" role="status"${c?` data-c="${c}"`:""}>${esc(t)}</p>`;
const cmd=(l,text)=>`<div class="cx-cmd"><span class="sub">${esc(l)}</span><code>${esc(text)}</code><button type="button" class="btn ghost sm" data-act="cn-copy" data-arg="${esc(text)}" aria-label="Copy: ${esc(l)}">${ico("i-copy")}Copy</button></div>`;
onAct("cn-copy",b=>copyText(b.dataset.arg,"Copied"));

/* ---------- checks for what is typed ---------- */
/* tokens of the well-known services, long ones first */
const isToken=v=>/(^|\s)(sk-|sk_|pk_|rk_|pat-|pat[A-Za-z0-9]{14}\.|secret_|ntn_|xox[a-z]-|gh[pousr]_|github_pat_|glpat-|eyJ[\w-]{8,}|AIza|ya29\.|shpat_|AKIA[A-Z0-9]{8}|Bearer\s)/.test(v)||(v.length>70&&!/\s/.test(v)&&!/^https:\/\//i.test(v));
/* HUBSPOT_TOKEN or my_key_2 is a name; anything long with letters and numbers mixed is a key */
const isNameLike=v=>/^[a-z]{2,}([_\s-]([a-z]+|\d{1,4}))*$/i.test(v);
const looksKey=v=>isToken(v)||(v.length>=16&&!isNameLike(v)&&(/[a-z]/i.test(v)&&/\d/.test(v)||/[^\w\s]/.test(v)));
const KEY_BAD="That looks like the key itself. Never put a key here: type only the name of the variable that holds it, in capitals.";
function keyName(v){v=String(v||"").trim();if(!v)return{v:""};if(looksKey(v))return{bad:KEY_BAD};v=v.replace(/^\$|^%|%$/g,"").replace(/[\s-]+/g,"_").toUpperCase();return/^[A-Z][A-Z0-9_]{1,59}$/.test(v)?{v}:{bad:"A variable name has only capitals, numbers and _"}}
/* a web address: https only, with a real domain. local = http on this computer is fine too (for the command line) */
function webUrl(v,local){v=String(v||"").trim();if(!v)return{v:""};if(/^[^/\s]+@[^/\s]+$/.test(v))return{bad:"That looks like an email address, not a website."};if(/^\w[\w.+-]*:/.test(v)&&!/^https?:\/\//i.test(v)&&!/^[\w.-]+:\d/.test(v))return{bad:"Only web addresses work here."};
  if(!/^https?:\/\//i.test(v))v="https://"+v;let u;try{u=new URL(v)}catch(e){return{bad:"That doesn't look like a web address."}}
  const home=/^(localhost|127\.0\.0\.1|\[::1\])$/.test(u.hostname);if(home&&local)return{v:u.href.replace(/\/$/,"")};if(u.username||u.password)return{bad:"Leave out the name and password."};
  if(u.protocol!=="https:")return{bad:"The address has to start with https://"};if(!/^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+([a-z]{2,24}|xn--[a-z0-9-]+)$/i.test(u.hostname))return{bad:"That doesn't look like a web address."};return{v:u.href}}
/* the part of an address that says which site: gradireland.com. Hosts that many companies share keep the company's own part */
const SHARED=/(^|\.)(greenhouse\.io|lever\.co|ashbyhq\.com|workable\.com|smartrecruiters\.com|recruitee\.com|bamboohr\.com|linkedin\.com|google\.com|notion\.site|github\.io)$/;
function siteOf(v){const r=webUrl(String(v||"").trim().replace(/^http:/i,"https:"));if(r.bad||!r.v)return{bad:r.bad||"Type the address of the site."};const u=new URL(r.v),host=u.hostname.toLowerCase().replace(/^www\./,"");
  const first=u.pathname.split("/").filter(Boolean)[0]||"";return{v:SHARED.test(host)&&/^[\w.-]{2,60}$/.test(first)?host+"/"+first:host}}

/* ---------- the first page ---------- */
const ST={ready:["Ready","green"],ask:["Asks first","blue"],again:["Sign in again","orange","In claude.ai, Settings, Connectors"],off:["Not connected","gray","Add it in claude.ai, Settings, Connectors"],no:["Not allowed","red","You said no. Check now asks again"],err:["Had a problem","orange","Try again in a moment"],none:["Not here","gray"],wait:["Checking","gray"]};
let testing="";
const conns=()=>(cfg("connections").list||[]).filter(c=>c&&c.id&&presetOf(c));
function main(){const S=cfg("sources").sites||[],on=S.filter(s=>s.on).length,C=conns(),L=navLinks().length;
  return Kit.group("",[nav({sub:"ai",ico:"i-spark",tile:"--purple",l:"AI",note:"Who writes and answers",val:aiName()}),
      nav({sub:"apps",ico:"i-swap",tile:"--blue",l:"CRM and other apps",note:"HubSpot, Google Sheets, Excel and more",val:C.length?C.length+(C.length>1?" apps":" app"):""}),
      nav({sub:"sites",ico:"i-globe",tile:"--teal",l:"Job sites",note:"Where ApplyJet looks for jobs",val:on+" on"}),
      nav({sub:"links",ico:"i-link",tile:"--indigo",l:"Links in the menu",note:"Other websites, one tap away",val:L?String(L):""})])
    +Kit.group("Connectors of your claude.ai account",[...ajConn.LIST.map(c=>{const s=testing===c.s?"wait":ajConn.state(c.s);return Kit.row({l:c.s,sub:c.use+(ST[s][2]?". "+ST[s][2]:""),right:`<span class="pill" data-c="${ST[s][1]}">${ST[s][0]}</span>`})}),
      mcp?Kit.button({l:testing?"Checking…":"Check now",act:"cn-check",dis:!!testing}):""],
      mcp?(ajConn.LIST.some(c=>ajConn.state(c.s)==="ask")?"Asks first: claude.ai asks for your OK the first time. ":"")+"Check now does one small search with Indeed and Firecrawl. The other two can only save things here, so they are not tried.":"Connectors only work when ApplyJet is open on claude.ai and you are signed in.")}
const again=()=>{if(viewOn("set")&&(ui.cust||{}).id==="connections")renderCust()};
onAct("cn-check",async()=>{if(testing)return;testing="…";again();await ajConn.check(s=>{testing=s;again()})});
document.addEventListener("aj:mcp",()=>ajConn.read().then(again));

/* ---------- AI ---------- */
const AIS=[["ChatGPT","https://chatgpt.com/"],["Gemini","https://gemini.google.com/app"],["Copilot","https://copilot.microsoft.com/"],["Mistral","https://chat.mistral.ai/"],["Perplexity","https://www.perplexity.ai/"],["DeepSeek","https://chat.deepseek.com/"]];
/* for tools/ai.py: name, provider, address, name of the key variable */
const RUN={"":["Not set","","",""],anthropic:["Claude (Anthropic)","anthropic","","ANTHROPIC_API_KEY"],openai:["ChatGPT (OpenAI)","openai","","OPENAI_API_KEY"],google:["Gemini (Google)","google","","GEMINI_API_KEY"],mistral:["Mistral","compatible","https://api.mistral.ai/v1","MISTRAL_API_KEY"],groq:["Groq","compatible","https://api.groq.com/openai/v1","GROQ_API_KEY"],deepseek:["DeepSeek","compatible","https://api.deepseek.com/v1","DEEPSEEK_API_KEY"],openrouter:["OpenRouter","compatible","https://openrouter.ai/api/v1","OPENROUTER_API_KEY"],ollama:["Ollama on this computer","compatible","http://localhost:11434/v1",""],lmstudio:["LM Studio on this computer","compatible","http://localhost:1234/v1",""],own:["Another address","compatible","",""],paste:["Copy and paste","paste","",""]};
const runNow=R=>{const p=R.provider||"";if(p!=="compatible")return RUN[p]?p:"own";return Object.keys(RUN).find(k=>RUN[k][1]==="compatible"&&RUN[k][2]&&RUN[k][2]===R.base_url)||"own"};
/* ownRun: the person chose Another address, so keep that box open even when the address is one from the list */
let aiSay=null,aiBusy=false,ownRun=false;
function pgAI(){const A=cfg("ai"),paste=aiMode()==="paste",known=AIS.some(a=>a[0]===A.name),R=A.runner||{},rk=ownRun&&R.provider==="compatible"?"own":runNow(R),keyless=["","paste","ollama","lmstudio"].includes(rk);
  const ask=Kit.group("",[Kit.pick({l:"Who answers",f:"ai.mode",opts:[["claude","Claude"],["paste","Another AI"]]}),
      paste?Kit.pick({l:"Which one",val:known?A.name:"own",act:"cn-ai",drop:true,opts:[...AIS.map(a=>[a[0],a[0]]),["own","Another one"]]}):"",
      paste&&!known?Kit.text({l:"Name",f:"ai.name",max:40})+Kit.text({l:"Web address",val:A.url,act:"cn-aiurl",type:"url",max:300}):"",
      Kit.button({l:aiBusy?"Waiting for the answer…":"Try it",act:"cn-try",dis:aiBusy})],
    paste?`ApplyJet can't talk to ${aiName()} by itself from this page. It gives you the text to copy, you paste the answer back, and everything else works the same.`:"Claude answers right here in the page, with your own claude.ai plan.")
    +(aiSay?words(aiSay.t,aiSay.c):!aiReady()?words(aiOff(),"orange"):"");
  const run=Kit.group("",[Kit.pick({l:"AI for the command line",val:rk,act:"cn-run",drop:true,opts:Object.entries(RUN).map(([k,v])=>[k,v[0]])}),
      rk&&rk!=="paste"?Kit.text({l:"Model",sub:"The name its maker uses. Empty = the usual one",f:"ai.runner.model",max:80}):"",
      rk==="own"?Kit.text({l:"Address",sub:"Any AI that works like OpenAI's",val:R.base_url,act:"cn-base",type:"url",max:300}):"",
      keyless?"":Kit.text({l:"Name of the key variable",sub:"The name, never the key",val:R.key_env,act:"cn-aikey",max:200})],"This is for runs outside this page: your computer or another tool. The key stays in a variable on that computer. ApplyJet never sees it.")
    +(rk?cmd("See if it works","python tools/ai.py test")+cmd("Write a cover letter with it","python tools/ai.py run cover_letter --app <id> --out letter.md"):"");
  return ask+ajFold("ai-run","For the command line",run,rk?RUN[rk][0]:"")}
onAct("cn-ai",(b,e,v)=>{aiSay=null;const a=AIS.find(x=>x[0]===v);cfgSet("ai",a?{name:a[0],url:a[1]}:{name:"",url:""})});
/* a box that can be wrong: keep the old value, say why, and put the cursor back */
function refuse(b,msg,old){b.value=old==null?"":old;b.classList.add("bad");setTimeout(()=>b.classList.remove("bad"),2500);toast(msg);b.focus({preventScroll:true})}
onAct("cn-aiurl",(b,e,v)=>{const r=webUrl(v);if(r.bad)return refuse(b,r.bad,cfg("ai").url);cfgSet("ai",{url:r.v})});
onAct("cn-run",(b,e,v)=>{const r=RUN[v]||RUN[""];ownRun=v==="own";cfgSet("ai",{runner:{provider:r[1],base_url:r[2],key_env:r[3],model:""}})});
onAct("cn-base",(b,e,v)=>{const r=webUrl(v,true);if(r.bad)return refuse(b,r.bad,cfg("ai").runner.base_url);cfgSet("ai",{runner:{base_url:r.v}})});
onAct("cn-aikey",(b,e,v)=>{const r=keyName(v);if(r.bad)return refuse(b,r.bad,cfg("ai").runner.key_env);b.value=r.v;cfgSet("ai",{runner:{key_env:r.v}})});
onAct("cn-try",async()=>{if(aiBusy)return;if(!aiReady()){aiSay={t:aiOff(),c:"orange"};again();return}const n=aiName();aiBusy=true;aiSay=null;again();
  try{const r=await aiCall.json('This is a test from ApplyJet. Answer with only this JSON and nothing else: {"ok":true}',{modelTier:"default",cache:false});aiSay=r&&typeof r==="object"?{t:n+" answered. It works.",c:"green"}:{t:n+" answered, but not in the way ApplyJet asked. Try again.",c:"orange"}}
  catch(e){aiSay=e&&e.code==="cancelled"?null:{t:aiErr(e),c:"red"}}aiBusy=false;again()});
onCfg(["ai"],()=>{if(!aiBusy)aiSay=null});

/* ---------- CRM and other apps ---------- */
const presets=()=>AJDEF.crms.filter(p=>p&&p.id&&p.name&&p.file);
const hook=()=>presets().find(p=>p.kind==="webhook");
function presetOf(c){return presets().find(p=>p.id===(c.preset||c.id))}
const connOf=id=>conns().find(c=>c.id===id);
/* change one connection; the first change makes it */
function putConn(id,patch,say){const l=cfgClone(conns()),p=presets().find(x=>x.id===id);let c=l.find(x=>x.id===id);if(!c){if(!p)return Promise.resolve(false);c={id,preset:p.id,l:p.name,on:false,key_env:p.key_env||"",opts:{},stages:{}};l.push(c)}
  for(const k in patch)c[k]=cfgIsObj(patch[k])?{...c[k],...patch[k]}:patch[k];c.stages=Object.fromEntries(Object.entries(c.stages||{}).filter(x=>x[1]));return cfgSet("connections",{list:l},say)}
function pgApps(){const C=conns(),P=presets().filter(p=>p.kind!=="webhook"),val=c=>c?c.on?"Automatic":"Set up":"";
  return Kit.group("",[...P.map(p=>{const c=C.find(x=>x.preset===p.id);return nav({sub:"apps."+(c?c.id:p.id),l:p.name,note:p.note,val:val(c)})}),...C.filter(c=>presetOf(c).kind==="webhook").map(c=>nav({sub:"apps."+c.id,l:c.l,note:"Your own app",val:val(c)})),nav({sub:"apps.other",l:"Another website or app",note:"With a file, or with a webhook"})],"Open one to send your applications there.")
    +Kit.group("Files",[Kit.nav({l:"Google Sheets",sub:"A new sheet in your Google Drive",act:"cn-export",arg:"sheet"}),Kit.nav({l:"Excel or CSV",sub:"Save any list for any dates",act:"cn-export",arg:"xlsx"}),canEdit?Kit.nav({l:"Bring in a file",sub:"From a CRM, LinkedIn or a spreadsheet",act:"open-import"}):""])}
onAct("cn-export",async b=>{if(b.dataset.arg==="sheet"){await ajConn.read();if(!ajConn.has("Google Drive")){toast(ajConn.why({code:mcp?"server_not_connected":"no_mcp"},"Google Drive"));return}}openExport("",null,b.dataset.arg)});

/* one app: which applications, the names of the stages there, and what the sync tool needs */
const which={};const lastSent=id=>store.get("aj-sent",{})[id]||"";
function whichOpts(id){const t=lastSent(id);return[["all","All"],["sent","Applied and later"],["open","Still open"],...(t?[["new","New since "+fmt(AJD.dubDay(t))]]:[])]}
const listOf=(w,id)=>{const t=lastSent(id);return rows.filter(r=>w==="sent"?SENT.has(r.status):w==="open"?!CLOSED.has(r.status):w==="new"?String(r.created||"")>t:true)};
/* the name of a stage there: what the person typed, else the preset, else the name used here. An extra stage follows its main stage */
function stageThere(p,c,k){const own=x=>String((c&&c.stages||{})[x]||(p.stages||{})[x]||"").trim(),base=(COLS.find(x=>x.k===k&&x.base)||{}).base;return own(k)||(base?own(base):"")||LABEL[k]||k}
function fill(t,r,p,c){const o=(c&&c.opts)||{},v={company:r.company,role:r.role,status:r.status,date:r.date,follow_up:r.follow_up||taskDue(r)||"",link:r.link,location:r.location,source:r.source,fit:r.fit,contact_name:r.contact_name,contact_email:r.contact_email,notes:r.notes,id:r.id,stage:stageThere(p,c,stageKey(r)),stage_id:stageThere(p,c,stageKey(r))};
  const need=k=>((p.needs||[]).find(n=>n.k===k)||{}).d;return String(t||"").replace(/\{(\w+)(?:\.([\w-]+))?\}/g,(m,a,b)=>{const x=a==="opt"?o[b]??need(b):a==="custom"?(r.custom||{})[b]:v[a];return x==null?"":String(x)}).replace(/\} - \{/.test(t)?/^\s*-\s+|\s+-\s*$/g:/^\s+|\s+$/g,"").trim()}
const csvFor=(p,c,list)=>ajCsv(p.file.columns.map(x=>x.h),list.map(r=>p.file.columns.map(x=>fill(x.v,r,p,c))));
let appSay=null;
function pgApp(id){const c=connOf(id),p=c?presetOf(c):presets().find(x=>x.id===id);if(!p)return`<div class="card empty">This app isn't in the list any more.</div>`;
  const name=c?c.l:p.name,opts=whichOpts(id);if(!opts.some(o=>o[0]===which[id]))which[id]="all";const list=listOf(which[id],id),web=p.kind==="webhook",none=!list.length;
  const steps=web?["Save the file","Open the import page of "+name,"Choose the file and check the columns"]:p.how||[];
  const file=Kit.group("Send a file",[Kit.pick({l:"Applications",val:which[id],act:"cn-which",arg:id,drop:true,opts:opts.map(([k,l])=>[k,`${l} (${listOf(k,id).length})`])}),
      `<div class="irow noic cx-go"><button type="button" class="btn" data-act="cn-file" data-arg="${esc(id)}"${none||!downloads?" disabled":""}>${ico("i-dl")}Save the file</button>${ajConn.has("Google Drive")?`<button type="button" class="btn ghost" data-act="cn-sheet" data-arg="${esc(id)}"${none?" disabled":""}>Google Sheet</button>`:""}</div>`,
      `<ol class="cx-steps">${steps.map(s=>`<li>${esc(s)}</li>`).join("")}</ol>`],!downloads?"Files can't be saved in this view. Open ApplyJet on claude.ai in a browser.":web?"Plain columns that almost every app can read.":`The columns and stage names are the ones ${name} expects.`)
    +(appSay&&appSay.id===id?`<p class="cx-say" role="status" data-c="${appSay.c}">${esc(appSay.t)}${appSay.url?` <a href="${esc(appSay.url)}" target="_blank" rel="noopener">Open it</a>`:""}</p>`:"");
  const keys=STAGES.map(s=>s.k),diff=c?Object.keys(c.stages||{}).filter(k=>c.stages[k]).length:0;
  const stages=Kit.group("",STAGES.map(s=>Kit.text({l:s.l,val:stageThere(p,c,s.k),act:"cn-stage",arg:id+"|"+s.k,max:80})),`Left is the stage in ApplyJet, right is what it is called in ${name}. Empty a box to go back to the usual name.`);
  const O=(c&&c.opts)||{},on=!!(c&&c.on);
  const auto=Kit.group("",[web&&(p.how||[]).length?`<ol class="cx-steps">${p.how.map(s=>`<li>${esc(s)}</li>`).join("")}</ol>`:"",Kit.toggle({l:"Include it in the sync",on,act:"cn-on",arg:id}),
      Kit.pick({l:"Applications",val:["sent","open"].includes(O.which)?O.which:"all",act:"cn-auto",arg:id,drop:true,opts:whichOpts(id).filter(w=>w[0]!=="new")}),
      ...(p.needs||[]).map(n=>Kit.text({l:n.l,val:O[n.k]??n.d??"",act:"cn-need",arg:id+"|"+n.k,type:n.type==="url"?"url":"text",max:400})),
      web&&!c?"":Kit.text({l:"Name of the key variable",sub:web?"Only if it asks for a key":"The name, never the key",val:c?c.key_env:p.key_env||"",act:"cn-key",arg:id,max:200})],
      web?"The webhook address is a secret too: keep it to yourself.":"")
    +cmd("First look at what it would send",`python tools/connect.py --only ${id}`)+cmd("Then send it",`python tools/connect.py --only ${id} --send`)
    +`<p class="grp-f">This runs from the command line or the cloud runner, never from this page: a page on claude.ai can't call other addresses. It was built from ${esc(p.docs?"the official guide":"the webhook standard")} and not tested with a real ${esc(name)} account, so look first, then send.${p.docs&&safeUrl(p.docs)?` <a href="${esc(p.docs)}" target="_blank" rel="noopener">Official guide</a>`:""}</p>`;
  return file+ajFold("st-"+id,"Stage names",stages,diff?diff+" changed":"")+ajFold("au-"+id,"Automatic sync",auto,on?"On":"Off")
    +(c&&canEdit?Kit.group("",[web?Kit.text({l:"Name",val:c.l,act:"cn-conname",arg:id,max:40}):"",Kit.button({l:"Remove "+name,act:"cn-remove",arg:id,bad:true})]):"")}
onAct("cn-which",(b,e,v)=>{which[b.dataset.arg]=v;appSay=null;again()});
const made=id=>{store.set("aj-sent",{...store.get("aj-sent",{}),[id]:nowISO()})};
const forApp=id=>{const c=connOf(id),p=c?presetOf(c):presets().find(x=>x.id===id);return{c,p,name:c?c.l:p.name,list:listOf(which[id]||"all",id)}};
onAct("cn-file",async b=>{const id=b.dataset.arg,a=forApp(id);if(await saveFile(`${a.p.file.name}_${T}.csv`,"\uFEFF"+csvFor(a.p,a.c,a.list))){made(id);appSay={id,t:`${a.list.length} applications are in the file. Now bring it into ${a.name}.`,c:"green"};again()}});
onAct("cn-sheet",async b=>{const id=b.dataset.arg,a=forApp(id);b.disabled=true;b.textContent="Making it…";const r=await ajConn.sheet(`ApplyJet for ${a.name}, ${fmt(T)}`,csvFor(a.p,a.c,a.list));if(!r.err)made(id);appSay=r.err?{id,t:r.err,c:"red"}:{id,t:"Your Google Sheet is ready.",c:"green",url:r.url};again()});
const two=b=>{const i=b.dataset.arg.lastIndexOf("|");return[b.dataset.arg.slice(0,i),b.dataset.arg.slice(i+1)]};
onAct("cn-stage",(b,e,v)=>{const[id,k]=two(b),c=connOf(id),p=c?presetOf(c):presets().find(x=>x.id===id);v=v.trim();const usual=stageThere(p,c?{...c,stages:{...c.stages,[k]:""}}:null,k);putConn(id,{stages:{[k]:v===usual?"":v}}).then(again)});
onAct("cn-need",(b,e,v)=>{const[id,k]=two(b),c=connOf(id),p=c?presetOf(c):presets().find(x=>x.id===id),n=(p.needs||[]).find(x=>x.k===k)||{},old=(c&&c.opts||{})[k]??n.d??"";v=v.trim();
  if(isToken(v)&&n.type!=="url")return refuse(b,KEY_BAD,old);if(n.type==="url"){const r=webUrl(v);if(r.bad)return refuse(b,r.bad,old);v=r.v}putConn(id,{opts:{[k]:v}})});
onAct("cn-key",(b,e,v)=>{const id=b.dataset.arg,c=connOf(id),p=c?presetOf(c):presets().find(x=>x.id===id),r=keyName(v);if(r.bad)return refuse(b,r.bad,c?c.key_env:p.key_env||"");b.value=r.v;putConn(id,{key_env:r.v})});
/* it can only sync with everything filled in: say what is missing */
onAct("cn-on",(b,e,v)=>{const id=b.dataset.arg,c=connOf(id),p=c?presetOf(c):presets().find(x=>x.id===id);if(v){const miss=(p.needs||[]).filter(n=>!String((c&&c.opts||{})[n.k]??n.d??"").trim()).map(n=>n.l);if(miss.length){b.checked=false;toast("First fill in: "+miss.join(", "));return}}putConn(id,{on:v})});
onAct("cn-auto",(b,e,v)=>putConn(b.dataset.arg,{opts:{which:v==="all"?"":v}}));
onAct("cn-conname",(b,e,v)=>{v=v.trim();if(!v)return refuse(b,"Give it a name",connOf(b.dataset.arg).l);putConn(b.dataset.arg,{l:v})});
onAct("cn-remove",async b=>{if(!tap2(b,"Tap again to remove"))return;const old=cfgClone(cfg("connections").list),c=connOf(b.dataset.arg);if(await cfgSet("connections",{list:old.filter(x=>x.id!==c.id)})){go("apps");toast(c.l+" removed",()=>cfgSet("connections",{list:old}))}});
let otherName="";
function pgOther(){return Kit.group("",[Kit.text({l:"Name of the app",val:otherName,act:"cn-oname",max:40}),Kit.button({l:"Add it",act:"cn-oadd",dis:!canEdit})],"You get a file with plain columns that almost every app can read. If the app has a webhook, or you use Zapier, Make or n8n, it can also sync by itself.")
  +Kit.group("Or is it something else?",[nav({sub:"sites",l:"It is a job site",note:"Search it for new jobs"}),nav({sub:"links",l:"I only want a link to it",note:"Put it in the menu"})])}
onAct("cn-oname",(b,e,v)=>{otherName=v.trim()});
onAct("cn-oadd",async()=>{const inp=$("custBody").querySelector('[data-chg="cn-oname"]'),n=inp.value.trim();if(!n){refuse(inp,"Type the name of the app first","");return}const h=hook();if(!h){toast("This version of ApplyJet has no webhook preset");return}
  const l=cfgClone(conns());let id=(n.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g,"-").replace(/^-+|-+$/g,"")||"app").slice(0,40),i=2;const base=id;while(l.some(c=>c.id===id)||presets().some(p=>p.id===id)||id==="other")id=base+"-"+i++;
  l.push({id,preset:h.id,l:n,on:false,key_env:"",opts:{},stages:{}});if(await cfgSet("connections",{list:l},n+" added")){otherName="";go("apps."+id)}});

/* ---------- job sites and links: a list with on/off, and an Edit button for names, order and delete ---------- */
let editing="";
const LISTS={sites:{get:()=>cfg("sources").sites||[],put:(l,say)=>cfgSet("sources",{sites:l},say),max:40,one:"website"},links:{get:()=>(cfg("layout").links||[]).map((x,i)=>({...x,id:String(i)})),put:(l,say)=>cfgSet("layout",{links:l.map(({name,url})=>({name,url}))},say),max:6,one:"link"}};
const ownSite=s=>!((AJDEF.config.sources||{}).sites||[]).some(d=>d.id===s.id);
const bar=(k,text)=>`<div class="cx-bar"><span class="sub">${esc(text)}</span>${canEdit&&LISTS[k].get().length?`<button type="button" class="btn ghost sm" data-act="cn-edit" data-arg="${k}" aria-pressed="${editing===k}">${editing===k?"Done":"Edit"}</button>`:""}</div>`;
const box=(k,id,f,l,v,type)=>`<input class="inp" type="${type||"text"}" value="${esc(v)}" data-chg="cn-put" data-arg="${esc(k+"|"+id+"|"+f)}" aria-label="${esc(l)}" maxlength="${type?300:40}" autocomplete="off">`;
const editRow=(k,o,i,n,fields,del)=>`<div class="irow noic cx-edit${del?" two":""}"><span class="cx-ud"><button type="button" class="ib2" data-act="cn-up" data-arg="${esc(k+"|"+o.id)}" aria-label="Move ${esc(o.l||o.name)} up"${i?"":" disabled"}>${ico("i-up")}</button><button type="button" class="ib2" data-act="cn-down" data-arg="${esc(k+"|"+o.id)}" aria-label="Move ${esc(o.l||o.name)} down"${i<n-1?"":" disabled"}>${ico("i-down")}</button></span><span class="cx-f">${fields}</span>${del?`<button type="button" class="ib2 cx-del" data-act="cn-del" data-arg="${esc(k+"|"+o.id)}" aria-label="Delete ${esc(o.l||o.name)}">${ico("i-trash")}</button>`:""}</div>`;
function pgSites(){const L=LISTS.sites.get(),on=L.filter(s=>s.on).length,ed=editing==="sites";
  return bar("sites",`${on} of ${L.length} on`)+Kit.group("",ed?L.map((s,i)=>editRow("sites",s,i,L.length,box("sites",s.id,"l","Name",s.l)+(s.kind==="indeed"?"":ownSite(s)?box("sites",s.id,"domain","Address of "+s.l,s.domain,"url"):`<small class="sub">${esc(s.domain)}</small>`),ownSite(s))):L.map(s=>Kit.toggle({l:s.l,sub:s.kind==="indeed"?"With the Indeed connector":s.domain,on:!!s.on,act:"cn-site",arg:s.id})).concat(canEdit?Kit.button({l:"Add a website",ico:"i-plus",act:"cn-add",arg:"sites"}):""),
    ed?"The order here is the order in Find jobs.":"Find jobs and the cloud runner look only at sites that are on. All sites except Indeed are searched with Firecrawl.")}
function pgLinks(){const L=LISTS.links.get(),ed=editing==="links",full=L.length>=6;
  return(L.length?bar("links",`${L.length} of 6`):"")+Kit.group("",ed&&L.length?L.map((s,i)=>editRow("links",s,i,L.length,box("links",s.id,"name","Name",s.name)+box("links",s.id,"url","Address of "+s.name,s.url,"url"),true)):L.map(s=>`<a class="irow noic" href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener">${Kit.label({l:s.name,sub:String(s.url).replace(/^https:\/\/(www\.)?|\/$/g,"")})}${ico("i-ext","chev")}</a>`).concat(canEdit?Kit.button({l:"Add a link",ico:"i-plus",act:"cn-add",arg:"links",dis:full}):"",!L.length&&!canEdit?Kit.row({l:"No links yet"}):""),
    full?"That is the most the menu can hold. Delete one to add another.":"They sit at the bottom of the menu, and under More on a phone. They open in a new tab.")}
onAct("cn-edit",b=>{editing=editing===b.dataset.arg?"":b.dataset.arg;again()});
onAct("cn-site",(b,e,v)=>LISTS.sites.put(LISTS.sites.get().map(s=>s.id===b.dataset.arg?{...s,on:v}:s)));
/* a changed name or address in the Edit list */
onAct("cn-put",(b,e,v)=>{const[k,id,f]=b.dataset.arg.split("|"),L=LISTS[k].get(),o=L.find(x=>x.id===id);if(!o)return;v=v.trim();if(!v)return refuse(b,"This can't be empty",o[f]);if(f==="domain"){const r=siteOf(v);if(r.bad)return refuse(b,r.bad,o[f]);if(L.some(x=>x.id!==id&&x.domain===r.v))return refuse(b,"That site is already in the list",o[f]);v=r.v}if(f==="url"){const r=webUrl(v);if(r.bad)return refuse(b,r.bad,o[f]);v=r.v}LISTS[k].put(L.map(x=>x.id===id?{...x,[f]:v}:x)).then(again)});
const move=d=>b=>{const[k,id]=b.dataset.arg.split("|"),L=LISTS[k].get().slice(),i=L.findIndex(x=>x.id===id),j=i+d;if(i<0||j<0||j>=L.length)return;[L[i],L[j]]=[L[j],L[i]];
  LISTS[k].put(L);/* the focus follows the row, so the same key can be pressed again */
  const want=k+"|"+(k==="links"?j:id),b2=[...$("custBody").querySelectorAll('[data-act="cn-up"],[data-act="cn-down"]')].filter(x=>x.dataset.arg===want&&!x.disabled),x=b2.find(y=>y.dataset.act===(d<0?"cn-up":"cn-down"))||b2[0];if(x)x.focus({preventScroll:true})};
onAct("cn-up",move(-1));onAct("cn-down",move(1));
onAct("cn-del",b=>{const[k,id]=b.dataset.arg.split("|"),L=LISTS[k].get(),o=L.find(x=>x.id===id);if(!o)return;LISTS[k].put(L.filter(x=>x.id!==id)).then(ok=>{if(ok)toast((o.l||o.name)+" deleted",()=>LISTS[k].put(L))})});
onAct("cn-add",b=>{const k=b.dataset.arg,site=k==="sites";openSheet({title:site?"Add a website":"Add a link",body:`<form class="cx-form" id="cnAdd" data-k="${k}" novalidate><div><label class="lbl" for="cnUrl">Address</label><input class="inp" id="cnUrl" type="url" inputmode="url" autocapitalize="off" autocorrect="off" maxlength="300" autocomplete="off" autofocus></div><div><label class="lbl" for="cnName">Name</label><input class="inp" id="cnName" maxlength="40" autocomplete="off"></div><p class="err" id="cnErr" role="alert" hidden></p><p class="sub">${site?"ApplyJet searches this site through Firecrawl. It only finds pages that are open to everyone.":"Only addresses that start with https:// work."}</p></form>`,foot:`<button class="btn ghost" type="button" data-act="sheet-x">Cancel</button><button class="btn" type="submit" form="cnAdd">Add</button>`})});
document.addEventListener("submit",async e=>{if(e.target.id!=="cnAdd")return;e.preventDefault();const k=e.target.dataset.k,site=k==="sites",L=LISTS[k].get(),err=$("cnErr"),bad=(m,i)=>{err.textContent=m;err.hidden=false;$(i).focus()};
  const raw=$("cnUrl").value.trim(),r=!raw?{bad:"Type the address first."}:site?siteOf(raw):webUrl(raw);if(r.bad)return bad(r.bad,"cnUrl");if(L.length>=LISTS[k].max)return bad("The list is full. Delete one first.","cnUrl");
  if(L.some(x=>(site?x.domain:x.url)===r.v))return bad(site?"That site is already in the list.":"That link is already in the menu.","cnUrl");
  const host=(site?r.v:new URL(r.v).hostname).replace(/^www\./,"").split("/")[0],own=site&&r.v.split("/")[1],name=$("cnName").value.trim()||cap1(own||host.split(".").slice(-2)[0])||host;let id=(name.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g,"-").replace(/^-+|-+$/g,"")||"site").slice(0,30),n=2;const base=id;while(L.some(x=>x.id===id))id=base+"-"+n++;
  if(await LISTS[k].put([...L,site?{id,l:name,kind:"web",domain:r.v,on:true}:{name,url:r.v}])){closeSheet();toast(name+(site?" added and on":" is in the menu"));const a=$("custBody").querySelector('[data-act="cn-add"]');if(a)a.focus({preventScroll:true})}});

/* ---------- the part itself ---------- */
const TITLE={ai:"AI",apps:"CRM and other apps",sites:"Job sites",links:"Links in the menu","apps.other":"Another website or app"};
const appName=sub=>{const id=sub.slice(5),c=connOf(id),p=presets().find(x=>x.id===id);return c?c.l:p?p.name:"App"};
custPart({id:"connections",l:"Connections",group:4,order:1,ico:"i-plug",tile:"--green",note:"What ApplyJet works with: your AI, your CRM, job sites and other websites.",val:()=>{const n=conns().length;return aiName()+(n?` + ${n}`:"")},
  live:["ai","sources","layout","connections","pipeline"],title:sub=>TITLE[sub]||(sub.startsWith("apps.")?appName(sub):"Connections"),
  render(b,sub){const was=stamp();ajConn.read().then(()=>{if(stamp()!==was&&!testing)again()});if(editing!==sub)editing="";if(!sub.startsWith("apps."))appSay=null;
    if(sub.startsWith("apps."))$("custBackL").textContent="Apps";
    redraw(b,sub==="ai"?pgAI():sub==="apps"?pgApps():sub==="apps.other"?pgOther():sub.startsWith("apps.")?pgApp(sub.slice(5)):sub==="sites"?pgSites():sub==="links"?pgLinks():main())}});
const stamp=()=>ajConn.LIST.map(c=>ajConn.state(c.s)+ajConn.has(c.s)).join();
/* live updates never redraw a page while someone types in it */
const typing=()=>{const a=document.activeElement;return!!a&&a.matches("input:not([type=checkbox]),textarea,select")&&$("custBody").contains(a)};
["aj:ai","aj:rows"].forEach(n=>document.addEventListener(n,()=>{const s=(ui.cust||{}).sub||"";if((n==="aj:ai"?s==="ai"||!s:s.startsWith("apps."))&&!typing())again()}));
/* Back from one app goes to the list of apps, not to the first page */
document.addEventListener("click",e=>{if(!e.target.closest('[data-act="cust-back"]'))return;const c=ui.cust||{};if(c.id!=="connections"||!String(c.sub).startsWith("apps."))return;e.stopPropagation();const was=c.sub;go("apps");const n=document.querySelector(`#custBody [data-cust-sub="${CSS.escape(was)}"]`);if(n)n.focus({preventScroll:true})},true);
})();

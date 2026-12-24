/* ---------- quick resume: a job link or the text of a job ad in, a finished resume out ----------
   qrRun()                                              starts with what is in #qrIn
   quickResume({link,jd,company,role,appId,start})      the same from another screen: opens Resumes with the box filled in, start:true begins at once
   qrRead(link,hint)                                    the text of a job page: {text,source}
   qrSave()                                             saves the result as a resume and puts the job on the dashboard
   qr = the finished resume that isn't saved yet {md,jd,meta:{company,role,title,location,keywords,warn,gaps},score,link,source,letter,app_id,at}.
   It is kept on this device for 3 days and shows as "Not saved" in My resumes (id "_new", see 37_resumes.js). */
let qr=null;
(()=>{
  const KEEP="jh-qr",TYPED="aj-qr-in",STEPS=[["read","Read the job ad"],["keys","Find the keywords"],["write","Write the resume"],["check","Check the score"]];
  const LI=/(^|\.)(linkedin\.com|lnkd\.in)$/i,hostOf=u=>{try{return new URL(u).hostname.replace(/^www\./,"")}catch(e){return""}};
  const str=v=>Array.isArray(v)?v.map(str).filter(Boolean).join(", "):v==null||typeof v==="object"||typeof v==="boolean"?"":String(v).trim();
  const list=v=>(Array.isArray(v)?v:[v]).map(str).filter(Boolean),none=s=>!s||/^(n\/?a|none|unknown|not (given|stated|specified|mentioned|disclosed|found).*|confidential)\.?$/i.test(s);
  /* the build that is going on: {link,jd,source,meta,md,cur,at,state,msg,...}. state: run, ask (a question first), text (paste the text), fail */
  let Q=null;

  /* what is in the box: a link, the text, or both (a long text with a link at its start or end) */
  function parse(raw){raw=String(raw||"").trim();const m=raw.match(/https?:\/\/[^\s<>"')\]]+/i);if(!m)return{link:"",text:raw};
    const link=m[0].replace(/[.,;:!?]+$/,"").replace(/^http:/i,"https:"),rest=raw.replace(m[0]," ").trim(),edge=raw.startsWith(m[0])||raw.endsWith(m[0]);
    return rest.length>=300?{link:edge?link:"",text:rest}:{link,text:"",hint:rest}}

  /* ----- read a job page through the Firecrawl connector ----- */
  const crawl=(tool,args,o)=>mcp.callTool("Firecrawl",tool,{objective:"Read one job ad",...args},o);
  const page=async url=>{const r=await crawl("firecrawl_scrape",{url,formats:["markdown"],onlyMainContent:true},{cache:{staleTime:600000}}),p=r&&r.payload||{};return String(p.markdown||p.data&&p.data.markdown||"")};
  const readable=t=>t.length>400&&resHasJd(t)&&!(t.length<2500&&/captcha|access denied|verify (that )?you are (a )?human|just a moment|enable javascript/i.test(t));
  async function qrRead(link,hint){link=safeUrl(String(link||"").replace(/^http:/i,"https:"));if(!link)throw resFail("no_link");if(!mcp)throw resFail("no_mcp");
    const li=LI.test(hostOf(link));let bad=null;
    if(!li){try{const t=await page(link);if(readable(t))return{text:t,source:""}}catch(e){bad=e}
      if(bad&&/^(needs_reauth|server_not_connected|selection_required|not_in_manifest|blocked_by_policy|not_granted|rate_limited)$/.test(bad.code||""))throw bad}
    /* LinkedIn can't be read by other apps: look for the same job on the company's own site */
    const slug=decodeURIComponent((link.match(/\/jobs\/view\/([^/?#]+)/)||[])[1]||"").replace(/-?\d+$/,""),[a,b]=slug.split("-at-").map(s=>(s||"").replace(/-/g," ").trim());
    const what=a?`"${a}"${b?` "${b}"`:""}`:li?String(hint||"").replace(/\s+/g," ").slice(0,120):"";
    if(!what)throw resFail(li?"linkedin":"blocked");
    const place=pfVal("city").split(",").pop().trim(),r=await crawl("firecrawl_search",{query:[what,"job",place].filter(Boolean).join(" "),limit:6,sources:["web"],lane:"instant"},{cache:false}),d=r&&r.payload||{};
    const hits=(d.data&&d.data.web||d.web||[]).filter(w=>safeUrl(w&&w.url)&&!LI.test(hostOf(w.url)));
    for(const h of hits.slice(0,3)){try{const t=await page(h.url);if(readable(t)&&(!b||t.toLowerCase().includes(b.split(" ")[0].toLowerCase())))return{text:t,source:h.url}}catch(e){}}
    throw resFail(li?"linkedin":"blocked")}
  const readMsg=(e,link)=>{const c=e&&e.code,then=" Open the job, copy its text and paste it here.";
    return c==="linkedin"?"LinkedIn doesn't let other apps read its jobs."+then.replace("its text","the text under About the job"):c==="no_mcp"?"Links can't be opened in this view."+then:c==="blocked"?(hostOf(link)||"This site")+" doesn't let ApplyJet read this page."+then:c==="not_ad"?"That page is not one job ad: it may be a sign-in page or a list of jobs."+then
      :c==="rate_limited"?"Too many pages were read just now. Try again in a minute, or paste the text of the job ad here.":(typeof mcpMsg==="function"?mcpMsg(e||{},"Firecrawl"):"The page couldn't be read.")+" Or paste the text of the job ad here."};

  /* ----- what the box shows ----- */
  function draw(){const out=$("qrOut");if(!out)return;const st=Q&&Q.state,text=st==="text";
    $("qrForm").hidden=!!Q&&!text;$("qrLbl").textContent=text?"Text of the job ad":"Paste a job link or the job text";$("qrGo").textContent=text?"Go on":"Build resume";$("qrNo").hidden=!text;
    if(!Q){out.innerHTML="";return}
    const m=Q.meta||{},co=m.company||Q.company||"",ro=m.role||Q.role||"",btn=(k,l,main)=>`<button type="button" class="btn${main?"":" ghost"}" data-act="qr" data-arg="${k}">${esc(l)}</button>`;
    const now=STEPS.findIndex(s=>s[0]===Q.at),mark=i=>i<now?"done":i>now?"todo":st==="fail"?"fail":"now";
    const steps=`<ol class="qr-steps">${STEPS.map(([k,l],i)=>`<li data-s="${mark(i)}"><span class="mk" aria-hidden="true">${mark(i)==="done"?ico("i-check"):mark(i)==="fail"?ico("i-x"):""}</span><span>${l}<span class="visually-hidden">${{done:": done",now:": working on it",todo:"",fail:": didn't work"}[mark(i)]}</span></span>${i===now&&st==="run"?`<span class="sub num" id="qrInfo">${esc(Q.info||"")}</span>`:""}</li>`).join("")}</ol>`;
    const head=co||ro?`<div class="qr-t"><b>${esc(co||ro)}</b>${co&&ro?`<span class="sub">${esc(ro)}</span>`:""}</div>`:"";
    out.innerHTML=text?`<p class="qr-msg" role="status">${esc(Q.msg)}</p>`:st==="run"?head+steps+`<p class="sub" role="status">${esc(Q.msg||"")}</p><div class="toolbar">${Q.cur?btn("enough","Use it as it is",1):""}${btn("stop","Stop")}</div>`
      :st==="ask"?head+`<p class="qr-msg" role="status">${esc(Q.msg)}</p><div class="toolbar">${Q.asks.map((a,i)=>btn(a[0],a[1],!i)).join("")}${btn("back","Back")}</div>`
      :head+steps+`<p class="err" role="alert">${esc(Q.msg)}</p><div class="toolbar">${Q.asks?Q.asks.map((a,i)=>btn(a[0],a[1],!i)).join(""):btn("again","Try again",1)}${btn("back","Back")}</div>`}
  /* after a tap the box may be much shorter than before: keep the card in sight */
  const see=()=>{const y=$("qrCard").getBoundingClientRect().top;if(viewOn("res")&&tabOf("res")==="list"&&(y<70||y>innerHeight-200))scrollTo({top:Math.max(0,scrollY+y-90),behavior:"instant"})};
  const slow=()=>aiMode()==="paste"?"Follow the steps in the window that opened.":"This takes 1 to 3 minutes. You can use the other screens meanwhile.";

  /* already on the dashboard? One that was sent, or that has a resume, is a question first. Another one is simply linked */
  function known(co,ro,link){const a=findDup(co,ro,link);if(!a)return false;Q.app=a.id;if(Q.ok===a.id)return false;const rz=resOfApp(a);if(!SENT.has(a.status)&&!rz)return false;
    const c=colOf(a);Q.company=co||Q.company||a.company;Q.role=ro||Q.role||a.role;Q.state="ask";Q.rz=rz?rz.id:"";const as=[a.company,a.role].filter(Boolean).join(", "),low=x=>String(x||"").trim().toLowerCase();
    Q.msg=`This job is already on your dashboard${low(as)===low([Q.company,Q.role].filter(Boolean).join(", "))?"":" as "+as}. ${SENT.has(a.status)?`You applied${a.date?" on "+fmt(a.date):""}${a.status==="applied"?"":", now "+c.l}.`:""}${rz?" It has a resume.":""}`;
    Q.asks=[...(rz?[["rz","Open the resume"]]:[]),["app","Open it"],["anyway","Build a new one"]];if(rz)Q.asks[1][1]="Open the application";draw();return true}

  /* the answer about the job ad, with everything the page needs and nothing odd in it */
  function tidy(a,q){a=a&&typeof a==="object"?a:{};const co=str(a.company),ro=str(a.title||a.role);let words=resWords(list(a.keywords)).slice(0,30);
    if(!words.length)words=hound("",q.jd).miss.slice(0,25);
    return{company:(none(co)?q.company||"":co).slice(0,80),role:(none(ro)?q.role||"":ro).slice(0,120),title:(none(ro)?"":ro).slice(0,120),location:none(str(a.location))?"":str(a.location).slice(0,80),keywords:words,
      warn:list(a.hard_rule_hit).filter(x=>!none(x)&&!/^(no|false)$/i.test(x)).slice(0,3),gaps:list(a.gaps).filter(x=>!none(x)).slice(0,4),not_ad:a.is_job_ad===false}}

  async function work(){const q=Q;q.state="run";q.msg="";q.asks=null;
    const got=async p=>{const v=await new Promise((ok,no)=>{q.no=no;Promise.resolve(p).then(ok,no)});if(Q!==q)throw resFail("stale");return v};
    const at=(k,info,msg)=>{q.at=k;q.info=info||"";q.msg=msg||"";draw()},sig=()=>(q.ctl=new AbortController()).signal;
    const count=({text})=>{const el=Q===q&&$("qrInfo");if(el)el.textContent=(q.now?q.now+" · ":"")+String(text||"").split(/\s+/).length+" words"};
    try{
      if(!sample){at(q.jd&&q.at==="read"?"keys":q.at);await got(resWait(()=>!!sample));if(!sample)throw resFail("no_ai")}
      if(!q.jd){at("read");if(known("","",q.link))return;if(!mcp)await got(resWait(()=>!!mcp));const r=await got(qrRead(q.link,q.hint));q.jd=r.text;q.source=r.source}
      if(!q.meta){at("keys","",aiMode()==="paste"?slow():"");
        const m=tidy(await got(resAsk(promptText("jd_analysis",{},{paste:q.jd.slice(0,16000),out:'JSON only, with exactly the keys above and one more: "is_job_ad": true, or false when the text is not one job ad, for example a sign-in page or a list of jobs.'}),{json:true,signal:sig(),title:"1 of 2: read the job ad",why:`${aiName()} finds the company, the role and the words your resume needs.`})),q);
        if(m.not_ad){q.jd="";throw resFail("not_ad")}q.meta=m}
      if(known(q.meta.company,q.meta.role,q.link))return;
      const job={company:q.meta.company,role:q.meta.role,jd:q.jd,keywords:q.meta.keywords};
      if(!q.md){at("write","",slow());q.md=await got(resWrite({...job,signal:sig(),onText:count,title:"2 of 2: write the resume",why:"The answer is your finished resume."}))}
      /* check it, and let Claude repair it at most twice. A new version only counts when it is better */
      const L=resLim(),rate=(md,h=hound(qrCvText(md),q.jd))=>({md,s:h.overall,x:h.miss,fix:resIssues(md,{jd:q.jd,old:""}).filter(i=>/^(never|dash|ai|i|opener)$/.test(i.k)).map(i=>i.l)});
      q.cur=rate(q.md);at("check");
      if(aiMode()==="claude")for(let n=1;n<=2;n++){const c=q.cur,low=c.s<L.aim;if(!low&&!c.fix.length)break;
        q.now=`Score ${c.s}`;at("check",q.now,low?`Working in missing words, round ${n} of 2. You can already use the resume as it is.`:"Rewriting what sounds like AI.");
        let next;try{next=rate(await got(low?resWrite({...job,md:c.md,miss:c.x.slice(0,18),fix:c.fix,signal:sig(),onText:count}):resSound(c.md,c.fix,{signal:sig(),onText:count})))}catch(e){if(Q!==q)return;break}
        if(!(next.s>c.s||(next.s>=c.s-1&&next.fix.length<c.fix.length)))break;q.cur=next}
      done(q)}
    catch(e){if(Q!==q||e&&e.code==="stale")return;const c=e&&e.code;
      if(!q.jd){q.state="text";q.msg=readMsg(e,q.link);$("qrIn").value="";resGrow($("qrIn"));draw();$("qrIn").focus({preventScroll:true});return}
      q.state="fail";q.msg=c==="cancelled"?"You closed the window before the answer was in.":resErr(e);
      if(["no_ai","not_granted","sampling_disabled","capability_disabled"].includes(c)||e&&e.reason==="usage_limit")q.asks=[["again","Try again"],["ai","Choose an AI"]];draw()}}

  function done(q){const m=q.meta,md=q.cur.md;qr={md,jd:q.jd.slice(0,20000),meta:m,score:{overall:q.cur.s},link:q.link,source:q.source||"",app_id:q.app||"",letter:"",at:nowISO()};
    Q=null;store.set(clientKey(TYPED),"");keep();$("qrIn").value="";resGrow($("qrIn"));draw();
    /* it takes the place of the last one, also when that one was still open in Edit */
    if(resSel==="_new")resMode="view";
    if(viewOn("res")&&tabOf("res")==="list"&&resMode==="view")resOpen("_new");else{renderResumes();toast(`The resume for ${m.company||m.role||"this job"} is ready in Resumes`)}}

  function start(o){if(Q&&Q.state==="run"){toast("A resume is being built. Stop it first");return}
    Q={at:"read",link:"",jd:"",...o};store.set(clientKey(TYPED),$("qrIn").value);
    if(qr&&!o.fresh){const m=qr.meta;Q.state="ask";Q.msg=`The resume for ${m.company||m.role||"the last job"} isn't saved yet. A new one takes its place.`;Q.asks=[["see","See it first"],["fresh","Replace it"]];draw();see();return}
    work();see()}
  function qrRun(){const box=$("qrIn"),raw=box.value.trim();if(Q&&Q.state==="text"){const p=parse(raw);if(!resHasJd(p.text||p.hint||"")){Q.msg=p.link?"That is a link again. Paste the text of the job ad here.":"That is too short. Copy the whole job ad and paste it here.";draw();see();box.focus({preventScroll:true});return}Q.jd=p.text||p.hint;Q.link=Q.link||p.link;work();see();return}
    if(!raw){box.focus();return}const p=parse(raw);
    if(!p.link&&!resHasJd(p.text)){Q={state:"text",at:"read",link:"",msg:"That is too short. Paste the whole job ad, or its link."};draw();see();box.focus({preventScroll:true});return}
    start({link:p.link,jd:p.text,hint:p.hint,...given()})}
  /* what another screen already knew about the job; only as long as its link or text is still in the box */
  let hintFor=null;const given=()=>hintFor&&$("qrIn").value===hintFor.v?hintFor.o:{};
  function quickResume(o){o=o||{};if(Q&&Q.state!=="run")Q=null;show("res","list");resClose(true);const box=$("qrIn");box.value=[o.link,o.jd].map(x=>String(x||"").trim()).filter(Boolean).join("\n\n");resGrow(box);
    hintFor={v:box.value,o:{company:o.company||"",role:o.role||"",app:o.appId||"",ok:o.appId||""}};draw();if(o.start&&box.value)qrRun();else setTimeout(()=>{$("qrCard").scrollIntoView({block:"nearest"});box.focus({preventScroll:true})},60)}

  onAct("qr-go",()=>qrRun());
  onAct("qr",b=>{const k=b.dataset.arg;if(!Q)return;
    if(k==="stop"||k==="back"){const q=Q;Q=null;if(q.ctl)try{q.ctl.abort()}catch(e){}const box=$("qrIn");if(!box.value.trim())box.value=store.get(clientKey(TYPED),"")||q.link||"";resGrow(box);draw();see();box.focus({preventScroll:true})}
    else if(k==="enough"){if(Q.no)Q.no(resFail("enough"));if(Q&&Q.ctl)try{Q.ctl.abort()}catch(e){}}
    else if(k==="again")work();
    else if(k==="anyway"){Q.ok=Q.app;work()}
    else if(k==="fresh"){work()}
    else if(k==="see"){Q=null;draw();resOpen("_new")}
    else if(k==="app")openDrawer(Q.app);
    else if(k==="rz"){const id=Q.rz;Q=null;draw();resOpen(id)}
    else if(k==="ai")custGo("connections","ai")});
  /* a whole job ad pasted into the empty box starts at once (Stop puts it back) */
  document.addEventListener("paste",e=>{const b=e.target;if(!b||b.id!=="qrIn"||b.value.trim()||Q||aiMode()==="paste")return;setTimeout(()=>{const p=parse(b.value);if(p.text.length>300&&resHasJd(p.text))qrRun()},150)});
  document.addEventListener("keydown",e=>{if(e.target.id==="qrIn"&&e.key==="Enter"&&(e.ctrlKey||e.metaKey)){e.preventDefault();qrRun()}});
  document.addEventListener("input",e=>{if(e.target.id==="qrIn"){resGrow(e.target);store.set(clientKey(TYPED),e.target.value.slice(0,30000))}});

  /* ----- keep and save the result ----- */
  const keep=()=>{if(qr)store.set(clientKey(KEEP),{qr,at:Date.now()});else try{localStorage.removeItem(clientKey(KEEP))}catch(e){}};
  function load(){const s=store.get(clientKey(KEEP),null),x=s&&s.qr;qr=null;if(x&&x.md&&Date.now()-s.at<3*864e5){const m=x.meta||{};qr={jd:"",letter:"",app_id:"",link:"",...x,meta:{...m,company:str(m.company),role:str(m.role||m.title),keywords:resWords(m.keywords),warn:list(m.warn||m.blockers),gaps:list(m.gaps)}}}
    const t=store.get(clientKey(TYPED),"");if(t&&!$("qrIn").value)$("qrIn").value=t}
  load();
  clientAsk(()=>Q&&Q.state==="run"?"A resume is being built. It stops when you leave.":"");
  onClientLeave(()=>{const q=Q;Q=null;if(q&&q.ctl)try{q.ctl.abort()}catch(e){}});
  onClient(()=>{hintFor=null;$("qrIn").value="";load();resGrow($("qrIn"));draw()});
  const part=s=>String(s||"").normalize("NFKD").replace(/[^A-Za-z0-9 ]+/g," ").trim().split(/\s+/).map(cap1).join("");
  /* a free id in the style of the files in resumes_md: Company_Role_v8, then _2, _3 */
  const freeId=(co,ro)=>{const base=(part(co).slice(0,40)||"Company")+"_"+(part(ro).slice(0,40)||"Role")+"_v8";let id=base,n=2;while(resumes.some(r=>r.id===id))id=base+"_"+n++;return id};
  const from=link=>{const h=hostOf(link);return!h?"":LI.test(h)?"LinkedIn":/indeed\./i.test(h)?"Indeed":/irishjobs\.ie$/i.test(h)?"IrishJobs":/(^|\.)jobs\.ie$/i.test(h)?"Jobs.ie":"Company site"};
  let saving=false;
  async function qrSave(){if(!qr||saving)return false;if(!dbRef){toast("Open ApplyJet on claude.ai, signed in, to save this");return false}if(!canEdit){roMsg();return false}
    const x=qr,m=x.meta,co=m.company.trim(),ro=m.role.trim();if(!co||!ro){resOpen("_new");resNeed(co?"role":"company");return false}
    saving=true;const id=freeId(co,ro),now=nowISO(),r={company:co,role:ro,md:x.md,status:"edited",updated:now,score:resHasJd(x.jd)?hound(qrCvText(x.md),x.jd).overall:null,source_file:`resumes_md/${id}.md`,jd:x.jd,jd_title:m.title||ro,jd_link:x.link||"",keywords:m.keywords.join(", "),letter:x.letter||"",app_id:""};
    const file="resumes/"+resumeFile({id,...r},"resume");
    let app=(x.app_id&&rows.find(a=>a.id===x.app_id))||findDup(co,ro,x.link),msg="";
    try{await dbRef.collection("resumes").doc(id).set(r)}catch(e){saving=false;noteDenied(e);toast("Couldn't save: "+(e.message||e.code||"try again"));return false}
    try{if(app&&SENT.has(app.status))msg="Saved. The application was already sent, so it stays as it is";
      else if(app){const p={resume:file,resume_id:id,updated:now};if(x.jd.length>String(app.jd||"").length)p.jd=x.jd;if(!app.keywords)p.keywords=r.keywords;if(!safeUrl(app.link)&&x.link)p.link=x.link;if(app.status==="shortlisted")Object.assign(p,stagePatch(app,"tailored","Resume written in ApplyJet"));
        await col.doc(app.id).update(p);Object.assign(app,p);msg="Saved with your application"}
      else{const ref=await col.add({company:co,role:ro,location:m.location||"",status:"tailored",source:from(x.link),link:x.link||"",date:null,follow_up:null,resume:file,resume_id:id,jd:x.jd,keywords:r.keywords,notes:"",created:now,updated:now,activity:[{type:"created",from:null,to:"tailored",note:"Resume written in ApplyJet",at:now}]});app={id:ref&&ref.id||""};msg="Saved. The job is on your dashboard now"}
      if(app.id){r.app_id=app.id;await dbRef.collection("resumes").doc(id).update({app_id:app.id})}}
    catch(e){msg="The resume is saved, but the application isn't: "+(e.message||e.code||"try again")}
    saving=false;if(qr===x){resMoved(id);qr=null;keep()}if(!resumes.some(y=>y.id===id))resumes.unshift({id,...r});if(resSel==="_new"||!resSel)resOpen(id,true);else renderResumes();toast(msg);return true}

  /* .../artifact/<id>#quick opens the box: used by the "Copy LinkedIn job" shortcut on the iPhone */
  function qrDeepLink(){if(location.hash==="#quick")quickResume({jd:$("qrIn").value})}
  addEventListener("hashchange",qrDeepLink);setTimeout(qrDeepLink,800);
  document.addEventListener("aj:ai",()=>{if(Q&&Q.state==="fail"&&sample&&Q.asks&&Q.msg===aiOff())work()});
  Object.assign(window,{qrRun,quickResume,qrRead,qrSave,qrDeepLink,qrKeep:keep});
  document.addEventListener("DOMContentLoaded",()=>{resGrow($("qrIn"));draw()})})();

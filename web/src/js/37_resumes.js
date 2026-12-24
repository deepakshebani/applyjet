/* ---------- My resumes: the list, one resume, edit, improve, cover letter ----------
   renderResumes(), renderResDetail()   draw the list and the open resume
   resOpen(id), resClose()              open one ("_new" = the quick resume that isn't saved yet), go back to the list
   askJd(r,then)                        ask for the job ad of a resume, save it with the new score, then go on
   resScoreNow(r,md)                    the score of a text against that job ad, as hound() gives it
   resImprove(r)                        start an improvement; aiRewrite() does it with the wish typed in #resAsk. Nothing is saved before Save
   saveResume(id,md)                    save a new text. Status "edited" tells the cloud to build its own Word file
   resOfApp(application)                the resume that belongs to an application, or null
   Other files may set resSel (the open resume), resMode ("view","edit","ai","letter") and resDraft (null) and then call renderResumes(). */
(()=>{
  const first=resumes,phone=matchMedia("(max-width:860px)"),DR="aj-res-drafts",N="_new";
  const flat=s=>String(s||"").toLowerCase().replace(/[^a-z0-9]+/g,""),same=(a,b)=>!!flat(a)&&flat(a)===flat(b);
  const box=()=>$("resDetail"),off=()=>toast(dbRef?"View only: your account can't change resumes":"Open ApplyJet on claude.ai, signed in, to save changes");
  let find="",backY=0,seen=null,auto=null,pv=store.get("aj-res-pv",""),all=false;
  /* what is going on per resume: the improvement and the letter. They go on when another screen or resume is opened.
     The quick resume has no id of its own yet: what belongs to it carries the time it was made, so the next one starts clean */
  const AI={},LT={},slot=id=>id===N?N+(qr?qr.at:""):id,alive=x=>!!get(x.id)&&slot(x.id)===x.k;let E=null;

  /* ----- which resume, which application, which score ----- */
  const fresh=()=>qr?{id:N,company:qr.meta.company||"",role:qr.meta.role||"",md:qr.md,jd:qr.jd,jd_title:qr.meta.title||"",jd_link:qr.link,keywords:qr.meta.keywords,letter:qr.letter||"",app_id:qr.app_id||"",status:"new",updated:qr.at,warn:qr.meta.warn||[],gaps:qr.meta.gaps||[],source:qr.source||"",location:qr.meta.location||""}:null;
  const get=id=>id===N?fresh():resumes.find(r=>r.id===id)||null;
  const sorted=()=>[...resumes].sort((a,b)=>String(b.updated||"").localeCompare(String(a.updated||""))||String(a.company||"").localeCompare(String(b.company||"")));
  /* a computer always shows one next to the list: the picked one, else the unsaved one, else the one that was the newest */
  const cur=()=>{let r=get(resSel)||(phone.matches?null:fresh()||get(auto));if(!r&&!phone.matches){r=sorted()[0]||null;auto=r&&r.id}return r};
  const host=u=>{try{return new URL(u).hostname.replace(/^www\./,"")}catch(e){return""}};
  function appOf(r){const a=rows.find(x=>x.id===r.app_id)||(r.id!==N&&rows.find(x=>x.resume_id===r.id));if(a||r.app_id==="-")return a||null;
    const l=rows.filter(x=>same(x.company,r.company)&&!x.resume_id);return l.find(x=>same(x.role,r.role))||(l.length===1&&resumes.filter(x=>same(x.company,r.company)).length===1?l[0]:null)}
  const resOfApp=a=>resumes.find(r=>r.id===a.resume_id)||resumes.find(r=>r.app_id===a.id)||resumes.find(r=>!r.app_id&&same(r.company,a.company)&&same(r.role,a.role))||null;
  const jdOf=r=>{if(resHasJd(r.jd))return r.jd;const a=appOf(r);return a&&resHasJd(a.jd)?a.jd:""};
  const sent=r=>{const a=r.id!==N&&appOf(r);return a&&SENT.has(a.status)?a:null};
  const kept=new Map(),rate=(md,jd)=>jd?hound(qrCvText(md),jd):null;
  function scoreOf(r){const jd=jdOf(r);if(!jd)return{n:r.score==null||r.score===""?null:+r.score,s:null,jd};let k=kept.get(r.id);if(!k||k.md!==r.md||k.jd!==jd){k={md:r.md,jd,s:rate(r.md,jd)};kept.set(r.id,k)}return{n:k.s.overall,s:k.s,jd}}
  const plain=md=>qrCvText(md).replace(/^## +/gm,"").replace(/\*\*/g,"").trim(),bold=s=>esc(s).replace(/\*\*(.+?)\*\*/g,"<b>$1</b>");
  const words=t=>String(t||"").split(/\s+/).filter(Boolean).length,name=r=>r.company||r.role||"this resume";

  /* ----- text that isn't saved yet stays on this device: edits, new versions and letters ----- */
  const drafts=()=>store.get(clientKey(DR),{})||{},draft=(id,kind)=>drafts()[slot(id)+"|"+kind]||null;
  function setDraft(id,kind,text){const d=drafts(),k=slot(id)+"|"+kind;if(text==null){if(!d[k])return;delete d[k]}else d[k]={text,at:Date.now()};Object.keys(d).sort((a,b)=>d[b].at-d[a].at).slice(8).forEach(x=>delete d[x]);store.set(clientKey(DR),d)}
  /* another person: their list, their drafts, nothing open. What was being written for the last one stops */
  onClient(()=>{[AI,LT].forEach(M=>Object.keys(M).forEach(k=>{try{const c=M[k]&&M[k].ctl;if(c&&c.abort)c.abort()}catch(e){}delete M[k]}));kept.clear();find="";const q=$("resQ");if(q)q.value="";resSel=null;resMode="view";resDraft=null;auto=seen=E=null;all=false;box()._html=""})
  /* the quick resume was saved and has its own id now: the letter, the new version and typed text move along */
  function resMoved(id){const a=slot(N),d=drafts();[AI,LT].forEach(M=>{if(M[a]){M[id]=Object.assign(M[a],{id,k:id});delete M[a]}});["edit","ai","letter"].forEach(k=>{if(d[a+"|"+k]){d[id+"|"+k]=d[a+"|"+k];delete d[a+"|"+k]}});store.set(clientKey(DR),d)}

  /* ----- save: into the database, or into the unsaved quick resume ----- */
  async function put(id,patch,say,undo){if(id===N){if(!qr)return false;for(const k in patch)if(k==="md"||k==="letter"||k==="jd"||k==="app_id")qr[k]=patch[k];if(patch.jd_title)qr.meta.title=patch.jd_title;qr.score={overall:(rate(qr.md,resHasJd(qr.jd)?qr.jd:"")||{}).overall};qrKeep();renderResumes();if(say)toast(say.replace(/^Saved/,"Kept"));return true}
    const r=get(id);if(!r)return false;if(!dbRef||!canEdit){off();return false}
    const prev=Object.fromEntries(Object.keys(patch).map(k=>[k,r[k]===undefined?null:r[k]])),ref=dbRef.collection("resumes").doc(id),put1=p=>{const x=get(id);if(x)Object.assign(x,p);renderResumes()};
    put1(patch);try{await ref.update(patch);if(say)toast(say,undo===false?null:()=>{put1(prev);ref.update(prev).catch(e=>toast("Couldn't undo: "+(e.message||e.code||"try again")))});return true}
    catch(e){put1(prev);noteDenied(e);toast("Couldn't save: "+(e.message||e.code||"try again"));return false}}
  const textPatch=(r,md)=>{const s=rate(md,jdOf(r));return{md,status:"edited",updated:nowISO(),...(s?{score:s.overall}:{})}};
  async function saveResume(id,md){const r=get(id);return!!r&&put(id,textPatch(r,md),"Saved. The Word file has your changes")}
  /* a resume that was sent stays as it was sent: offer a copy first */
  async function saveText(r,md,then){const a=sent(r);if(!a||r.id===N){if(await saveResume(r.id,md))then(r.id);return}
    if(!dbRef||!canEdit){off();return}
    openSheet({title:"You already sent this resume",body:`<p>It went to ${esc(a.company||r.company||"the employer")}${a.date?" on "+fmt(a.date):""}. Keep that one as it was sent, and save your changes as a new resume?</p>`,foot:`<button type="button" class="btn ghost" data-act="res-over">Change the sent one</button><button type="button" class="btn" data-act="res-copyas" autofocus>Save as a new one</button>`});
    onAct("res-over",async()=>{closeSheet();if(await saveResume(r.id,md))then(r.id)});
    onAct("res-copyas",async()=>{closeSheet();const base=r.id.replace(/_\d+$/,"");let n=2,id;do id=base+"_"+n++;while(resumes.some(x=>x.id===id));
      const{id:_,...rest}=r,doc=Object.fromEntries(Object.entries({...rest,...textPatch(r,md),source_file:`resumes_md/${id}.md`,app_id:"-"}).filter(([,v])=>v!==undefined));
      try{await dbRef.collection("resumes").doc(id).set(doc);if(!get(id))resumes.unshift({id,...doc});then(id);toast("Saved as a new resume. The one you sent stays as it was")}catch(e){noteDenied(e);toast("Couldn't save: "+(e.message||e.code||"try again"))}})}

  /* ---------- the list ---------- */
  const row=r=>{const n=scoreOf(r).n,st=r.id===N?["Not saved","orange"]:r.status==="edited"?["Edited","blue"]:r.status==="draft"?["Draft","gray"]:null,c=cur(),day=r.updated?fmt(r.updated):"";
    return`<li><button type="button" class="rrow" data-act="res-open" data-arg="${esc(r.id)}"${c&&c.id===r.id?' aria-current="true"':""}>${avatar(r.company||r.role||"?",1)}<span class="g"><span class="t">${esc(r.company||r.role||r.id)}</span><span class="s">${esc(r.company?r.role||"":"")}</span></span><span class="e">${n==null?"":`<b class="num" data-c="${resColor(n)}"><span class="visually-hidden">ATS score </span>${esc(n)}</b>`}<span class="s"${st?` data-c="${st[1]}"`:""}>${st?st[0]+(r.id===N||!day?"":" "+day):day}</span></span></button></li>`};
  function drawList(){const ul=$("resList");if(!ul)return;const f=fresh(),n=$("resNew");n.hidden=!f;redraw(n,f?row(f):"");
    if(resumes===first&&!resumes.length){if(window.ajDbState==="none")ul.innerHTML=`<li class="empty">Open ApplyJet on claude.ai, signed in, to see your resumes.</li>`;$("resFind").hidden=true;return}
    const q=find.trim().toLowerCase(),l=sorted().filter(r=>!q||[r.company,r.role,r.id].join(" ").toLowerCase().includes(q));$("resFind").hidden=resumes.length<6;
    $("resCount").textContent=q?`${l.length} of ${resumes.length}`:`${resumes.length} resumes`;
    redraw(ul,l.length?more.take("resl",l,12,drawList).map(row).join("")+more.li("resl"):`<li class="empty">${resumes.length?"No resume matches this.":"No resumes yet. Paste a job link above and your first one is written for you."}</li>`)}
  function renderResumes(){if(!viewOn("res"))return;
    /* opened from another screen: show the resume, not the other tab */
    if(resSel&&resSel!==seen&&tabOf("res")!=="list")setTab("res","list",true);seen=resSel;drawList();renderResDetail()}

  /* ---------- one resume ---------- */
  function renderResDetail(){const b=box();if(!b||!viewOn("res"))return;const r=cur();$("v-res").classList.toggle("res-on",tabOf("res")==="list"&&!!(resSel&&get(resSel)));
    if(!r){b._on="";b._html="";b.innerHTML=resumes!==first&&!resumes.length?`<div class="card empty">Your resumes open here.</div>`:"";return}
    if(!canEdit&&(resMode==="edit"||resMode==="ai"||resMode==="letter")&&!typed()&&!draft(r.id,resMode)&&!(resMode==="letter"&&r.letter))resMode="view";
    ({edit:drawEdit,ai:drawAi,letter:drawLetter}[resMode]||drawView)(r)}
  /* draw again only when something changed, and keep the preview (building the Word page takes a moment) */
  function paint(on,html,md){const b=box(),old=$("resPv"),sig=html.replace(/"k\d+"/g,"");if(b._on!==on||b._html!==sig){if(b._on===on)redraw(b,html);else b.innerHTML=html;b._on=on;b._html=sig;const now=$("resPv");if(old&&now&&old._k)now.replaceWith(old)}if(md!=null)preview(md)}
  const pvMode=()=>pv||(phone.matches?"text":"page");
  const pvCard=t=>`<section class="card rd-pv"><div class="ch"><h3>${t||"Preview"}</h3><div class="seg ios" role="group" aria-label="How to show it">${[["text","Text"],["page","Word page"]].map(([k,l])=>`<button type="button" data-act="res-pv" data-arg="${k}" aria-pressed="${pvMode()===k}">${l}</button>`).join("")}</div></div><div id="resPv"></div></section>`;
  function preview(md){const el=$("resPv");if(!el)return;const m=pvMode(),r=cur(),k=[m,md,JSON.stringify(FMT.look(r)),pfLine()].join("|");if(el._k===k)return;el._k=k;el._fitW=0;el.className=m==="page"?"wordview":"";el.innerHTML=`<div class="rv">${mdPreview(qrCvText(md),"resume",r)}</div>`;if(m==="page")wordPreview(md,el,{r})}

  const back=l=>`<button type="button" class="backbtn${l?"":" rd-home"}" data-act="res-back">${ico("i-back")}${l||"Resumes"}</button>`;
  const big=(n,l)=>`<div class="rd-s" data-c="${resColor(n)}"><b class="num">${n==null?"?":esc(n)}</b><span>${l||"ATS score"}</span></div>`;
  const tile=(k,ic,l,x)=>`<button type="button" class="rd-act${x||""}" data-act="${k}">${ico(ic)}<span>${l}</span></button>`;
  const notesOf=md=>(String(md||"").split(/^## Key Optimizations Summary.*$/m)[1]||"").split("\n").map(l=>l.replace(/^[-*]\s*/,"").trim()).filter(Boolean);

  function drawView(r){const n=r.id===N,{n:score,s,jd}=scoreOf(r),a=appOf(r),gone=sent(r),d=["edit","ai","letter"].map(k=>[k,draft(r.id,k)]).find(([k,x])=>x&&x.text.trim()!==String((k==="letter"?r.letter:r.md)||"").trim());
    const st=n?"Not saved yet":r.status==="edited"?"Edited":r.status==="draft"?"Draft":"",p=resPages(r.md,r);
    const info=[st&&r.updated&&!n?st+" "+fmt(r.updated):st||(r.updated?fmt(r.updated):""),r.md?`about ${p} page${p===1?"":"s"}`:""].filter(Boolean).join(" · ");
    const head=n?`<div class="rd-h"><div class="rd-t"><h2>New resume</h2><p class="sub">${esc(info)}${r.source?" · job ad read on "+esc(host(r.source)):""}</p></div>${big(score)}</div>${Kit.group("",[Kit.text({l:"Company",act:"res-co",arg:"company",val:r.company,max:80}),Kit.text({l:"Role",act:"res-co",arg:"role",val:r.role,max:120})])}<div class="err" id="resNeed" role="alert" hidden></div>${canEdit&&dbRef?`<button type="button" class="btn rd-save" data-act="res-keep">Save with the application</button>`:`<p class="sub">${dbRef?"View only: you can download it, but not save it here.":"Open ApplyJet on claude.ai, signed in, to save it."}</p>`}`
      :`<div class="rd-h"><div class="rd-t"><h2>${esc(r.company||r.role||r.id)}</h2>${r.company&&r.role?`<p>${esc(r.role)}</p>`:""}<p class="sub">${esc(info)}</p></div>${score==null?"":big(score)}</div>`;
    const wait=d?`<div class="rd-wait"><span>Not saved yet: ${{ai:"the new version",edit:"your changes",letter:"the letter"}[d[0]]} of ${esc(new Date(d[1].at).toLocaleString("en-IE",{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"}))}</span><div class="rd-btns"><button type="button" class="btn sm" data-act="res-mode" data-arg="${d[0]}">Go on</button><button type="button" class="btn ghost sm" data-act="res-drop" data-arg="${d[0]}">Discard</button></div></div>`:"";
    const k0=slot(r.id),busy=[AI[k0]&&AI[k0].run&&"ai",LT[k0]&&LT[k0].run&&"letter"].filter(Boolean).map(k=>`<div class="rd-wait"><span>${k==="ai"?"The new version":"The letter"} is being written</span><button type="button" class="btn ghost sm" data-act="res-mode" data-arg="${k}">Show</button></div>`).join("");
    const acts=`<div class="rd-acts" role="group" aria-label="Actions">${tile("res-word","i-dl","Word file",n?"":" pri")}${canEdit?tile("res-edit","i-edit","Edit")+tile("res-ai","i-spark","Improve"):""}${canEdit||r.letter?tile("res-letter","i-mail","Letter",r.letter?" has":""):""}${tile("res-more","i-more","More")}</div>`;
    const link=a?`<button type="button" class="irow inav noic rd-app" data-act="res-app" data-arg="${esc(a.id)}"><span class="lab">Application<small>${esc(gone?"Sent"+(a.date?" on "+fmt(a.date):"")+". This resume stays as it was sent":same(a.role,r.role)?"":a.role||"")}</small></span>${pillOf(a)}${ico("i-chev","chev")}</button>`
      :canEdit&&!n?`<button type="button" class="irow ibtn noic rd-app" data-act="res-link">${ico("i-link")}<span>Link to an application</span></button>`:"";
    const notes=[...(r.warn||[]).map(x=>["red",x]),...(r.gaps||[]).map(x=>["gray",x]),...(n?notesOf(r.md).map(x=>["gray",x]):[])];
    const before=notes.length?`<section class="card"><h3>Before you apply</h3><ul class="rd-notes">${notes.map(([c,x])=>`<li data-c="${c}">${bold(x)}</li>`).join("")}</ul></section>`:"";
    const old=!n?notesOf(r.md):[],more1=old.length?`<details class="more-d"><summary>Notes for you (${old.length})</summary><ul class="rd-notes">${old.map(x=>`<li>${bold(x)}</li>`).join("")}</ul></details>`:"";
    paint("view|"+r.id,`${back()}${head}${wait}${busy}${acts}${link?`<div class="grp-b">${link}</div>`:""}${before}${missCard(r,s,jd,gone)}${pvCard()}${more1}`,r.md)}

  /* what is missing: the words of the job ad that aren't in the resume, and what to look at */
  function missList(r,s){const have=new Set();return[...(s?s.miss:[]),...resKeys(r.md,r.keywords).miss].filter(w=>{const k=flat(w);if(have.has(k))return false;have.add(k);return true})}
  function missCard(r,s,jd,gone){if(!s)return canEdit||r.id===N?`<section class="card"><h3>What is missing</h3><p class="sub">Add the job ad to see the ATS score and the words that are missing.</p><button type="button" class="btn ghost rd-one" data-act="res-jd">Add the job ad</button></section>`:"";
    const L=resLim(),k=resKeys(r.md,r.keywords),l=missList(r,s),is=gone?[]:resIssues(r.md,{r,jd,old:r.id===N?"":undefined}),much=l.length>12,shown=all||!much?l:l.slice(0,10);
    const nums=[s.tech[1]&&`Technical ${s.tech[0]} of ${s.tech[1]}`,s.ab[1]&&`Soft skills ${s.ab[0]} of ${s.ab[1]}`,k.n&&`<span${k.pct<L.keywords?' data-c="orange"':""}>Keywords ${k.got} of ${k.n}</span>`,s.title&&(s.titleHit?"Job title found":`<span data-c="orange">Job title "${esc(s.title)}" missing</span>`),s.degree?"":`<span data-c="orange">Degree missing</span>`].filter(Boolean).join(" · ");
    return`<section class="card rd-miss"><div class="ch"><h3>What is missing</h3><span class="sub">Aim ${L.aim}, at least ${L.ats}</span></div>${l.length?`<div class="rd-chips">${shown.map(w=>`<span class="rd-chip">${esc(w)}</span>`).join("")}${much?`<button type="button" class="btn ghost sm" data-act="res-all">${all?"Show less":"Show all "+l.length}</button>`:""}</div><p class="sub">Words from the job ad. Add one only when it is true for you.</p>`:`<p>No important word is missing.</p>`}<p class="sub rd-nums">${nums}</p>${issueRows(is,canEdit)}</section>`}
  const issueRows=(is,go)=>is.length?`<div class="rd-iss">${is.map((x,i)=>go?`<button type="button" class="rd-is" data-act="res-fix" data-arg="${i}" data-c="${x.bad?"red":"orange"}">${ico("i-info")}<span>${esc(x.l)}</span>${ico("i-chev","chev")}</button>`:`<div class="rd-is" data-c="${x.bad?"red":"orange"}">${ico("i-info")}<span>${esc(x.l)}</span></div>`).join("")}</div>`:"";

  /* ---------- open, close, and never lose typed text ---------- */
  const typed=()=>{const t=resMode==="edit"&&E&&$("resText"),l=resMode==="letter"&&$("resLet");return t?t.value!==E.base:l?l.value.trim()!==String((get(l.dataset.id)||{}).letter||"").trim():false};
  function leave(then){if(!typed()){if(resMode==="edit"&&E)setDraft(E.id,"edit",null);then();return}
    openSheet({title:"Save your changes?",body:`<p>You changed the ${resMode==="letter"?"letter":"text"} and didn't save it yet.</p>`,foot:`<button type="button" class="btn ghost" data-act="res-lose">Don't save</button><button type="button" class="btn" data-act="res-save2" autofocus>Save</button>`});
    const m=resMode,id=m==="edit"?E.id:$("resLet").dataset.id;
    onAct("res-lose",()=>{closeSheet();setDraft(id,m,null);if(m==="letter"&&LT[slot(id)])LT[slot(id)].text=null;then()});
    onAct("res-save2",()=>{closeSheet();m==="edit"?saveEdit(then):saveLetter(then)})}
  const calm=()=>{resMode="view";resDraft=null;E=null};
  function resOpen(id,stay){const go=()=>{const was=resSel;if(phone.matches&&!resSel)backY=scrollY;calm();resSel=id;all=false;if(was!==id)kept.delete(id);
      if(!viewOn("res"))show("res","list");renderResumes();if(stay)return;if(phone.matches)scrollTo({top:0,behavior:"instant"});else{const t=box().getBoundingClientRect().top;if(t<0)scrollTo({top:scrollY+t-90,behavior:"instant"})}};
    if(id===resSel&&resMode!=="view"&&!typed()){go();return}leave(go)}
  function resClose(quiet){if(quiet){if(phone.matches&&resSel){if(resMode==="edit")live();else if(resMode==="letter")letLive();calm();resSel=null;renderResumes()}return}
    leave(()=>{calm();if(phone.matches){resSel=null;renderResumes();scrollTo({top:backY,behavior:"instant"})}else renderResumes()})}
  const mode=m=>{const r=cur();if(!r)return;if(phone.matches&&!resSel)backY=scrollY;resSel=r.id;resDraft=null;E=null;resMode=m;renderResumes();const t=box().getBoundingClientRect().top;if(phone.matches)scrollTo({top:0,behavior:"instant"});else if(t<0)scrollTo({top:scrollY+t-90,behavior:"instant"})};
  onAct("res-open",b=>{if(b.dataset.arg===resSel&&resMode==="view"&&!phone.matches)return;resOpen(b.dataset.arg)});
  onAct("res-back",()=>{if(resMode==="view")resClose();else leave(()=>{calm();renderResumes();if(phone.matches)scrollTo({top:0,behavior:"instant"})})});
  onAct("res-mode",b=>mode(b.dataset.arg));
  onAct("res-drop",b=>{const r=cur(),k=b.dataset.arg,d=draft(r.id,k),x=(k==="ai"?AI:LT)[slot(r.id)];setDraft(r.id,k,null);if(x)x.out=x.text=null;renderResumes();toast("Discarded",()=>{setDraft(r.id,k,d.text);renderResumes()})});
  onAct("res-pv",b=>{pv=b.dataset.arg;store.set("aj-res-pv",pv);b.parentNode.querySelectorAll("button").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));box()._html="";const r=cur(),x=resMode==="ai"&&r&&AI[slot(r.id)];preview(x&&x.out?x.out.md:(r||{}).md)});
  onAct("res-all",()=>{all=!all;renderResDetail()});
  /* tapping Resumes in the menu while a resume is open on a phone goes back to the list, like in iPhone apps */
  document.addEventListener("click",e=>{if(!phone.matches||!resSel||!viewOn("res"))return;const n=e.target.closest('#bnav [data-v="res"],#moreList [data-v="res"]');if(!n)return;if(typed()){e.stopPropagation();e.preventDefault()}resClose()},true);

  /* ---------- actions ---------- */
  onAct("res-word",async b=>{const r=cur();if(!r)return;b.disabled=true;try{await needDocx()}catch(e){}await downloadResume(r,r.md);b.disabled=false});
  onAct("res-edit",()=>mode("edit"));onAct("res-ai",()=>mode("ai"));onAct("res-letter",()=>mode("letter"));
  onAct("res-app",b=>openDrawer(b.dataset.arg));
  onAct("res-jd",()=>askJd(cur()));
  onAct("res-keep",()=>qrSave());
  onAct("res-link",()=>linkSheet(cur()));
  onAct("res-fix",b=>{const r=cur(),x=resIssues(r.md,{r,jd:jdOf(r),old:r.id===N?"":undefined})[+b.dataset.arg];mode("edit");if(x&&x.at>=0)jump($("resText"),x.at,x.len)});
  document.addEventListener("input",e=>{const t=e.target;if(t.dataset&&t.dataset.chg==="res-co"&&qr){qr.meta[t.dataset.arg]=t.value.trim();qrKeep();const er=$("resNeed");if(er)er.hidden=true}});
  onAct("res-co",()=>drawList());
  function resNeed(k){const er=$("resNeed"),i=box().querySelector(`[data-chg="res-co"][data-arg="${k}"]`);if(er){er.textContent=k==="company"?"Add the company first.":"Add the role first.";er.hidden=false}if(i)i.focus()}

  onAct("res-more",()=>{const r=cur(),n=r.id===N,a=appOf(r),url=safeUrl(r.jd_link)||safeUrl(a&&a.link);
    const rows1=[canEdit&&Kit.nav({l:"Score again",sub:"Check or replace the job ad",act:"res-jd",ico:"i-gauge",tile:"--green"}),canEdit&&Kit.nav({l:a?"Link to another application":"Link to an application",act:"res-link",ico:"i-link",tile:"--blue"}),
      Kit.nav({l:"Copy the text",act:"res-copy",ico:"i-copy",tile:"--gray"}),url&&`<a class="irow" href="${esc(url)}" target="_blank" rel="noopener">${Kit.icon({ico:"i-ext",tile:"--indigo"})}<span class="lab">Open the job ad</span>${ico("i-chev","chev")}</a>`];
    const rows2=[Kit.nav({l:"Look of the Word file",act:"res-cust",arg:"resume",ico:"i-doc",tile:"--orange"}),Kit.nav({l:"The prompt behind it",act:"res-cust",arg:"prompts",ico:"i-edit",tile:"--purple"})];
    openSheet({title:n?"New resume":name(r),body:Kit.group("",rows1)+Kit.group("",rows2)+(canEdit||n?Kit.group("",[Kit.button({l:n?"Discard this resume":"Delete this resume",act:"res-del",bad:true})]):"")})});
  onAct("res-cust",b=>{closeSheet();b.dataset.arg==="resume"?custGo("resume"):custGo("prompts","resume")});
  onAct("res-copy",async()=>{const r=cur();closeSheet();await copyText(plain(r.md),"Text copied")});
  onAct("res-del",async b=>{if(!tap2(b,b.textContent.includes("Discard")?"Tap again to discard":"Tap again to delete"))return;const r=cur();closeSheet();
    const out=()=>{calm();resSel=null;renderResumes();if(phone.matches)scrollTo({top:backY,behavior:"instant"})};
    if(r.id===N){const x=qr;qr=null;qrKeep();out();toast("Discarded",()=>{qr=x;qrKeep();renderResumes()});return}
    if(!dbRef||!canEdit){off();return}const{id,...doc}=r,ref=dbRef.collection("resumes").doc(id);
    try{await ref.delete();resumes=resumes.filter(x=>x.id!==id);out();toast(`Deleted the resume for ${name(r)}`,()=>{const d=Object.fromEntries(Object.entries(doc).filter(([,v])=>v!==undefined));if(!get(id))resumes=[...resumes,{id,...d}];renderResumes();ref.set(d).catch(e=>toast("Couldn't undo: "+(e.message||e.code||"try again")))})}
    catch(e){noteDenied(e);toast("Couldn't delete: "+(e.message||e.code||"try again"))}});

  /* ----- the job ad of a resume, and its score ----- */
  function askJd(r,then){if(!r)return;openSheet({title:r.jd?"Score again":"The job ad",body:`<p class="sub">The resume is scored against this text, the same way as on the computer.</p><div><label class="lbl" for="resJd">Text of the job ad, or its link</label><textarea class="inp" id="resJd" rows="5" autofocus>${esc(jdOf(r))}</textarea></div><div class="err" id="resJdE" role="alert" hidden></div>`,foot:`<button type="button" class="btn ghost" data-act="sheet-x">Cancel</button><button type="button" class="btn" data-act="res-jdok">Score it</button>`});resGrow($("resJd"));
    onAct("res-jdok",async b=>{const t=$("resJd"),er=$("resJdE"),bad=m=>{er.textContent=m;er.hidden=false;t.focus()};let v=t.value.trim();
      if(/^https?:\/\/\S+$/i.test(v)){b.disabled=true;er.hidden=true;b.textContent="Reading the page…";try{const link=v;v=(await qrRead(link)).text;t.value=v}catch(e){v="";bad("This link can't be read from here. Open the job, copy its text and paste it.")}b.disabled=false;b.textContent="Score it";if(!v||!$("resJd"))return}
      if(!resHasJd(v))return bad("That is too short to score. Paste the whole job ad.");
      v=v.slice(0,20000);const s=rate(r.md,v);closeSheet();r.jd=v;if(!then||canEdit&&dbRef||r.id===N)await put(r.id,{jd:v,score:s.overall},then?"":"Saved. ATS score "+s.overall,false);if(then)then(get(r.id)||r)})}
  function resScoreNow(r,md){const s=hound(qrCvText(md==null?r.md:md),jdOf(r)||r.jd||"");renderResumes();return s}

  /* ----- link to an application ----- */
  function linkSheet(r){let q="";const a0=appOf(r);
    const drawL=()=>{const b=$("resLl");if(!b)return;const l=rows.filter(a=>!q||[a.company,a.role].join(" ").toLowerCase().includes(q)).sort((a,b)=>same(b.company,r.company)-same(a.company,r.company)||String(b.date||b.created||"").localeCompare(String(a.date||a.created||"")));
      redraw(b,(a0&&!q?`<button type="button" class="irow ibtn noic" data-act="res-linkto" data-arg=""><span>Take the link away</span></button>`:"")+(l.length?more.take("resln",l,8,drawL).map(a=>`<button type="button" class="irow noic" data-act="res-linkto" data-arg="${esc(a.id)}"${a0&&a.id===a0.id?' aria-current="true"':""}><span class="lab">${esc(a.company||"")}<small>${esc(a.role||"")}</small></span>${pillOf(a)}</button>`).join("")+more.foot("resln"):`<p class="empty">${rows.length?"No application matches this.":"No applications yet."}</p>`))};
    more.reset("resln");openSheet({title:"Link to an application",body:`<label class="ressearch"><span class="visually-hidden">Search applications</span>${ico("i-search")}<input type="search" id="resLq" autocomplete="off" autofocus></label><div class="grp-b rd-links" id="resLl"></div>`});drawL();
    $("resLq").addEventListener("input",e=>{q=e.target.value.trim().toLowerCase();more.reset("resln");drawL()});
    onAct("res-linkto",async b=>{const a=rows.find(x=>x.id===b.dataset.arg)||null;closeSheet();if(r.id===N){qr.app_id=a?a.id:"-";qrKeep();renderResumes();toast(a?"Linked. Save keeps it":"The link is gone");return}
      if(!dbRef||!canEdit){off();return}
      const jobs=[["resumes",r.id,{app_id:a?a.id:"-"}]];if(a0&&(!a||a0.id!==a.id)&&a0.resume_id===r.id)jobs.push(["applications",a0.id,{resume_id:null}]);
      if(a)jobs.push(["applications",a.id,{resume_id:r.id,...(!SENT.has(a.status)&&!a.resume?{resume:"resumes/"+resumeFile(r,"resume")}:{})}]);
      const find1=(c,id)=>(c==="resumes"?resumes:rows).find(x=>x.id===id)||{},prev=jobs.map(([c,id,p])=>[c,id,Object.fromEntries(Object.keys(p).map(k=>[k,find1(c,id)[k]===undefined?null:find1(c,id)[k]]))]);
      const run=async l=>{for(const[c,id,p]of l){await dbRef.collection(c).doc(id).update(p);Object.assign(find1(c,id),p)}renderResumes()};
      try{await run(jobs);toast(a?`Linked to ${a.company||"the application"}`:"The link is gone",()=>run(prev).catch(e=>toast("Couldn't undo: "+(e.message||e.code||"try again"))))}catch(e){noteDenied(e);renderResumes();toast("Couldn't save: "+(e.message||e.code||"try again"))}})}

  /* ---------- edit ---------- */
  function drawEdit(r){const b=box(),on="edit|"+r.id;if(b._on===on&&$("resText")&&E){const w=$("resWarn"),moved=(r.md||"")!==E.base;if(w&&w.hidden===moved)w.hidden=!moved;return}
    const d=draft(r.id,"edit");E={id:r.id,base:r.md||""};const text=resDraft!=null?resDraft:d?d.text:E.base;
    b.innerHTML=`<div class="rd-t"><h2>Edit ${esc(name(r))}</h2><p class="sub">## starts a section, **two stars** make a job title or bold text, a line with - is a bullet.</p></div><p class="rd-wait" id="resWarn" hidden>This resume was changed somewhere else while you were typing. Saving replaces that version.</p>
      <label class="visually-hidden" for="resText">Text of the resume</label><textarea class="inp rd-text" id="resText" spellcheck="true" rows="20">${esc(text)}</textarea>
      <div class="rd-bar"><div class="rd-live"><span class="sub num" id="resLive" role="status"></span><button type="button" class="btn ghost sm" id="resFix" data-act="res-check" hidden></button></div><div class="rd-btns"><button type="button" class="btn ghost" data-act="res-cancel">Cancel</button><button type="button" class="btn" data-act="res-save">Save</button></div></div>`;
    b._on=on;b._html="";resGrow($("resText"));live()}
  let liveT=0;
  function live(){const t=$("resText");if(!t||!E)return;const r=get(E.id)||{},jd=r.id?jdOf(r):"",md=t.value,s=rate(md,jd),p=resPages(md,r),L=resLim();E.is=resIssues(md,{r,jd,old:E.id===N?"":E.base});
    $("resLive").innerHTML=`<span${p>L.pages?' data-c="red"':""}>about ${p} page${p===1?"":"s"}</span>${s?`<span data-c="${resColor(s.overall)}">score ${s.overall}</span>`:""}`;
    const f=$("resFix");f.hidden=!E.is.length;f.textContent=`${E.is.length} to check`;setDraft(E.id,"edit",md===E.base?null:md)}
  document.addEventListener("input",e=>{if(e.target.id==="resJd")resGrow(e.target);if(e.target.id==="resText"){resGrow(e.target);clearTimeout(liveT);liveT=setTimeout(live,300)}});
  document.addEventListener("keydown",e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="s"&&(e.target.id==="resText"||e.target.id==="resLet")){e.preventDefault();e.target.id==="resText"?saveEdit():saveLetter()}});
  /* the browser never asks before a page closes here, so keep the last words too */
  addEventListener("pagehide",()=>{if(resMode==="edit"&&E&&$("resText"))live()});
  onAct("res-check",()=>{live();openSheet({title:"To check",body:`<p class="sub">Tap one to go to that place in the text.</p>`+issueRows(E.is,true).replace(/res-fix/g,"res-jump")})});
  onAct("res-jump",b=>{const x=E.is[+b.dataset.arg];closeSheet();if(x)setTimeout(()=>jump($("resText"),Math.max(0,x.at),x.len),30)});
  function jump(t,at,len){if(!t)return;t.focus({preventScroll:true});t.setSelectionRange(at,at+(len||0));const c=getComputedStyle(t),m=document.createElement("div");
    m.style.cssText=`position:absolute;visibility:hidden;white-space:pre-wrap;overflow-wrap:break-word;box-sizing:border-box;width:${t.clientWidth}px;padding:${c.padding};font:${c.font};letter-spacing:${c.letterSpacing}`;m.textContent=t.value.slice(0,at)+"x";document.body.appendChild(m);const y=m.offsetHeight;m.remove();
    scrollTo({top:Math.max(0,t.getBoundingClientRect().top+scrollY+y-innerHeight*.4),behavior:"instant"})}
  function saveEdit(then){const t=$("resText"),r=E&&get(E.id);if(!t||!r)return;const md=t.value.trim();if(!md){toast("The text is empty");return}
    const end=id=>{clearTimeout(liveT);setDraft(r.id,"edit",null);calm();resSel=id;renderResumes();if(then)then();else if(phone.matches)scrollTo({top:0,behavior:"instant"})};
    if(md===E.base.trim()){end(r.id);return}saveText(r,md,end)}
  onAct("res-save",()=>saveEdit());
  onAct("res-cancel",()=>leave(()=>{calm();renderResumes()}));

  /* ---------- improve with AI: choose, wait, compare, then save ---------- */
  const styles=()=>(typeof inspo!=="undefined"?inspo:[]).map(d=>({id:d.id,l:[d.company,d.role].filter(Boolean).join(", "),t:insStyle(d)})).filter(x=>x.t);
  const aiOf=r=>{const k=slot(r.id),old=AI[k],jd=jdOf(r);if(old&&(old.run||old.out||(old.md===r.md&&old.jd===jd)))return old;const s=scoreOf(r).s,d=draft(r.id,"ai"),x=AI[k]={...(old||{}),id:r.id,k,md:r.md,jd,miss:missList(r,s).slice(0,24),off:new Set(old?old.off:[]),ask:old?old.ask:"",style:old?old.style:"",fix:true,run:false,err:"",out:null};
    if(d)x.out=judge(r,d.text);return x};
  const judge=(r,md)=>({md,s:rate(md,jdOf(r)),is:resIssues(md,{r,jd:jdOf(r),old:r.md})});
  const mend=r=>resIssues(r.md,{r,jd:jdOf(r)}).filter(i=>/^(never|dash|ai|i|opener|long)$/.test(i.k));
  function drawAi(r){const x=aiOf(r),jd=jdOf(r),before=scoreOf(r),on="ai|"+r.id,top=`${back("Back")}<div class="rd-t"><h2>Improve ${esc(name(r))}</h2></div>`;
    if(x.run){paint(on,`${top}<section class="card"><ul class="qr-steps"><li data-s="now"><span class="mk" aria-hidden="true"></span><span>Writing the new version</span><span class="sub num" id="resInfo"></span></li></ul><p class="sub" role="status">${aiMode()==="paste"?"Follow the steps in the window that opened.":"This takes 1 to 3 minutes. You can use the other screens meanwhile."}</p><button type="button" class="btn ghost rd-one" data-act="res-stop">Stop</button></section>`);return}
    if(x.out){const o=x.out,n=o.s&&o.s.overall,m=before.n,had=missList(r,before.s),now=new Set(missList({...r,md:o.md},o.s).map(flat)),got=had.filter(w=>!now.has(flat(w))),ch=changes(r.md,o.md),num=o.is.filter(i=>/^(num|never|ai|dash|long|sections)$/.test(i.k));
      paint(on,`${top}<section class="card"><div class="rd-cmp">${n==null?`<p>The new version is ready.</p>`:`${big(m,"before")}${ico("i-chev")}${big(n,"after")}<p>${n>m?"Better by "+(n-m)+".":n===m?"The score stays the same.":"The score is lower. Keep the old one, or try again."}</p>`}</div>${got.length?`<p class="sub">New in it: ${esc(got.slice(0,14).join(", "))}${got.length>14?" and "+(got.length-14)+" more":""}</p>`:""}${issueRows(num,false)}
        <div class="rd-btns"><button type="button" class="btn ghost" data-act="res-aino">Discard</button><button type="button" class="btn ghost" data-act="res-aiagain">Try again</button><button type="button" class="btn" data-act="res-aiok">Save</button></div>
        ${ch.length?`<details class="more-d"><summary>What changed (${ch.length})</summary><div class="rd-diff">${ch.map(([t,l])=>`<p data-d="${t}"><span class="visually-hidden">${t==="-"?"Before: ":"Now: "}</span>${bold(l)}</p>`).join("")}</div></details>`:`<p class="sub">Nothing changed in the text.</p>`}</section>${pvCard("The new version")}`,o.md);return}
    const fx=mend(r),st=styles();
    paint(on,`${top}<section class="card">${aiReady()?"":`<p class="err">${esc(aiOff())}</p><button type="button" class="btn ghost rd-one" data-act="res-pickai">Choose an AI</button>`}
      ${jd?x.miss.length?`<div><span class="lbl">Words to work in</span><div class="rd-chips" role="group" aria-label="Words to work in">${x.miss.map(w=>`<button type="button" class="chipbtn" data-act="res-chip" data-arg="${esc(w)}" aria-pressed="${!x.off.has(w)}">${esc(w)}</button>`).join("")}</div><p class="sub">Switch off what isn't true for you.</p></div>`:`<p class="sub">No important word of the job ad is missing.</p>`:`<div><p class="sub">Add the job ad to see which words are missing.</p><button type="button" class="btn ghost rd-one" data-act="res-jd">Add the job ad</button></div>`}
      ${fx.length?Kit.toggle({l:"Also fix",sub:fx.map(i=>i.l).join(". "),on:x.fix,act:"res-aifix"}):""}
      ${st.length?Kit.pick({l:"Copy the style of",drop:true,val:x.style||"",act:"res-style",opts:[["","Nobody"],...st.map(s=>[s.id,s.l])]}):""}
      <div><label class="lbl" for="resAsk">Anything else to change?</label><textarea class="inp" id="resAsk" rows="2">${esc(x.ask)}</textarea></div>
      <div class="err" id="resAiE" role="alert"${x.err?"":" hidden"}>${esc(x.err)}</div>
      <div class="rd-btns"><button type="button" class="btn" data-act="res-aigo"${aiReady()?"":" disabled"}>${x.err?"Try again":"Improve"}</button></div></section>`);resGrow($("resAsk"))}
  async function improve(r){const x=aiOf(r),jd=jdOf(r),miss=x.miss.filter(w=>!x.off.has(w)),fix=x.fix?mend(r).map(i=>i.l):[],style=(styles().find(s=>s.id===x.style)||{}).t||"";
    const bad=m=>{x.err=m;renderResDetail()};if(x.run)return;if(!miss.length&&!fix.length&&!x.ask&&!style)return bad("Pick a word or write what to change.");
    if(!sample)await resWait(()=>!!sample,3000);if(!sample)return bad(aiOff());
    x.run=true;x.err="";x.out=null;x.ctl=new AbortController();const me=x.ctl,on=({text})=>{const i=$("resInfo");if(i&&resSel===x.id)i.textContent=words(text)+" words"},o={signal:me.signal,onText:on,title:"Improve this resume",why:"The answer is the new version. You compare it with the old one before anything is saved."};
    let done=false;const ask=!miss.length&&!x.ask&&!style?resSound(r.md,fix,o):resWrite({...o,company:r.company,role:r.role,jd,keywords:r.keywords,md:r.md,miss,fix,ask:x.ask,style,not:r.id});renderResumes();
    try{const md=await ask;if(x.ctl!==me)return;if(alive(x)){x.out=judge(r,md);setDraft(x.id,"ai",md);done=true}}catch(e){if(x.ctl!==me)return;x.err=e&&e.code==="cancelled"?"":resErr(e)}
    x.run=false;if(!alive(x))return;const seenNow=viewOn("res")&&resSel===x.id&&resMode==="ai";renderResumes();if(seenNow&&done)scrollTo({top:Math.max(0,scrollY+box().getBoundingClientRect().top-90),behavior:"instant"});if(!seenNow&&(done||x.err))toast(done?`The new version for ${name(r)} is ready in Resumes`:`${name(r)}: ${x.err}`)}
  /* lines that are different, in the order of the text: [["-",old],["+",new],...] */
  function changes(a,b){const A=qrCvText(a).split("\n").map(s=>s.trim()).filter(Boolean),B=qrCvText(b).split("\n").map(s=>s.trim()).filter(Boolean),n=A.length,m=B.length,t=Array.from({length:n+1},()=>new Uint16Array(m+1));
    for(let i=n-1;i>=0;i--)for(let j=m-1;j>=0;j--)t[i][j]=A[i]===B[j]?t[i+1][j+1]+1:Math.max(t[i+1][j],t[i][j+1]);
    const out=[];let i=0,j=0;while(i<n||j<m){if(i<n&&j<m&&A[i]===B[j]){i++;j++}else if(i<n&&(j>=m||t[i+1][j]>=t[i][j+1]))out.push(["-",A[i++]]);else out.push(["+",B[j++]])}return out}
  onAct("res-chip",b=>{const x=aiOf(cur()),w=b.dataset.arg,on=x.off.has(w);on?x.off.delete(w):x.off.add(w);b.setAttribute("aria-pressed",String(on));box()._html=""});
  onAct("res-aifix",(el,e,v)=>{if(v===undefined)return;aiOf(cur()).fix=!!v;box()._html=""});
  onAct("res-style",(el,e,v)=>{if(v===undefined)return;aiOf(cur()).style=v;box()._html=""});
  document.addEventListener("input",e=>{if(e.target.id==="resAsk"){resGrow(e.target);const r=cur();if(r)aiOf(r).ask=e.target.value.trim()}});
  onAct("res-aigo",()=>improve(cur()));
  onAct("res-stop",()=>{const r=cur(),x=(resMode==="letter"?LT:AI)[slot(r.id)];if(!x)return;const c=x.ctl;x.ctl=null;x.run=false;if(c)try{c.abort()}catch(e){}renderResumes()});
  onAct("res-pickai",()=>custGo("connections","ai"));
  onAct("res-aino",()=>{const r=cur(),x=AI[slot(r.id)],o=x.out;x.out=null;setDraft(r.id,"ai",null);resMode="view";renderResumes();toast("Discarded. Your resume is as it was",()=>{x.out=o;setDraft(r.id,"ai",o.md);renderResumes()})});
  onAct("res-aiagain",()=>{const r=cur(),x=AI[slot(r.id)];x.out=null;setDraft(r.id,"ai",null);renderResumes()});
  onAct("res-aiok",()=>{const r=cur(),k=slot(r.id);saveText(r,AI[k].out.md,id=>{delete AI[k];setDraft(r.id,"ai",null);calm();resSel=id;renderResumes();if(phone.matches)scrollTo({top:0,behavior:"instant"})})});
  function resImprove(r){if(!r)return;if(resSel!==r.id||resMode!=="ai"){calm();resSel=r.id;resMode="ai";if(!viewOn("res"))show("res","list")}const x=aiOf(r);x.out=null;setDraft(r.id,"ai",null);renderResumes();return improve(r)}
  function aiRewrite(){const r=cur(),t=$("resAsk");if(!r)return;const x=aiOf(r);if(t)x.ask=t.value.trim();if(x.ask&&t)x.off=new Set(x.miss);return improve(r)}
  /* 42_inspiration.js: open Improve with a style chosen */
  function resStyle(id,insId){calm();resSel=id;resMode="ai";const r=get(id);if(!r)return;const x=aiOf(r);x.out=null;x.style=insId;setTab("res","list",true);renderResumes();scrollTo({top:0,behavior:"instant"})}

  /* ---------- cover letter ---------- */
  const mini=(k,ic,l)=>`<button type="button" class="btn ghost sm rd-ib" data-act="${k}" aria-label="${l}">${ico(ic)}<span>${l}</span></button>`;
  const ltOf=r=>{const k=slot(r.id);return LT[k]||(LT[k]={id:r.id,k,text:null,run:false,err:"",ask:""})};
  function drawLetter(r){const x=ltOf(r),d=draft(r.id,"letter"),on="letter|"+r.id,b=box(),t0=$("resLet");if(b._on===on&&t0&&!x.run&&x.text==null)return;
    const top=`${back("Back")}<div class="rd-t"><h2>Letter to ${esc(r.company||"the company")}</h2>${r.role?`<p class="sub">${esc(r.role)}</p>`:""}</div>`,text=x.text!=null?x.text:d?d.text:r.letter||"";x.text=null;
    if(x.run){paint(on,`${top}<section class="card"><ul class="qr-steps"><li data-s="now"><span class="mk" aria-hidden="true"></span><span>Writing the letter</span><span class="sub num" id="resInfo"></span></li></ul><p class="sub" role="status">${aiMode()==="paste"?"Follow the steps in the window that opened.":"This takes about a minute. You can use the other screens meanwhile."}</p><button type="button" class="btn ghost rd-one" data-act="res-stop">Stop</button></section>`);return}
    const err=`<div class="err" id="resLetE" role="alert"${x.err?"":" hidden"}>${esc(x.err)}</div>`;
    if(!text){const jd=jdOf(r);paint(on,`${top}<section class="card"><p class="sub">220 to 300 words from your own facts, this resume and the job ad.</p>${jd?"":`<p class="sub">Add the job ad first, so the letter fits the job.</p><button type="button" class="btn ghost rd-one" data-act="res-jd">Add the job ad</button>`}${aiReady()?"":`<p class="err">${esc(aiOff())}</p><button type="button" class="btn ghost rd-one" data-act="res-pickai">Choose an AI</button>`}
      <div><label class="lbl" for="resLetAsk">Anything to mention?</label><textarea class="inp" id="resLetAsk" rows="2">${esc(x.ask)}</textarea></div>${err}<div class="rd-btns"><button type="button" class="btn" data-act="res-letgo"${jd&&aiReady()?"":" disabled"}>${x.err?"Try again":"Write the letter"}</button></div></section>`);return}
    b.innerHTML=`${top}<label class="visually-hidden" for="resLet">Text of the letter</label><textarea class="inp rd-text rd-let" id="resLet" data-id="${esc(r.id)}" spellcheck="true" rows="16"${canEdit?"":" readonly"}>${esc(text)}</textarea>${err}
      <div class="rd-bar"><div class="rd-live"><span class="sub num" id="resLetN" role="status"></span><span class="rd-mini">${mini("res-letcopy","i-copy","Copy")}${mini("res-letword","i-dl","Word file")}${canEdit?mini("res-letgo","i-refresh","Write again"):""}</span></div>${canEdit?`<div class="rd-btns"><button type="button" class="btn" data-act="res-letsave">Save</button></div>`:""}</div>`;
    b._on=on;b._html="";resGrow($("resLet"));letLive()}
  let letT=0;function letLive(){const t=$("resLet");if(!t)return;const n=resLetterWords(t.value),is=resIssues("## x\n## Experience\n"+t.value,{jd:(get(t.dataset.id)||{}).jd}).filter(i=>/^(never|dash|ai)$/.test(i.k)),r=get(t.dataset.id)||{};
    $("resLetN").innerHTML=`<span data-c="${n<220||n>300?"orange":"green"}">${n} words${n<220?", at least 220":n>300?", at most 300":""}</span>${is.length?`<span data-c="orange">${esc(is[0].l)}</span>`:""}`;setDraft(t.dataset.id,"letter",t.value.trim()===String(r.letter||"").trim()?null:t.value)}
  document.addEventListener("input",e=>{const t=e.target;if(t.id==="resLet"){resGrow(t);clearTimeout(letT);letT=setTimeout(letLive,250)}else if(t.id==="resLetAsk"){resGrow(t);ltOf(cur()).ask=t.value.trim()}});
  async function writeLetter(r){const x=ltOf(r);if(x.run)return;const bad=m=>{x.err=m;renderResDetail();const e=$("resLetE");if(e){e.textContent=m;e.hidden=!m}};if(!jdOf(r))return askJd(r,y=>writeLetter(y));
    if(!sample)await resWait(()=>!!sample,3000);if(!sample)return bad(aiOff());const keep=$("resLet")?$("resLet").value:null;
    x.run=true;x.err="";x.ctl=new AbortController();const me=x.ctl,p=resLetter({company:r.company,role:r.role,jd:jdOf(r),md:r.md,ask:x.ask,signal:me.signal,onText:({text})=>{const i=$("resInfo");if(i&&resSel===x.id)i.textContent=words(text)+" words"},title:"Write the cover letter",why:"The answer is the finished letter. You can change it before you save it."});renderResumes();
    let ok=false;try{const t=await p;if(x.ctl!==me)return;if(alive(x)){x.text=t;setDraft(x.id,"letter",t);ok=true}}catch(e){if(x.ctl!==me)return;x.err=e&&e.code==="cancelled"?"":resErr(e);x.text=keep}
    x.run=false;if(!alive(x))return;const here=viewOn("res")&&resSel===x.id&&resMode==="letter";box()._on="";renderResumes();
    if(!here)toast(ok?`The letter to ${name(r)} is ready in Resumes`:`${name(r)}: ${x.err||"stopped"}`);
    else if(ok&&keep&&keep.trim())toast("This is the new letter",()=>{x.text=keep;setDraft(x.id,"letter",keep);box()._on="";renderResumes()})}
  function saveLetter(then){const t=$("resLet"),id=t&&t.dataset.id;if(!id)return;clearTimeout(letT);const v=t.value.trim();put(id,{letter:v},"Saved with the resume").then(ok=>{if(!ok)return;setDraft(id,"letter",null);if(then)then();else letLive()})}
  onAct("res-letgo",()=>{const r=cur();writeLetter(r)});
  onAct("res-letsave",()=>saveLetter());
  onAct("res-letcopy",()=>copyText($("resLet").value.trim(),"Letter copied"));
  onAct("res-letword",async b=>{const r=cur(),t=$("resLet").value.trim();b.disabled=true;try{await needDocx();const f=await buildDocx(t,"letter",r);await saveFile(resumeFile(r,"letter"),f)}catch(e){toast(e&&e.code==="no_lib"?"The Word builder didn't load. Check your connection and try again":"Couldn't make the Word file")}b.disabled=false});

  /* ---------- start ---------- */
  $("resQ").addEventListener("input",e=>{find=e.target.value;more.reset("resl");drawList()});
  onView("res",()=>renderResumes());
  onTab("res",t=>{if(!viewOn("res"))return;if(t==="ins")resClose(true);renderResumes()});
  ["aj:rows","aj:config","aj:ai","aj:nodb"].forEach(t=>document.addEventListener(t,()=>renderResumes()));
  phone.addEventListener("change",()=>{if(box())box()._html="";renderResumes()});
  Object.assign(window,{appOfRes:appOf,renderResumes,renderResDetail,resOpen,resClose,resNeed,resOfApp,askJd,resScoreNow,resImprove,aiRewrite,resStyle,resMoved,saveResume})})();

/* ---------- Inspiration: resumes of people who got hired. Learn how they are written, never copy what they say ----------
   renderInspo()   draws the tab            insStyle(item)   the style in words for the AI, "" while it isn't analysed
   Saved in the collection "inspirations": {company,role,note,text,file_name,status analysing|ready|failed|new,added,analysed,error,insights}.
   insights = the answer of the prompt "inspiration_analysis". "Use this style" opens Improve (37_resumes.js) with it. */
let inspo=[];
const insStyle=d=>{const I=d&&(d.insights||d.analysis);if(!I||typeof I!=="object")return"";const L=(l,v)=>{const t=Array.isArray(v)?v.filter(Boolean).map(x=>"- "+x).join("\n"):v&&typeof v!=="object"?String(v):"";return t?l+":\n"+t:""};
  return[L("Why it works",I.why_it_works||I.headline||I.summary),L("Order of the sections",I.structure),L("How the lines are written",I.patterns||I.strengths),L("Words it uses",I.keywords),L("Numbers",I.metrics),L("Tone",I.tone),L("Length",I.length),L("What to do",I.apply_tips||I.ideas)].filter(Boolean).join("\n")};
(()=>{
  const first=inspo,CDN="https://cdnjs.cloudflare.com/ajax/libs/",busy=new Map();
  const byId=id=>inspo.find(d=>d.id===id),label=d=>[d.company,d.role].filter(Boolean).join(", ")||"this resume";
  const say=e=>"Couldn't save: "+(e&&(e.message||e.code)||"try again");

  /* ----- the text of a file ----- */
  async function readFile(f){const n=f.name.toLowerCase();if(/\.(txt|md)$/.test(n))return f.text();
    if(n.endsWith(".docx")){const M=await needLib("mammoth",CDN+"mammoth/1.8.0/mammoth.browser.min.js",()=>window.mammoth||null);return(await M.extractRawText({arrayBuffer:await f.arrayBuffer()})).value}
    if(n.endsWith(".pdf")){/* the worker is loaded as a normal script: pages here may not start one from another site */
      await needLib("pdfworker",CDN+"pdf.js/3.11.174/pdf.worker.min.js",()=>window.pdfjsWorker||null);const P=await needLib("pdfjs",CDN+"pdf.js/3.11.174/pdf.min.js",()=>window.pdfjsLib||null);P.GlobalWorkerOptions.workerSrc=CDN+"pdf.js/3.11.174/pdf.worker.min.js";
      const pdf=await P.getDocument({data:new Uint8Array(await f.arrayBuffer())}).promise,out=[];
      for(let i=1;i<=pdf.numPages;i++){const c=await(await pdf.getPage(i)).getTextContent();let line="",y0=null;for(const it of c.items){const y=it.transform[5];if(y0!==null&&Math.abs(y-y0)>2){out.push(line);line=""}line+=it.str;y0=y}out.push(line)}return out.join("\n")}
    throw resFail(n.endsWith(".doc")?"old_doc":"type")}
  const FILE={type:"Use a PDF, a Word file (.docx) or a text file.",old_doc:"Old .doc files can't be read. Save it as .docx or PDF, or paste the text.",short:"There is too little text in it. A scanned picture can't be read: paste the text instead.",no_lib:"The file reader didn't load. Check your connection and try again, or paste the text."};

  /* ----- add ----- */
  let file=null;const setFile=f=>{file=f||null;const n=$("insName"),d=$("insDrop");if(n)n.textContent=f?f.name:"Choose a file";if(d)d.classList.toggle("has",!!f)};
  onAct("ins-add",()=>{file=null;openSheet({title:"Add a resume",body:`<label class="drop" id="insDrop" for="insFile">${ico("i-doc")}<b id="insName">Choose a file</b><span class="sub">PDF, Word (.docx) or text</span></label><input type="file" id="insFile" accept=".pdf,.docx,.txt,.md" class="visually-hidden">
      <div><label class="lbl" for="insText">Or paste the text</label><textarea class="inp" id="insText" rows="3"></textarea></div>
      <div class="fgrid"><div><label class="lbl" for="insCo">Company that hired them</label><input class="inp" id="insCo" autocomplete="off" maxlength="80"></div><div><label class="lbl" for="insRole">Role</label><input class="inp" id="insRole" autocomplete="off" maxlength="120"></div><div class="w"><label class="lbl" for="insNote">Note</label><input class="inp" id="insNote" autocomplete="off" maxlength="300"></div></div>
      <div class="err" id="insErr" role="alert" hidden></div>`,foot:`<button type="button" class="btn ghost" data-act="sheet-x">Cancel</button><button type="button" class="btn" data-act="ins-save">Add</button>`});
    const d=$("insDrop");["dragenter","dragover"].forEach(t=>d.addEventListener(t,e=>{e.preventDefault();d.classList.add("over")}));["dragleave","drop"].forEach(t=>d.addEventListener(t,e=>{e.preventDefault();d.classList.remove("over")}));d.addEventListener("drop",e=>setFile(e.dataTransfer.files[0]));$("insFile").addEventListener("change",e=>setFile(e.target.files[0]));$("insText").addEventListener("input",e=>resGrow(e.target))});
  onAct("ins-save",async b=>{const v=id=>$(id).value.trim(),er=$("insErr"),bad=(m,id)=>{er.textContent=m;er.hidden=false;if(id)$(id).focus()};er.hidden=true;const f=file,co=v("insCo"),ro=v("insRole"),note=v("insNote");let text=v("insText");
    if(!f&&!text)return bad("Choose a file or paste the text.","insText");if(!co)return bad("Which company hired them?","insCo");if(!ro)return bad("For which role?","insRole");if(!dbRef||!canEdit)return bad(dbRef?"View only: your account can't add resumes.":"Open ApplyJet on claude.ai, signed in, to save it.");
    b.disabled=true;b.textContent=f?"Reading the file…":"Saving…";
    try{if(f)text=(await readFile(f)).trim();if(text.length<200)throw resFail("short");
      const doc={company:co,role:ro,note,text:text.slice(0,60000),file_name:f?f.name:"",status:"new",added:nowISO()},ref=await dbRef.collection("inspirations").add(doc);if(!byId(ref.id))inspo=[...inspo,{id:ref.id,...doc}];closeSheet();renderInspo();analyse(ref.id)}
    catch(e){noteDenied(e);if($("insErr")){bad(FILE[e&&e.code]||(e&&e.name==="PasswordException"?"This PDF has a password. Paste the text instead.":f&&!e.code?"This file couldn't be read. Paste the text instead.":say(e)));b.disabled=false;b.textContent="Add"}}});

  /* ----- analyse ----- */
  async function analyse(id){const d=byId(id);if(!d||busy.has(id))return;const ref=dbRef&&dbRef.collection("inspirations").doc(id),ctl=new AbortController();busy.set(id,ctl);renderInspo();
    const keep=async p=>{const x=byId(id);if(x)Object.assign(x,p);busy.delete(id);renderInspo();if(ref&&canEdit)try{await ref.update(p)}catch(e){noteDenied(e);toast(say(e))}};
    try{if(!sample)await resWait(()=>!!sample,3000);if(!byId(id))return;
      const I=await resAsk(promptText("inspiration_analysis",{role:d.role,company:d.company,the_candidate_who_wants_to_learn_from_it:pf().blurb||pf().role_line||""},{facts:false,paste:String(d.text||"").slice(0,24000),out:"JSON only, with exactly the keys above. Short sentences in plain words. No long dashes."}),{json:true,signal:ctl.signal,title:"Learn from this resume",why:`${aiName()} says what makes it work. Only the way of writing is used, never the facts.`});
      if(!insStyle({insights:I}))throw resFail("bad_json");await keep({insights:I,status:"ready",analysed:nowISO(),error:""})}
    catch(e){await keep(e&&e.code==="cancelled"?{status:d.insights?"ready":"new",error:""}:{status:d.insights?"ready":"failed",error:resErr(e)});if(d.insights&&e&&e.code!=="cancelled")toast(resErr(e))}}
  onAct("ins-run",b=>{closeSheet();analyse(b.dataset.arg)});
  onAct("ins-stop",b=>{const c=busy.get(b.dataset.arg);if(c)try{c.abort()}catch(e){}});

  /* ----- one resume: more, delete, use ----- */
  onAct("ins-more",b=>{const d=byId(b.dataset.arg);if(!d)return;openSheet({title:label(d),body:(d.note?`<p>${esc(d.note)}</p>`:"")+Kit.group("",[canEdit&&insStyle(d)&&Kit.nav({l:"Analyse it again",act:"ins-run",arg:d.id,ico:"i-refresh",tile:"--blue"}),Kit.nav({l:"See the text",sub:d.file_name||"",act:"ins-text",arg:d.id,ico:"i-doc",tile:"--gray"})])+(canEdit?Kit.group("",[Kit.button({l:"Delete",act:"ins-del",arg:d.id,bad:true})]):"")})});
  onAct("ins-text",b=>{const d=byId(b.dataset.arg);if(d)openSheet({title:label(d),wide:true,body:`<pre class="pre">${esc(d.text||"There is no text.")}</pre>`})});
  onAct("ins-del",async b=>{if(!tap2(b,"Tap again to delete"))return;const d=byId(b.dataset.arg);closeSheet();if(!d||!dbRef)return;const{id,...doc}=d,ref=dbRef.collection("inspirations").doc(id),c=busy.get(id);if(c){busy.delete(id);try{c.abort()}catch(e){}}
    try{await ref.delete();inspo=inspo.filter(x=>x.id!==id);renderInspo();toast(`Deleted ${label(d)}`,()=>{const clean=Object.fromEntries(Object.entries(doc).filter(([,v])=>v!==undefined));if(!byId(id))inspo=[...inspo,{id,...clean}];renderInspo();ref.set(clean).catch(e=>toast(say(e)))})}catch(e){noteDenied(e);toast("Couldn't delete: "+(e.message||e.code||"try again"))}});
  /* pick the resume that should get this style; Improve opens and nothing changes before Save there */
  onAct("ins-use",b=>{const id=b.dataset.arg,d=byId(id);if(!d)return;let q="";const draw=()=>{const box=$("insPick");if(!box)return;const l=resumes.filter(r=>!q||[r.company,r.role].join(" ").toLowerCase().includes(q)).sort((x,y)=>String(y.updated||"").localeCompare(String(x.updated||"")));
      redraw(box,l.length?more.take("insp",l,8,draw).map(r=>Kit.nav({l:r.company||r.id,sub:r.role||"",act:"ins-pick",arg:r.id})).join("")+more.foot("insp"):`<p class="empty">${resumes.length?"No resume matches this.":"You have no resumes yet. Build one first."}</p>`)};
    more.reset("insp");openSheet({title:"Use this style on",body:`${resumes.length>8?`<label class="ressearch"><span class="visually-hidden">Search resumes</span>${ico("i-search")}<input type="search" id="insQ" autocomplete="off" autofocus></label>`:""}<div class="grp-b" id="insPick"></div>`});draw();
    if($("insQ"))$("insQ").addEventListener("input",e=>{q=e.target.value.trim().toLowerCase();more.reset("insp");draw()});onAct("ins-pick",x=>{closeSheet();resStyle(x.dataset.arg,id)})});

  /* ----- the tab ----- */
  const part=(l,v)=>{const a=(Array.isArray(v)?v:[v]).filter(x=>x&&typeof x!=="object");return a.length?`<h4>${l}</h4><ul>${a.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`:""};
  function card(d){const I=d.insights||d.analysis||null,ok=!!insStyle(d),run=busy.has(d.id),why=I&&(I.why_it_works||I.headline||I.summary);
    return`<section class="card ins"><div class="ch">${avatar(d.company||"?",1)}<div class="g"><h3>${esc(d.company||"Company not given")}</h3><span class="sub">${esc([d.role,d.added||d.created?fmt(d.added||d.created):""].filter(Boolean).join(" · "))}</span></div><button type="button" class="iconbtn" data-act="ins-more" data-arg="${esc(d.id)}" aria-label="More for ${esc(label(d))}">${ico("i-more")}</button></div>
      ${run?`<div class="rd-wait"><span>${aiMode()==="paste"?"Waiting for the answer":"Reading it. This takes about a minute."}</span><button type="button" class="btn ghost sm" data-act="ins-stop" data-arg="${esc(d.id)}">Stop</button></div>`:ok?`${why?`<p class="ins-why">${esc(why)}</p>`:""}<details class="more-d"${openIns.has(d.id)?" open":""} data-ins="${esc(d.id)}"><summary>What to copy</summary><div class="insd">${part("What to do",I.apply_tips||I.ideas)}${part("How the lines are written",I.patterns||I.strengths)}${part("Order of the sections",I.structure)}${part("Numbers, tone, length",[I.metrics,I.tone,I.length])}${part("Words it uses",Array.isArray(I.keywords)&&I.keywords.length?I.keywords.join(", "):I.keywords)}</div></details>${canEdit?`<button type="button" class="btn ghost rd-one" data-act="ins-use" data-arg="${esc(d.id)}">Use this style</button>`:""}`
      :`<p class="${d.status==="failed"?"err":"sub"}">${esc(d.status==="failed"?d.error||"It couldn't be analysed.":"Not analysed yet.")}</p>${canEdit?`<button type="button" class="btn ghost rd-one" data-act="ins-run" data-arg="${esc(d.id)}">${d.status==="failed"?"Try again":"Analyse it"}</button>`:""}`}</section>`}
  const openIns=new Set();document.addEventListener("toggle",e=>{const k=e.target.dataset&&e.target.dataset.ins;if(k)e.target.open?openIns.add(k):openIns.delete(k)},true);
  function renderInspo(){const b=$("insList");if(!b||!viewOn("res"))return;const none=window.ajDbState==="none",add=$("insAdd");add.hidden=!canEdit||none;
    if(none){b.innerHTML=`<div class="card empty">Open ApplyJet on claude.ai, signed in, to keep resumes here.</div>`;return}if(inspo===first)return;
    const l=[...inspo].sort((x,y)=>String(y.added||y.created||"").localeCompare(String(x.added||x.created||"")));
    redraw(b,(aiReady()?"":`<p class="sub">${esc(aiOff())}</p>`)+(l.length?`<div class="insgrid">${more.take("ins",l,6,renderInspo).map(card).join("")}</div>${more.foot("ins")}`:`<div class="card empty">Nothing here yet. Add the resume of someone who got a job you want, and ApplyJet finds what made it work.</div>`))}
  onView("res",renderInspo);onTab("res",t=>{if(t==="ins")renderInspo()});["aj:ai","aj:nodb"].forEach(t=>document.addEventListener(t,()=>renderInspo()));
  window.renderInspo=renderInspo})();

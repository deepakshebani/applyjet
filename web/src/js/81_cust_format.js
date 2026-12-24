/* ---------- Customize > Resume format ----------
   What the Word files look like, with a live page beside the settings (on top on a phone).
   Everything is saved in cfg("resume"); 36_md_docx.js turns it into measures and 34_word_preview.js draws the page.
   Sub pages: text, page, headings, sections, contact, files, checks. Open one: custGo("resume","sections") */
(()=>{
const R=()=>cfg("resume"),DEF=AJDEF.config.resume||{},dis=()=>canEdit?"":" disabled";
/* what the preview shows (sample, newest or letter) and which page; the name being changed; file name patterns being typed */
const see={src:"sample",page:0};let ren="",renText="",typed={},drawn=null,tries=0;
const SUBS={text:"Text",page:"Page",headings:"Headings",sections:"Sections",contact:"Contact line",files:"File names",checks:"Checks"};
const KEYS={text:["font","size"],page:["page","margin","space"],headings:["name_align","heading_caps","heading_line","color"],sections:["sections"],contact:["contact","contact_sep"],files:["file_name","letter_name"],checks:["limits"]};
const SAMPLE=`## Professional Summary
This is sample text to show your format. **Bold words** look like this. Your real resumes use only your own facts.

## Key Skills
- **Sales:** prospecting, cold calls, demos, closing
- **Tools:** Salesforce, HubSpot, Excel
- **Working style:** clear writing, planning, follow-up

## Professional Experience
**Account Manager**
Example Company | Dublin, Ireland | January 2024 – Present
- Looked after 40 customers and kept 37 of them for a second year.
- Wrote a short weekly report that saved the team three hours, and showed two new colleagues how to use it in their first month.
- Raised the average order by 12% with a simple list of extras to offer.

**Sales Assistant**
Sample Shop | Cork, Ireland | June 2021 – December 2023
- Helped about 60 customers a day and answered their questions by phone and email.
- Set up a stock list, so fewer orders came late.

## Selected Projects
- **Price list (2023):** Built a price list in Excel that the whole shop used.

## Education
- Bachelor of Business | Sample University | 2018 – 2021

## Certifications
- Example Certificate | Sample Academy | 2024`;
const letter=()=>`${pfName()}
${pfLine(" · ")}

${new Date().toLocaleDateString("en-IE",{day:"numeric",month:"long",year:"numeric"})}

Dear Hiring Team,

This is a sample letter to show your format. It has the same font and the same paper as your resume, so the two look like one set.

The first paragraph says which job the letter is for and one good reason for picking this company. The next one has two or three real results that match the job, with numbers.

A letter is short: three or four paragraphs, 220 to 300 words, always on one page.

Best regards,
${pfName()}`;

/* ---- the preview ---- */
const newest=()=>resumes.filter(r=>String(r.md||"").trim()).sort((a,b)=>String(b.updated||"").localeCompare(String(a.updated||"")))[0]||null;
/* {md,kind,r}: the text on the page; r = the resume it belongs to */
function shown(){if(see.src==="letter")return{md:letter(),kind:"letter"};const r=see.src==="newest"?newest():null;return r?{md:r.md,kind:"resume",r}:{md:SAMPLE,kind:"resume"}}
const segs=(act,label,list,val)=>`<div class="seg fmt-seg" role="group" aria-label="${label}" data-chg="${act}">${list.map(([k,l,t])=>`<button type="button" data-pick="${k}" aria-pressed="${String(k)===String(val)}"${t?` aria-label="${esc(t)}"`:""}>${esc(l)}</button>`).join("")}</div>`;
function drawSee(box){const top=box.querySelector("[data-see-top]"),cap=box.querySelector("[data-see-cap]"),pg=box.querySelector("[data-see-page]");if(!pg)return;
  const n=newest();if(see.src==="newest"&&!n)see.src="sample";
  redraw(top,segs("fmt-src","Show on the page",[["sample","Sample"],...(n?[["newest","My newest","Your newest resume"]]:[]),["letter","Letter"]],see.src));
  const s=shown(),got=WP.into(s.md,pg,{kind:s.kind,mode:"page",page:see.page,r:s.r}),pages=got?got.n:1;if(see.page>=pages){see.page=0;WP.into(s.md,pg,{kind:s.kind,mode:"page",page:0,r:s.r})}
  const max=WP.limit(s.kind),over=pages>max;
  redraw(cap,(s.r?`<p class="dx-n${over?" over":""}">${esc([s.r.company,s.r.role].filter(Boolean).join(", ")||"Newest resume")}: about ${pages} page${pages===1?"":"s"}${over?`, your limit is ${max}`:""}</p>`:pages>1?`<p class="dx-n">About ${pages} pages</p>`:"")
    +(pages>1?segs("fmt-pg","Page",Array.from({length:pages},(_,i)=>[i,String(i+1),"Page "+(i+1)]),see.page):""));cap.hidden=!cap.innerHTML;
  /* the resumes can arrive after this screen is drawn */
  if(!n&&!resumes.length&&window.ajDbState!=="none"&&tries++<30)setTimeout(()=>{if(pg.isConnected&&resumes.length)drawSee(box)},700)}
onAct("fmt-src",(b,e,v)=>{see.src=v;see.page=0;renderCust()});
onAct("fmt-pg",(b,e,v)=>{see.page=+v;renderCust()});
/* large: real pages; on a phone also at the size the text really has */
function large(mode){const s=shown(),b=$("ajSheetB");if(!b)return;WP.into(s.md,b.querySelector("[data-large]"),{kind:s.kind,mode,r:s.r})}
onAct("fmt-full",()=>{const s=shown();openSheet({title:s.r?s.r.company||"Newest resume":s.kind==="letter"?"Sample letter":"Sample resume",wide:true,body:(custPhone.matches?segs("fmt-large","Size",[["page","Whole page"],["auto","Real size"]],"page"):"")+`<div data-large></div>`});large("page")});
onAct("fmt-large",(b,e,v)=>large(v));

/* ---- templates ---- */
const pickOf=(v,r)=>Object.fromEntries(Object.keys(v).map(k=>[k,r[k]]));
const tplNow=r=>FMT.TEMPLATES.find(t=>t.id===r.template)||FMT.TEMPLATES[0];
const tplChanged=(t,r)=>!cfgSame(cfgOver(t.v,pickOf(t.v,r)),t.v);
const minis=()=>{const r=R();return FMT.TEMPLATES.map(t=>{const on=tplNow(r)===t;return`<button type="button" class="fmt-tpl" data-act="fmt-tpl" data-arg="${t.id}" aria-pressed="${on}"${dis()}><span aria-hidden="true">${WP.sheet(WP.read(SAMPLE,"resume",{...FMT.look(null,r),...t.v}),0,72)}</span><span>${esc(t.l)}</span>${on&&tplChanged(t,r)?"<small>Changed</small>":""}</button>`}).join("")};
onAct("fmt-tpl",async b=>{const t=FMT.TEMPLATES.find(x=>x.id===b.dataset.arg);if(!t)return;const r=R();if(r.template===t.id&&!tplChanged(t,r)){toast(t.l+" is on already");return}
  const old=cfgClone(cfgRaw.resume);if(await cfgSet("resume",{template:t.id,...t.v}))toast(t.l+(cfgCol?" is on":" is on, on this device"),()=>cfgSave("resume",old))});

/* ---- the main page ---- */
const go=(sub,l,val,small)=>`<button type="button" class="irow inav noic" data-cust="resume" data-cust-sub="${sub}">${Kit.label({l,sub:small})}${val?`<span class="val">${esc(val)}</span>`:""}${ico("i-chev","chev")}</button>`;
const sample=()=>{const n=newest();return n?{company:n.company,role:n.role,id:n.id}:{company:"Example Company",role:"Account Manager"}};
function main(){const r=R(),on=secs().filter(s=>s.on!==false).length,all=secs().length,c=contacts(),con=c.filter(x=>x.on).length,L=r.limits||{};
  return`<section class="grp"><h3 class="grp-h">Template</h3><div class="fmt-tpls">${minis()}</div></section>`
  +Kit.group("Make it yours",[go("text","Text",`${r.font} ${r.size.body}`),go("page","Page",`${({A4:"A4",Letter:"US Letter"})[r.page]||"By country"}, ${({tight:"tight",airy:"airy"})[r.space]||"normal"}`),go("headings","Headings",[r.name_align==="left"?"Left":"Centre",r.heading_caps?"capitals":""].filter(Boolean).join(", ")),
    go("sections","Sections",on===all?`All ${all}`:`${on} of ${all}`),go("contact","Contact line",con===c.length?`All ${con}`:`${con} of ${c.length}`)])
  +Kit.group("",[go("files","File names","",FMT.resumeFile(sample())),go("checks","Checks",`${L.pages} page${+L.pages===1?"":"s"}, ATS ${L.ats}`)])
  +Kit.group("",[Kit.button({l:see.src==="newest"?"Save this resume as a Word file":"Save a sample Word file",act:"fmt-save",ico:"i-dl"})])}
onAct("fmt-save",async b=>{const s=shown(),t=b.querySelector("span"),was=t.textContent;b.disabled=true;t.textContent="Making the file";
  try{if(s.r)await downloadResume(s.r,s.md);else{if(!downloads){toast("Saving files isn't available in this view");return}const f=await buildDocx(s.md,s.kind);await saveFile(FMT.resumeFile({company:"Sample"},s.kind,s.kind==="letter"?"{name}-{company}-Letter":"{name}-{company}"),f)}}
  catch(e){toast(e&&e.code==="no_lib"?"The part that makes Word files didn't load. Check your connection and try again.":"Couldn't make the Word file. Try again.");if(!e||e.code!=="no_lib")console.error(e)}
  finally{b.disabled=false;t.textContent=was}});

/* ---- text and page ---- */
const SIZES=[["name","Name",12,32],["contact","Contact line",7,14],["heading","Section headings",9,18],["job","Job titles",9,16],["company","Company and dates",8,14],["body","Body text",8,14]];
const text=()=>{const r=R();return Kit.group("",[Kit.pick({l:"Font",f:"resume.font",opts:Object.keys(FMT.FONTS),drop:true})],r.font==="Helvetica"?"Windows has no Helvetica and shows Arial.":"")
  +Kit.group("Size",SIZES.map(([k,l,min,max])=>Kit.step({l,f:"resume.size."+k,min,max,by:.5,unit:" pt"})),+r.size.body<10?"Body text under 10 pt is hard to read.":"")};
const page=()=>Kit.group("",[Kit.pick({l:"Paper",f:"resume.page",opts:[["auto","By country"],["A4","A4"],["Letter","US Letter"]]}),Kit.step({l:"Top and bottom",f:"resume.margin.top",min:.5,max:3.5,by:.1,unit:" cm"}),Kit.step({l:"Left and right",f:"resume.margin.side",min:.5,max:3.5,by:.1,unit:" cm"}),
    Kit.pick({l:"Space between lines",f:"resume.space",opts:[["tight","Tight"],["normal","Normal"],["airy","Airy"]]})],"By country: US Letter for jobs in the United States and Canada, A4 for all others. Letters use the same paper with a little more margin.");

/* ---- headings and colour ---- */
const COLOURS=[["000000","Black"],["1F3864","Navy"],["1D4ED8","Blue"],["14532D","Green"],["7F1D1D","Wine"],["404040","Grey"]];
/* contrast of a colour on white paper */
const onWhite=h=>{const c=[0,2,4].map(i=>parseInt(h.slice(i,i+2),16)/255).map(v=>v<=.03928?v/12.92:((v+.055)/1.055)**2.4);return 1.05/(.2126*c[0]+.7152*c[1]+.0722*c[2]+.05)};
const headings=()=>{const r=R(),c=String(r.color||"000000").toUpperCase(),own=!COLOURS.some(x=>x[0]===c);
  return Kit.group("",[Kit.pick({l:"Name and contact line",f:"resume.name_align",opts:[["center","Centre"],["left","Left"]]}),Kit.toggle({l:"Headings in capitals",f:"resume.heading_caps"}),Kit.toggle({l:"Line under headings",f:"resume.heading_line"}),
    `<div class="irow noic wrap"><span class="lab">Colour of headings</span><div class="fmt-dots" role="group" aria-label="Colour of headings">${COLOURS.map(([v,l])=>`<button type="button" class="fmt-dot" data-act="fmt-color" data-arg="${v}" aria-pressed="${v===c}" aria-label="${l}" title="${l}" style="--dot:#${v}"${dis()}><i></i></button>`).join("")}<input type="color" class="colr${own?" on":""}" data-chg="fmt-color" value="#${c.toLowerCase()}" aria-label="Another colour" title="Another colour"${dis()}></div></div>`],
    onWhite(c)<4.5?"This colour is hard to read on white paper.":"Black is the safest choice.")};
onAct("fmt-color",(b,e,v)=>{const c=String(typeof v==="string"&&v?v:b.dataset.arg||"").replace("#","").toUpperCase();if(/^[0-9A-F]{6}$/.test(c))cfgSet("resume",{color:c})});

/* ---- lists with an order: sections and the contact line ---- */
const secs=()=>{const L=cfgClone(R().sections||[]).filter(s=>s&&s.k);(DEF.sections||[]).forEach(s=>{if(!L.some(x=>x.k===s.k))L.push(cfgClone(s))});return L};
const secName=s=>String(s.l||"").trim()||((DEF.sections||[]).find(x=>x.k===s.k)||{}).l||cap1(s.k);
const FIELD={city:"City",phone:"Phone",email:"Email",linkedin:"LinkedIn",website:"Website",github:"GitHub"};
const contacts=()=>{const all=[...new Set((pf().contact||[]).map(x=>x.field).filter(Boolean))],on=(R().contact||[]).filter(k=>all.includes(k));return[...on.map(k=>({k,on:true})),...all.filter(k=>!on.includes(k)).map(k=>({k,on:false}))]};
const arrows=(kind,k,l,i,n)=>`<span class="mv"><button type="button" data-act="fmt-up" data-arg="${esc(kind+":"+k)}" aria-label="Move ${esc(l)} up"${i<=0||!canEdit?" disabled":""}>${ico("i-up")}</button><button type="button" data-act="fmt-down" data-arg="${esc(kind+":"+k)}" aria-label="Move ${esc(l)} down"${i<0||i>=n-1||!canEdit?" disabled":""}>${ico("i-down")}</button></span>`;
const sw=(kind,k,l,on)=>`<input type="checkbox" class="switch" data-chg="fmt-on" data-arg="${esc(kind+":"+k)}" aria-label="Show ${esc(l)}"${on?" checked":""}${dis()}>`;
const sections=()=>{const L=secs();return Kit.group("",L.map((s,i)=>{const l=secName(s),on=s.on!==false;return`<div class="irow noic mvrow${on?"":" off"}">${ren===s.k&&canEdit?`<input class="tinp" type="text" maxlength="60" autocomplete="off" data-fmt-ren="${esc(s.k)}" id="fmtRen" value="${esc(renText)}" aria-label="Name of this section">`
    :`<button type="button" class="mvname" data-act="fmt-ren" data-arg="${esc(s.k)}" aria-label="Rename ${esc(l)}"${dis()}><span>${esc(l)}</span>${canEdit?ico("i-edit"):""}</button>`}${arrows("sections",s.k,l,i,L.length)}${sw("sections",s.k,l,on)}</div>`}),"Tap a name to change it in all your resumes.")};
const contact=()=>{const L=contacts(),n=L.filter(x=>x.on).length;return Kit.group("",L.map((c,i)=>{const l=FIELD[c.k]||cap1(c.k),v=pfVal(c.k);return`<div class="irow noic mvrow${c.on?"":" off"}">${Kit.label({l,sub:v||"Not filled in"})}${arrows("contact",c.k,l,c.on?i:-1,n)}${sw("contact",c.k,l,c.on)}</div>`}))
  +Kit.group("",[Kit.pick({l:"Between them",f:"resume.contact_sep",opts:[["  |  ","|"],["  ·  ","·"],["  •  ","•"],["  /  ","/"]]}),`<button type="button" class="irow inav noic" data-cust="profile">${Kit.label({l:"Change these details"})}${ico("i-chev","chev")}</button>`])};
/* save a list in its new order; the focus stays on the same row */
async function saveList(kind,L,focus){const p=kind==="sections"?{sections:L}:{contact:L.filter(x=>x.on).map(x=>x.k)};const ok=await cfgSet("resume",p);
  if(focus){const a=document.activeElement;if(!a||a===document.body||a.disabled){const[act,arg]=focus,b=[act,act==="fmt-up"?"fmt-down":"fmt-up"].map(x=>document.querySelector(`#custBody [data-act="${x}"][data-arg="${CSS.escape(arg)}"]`)).find(x=>x&&!x.disabled);if(b)b.focus({preventScroll:true})}}return ok}
function move(b,d){const[kind,k]=b.dataset.arg.split(":"),L=kind==="sections"?secs():contacts(),i=L.findIndex(x=>x.k===k),j=i+d;if(i<0||j<0||j>=L.length||(kind==="contact"&&!L[j].on))return;[L[i],L[j]]=[L[j],L[i]];saveList(kind,L,[b.dataset.act,b.dataset.arg])}
onAct("fmt-up",b=>move(b,-1));onAct("fmt-down",b=>move(b,1));
onAct("fmt-on",(el,e,on)=>{const[kind,k]=el.dataset.arg.split(":"),L=kind==="sections"?secs():contacts(),x=L.find(s=>s.k===k);if(!x)return;
  if(!on&&L.filter(s=>s.on!==false).length===1){el.checked=true;toast(kind==="sections"?"Keep at least one section":"Keep at least one contact detail");return}
  x.on=on;if(kind==="contact"&&on){L.splice(L.indexOf(x),1);L.splice(L.filter(s=>s.on).length,0,x)}saveList(kind,L)});
/* rename in place: Enter or leaving the box saves, Escape doesn't, empty = the normal name */
onAct("fmt-ren",b=>{const s=secs().find(x=>x.k===b.dataset.arg);if(!s)return;ren=s.k;renText=secName(s);renderCust();const i=$("fmtRen");if(i){i.focus();i.select()}});
function renDone(save){const k=ren,v=renText.trim();if(!k)return;ren="";const L=secs(),s=L.find(x=>x.k===k);if(save&&s){const d=((DEF.sections||[]).find(x=>x.k===k)||{}).l||"";const l=v||d||s.l;if(l!==s.l){s.l=l;saveList("sections",L);return}}if(viewOn("set"))renderCust()}

/* ---- file names ---- */
const SHORT={name:"Name",code:"Code",company:"Company",role:"Job",date:"Date"};
const pattern=key=>typed[key]!==undefined?typed[key]:String(R()[key]||DEF[key]||"");
function fileHint(key){const p=pattern(key),bad=(p.match(/\{[^}]*\}?/g)||[]).filter(x=>!SHORT[x.slice(1,-1)]);
  if(bad.length)return`${bad[0]} is not one of the parts. Use the buttons to add one.`;
  if(!/\{(?:code|company)\}/.test(p))return"The code of the company is added at the end, so no file replaces another.";
  return key==="letter_name"&&FMT.resumeFile(sample(),"letter",p)===FMT.resumeFile(sample(),"resume",pattern("file_name"))?"The letter would have the same name as the resume. Add a word, like Letter.":""}
const fileRow=(key,l,kind)=>{const p=pattern(key),h=fileHint(key);return Kit.group(l,[`<div class="irow noic fmt-file"><p class="fmt-ex" data-ex="${key}"><b>${esc(FMT.resumeFile(sample(),kind,p))}</b></p>
    <div class="fmt-chips" role="group" aria-label="Parts of the ${l.toLowerCase()} name">${FMT.PLACES.map(([k,t])=>`<button type="button" class="chipbtn" data-act="fmt-part" data-arg="${key}:${k}" aria-pressed="${p.includes("{"+k+"}")}" title="${esc(t)}"${dis()}>${SHORT[k]}</button>`).join("")}</div>
    <label class="fmt-pat"><span>Order and own words</span><input class="tinp" type="text" maxlength="100" autocomplete="off" autocapitalize="off" spellcheck="false" data-fmt-file="${key}" id="fmt_${key}" value="${esc(p)}"${dis()}></label></div>`,`<p class="fmt-note" data-hint="${key}" role="status"${h?"":" hidden"}>${esc(h)}</p>`])};
const files=()=>fileRow("file_name","Resume","resume")+fileRow("letter_name","Letter","letter")+`<p class="grp-f">Code is short for the company: ${esc(sample().company)} is ${esc(coCode(sample().company))}. A second job at the same company gets a short tag, so no file replaces another.</p>`;
function fileLive(key){const kind=key==="letter_name"?"letter":"resume",e=document.querySelector(`[data-ex="${key}"] b`),h=document.querySelector(`[data-hint="${key}"]`);if(e)e.textContent=FMT.resumeFile(sample(),kind,pattern(key));if(h){const t=fileHint(key);h.textContent=t;h.hidden=!t}
  document.querySelectorAll(`[data-act="fmt-part"][data-arg^="${key}:"]`).forEach(b=>b.setAttribute("aria-pressed",String(pattern(key).includes("{"+b.dataset.arg.split(":")[1]+"}"))))}
async function fileSave(key){const v=(typed[key]??"").trim();if(typed[key]===undefined)return;const ok=await cfgSet("resume",{[key]:v||null});if(ok||!canEdit){delete typed[key];renderCust()}}
/* a part that is in the name comes out, one that isn't goes to the end */
onAct("fmt-part",b=>{const[key,k]=b.dataset.arg.split(":"),place="{"+k+"}";let p=pattern(key);p=p.includes(place)?p.split(place).join("").replace(/-{2,}/g,"-").replace(/^-+|-+$/g,""):p+(p&&!p.endsWith("-")?"-":"")+place;typed[key]=p;fileSave(key)});

/* ---- checks ---- */
const checks=()=>{const L=R().limits||{};return Kit.group("",[Kit.step({l:"Most pages",f:"resume.limits.pages",min:1,max:4}),Kit.step({l:"Lowest ATS score",act:"fmt-ats",val:L.ats,min:50,max:100,by:5}),Kit.step({l:"ATS score to aim for",f:"resume.limits.aim",min:+L.ats||50,max:100,by:5}),Kit.step({l:"Keywords from the job ad",f:"resume.limits.keywords",min:50,max:100,by:5,unit:"%"})],
  "ATS Hound scores every resume against the job ad. These are the marks a resume has to reach.")};
onAct("fmt-ats",(el,e,v)=>cfgSet("resume",{limits:{ats:v,aim:Math.max(v,+(R().limits||{}).aim||0)}}));

/* ---- put one page back ---- */
const backRow=sub=>canEdit&&KEYS[sub].some(k=>!cfgSame(R()[k],DEF[k]))?Kit.group("",[Kit.button({l:"Back to the default",act:"fmt-back",arg:sub})]):"";
onAct("fmt-back",async b=>{const sub=b.dataset.arg;if(!KEYS[sub]||!tap2(b,"Tap again to put this page back"))return;const old=cfgClone(cfgRaw.resume);typed={};ren="";
  if(await cfgSet("resume",Object.fromEntries(KEYS[sub].map(k=>[k,null]))))toast(SUBS[sub]+": back to the default",()=>cfgSave("resume",old))});

/* ---- the part ---- */
const PAGES={text,page,headings,sections,contact,files,checks};
custPart({id:"resume",l:"Resume format",group:3,order:1,ico:"i-doc",tile:"--orange",note:"How your resumes and letters look, here and in Word.",live:["resume","profile"],reset:["resume"],
  val:()=>{const r=R(),t=tplNow(r);return t.l+(tplChanged(t,r)?", changed":"")},title:sub=>SUBS[sub],
  render(box,sub){if(!PAGES[sub])sub="";const live=!["files","checks"].includes(sub);drawn=canEdit;
    if(!box.querySelector(".fmtw")){tries=0;box.innerHTML=`<div class="fmtw"><div class="fmt${live?"":" solo"}${sub==="sections"?" low":""}">${live?`<div class="fmt-see"><div data-see-top></div><div class="fmt-paper"><div class="fmt-crop"><div data-see-page></div></div><button type="button" class="ib2 fmt-full" data-act="fmt-full" aria-label="Show the whole page large" title="Large">${ico("i-ext")}</button></div><div class="fmt-cap" data-see-cap></div></div>`:""}<div class="fmt-set" data-set></div></div></div>`}
    redraw(box.querySelector("[data-set]"),sub?PAGES[sub]()+backRow(sub):main());if(live)drawSee(box)}});
document.addEventListener("input",e=>{const t=e.target;if(t.id==="fmtRen")renText=t.value;else if(t.dataset&&t.dataset.fmtFile){typed[t.dataset.fmtFile]=t.value;fileLive(t.dataset.fmtFile)}});
document.addEventListener("keydown",e=>{const t=e.target;if(t.id==="fmtRen"){if(e.key==="Enter"){e.preventDefault();renDone(true)}else if(e.key==="Escape"){e.stopPropagation();renDone(false)}}else if(t.dataset&&t.dataset.fmtFile&&e.key==="Enter"){e.preventDefault();fileSave(t.dataset.fmtFile)}},true);
/* leaving a box saves it. When the person left it by tapping a button, wait until that tap is done: drawing again too early would lose it */
let down=false,later=[];const tapDone=()=>{down=false;setTimeout(()=>later.splice(0).forEach(f=>f()),40)};
addEventListener("pointerdown",()=>{down=true},true);addEventListener("pointerup",tapDone,true);addEventListener("pointercancel",tapDone,true);
const afterTap=f=>down?later.push(f):setTimeout(f,0);
document.addEventListener("focusout",e=>{const t=e.target;if(!t.isConnected)return;if(t.id==="fmtRen")afterTap(()=>{if(ren&&document.activeElement!==$("fmtRen"))renDone(true)});else if(t.dataset&&t.dataset.fmtFile){const k=t.dataset.fmtFile;afterTap(()=>fileSave(k))}});
/* the page became view only after it was drawn */
document.addEventListener("aj:rows",()=>{if(drawn!==null&&drawn!==canEdit&&viewOn("set")&&(ui.cust||{}).id==="resume")renderCust()});
})();

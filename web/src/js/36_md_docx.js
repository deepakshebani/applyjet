/* ---------- resumes and letters: from text to a Word file ----------
   The text (Markdown) becomes a list of blocks. The Word file made here and the previews in 34_word_preview.js both use that
   list and the same measures, so they match each other and the files from tools/md2docx_v7.py and tools/letter2docx.py.
   How it looks comes from Customize > Resume format (cfg("resume")), the name and contact details from Customize > Your profile.
     buildDocx(md,kind,r)        the Word file as a Blob; kind "resume" (or nothing) or "letter". Loads the library when it is needed.
                                 r = the resume or application it is for: its country decides the paper and "Open to relocation"
     downloadResume(r,md,kind)   builds the file and saves it; without md it takes r.md, or r.letter for a letter
     resumeFile(r,kind)          its name, "Alex-Morgan-MH.docx"; r needs company and role
     coCode("MintHaven")          "MH", the same rule as company_code in tools/profile.py
     FMT                         look(r) = the format for one job, blocks(), spec(), TEMPLATES and FONTS for the previews and for Customize
   Text rules: nothing before the first "## " prints, "## Key Optimizations Summary" and all after it stays out of the file,
   "**Job**" on its own line is a job title, the line under it "Company | Place | Dates" puts the dates on the right, "- " is a bullet. */
const FMT=(()=>{
/* paper in cm; line spacing and the factor for the gaps between paragraphs */
const PAPER={A4:[21,29.7],Letter:[21.59,27.94]};
const SPACE={tight:[1,.75],normal:[1.15,1],airy:[1.3,1.4]};
/* space before and after each kind of line, in points */
const GAP={name:[0,1],contact:[0,3],h:[8,3],job:[5,0],co:[0,2],li:[0,1],p:[0,2],lp:[0,8]};
/* fonts Word has: how far letters reach above and below the line (parts of the size, measured in Word),
   and a free web font with the same letter widths for phones that don't have the font */
const FONTS={Calibri:[.952,.269,"Carlito"],Arial:[.937,.212,"Arimo"],Georgia:[.917,.219,"Gelasio"],Cambria:[.95,.222,"Caladea"],Garamond:[.862,.263,"EB Garamond"],Helvetica:[.937,.212,"Arimo"],"Times New Roman":[.933,.216,"Tinos"],Verdana:[1.005,.21,""]};
/* a template is a set of values: picking one saves all of them in cfg("resume"), so the tools need nothing else */
const TEMPLATES=[
 {id:"classic",l:"Classic",v:{font:"Calibri",size:{name:20,contact:9.5,heading:12,job:11,company:10,body:10.5},margin:{top:1.5,side:1.7},space:"normal",name_align:"center",heading_caps:true,heading_line:true,color:"000000"}},
 {id:"modern",l:"Modern",v:{font:"Arial",size:{name:20,contact:9,heading:12,job:10.5,company:9.5,body:9.5},margin:{top:1.5,side:1.8},space:"normal",name_align:"left",heading_caps:false,heading_line:true,color:"000000"}},
 {id:"compact",l:"Compact",v:{font:"Calibri",size:{name:16,contact:9,heading:11,job:10.5,company:9.5,body:10},margin:{top:1.2,side:1.4},space:"tight",name_align:"center",heading_caps:true,heading_line:true,color:"000000"}}];
const num=(v,d)=>{v=+v;return v>0?v:d};
/* cm or points to the units inside a Word file (1/20 point), rounded like the tools do */
const twCm=cm=>Math.round(cm*360000/635),twPt=pt=>Math.round(pt*20);

/* the format for one job: the paper, and "Open to relocation" in the contact line, follow its country (World.paper, World.relocates).
   r = the resume, or the application; nothing = a sample */
const look=(r,R)=>{R=R||cfg("resume");const job=r&&(appOfRes(r)||r);return{...R,page:World.paper(job||{},{...World.plan(),page:R.page}),relocate:!!job&&World.relocates(job)}};
/* every measure of one document. Letters use the same font and paper, text half a point bigger and margins 0.7 cm wider */
function spec(kind,R){R=R||cfg("resume");const letter=kind==="letter",S=R.size||{},M=R.margin||{},D=TEMPLATES[0].v;
  const[pw,ph]=PAPER[R.page]||PAPER.A4,[line,gap]=SPACE[R.space]||SPACE.normal,font=FONTS[R.font]?R.font:"Calibri",[up,down]=FONTS[font];
  const more=letter?.7:0,top=num(M.top,D.margin.top)+more,side=num(M.side,D.margin.side)+more;
  const z={name:num(S.name,D.size.name),contact:num(S.contact,D.size.contact),h:num(S.heading,D.size.heading),job:num(S.job,D.size.job),co:num(S.company,D.size.company),li:num(S.body,D.size.body)};z.p=z.li;z.lp=z.li+.5;
  const g={};for(const k in GAP)g[k]=GAP[k].map(v=>v*gap);
  return{letter,font,up,down,line,z,gap:g,pw,ph,top,side,left:R.name_align==="left",caps:R.heading_caps!==false,rule:R.heading_line!==false,color:/^[0-9a-f]{6}$/i.test(R.color||"")?R.color.toUpperCase():"000000"}}

/* which section a heading belongs to, by its words. "Education & Certifications" belongs to two */
const WORDS={summary:/summary|profile|objective|about me/i,skills:/skill|competenc|expertise/i,experience:/experience|employment|(?:work|career) history/i,projects:/project/i,education:/educat|qualification|academic/i,certifications:/certif|licen[cs]e|training|course/i};
const sectionsOf=t=>Object.keys(WORDS).map(k=>[k,t.search(WORDS[k])]).filter(x=>x[1]>=0).sort((a,b)=>a[1]-b[1]).map(x=>x[0]);
const STOP=/^key optimi[sz]ations?\b/i;
/* a resume never mentions a visa or a work permit (docs/resume_rules.md): a sentence that does is left out of the file */
const PERMIT=/\b(?:stamp\s?(?:1\s?g?|2|3|4)|h-?1b|(?:hold|have)\s+an?\s+(?:[\w-]+\s+){0,2}(?:visa|permit)|work(?:ing)?\s+(?:permit|visa|rights)|(?:student|graduate|work|valid|critical skills)\s+(?:visa|permit)|visa\s+(?:status|sponsorship|required|holder|support)|right\s+to\s+work|(?:work|employment)\s+authori[sz]ation|(?:eligible|authori[sz]ed|permission)\s+to\s+work)\b/i;
const cleaned=x=>PERMIT.test(x)?(x.match(/.+?(?:[.!?](?=\s|$)\s*|$)/g)||[]).filter(s=>!PERMIT.test(s)).join("").trim():x;

/* the text as blocks {t,x}: name, contact, h (heading), job, co (x left, r right), li (bullet), p, lp (letter paragraph, x = its lines).
   keep = stays on the same page as the next one. blocks().left = how many lines were left out by the rule above */
function blocks(md,kind,R){R=R||cfg("resume");const text=String(md||"").replace(/\r\n?/g,"\n");
  if(kind==="letter"){const o=text.trim().split(/\n\s*\n/).map(b=>b.split("\n").map(l=>l.trim().replace(/^[# ]+/,"")).filter(Boolean)).filter(l=>l.length)
      .map((l,i)=>({t:"lp",x:i===0||/^(?:best|kind regards|regards|thank|sincerely|yours)/i.test(l[0])?l:[l.join(" ")]}));o.left=0;return o}
  const lines=text.split("\n").map(l=>l.trimEnd()).filter(l=>l.trim()),any=lines.some(l=>l.startsWith("## "));let left=0,cur={title:"",keys:[],items:[]};const secs=any?[]:[cur];
  let prev="";
  for(const ln of lines){
    if(ln.startsWith("## ")){const title=ln.slice(3).trim();if(STOP.test(title))break;cur={title,keys:sectionsOf(title),items:[]};secs.push(cur);prev="";continue}
    if(!secs.length||(!any&&/^#\s/.test(ln)))continue;
    let t="p",x=ln,r;const li=/^\s{0,3}[-*•]\s+(.*)$/.exec(ln),h3=/^#{3,}\s+(.*)$/.exec(ln);
    if(li){t="li";x=li[1]}else if(h3||/^\*\*.+\*\*$/.test(ln)){t="job";x=(h3?h3[1]:ln).replace(/^\*+|\*+$/g,"")}
    else if(prev==="job"&&ln.split("|").length>2){const p=ln.split("|").map(s=>s.trim());t="co";r=p.pop();x=p.join("  |  ")}
    prev=t;const ok=cleaned(x);if(!ok){left++;continue}if(ok!==x)left++;
    cur.items.push(t==="co"?{t,x:ok,r}:{t,x:ok})}
  /* sections: switched off, renamed, or in another order. Headings Customize doesn't know keep their place after the others */
  const L=(Array.isArray(R.sections)?R.sections:[]).filter(s=>s&&s.k),def=AJDEF.config.resume&&AJDEF.config.resume.sections||[],at=k=>L.findIndex(s=>s.k===k),on=k=>{const s=L[at(k)];return!s||s.on!==false};
  let show=secs.filter(s=>!s.keys.length||s.keys.some(on));
  if(L.map(s=>s.k).join()!==def.map(s=>s.k).join()){const pos=s=>{const i=s.keys.length?at(s.keys[0]):-1;return i<0?99:i};show=show.map((s,i)=>[pos(s),i,s]).sort((a,b)=>a[0]-b[0]||a[1]-b[1]).map(x=>x[2])}
  const title=s=>{if(s.keys.length!==1)return s.title;const o=L[at(s.keys[0])],d=def.find(x=>x.k===s.keys[0]),l=o&&String(o.l||"").trim();return l&&(!d||l!==d.l)?l:s.title};
  const out=[{t:"name",x:String(pf().name||pfName()).toUpperCase()}],line=[pfLine(),R.relocate===true?"Open to relocation":""].filter(Boolean).join(R.contact_sep||"  |  ");if(line)out.push({t:"contact",x:line});
  show.forEach(s=>{if(s.title)out.push({t:"h",x:title(s),k:s.keys[0]||""});out.push(...s.items)});
  out.forEach((b,i)=>{const n=out[i+1];b.keep=!!n&&(b.t==="h"||b.t==="job"||b.t==="co"||(b.t==="li"&&n.t==="li"))});
  out.left=left;return out}

/* the Word file */
async function build(md,kind,r){const D=await needDocx(),F=look(r),s=spec(kind,F),list=blocks(md,kind,F),who=pfName(),hp=v=>Math.round(v*2);
  const run=(text,size,bold,color)=>new D.TextRun({text,bold:!!bold,size:hp(size),color:color||"000000"});
  const runs=(x,size,all,color)=>x.split(/\*\*(.+?)\*\*/).map((p,i)=>p?run(p,size,all||i%2===1,color):null).filter(Boolean);
  const para=b=>{const z=s.z[b.t],o={spacing:{before:twPt(s.gap[b.t][0]),after:twPt(s.gap[b.t][1])}};
    if(b.t==="lp"){o.children=b.x.flatMap((l,i)=>[...(i?[new D.TextRun({break:1,size:hp(z)})]:[]),...runs(l,z)]);return new D.Paragraph(o)}
    o.keepLines=true;o.widowControl=true;o.keepNext=!!b.keep;
    if(b.t==="name"||b.t==="contact"){if(!s.left)o.alignment="center";o.children=runs(b.x,z,b.t==="name")}
    else if(b.t==="h"){o.children=runs(s.caps?b.x.toUpperCase():b.x,z,true,s.color);if(s.rule)o.border={bottom:{style:"single",size:6,space:1,color:s.color}}}
    else if(b.t==="job")o.children=runs(b.x,z,true);
    else if(b.t==="co"){o.tabStops=[{type:"right",position:twCm(s.pw-2*s.side)}];o.children=[...runs(b.x,z,false,"333333"),new D.TextRun({children:[new D.Tab()],size:hp(z)}),...runs(b.r,z,false,"333333")]}
    else{if(b.t==="li"){o.style="ListBullet";o.numbering={reference:"bullet",level:0}}o.children=runs(b.x,z)}
    return new D.Paragraph(o)};
  const base={font:s.font,size:hp(s.letter?s.z.lp:s.z.li)};
  const doc=new D.Document({creator:who,lastModifiedBy:who,title:(s.letter?"Cover Letter - ":"Resume - ")+who,compatibility:{version:15},
    styles:{default:{document:{run:base,paragraph:{spacing:{after:200,line:Math.round(240*s.line),lineRule:"auto"}}}},paragraphStyles:[{id:"Normal",name:"Normal",quickFormat:true,run:base},{id:"ListBullet",name:"List Bullet",basedOn:"Normal",paragraph:{contextualSpacing:true}}]},
    numbering:{config:[{reference:"bullet",levels:[{level:0,format:"bullet",text:"\uF0B7",alignment:"left",style:{paragraph:{indent:{left:360,hanging:360}},run:{font:"Symbol"}}}]}]},
    sections:[{properties:{page:{size:{width:twCm(s.pw),height:twCm(s.ph)},margin:{top:twCm(s.top),bottom:twCm(s.top),left:twCm(s.side),right:twCm(s.side),header:720,footer:720}}},children:list.map(para)}]});
  /* like a file saved by Word: opens as a page, and the program name is there */
  try{doc.AppProperties.addChildElement(new D.BuilderElement({name:"Application",children:["Microsoft Office Word"]}));doc.Settings.root.splice(1,0,new D.StringValueElement("w:view","print"))}catch(e){}
  return D.Packer.toBlob(doc)}

/* ---------- file names ---------- */
/* the short code of a company: KEEP IN STEP with company_code in tools/profile.py (web/test/docx_parity.py compares them) */
function coCode(company){const s=String(company||"").replace(/\(.*?\)/g," ").replace(/[^A-Za-z0-9]+/g," ").trim(),all=s.split(" ").filter(Boolean),brand=/^[A-Z][A-Z0-9]{1,5}$/;
  let w=all.filter(x=>!/^(?:ltd|limited|inc|plc|llc|gmbh|group)$/i.test(x));if(!w.length)w=all;if(!w.length)return"X";
  if(w.length>1)return brand.test(w[0])?w[0]:w.map(x=>x[0]).join("").toUpperCase();
  const c=w[0].match(/[A-Z]{2,}(?![a-z])|[A-Z]?[a-z0-9]+|[A-Z]/g)||[];
  if(c.length>1)return brand.test(c[0])?c[0]:c.map(x=>x.length>1&&/[A-Z]/.test(x)&&x===x.toUpperCase()?x:x[0]).join("").toUpperCase();
  return w[0].slice(0,3).toUpperCase()}
/* only plain letters, digits and hyphens */
const LETTERS={"ß":"ss","ø":"o","Ø":"O","æ":"ae","Æ":"Ae","œ":"oe","ł":"l","Ł":"L","đ":"d","ð":"d","þ":"th","&":"-and-"};
const plain=s=>String(s??"").replace(/[ßøØæÆœłŁđðþ&]/g,m=>LETTERS[m]).normalize("NFKD").replace(/[\u0300-\u036f'’]/g,"").replace(/[^A-Za-z0-9]+/g,"-").replace(/^-+|-+$/g,"");
const short=(s,n)=>{s=plain(s);if(s.length<=n)return s;const c=s.slice(0,n+1),i=c.lastIndexOf("-");return c.slice(0,i>8?i:n)};
const same=s=>String(s||"").toLowerCase().replace(/[^a-z0-9]+/g,"");
const ROLE=[[/sales development|\bsdr\b/i,"SDR"],[/business development rep|\bbdr\b/i,"BDR"],[/business development/i,"BD"],[/account executive/i,"AE"],[/account manag/i,"AM"],[/customer success/i,"CSM"],[/inside sales/i,"ISR"]];
function roleTag(role){const s=String(role||"").replace(/\(.*?\)/g," ");for(const[re,t]of ROLE)if(re.test(s))return t;const w=s.split(/[^A-Za-z0-9]+/).filter(x=>x&&!/^(?:of|and|the|for|in|at|to|a|an)$/i.test(x));return w.length>1?w.slice(0,4).map(x=>x[0]).join("").toUpperCase():w.length?w[0].slice(0,3).toUpperCase():"2"}
/* MH is taken by another company: add the next letter of the name (MHA), or a number when there is none */
function longer(company,code,n){const w=String(company||"").replace(/\(.*?\)/g," ").replace(/([a-z0-9])([A-Z])/g,"$1 $2").split(/[^A-Za-z0-9]+/).filter(x=>x&&!/^(?:ltd|limited|inc|plc|llc|gmbh|group)$/i.test(x));
  const rest=!w.length?"":w.length===1?w[0].slice(3):w[0]===code?w.slice(1).join(""):/^[A-Z]{2,}$/.test(w[w.length-1])?"":w[w.length-1].slice(1);return rest.length>=n?code+rest.slice(0,n).toUpperCase():code+(n+1)}
/* the code of one resume next to all others (docs/resume_rules.md): the oldest keeps the plain code, another company gets a letter more,
   a second role at the same company a short tag: MH, MHA, MH-SDR */
function codeFor(r){const list=[...resumes].sort((a,b)=>String(a.created||"").localeCompare(String(b.created||""))||String(a.id).localeCompare(String(b.id)));
  let me=list.find(x=>r.id!=null&&x.id===r.id)||list.find(x=>same(x.company)===same(r.company)&&same(x.role)===same(r.role));if(!me)list.push(me=r);
  const mine=x=>x===me,byCo={},taken={};for(const x of list){const co=same(x.company);let c=byCo[co];
    if(!c){const first=coCode(x.company);let code=first,n=0;while(taken[code])code=longer(x.company,first,++n);taken[code]=1;c=byCo[co]={code,tags:{}};if(mine(x))return{code,tag:""};continue}
    const t=roleTag(x.role),n=c.tags[t]=(c.tags[t]||0)+1,tag=n>1?t+"-"+n:t;if(mine(x))return{code:c.code,tag}}
  return{code:coCode(r.company),tag:""}}
const PLACES=[["name","Your name, from Your profile"],["code","A short code for the company"],["company","The company"],["role","The job title"],["date","The day you save the file"]];
/* the name of the Word file. pattern = try another one than the saved one */
function resumeFile(r,kind,pattern){r=r||{};const key=kind==="letter"?"letter_name":"file_name",def=(AJDEF.config.resume||{})[key]||"{name}-{code}";
  /* without the code or the company every company would get the same name, so the code is added (tools/docstyle.py does the same) */
  const make=pat=>{pat=String(pat||"");if(pat.trim()&&!/\{(?:code|company)\}/.test(pat))pat+="-{code}";const{code,tag}=codeFor(r),t=tag&&!pat.includes("{role}")?"-"+tag:"";
    const v={name:plain(pf().prefix||pfName()),code:code+t,company:short(r.company||code,40)+(pat.includes("{code}")?"":t),role:short(r.role,40),date:T};
    return plain(pat.replace(/\{(\w+)\}/g,(m,k)=>v[k]??"")).slice(0,100).replace(/-+$/,"")};
  return(make(pattern!=null?pattern:cfg("resume")[key])||make(def)||"Resume")+".docx"}

/* build and save. Returns true when the file was saved */
async function downloadResume(r,md,kind){r=r||{};kind=kind==="letter"?"letter":"resume";const text=String(md??(kind==="letter"?r.letter:r.md)??"");
  if(!downloads){toast("Saving files isn't available in this view");return false}
  if(!text.trim()){toast(kind==="letter"?"There is no letter yet":"This resume has no text yet");return false}
  let file;try{file=await build(text,kind,r)}catch(e){toast(e&&e.code==="no_lib"?"The part that makes Word files didn't load. Check your connection and try again.":"Couldn't make the Word file. Try again.");if(!e||e.code!=="no_lib")console.error(e);return false}
  const ok=await saveFile(resumeFile(r,kind),file);if(ok&&blocks(text,kind).left)toast("Left out: words about a visa or work permit");return ok}
return{PAPER,SPACE,FONTS,TEMPLATES,PLACES,look,spec,blocks,build,coCode,roleTag,resumeFile,downloadResume}
})();
const buildDocx=(md,kind,r)=>FMT.build(md,kind,r);
const coCode=company=>FMT.coCode(company);
const resumeFile=(r,kind)=>FMT.resumeFile(r,kind);
const downloadResume=(r,md,kind)=>FMT.downloadResume(r,md,kind);
/* **bold** in one line of text, safe to put in the page */
const mdInline=s=>esc(s).replace(/\*\*(.+?)\*\*/g,"<b>$1</b>");

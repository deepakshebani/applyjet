/* ---------- Import: bring jobs in from a file ----------
   openImport() opens it; any button with data-act="open-import" does the same.
   It reads CSV (also with ; or tabs), Excel, JSON and the ZIP that LinkedIn sends: an export of ApplyJet, a CRM, LinkedIn or your own list.
   The way of a file: readFile() makes tables of it, useTable() finds the headings and match() the columns, plan() turns every row into
   new, here (already on the dashboard) or bad (no company or role). The person looks, corrects, and only then run() saves, 4 at a time.
   A job that comes in gets imported:{id,file,at}; a job that got empty boxes filled gets the activity entry {type:"edit",imp:id,filled:[names]}.
   So the whole import can be undone, also later and on another device; jobs that were changed since then stay.
   Text from a file is untrusted: it is only shown through esc(), and links only when they are https. */
(()=>{
const{dubDay,human,today,addD}=AJD;
const MAX_MB=20,MAX_ROWS=10000;
const say=(t,act)=>Object.assign(new Error(t),{say:t,act});
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const nr=n=>Number(n).toLocaleString("en-IE"),many=(n,one,more)=>nr(n)+" "+(n===1?one:more||one+"s");
const norm=s=>String(s??"").toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g,"").replace(/[^\p{L}\p{N}]+/gu," ").trim();
const blank=v=>v==null||v===""||(Array.isArray(v)&&!v.length);
/* text of one box: no control characters, no ' that an export put before = + - @, not longer than max */
const tidy=(v,max)=>{let s=String(v??"").replace(/\r\n?/g,"\n").replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F\u200B\uFEFF]/g,"").trim();if(/^'[=+\-@]/.test(s))s=s.slice(1);return s.length>max?s.slice(0,max-1)+"…":s};

/* ---------- reading: a file becomes {tables:[{name,rows}]} or {docs:{id:application}} ---------- */
function decode(u){if(u[0]===0xFF&&u[1]===0xFE)return new TextDecoder("utf-16le").decode(u);if(u[0]===0xFE&&u[1]===0xFF)return new TextDecoder("utf-16be").decode(u);if(u.length>3&&!u[1]&&!u[3])return new TextDecoder("utf-16le").decode(u);
  try{return new TextDecoder("utf-8",{fatal:true}).decode(u)}catch(e){return new TextDecoder("windows-1252").decode(u)}}
/* rows of a CSV text with delimiter d. row.n = its number in the file, counted like Excel does. A quote that never closes is read as a normal character */
function csv(s,d,plain){const out=[],n=s.length;let row=[],i=0,no=1;
  const end=()=>{row.n=no++;if(row.some(c=>c.trim()))out.push(row);row=[]};
  while(i<=n){let v,e;
    if(!plain&&s[i]==='"'){let j=i+1,b="";for(;;){const k=s.indexOf('"',j);if(k<0)return csv(s,d,true);b+=s.slice(j,k);if(s[k+1]==='"'){b+='"';j=k+2}else{j=k+1;break}}e=j;while(e<n&&s[e]!==d&&s[e]!=="\n"&&s[e]!=="\r")e++;v=b+s.slice(j,e)}
    else{e=i;while(e<n&&s[e]!==d&&s[e]!=="\n"&&s[e]!=="\r")e++;v=s.slice(i,e)}
    row.push(v);i=e;if(i>=n){end();break}if(s[i]===d){i++;continue}if(s[i]==="\r"&&s[i+1]==="\n")i++;i++;end();if(i>=n)break}
  return out}
/* the character between the boxes: the one that gives the same number of boxes in most rows */
function delimiter(s){const part=s.slice(0,30000);let best=",",top=0;for(const d of[",",";","\t","|"]){const w=csv(part,d).slice(0,15).map(r=>r.length);if(part.length<s.length&&w.length>1)w.pop();const c={};w.forEach(x=>c[x]=(c[x]||0)+1);const m=Object.keys(c).sort((a,b)=>c[b]-c[a]||b-a)[0]||1,sc=m>1?c[m]/w.length*Math.min(m,20):0;if(sc>top){top=sc;best=d}}return best}
function csvRows(t){const m=t.match(/^sep=(.)\r?\n/i);if(m)t=t.slice(m[0].length);return csv(t,m?m[1]:delimiter(t))}
/* days and times in Excel are numbers of days since 1900 (or 1904) */
function serial(v,y1904){const d=new Date(Date.UTC(1899,11,30)+Math.round((v+(y1904?1462:0))*1440)*6e4),s=d.toISOString();return v<1?s.slice(11,16):s.slice(0,10)+(s.slice(11,16)==="00:00"?"":" "+s.slice(11,16))}
function sheetRows(X,wb,name){const ws=wb.Sheets[name],ref=ws&&ws["!ref"];if(!ref)return[];const R=X.utils.decode_range(ref),y=!!(wb.Workbook&&wb.Workbook.WBProps&&wb.Workbook.WBProps.date1904),out=[],cols=[];for(let c=R.s.c;c<=Math.min(R.e.c,R.s.c+199);c++)cols.push(X.utils.encode_col(c));
  for(let r=R.s.r;r<=R.e.r;r++){const row=[];let any=false,href="";for(const c of cols){const x=ws[c+(r+1)];let v="";if(x&&x.v!=null&&x.t!=="e"){if(x.t==="n"){const z=String(x.z||"");v=z&&z!=="General"&&X.SSF.is_date(z)?serial(x.v,y):/%/.test(z)?Math.round(x.v*1e4)/100+"%":String(x.v)}else v=x.t==="b"?(x.v?"Yes":"No"):String(x.v);if(!href&&x.l&&/^https?:/i.test(x.l.Target||""))href=x.l.Target}if(v)any=true;row.push(v)}if(any){row.n=r+1;row.href=href;out.push(row)}}return out}
/* a ZIP with CSV files in it, like the archive of LinkedIn: every CSV is one table, "Name_1.csv" belongs to "Name.csv" */
function unzip(X,u){let z;try{z=X.CFB.read(u,{type:"array"})}catch(e){return null}const parts={};z.FileIndex.forEach((f,i)=>{const m=String(z.FullPaths[i]||"").match(/([^/]+?)(_\d+)?\.csv$/i);if(m&&f.content&&f.content.length)(parts[m[1]]=parts[m[1]]||[]).push([z.FullPaths[i],f.content])});
  const tables=Object.keys(parts).map(name=>({name,rows:parts[name].sort((a,b)=>a[0]<b[0]?-1:1).flatMap(([,c],i)=>csvRows(decode(Uint8Array.from(c))).slice(i?1:0))})).filter(t=>t.rows.length);return tables.length?{tables,zip:true}:null}
async function excel(data){let X,wb;try{X=await needXlsx()}catch(e){throw say("Excel files can't be read right now. Check your internet connection, or save the file as CSV.")}
  const text=typeof data==="string";try{wb=X.read(data,{type:text?"string":"array",cellNF:true,cellText:false,cellHTML:false,sheetRows:MAX_ROWS+30})}
  catch(e){if(/password/i.test(e&&e.message||""))throw say("This file is locked with a password. Open it, save it without one, and try again.");const z=text?null:unzip(X,data);if(z)return z;throw say(text?"There is no table in this file.":"This file can't be read. Open it in Excel or Google Sheets, save it as CSV, and try again.")}
  return{tables:wb.SheetNames.map(name=>({name,rows:sheetRows(X,wb,name)})).filter(t=>t.rows.length)}}
/* a list of objects as a table; what sits inside an object gets the heading "outer.inner" */
function objRows(list){const at=new Map(),rows=list.map(o=>{const r=[];const put=(h,v)=>{if(!at.has(h)){if(at.size>=200)return;at.set(h,at.size)}r[at.get(h)]=v};const walk=(x,pre,deep)=>{for(const k of Object.keys(x)){const v=x[k],h=pre+k;if(cfgIsObj(v)&&deep<2)walk(v,h+".",deep+1);else put(h,v==null?"":typeof v==="boolean"?(v?"Yes":"No"):Array.isArray(v)?v.map(y=>typeof y==="object"?JSON.stringify(y):y).join("; "):typeof v==="object"?JSON.stringify(v):String(v))}};walk(o,"",0);return r});
  const heads=[...at.keys()];return[heads,...rows.map((r,i)=>Object.assign(heads.map((h,j)=>r[j]??""),{n:i+1}))]}
function fromJson(t){let o;try{o=JSON.parse(t)}catch(e){try{o=t.trim().split(/\r?\n/).map(x=>JSON.parse(x))}catch(x){throw say("This JSON file is damaged or cut off, so it can't be read.")}}
  if(cfgIsObj(o)&&o.app==="ApplyJet"&&o.kind==="setup")throw say("This file holds your settings, not jobs. Bring it in under Customize, Backup.","backup");
  if(cfgIsObj(o)&&o.kind==="client"&&!o.data)o.data=o.collections; /* the word in files of 23 December */
  if(cfgIsObj(o)&&o.app==="ApplyJet"&&/^(everything|client)$/.test(o.kind)&&cfgIsObj(o.data)){const c=o.kind==="client"&&cfgIsObj(o.client)?o.client:null,id=c?String(c.id||""):"",n=c&&(c.name||id);
    /* a file belongs to one person: it never goes into the data of another */
    if(c&&id!==clientId){if(clientId||clients.some(x=>x.id===id))throw say(`This file is about ${n}. Open ${n} on the Clients page first, then bring it in.`);if(!CL_ID.test(id))throw say("This client file has no name that can be used.");return{docs:{},all:{},cls:{[id]:{client:c,data:o.data}}}}
    if(!c&&clientId)throw say("This is a backup of your own data. Go back to your own data first, then bring it in.");
    return{docs:cfgIsObj(o.data.applications)?o.data.applications:{},all:o.data,cls:o.clients}}
  if(cfgIsObj(o)&&cfgIsObj(o.data)&&cfgIsObj(o.data.applications))return{docs:o.data.applications,all:o.data};
  if(cfgIsObj(o)&&cfgIsObj(o.datasets)){const a=o.datasets.applications;if(!Array.isArray(a)||!a.length)throw say("There are no applications in this file. Export the list Applications and try again.");return{tables:[{name:"Applications",rows:objRows(a.filter(cfgIsObj).map(({id,status,board_stage,last_activity_at,...r})=>({...r,"ApplyJet id":id})))}]}}
  if(Array.isArray(o)&&o.length&&o.every(x=>cfgIsObj(x)&&x.id&&cfgIsObj(x.data)))o=Object.fromEntries(o.map(x=>[x.id,x.data]));
  if(cfgIsObj(o)){const v=Object.values(o);if(v.length&&v.every(cfgIsObj)){if(v.some(d=>d.company&&d.role&&CORE.includes(d.status)))return{docs:o};o=v}else o=v.filter(l=>Array.isArray(l)&&l.some(cfgIsObj)).sort((a,b)=>b.length-a.length)[0]||[o]}
  o=(Array.isArray(o)?o:[]).filter(cfgIsObj);if(!o.length)throw say("There is no list of jobs in this file.");return{tables:[{name:"",rows:objRows(o)}]}}
function fromText(t){t=t.replace(/^\uFEFF/,"");if(!t.trim())throw say("This file is empty.");if((t.slice(0,4000).match(/[\u0000-\u0008\u000E-\u001F]/g)||[]).length>8)throw say("ApplyJet can't read this kind of file. Use CSV, Excel or JSON.");
  if(/^\s*[[{]/.test(t))return fromJson(t);if(/^\s*<(!doctype|html|table|meta|style|\?xml)/i.test(t))return excel(t);return{tables:[{name:"",rows:csvRows(t)}]}}
async function readFile(f){if(!f.size)throw say("This file is empty.");if(f.size>MAX_MB*1048576)throw say(`This file is bigger than ${MAX_MB} MB. Export only your list of jobs, or split the file.`);
  const u=new Uint8Array(await f.arrayBuffer()),sig=String.fromCharCode(u[0],u[1],u[2],u[3]);if(sig==="%PDF"||/^(\x89PNG|\xFF\xD8\xFF|GIF8)/.test(sig))throw say(`This is a ${sig==="%PDF"?"PDF":"picture"}. ApplyJet needs a CSV, Excel or JSON file.`);
  return sig.startsWith("PK\x03\x04")||sig==="\xD0\xCF\x11\xE0"?excel(u):fromText(decode(u))}

/* ---------- what a column can become: key, name, kind, longest text, the headings it goes by (best first) ----------
   kinds: t line, l text, d day, w day and time, f fit, p priority, u link, m email address, b yes or no, o tone, s stage, n number, c choice, i id */
const COLUMNS=[
 ["company","Company","t",200,"company|company name|employer|organisation|organization|organization name|organisation name|hiring company|associated company|account name|account|firm"],
 ["role","Role","t",200,"role|job title|role title|position|position title|job position|job name|vacancy|job role|title|job"],
 ["both","Company and role in one","t",400,"deal name|deal title|opportunity name|opportunity|deal|card name|item name|task name|item|name"],
 ["stage","Stage","s",100,"stage|status|application status|deal stage|pipeline stage|application stage|stage name|stage label|current status|current stage|list name|phase|state|group"],
 ["date","Applied on","d",0,"applied on|date applied|applied date|application date|applied at|date of application|date submitted|submitted on|application submitted|submitted|applied|date"],
 ["follow_up","Follow up on","d",0,"follow up on|follow up|follow up date|followup|next step date|next action date|close date|expected close date|reminder|due date"],
 ["followed_up","Followed up","b",0,"followed up"],
 ["location","Location","t",200,"location|job location|city|place|work location|office|region"],
 ["source","Source","t",100,"source|applied via|via|platform|job board|job source|application source|where found|found on|lead source|channel"],
 ["link","Job link","u",2000,"job link|job url|link|url|posting url|job posting url|application link|application url|vacancy link|listing url|job posting|listing|posting|job ad"],
 ["fit","Fit","f",0,"fit|fit score|match|match score|score|rating"],
 ["priority","Priority","p",0,"priority|importance"],
 ["contact_name","Contact","t",200,"contact|contact name|contact person|recruiter|recruiter name|hiring manager|associated contact|hr contact|person"],
 ["contact_email","Contact email","m",200,"contact email|recruiter email|email|email address|contact e mail|e mail"],
 ["iv_when","Interview","w",0,"interview|interview date|interview at|interview on|interview time|next interview|iv when"],
 ["iv_format","Interview format","t",60,"interview format|interview type|iv format"],
 ["offer_salary","Offer","t",200,"offer|offer salary|offer amount|offered salary"],
 ["offer_deadline","Answer the offer by","d",0,"answer the offer by|offer deadline"],
 ["email_date","Last email","d",0,"last email|email date"],
 ["email_tone","Email tone","o",0,"email tone"],
 ["email_summary","Email says","l",4000,"email says|email summary"],
 ["resume","Resume","t",200,"resume|resume name|cv|cv version|resume version|resume used|resume file"],
 ["jd","Job ad text","l",60000,"job description|job ad text|jd|jd text"],
 ["created","Added on","w",0,"added on|date added|created|created on|created at|create date|date created|date saved|saved date|saved on"],
 ["notes","Notes","l",20000,"notes|note|comments|comment|deal description|description|remarks|next step|next steps"],
 ["id","ApplyJet id","i",100,"applyjet id"]].map(([k,l,t,max,as])=>({k,l,t,max,as:as.split("|")}));
/* the person's own fields come first: they were named by hand. One with the same name as a usual box is "Notes (own)" in an export, so "Notes" stays the usual one */
const USUAL=new Set(COLUMNS.map(c=>norm(c.l)));
const colList=()=>[...FIELDS().map(f=>({k:"custom."+f.k,l:f.l,t:{number:"n",date:"d",link:"u",yesno:"b",choice:"c"}[f.type]||"l",max:4000,opts:f.opts||[],own:true,as:[...(USUAL.has(norm(f.l))?[]:[norm(f.l)]),norm(f.l)+" own","custom "+norm(f.k)]})),...COLUMNS];
const NOTE={k:"+notes",l:"Add to the notes",t:"x",max:2000},TO_NOTES=/^(salary|salary range|expected salary|pay|compensation|package|job type|employment type|contact phone|recruiter phone)$/;
/* headings of a list with people, and the first heading of the other lists that ApplyJet can export */
const PERSON=/^(name|full name|first name|last name)$/,REACH=/^(email|email address|e mail|phone|phone number|mobile|connected on|last contact)$/,OTHERS={name:"People",when:"Activity",date:"Emails",due:"Tasks",what:"Numbers"};

/* ---------- dates in any usual form ---------- */
const MONTHS=["jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec"];
/* order says how to read 03/04/2026: "dmy" or "mdy". Gives {d:"2026-04-03",t:"14:05"} or null */
function readDate(v,order){let s=String(v??"").trim();if(!s)return null;
  if(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})$/i.test(s)){const x=new Date(s);if(!isNaN(x))return{d:dubDay(s),t:"",at:x.toISOString()}}
  let t="",m=s.match(/(?:^|[\sT,])(\d{1,2}):(\d{2})(?::\d{2}(?:\.\d+)?)?\s*([ap])?\.?(?:m\b\.?)?\s*(?:gmt|utc|ist|z)?$/i);if(m){let h=+m[1];if(m[3]){h=h%12+(/p/i.test(m[3])?12:0)}if(h<24&&+m[2]<60)t=pad(h)+":"+m[2];s=s.slice(0,m.index).trim()}
  s=s.replace(/^(mon|tue|wed|thu|fri|sat|sun)[a-z]*[.,]?\s+/i,"").replace(/[\s,T]+$/,"").replace(/\s+at$/i,"");if(!s)return null;
  const make=(y,mo,d)=>{y=+y;mo=+mo;d=+d;if(y<100)y+=y<80?2000:1900;const x=new Date(Date.UTC(y,mo-1,d));return y>1989&&y<2101&&x.getUTCMonth()===mo-1&&x.getUTCDate()===d?{d:x.toISOString().slice(0,10),t}:null};
  if(m=s.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/))return make(m[1],m[2],m[3]);if(m=s.match(/^(20\d\d)(\d\d)(\d\d)$/))return make(m[1],m[2],m[3]);
  if(m=s.match(/^(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{4}|\d{2})$/)){const us=+m[2]>12||(order==="mdy"&&+m[1]<=12);return us?make(m[3],m[1],m[2]):make(m[3],m[2],m[1])}
  const mon=w=>MONTHS.indexOf(w.toLowerCase().slice(0,3))+1,near=(mo,d)=>{const y=+today().slice(0,4),x=make(y,mo,d);return x&&x.d>addD(today(),60)?make(y-1,mo,d):x};
  if((m=s.match(/^(\d{1,2})(?:st|nd|rd|th)?[-\s./]+([a-z]{3,9})\.?,?(?:[-\s./]+'?(\d{4}|\d{2}))?$/i))&&mon(m[2]))return m[3]?make(m[3],mon(m[2]),m[1]):near(mon(m[2]),m[1]);
  if((m=s.match(/^([a-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+'?(\d{4}|\d{2}))?$/i))&&mon(m[1]))return m[3]?make(m[3],mon(m[1]),m[2]):near(mon(m[1]),m[2]);
  if(/^\d{5}(\.\d+)?$/.test(s)&&+s>36526&&+s<73050){const x=serial(+s);return{d:x.slice(0,10),t:x.slice(11)}}
  if(/^today$/i.test(s))return{d:today(),t};if(/^yesterday$/i.test(s))return{d:addD(today(),-1),t};if(m=s.match(/^(\d{1,3}) (day|week|month)s? ago$/i))return{d:addD(today(),-m[1]*{day:1,week:7,month:30}[m[2].toLowerCase()]),t:""};return null}
/* a day and a time on the clock of the plan as a moment */
let zone=null,zoneOf="";const inZone=()=>{if(AJD.TZ!==zoneOf){zoneOf=AJD.TZ;try{zone=new Intl.DateTimeFormat("en-GB",{timeZone:zoneOf,year:"numeric",month:"numeric",day:"numeric",hour:"numeric",minute:"numeric",hourCycle:"h23"})}catch(e){}}return zone};
function moment(x){if(x.at)return x.at;if(!x.t)return x.d;const g=Date.parse(x.d+"T"+x.t+":00Z");if(!inZone())return new Date(x.d+"T"+x.t).toISOString();const p={};zone.formatToParts(g).forEach(q=>p[q.type]=+q.value);return new Date(2*g-Date.UTC(p.year,p.month-1,p.day,p.hour,p.minute)).toISOString()}
/* 03/04/2026 is 3 April or 4 March: days above 12 prove it, else AM and PM, dots, and dates that would lie ahead give a hint */
function dayOrder(vals){let a=0,b=0,hint=0,ex="",dmy=0,mdy=0;const far=addD(today(),1);for(const v of vals){const m=String(v).trim().match(/^(\d{1,2})([-/. ])(\d{1,2})\2(\d{4}|\d{2})\b/);if(!m)continue;const x=+m[1],y=+m[3];if(x>12&&y<=12)a++;else if(y>12&&x<=12)b++;else if(x!==y){ex=ex||m[0];if(/[ap]\.?m\b/i.test(v))hint++;if(m[2]===".")hint--;const p=readDate(m[0],"dmy"),q=readDate(m[0],"mdy");if(p&&p.d>far)dmy++;if(q&&q.d>far)mdy++}}
  const order=a!==b?(a>b?"dmy":"mdy"):hint>0||(!hint&&dmy>mdy)?"mdy":"dmy";return{order,ask:!!ex&&!(hint>0)&&!a===!b,ex}}

/* ---------- stages: the names used here, then the words other lists use ---------- */
const WORDS={
 rejected:"rejected|declined|not selected|unsuccessful|no longer considered|turned down|refused|regret|lost|closed lost|denied|not successful|rejection",
 offer:"offer|offer received|offered|hired|accepted|won|closed won|offer accepted|job offer",
 interview:"interview|interviewing|phone screen|phone interview|screening|screen|recruiter call|first interview|second interview|final interview|final round|onsite|assessment|technical test|case study|interview scheduled|in progress|interviews",
 applied:"applied|application sent|application submitted|submitted|sent|in review|under review|reviewing|pending|waiting|awaiting response|awaiting reply|no response|application viewed|viewed|acknowledged|received",
 tailored:"tailored|resume ready|cv ready|ready to apply|ready|resume built|preparing",
 dropped:"dropped|not interested|withdrawn|withdrew|i withdrew|passed",
 closed:"closed|expired|cancelled|canceled|position filled|job closed|filled|archived|inactive|ghosted|on hold",
 skipped:"skipped|ignored|ignore|not a fit",
 shortlisted:"shortlisted|shortlist|saved|wishlist|wish list|to apply|to do|todo|interested|bookmarked|bookmark|open|new|lead|not applied|not applied yet|not started|backlog|planned|considering|draft|prospect|want to apply"};
function stageIndex(){const m=new Map(),put=(n,k)=>{n=norm(n);[n,n.replace(/ /g,"")].forEach(x=>{if(x&&!m.has(x))m.set(x,k)})};STAGES.forEach(s=>put(s.l,s.k));STAGES.forEach(s=>put(s.k,s.k));CORE.forEach(k=>put(k,k));
  (AJDEF.config.pipeline.columns||[]).forEach(c=>put(c.l,c.k));(cfg("connections").list||[]).forEach(c=>Object.entries(c.stages||{}).forEach(([k,n])=>put(n,k)));AJDEF.crms.forEach(p=>Object.entries(p.stages||{}).forEach(([k,n])=>put(n,k)));
  for(const k in WORDS)WORDS[k].split("|").forEach(w=>put(w,k));return m}
function guessStage(v,m){const n=norm(v),n1=n.replace(/ /g,"");if(m.has(n)||m.has(n1))return m.get(n)||m.get(n1);let best="",len=0;for(const k in WORDS){for(const w of WORDS[k].split("|"))if(w.length>4&&(" "+n+" ").includes(" "+w+" ")&&w.length>len){best=k;len=w.length}if(best==="rejected")break}return best}

/* ---------- from a table to jobs ---------- */
let S={at:"file"};
const DAYISH=/^\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}/;
/* the row with the headings: the one among the first ten with the most names we know. -1 = there are none */
function findHead(rows,fs){let best=-1,top=0;rows.slice(0,10).forEach((r,i)=>{if(r.some(c=>DAYISH.test(c.trim())||/^https?:/i.test(c.trim())||/^\d[\d.,]*%?$/.test(c.trim())))return;const hit=new Set();r.forEach(c=>{const n=norm(c),l=norm(c.split(".").pop());if(n)fs.forEach(f=>{if(f.as.includes(n)||f.as.includes(l))hit.add(f.k)})});if(hit.size>top){top=hit.size;best=i}});return best}
/* which column is what: exact names first, then names that contain ours, then what the values look like */
function match(heads,rows,fs,known){const names=heads.map(h=>[norm(h),norm(String(h).split(".").pop())]),hits=[],map=heads.map(()=>""),used=new Set(),some=i=>{const o=[];for(const r of rows){if(String(r[i]??"").trim()){o.push(String(r[i]).trim());if(o.length>39)break}}return o};
  const give=(i,k)=>{map[i]=k;used.add(k)},take=k=>{const i=map.indexOf(k);if(i>=0){map[i]="";used.delete(k)}return i},share=(i,f)=>{const v=some(i);return v.length?v.filter(f).length/v.length:0};
  if(known)fs.forEach((f,fi)=>f.as.forEach((a,r)=>names.forEach((n,i)=>{if(n[0]===a||n[1]===a)hits.push([f.own?-1:r,fi,i,f.k]);else if(r<3&&a.length>3&&(" "+n[0]+" ").includes(" "+a+" "))hits.push([40+r,fi,i,f.k])})));
  hits.sort((a,b)=>a[0]-b[0]||a[1]-b[1]||a[2]-b[2]);hits.forEach(([,,i,k])=>{if(k!=="both"&&!map[i]&&!used.has(k))give(i,k)});
  if(!used.has("company")||!used.has("role"))hits.forEach(([,,i,k])=>{if(k==="both"&&!map[i]&&!used.has(k))give(i,k)});
  /* a column "Applied" or "Interview" that only says yes or no is not a date */
  fs.filter(f=>f.t==="d"||f.t==="w").forEach(f=>{const i=map.indexOf(f.k);if(i>=0&&some(i).length&&!share(i,v=>!!readDate(v,"dmy")))take(f.k)});
  if(used.has("contact_name")&&!used.has("contact_email")&&share(map.indexOf("contact_name"),v=>/^\S+@\S+\.\S+$/.test(v))>.6)give(take("contact_name"),"contact_email");
  const free=f=>heads.findIndex((h,i)=>!map[i]&&f(i));if(!used.has("link")){const i=free(i=>share(i,v=>/^https?:\/\/\S+$/i.test(v))>.7);if(i>=0)give(i,"link")}
  if(!known){const m=stageIndex();let i=free(i=>share(i,v=>!!readDate(v,"dmy"))>.7);if(i>=0)give(i,"date");i=free(i=>share(i,v=>m.has(norm(v)))>.7);if(i>=0)give(i,"stage");i=free(i=>some(i).length);if(i>=0)give(i,"company");i=free(i=>some(i).length);if(i>=0)give(i,"role")}
  return map.map((k,i)=>k||(known&&TO_NOTES.test(names[i][0])?NOTE.k:""))}
/* head: true = the first row has the headings, false = it has not, nothing = find out */
function useTable(i,head){const t=S.tables[i],fs=colList();let h=head===false?-1:findHead(t.rows,fs);if(head&&h<0)h=0;const width=Math.max(...t.rows.slice(0,200).map(r=>r.length));
  S.sheet=i;S.known=h>=0;S.heads=Array.from({length:width},(x,j)=>h>=0?tidy(t.rows[h][j],80)||"Column "+(j+1):"Column "+(j+1));S.rows=t.rows.slice(h+1);
  if(S.rows.length>MAX_ROWS)throw say(`This list has ${S.rows.length>MAX_ROWS+15?"more than "+nr(MAX_ROWS):nr(S.rows.length)} rows. ApplyJet takes ${nr(MAX_ROWS)} at a time, so split the file first.`);if(!S.rows.length)throw say(h>=0?"This file has headings but no jobs under them.":"This file has no rows in it.");
  const n=S.heads.map(norm),has=x=>n.includes(x);if((has("applyjet id")||has("application id")||(has("what")&&has("number")))&&!has("applied on")&&!has("applied date"))throw say(`This is the list ${has("ats score")?"Resumes":OTHERS[n[0]]||"of something else"} of ApplyJet. Import brings in jobs: use the list Applications, or Everything in one file.`);
  S.map=match(S.heads,S.rows,fs,S.known);S.people=n.some(x=>PERSON.test(x))&&n.some(x=>REACH.test(x))&&!["stage","date","link"].some(k=>S.map.includes(k)&&!(k==="date"&&has("connected on")));
  /* the files of LinkedIn: the contact in them is the person himself, and everything in the first one was applied for */
  S.li=has("job title")&&has("company name")&&has("job url")&&(has("application date")||has("saved date"));if(S.li)S.map=S.map.map(k=>k==="contact_email"||k==="contact_name"?"":k);
  S.all=S.li?(has("saved date")?"shortlisted":"applied"):S.map.includes("date")?"applied":"shortlisted";S.stages={};S.order="";S.tab="";ajFoldOpen.delete("im-cols");ajFoldOpen.delete("im-stages")}

/* the same rule as findDup(): same link, or same company and role. Made once for all rows, because findDup() reads every application each time */
const dKey=s=>String(s||"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
const dLink=dupLink;
const pair=(c,r)=>{const a=dKey(c),b=dKey(r);return a&&b?a+"|"+b:""};
function finder(count){const ids=new Map(),links=new Map(),pairs=new Map(),add=(r,v)=>{const l=dLink(r.link),p=pair(r.company,r.role);if(l&&!links.has(l))links.set(l,v);if(p&&!pairs.has(p))pairs.set(p,v)};rows.forEach(r=>{ids.set(r.id,r);add(r,r)});const small=count*rows.length<15e4;
  return{here:(d,id)=>(id&&ids.get(id))||links.get(dLink(d.link))||pairs.get(pair(d.company,d.role))||(small?findDup(d.company,d.role,d.link):null)}}
/* "Acme - Sales Rep", "Sales Rep at Acme" */
function split2(v,company){v=v.replace(/\s+/g," ").trim();if(company&&v.toLowerCase().startsWith(company.toLowerCase()))return[company,v.slice(company.length).replace(/^[\s\-–—|:·/]+/,"")||v];let m=v.match(/^(.+?)\s+(?:at|@)\s+(.+)$/i);if(m)return[m[2],m[1]];m=v.match(/^(.+?)(?:\s+[-–—|·/]\s+|:\s+)(.+)$/);if(!m)return[company||"",company?v:""];
  const job=/\b(manager|executive|representative|rep|sdr|bdr|engineer|developer|assistant|analyst|specialist|advisor|adviser|consultant|director|officer|associate|coordinator|lead|sales|marketing|intern)\b/i;return job.test(m[1])&&!job.test(m[2])?[m[2],m[1]]:[m[1],m[2]]}
const httpsOf=v=>{v=String(v||"").trim();if(!v||/\s/.test(v))return"";v=v.replace(/^http:/i,"https:");if(!/^[a-z][\w+.-]*:/i.test(v)&&/^[\w-]+(\.[\w-]+)+([/?#]|$)/.test(v))v="https://"+v;try{const u=new URL(v);return u.protocol==="https:"&&u.hostname.includes(".")?u.href:""}catch(e){return""}};
const YES=/^(yes|y|true|1|x|done|ja|✓|✔)$/i,NO=/^(no|n|false|0|-)$/i;
/* fit as 0 to 100: 87%, 0.87, 4.3 of 5 and 8/10 all work */
function fitScale(vals){let max=0,pct=false;for(const v of vals){const s=String(v).trim();if(/%/.test(s))pct=true;const m=s.match(/^(\d+(?:[.,]\d+)?)\s*%?$/);if(m)max=Math.max(max,+m[1].replace(",","."))}return pct||max>10?1:max>5?10:max>1?20:max>0?100:1}
/* one box: gives the value, or undefined when it can't be used (then the text goes to the notes) */
function value(f,v,x){switch(f.t){
  case"t":return tidy(v.replace(/\s+/g," "),f.max);case"l":return tidy(v,f.max);
  case"d":{const d=readDate(v,x.order);return d?d.d:undefined}case"w":{const d=readDate(v,x.order);return d?moment(d):undefined}
  case"f":{const m=v.trim().match(/^(\d+(?:[.,]\d+)?)\s*(?:\/\s*(\d+)|%)?$/);if(!m)return undefined;const n=+m[1].replace(",","."),r=Math.round(m[2]?n/+m[2]*100:n*x.fit);return r>=0&&r<=100?r:undefined}
  case"p":{const n=norm(v);return/^(high|urgent|top|hot|h|1|p1|a|critical)$/.test(n)?"high":/^(med|medium|normal|warm|m|2|p2|b)$/.test(n)?"med":/^(low|cold|l|3|p3|c|none)$/.test(n)?"low":undefined}
  case"u":return httpsOf(v)||undefined;case"m":{const m=v.match(/[^\s<>(),;:"]+@[^\s<>(),;:"]+\.[a-z]{2,}/i);return m?m[0].slice(0,f.max):undefined}
  case"b":return YES.test(v.trim())?true:NO.test(v.trim())?false:undefined;
  case"o":{const n=norm(v);return/^(positive|good|interested)$/.test(n)?"positive":/^(negative|rejection|rejected)$/.test(n)?"negative":/^neutral$/.test(n)?"neutral":undefined}
  case"n":{const n=+v.replace(/[^\d.,-]/g,"").replace(/,(?=\d{3}\b)/g,"").replace(",",".");return v.trim()&&/\d/.test(v)&&!isNaN(n)?n:undefined}
  case"c":{const n=norm(v);return f.opts.find(o=>norm(o)===n)}}
  return tidy(v,f.max)}
/* fill only what is empty in a job that is already here */
const HOLD=new Set(["status","board_stage","activity","created","updated","imported","followed_up","followed_up_at","id","stage"]);
function gaps(r,d){const p={},keys=[];for(const k of Object.keys(d)){if(HOLD.has(k)||((k==="date"||k==="follow_up")&&!SENT.has(r.status))||(k==="follow_up"&&taskDue(r)===d[k]))continue;if(k==="custom"){const c={...(r.custom||{})};let n=0;for(const x in d.custom)if(blank(c[x])&&!blank(d.custom[x])){c[x]=d.custom[x];keys.push("custom."+x);n++}if(n)p.custom=c}else if(blank(r[k])&&!blank(d[k])){p[k]=d[k];keys.push(k)}}return keys.length?{p,keys}:null}
/* every row of the file: new, here or bad. Made again after each choice, so it has to be quick: about 50 ms for 5,000 rows */
let P=null;
function plan(){const out={new:[],here:[],bad:[],odd:[],old:0,fill:0,vals:[]};const find=finder(S.docs?S.list.length:S.rows.length),seen=new Map();
  const put=(e,d,id)=>{e.d=d;if(!d.company||!d.role){e.why=!d.company&&!d.role?"No company and no role":!d.company?"No company":"No role";out.bad.push(e);return}
    const l=dLink(d.link),p=pair(d.company,d.role),hit=find.here(d,id),twin=!hit&&((l&&seen.get(l))||(p&&seen.get(p)));if(hit){e.hit=hit;e.gap=gaps(hit,d);if(e.gap)out.fill++;out.here.push(e)}else if(twin){e.why=`The same job as row ${twin.n}`;out.here.push(e)}else{if(l)seen.set(l,e);if(p)seen.set(p,e);out.new.push(e);if(d.status==="applied"&&d.date&&!d.followed_up&&!d.email_tone&&(d.follow_up||addDays(d.date,followDays()))<today()){e.old=true;out.old++}}};
  if(S.docs){S.list.forEach(([id,d],i)=>put({n:i+1,id},d,id));return P=out}
  const fs=colList(),cols=S.map.map((k,i)=>({i,h:S.heads[i],f:k===NOTE.k?NOTE:fs.find(f=>f.k===k)})).filter(c=>c.f),of=k=>cols.find(c=>c.f.k===k),val=(r,c)=>c?String(r[c.i]??"").trim():"";
  const x={order:S.order,fit:1};const dates=cols.filter(c=>c.f.t==="d"||c.f.t==="w"),day=dayOrder(S.rows.flatMap(r=>dates.map(c=>r[c.i]).filter(Boolean)));if(S.li)Object.assign(day,{order:"mdy",ask:false});out.day=day;if(!x.order)x.order=day.order;
  const fc=of("fit");if(fc)x.fit=fitScale(S.rows.map(r=>r[fc.i]).filter(Boolean));const sc=of("stage"),idx=stageIndex(),names=new Map(),keys=new Set(STAGES.map(s=>s.k));
  const stageOf=(v,d)=>{if(!sc)return S.all;if(!v)return d?"applied":"shortlisted";let e=names.get(v);if(!e){const g=S.stages[v]||guessStage(v,idx);names.set(v,e={v,n:0,k:keys.has(g)?g:"",g:!!S.stages[v]})}e.n++;return e.k||(d?"applied":"shortlisted")};
  for(const r of S.rows){const d={},c={},more=[],e={n:r.n};
    for(const{i,h,f}of cols){const raw=String(r[i]??"").trim();if(!raw||f.k==="stage")continue;if(f===NOTE){more.push(h+": "+tidy(raw,f.max));continue}if(f.k==="both"){const s=split2(raw,val(r,of("company")));d.company=d.company||tidy(s[0],200);d.role=d.role||tidy(s[1],200);continue}
      const v=value(f,raw,x);if(v===undefined){if(out.odd.length<500)out.odd.push([r.n,f.l,raw]);else out.odd.length++;more.push(f.l+": "+tidy(raw,300))}else if(f.k==="id")e.id=v;else if(f.own)c[f.k.slice(7)]=v;else if(f.k==="company"||f.k==="role"||blank(d[f.k]))d[f.k]=v}
    if(!d.link&&r.href)d.link=httpsOf(r.href)||undefined;if(d.link===undefined)delete d.link;if(!d.source&&S.li)d.source="LinkedIn";
    const k=stageOf(val(r,sc),d.date),ex=COLS.find(q=>q.k===k&&q.base);d.status=ex?ex.base:k;if(ex)d.board_stage=k;if(more.length)d.notes=[d.notes,...more].filter(Boolean).join("\n").slice(0,20000);if(Object.keys(c).length)d.custom=c;put(e,d,e.id)}
  out.vals=[...names.values()].sort((a,b)=>(a.k?1:0)-(b.k?1:0)||b.n-a.n);return P=out}
/* a ready document from a backup: keep it as it is, except what this page may not write */
function fromDoc(id,o){const d={...o};delete d.id;delete d.stage;delete d.updatedAt;d.company=tidy(d.company,200);d.role=tidy(d.role,200);if(!CORE.includes(d.status))d.status=guessStage(d.status||"",stageIndex())||"shortlisted";if(d.link)d.link=httpsOf(d.link);if(d.activity&&!Array.isArray(d.activity))delete d.activity;return[id,d]}

/* ---------- a full backup also has people, resumes and more: only what is missing here comes back ---------- */
const REST=[["contacts","person","people",()=>contacts],["resumes","resume","resumes",()=>resumes],["outreach","email","emails",()=>outreach],["inspirations","example","examples",()=>inspo],["projects","project","projects",()=>pool],["workflow","workflow text","workflow texts",()=>flow]];
const ID=/^[A-Za-z0-9_\-.~:@+]{1,200}$/;
function restOf(all,cls){const l=[];
  /* clients that are not here any more come back with everything that is theirs */
  if(!clientId&&cfgIsObj(cls)){const docs=[];let n=0,jobs=0;Object.keys(cls).forEach(id=>{const c=cls[id];if(!CL_ID.test(id)||!cfgIsObj(c)||!cfgIsObj(c.client)||clients.some(x=>x.id===id))return;n++;const{id:_,...rec}=c.client;docs.push({c:"clients",id,set:rec});
      CL_SETS.forEach(k=>{const d=cfgIsObj(c.data)&&cfgIsObj(c.data[k])?c.data[k]:{};Object.keys(d).forEach(i=>{if(ID.test(i)&&cfgIsObj(d[i])){docs.push({c:`clients/${id}/${k}`,id:i,set:d[i]});if(k==="applications")jobs++}})})});
    if(n)l.push({c:"clients",t:many(n,"client")+(jobs?" with "+many(jobs,"job"):""),docs})}
  REST.forEach(([c,one,more,have])=>{const ids=new Set(have().map(x=>x.id)),n=Object.keys(all[c]||{}).filter(id=>ID.test(id)&&!ids.has(id)&&cfgIsObj(all[c][id]));if(n.length)l.push({c,t:many(n.length,one,more),docs:n.map(id=>({c,id,set:all[c][id]}))})});
  const set=Object.keys(all.config||{}).filter(id=>CFG_ID.test(id)&&cfgIsObj(all.config[id])&&!cfgChanged(id));if(set.length)l.push({c:"config",t:many(set.length,"setting"),docs:set.map(id=>({c:"config",id,set:all.config[id]}))});return l}

/* ---------- saving: 4 at a time, slower when the database asks for it ----------
   Every saved job makes the database send all of them again. So while it runs the rest of the page is not drawn under the sheet, and once a second when the sheet is closed */
let J=null,draw0=null,later=0;
clientAsk(()=>J&&J.on?"Jobs are being brought in. Wait until that is done, or stop it first.":"");onClientLeave(()=>{if(J&&J.on)J.stop=true});onClient(()=>{if(!(J&&J.on))S={at:"file"}});
const hold=()=>{if(draw0)return;draw0=renderAll;renderAll=()=>{if(!later&&!isOpen())later=setTimeout(()=>{later=0;if(draw0)draw0()},1000)}},free=()=>{if(draw0){renderAll=draw0;draw0=null;clearTimeout(later);later=0;renderAll()}};
const SLOW=/^(resource_exhausted|unavailable|rate_limited|aborted|deadline_exceeded|internal)$/;
const stopsAll=e=>isDeniedErr(e)||/^(quota_exceeded|revoked|unauthenticated)$/.test(String(e&&e.code||""));
const plainErr=e=>isDeniedErr(e)?"your account can only look, not change":e&&e.code==="quota_exceeded"?"the database is full":e&&(e.code==="too_large"||e.code==="invalid_argument")?"the job is too large":e&&(e.message||e.code)||"no answer from the database";
async function save(x){const doc=dbRef.collection(x.c||"applications").doc(x.id);if(x.c==="config")return void(await cfgSave(x.id,x.set)||(()=>{throw new Error("the setting could not be saved")})());if(x.del)return doc.delete();return x.up?doc.update(x.up):doc.set(x.set)}
async function work(list,what){J={what,n:0,total:list.length,bad:[],stop:false,on:true,done:[]};S.at="run";draw();hold();let i=0,seen=0;
  const one=async()=>{while(i<list.length&&!J.stop){const x=list[i++];for(let k=0;;k++)try{await save(x);J.done.push(x);break}catch(e){if(SLOW.test(String(e&&e.code||""))&&k<6&&!J.stop){await wait(Math.min(12000,500*2**k)+Math.random()*250);continue}J.bad.push([x,e]);if(stopsAll(e)){J.stop=true;J.why=plainErr(e);noteDenied(e)}break}J.n++;if(Date.now()-seen>120){seen=Date.now();bar()}}};
  try{await Promise.all([one(),one(),one(),one()])}finally{J.on=false;J.left=list.slice(i);free()}return J}
async function run(){if(!canEdit){roMsg();return}if(!col||!S.map&&!S.docs||J&&J.on)return;plan();const id="imp-"+Date.now().toString(36),at=nowISO(),mark={id,file:S.name.slice(0,120),at},list=[];
  P.new.forEach((e,i)=>{const d=Object.fromEntries(Object.entries(e.d).filter(x=>!blank(x[1])&&(S.docs||x[1]!==false)));if(!d.created)d.created=d.date&&d.date<today()?d.date:at;if(d.created.length===10)d.created+="T12:00:00.000Z";if(!S.docs){d.updated=at;d.activity=[{type:"created",from:null,to:null,note:`Imported from ${mark.file} on ${fmt(today())}`,at:d.created}]}if(e.old&&S.quiet!==false){d.followed_up=true}d.imported=mark;list.push({id:S.docs&&ID.test(e.id)?e.id:id+"-"+(i+1),set:d,e:"new"})});
  if(S.dup==="fill")P.here.forEach(e=>{if(e.gap)list.push({id:e.hit.id,up:{...e.gap.p,updated:at,activity:[...actList(e.hit),{type:"edit",from:null,to:null,note:"Empty boxes filled from "+mark.file,at,imp:id,filled:e.gap.keys}].slice(-300)},keys:e.gap.keys,e:"fill"})});
  if(S.docs&&S.rest!==false)(S.more||[]).forEach(g=>g.docs.forEach(x=>list.push({...x,e:"rest"})));if(!list.length)return;
  const j=await work(list,"in"),n=k=>j.done.filter(x=>x.e===k).length;store.set(clientKey("aj-import"),{id,file:mark.file,at,rest:j.done.filter(x=>x.e==="rest").map(x=>[x.c,x.id])});
  S={at:"done",id,file:mark.file,made:n("new"),filled:n("fill"),rest:n("rest"),here:P.here.length,bad:P.bad.length,fail:j.bad,left:j.left,why:j.why,stopped:j.stop&&!j.why,unseen:!isOpen()};P=null;if(!isOpen())toast((S.made?many(S.made,"job")+" imported":"The import is finished")+(j.bad.length?`, ${many(j.bad.length,"job")} could not be saved`:""));draw()}
/* bring back what the last import changed. Jobs that were changed after it stay */
function lastImport(){const by={};rows.forEach(r=>{const m=r.imported;if(m&&m.id){const b=by[m.id]=by[m.id]||{id:m.id,file:m.file,at:m.at,made:[],fill:[]};b.made.push(r)}actList(r).forEach(a=>{if(a.imp){const b=by[a.imp]=by[a.imp]||{id:a.imp,file:String(a.note||"").replace(/^.* from /,""),at:a.at,made:[],fill:[]};b.fill.push([r,a])}})});const l=store.get(clientKey("aj-import"),null);if(l&&l.rest&&l.rest.length&&!by[l.id])by[l.id]={...l,made:[],fill:[]};
  const b=Object.values(by).sort((x,y)=>String(y.at).localeCompare(String(x.at)))[0];if(b&&l&&l.id===b.id)b.rest=l.rest||[];return b||null}
async function undo(){const b=lastImport();if(!b||!canEdit||J&&J.on)return;const since=r=>String(r.updated||"")>String(b.at)||actList(r).some(a=>a.at&&String(a.at)>String(b.at)),list=[];let kept=0;
  b.made.forEach(r=>{if(since(r))kept++;else list.push({id:r.id,del:true,e:"new"})});
  b.fill.forEach(([r,a])=>{if(String(r.updated||"")>String(a.at)){kept++;return}const up={activity:actList(r).filter(q=>q.imp!==a.imp)};(a.filled||[]).forEach(k=>{if(k.startsWith("custom."))up.custom={...(up.custom||r.custom||{}),[k.slice(7)]:null};else up[k]=null});list.push({id:r.id,up,e:"fill"})});
  const have=Object.fromEntries(REST.map(([c,,,f])=>[c,f]));(b.rest||[]).forEach(([c,id])=>{if(c==="config"){if(cfgChanged(id))list.push({c,id,set:undefined,e:"rest"})}else if(/^clients(\/|$)/.test(c)){if(clients.some(x=>x.id===(c==="clients"?id:c.split("/")[1])))list.push({c,id,del:true,e:"rest"})}else if(have[c]&&have[c]().some(x=>x.id===id))list.push({c,id,del:true,e:"rest"})});
  if(!list.length){toast(kept?"All of them were changed since the import, so they stay":"There is nothing left to undo");return}
  const j=await work(list,"out");if(!j.bad.length&&!j.left.length)store.set(clientKey("aj-import"),null);S={at:"undone",n:j.done.filter(x=>x.e==="new").length,filled:j.done.filter(x=>x.e==="fill").length,kept,fail:j.bad,left:j.left,why:j.why,unseen:!isOpen()};if(!isOpen())toast("The import is undone");draw()}

/* ---------- the sheet ---------- */
const isOpen=()=>!!$("imB")&&$("ajSheet").classList.contains("on");
const btn=(l,act,cls,dis)=>`<button type="button" class="btn${cls?" "+cls:""}" data-act="${act}"${dis?" disabled":""}><span>${esc(l)}</span></button>`;
const note=(t,c)=>`<p class="cx-say" data-c="${c}" role="${c==="red"?"alert":"status"}">${esc(t)}</p>`;
function pgFile(){const L=!S.busy&&canEdit?lastImport():null,n=L?L.made.length||L.fill.length||(L.rest||[]).length:0,fresh=L&&daysBetween(dubDay(L.at),today())<31;
  return[`<label class="im-drop" for="imFile"><input type="file" id="imFile" accept=".csv,.tsv,.txt,.xlsx,.xlsm,.xls,.ods,.json,.zip"${S.busy?" disabled":""}><span class="im-ic">${ico(S.busy?"i-clock":"i-plus")}</span><b>${S.busy?"Reading the file…":"Choose a file"}</b><small>${S.busy?esc(S.name||""):`CSV, Excel or JSON<span class="only-desk">. You can also drop it here</span>`}</small></label>`,
    S.err?note(S.err,"red")+(S.act==="backup"?btn("Open Backup","im-backup","ghost"):""):"",
    `<p class="grp-f">You see everything first. Nothing is saved before you tap Import.</p>`,
    ajFold("im-paste","Paste rows instead",`<div class="im-paste"><label class="lbl" for="imPaste">Rows from Excel, Google Sheets or a website, with the headings</label><textarea class="inp" id="imPaste" rows="5">${esc(S.paste||"")}</textarea>${btn("Use these rows","im-paste","ghost")}</div>`),
    ajFold("im-help","Where do I find the file?",`<ul class="im-help"><li><b>LinkedIn:</b> Settings, Data privacy, Get a copy of your data. Tick Job applications. Choose the ZIP from their email as it is.</li><li><b>A CRM:</b> open the list of deals or jobs and look for Export. CSV or Excel both work.</li><li><b>ApplyJet:</b> any file from Export, also Everything in one file.</li><li><b>Your own list:</b> a sheet with at least a company and a role in each row.</li></ul>`),
    L&&fresh&&n?Kit.group("",[Kit.row({l:"Last import",sub:`${many(n,L.made.length?"job":L.fill.length?"changed job":"item")} from ${L.file||"a file"}, ${human(dubDay(L.at))}`,right:btn("Undo","im-undo","ghost sm")})]):""].join("")}
const stageOpts=()=>STAGES.map(s=>[s.k,s.l]);
/* one row of the preview */
function line(e,t){const d=e.d,k=LABEL[d.board_stage]?d.board_stage:d.status,bits=[d.date?human(d.date).replace(/^\w+,? /,""):"",d.location,d.source].filter(Boolean).join(" · ");let s;
  if(t==="bad")s=`Row ${nr(e.n)}: ${e.why}`;else if(t==="here")s=e.why?`Row ${nr(e.n)}: ${e.why}`:S.dup==="fill"?e.gap?"Adds "+e.gap.keys.map(x=>(colList().find(f=>f.k===x)||{l:x.replace(/_/g," ")}).l.toLowerCase()).slice(0,4).join(", ")+(e.gap.keys.length>4?" and more":""):"Nothing to add":`Here as ${LABEL[stageKey(e.hit)]||e.hit.status}${e.hit.date?", "+fmt(e.hit.date):""}`;else s=bits||"No date";
  return`<li><span class="lab">${esc(d.company||(d.role?"":"Empty row"))}${d.company&&d.role?" · ":""}${esc(d.role||"")}<small>${esc(s)}</small></span>${t==="new"?pill(k):""}</li>`}
function pgCheck(){const p=P,docs=!!S.docs,tabs=[["new","New","blue"],["here","Already here","gray"],["bad","Not usable","orange"]];if(!S.tab||!p[S.tab].length)S.tab=(tabs.find(t=>p[t[0]].length)||tabs[0])[0];
  const used=docs?0:S.map.filter(Boolean).length,need=docs?[]:[["company","Company"],["role","Role"]].filter(([k])=>!S.map.includes(k)&&!S.map.includes("both")),odd=p.odd,ask=!docs&&p.day.ask;const check=p.vals.filter(v=>!v.k).length;
  if(need.length||(!docs&&p.bad.length===S.rows.length))ajFoldOpen.add("im-cols");if(check&&!S.told){S.told=true;ajFoldOpen.add("im-stages")}
  const l=p[S.tab],rowsHtml=more.take("im-"+S.tab,l,5,draw).map(e=>line(e,S.tab)).join(""),d1=v=>human(v).replace(/^\w+,? /,"").replace(/ \d{4}$/,"");
  const opts=[!docs&&S.tables.length>1?Kit.pick({l:S.zip?"List":"Sheet",val:S.sheet,act:"im-sheet",drop:true,opts:S.tables.map((t,i)=>[i,t.name||"Sheet "+(i+1)])}):"",
    ask?Kit.pick({l:`${p.day.ex} means`,sub:"The file doesn't say if the day or the month comes first",val:S.order||p.day.order,act:"im-order",opts:["dmy","mdy"].map(o=>[o,d1(readDate(p.day.ex,o).d)])}):"",
    !docs&&!S.map.includes("stage")?Kit.pick({l:"Stage for all of them",sub:"The file has no stage",val:S.all,act:"im-all",drop:true,opts:stageOpts()}):"",
    p.here.some(e=>e.hit)?Kit.pick({l:"Jobs that are already here",sub:S.dup==="fill"?`${many(p.fill,"job")} get missing details. Nothing is replaced`:"They stay as they are",val:S.dup||"skip",act:"im-dup",opts:[["skip","Skip"],["fill","Fill gaps"]]}):"",
    p.old?Kit.toggle({l:"Remind me about old ones",sub:`${nr(p.old)} ${p.old===1?"is":"are"} already past the follow-up day`,on:S.quiet===false,act:"im-quiet"}):"",
    docs&&S.more.length?Kit.toggle({l:"Also bring back the rest",sub:S.more.map(g=>g.t).join(", ")+", only what is missing here",on:S.rest!==false,act:"im-rest"}):""].filter(Boolean);
  const sample=i=>{const v=[];for(const r of S.rows){const x=tidy(r[i],60).replace(/\s+/g," ");if(x&&!v.includes(x))v.push(x);if(v.length>1)break}return v.join(", ").slice(0,70)||"Empty"};
  const colOpts=docs?[]:[["","Don't import"],[NOTE.k,NOTE.l],...colList().map(f=>[f.k,f.l])];
  return[`<p class="im-name"><b>${esc(S.name)}</b><span class="sub">${S.li?"LinkedIn, ":docs?"ApplyJet backup, ":""}${docs?many(S.list.length,"job"):many(S.rows.length,"row")}</span></p>`,
    `<div class="im-tiles" role="group" aria-label="What is in the file">${tabs.map(([k,n,c])=>`<button type="button" data-act="im-tab" data-arg="${k}" data-c="${p[k].length?c:"gray"}" aria-pressed="${S.tab===k}"><b class="num">${nr(p[k].length)}</b><span>${n}</span></button>`).join("")}</div>`,
    need.length?note(`Choose the column for ${need.map(n=>n[1]).join(" and ")} below. Without it a job can't come in.`,"orange"):!docs&&p.bad.length===S.rows.length?note("No row has both a company and a role. Check the columns below.","orange"):S.people?note("This looks like a list of people. Every row would become an application.","orange"):"",
    !need.length&&l.length?`<ul class="im-list">${rowsHtml}</ul>${more.foot("im-"+S.tab)}`:"",
    odd.length?note(`${many(odd.length,"box","boxes")} can't be read as what the column says, like "${tidy(odd[0][2],40)}" for ${odd[0][1]} in row ${nr(odd[0][0])}. The text goes into the notes instead.`,"orange"):"",
    opts.length?Kit.group("",opts):"",
    docs?"":ajFold("im-cols","Columns",Kit.group("",[...more.take("im-c",S.heads.map((h,i)=>[h,i]),12,draw).map(([h,i])=>Kit.pick({l:h,sub:sample(i),val:S.map[i],act:"im-map",arg:i,drop:true,opts:colOpts})),more.foot("im-c"),Kit.toggle({l:"The first row has the headings",on:S.known,act:"im-head"})]),`${used} of ${S.heads.length} used`),
    docs||!p.vals.length?"":ajFold("im-stages","Stages",Kit.group("",[...more.take("im-s",p.vals,12,draw).map(v=>Kit.pick({l:v.v,sub:many(v.n,"job")+(v.k?"":". ApplyJet doesn't know this one"),val:v.k,act:"im-stage",arg:v.v,drop:true,opts:v.k?stageOpts():[["","Choose"],...stageOpts()]})),more.foot("im-s")],"Left is the name in the file, right is the stage here. Jobs without one: Applied when they have a date, else Shortlisted."),check?check+" to check":many(p.vals.length,"name"))].join("")}
function goLabel(){const n=P.new.length,f=S.dup==="fill"?P.fill:0,r=S.docs&&S.rest!==false?S.more.reduce((a,g)=>a+g.docs.length,0):0;return n?`Import ${many(n,"job")}`:f?`Fill gaps in ${many(f,"job")}`:r?`Bring back ${many(r,"item")}`:""}
const pgRun=()=>`<div class="im-run" role="status"><b id="imNow"></b><div class="im-bar" id="imBar" role="progressbar" aria-label="Progress" aria-valuemin="0" aria-valuemax="${J.total}"><i></i></div><p class="sub">You can close this and go on. Keep ApplyJet open until it is done.</p></div>`;
function bar(){const b=$("imBar");if(!b||!J)return;$("imNow").textContent=`${J.what==="in"?"Saved":"Undone"} ${nr(J.n)} of ${nr(J.total)}`;b.setAttribute("aria-valuenow",J.n);b.firstElementChild.style.width=(J.total?J.n/J.total*100:0)+"%"}
function failed(){const f=S.fail||[],l=(S.left||[]).length;return S.why?note(`It stopped: ${S.why}. ${many(f.length+l,"job")} did not go through.`,"red"):f.length?note(`${many(f.length,"job")} could not be saved: ${plainErr(f[0][1])}.`,"red"):""}
const pgDone=()=>[S.made?note(`${many(S.made,"job")} ${S.made===1?"is":"are"} in.`,"green"):!S.filled&&!S.rest?note("Nothing was imported.","orange"):"",S.filled||S.rest||S.here||S.bad?`<ul class="im-help">${[S.filled&&`${many(S.filled,"job")} got missing details`,S.rest&&`${many(S.rest,"other item")} came back`,S.here-S.filled>0&&`${many(S.here-S.filled,"job")} ${S.here-S.filled===1?"was":"were"} already here`,S.bad&&`${many(S.bad,"row")} had no company or role`].filter(Boolean).map(t=>`<li>${esc(t)}</li>`).join("")}</ul>`:"",
  S.stopped?note(`You stopped it. ${many(S.left.length,"job")} from the file ${S.left.length===1?"is":"are"} not in yet. Go on now, or choose the same file again later: what is here is skipped.`,"orange"):"",failed()].join("");
const pgUndone=()=>note(S.n||S.filled?[S.n&&`${many(S.n,"job")} removed`,S.filled&&`${many(S.filled,"job")} put back as before`].filter(Boolean).join(", ")+".":"The import is undone.","green")+(S.kept?note(`${many(S.kept,"job")} ${S.kept===1?"stays":"stay"}, because you changed ${S.kept===1?"it":"them"} after the import.`,"orange"):"")+failed();
function draw(){if(!isOpen())return;const b=$("imB"),f=$("ajSheetF"),T1=S.at,ro=!canEdit;const body=T1==="check"?pgCheck():T1==="run"?pgRun():T1==="done"?pgDone():T1==="undone"?pgUndone():pgFile();
  redraw(b,body);const go=T1==="check"?goLabel():"",again=(S.fail||[]).length||(S.left||[]).length;
  redraw(f,T1==="check"?btn("Another file","im-back","ghost")+btn(go||"Nothing new to import","im-go","",!go||ro):T1==="run"?btn(J.stop?"Stopping…":"Stop","im-stop","ghost",J.stop):T1==="done"?(S.made||S.filled||S.rest?btn("Undo the import","im-undo","ghost"):"")+(again&&!S.why?btn(S.stopped?"Go on":"Try those again","im-again"):btn(S.made?"Open Applications":"Done",S.made?"im-open":"sheet-x")):T1==="undone"?btn("Done","sheet-x"):btn("Cancel","sheet-x","ghost"));
  if(T1==="run")bar()}
async function take(f){if(S.at==="run"||S.busy)return;S={at:"file",busy:true,name:String(f.name||"file")};draw();await wait(40);
  try{let r=f.text!=null&&!f.arrayBuffer?fromText(f.text):await readFile(f);if(r&&r.then)r=await r;
    if(r.docs){const list=Object.keys(r.docs).filter(id=>cfgIsObj(r.docs[id])).map(id=>fromDoc(id,r.docs[id]));if(list.length>MAX_ROWS)throw say(`This backup has more than ${nr(MAX_ROWS)} jobs.`);S={...S,docs:true,list,more:r.all?restOf(r.all,r.cls):[]};if(!list.length&&!S.more.length)throw say("There is nothing in this backup.")}
    else{S.tables=r.tables;S.zip=!!r.zip;if(!r.tables.length)throw say("This file has no rows in it.");const fs=colList();let best=0,top=-1;r.tables.forEach((t,i)=>{const h=findHead(t.rows,fs),m=h<0?[]:match(t.rows[h],[],fs,true),n=m.filter(Boolean).length+(m.includes("company")||m.includes("both")?10:0)+(m.includes("role")?10:0)+(/application|jobs/i.test(t.name)?3:0);if(n>top){top=n;best=i}});useTable(best)}
    S.at="check";S.busy=false;plan()}
  catch(e){if(!e.say)console.warn(e);S={at:"file",err:e.say||"This file can't be read. Save it as CSV and try again.",act:e.act,paste:S.paste}}draw()}
function openImport(){if(!canEdit){roMsg();return}if(!col){toast("Open ApplyJet on claude.ai, signed in, to bring in jobs");return}
  /* a file that is open, a running import, or a result that wasn't seen yet stay as they are */
  if(!(J&&J.on)&&S.at!=="check"&&!S.unseen)S={at:"file"};S.unseen=false;openSheet({title:"Bring in jobs",wide:true,body:`<div class="im" id="imB"></div>`,foot:" "});draw();if(S.at==="run")bar()}
window.openImport=openImport;
onAct("open-import",()=>openImport());
document.addEventListener("change",e=>{if(e.target.id==="imFile"&&e.target.files[0])take(e.target.files[0])});
/* dropping a file works anywhere on the page while the sheet is open */
["dragover","dragleave","drop"].forEach(n=>document.addEventListener(n,e=>{if(!isOpen()||!e.dataTransfer||![...e.dataTransfer.types].includes("Files"))return;e.preventDefault();$("imB").classList.toggle("over",n==="dragover");if(n==="drop"&&e.dataTransfer.files[0]&&S.at!=="run")take(e.dataTransfer.files[0])}));
document.addEventListener("input",e=>{if(e.target.id==="imPaste")S.paste=e.target.value});
onAct("im-paste",()=>{const t=$("imPaste").value;if(!t.trim()){toast("Paste the rows first");$("imPaste").focus();return}const p=t;take({name:"Pasted rows",text:t}).then(()=>{if(S.at==="file"){S.paste=p;draw()}})});
onAct("im-backup",()=>{closeSheet();custGo("backup")});
const redo=f=>(...a)=>{try{f(...a);plan()}catch(e){if(!e.say)throw e;S={at:"file",err:e.say}}draw()};
onAct("im-tab",b=>{S.tab=b.dataset.arg;more.reset("im-"+S.tab);draw()});
onAct("im-sheet",redo((b,e,v)=>{S.told=false;useTable(+v)}));
onAct("im-head",redo((b,e,v)=>{useTable(S.sheet,!!v);ajFoldOpen.add("im-cols")}));
onAct("im-map",redo((b,e,v)=>{const i=+b.dataset.arg;if(v&&v!==NOTE.k)S.map=S.map.map(k=>k===v?"":k);S.map[i]=v;S.told=false}));
onAct("im-stage",redo((b,e,v)=>{S.stages[b.dataset.arg]=v}));
onAct("im-order",redo((b,e,v)=>{S.order=v}));
onAct("im-all",redo((b,e,v)=>{S.all=v}));
onAct("im-dup",redo((b,e,v)=>{S.dup=v;if(P.here.length)S.tab="here"}));
onAct("im-quiet",redo((b,e,v)=>{S.quiet=!v}));
onAct("im-rest",redo((b,e,v)=>{S.rest=v}));
onAct("im-back",()=>{S={at:"file"};draw()});
onAct("im-go",()=>run());
onAct("im-stop",()=>{if(J)J.stop=true;draw()});
onAct("im-again",async()=>{const l=[...S.fail.map(x=>x[0]),...S.left],was=S,j=await work(l,"in"),n=k=>j.done.filter(x=>x.e===k).length;S={...was,at:"done",made:was.made+n("new"),filled:was.filled+n("fill"),rest:was.rest+n("rest"),fail:j.bad,left:j.left,why:j.why,stopped:j.stop&&!j.why};draw()});
onAct("im-undo",b=>{if(tap2(b,"Tap again to undo"))undo()});
onAct("im-open",()=>{closeSheet();goApps({},"list")});
})();

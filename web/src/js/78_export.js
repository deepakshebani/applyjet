/* ---------- Export: every list of ApplyJet as CSV, Excel, JSON or a Google Sheet, for a day, a week, a month or any dates ----------
   openExport()                          opens the sheet with the last choice
   openExport("summary",{per,from,to})   opens it on one list and a period, only this once (Analytics > Export report)
   openExport("",null,"sheet")           opens it on one file type, only this once: csv xlsx json sheet
   In markup: data-open-export, and data-export-ds="summary" for one list.
   A list is LISTS[id]: its name, its columns [key, heading, kind] and rows(period, all). JSON files use the keys, all other files the headings.
   Kinds: n number, d day, t day and time (clock of the plan), b yes or no, u link, j only in JSON files.
   ajCsv(headings,rows) makes CSV text that is safe to open: no cell can start a formula. Also used by Customize > Connections. */
(()=>{
const{today,dubDay,isoAt,st0,st1,inR,PERIODS,range,perSlug,rangeText,dayOnlyAt,events,contactsIn,appsIn,companies,tasks,report}=AJD;
const stageName=r=>LABEL[stageKey(r)]||r.status||"";
const yes=v=>v===true||(!!v&&!/^(false|no|0)$/i.test(String(v)));
const near=(rg,all,...days)=>all||days.some(d=>inR(dubDay(d),rg));

/* ---------- the lists ---------- */
const ACT_L={status:"Stage",created:"Added",follow_up:"Followed up",follow_up_set:"Follow-up planned",snooze:"Follow-up moved",email:"Email",contact:"Person linked",edit:"Details changed",note:"Note"};
const TONE_L={positive:"Positive",negative:"Rejection",neutral:"Neutral"},OUT_L={email:"Email I wrote",referral:"Referral ask",follow_up:"Follow-up",recruiter:"Message to a recruiter"},OUT_S={draft:"Draft",drafted:"Draft",sent:"Sent",replied:"Replied"};
const LISTS={
 applications:{l:"Applications",
  cols(){const own=COLS.some(c=>c.base),c=[["company","Company"],["role","Role"],["stage","Stage"],...(own?[["status_name","Main stage"]]:[]),["status","","j"],["board_stage","","j"],["location","Location"],["country","Country"],["way_of_working","Way of working"],["source","Source"],["fit","Fit","n"],["priority","Priority"],["applied_date","Applied on","d"],["follow_up","Follow up on","d"],["followed_up","Followed up","b"],["interview_at","Interview","t"],["interview_format","Interview format"],["offer_salary","Offer"],["offer_deadline","Answer the offer by","d"],["email_date","Last email","d"],["email_tone","Email tone"],["email_summary","Email says"],["contact_name","Contact"],["contact_email","Contact email"],["job_link","Job link","u"],["resume","Resume"],["notes","Notes"]];
   const used=new Set(c.map(x=>x[1].toLowerCase()));FIELDS().forEach(f=>{let h=String(f.l).trim();while(used.has(h.toLowerCase()))h+=" (own)";used.add(h.toLowerCase());c.push(["custom."+f.k,h,{number:"n",date:"d",link:"u",yesno:"b"}[f.type]||""])});
   return[...c,["created","Added on","d"],["last_activity_at","Last change","t"],["id","ApplyJet id"]]},
  rows:(rg,all)=>(all?rows.slice():appsIn(rg)).sort((a,b)=>(b.date||"").localeCompare(a.date||"")).map(r=>{const o={company:r.company||"",role:r.role||"",stage:stageName(r),status_name:LABEL[r.status]||r.status||"",status:r.status||"",board_stage:r.board_stage||"",location:r.location||"",country:World.landOf(r).name,way_of_working:WAY_L[World.wayOf(r)]||"",source:r.source||"",fit:r.fit===""||r.fit==null?"":+r.fit,priority:r.priority||"",applied_date:r.date||"",follow_up:r.follow_up||taskDue(r)||"",followed_up:yes(r.followed_up),
    interview_at:r.iv_when||"",interview_format:r.iv_format||"",offer_salary:r.offer_salary||"",offer_deadline:r.offer_deadline||"",email_date:r.email_date||"",email_tone:TONE_L[r.email_tone]||r.email_tone||"",email_summary:r.email_summary||"",contact_name:r.contact_name||"",contact_email:r.contact_email||"",job_link:r.link||"",resume:r.resume||"",notes:r.notes||"",created:r.created||"",last_activity_at:lastAct(r),id:r.id};
    const v=r.custom||{};FIELDS().forEach(f=>{const x=v[f.k];o["custom."+f.k]=x==null?"":f.type==="yesno"?yes(x):f.type==="number"&&x!==""&&!isNaN(+x)?+x:x});return o})},
 contacts:{l:"People",cols:[["name","Name"],["company","Company"],["role","Role"],["email","Email"],["phone","Phone"],["linkedin","LinkedIn","u"],["application","Application"],["last_contact","Last contact","d"],["created","Added","d"],["notes","Notes"],["application_id","","j"],["id","ApplyJet id"]],
  rows:(rg,all)=>(all?contacts:contactsIn(rg)).map(c=>{const a=rows.find(r=>r.id===c.app_id)||rows.find(r=>r.contact_id===c.id);return{name:c.name||"",company:c.company||"",role:c.role||"",email:c.email||"",phone:c.phone||"",linkedin:c.linkedin||"",application:a?`${a.company||""} · ${a.role||""}`:"",last_contact:c.last_contact||"",created:c.created||"",notes:c.notes||"",application_id:a?a.id:"",id:c.id}})},
 activity:{l:"Activity",cols:[["at","When","t"],["company","Company"],["role","Role"],["what","What"],["type","","j"],["from","From"],["to","To"],["note","Note"],["application_id","Application id"]],
  rows:(rg,all)=>rows.flatMap(r=>events(r).filter(a=>all||inR(a.day,rg)).map(a=>({at:dayOnlyAt(a)?a.day:a.at,company:r.company||"",role:r.role||"",what:ACT_L[a.type]||a.type||"",type:a.type||"",from:a.type==="status"?actFrom(a):"",to:a.type==="status"?actTo(a):"",note:a.note||"",application_id:r.id}))).sort((a,b)=>String(b.at).localeCompare(String(a.at)))},
 emails:{l:"Emails",cols:[["date","Date","d"],["kind","What"],["company","Company"],["role","Role"],["person","Person"],["email","Email"],["result","Result"],["text","Text"],["link","Link","u"],["application_id","Application id"]],
  rows:(rg,all)=>[...rows.filter(r=>(r.email_date||r.email_summary)&&near(rg,all,r.email_date)).map(r=>({date:r.email_date||"",kind:"From the employer",company:r.company||"",role:r.role||"",person:r.contact_name||"",email:r.contact_email||"",result:TONE_L[r.email_tone]||"",text:r.email_summary||"",link:r.email_url||"",application_id:r.id})),
   ...outreach.filter(o=>near(rg,all,o.created)).map(o=>({date:dubDay(o.created),kind:OUT_L[o.type]||"Message",company:o.company||"",role:o.role||"",person:o.person||"",email:o.email||"",result:OUT_S[o.status]||o.status||"",text:o.subject||o.message||o.note||"",link:o.draft_url||"",application_id:o.app_id||""}))].sort((a,b)=>b.date.localeCompare(a.date))},
 resumes:{l:"Resumes",cols:[["company","Company"],["role","Role"],["status","Status"],["score","ATS score","n"],["updated","Last change","d"],["file","File"],["text","","j"],["id","ApplyJet id"]],
  rows:(rg,all)=>resumes.filter(r=>near(rg,all,r.updated,r.created)).map(r=>({company:r.company||"",role:r.role||"",status:cap1(r.status),score:r.score==null||r.score===""?"":+r.score,updated:dubDay(r.updated||r.created),file:r.file||r.source_file||"",text:r.md||"",id:r.id})).sort((a,b)=>b.updated.localeCompare(a.updated))},
 companies:{l:"Companies",cols:[["company","Company"],["applications","Applications","n"],["roles","Roles"],["stages","Stages"],["best_fit","Best fit","n"],["locations","Locations"],["people","People"],["last_activity_at","Last change","t"]],
  rows:(rg,all)=>companies(all?rows:appsIn(rg)).map(c=>({company:c.name,applications:c.apps.length,roles:c.apps.map(a=>a.role).filter(Boolean).join("; "),stages:c.stages.map(x=>`${x.c.l} ${x.n}`).join("; "),best_fit:c.best||"",locations:c.locs.join("; "),people:c.contacts.map(x=>x.name).filter(Boolean).join("; "),last_activity_at:c.last}))},
 tasks:{l:"Tasks",cols:[["due_date","Due","d"],["state","State"],["task","What"],["company","Company"],["role","Role"],["stage","Stage"],["contact_name","Contact"],["application_id","Application id"]],
  rows:(rg,all)=>tasks().filter(x=>all||inR(x.due,rg)).map(x=>({due_date:x.due,state:{over:"Late",today:"Today",up:"Coming up"}[x.kind],task:"Follow up",company:x.r.company||"",role:x.r.role||"",stage:stageName(x.r),contact_name:x.r.contact_name||"",application_id:x.r.id}))},
 summary:{l:"Numbers",one:true,cols:[["metric","What"],["value","Number"],["from","From","d"],["to","To","d"]],
  rows:rg=>{const m=report(rg);return[["Applied",m.applied],["Interviews",m.interviews],["Offers",m.offers],["Rejections",m.rejections],["Replies",m.replies],["Response rate",m.response],["Average days to a reply",m.avgDays],["Scheduled days on target",`${m.hitN} of ${m.hitTot}`],["Daily target",m.target],["Follow-ups done",m.followups],["Jobs added",m.added],["Busiest day",m.busy],["People added, edited or contacted",m.contacts]].map(([metric,value])=>({metric,value:value==="–"?"":value,from:rg.from,to:rg.to}))}}};
const colsOf=id=>{const c=LISTS[id].cols;return typeof c==="function"?c():c};

/* ---------- periods: the ones from AJD, plus all time ---------- */
const PERS=[...PERIODS.filter(p=>p[0]!=="custom"&&p[0]!=="all"),["all","All time"],["custom","Own dates"]];
/* all time = from the first day in the data, so the numbers can still count days */
function span(){let a=today(),z=today();const see=v=>{const d=dubDay(v);if(!d)return;if(d<a)a=d;if(d>z)z=d};rows.forEach(r=>{[r.date,r.created,r.email_date].forEach(see);const l=actList(r);if(l[0])see(l[0].at)});contacts.forEach(c=>see(c.created));return{from:a,to:z}}

/* ---------- the choice: remembered on this device; what a button asked for counts only this once ---------- */
const DEF={per:"this_week",from:"",to:"",ds:["applications"],fmt:"csv"};
const clean=o=>{o={...DEF,...(o&&typeof o==="object"?o:{})};if(!PERS.some(p=>p[0]===o.per))o.per=DEF.per;o.ds=(Array.isArray(o.ds)?o.ds:[]).filter(k=>LISTS[k]);if(!o.ds.length)o.ds=DEF.ds.slice();if(!["csv","xlsx","json","sheet"].includes(o.fmt))o.fmt="csv";return o};
let x=clean(st0("aj-export",{})),say=null,busy=false,memo=null;
const pickX=p=>{Object.assign(x,p);say=null;st1("aj-export",clean({...st0("aj-export",{}),...p}));draw()};
const rangeX=()=>x.per==="all"?span():range(x.per,x.from,x.to);
/* rows of every list for the open period, worked out once per period */
function data(){const rg=rangeX(),key=[x.per,rg.from,rg.to].join();if(!memo||memo.key!==key||memo.rows!==rows||memo.res!==resumes)memo={key,rows,res:resumes,rg,out:{}};
  return{rg,list:id=>memo.out[id]||(memo.out[id]=LISTS[id].rows(rg,x.per==="all"))}}

/* ---------- writing the files ---------- */
let tf=null,tz="";const clockOf=()=>{if(AJD.TZ!==tz){tz=AJD.TZ;try{tf=new Intl.DateTimeFormat("en-GB",{timeZone:tz,hour:"2-digit",minute:"2-digit",hourCycle:"h23"})}catch(e){}}return tf};
const isDay=v=>/^\d{4}-\d{2}-\d{2}$/.test(v);
/* 2026-12-20 14:05, or only the day when the hour isn't known */
const dayTime=v=>{const s=String(v||"");if(!s||isDay(s))return s;const d=new Date(s);return isNaN(d)?s:dubDay(s)+" "+(clockOf()?tf.format(d):pad(d.getHours())+":"+pad(d.getMinutes()))};
const flat=(v,k)=>v==null||v===""?"":k==="b"?(v?"Yes":"No"):k==="d"?dubDay(v)||String(v):k==="t"?dayTime(v):typeof v==="object"?JSON.stringify(v):v;
const cell=v=>{if(typeof v==="number")return String(v);let s=String(v??"");if(/^[=@\t\r]/.test(s)||(/^[+-]/.test(s)&&!/^[+-]?[\d\s().-]+$/.test(s)))s="'"+s;return/[",\r\n;\t]|^\s|\s$/.test(s)?`"${s.replace(/"/g,'""')}"`:s};
const ajCsv=(heads,list)=>[heads,...list].map(r=>r.map(cell).join(",")).join("\r\n")+"\r\n";
const csvOf=(id,list)=>{const c=colsOf(id).filter(c=>c[2]!=="j");return ajCsv(c.map(c=>c[1]),list.map(o=>c.map(k=>flat(o[k[0]],k[2]))))};
const jsonOf=(parts,rg)=>JSON.stringify({app:"ApplyJet",kind:"lists",exported_at:nowISO(),timezone:AJD.TZ,period:{key:x.per,from:rg.from,to:rg.to},datasets:Object.fromEntries(parts.map(([id,list])=>[id,list.map(o=>Object.fromEntries(colsOf(id).filter(c=>c[0]!=="status_name").map(([k,,t])=>[k,t==="t"?isoAt(o[k]):o[k]??""])))]))},null,2);
/* real dates, numbers and links in Excel, so sorting and filters work */
const serial=s=>{const m=String(s).match(/^(\d{4})-(\d{2})-(\d{2})(?: (\d{2}):(\d{2}))?$/);return m?(Date.UTC(m[1],m[2]-1,m[3])-Date.UTC(1899,11,30))/864e5+((+m[4]||0)*60+(+m[5]||0))/1440:null};
function xCell(v,k){v=flat(v,k);if(v==="")return null;if(typeof v==="number")return{t:"n",v};if(k==="d"||k==="t"){const n=serial(v);if(n!=null)return{t:"n",v:n,z:/ /.test(v)?"ddd d mmm yyyy hh:mm":"ddd d mmm yyyy"}}
  const c={t:"s",v:String(v).slice(0,32767)};if(k==="u"&&safeUrl(v)&&v.length<2000)c.l={Target:v};return c}
async function excelOf(parts){const X=await needXlsx(),wb=X.utils.book_new(),at=(r,c)=>X.utils.encode_cell({r,c});
  parts.forEach(([id,list])=>{const cols=colsOf(id).filter(c=>c[2]!=="j"),ws={};cols.forEach((c,j)=>{ws[at(0,j)]={t:"s",v:c[1]}});list.forEach((o,i)=>cols.forEach((c,j)=>{const v=xCell(o[c[0]],c[2]);if(v)ws[at(i+1,j)]=v}));
    ws["!ref"]="A1:"+at(list.length,cols.length-1);ws["!autofilter"]={ref:ws["!ref"]};ws["!cols"]=cols.map(c=>({wch:Math.min(46,Math.max(c[1].length+3,c[2]==="d"?17:c[2]==="t"?23:0,...list.slice(0,200).map(o=>String(flat(o[c[0]],c[2])).length+1)))}));X.utils.book_append_sheet(wb,ws,LISTS[id].l)});
  wb.Props={Title:"ApplyJet export",Author:"ApplyJet"};return new Uint8Array(X.write(wb,{bookType:"xlsx",type:"array",compression:true}))}
const fileName=(part,ext,rg)=>`ApplyJet_${part}_${x.per==="all"?"all-time":perSlug(x.per,rg)}_${today()}.${ext}`;

/* ---------- everything: one JSON file with all that ApplyJet keeps. Import can bring the jobs, people and resumes back ----------
   The owner's file also holds every client: clients:{<id>:{client,data}}. With a client open the file is only about them (clCopy in 47_clients.js) */
const ALL=["applications","contacts","resumes","outreach","inspirations","requests","projects","workflow","agent_runs","agent_events","cloud_runs","settings","config"];
const readAll=c=>typeof c.get==="function"?c.get():new Promise((ok,no)=>c.onSnapshot(ok,no));
async function everything(){if(!dbRef){toast("Open ApplyJet on claude.ai, signed in, to save a backup");return}
  busy=true;say={t:"Collecting everything…"};draw();const out={},miss=[],theirs={},who=clientNow();
  if(who){let f=null;try{f=await clCopy(who)}catch(e){}const ok=f&&await saveFile(`ApplyJet-client-${slugOf(who.name)||who.id}-${today()}.json`,JSON.stringify(f,null,1)),n=k=>Object.keys(f.data[k]||{}).length;
    busy=false;say=ok?{t:`Backup saved: ${n("applications")} applications, ${n("resumes")} resumes and all the rest of ${who.name||who.id}.`,c:"green"}:f?null:{t:"Their data can't be read right now. Try again in a moment.",c:"red"};draw();return}
  for(const c of clients)try{const f=await clCopy(c);theirs[c.id]={client:f.client,data:f.data}}catch(e){miss.push(c.name||c.id)}
  for(const n of ALL)try{out[n]=Object.fromEntries((await readAll(dbRef.collection(n))).docs.map(d=>[d.id,d.data()]))}catch(e){miss.push(n)}
  if(miss.includes("applications"))out.applications=Object.fromEntries(rows.map(({id,...r})=>[id,r]));
  const ok=await saveFile(`ApplyJet_everything_${today()}.json`,JSON.stringify({app:"ApplyJet",kind:"everything",version:1,exported_at:nowISO(),timezone:AJD.TZ,data:out,clients:theirs},null,1));
  busy=false;const lost=miss.filter(n=>n!=="applications");say=ok?lost.length?{t:"Saved, but these lists could not be read: "+lost.join(", ").replace(/_/g," "),c:"orange"}:{t:`Backup saved: ${Object.keys(out.applications||{}).length} applications, ${Object.keys(out.resumes||{}).length} resumes${clients.length?`, ${clients.length} client${clients.length>1?"s":""}`:""} and all the rest.`,c:"green"}:null;draw()}

/* ---------- the sheet ---------- */
const fmts=()=>[["csv","CSV"],...(downloads?[["xlsx","Excel"]]:[]),["json","JSON"],...(ajConn.has("Google Drive")?[["sheet","Google Sheet"]]:[])];
function goLabel(n){const f=x.fmt;return f==="sheet"?(n>1?`Make ${n} Google Sheets`:"Make a Google Sheet"):!downloads?"Copy":f==="csv"?(n>1?`Save ${n} CSV files`:"Save CSV file"):f==="xlsx"?"Save Excel file":"Save JSON file"}
function draw(){const b=$("xpB");if(!b)return;const{rg,list}=data(),F=fmts();if(!F.some(f=>f[0]===x.fmt))x.fmt="csv";const n=x.ds.filter(k=>list(k).length).length;
  const day=(k,l)=>`<div class="irow noic itext"><label class="lab" for="xp-${k}">${l}</label><input class="tinp" type="date" id="xp-${k}" data-chg="xp-day" data-arg="${k}" value="${esc(rg[k])}"></div>`;
  const note=x.fmt==="csv"&&n>1&&downloads?`CSV makes ${n} files, one for each list. Excel puts them in one file.`:x.fmt==="sheet"?"Makes a new sheet in your Google Drive each time.":!downloads?"Files can't be saved in this view, so ApplyJet copies the text instead.":"";
  redraw(b,Kit.group("",[Kit.pick({l:"Period",val:x.per,act:"xp-per",opts:PERS}),x.per==="custom"?day("from","From")+day("to","To"):""],x.per==="all"?"Everything you have, whatever the date":rangeText(rg))
    +`<div class="xp-part"><h3 class="grp-h" id="xpDsL">What to include</h3><div class="toolbar" role="group" aria-labelledby="xpDsL">${Object.keys(LISTS).map(k=>`<button type="button" class="chipbtn" data-act="xp-ds" data-arg="${k}" aria-pressed="${x.ds.includes(k)}">${esc(LISTS[k].l)}${LISTS[k].one?"":` <span class="xp-n num">${list(k).length}</span>`}</button>`).join("")}</div></div>`
    +`<div class="xp-part"><h3 class="grp-h" id="xpFmtL">File type</h3><div class="seg ios xp-seg" role="group" aria-labelledby="xpFmtL" data-chg="xp-fmt">${F.map(f=>`<button type="button" data-pick="${f[0]}" aria-pressed="${f[0]===x.fmt}">${f[1]}</button>`).join("")}</div>${note?`<p class="grp-f">${esc(note)}</p>`:""}</div>`
    +`<div class="xp-say" role="status">${say?`<p data-c="${say.c||"gray"}">${esc(say.t)}${say.url?` <a href="${esc(say.url)}" target="_blank" rel="noopener">${esc(say.a||"Open it")}</a>`:""}</p>`:""}</div>`
    +Kit.group("",[downloads&&dbRef?Kit.nav({l:"Everything in one file",sub:clientId?"All about "+(clientNow().name||"this client")+", and nobody else":"A full backup: all lists, history and settings"+(clients.length?", with your clients":""),act:"xp-all"}):"",canEdit&&col?Kit.nav({l:"Bring in jobs from a file",sub:"CSV, Excel, LinkedIn or a CRM",act:"open-import"}):""].filter(Boolean)));
  b.querySelectorAll('[data-act="xp-all"]').forEach(e=>{e.disabled=busy});
  redraw($("ajSheetF"),`<button class="btn" type="button" data-act="xp-go"${!n||busy?" disabled":""}>${ico(x.fmt==="sheet"?"i-ext":downloads?"i-dl":"i-copy")}<span>${busy?"One moment…":n?goLabel(n):"Nothing in this period"}</span></button>`)}
async function go(){const{rg,list}=data(),parts=x.ds.map(id=>[id,list(id)]).filter(p=>p[1].length),part=parts.length>1?"lists":parts[0]&&(parts[0][0]==="contacts"?"people":parts[0][0]);if(!parts.length||busy)return;
  busy=true;say=null;draw();
  try{if(x.fmt==="sheet"){const made=[];for(const[id,l]of parts){const r=await ajConn.sheet(`ApplyJet ${LISTS[id].l.toLowerCase()}, ${rangeText(rg)}`,csvOf(id,l));if(r.err){say={t:r.err,c:"red"};break}made.push(r)}
      if(made.length&&!say)say={t:made.length>1?`${made.length} Google Sheets are in your Drive.`:"Your Google Sheet is ready.",c:"green",url:made.length>1?"https://drive.google.com/drive/recent":made[0].url,a:made.length>1?"Open Google Drive":"Open it"}}
    else if(!downloads)await copyText(x.fmt==="json"?jsonOf(parts,rg):parts.map(([id,l])=>csvOf(id,l)).join("\r\n"),"Copied. Paste it into a sheet or a text file");
    else if(x.fmt==="csv")for(const[id,l]of parts){if(!await saveFile(fileName(id==="contacts"?"people":id,"csv",rg),"\uFEFF"+csvOf(id,l)))break}
    else if(x.fmt==="json")await saveFile(fileName(part,"json",rg),jsonOf(parts,rg));
    else{let buf;try{buf=await excelOf(parts)}catch(e){if(e&&e.code==="no_lib"){say={t:"Excel files can't be made right now. Check your internet connection, or use CSV.",c:"red"};return}throw e}await saveFile(fileName(part,"xlsx",rg),buf)}}
  catch(e){console.warn(e);say={t:"That didn't work: "+(e&&e.message||"try again"),c:"red"}}
  finally{busy=false;draw()}}
function openExport(ds,per,fmt){x=clean(st0("aj-export",{}));say=null;memo=null;if(LISTS[ds])x.ds=[ds];if(per&&PERS.some(p=>p[0]===per.per))Object.assign(x,{per:per.per,from:per.from||"",to:per.to||""});if(fmt)x.fmt=fmt;
  openSheet({title:"Export",body:`<div class="xp" id="xpB"></div>`,foot:" "});draw();
  if(!downloads&&window.claude&&window.claude.use)window.claude.use("downloads").then(d=>{if(d&&!downloads)downloads=d;draw()}).catch(()=>{});
  ajConn.read().then(draw)}
document.addEventListener("click",e=>{const o=e.target.closest("[data-open-export]");if(!o||o.disabled)return;const rep=o.dataset.exportDs==="summary"||o.closest("#reportView");openExport(o.dataset.exportDs||"",rep&&window.AJ&&AJ.reportPeriod?AJ.reportPeriod():null)});
onAct("xp-per",(b,e,v)=>pickX(v==="custom"&&!x.from?{per:v,...range("this_month"),to:today()}:{per:v}));
onAct("xp-day",(b,e,v)=>pickX({per:"custom",[b.dataset.arg]:v}));
onAct("xp-ds",b=>{const k=b.dataset.arg,on=x.ds.includes(k);if(on&&x.ds.length===1){toast("Keep at least one list");return}pickX({ds:Object.keys(LISTS).filter(i=>i===k?!on:x.ds.includes(i))})});
onAct("xp-fmt",(b,e,v)=>pickX({fmt:v}));
onAct("xp-go",go);
onAct("xp-all",()=>{if(!busy)everything()});
document.addEventListener("aj:rows",()=>{if($("xpB")&&$("ajSheet").classList.contains("on"))draw()});
window.ajCsv=ajCsv;window.openExport=openExport;window.AJ=Object.assign(window.AJ||{},{openExport});
})();

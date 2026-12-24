/* ---------- Tidy up: what is left over in the data, one button for each kind, and Undo ----------
   openTidy() opens it; any button with data-act="tidy" does the same. Looking changes nothing. The kinds:
     late   a rejection came by email, but the job is still open               they become Rejected
     twin   the same job is here more than once                                one stays and gets what the others know
     runs   mail checks of the cloud that found nothing, older than a week     removed
     done   finished requests and agent records, older than a month            removed
   late and twin belong to the person who is open. runs and done are shared by everybody, so they only show with the owner's own data.
   The same job = the same link of its own (dupLink in 22_add.js), or the same company and role. Two openings on one job site, two places,
   or two applications sent on different days stay apart. A tick can be taken off for a job that should stay as it is. */
(()=>{
const{human,today,addD,dubDay}=AJD;
const many=(n,one,more)=>n+" "+(n===1?one:more||one+"s"),name=r=>[r.role,r.company].filter(Boolean).join(" at ")||"A job without a name";
/* how far a job has come. Of two that are the same the furthest one stays */
const FAR={shortlisted:0,tailored:1,skipped:2,closed:2,dropped:2,applied:3,interview:4,rejected:5,offer:6};
const WEEK=()=>addD(today(),-7),MONTH=()=>addD(today(),-30);
const blank=v=>v==null||v===""||(Array.isArray(v)&&!v.length)||(cfgIsObj(v)&&!Object.keys(v).length);
let runs=null,off=new Set(),busy="",n=0,total=0,last=null,say=null;
const forget=()=>{runs=null;off=new Set();last=null;say=null};onClient(forget);
clientAsk(()=>busy?"Tidy up is still working. Wait a moment, then try again.":"");

/* ---------- what is left over ---------- */
const late=()=>rows.filter(r=>r.email_tone==="negative"&&!CLOSED.has(r.status)&&r.status!=="offer"&&!(r.date&&r.email_date&&dubDay(r.date)>dubDay(r.email_date)));
const words=s=>new Set(dupKey(s).split(" ").filter(w=>w.length>3&&!/^(ireland|remote|hybrid|office|county)$/.test(w)));
const host=u=>{try{return new URL(u).hostname.replace(/^www\./,"")}catch(e){return""}};
/* two jobs that look the same but are not */
function apart(a,b){if(SENT.has(a.status)&&SENT.has(b.status)&&a.date&&b.date&&Math.abs(dDays(a.date,b.date))>3)return true;
  const x=dupLink(a.link),y=dupLink(b.link);if(x&&x===y)return false;if(x&&y&&host(a.link)===host(b.link))return true;
  const p=words(a.location),q=words(b.location);return p.size>0&&q.size>0&&![...p].some(w=>q.has(w))}
const dDays=(a,b)=>daysBetween(String(a).slice(0,10),String(b).slice(0,10));
function twins(){const by=new Map(),set=new Map(),out=[];const put=(k,r)=>{if(k)(by.get(k)||by.set(k,[]).get(k)).push(r)};
  rows.forEach(r=>{const l=dupLink(r.link),c=dupKey(r.company),t=dupKey(r.role);put(l&&"l "+l,r);put(c&&t&&"n "+c+"|"+t,r)});
  by.forEach(list=>{const groups=[];list.forEach(r=>{const g=groups.find(g=>g.every(x=>!apart(x,r)));g?g.push(r):groups.push([r])});groups.filter(g=>g.length>1).forEach(g=>{
    /* a job that is already in a group brings the two groups together */
    const all=new Set(g);g.forEach(r=>(set.get(r.id)||[]).forEach(x=>all.add(x)));if([...all].some(a=>[...all].some(b=>a!==b&&apart(a,b))))return;all.forEach(r=>set.set(r.id,all))})});
  new Set(set.values()).forEach(g=>{const full=r=>Object.values(r).filter(v=>!blank(v)).length;const l=[...g].sort((a,b)=>(FAR[b.status]??0)-(FAR[a.status]??0)||(b.date?1:0)-(a.date?1:0)||full(b)-full(a)||String(a.created||"").localeCompare(String(b.created||"")));out.push({id:l[0].id,keep:l[0],rest:l.slice(1)})});return out}
/* a run says nothing when it only looked at the mail and every count in it is empty */
const RUN=new Set(["id","mode","ok","started","finished","ended","summary","trigger","duration_min","session_url","client"]);
const dayOf=r=>dubDay(r.started||r.ts||r.finished||r.ended||r.done_at||r.updated||r.created);
const idle=r=>r.ok!==false&&r.trigger!=="manual"&&!/^(full|requests)$/.test(r.mode||"")&&/\bno\b|nothing/i.test(r.summary||"no")&&Object.keys(r).every(k=>RUN.has(k)||blank(r[k])||r[k]===0||r[k]===false);
const old=(r,d)=>{const x=dayOf(r);return!!x&&x<d};
function shared(){if(clientId||!dbRef)return{runs:[],done:[]};
  const bad=e=>/^(error|bug)$/i.test(e.level||"")&&!/^(fixed|resolved|closed|done)$/i.test(e.status||"")&&!e.fixed_at;
  return{runs:(runs||[]).filter(r=>idle(r)&&old(r,WEEK())).map(r=>["cloud_runs",r]),
    done:[...reqAll.filter(r=>/^(done|failed|cancelled)$/.test(r.status||"")&&old(r,MONTH())).map(r=>["requests",r]),...runAll.filter(r=>!/^(running|working|pending)$/i.test(r.status||"")&&old(r,MONTH())).map(r=>["agent_runs",r]),...eventAll.filter(r=>!bad(r)&&old(r,MONTH())).map(r=>["agent_events",r])]}}
/* the page itself only follows the last 60 runs, so all of them are read once when the sheet opens */
async function readRuns(){if(clientId||!dbRef)return;const db=dbRef;try{const s=await db.all.collection("cloud_runs").get();if(db===dbRef)runs=s.docs.map(d=>({id:d.id,...d.data()}))}catch(e){if(db===dbRef)runs=cloudRuns.slice()}draw()}

/* ---------- changing: a few at a time, slower when the database asks for it ---------- */
const SLOW=/^(resource_exhausted|unavailable|rate_limited|aborted|deadline_exceeded|internal)$/;
async function each(list,fn){let i=0;const bad=[];n=0;total=list.length;draw();
  const one=async()=>{while(i<list.length){const x=list[i++];for(let k=0;;k++)try{await fn(x);break}catch(e){if(SLOW.test(String(e&&e.code||""))&&k<6){await new Promise(r=>setTimeout(r,Math.min(12000,500*2**k)));continue}noteDenied(e);bad.push([x,e]);break}n++;if(n%5===0||n===total)draw()}};
  await Promise.all([one(),one(),one(),one(),one()]);return bad}
const copy=r=>{const{id,...d}=r;return Object.fromEntries(Object.entries(d).filter(([,v])=>v!==undefined))};
/* steps: [{c,id,up}|{c,id,del:true}], done in two rounds: first what changes, then what goes. back: the documents as they were */
async function doIt(kind,steps,back,text){if(busy)return;if(!canEdit){roMsg();return}if(!dbRef){toast("Sign in to claude.ai to save changes");return}
  const db=dbRef,at=(c,id)=>SHARED.has(c)?db.all.doc(c+"/"+id):db.doc(c+"/"+id);busy=kind;say=null;last=null;
  const fail=await each(steps.filter(s=>!s.del),s=>at(s.c,s.id).update(s.up)),miss=new Set(fail.map(([s])=>s.of).filter(Boolean));
  const gone=await each(steps.filter(s=>s.del&&!miss.has(s.of)),s=>at(s.c,s.id).delete()),bad=[...fail,...gone],lost=new Set(bad.map(([s])=>s.c+"/"+s.id));busy="";
  if(runs)runs=runs.filter(r=>!steps.some(s=>s.del&&s.c==="cloud_runs"&&s.id===r.id&&!lost.has("cloud_runs/"+s.id)));
  const units=new Set(steps.map(s=>s.of||s.c+"/"+s.id)),not=new Set(bad.map(([s])=>s.of||s.c+"/"+s.id)),good=units.size-not.size;
  if(good)last={db,at,list:back.filter(b=>!lost.has(b.c+"/"+b.id)&&!miss.has(b.of)),t:text(good)};
  if(bad.length)say={t:`${many(not.size,"of them","of them")} could not be saved: ${isDeniedErr(bad[0][1])?"your account can only look, not change":bad[0][1]&&(bad[0][1].message||bad[0][1].code)||"no answer from the database"}`,c:"red"};
  if(!isOpen()&&last)toast(last.t,undo);draw()}
const SHARED=new Set(["cloud_runs","requests","agent_runs","agent_events"]);
async function undo(){const l=last;if(!l||busy)return;if(l.db!==dbRef){toast("Open the same person again to undo this");return}busy="undo";last=null;const bad=await each(l.list,b=>l.at(b.c,b.id).set(b.d));busy="";
  if(runs)runs.push(...l.list.filter(b=>b.c==="cloud_runs").map(b=>({id:b.id,...b.d})));say=bad.length?{t:many(bad.length,"record")+" could not be put back. Try again.",c:"red"}:{t:"It is as it was before",c:"green"};if(bad.length)last={...l,list:bad.map(([b])=>b)};if(!isOpen())toast(say.t);draw()}

function goLate(){const l=late().filter(r=>!off.has(r.id));if(!l.length)return;
  doIt("late",l.map(r=>{const p=stagePatch(r,"rejected","The rejection came by email");/* the day it was sent isn't known: better empty than today */if(!r.date)delete p.date;delete p.follow_up;return{c:"applications",id:r.id,up:p}}),l.map(r=>({c:"applications",id:r.id,d:copy(r)})),k=>many(k,"job")+" set to "+LABEL.rejected)}
/* the one that stays: its own values win, empty boxes are filled, the history becomes one list */
const MAIL=["email_date","email_tone","email_summary"],OWN=new Set(["id","status","board_stage","stage","activity","notes","custom","created","updated","updatedAt","imported","priority",...MAIL]);
function merged(g){const k=g.keep,up={},all=[k,...g.rest],now=nowISO();
  g.rest.forEach(r=>{Object.keys(r).forEach(f=>{if(OWN.has(f)||/^follow/.test(f)&&r.status!==k.status)return;if(blank(k[f])&&blank(up[f])&&!blank(r[f]))up[f]=r[f]});
    if(cfgIsObj(r.custom)){const c=Object.fromEntries(Object.entries(r.custom).filter(([f,v])=>!blank(v)&&blank((k.custom||{})[f])));if(Object.keys(c).length)up.custom={...c,...up.custom}}
    const t=String(r.notes||"").trim(),had=up.notes??String(k.notes||"");if(t&&!had.includes(t))up.notes=(had?had+"\n":"")+t});
  const mail=all.filter(r=>r.email_date||r.email_summary).sort((a,b)=>String(b.email_date||"").localeCompare(String(a.email_date||"")))[0];if(mail&&mail!==k)MAIL.forEach(f=>{if(!blank(mail[f]))up[f]=mail[f]});
  const born=all.map(r=>r.created).filter(Boolean).sort()[0];if(born&&born!==k.created)up.created=born;
  const seen=new Set(),act=all.flatMap(actList).filter(a=>{const x=[a.at,a.type,a.to,a.note].join("|");return!seen.has(x)&&seen.add(x)}).sort((a,b)=>String(a.at||"").localeCompare(String(b.at||"")));
  up.activity=[...act,{type:"note",from:null,to:null,note:`Joined with ${many(g.rest.length,"double")}`,at:now}].slice(-300);up.updated=now;return up}
function goTwin(){const l=twins().filter(g=>!off.has(g.id));if(!l.length)return;const steps=[],back=[],of=g=>"g "+g.id;
  const keep=(c,r,g)=>{if(!back.some(b=>b.c===c&&b.id===r.id))back.push({c,id:r.id,d:copy(r),of:of(g)})};
  l.forEach(g=>{keep("applications",g.keep,g);steps.push({c:"applications",id:g.keep.id,up:merged(g),of:of(g)});
    g.rest.forEach(r=>{[["contacts",contacts],["outreach",outreach],["resumes",resumes]].forEach(([c,list])=>list.filter(x=>x.app_id===r.id).forEach(x=>{keep(c,x,g);steps.push({c,id:x.id,up:{app_id:g.keep.id},of:of(g)})}));
      keep("applications",r,g);steps.push({c:"applications",id:r.id,del:true,of:of(g)})})});
  doIt("twin",steps,back,k=>many(k,"job")+" joined")}
const goAway=kind=>{const l=shared()[kind];if(l.length)doIt(kind,l.map(([c,r])=>({c,id:r.id,del:true})),l.map(([c,r])=>({c,id:r.id,d:copy(r)})),k=>many(k,kind==="runs"?"empty mail check":"old record")+" removed")};

/* ---------- the sheet ---------- */
const isOpen=()=>!!$("tyB")&&$("ajSheet").classList.contains("on");
const btn=(l,act,cls)=>`<button type="button" class="btn${cls||""}" data-act="${act}"${busy||!canEdit?" disabled":""}><span>${esc(l)}</span></button>`;
const going=k=>busy===k?`${n} of ${total}…`:"";
const line=(id,t,s,open)=>`<li class="chk"><input type="checkbox" id="ty-${esc(id)}" data-chg="ty-tick" data-arg="${esc(id)}"${off.has(id)?"":" checked"}${busy||!canEdit?" disabled":""}><label class="lab" for="ty-${esc(id)}">${esc(t)}<small>${esc(s)}</small></label><button type="button" class="ib2" data-act="ty-open" data-arg="${esc(open)}" aria-label="Open ${esc(t)}">${ico("i-chev")}</button></li>`;
function part(kind,title,why,list,row,go){if(!list.length)return"";const on=list.filter(x=>!off.has(x.id)).length;
  return`<section class="grp" data-kind="${kind}"><h3 class="grp-h">${esc(title)}</h3><p class="grp-f">${esc(why)}</p><ul class="im-list">${more.take("ty-"+kind,list,4,draw).map(row).join("")}</ul>${more.foot("ty-"+kind)}${on||busy===kind?btn(going(kind)||go(on),"ty-"+kind):""}</section>`}
function draw(){const b=$("tyB");if(!b)return;const L=late(),W=twins(),S=shared(),wait=!clientId&&dbRef&&!runs;const place=r=>[LABEL[stageKey(r)],r.date?fmt(r.date):"",r.location].filter(Boolean).join(" · ");
  const res=last?`<div class="grp-b">${Kit.row({l:last.t,right:btn("Undo","ty-undo"," ghost sm")})}</div>`:say?`<p class="cx-say" data-c="${say.c}" role="${say.c==="red"?"alert":"status"}">${esc(say.t)}</p>`:busy==="undo"?`<p class="cx-say" role="status">Putting it back: ${n} of ${total}…</p>`:"";
  const away=[["runs","mail check that found nothing","mail checks that found nothing","Older than a week"],["done","finished record","finished records","Requests and agent records, older than a month"]].filter(([k])=>S[k].length||busy===k).map(([k,o,m,s])=>Kit.row({l:many(S[k].length,o,m),sub:s,right:btn(going(k)||"Remove","ty-"+k," ghost sm")}));
  const parts=part("late","Rejected by email, still open","Untick a job that should stay as it is.",L,r=>line(r.id,name(r),[r.email_date?fmt(r.email_date):"",String(r.email_summary||"").replace(/\s+/g," ").slice(0,110)].filter(Boolean).join(": "),r.id),k=>`Set ${k} to ${LABEL.rejected}`)
    +part("twin","The same job, more than once","The furthest one stays and gets what the others know.",W,g=>line(g.id,name(g.keep),[g.keep,...g.rest].map(place).join("  and  "),g.keep.id),k=>k===1?"Make it one":`Make ${k} pairs one`)
    +(away.length?Kit.group("Old records",away):"");
  redraw(b,(res||"")+(parts||(wait?`<p class="grp-f" role="status">Looking…</p>`:`<div class="ty-ok">${ico("i-check")}<b>All tidy</b><p class="sub">No doubles, no old records.</p></div>`)))}
function openTidy(){if(!busy){off=new Set();say=null;runs=null}openSheet({title:"Tidy up",body:`<div class="ty" id="tyB"></div>`});draw();if(!busy)readRuns()}
onAct("tidy",openTidy);onAct("ty-late",goLate);onAct("ty-twin",goTwin);onAct("ty-runs",()=>goAway("runs"));onAct("ty-done",()=>goAway("done"));onAct("ty-undo",undo);
onAct("ty-tick",(b,e,on)=>{const k=b.dataset.arg;on?off.delete(k):off.add(k);draw()});
onAct("ty-open",b=>{const id=b.dataset.arg;closeSheet();openDrawer(id)});
document.addEventListener("aj:rows",()=>{if(isOpen()&&!busy)draw()});
window.openTidy=openTidy;
/* for the tests */
window.AJ=Object.assign(window.AJ||{},{tidy:()=>({late:late().map(r=>r.id),twins:twins().map(g=>[g.keep.id,...g.rest.map(r=>r.id)]),runs:shared().runs.length,done:shared().done.length})});
})();

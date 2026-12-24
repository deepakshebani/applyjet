/* ---------- Workflow: every step of an application, folded. The numbered list is also the picture ----------
   Title and one line of each step are written here and follow your settings (limits, places, what happens when a resume is ready).
   What Claude saved about a step in the "workflow" collection is shown inside that step instead of the text here, so nothing is there twice;
   a saved step that fits none of these gets its own place in the list. Sources: docs/applyjet_process.md, docs/resume_rules.md.
   flow and pool are filled by 90_boot.js and also read by 33_quick_resume.js (the saved prompt) and 35_tailor.js (the projects). */
let flow=[],pool=[];
const WF_STEPS=[
  {id:"find",c:"blue",t:"Find jobs",s:()=>"New jobs from the last 7 days",d:o=>["It looks on company job boards, LinkedIn, Indeed and the web.",`Places: ${o.places}. Job types: ${o.types}.`,"It leaves out jobs you already have here, jobs that need another language, 5 or more years or a senior title, and jobs your work rights don't cover."]},
  {id:"open",c:"blue",t:"Check that it is open",s:()=>"Closed jobs stop here",d:()=>["It opens the job page. A closed job gets no resume.","It saves the whole job ad and its 25 most important words.","It looks again after 3 days and right before sending."]},
  {id:"fit",c:"blue",t:"Score the fit",s:()=>"4 out of 5 or more goes on",d:o=>["It compares the job with your profile, point by point, and gives 1 to 5. Here you see it as a number up to 100: 4 out of 5 is 80.","From 3.5 to 3.9 it goes on only when you give a reason. Below that it stops.",o.fit>80?`Your plan asks for ${o.fit} or more.`:""]},
  {id:"write",c:"purple",t:"Write the resume",s:o=>`A new one for each job, ${o.pages} at most`,d:()=>["Only true facts from your profile.","It uses the words of the job ad where they are true for you.","Up to 3 projects, and only those that fit the job.","Nothing about visas or work permits."]},
  {id:"human",c:"purple",t:"Make it sound like you",s:()=>"Plain words, nothing that sounds like AI",d:()=>["Plain verbs such as ran, built, sold and won, and numbers instead of big words.","No long dashes, and lines that start in different ways."]},
  {id:"check",c:"purple",t:"Check the resume",s:o=>`ATS score ${o.ats} or more, ${o.words}% of the keywords`,d:o=>[`ATS score: ${o.ats} at least, ${o.aim} is the aim.`,`At least ${o.words}% of the 25 words from the job ad.`,`${o.pages} at most, and nothing that isn't true.`,"When a check fails it writes that part again. When no true word is left to add and the score is still too low, you decide."]},
  {id:"letter",c:"purple",t:"Write a cover letter",s:()=>"Only when the form asks for one",d:()=>["220 to 300 words: a real reason for this company and two results with numbers.","The same rules as for the resume."]},
  {id:"apply",c:"green",t:"Apply",s:o=>o.auto?"It sends the application after every check passes":"It waits for your OK, you send it",you:o=>!o.auto,d:o=>["It fills in the form with your standard answers and adds the Word file.","It ticks only what is required, never adverts or job alerts.",o.auto?"It sends the form and keeps a picture of the confirmation page.":"Everything is ready: you check it and send it on the employer's page.","At a sign-in, a code, a CAPTCHA or a question it can't answer it stops and tells you."]},
  {id:"track",c:"orange",t:"Keep track",s:o=>`On your board, with a follow-up after ${o.days} days`,d:()=>["It saves the date, the resume and the answers it gave.","It sets the date for the follow-up."]},
  {id:"watch",c:"orange",t:"Watch for replies",s:()=>"It reads Gmail and drafts your follow-ups",d:()=>["It finds replies from employers and marks the job: interview, offer or rejected.","It never sends, deletes or marks an email.","It drafts follow-ups and messages. You send them."]}];
/* which step a saved title belongs to. The first match counts, so the special ones come first */
const WF_FIT=[["letter",/letter/i],["human",/human|sound/i],["check",/gate|\bats\b|\bqa\b|(check|score|test).*(resume|cv)|(resume|cv).*(check|score|test)/i],["write",/resume|\bcv\b/i],["open",/open|check|read|descri/i],["fit",/evaluat|\bfit\b|score/i],["find",/find|search|shortlist/i],["apply",/apply|submit|send/i],["watch",/gmail|monitor|repl|follow/i],["track",/track|\blog\b|save/i]];
const wfOpen=new Set();
function wfSteps(){const out=WF_STEPS.map(x=>({...x}));let at=-1;
  for(const L of flow.filter(d=>!d.kind&&d.title&&((d.steps||[]).length||d.goal)).sort((a,b)=>(a.order||0)-(b.order||0))){const name=String(L.title).replace(/^\s*\d+[.)]\s*/,""),m=WF_FIT.find(x=>x[1].test(name)),hit=m&&out.find(x=>x.id===m[0]&&!x.live);
    if(hit){hit.live=L;at=out.indexOf(hit)}else out.splice(++at,0,{id:"own-"+(L.id||name),c:"gray",t:name,s:()=>L.goal||"",live:L})}
  return out}
function renderFlow(){const box=$("wfList");if(!box||!viewOn("flow"))return;const lim=cfg("resume").limits||{},S=window.ajSched?window.ajSched():{};
  const o={pages:(lim.pages||2)+(lim.pages===1?" page":" pages"),ats:lim.ats||85,aim:Math.max(lim.aim||90,lim.ats||85),words:lim.keywords||95,auto:S.mode==="auto_submit",fit:S.min_fit||0,days:followDays(),places:World.planText(S),types:(S.job_families||[]).join(", ")||"all"};
  const txt=x=>esc(x).replace(/`([^`]+)`/g,"<code>$1</code>"),ul=l=>l.length?`<ul>${l.map(x=>`<li>${txt(x)}</li>`).join("")}</ul>`:"",list=wfSteps();
  cloudPaint("wfList",list.map((x,i)=>{const on=wfOpen.has(x.id),L=x.live,sub=x.s(o).replace(/`/g,"");
    return`<li data-c="${x.c}"><button type="button" class="wf-h" data-act="wf-open" data-arg="${esc(x.id)}" aria-expanded="${on}"><span class="wf-n">${i+1}</span><span class="lab">${esc(x.t)}${sub?`<small>${esc(sub)}</small>`:""}</span>${x.you&&x.you(o)?`<span class="tag">You</span>`:""}${ico("i-chev","chev")}</button>${on?`<div class="wf-b">${L?`${L.goal&&L.goal!==sub?`<p>${txt(L.goal)}</p>`:""}${ul(L.steps||[])}${(L.rules||[]).length?`<div class="rules">${L.rules.map(r=>`<span class="rule">${txt(r)}</span>`).join("")}</div>`:""}`:ul(x.d(o).filter(Boolean))}</div>`:""}</li>`}).join(""));
  const all=list.every(x=>wfOpen.has(x.id));$("wfAll").textContent=all?"Close all":"Open all"}
onAct("wf-open",b=>{const k=b.dataset.arg;wfOpen.has(k)?wfOpen.delete(k):wfOpen.add(k);renderFlow()});
onAct("wf-all",()=>{const l=wfSteps(),all=l.every(x=>wfOpen.has(x.id));wfOpen.clear();if(!all)l.forEach(x=>wfOpen.add(x.id));renderFlow()});
onView("flow",renderFlow);onCfg(["resume"],()=>renderFlow());document.addEventListener("aj:sched",()=>renderFlow());

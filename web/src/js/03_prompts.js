/* ---------- prompts, agents and skills: friendly names for what lives in the repo ----------
   Text comes from prompts/*.md, .claude/agents/*.md and .claude/skills/*. Changes made in Customize go to the settings store,
   and the command line tools read them from there too (tools/config.py). */
const PROMPT_INFO={
  resume:["Resume","How every tailored resume is written","i-doc"],
  cover_letter:["Cover letter","A tailored letter for one job","i-doc"],
  jd_analysis:["Read a job ad","Pulls the must-haves and keywords out of a job ad","i-search"],
  humanise:["Make it sound human","Rewrites lines that sound like AI","i-star"],
  cold_email:["Cold email","A short email to a recruiter or hiring manager","i-send"],
  referral:["Referral ask","A LinkedIn note asking for a referral","i-users"],
  follow_up:["Follow-up email","A nudge after applying or after an interview","i-send"],
  inspiration_analysis:["Learn from a hired resume","Finds the style that worked for someone else","i-star"],
  assistant:["Assistant","How the chat helper answers","i-agent"]};
const AGENT_INFO={coordinator:["Coordinator","Runs the whole session"],scout:["Scout","Finds new jobs"],screener:["Screener","Checks and scores each job"],"resume-writer":["Resume writer","Writes the tailored resume"],"resume-qa":["Resume checker","Checks every resume before it is sent"],"ats-hound":["ATS Hound","Scores the resume against the job ad"],"cover-letter-writer":["Letter writer","Writes the cover letter"],"apply-assistant":["Apply assistant","Fills in the application form"],"inbox-monitor":["Inbox monitor","Reads employer replies"],tracker:["Tracker","Keeps the dashboard up to date"],"outreach-drafter":["Email writer","Drafts emails and referral asks"],"interview-coach":["Interview coach","Prepares you for interviews"],"salary-scout":["Salary scout","Finds a fair salary range"],brain:["Fixer","Finds and repairs failed runs"]};
const SKILL_INFO={"cv-forge":["CV Forge","Writes the resume"],"ats-hound":["ATS Hound","Scores the resume"],"job-eval":["Job check","Scores a job from 1 to 5"]};
const regItems=(list,info,order)=>{const o=Object.keys(info);return list.map(x=>({...x,name:(info[x.id]||[])[0]||x.name||x.id,note:(info[x.id]||[])[1]||x.note||"",long:x.note||"",ico:(info[x.id]||[])[2]||"",on:true})).sort((a,b)=>{const i=o.indexOf(a.id),j=o.indexOf(b.id);return(i<0?99:i)-(j<0?99:j)})};
cfgRegister("prompt",regItems(AJDEF.prompts,PROMPT_INFO));
cfgRegister("agent",regItems(AJDEF.agents,AGENT_INFO));
cfgRegister("skill",regItems(AJDEF.skills,SKILL_INFO));

/* the person's own facts, always from Customize > Your profile */
const pf=()=>cfg("profile");
/* a client's name, email, phone and city also stand in their record; the profile wins */
const pfVal=k=>{const x=(pf().contact||[]).find(i=>i.field===k);const c=x?null:clientNow();return x?String(x.value||""):c&&["email","phone","city"].includes(k)?String(c[k]||""):""};
/* NORA BYRNE on the resume, Nora Byrne everywhere else */
const pfName=()=>{const n=String(pf().name||(clientNow()||{}).name||"").trim();return n&&n===n.toUpperCase()?n.toLowerCase().replace(/(^|[\s'-])\p{L}/gu,m=>m.toUpperCase()):n||"You"};
const pfFirst=()=>pfName().split(/\s+/)[0];
/* the contact line on resumes and letters, in the order picked in Customize > Resume format */
function pfLine(sep){const R=cfg("resume");return(R.contact||[]).map(pfVal).filter(Boolean).join(sep||R.contact_sep||"  |  ")}

/* Build the text for the AI from a prompt.
   vars: {role,company,name,job_link,jd,...}: fills {{role}}, {{company}} and so on; the longest texts go under "WHAT YOU HAVE".
   opts: {out:"the exact answer format the screen needs", paste:"text for the prompt's PASTE place", facts:false to leave the profile out} */
function promptText(id,vars,opts){vars=vars||{};opts=opts||{};const p=cfgItem("prompt",id);let t=String(p&&p.text||"");const used=new Set();
  const key=s=>s.toLowerCase().replace(/[^a-z0-9]+/g," ").trim().split(" ")[0];
  t=t.replace(/\{\{([^}]*)\}\}/g,(m,a)=>{const alt=(a.match(/\bor\s+"([^"]*)"/)||[])[1];const w=key(a.replace(/\bor\s+".*$/,""));const hit=Object.keys(vars).find(k=>key(k.replace(/_/g," "))===w||(w==="person"&&k==="name"));const v=hit!=null?String(vars[hit]||"").trim():"";if(hit!=null)used.add(hit);return v||alt||(w==="job"?"link not given":"not given")});
  let n=0;t=t.replace(/<<<PASTE[\s\S]*?>>>/g,()=>{const a=[].concat(opts.paste||[]);return n<a.length?a[n++]:"(see below)"});
  const rest=Object.keys(vars).filter(k=>!used.has(k)&&String(vars[k]??"").trim());
  const have=[];if(opts.facts!==false){have.push("FACTS ABOUT THE CANDIDATE (the only facts you may use):\n"+pf().facts);if(pf().rules)have.push("RULES THE CANDIDATE SET:\n"+pf().rules)}
  rest.forEach(k=>have.push(k.replace(/_/g," ").toUpperCase()+":\n"+vars[k]));
  return"You are working inside the ApplyJet dashboard. You have no files or tools here: where the instructions name a file such as profile/facts.md, use the text under WHAT YOU HAVE. Skip steps that save files or run commands.\n\nINSTRUCTIONS:\n"+t+(have.length?"\n\nWHAT YOU HAVE:\n"+have.join("\n\n"):"")+(opts.out?"\n\nANSWER FORMAT (this wins over any other format above):\n"+opts.out:"")}

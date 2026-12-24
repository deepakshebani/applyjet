/* ---------- resumes and the AI: the one place that asks for a resume, better wording or a letter (used by 33, 37 and 42) ----------
   tailorRules()        the projects and certificates the AI may pick from
   resWrite({...})      a resume for one job ad; with md: a better version of that resume        prompt "resume"
   resSound(md,lines)   the same resume, only the lines that sound like AI written again         prompt "humanise"
   resLetter({...})     a cover letter                                                           prompt "cover_letter"
   resAsk(text,o)       any other question. o: json, title and why (what this copy and paste round is for), signal, onText, tier
   resErr(error)        what went wrong and what to do, in plain words
   resWait(test,ms)     waits until test() is true, at most ms: Claude and the connectors may join a few seconds after the page
   resGrow(textarea)    makes a text box as tall as its text, so nothing scrolls inside it
   They work with Claude in the page and, through copy and paste, with any other AI (02_ai.js). Nothing here saves anything. */

/* projects: the list from Workflow first, then the longer list that comes with the app */
function tailorRules(){const list=[...(pool||[])].sort((a,b)=>(a.order||0)-(b.order||0)).filter(p=>p.name).map(p=>`- ${p.name}${[p.source,p.when].filter(Boolean).length?" ("+[p.source,p.when].filter(Boolean).join(", ")+")":""}: ${p.summary||""}${p.link?" "+p.link:""}${(p.use_for||[]).length?" [fits: "+p.use_for.join(", ")+"]":""}`).join("\n");
  return[list&&"PROJECTS THE CANDIDATE PICKED (their facts are exact):\n"+list,AJDEF.projects_text,AJDEF.certs_text&&"CERTIFICATIONS:\n"+AJDEF.certs_text].filter(Boolean).join("\n\n")}

const resWait=(ok,ms)=>new Promise(r=>{const t0=Date.now();(function f(){ok()||Date.now()-t0>(ms||4000)?r():setTimeout(f,150)})()});
function resGrow(t){if(!t||CSS.supports("field-sizing","content"))return;const y=scrollY;t.style.height="auto";t.style.height=t.scrollHeight+t.offsetHeight-t.clientHeight+"px";if(scrollY!==y)scrollTo({top:y,behavior:"instant"})}
const resFail=code=>Object.assign(new Error(code),{code});
function resAsk(input,o){o=o||{};if(!sample)return Promise.reject(resFail("no_ai"));
  const opts={cache:false,modelTier:o.tier||"default"};if(o.signal)opts.signal=o.signal;if(o.onText)opts.onText=o.onText;
  /* another AI: its copy and paste window says what this round is for */
  if(aiMode()==="paste"){opts.title=o.title;opts.why=o.why}
  return o.json?sample.json(input,opts):sample(input,opts)}

/* the resume inside an answer: no fences, no words around it, no long dashes. "" when there is no full resume in it */
function resMd(text){let s=String(text||"").replace(/\r/g,"");const f=s.match(/```[a-z]*[ \t]*\n([\s\S]*?)\n```/i);if(f&&/^#+ /m.test(f[1]))s=f[1];
  const known=/^(professional )?summary|^profile$|skills|experience|employment|projects|education|certific|^key optimi[sz]ations/i;
  s=s.split("\n").map(l=>{let x=l.replace(/\s+$/,"").replace(/^\s*[*•●]\s+/,"- ").replace(/^\s+- /,"- ");
    const h=x.match(/^#{1,6}\s*\*{0,2}(.+?)\*{0,2}:?$/)||x.match(/^\*\*([^*]+)\*\*:?$/);if(h){const t=h[1].trim();if(known.test(t)&&t.split(/\s+/).length<5)x="## "+t.replace(/^key optimi[sz]ations.*$/i,"Key Optimizations Summary");else if(x[0]==="#")x="**"+t+"**"}
    return x.replace(/(\d{4}|\b(?:Jan|Feb|Mar|Apr|May|June?|July?|Aug|Sept?|Oct|Nov|Dec)[a-z]*)\s*(?:—|--)\s*(?=[A-Z\d])/g,"$1 – ").replace(/\s*—\s*|\s+--\s+/g,", ")}).join("\n");
  const i=s.search(/^## /m);if(i<0)return"";
  /* the answer may end with a line to the person ("Let me know if...") and have lines between the parts */
  const l=s.slice(i).split("\n").filter(x=>!/^\s*(([-*_])\2{2,}|```.*)\s*$/.test(x)),chat=x=>!/^(- |#|\*\*)/.test(x)&&(/[?!]$/.test(x)||/^(let me know|i['’]?(ve|m|ll)\b|i (have|can|could|hope|kept|am|will)\b|this (version|resume|is)\b|would you|do you want|feel free|hope (this|it)|if you|want me|please (let|review|check)|good luck|happy to)/i.test(x));
  while(l.length&&(!l[l.length-1].trim()||chat(l[l.length-1].trim())))l.pop();s=l.join("\n").trim();return(s.match(/^## /gm)||[]).length>=3?s:""}

const RES_FORMAT=`Only the finished resume in Markdown, nothing before or after it and no code fences. Use these headings in this order, each on its own line: ## Professional Summary, ## Key Skills, ## Professional Experience, ## Selected Projects (only when a project fits this job), ## Education, ## Certifications, and last ## Key Optimizations Summary with 3 to 5 short notes for the candidate: what to confirm and which wishes of the job ad are missing and were not claimed.
Each job: a line with only **the job heading**, then a line Company | Location | Month Year – Month Year, then its lines, each starting with "- ". Every other list also uses "- ". No name and no contact line: they are added later. No long dashes.`;
/* a finished resume shows the format better than any description. Only for Claude in the page: for copy and paste it is too long */
const resExample=not=>aiMode()==="paste"?"":qrCvText((resumes.filter(r=>/_v8$/.test(r.id)&&r.id!==not&&r.status!=="draft"&&/^## .*experience/im.test(r.md||"")).sort((a,b)=>String(b.updated||"").localeCompare(String(a.updated||"")))[0]||{}).md);

/* o: {company,role,jd,keywords,md,miss,fix,ask,style,not}  md = the resume to improve, miss = words to work in, fix = points to repair,
   ask = the person's own wish, style = how someone else's resume is written (42_inspiration.js), not = id of the resume that must not be the example */
async function resWrite(o){const task=[o.md?"Improve the CURRENT RESUME for this job. Keep what is good in it: companies, dates, real job titles and the number of lines per job. Change only what helps.":"Write a new resume for this job."];
  if((o.miss||[]).length)task.push("Work in these words from the job ad, each one only where the facts truly support it, in the wording of the job ad. Leave out every word that would not be true: "+o.miss.join(", ")+".");
  if((o.fix||[]).length)task.push("Repair these points: "+o.fix.join("; ")+".");
  if(o.ask)task.push("The candidate asks for this change: "+o.ask+"\nIf it needs something that is not in the facts, leave it out and say so in the notes.");
  if(o.style)task.push("Write in the way described under STYLE TO COPY. Copy the way of writing only: the employers, numbers and results in it belong to somebody else.");
  const vars={task:task.join("\n"),role:o.role||"",company:o.company||"",job_ad:String(o.jd||"").slice(0,16000),job_keywords:resWords(o.keywords).join(", "),current_resume:o.md?qrCvText(o.md).trim():"",
    example_of_the_format:o.md?"":resExample(o.not),style_to_copy:o.style||"",projects_and_certificates:tailorRules()};
  if(vars.example_of_the_format)vars.example_of_the_format="A finished resume for a different job. Copy its format and level of detail, not its headings, skills or lines.\n"+vars.example_of_the_format;
  const r=await resAsk(promptText("resume",vars,{out:RES_FORMAT}),{tier:"complex",...o,json:false});if(r&&r.truncated)throw resFail("truncated");
  const md=resMd(r&&r.text);if(!md)throw resFail("bad_output");return md}

async function resSound(md,lines,o){const r=await resAsk(promptText("humanise",{},{facts:false,paste:[lines.map(l=>"- "+l).join("\n"),qrCvText(md).trim()],out:"The full resume in Markdown again, with every heading and every line, also the ones you did not change. No code fences and nothing before or after it. No long dashes."}),{tier:"default",...o,json:false});
  if(r&&r.truncated)throw resFail("truncated");const out=resMd(r&&r.text);if(!out)throw resFail("bad_output");return out}

/* the letter: header, date, greeting, paragraphs, sign-off. The words between greeting and sign-off are the ones that count */
const resLetterWords=t=>{const s=String(t||"").replace(/\*\*/g,""),a=s.search(/^dear\b/im),from=a<0?0:a+(s.slice(a).indexOf("\n")+1||0),rest=s.slice(from),z=rest.search(/^(best|kind|warm)? ?(regards|wishes)|^yours|^sincerely|^thank you,/im);return(z<0?rest:rest.slice(0,z)).split(/\s+/).filter(Boolean).length};
async function resLetter(o){const date=new Date().toLocaleDateString("en-IE",{day:"numeric",month:"long",year:"numeric"});
  const r=await resAsk(promptText("cover_letter",{role:o.role||"",company:o.company||"",job_ad:String(o.jd||"").slice(0,12000),the_resume_sent_with_it:qrCvText(o.md),projects_and_certificates:tailorRules(),...(o.ask?{the_candidate_asks:o.ask}:{})},
    {out:`Only the letter, nothing before or after it, no headings and no code fences. Line 1: ${pfName()}. Line 2: ${["city","phone","email","linkedin"].map(pfVal).filter(Boolean).join(" · ")}. An empty line, then ${date}, an empty line, the greeting, an empty line, then 3 or 4 paragraphs with an empty line between them, 220 to 300 words together, an empty line, then "Best regards," and on the next line ${pfName()}. No long dashes.`}),{tier:"complex",...o,json:false});
  if(r&&r.truncated)throw resFail("truncated");
  const t=String(r&&r.text||"").replace(/\r/g,"").replace(/^\s*```[a-z]*\s*\n|\n```\s*$/gi,"").replace(/^#+ */gm,"").replace(/[ \t]+$/gm,"").replace(/\s*—\s*|\s+--\s+/g,", ").replace(/\n{3,}/g,"\n\n").trim();
  if(resLetterWords(t)<80)throw resFail("bad_letter");return t}

function resErr(e){const c=e&&e.code,who=aiName(),paste=aiMode()==="paste";
  return({no_ai:aiOff(),bad_json:"The answer couldn't be read. Try again.",invalid_json:"The answer couldn't be read. Try again.",
    bad_output:paste?"That isn't a full resume. Copy the whole answer, from the first ## to the last line, and try again.":`${who}'s answer wasn't a full resume. Try again.`,
    bad_letter:paste?"That isn't a full letter. Copy the whole answer and try again.":`${who}'s answer wasn't a full letter. Try again.`,
    truncated:"The answer stopped before the end. Try again.",empty_completion:`${who} sent an empty answer. Try again.`,refused:`${who} didn't want to answer this. Check the text of the job ad, then try again.`,
    prompt_too_large:"The text is too long. Shorten the job ad and try again.",session_expired:"Your claude.ai sign-in has ended. Sign in again and reload this page.",
    sampling_disabled:"Claude can't answer in pages of this account. Pick another AI in Customize.",capability_disabled:"Claude can't answer in pages of this account. Pick another AI in Customize.",
    upstream_error:`${who} didn't answer. Try again in a minute.`})[c]||(c==="rate_limited"&&e.reason==="usage_limit"?"Your Claude messages are used up for now. Try again later, or pick another AI in Customize.":aiErr(e))}

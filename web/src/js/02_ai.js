/* ---------- AI: every screen calls sample(input,opts) or sample.json(input,opts) ----------
   Who answers is set in Customize > Connections (settings doc "ai"):
     mode "claude" = Claude answers inside the page
     mode "paste"  = any other AI: a sheet gives the prompt to copy and a box for the answer
   sample is null when no AI can answer, so "if(!sample)" still works everywhere.
   aiErr(e) turns any error into a plain sentence; aiOff() says why there is no AI. */
let aiReal=null;
const aiMode=()=>cfg("ai").mode==="paste"?"paste":"claude";
const aiName=()=>aiMode()==="paste"?String(cfg("ai").name||"").trim()||"your AI":"Claude";
const aiReady=()=>aiMode()==="paste"||!!aiReal;
/* what to say when sample is null */
const aiOff=()=>"No AI is connected in this view. Open ApplyJet on claude.ai signed in, or pick another AI in Customize.";
/* plain message for an AI error */
const AI_MSG={cancelled:"Cancelled",
  not_granted:"Claude access was declined for this page. Allow it from the page's permissions, or pick another AI in Customize.",
  rate_limited:"Too many requests. Try again in a minute.",
  usage_limit:"Your Claude limit is used up for now. Try again later, or pick another AI in Customize.",
  off:"Claude is turned off for this page. Pick another AI in Customize.",
  session_expired:"Your claude.ai session has ended. Reload the page and sign in again.",
  refused:"Claude did not want to answer this one. Change the text and try again.",
  empty:"The answer came back empty. Try again.",
  form:"The answer came back in the wrong form. Try again.",
  prompt_too_large:"That is too much text for one question. Use a shorter text and try again.",
  busy:"Claude is busy right now. Try again in a moment."};
const AI_SAME={sampling_disabled:"off",not_declared:"off",capability_disabled:"off",capability_removed:"off",empty_completion:"empty",invalid_json:"form",bad_json:"form",bad_output:"form",upstream_error:"busy",queue_overflow:"busy",unavailable:"busy"};
const aiErr=e=>{const c=e&&e.code,k=c==="rate_limited"&&e.reason==="usage_limit"?"usage_limit":AI_SAME[c]||c;return AI_MSG[k]||"That didn't work"+(c?" ("+c+")":"")+". Try again."};
const aiFlat=input=>typeof input==="string"?input:(input||[]).map(t=>(t.role==="assistant"?"ASSISTANT: ":(input.length>1?"USER: ":""))+(typeof t.content==="string"?t.content:JSON.stringify(t.content))).join("\n\n");
/* find the JSON in an answer that may have words or ``` around it */
function aiJson(text){const s=String(text||"").trim();const tries=[s];const f=s.match(/```(?:json)?\s*([\s\S]*?)```/i);if(f)tries.push(f[1].trim());for(const[o,c]of[["{","}"],["[","]"]]){const i=s.indexOf(o),j=s.lastIndexOf(c);if(i>=0&&j>i)tries.push(s.slice(i,j+1))}
  for(const t of tries){try{return JSON.parse(t)}catch(e){}}throw Object.assign(new Error("The answer isn't valid JSON"),{code:"bad_json"})}
/* other AIs like to put a whole text answer inside one ``` block: take it out */
const aiPlain=s=>{const m=String(s||"").trim().match(/^```[a-z]*[ \t]*\n([\s\S]*?)\n?```$/i);return m&&!m[1].includes("```")?m[1].trim():String(s||"").trim()};
/* the copy and paste sheet. Resolves with the pasted text, or the parsed JSON when json is true. One question at a time: the next one waits.
   opts.title and opts.why say what this round is for, when a job needs more than one */
let aiQueue=Promise.resolve();
function aiPaste(input,opts,json){const run=()=>aiAsk(input,opts,json),p=aiQueue.then(run,run);aiQueue=p.catch(()=>{});return p}
function aiAsk(input,opts,json){const prompt=aiFlat(input),name=aiName(),url=safeUrl(cfg("ai").url);
  return new Promise((ok,no)=>{let done=false;const stop=()=>{if(!done){done=true;no(Object.assign(new Error("Cancelled"),{code:"cancelled"}))}};
    if(opts&&opts.signal){if(opts.signal.aborted)return stop();opts.signal.addEventListener("abort",()=>{if(!done){stop();closeSheet()}})}
    const s=openSheet({title:(opts&&opts.title)||"Ask "+name,onClose:stop,body:`${opts&&opts.why?`<p class="sub">${esc(opts.why)}</p>`:""}<ol class="steps"><li><b>Copy the prompt</b> and paste it into ${esc(name)}.<div class="toolbar"><button class="btn" type="button" data-act="ai-copy" autofocus>${ico("i-copy")}<span>Copy prompt</span></button>${url?`<a class="btn ghost" href="${esc(url)}" target="_blank" rel="noopener">${ico("i-ext")}Open ${esc(name)}</a>`:""}</div><details class="more-d"><summary>See the prompt</summary><pre class="pre">${esc(prompt)}</pre></details></li>
      <li><label for="aiAns"><b>Paste the whole answer</b> here.</label><textarea class="inp" id="aiAns" rows="7"></textarea><div class="err" id="aiErr" role="alert" hidden></div></li></ol>`,
      foot:`<button class="btn ghost" type="button" data-act="sheet-x">Cancel</button><button class="btn" type="button" data-act="ai-use">Use this answer</button>`});
    /* where the browser blocks copying, the prompt is shown and selected here: the kit's own copy sheet would replace this one and cancel the question */
    onAct("ai-copy",async b=>{const l=b.querySelector("span");try{await navigator.clipboard.writeText(prompt);l.textContent="Copied";toast("Prompt copied");const a=s.querySelector("a.btn");if(a)a.focus({preventScroll:true})}
      catch(e){const d=s.querySelector("details");d.open=true;const r=document.createRange();r.selectNodeContents(d.querySelector("pre"));const g=getSelection();g.removeAllRanges();g.addRange(r);d.scrollIntoView({block:"nearest"});toast("Copying is blocked here. The prompt is selected: press Ctrl+C, or hold it and choose Copy")}});
    onAct("ai-use",()=>{const v=s.querySelector("#aiAns").value.trim(),er=s.querySelector("#aiErr");const bad=m=>{er.textContent=m;er.hidden=false;s.querySelector("#aiAns").focus()};if(!v)return bad("Paste the answer first.");
      let out=json?v:aiPlain(v);if(json){try{out=aiJson(v)}catch(e){return bad("That isn't the full answer. Copy everything "+name+" wrote, from the first { to the last }.")}}
      done=true;closeSheet();if(!json&&opts&&opts.onText)try{opts.onText({text:out,delta:out})}catch(e){}ok(json?out:{text:out,truncated:false})})})}
const aiCall=(input,opts)=>aiMode()==="paste"?aiPaste(input,opts,false):aiReal(input,opts);
aiCall.json=(input,opts)=>aiMode()==="paste"?aiPaste(input,opts,true):aiReal.json(input,opts);
aiCall.limits=()=>aiMode()==="claude"&&aiReal&&aiReal.limits?aiReal.limits():Promise.resolve({});
/* called when Claude connects and whenever the AI setting changes */
function aiSync(){sample=aiReady()?aiCall:null;document.dispatchEvent(new CustomEvent("aj:ai"))}
onCfg(["ai"],aiSync);

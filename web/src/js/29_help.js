/* ---------- "How it works": the small i beside a title ----------
   Only screens that need a word of help have one. A guide is t = its title, s = 3 or 4 steps [two or three words, one short sentence]
   and f = one closing line (text, or a function when it depends on a setting). Write only what ApplyJet really does, in everyday words, and change
   the guide together with the feature. Key: a screen ("clients"), a screen and its open tab ("sched.runs"), a part of Customize ("set.prompts").
   In markup, next to the title and outside of it: <button type="button" class="help" data-act="help" data-arg="sched" ...> (see html/22_sched.html).
   Customize has one button for all of its parts; renderCust() shows it where a guide exists. */
const GUIDES={
  board:{t:"How Applications works",s:[
      ["One list, five views","Board, List, Companies, Tasks and Timeline show the same jobs."],
      ["Move a job","Tap Move on its card and pick the stage. On a computer you can also drag the card."],
      ["Nothing gets lost","Open a job to see its own timeline: every step with its date."]],
    f:()=>`No answer ${followDays()} ${followDays()===1?"day":"days"} after you apply? It shows up in Tasks.`},
  "res.list":{t:"How resumes work",s:[
      ["Paste a job","Its link or its text. For a job on LinkedIn, the text works best."],
      ["ApplyJet writes","A resume for this job, from the facts in the profile. It takes 1 to 3 minutes."],
      ["Check and save","See the score and the Word page, then press Save. Until then it is not saved."]],
    f:"A resume you already sent stays as it was. Changes go into a copy."},
  "res.ins":{t:"How inspiration works",s:[
      ["Add a resume that worked","From somebody who got hired. PDF, Word or text."],
      ["See what to copy","The AI reads it in about a minute and says what makes it good."],
      ["Use this style","Pick a resume. You see the new version before you save it."]],
    f:"It takes over the way of writing, never the facts of that person."},
  out:{t:"How People works",s:[
      ["Contacts","Everyone you are in touch with, and the applications they belong to."],
      ["Write","A cold email, a referral ask or a follow-up. The AI writes a draft, you change it."],
      ["You send it","Save it as a Gmail draft and send it from Gmail. Then press I sent it."],
      ["Log","What is drafted, sent and answered."]],
    f:"ApplyJet never sends an email."},
  clients:{t:"How clients work",s:[
      ["Add a person","They get their own jobs, resumes and plan, apart from yours."],
      ["Get their OK","Work starts when they have agreed and their details are complete. Open a client to see what is missing."],
      ["Work for them","Every screen then shows their data, and a bar on top says whose it is."],
      ["Run for all","Leaves one request for every client who is ready."]],
    f:"Applications are only prepared, unless the client allowed sending without asking."},
  "sched.plan":{t:"How the plan works",s:[
      ["Pick days and hours","ApplyJet starts by itself on the full hour, inside the hours you set."],
      ["Say what you want","Job types, places and how many. No type means all types, no place means the whole home country."],
      ["Choose how far it goes","It prepares each application for you, or sends it when every check passes."]],
    f:"It stops at the goal, and at a sign-in, a code, a CAPTCHA or a question it can't answer."},
  "sched.runs":{t:"How runs work",s:[
      ["It works in the cloud","Also when this page is closed. It looks for new work on the full hour."],
      ["Run now","Leaves a request for the next check. The page can't start it at once."],
      ["Ask for something else","In your own words. You can cancel it while it waits."],
      ["Pause","Stops what it does by itself. What you ask for is still done."]],
    f:"Open a run in the history to see what it found."},
  agents:{t:"How agents work",s:[
      ["One job each","One finds jobs, one writes, one checks. The Coordinator starts them."],
      ["Follow the work","See who works now, what is done and what went wrong."],
      ["Run now","Open an agent and leave it a request. It starts at the next check."]],
    f:"Switch one off or change what it does in Customize, Agents and skills."},
  "set.pipeline":{t:"How stages and fields work",s:[
      ["Stages","Rename them, change the colour, move them or take them off the board."],
      ["Your own stages","Each one counts as a main stage, so the numbers stay right."],
      ["Own fields","Extra boxes that show in every application."]],
    f:"When you delete a stage, its applications move to the one it counts as."},
  "set.resume":{t:"How the resume format works",s:[
      ["Change it and see it","The sample shows every change. It counts for all resumes, here and in Word."],
      ["Sections","Rename them, move them or switch them off."],
      ["Checks","The most pages, the lowest ATS score and how many keywords of the job ad."]],
    f:"Not happy? Back to the default undoes the changes of that page."},
  "set.prompts":{t:"How prompts work",s:[
      ["What a prompt is","What the AI is told for one task, like a resume or a cover letter."],
      ["Leave the brackets in","{{role}} and {{company}} are filled in for each job."],
      ["Try it","Shows what the AI gets, filled in for a job."]],
    f:"The original can always be put back. You can add your own prompts too."},
  "set.agents":{t:"How agents and skills work",s:[
      ["Two kinds","Agents do the work. Skills are the know-how they use."],
      ["The switch","Each one says what stops when it is off."],
      ["Your own words","Change the instructions or add your own. They count from the next run."]],
    f:"The cloud runner and the command line use them. This page only keeps them."},
  "set.connections":{t:"How connections work",s:[
      ["AI","Claude answers in the page. With another AI you copy the question and paste the answer."],
      ["CRM and other apps","Save a file and import it there, or let the cloud runner sync it."],
      ["Job sites","Switch on where ApplyJet looks for jobs."]],
    f:"Never paste a key or a password. ApplyJet only wants the name of the key."}};
const guideOf=k=>GUIDES[k+"."+tabOf(k)]||GUIDES[k]||null;
onAct("help",b=>{const g=guideOf(b.dataset.arg);if(!g)return;const f=typeof g.f==="function"?g.f():g.f;
  openSheet({title:g.t,tip:true,body:`<ol class="howto" role="list">${g.s.map(([l,x])=>`<li><b>${esc(l)}</b><span>${esc(x)}</span></li>`).join("")}</ol>${f?`<p class="howto-f">${esc(f)}</p>`:""}`})});

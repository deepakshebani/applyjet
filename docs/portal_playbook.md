# Applying on portals

ApplyJet fills in the candidate's own applications. It submits them, also in unattended runs, only when the schedule mode is `auto_submit` and every gate has passed, and for a client only when their record has `consent_submit_on`. In mode `prepare` (the default) it stops before Submit and hands the job over. It never signs in, creates accounts, enters passwords or solves CAPTCHAs: those stay with the candidate. The Apply Assistant (`.claude/agents/apply-assistant.md`) follows this file.

## Before applying (all must pass)

1. Job still open: `python tools/applyjet.py open-check "<url>"`, run again right before submitting.
2. Eval score 4.0+ in `jobs/eval_<Company>_<Role>.md` (3.5-3.9 only with a reason the candidate gave).
3. Resume gates: `python tools/applyjet.py gates resumes_md/<MdName>.md jobs/jd_<Company>_<Role>.txt resumes/<prefix>-<Code>.docx --id <id>` shows PASS for 2 pages or fewer, ATS Hound 85+ (aim 90) and the project check, plus the other resume checks. `python tools/world.py check --id <id> --send` says that the job may be sent without the candidate; run it again right before the last button.
4. Tracker checked for earlier applications at the same company (`python tools/tracker.py dup "<Company>" "<Role>"`); some companies limit repeat applications or have rules in `profile/candidate.json`.
5. Files: `resumes/<prefix>-<Code>.docx`, and `resumes/<prefix>-Letter-<Code>.docx` when the form has a cover letter field (no role codes, "final" or tool names in the names). `<prefix>` comes from `profile/candidate.json` (for the owner: `Alex-Morgan`).

## Filling the form

- Attach the .docx files. Use a PDF only where a system accepts nothing else.
- Any cover letter field gets the strong 220-300 word letter (upload it or paste its text). Never paste a short note.
- Answers come from the standard answers in `profile/candidate.json`. Questions about permission, visa, sponsor, citizenship or relocation: `python tools/world.py form --id <id> "<question>"`, by the country of the job; "Leave it to the person" means leave it empty and hand over. The salary answer counts only in the currency of the job's country. Always fill Education with every degree of the profile, exactly as `profile/facts.md` names them. Work-history fields get the official job titles from `profile/facts.md`, never a resume heading.
- Tick only required consent boxes; leave marketing, SMS and job-alert opt-ins unticked. Leave demographic surveys blank unless told, and never guess gender.
- Dropdowns: open the list, then click the option (typing letters can pick the wrong item).

## Walls, errors and repeats

- **Sign-in, account, password, code or CAPTCHA:** tell the human once, then re-check the same tab every 30 seconds for up to 5 minutes. Carry on as soon as the page has moved on. Still blocked: hand the job to the human (`python tools/applyjet.py set <id> "handoff=WAITING: <what the human must do> <url>"`; the status stays as it is and `next` lists it under HUMAN) and move on to the next job. Never type credentials, press a sign-in button or touch a CAPTCHA.
- **Portal error, stuck page or "already applied":** log `skipped` with the reason and move on. Never retry.

## Workday (many large firms)

- One account per company tenant, created and signed in by the candidate. That means a first Workday application usually ends WAITING. "Use My Last Application" pre-fills earlier answers; check every page.
- My Information: how did you hear (usually LinkedIn), previous employee (Yes only when the firm is in `profile/facts.md`), prefix, address and phone from the standard answers.
- My Experience: every job with its official title; delete the old resume and upload the new .docx; Education from `profile/facts.md`.
- Application Questions: answer from the standard answers.

## Greenhouse, Ashby, Lever

Single-page forms: resume upload, LinkedIn URL, work authorisation and sponsorship as `world.py form` says, optional cover letter (use the letter when the field exists), demographic survey left blank unless told.

## LinkedIn Easy Apply, Indeed Apply

Check the attached resume is the tailored .docx; answer screening questions from the standard answers.

## After submitting

Save the confirmation screenshot as `data/confirmations/<Company>_<date>.png`. Log it: status `applied`, date today, follow_up +7 days, notes with the answers used (`python tools/applyjet.py log <id> applied --note "<answers used>"`). Close the browser tab.

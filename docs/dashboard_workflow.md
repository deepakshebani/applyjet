# Dashboard workflow (mirror of the Workflow tab in the dashboard)

This is the plain-language version of `docs/workflow.md` that the dashboard's Workflow tab shows. Precedence: AGENTS.md for hard limits and gates, `docs/workflow.md` for steps and commands, `prompts/resume_prompt.md` for resume content, `profile/` for every fact and standard answer. When a rule changes, update those files first, then this mirror. The page has its steps in `web/src/js/27_workflow.js`; a document in the dashboard's `workflow` collection only replaces the text of a step.

## 1. Search and shortlist
Goal: find recent, strong-fit roles at the places and with the way of working the candidate chose (Schedule, Where).
- `python tools/applyjet.py find`: LinkedIn's public job listings (last 7 days) and the boards of Greenhouse, Ashby and Lever. The Indeed connector and company career sites come in with `find --offline --import`. Only the job sites that are on in Customize count.
- Keep the target roles from `profile/candidate.json`.
- Drop what `tools/world.py` leaves out (place, way of working, right to work, language, pay), more years or another level than the profile allows (`targets.max_years_required`, `targets.avoid_title_words`), and anything already in the tracker.
Rules: only jobs the candidate may do from where they live; no senior roles; no duplicates.

## 2. Open-check and read the job description
Goal: know the job is live and exactly what the employer asks for before writing anything.
- `python tools/applyjet.py open-check "<url>"`: closed postings are logged `closed` and get no resume.
- `python tools/applyjet.py jd "<url>"`: the full description; note must-haves, years, languages, location, salary, work pattern, apply route and any sign-in, account or CAPTCHA step.

## 3. Evaluate
Goal: build only for jobs worth it.
- The job-eval skill scores the job from 1 to 5 with a match table and a legitimacy check.
- 4.0 or more builds; 3.5-3.9 only with the candidate's reason; below that, skip. Dashboard fit = score x 20.

## 4. Build the tailored resume
Goal: one resume per job, true facts only, in the job's language.
- Follow `prompts/resume_prompt.md`: no headline; job headings fitted to the JD with the real level word kept; summary, skills, bullets, education and certifications as the prompt says.
- Projects: only the 0-3 the project picker (`python tools/applyjet.py projects`) says fit this JD; none when nothing fits.
- Build with `python tools/applyjet.py build`: `resumes/<prefix>-<Code>.docx` (for the owner: `Alex-Morgan-<Code>.docx`).
Rules: true facts only; 2 pages max; nothing about a visa or permit on the resume; no role words in file names.

## 5. Humanise
Goal: every resume reads like the candidate wrote it.
- Plain verbs (ran, built, grew, sold, booked, cut, won); no spearheaded, leveraged, utilised, synergy, seamless, robust, dynamic, results-driven, passionate, orchestrated, fostered, impactful or cutting-edge unless the job ad uses them.
- No em dashes; vary bullet openings and lengths; numbers over adjectives.
- `tools/humanize_check.py` must print clean.

## 6. Gates
Goal: pass every check before anything is submitted.
- `python tools/applyjet.py gates <md> <jd> <docx> --id <id>`: humanise, keyword coverage 95%+, ATS Hound 85 minimum (aim 90) on the final .docx, 2 pages, project check, audit red flags and clean metadata are required; page fill and the CV Forge audit score only warn.
- Add only keywords that are true, then re-score. At an honest ceiling below 85, send only with the candidate's OK.
Rules: score before submitting; 85 minimum, aim 90.

## 7. Cover letter
Whenever a form has a cover letter field or upload: a strong tailored letter with `prompts/cover_letter.md` (220-300 words, a JD-specific reason for the company, 2-3 real numbered results matching the JD's top needs, the named recruiter if shown). `python tools/applyjet.py letter` builds `resumes/<prefix>-Letter-<Code>.docx`. Never paste a short note.

## 8. Review (optional)
When the candidate asked to see a resume first, show the final resume, ATS score and cover letter, flag any claim that needs their confirmation, and wait for CONTINUE. Otherwise go straight on once the gates pass.

## 9. Apply and submit
Goal: a complete, accurate application. ApplyJet submits it only when the schedule mode is `auto_submit` and every gate has passed (for a client only with their own consent too); in mode `prepare` the candidate submits it.
- Run `open-check` and `gates` again; both must pass.
- Open the company's own application page in a browser tab; attach the .docx resume (and letter); fill contact details and screening questions from the standard answers; always fill Education.
- Tick required consents only; leave marketing, SMS and job-alert opt-ins unticked.
- Sign-in, account, code or CAPTCHA wall: tell the candidate once, re-check the same tab every 30 seconds for up to 5 minutes, carry on once the page has moved on; otherwise mark the job WAITING and move on to the next job. Never type credentials or press the sign-in button.
- Portal error or "already applied": skip and move on.
Rules: never sign in or create accounts; never solve CAPTCHAs; never send emails; skip stuck portals.

## 10. Log and tidy up
Goal: every application is tracked the moment it goes in.
- Confirm the confirmation page and save its screenshot.
- `python tools/applyjet.py log <id> <status> --note "<answers given>"`: status, and for `applied` the date and a follow-up date 7 days out (company, role, link, resume and fit are already on the row).
- Close the finished browser tab.

## 11. Monitor and follow up
Goal: catch replies fast and keep applications moving.
- Scan Gmail every 30 minutes, 07:00 to 23:00, for employer replies; classify each as interview, rejection or confirmation and update the dashboard.
- Notify only about replies that matter.
- Flag follow-ups due 7 days after applying; drafts are for the candidate to send.

## Who does each step
1. Scout: search and shortlist.
2. Screener: open-check, full JD, job-eval score, apply link, portal, cover letter yes/no, salary.
3. Resume Writer: tailored .md and .docx.
4. Resume QA: humanise and the resume gates.
5. ATS Hound: 85 minimum, aim 90, scores.csv, dashboard resume doc.
6. Cover Letter Writer: only when the form asks for one.
7. Review: optional.
8. Apply Assistant: browser, standard answers; submits only in mode `auto_submit` after the gates, else READY_TO_SUBMIT; WAITING at walls.
9. Tracker: dashboard, `data/applications.json`, CRM when on, follow-up +7 days.
10. Outreach Drafter: drafts only.
Then the Inbox Monitor scans Gmail; an interview reply queues the Interview Coach. Salary Scout on demand. Brain repairs any failed step. The Coordinator runs the session.

## Base resumes
If a style example helps, read a current `resumes_md/<Company>_v8.md` file only; it is never a fact source. Write fresh headings and bullets per `prompts/resume_prompt.md`; every fact true to `profile/facts.md`.

## Standard answers
The list is `form_answers` in `profile/candidate.json`. The dashboard shows it from the document `workflow/answers`. Questions about permission are answered by country from `rights` (Your profile, Right to work): `AGENTS.md`, "Work anywhere".

## Gmail watch
Gmail is linked through the read-only Gmail connector (no app password needed), or read by `python tools/applyjet.py gmail`. A scheduled task can do it every 30 minutes. Each scan updates the application (status, email_summary, email_tone, email_date, email_url), and notifies only interviews, assessments, offers or recruiter actions.

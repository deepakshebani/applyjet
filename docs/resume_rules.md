# Resume house rules

The one resume prompt is `prompts/resume_prompt.md` (read it with `python tools/config.py prompt resume`, because the candidate can change it). It wins over this file and over every older prompt or rule list. This file collects the rules that tools and agents check, in short form; where anything here seems to differ from the prompt, follow the prompt and fix this file.

## Truth

- True facts only, from `profile/facts.md` and `profile/projects_certs.md`. Never invent tools, metrics, clients, team sizes, titles, dates or experience. Truth beats score.
- Job headings follow the prompt: a heading fitted to each JD that keeps the real level word (an intern stays Intern; no Manager or Lead unless the real title had it) and never raises seniority. Never reuse a heading from an earlier JD or a base resume. Company, location and dates exactly as in `profile/facts.md`.
- Portal work-history fields get the official title from `profile/facts.md`, never a resume heading.
- Skills may name methods learned in a degree or project; flag those in the Key Optimizations Summary so the candidate can confirm.
- Years of experience: the years in the person's own facts, never more.

## Structure (details in the prompt)

- No headline line under the contact details. No name or contact line in the .md: the builder prints them from the profile.
- Summary, Key Skills groups, bullets per job, education wording and certifications: exactly as the prompt says.
- Bullets in X-Y-Z form ("Accomplished X, as measured by Y, by doing Z"): plain verbs, numbers over adjectives, no action verb more than twice, 12-28 words, at least 60% with a true number, no duty openers ("Responsible for", "Helped").
- Projects: only projects relevant to this JD, 0-3 one-line projects from `profile/projects_certs.md`. Direct and Strong first, at most 3; Supporting only to reach 2 and only if it still proves a JD word; never Irrelevant; no projects section when nothing fits. Never add a project because it is a usual pick for the job family. Pick with `python tools/applyjet.py projects jobs/jd_<Company>_<Role>.txt`; the gates check it with `python tools/pick_projects.py <jd> --check <md>` (must print `PROJECT CHECK: clean`).
- `## Key Optimizations Summary` at the end: notes for the candidate; stays in the .md, never in the .docx.

## Humanise (before scoring)

- No AI-sounding words unless the job ad itself uses them: spearheaded, leveraged, utilised, synergy, seamless, robust, dynamic, results-driven, passionate, orchestrated, fostered, impactful, pivotal, cutting-edge, delve, empower, elevate, streamline, unlock, holistic, meticulous.
- Plain verbs: ran, built, grew, sold, booked, cut, won, managed, set up, wrote, led.
- No em dashes. Vary bullet openings and lengths. No comma-stacked list bullets.
- It must read like the candidate describing their own work. `tools/humanize_check.py` must print clean.

## Gates (`python tools/applyjet.py gates <md> <jd> <docx> --id <id>`)

- Keyword score (25 JD keywords, printed by `build`): 95-100%.
- ATS Hound (`tools/ats_hound.py`, scored on the final .docx): 85 minimum, aim 90. Stop at the honest ceiling; below 85 the resume is sent only with the candidate's OK. Never change the name of a degree to beat the degree check: any named degree counts.
- 2 pages maximum (`tools/pagecount.py`). A job never splits across pages; if that leaves 2 or more blank lines at the bottom of page 1, fill them with a true bullet, never more Key Skills lines (prompt section 7). `tools/page_fill.py` should print `RESULT: OK`; it is optional, and a WARN never blocks.
- Project check clean (above).
- CV Forge audit: `python tools/resume_audit.py <docx> --jd <jd>`: no red flags is required; 85+ (`STRONG`) is the aim, and a lower score is only a WARN. The truth check reads `profile/facts.md`; numbers the candidate has confirmed are recorded there.
- Black text only. One column. Calibri. No tables or text boxes.

## Files

- Source: `resumes_md/<Company>_v8.md`; cover letter source `resumes_md/<Company>_<Role>_CoverLetter.md`.
- Output: `resumes/<prefix>-<Code>.docx` and `resumes/<prefix>-Letter-<Code>.docx`. `<prefix>` is the file prefix in `profile/candidate.json` (for the owner: `Alex-Morgan`); `<Code>` rules are in `.claude/agents/resume-writer.md`. No role words, "final" or tool names in uploaded names.
- Upload the .docx to every form; a PDF only where a system accepts nothing else.
- Metadata cleaned by `tools/docmeta.py` (author from the profile, no generator traces).
- Never mention a visa, permit, right to work or citizenship on the resume, for any country.
- The place under the name is where the candidate lives. Paper, and "Open to relocation": `AGENTS.md`, "Work anywhere".
- Never rewrite a CV for a job already applied to: it stays as sent.

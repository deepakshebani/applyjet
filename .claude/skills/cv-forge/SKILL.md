---
name: cv-forge
description: CV Forge, the resume writer (part of ApplyJet, the job-application automation). Build or audit a very strong, truthful, tailored resume/CV for a specific job - research-backed (recruiter eye-tracking, Jobscan title-match data, ATS parsing tests, CV norms by country, AI-detection surveys) and scored by tools/resume_audit.py. Use for "make my resume stronger", "tailor my CV to this job", "is my resume good", "audit this resume", "why am I not getting interviews", or whenever the resume-writer or resume-qa agent builds a resume. Follows the final resume prompt (prompts/resume_prompt.md) and the candidate profile (profile/); where those are stricter, they win.
---

# CV Forge (resume writer)

**The answer:** a strong resume wins the first 7-second scan (top third sells the fit), mirrors the job's exact
keywords, proves every claim with a true number in X-Y-Z bullets, parses cleanly in any ATS, reads like a person wrote it,
and matches the official record word for word. Evidence and sources: `references/research.md`.

All paths below are relative to the ApplyJet repo root. The rules live in **`prompts/resume_prompt.md`**
(the candidate can change it, so read it with `python tools/config.py prompt resume`); every candidate fact lives in the **profile folder** (`profile/`, or the
folder in `APPLYJET_PROFILE`; loader `tools/profile.py`). This skill adds the research and the audit loop on top.

## Inputs (gather before writing)
1. The job description, saved as text, the whole advert with every sentence (only menus, cookie text, similar jobs and apply-button text are left out; a digest gives a score that is far too high): `jobs/jd_<Company>_<Role>.txt` (`applyjet jd --role`; older jobs `jobs/jd_<Company>.txt`). Below, `<jd>` means that file.
2. **The candidate's facts.** `profile/facts.md` (official titles, dates, true numbers, education, tools really used,
   "Proof I can use"), `profile/projects_certs.md` (projects, line library, certifications) and `profile/candidate.json`
   (name, contact line, file prefix, location and employer naming rules). The official record behind them is named in
   `profile/facts.md`.
   **If two sources conflict, stop and flag it.** Never ship a number or title that isn't in the official record.
3. Rules: `python tools/config.py prompt resume` (wins over older files such as `docs/resume_rules.md`), plus any candidate rules in
   the profile.

## Workflow
0. **Fact ledger + fit call** (`references/expert-playbook-2026.md` §1-2): list allowed facts, flag team-owned numbers,
   never raise a scope verb; give go / conditional / skip with % fit and the biggest gap before writing.
1. **Decode the JD.** Exact job title. 6+ must-have hard skills, 3-4 soft skills, seniority, KPIs, tools, industry words.
   Top 20-25 keywords in the JD's own wording, with acronym and long forms, in tiers (prompt §4).
2. **Map evidence.** For each must-have, find the strongest true proof in the profile. No proof means leave it out,
   or use a transferable fact and say so in the notes. Never invent.
3. **Top third (the 7-second test).**
   - Name, then the contact line, in the document body, never the Word header or footer. The builder prints both from
     `profile/candidate.json` (contact items in order; for the example person city, phone, email, LinkedIn URL and the personal
     website, not GitHub). The .md starts at `## Professional Summary`.
   - **No headline line under the contact line** (prompt §12). The builders never print one.
   - Summary: 3 sentences, 35-50 words, no "I": functional identity + real years + one real number, then 3-4 JD capabilities
     the bullets prove, then a credential or second proof point. Never claim the target title or a level not held (prompt §10).
   - Key Skills: 3-4 groups in the JD's wording, at most 5 printed lines, 1-4 word items, every item proven (prompt §7).
4. **Experience.** Reverse chronological. Heading = JD-tailored job-title designation with the real level word from the
   official titles table in `profile/facts.md` (e.g. "Senior Client Delivery Executive"; rewritten for EVERY JD; intern stays
   Intern; no function word repeated across headings), next line `Company | Location | Month YYYY – Month YYYY`.
   Rules: `prompts/resume_prompt.md` Section 6. Portal work-history fields take the official titles.
   Bullets per job follow the profile's bullet guide (else 3-5 for recent relevant jobs). Each bullet is X-Y-Z or scope-and-result (`references/bullet-recipes.md`)
   and proves a JD responsibility in the JD's words where true (prompt §8.1).
   At least 60% carry a number, the first bullet per job answers the JD's top must-have, no verb is used more than twice,
   and each bullet runs 12-28 words. 8+ true numbers overall; each top keyword in Key Skills
   plus one proving bullet; acronym + long form once (`references/expert-playbook-2026.md` §3-4). Sales and marketing jobs only: `references/sales-roles.md`.
5. **Projects, education, certifications** per the prompt (§9, §11) and `profile/projects_certs.md` (never turn a degree into another one).
   Projects: only projects relevant to this JD, 0-3. Rank the pool Direct / Strong / Supporting / Irrelevant;
   Direct and Strong first (max 3), Supporting only to reach 2, never Irrelevant, no Projects section when nothing fits, never a
   family default as filler. Run `python tools/pick_projects.py <jd>` to pick and
   `--check resumes_md/<file>.md` before scoring. Certifications: `Official Name | Issuer | Year`, 2-5, from the profile's ready lines.
6. **Format for ATS** (`references/ats-and-ireland.md`): one column, standard headings, no tables, text boxes, icons or images.
   Calibri 10.5-11 pt, black, at most 2 pages. Paper: `python tools/world.py check --id <id>` prints it, `build --id` uses it. Always upload the .docx; a PDF only where a system accepts nothing else.
7. **Humanise.** Plain verbs, no AI tells, no em dashes, vary bullet openers and lengths, specific nouns over adjectives.
8. **Score and fix** (loop until clean):
   ```
   python tools/resume_audit.py <resume.md|.docx|.txt> --jd <jd> --title "<JD job title>"
   python tools/humanize_check.py resumes_md/<file>.md "kw1,kw2"
   python tools/ats_hound.py resumes/<prefix>-<Code>.docx <jd>   (ATS Hound: 85% gate, aim 90%; skill ats-hound)
   ```
   Audit target: **85+ and no red flags**. The audit reads the official record from `profile/facts.md` ("Proof I can use")
   and checks each heading keeps its real level word and adds no seniority. Truth flags are hard stops: fix or remove the claim,
   never re-word it to dodge the check.
   Coach view: 15 checks with point costs, each bullet labelled
   RESULT / WEAK / DUTY with one coach question per weak bullet, missing JD keywords as "Yes, add it / No, skip":
   ```
   python .claude/skills/cv-forge/scripts/resume_coach.py <resume> --jd <jd> --title "..." --company <Co> --html <out.html>
   ```
   Ask the candidate the coach questions; never invent the answer. Only add a missing keyword if the candidate says Yes. The audit is an optional gate (`applyjet gates` shows WARN, never blocks): aim 85+ and fix every red flag where true facts allow.
9. **Four-reader + visual check** (`references/expert-playbook-2026.md` §5-7): ATS, 7-second recruiter, hiring manager,
   skeptical interviewer; plain-text paste test; render pages and look. For Workday/iCIMS/Taleo, after upload check the
   autofilled Company, Title and Dates (bracket or pipe on the title line can land in Company) and fix by hand.
10. **Ship.** Build with `python tools/applyjet.py build <MdName> <Code> --id <id>` (writes `resumes/<prefix>-<Code>.docx`, prefix =
   "file_prefix" in `profile/candidate.json`; runs `tools/docmeta.py`, author = the candidate), check 2 pages
   (`tools/pagecount.py`, `tools/page_fill.py`), ATS Hound 85+ (`ats-hound` skill).
   File name: `<prefix>-<Code>.docx`. Hyphens only, no underscores, no role words, no "CV" or "final". <Code> = short company code in capitals: CamelCase initials, or the first 3 letters of a one-word name (MintHaven MH, OliveFarm OF, NutTV NTV, Tilia TIL, XYZ XYZ). If the code is taken by another company, add the next letter (MHA). Second role at the same company: add a short tag (`<prefix>-MH-SDR.docx`). Cover letter: `python tools/applyjet.py letter <letter.md> <Code> --id <id>` -> `<prefix>-Letter-<Code>.docx`.
   Give the candidate the 4-line delivery note (§8): checks, positioning, gaps, the one fact to confirm.

## Never
- Invent or round up numbers, titles, tools, clients or team sizes. Truth beats score.
- Put visa or work-permit status, a photo, date of birth, marital status or nationality on the CV.
- Print a headline line under the contact line.
- Copy another person's resume content (style only).
- Leave AI or generator traces in the text or the file metadata.

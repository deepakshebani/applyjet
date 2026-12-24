# Expert playbook additions (researched 17 Dec 2026)

New rules learned from the best open-source resume skills on GitHub and from Austin Belcak's study of 125,484 resumes.
Only things the skill did not already cover. The ideas come from the projects under Sources, the text is our own. House rules still win where they are stricter.

## 1. Fact ledger before writing (mir-quadri/ats-resume-tailor)
- Before drafting, list every number, title, date, employer, team size, tool and certificate from the official record. Only facts in this list may appear on the resume.
- **Whose number is it?** When the record gives a result to a team or to the company ("our shop sold a fifth more"), ask the candidate which part was their own. Until they answer, the number stays out. It never turns into "I sold a fifth more".
- **Scope verbs never go up a level:** supported < coordinated < led < managed < owned. Keep the word the record uses.
- **Banned-claim list:** claims the candidate has retired (a number that was wrong, an old title, a tool never really used). Grep the draft for them before shipping.
- A "yes" from the candidate confirms only what was asked. It does not unlock extra detail.

## 2. Fit call before building (mir-quadri, artificialguybr)
- Give one verdict first: **go / conditional / skip**, a rough % fit, the top 3 strengths in the JD's order, and the biggest gap.
- "Skip" is a valid answer. It saves a tailored resume for a job with a must-have that the candidate can't truthfully meet, such as a language, a licence or years in a specific domain.

## 3. Keyword placement (artificialguybr)
- Write a hard skill the way the posting writes it. A search for "paid social" may not find "Facebook advertising".
- An acronym stands once next to its long form: "Customer Relationship Management (CRM)".
- A top keyword appears **twice**: in Key Skills, and in a bullet that shows it at work. When it is only named in the skills list, a person takes it for stuffing.
- Never use hidden text or white-font keywords.
- No true proof for a keyword: it stays off the resume and goes into the list of gaps.

## 4. Belcak data (125,484 resumes, Cultivated Culture)
- Numbers win. Only 26% of resumes had more than 5 numbers, and 36% had none. Aim for 8+ true numbers across the resume.
- The best length was **475-600 words** for a 1-page US resume. For our 2-page CV, keep it lean: about 650-850 words. Cut anything that doesn't prove a JD need.
- Resumes carried only 51% of the JD's important keywords. **Soft skills were missed most often**, so mirror the JD's soft-skill words. Generic soft-skill words (for example communication, attention to detail) may go in the last Key Skills group, "Ways of Working" (prompt section 7), only when the profile allows it: `soft_skills_ok` in `profile/candidate.json`, or the candidate's own OK. Never add a hard fact this way.
- Including a LinkedIn URL is linked to more interviews, but only 48% of resumes had one. A thin LinkedIn profile hurts, so keep the profile in line with the resume.
- Give each role **3-5 bullets**. More dilutes the best ones.
- An optional **"Highlights"** block of 3 top achievements under the summary suits senior or career-change resumes. Use it only when the best proof sits in an older job.

## 5. Workday and parser traps (msdanyg/ats-resume-skill)
- **A title line with parentheses or a pipe can be misread.** Workday has put the bracket or the text after the pipe into the Company field. The final prompt therefore prints a designation with no brackets on its own line, with `Company | Location | dates` below it (prompt section 6); still check the autofill.
  For Workday, iCIMS and Taleo uploads, always check the autofill (last point of this list). If Company or Title is wrong, fix it by hand in the form.
- Dates: one form in the whole resume, `Mon YYYY – Mon YYYY`, with `Present` for the job held now. A range needs its months: no bare years, no short years, no seasons.
- Company names: an ordinary name with a capital first letter, not a web address and not the small letters of a logo, spelled the same in every resume.
- Promoted inside one company: write two jobs, each with its own dates. Two titles above one pair of dates can be read as one title for all the years.
- Education and certifications are plain lines, **not bullets**. The degree has its full name and its short form once. The university follows on the next line or after a "|", never after an em dash.
- Skills run on as text with commas. Never build columns with tabs.
- **Plain-text paste test:** put the text of the finished file into an empty text editor and read it from the top. For each job the title comes first, then the company, the dates and the bullets.
- **After the portal has filled in its form,** compare company, title, dates, place, education and certifications with the resume. Recruiters search in these fields, so an empty one costs the candidate a hit.

## 6. Four-reader review before shipping (mir-quadri)
Before it goes out, look at the draft with the eyes of four readers:
1. **ATS:** is the file read correctly, and is ATS Hound at 85 or more?
2. **Recruiter, 7 seconds:** do the top lines show the work that the posting asks for, the job held now and the best number?
3. **Hiring manager:** is there a bullet with proof for every must-have?
4. **Skeptical interviewer:** can the candidate talk for 2 minutes about each number and each verb? If not, make it smaller or take it out.

## 7. Visual check
- Turn the .docx into a PDF and look at the pages as pictures. Right is: exactly 2 pages, every heading together with the text under it, no single line carried over to a new page, the same spacing everywhere.

## 8. Delivery note (4 lines)
1. Checks: audit score, ATS Hound %, number of pages.
2. Positioning: the side of the work that the resume leads with, and what stands at the top because of it.
3. Gaps: for each one, what the resume shows instead, or "open". Other words for a gap do not close it.
4. The one fact that would help most if the candidate confirmed it.

## Sources
- https://github.com/mir-quadri/ats-resume-tailor
- https://github.com/msdanyg/ats-resume-skill
- https://github.com/artificialguybr/resume-ats-linkedin-optimizer
- https://github.com/emrekgn/tailored-resume-skill (facts.md corrections memory)
- https://github.com/StephanieKoehl/resume-best-practices
- https://refer.io/blog/articles/5-game-changing-resume-tips (Belcak 125,484-resume study)
- https://medium.com/free-code-camp/this-is-the-only-r%C3%A9sum%C3%A9-objective-advice-you-need-to-get-hired-8b7b52d80b3a

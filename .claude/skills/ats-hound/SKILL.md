---
name: ats-hound
description: Score a resume against a job description offline, term by term (ATS Hound, the 85% ATS gate on every tailored resume in ApplyJet). Lists the true keywords worth adding, ranked by points, and the honest score ceiling. Use for "ATS score", "ATS Hound", "check my resume against this JD", "why is my ATS low", "raise the ATS score", "is this resume above 85", or whenever a resume is built, edited or about to be sent.
---

# ATS Hound

Offline ATS keyword scorer. **Gate 85, aim 90.** Run every command from the repo root. Full reference (formula, every rule, dictionary): `docs/ats_hound.md`. Resume facts only from `profile/facts.md` and `profile/projects_certs.md`. Any AI model can follow this skill.

## Where it sits

- Step 9 (ATS gate) of `docs/workflow.md` (agent `.claude/agents/ats-hound.md`): after Resume QA, before the Cover Letter Writer. `python tools/applyjet.py gates <md> <jd> <docx> --id <id>` runs it with the other gates.
- Also used by `prompts/resume_prompt.md` (its ATS gate) and the `cv-forge` (CV Forge) skill.
- ATS Hound owns only the 85 gate. The other submit gates are listed in `AGENTS.md` section 7. Below 85: send only with the candidate's OK on an honest ceiling.

## Quick start

```bash
python tools/ats_hound.py resumes/<prefix>-<Code>.docx jobs/jd_<Company>_<Role>.txt   # report + gate + biggest gains
python tools/ats_hound.py <resume> <jd> --json                             # for scripts
python tools/ats_hound_test.py                                             # regression test, must PASS
```

Try it with the made-up papers: `python tools/ats_hound.py profile.example/papers/Lanternworks_v8.md profile.example/papers/jd_Lanternworks.txt`.

Score the final .docx, not only the .md. The JD file holds the posting: title, about the role, responsibilities, requirements, benefits. Leave out site menus, cookie text, 'similar jobs' and apply-button text.

## How to read the report

| Line | Meaning |
|---|---|
| `ATS Hound score: 94% ... GATE 85: PASS` | overall; PASS at 85+ |
| `Technical Skills`, `Abilities`, `Other Keywords` | hits/JD total. Hits = sum of min(CV count, JD count) |
| `Title '<t>' in CV` | the one title picked from the JD; False costs 5 points |
| `Degree` | any named degree counts, also short forms such as B.Sc., LLB or "BA in History". "A high degree of care" is none |
| `Biggest gains` | missing hits ranked by approximate points. A menu, not a to-do list |
| Completeness, Bullet quality | resume health and X-Y-Z bullet score. Not part of the score |

Weights: one tech term = 1.5 ability terms = 15 other-keyword hits. Tech gaps decide the score.

## Raising the score honestly

1. Walk the gains list top down. For each term: is it true and provable? Check with `grep -i "<term>" profile/facts.md profile/projects_certs.md`. No hit and no clear proof means untrue: skip it. Gains marked `(other)` are general words: ignore them.
2. True tech or ability **noun** (tool, method, industry they worked in): add it to Key Skills, or use it in a bullet that already describes that work.
3. True **verb or phrase** ("service delivery", "quality standards"): reword an existing bullet with the JD's exact wording. No new claims.
4. Exact form matters: whole words only ("negotiating" does not count for "negotiation"); phrases overlap ("Salesforce CRM" also counts "CRM").
5. Never repeat a term more often than the JD does: extra repeats earn nothing.
6. Skip other keywords, the company name and boilerplate (EEO, benefits, "hiring"): almost no points.
7. Title: add the picked title only if it is a true title phrase for this role. A title that the posting only mentions (the manager you report to) stays out.
8. Rescore after each round. Stop at 90, or when every remaining gap is untrue.

Report back in this shape (one block per resume):

```
RESUME: <path to .docx scored>
ATS HOUND: <Company> <role>  <score>% (gate 85: PASS|FAIL)  tech a/b  abil c/d  other e/f  title <t> yes|no
ADDED (true): <terms added this round, where>
MISSING (untrue, skipped): <terms>
CEILING: <score> if every remaining gap is untrue, else "not reached"
```

**Honest ceiling.** When every remaining gap is untrue, stop. Report: score, gate, and the untrue terms that block it. The candidate decides whether to send below 85. Never add untrue keywords or degrees, no hidden text.

## Troubleshooting

| Problem | Fix |
|---|---|
| `The job description ... too short` | save the full JD text to `jobs/jd_<Company>_<Role>.txt` |
| A term that the posting clearly counts on is missing in the report | add it to the dictionary: `docs/ats_hound.md`, "Dictionary" |
| The regression test fails | you changed the scorer or the dictionary. Look at each new number; write it into the table only when the change is meant |

## Files

| File | Role |
|---|---|
| `tools/ats_hound.py` | scorer (constants at top) |
| `tools/ats_hound_test.py` | regression test |
| `data/ats_hound_dict.json` | tech, abilities, stopwords, titles |
| `docs/ats_hound.md` | full reference |

# ATS Hound: full reference

ATS Hound (`tools/ats_hound.py`) scores offline how well a resume matches a job description, term by term. It is the ATS gate on every tailored resume: **85 or more to send, aim for 90**. No real employer's system gives exactly this number: it shows which words of the posting are missing. The day-to-day guide is the skill `.claude/skills/ats-hound/SKILL.md`.

If this file and the code disagree, the code wins: fix this file.

## 1. Commands

```bash
python tools/ats_hound.py <resume.docx|.md|.txt> jobs/jd_<Company>_<Role>.txt   # report, gate, biggest gains
python tools/ats_hound.py <resume> <jd> --json                                  # machine-readable
python tools/ats_hound_test.py                                                  # regression test (exit 1 on fail)
```

The posting file holds title, about the role, responsibilities, requirements and benefits. Leave out site menus, cookie text, "similar jobs" and apply-button text. It must have 20+ words, or the tool stops with a message.

## 2. Scoring model

| Part | Rule |
|---|---|
| Technical Skills | Terms of the tech dictionary that stand in the posting. Hits = sum of min(count in the resume, count in the posting). Total = sum of the counts in the posting. |
| Abilities | The same with the dictionary of soft skills. |
| Other Keywords | Every word of 4+ characters that stands 3+ times in the posting, is not a number, not a stopword and not a one-word dictionary term. |
| Title | One title is picked from the posting (section 3). Credited when the resume has it. |
| Degree | Credited when the resume names any degree. 0 only when the posting names one and the resume names none (section 3). |

```
pooled  = (1.5 x tech_hits + ability_hits + 0.1 x other_hits)
        / (1.5 x tech_total + ability_total + 0.1 x other_total)
overall = 20 + 65 x pooled + 5 x title + 10 x degree        (rounded, 0 to 100)
```

The numbers are the constants at the top of `tools/ats_hound.py`. They are the project's own choice, and a score is a help, no promise about any employer's system.

One tech term is worth 1.5 ability terms and 15 other keywords: tech gaps decide the score. A category without terms in the posting shows 100% and adds nothing.

## 3. Every matching rule

| Rule | Detail |
|---|---|
| Case | Ignored, except for the short forms of degrees and for "Master of" (below). |
| Whole words | A term counts only when no letter or digit touches it. "sales" does not match "salesforce". |
| Phrases | Terms of several words match across any space, and they overlap: "inside sales" also counts as "sales". |
| Word splitting | Words are letters, digits, `+`, `#` and inner `-`. Dots split words. |
| Repeats | A term counts up to its count in the posting. More often in the resume earns nothing. |
| Title pick | Four steps, the first hit wins. 1: the first of `titles` in the dictionary that stands in the posting in the singular. 2: the first one in the plural with a hiring word beside it. 3: the most frequent of the general words such as Manager, Head, Executive or Lead. 4: any other plural. The resume needs the title in the singular. |
| Title, plural | Before the title (up to two words may stand between) these are hiring words: "hiring", "recruiting" and "looking for", but only at the start of the text or after "is", "are", "we're", "now", "currently" or "always"; "looking for" also at the start of a sentence; and "we need". Right after the title: "wanted", "needed" and "required". A title that is the first word of the text counts too. When Manager, Executive or Head stands anywhere before the plural, that word wins: "HR Manager. We are hiring nurses" gives Manager, "We are hiring nurses. You report to the Ward Manager" gives Nurse. "Dublin firm hiring drivers" is not read. The plural of driver, joiner, mechanic and recruiter counts only with a hiring word ("business drivers" and "body mechanics" are none). |
| Title, whole words | "Engineer" is not found in "engineering". Words that only look like a title do not count: a driver licence, drivers of change, a new joiner, "joiners and leavers", Cook Medical, courier services, and the tool Chef next to Puppet, Ansible, Terraform, Jenkins, Docker or Kubernetes. |
| Degree | Words: bachelor, master's, doctorate, associate, foundation or any other degree. "Degree of" counts only before a field such as arts, science or law, so "a high degree of accuracy" is none. A diploma counts on the resume (not one of a high school), but a posting that asks for a diploma asks for no degree. Only English names and short forms are known: write "Bachelor of Science" beside a degree in another language. |
| Degree, "Master of" | "Master of" and "Doctor of" count before arts, science, business, law and the like, and before names such as public health, social work or computer science. Before any other subject they need capitals: "Master of Design" counts, "a master of design" does not. "Be a", "become a", "be the", "become the", "true" or "scrum" before it make it a figure of speech. |
| No degree needed | These ask for none: "no degree", "no MBA", "no IT degree", "no experience or degree", "with or without a degree", "even without a degree", "you do not need a degree", "you are not required to have a degree". Also a degree that is "not required", "not essential", "no longer required" or "optional", with or without "preferred but" or "an advantage but" before it. A subject may stand between ("a degree in social care is not required"), and "or diploma" or "or equivalent", but not a list with commas and not a semicolon: such a sentence is read as a demand. After a comma or a dash, "not required to ..." and "not required:" speak of something else, so "bachelor's degree, not required to travel" asks for a degree. Only the degree that is named there is taken away: "bachelor's degree required, master's not required" still asks for one. "No degree" counts this way wherever it stands, also in "applicants with no degree will not be considered". |
| "Do not have a degree" | Asks for none only as a question ("Don't have a degree?"), after "even if you", or before "apply anyway", "no problem", "no worries" or "that's fine". Else it asks for one: "do not apply if you do not have a degree". |
| Line breaks | "No" and "not required" belong to the line they stand in: "Visa sponsorship: No" above "Bachelor's degree required" asks for a degree. When such a sentence is broken in the middle ("A degree is" / "not required"), it is not read, and the degree counts as asked for. |
| Degree, short forms | In any case, most of them with and without dots: BSc, MSc, BBA, MBA, BEng, BTech, MTech, BCom, BScN, BSN, BSBA, BMus, MRes, LLB, PhD, PharmD, PsyD, HND, BSW, MSW, MBBS and more. Exactly as written here: MEng, BEd, MEd, EdD, BArch, MArch, and with a space B Tech, B. Tech, M Tech, B Com, B. Com, M Com (at the start of a line or after a comma, a bracket, "a", "and" and the like, but not after a single letter: "Block A, B Tech Park" is none). |
| Short forms with two meanings | They must stand in capitals and need words of a degree beside them. Only with "in" and a subject ("ba in history") are small letters read too. BA, MA, BS, MS, MD, BFA and MFA: a subject, "(Hons)", another degree or a university after it ("Eastwall University, BA" is not read). "BA in History" counts, "Boston, MA" and "MS Office" do not. BBS, MSN, LLM, BDS, DVM and DNP: a university or college before or after, also with a comma, a bracket or a year between ("LLM, Eastwall College"). BBS also takes a subject, MSN takes "in" and a subject, LLM takes "in ... law". LLM after a slash or before "(GPT" is the language model. JD: "from" or a comma, then a law school. MPH counts alone, but not after a number. |
| BE | In capitals. It needs a branch of engineering with "engineering", "science" or a year ("BE Civil Engineering", "BE Civil, 2015"), a branch in brackets ("BE (Mechanical)"), or a university. Mechanical, electrical, electronics, chemical and biomedical also count alone, at the end of a phrase. After "to", "it", "must", "will", "should", "also" and the like BE is the verb: "MUST BE COMPUTER LITERATE" names no degree. With a comma before it and a comma or a dash after it BE is Belgium ("Ghent, BE - Mechanical"), except after a university or college. |
| MCA, BCA | In capitals. They need BE, BCA or MCA, a university or college, "computer applications", "computer science" or a year (1980 to 2039) beside them, or stand alone on a line. "MCA 2005" is the Mental Capacity Act. They never count in a line with one of these care and sea words: mental capacity, mental health, DoLS, safeguarding, manual handling, moving and handling, first aid, medication, support worker, care assistant, care worker, care home, maritime, coastguard, STCW, merchant cash. MCA with only a year, or alone on a line, does not count when one of these words stands anywhere in the text, or "train" (as in "training") in the same line. So a resume that lists first aid should name the university beside MCA, in the same line. |
| Markdown | Text after "## Key Optimizations Summary" is dropped. |
| Word files | Paragraphs only. Table cells are not read (these resumes have none). |

## 4. Reading the report

| Line | Meaning |
|---|---|
| score and GATE | overall, and PASS (85+) or FAIL |
| category lines | percent, then hits/total |
| Title | the picked title, and whether the resume has it |
| Biggest gains | the missing hits with the most points. Not a to-do list: only true terms may be added |
| Completeness | health of the resume (contact, sections, dates, 5+ metrics, 450-950 words, short bullets, nothing about a visa or permit). Not part of the score |
| Bullet quality | section 6. Not part of the score |

`--json` gives `overall`, `technical|abilities|other` {pct, got, total, rows [term, cv, jd]}, `title` {detected, in_cv}, `degree` {ok, note}, `bullets`, `completeness`, `gate` {min, pass}.

## 5. Raising the score honestly

1. Score the final .docx, not only the .md.
2. Walk the gains from the top. For each term: is it true, and is there proof in `profile/facts.md` or `profile/projects_certs.md`? If not, skip it.
3. A true **noun** (tool, method, industry) goes into Key Skills or into a bullet that already describes this work. A true **verb or phrase**: use the posting's exact words in an existing bullet. No new claims.
4. Use the exact form: "negotiating" does not count for "negotiation".
5. Leave out other keywords, the company's name and boilerplate. No hidden text, no lists copied from the posting, no degree that the person does not have.
6. The title only when it is a true title for this work. A title that is missing costs 5 points: a wrong one is never worth it.
7. Score again. Stop at 90, or when every gap that is left is untrue.

**Honest ceiling.** When all gaps that are left are untrue, stop and report the score, the gate and the terms that block it. The candidate decides whether to send below 85.

## 6. Bullet quality (X-Y-Z)

Each experience bullet scores 0.25 x action + 0.45 x measured result + 0.30 x method (by, using, through, via, with, across), minus: duty phrasing ("Responsible for", "Helped", "Worked on" and the like) 40, over 35 words 25, the same first verb in 3 bullets in a row 15. Years and versions do not count as results. Target 75+.

## 7. Dictionary

`data/ats_hound_dict.json`: `tech` (tools, hard skills, industries, languages), `abilities` (soft skills), `stopwords`, `titles` (job titles, exact ones first). We wrote it by hand for many kinds of jobs; it is not complete. A term that is missing counts as an other keyword when it is frequent, or not at all.

To add one:

1. Write it in lowercase into `tech` or `abilities`.
2. `python tools/ats_hound_test.py`. When a score of the made-up papers changes and the change is right, write the new number into the table in that file.
3. `python web/build.py`, so that the dashboard has it too.
4. Score the resume again.

## 8. Regression test

`python tools/ats_hound_test.py` scores the papers of the made-up people (`profile.example/papers/`, `clients/demo-nora/`) against every made-up posting. The scores must be exactly the ones in its table. It also reads short texts that name a degree or a title, and texts that only look like it. `python web/test/hound_parity.py --node` checks that the dashboard gives the same scores (it needs Node.js, no browser). Run it after any change to the scorer or the dictionary.

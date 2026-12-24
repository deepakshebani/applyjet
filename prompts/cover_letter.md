# Prompt: tailored cover letter

Used by the Cover Letter Writer whenever a form has a cover letter field or upload. Facts only from `profile/facts.md`; header details from `profile/candidate.json`.

---
Write a cover letter from the candidate for the {{role}} role at {{company}}.

- 220-300 words, 3-4 short paragraphs, plain words, no em dashes, no cliches ("I am writing to express", "passionate", "thrilled", "dynamic").
- Paragraph 1: the role and one specific reason for this company (from the JD or its site), in one or two sentences. Address the named recruiter if the posting shows one.
- Paragraph 2: two or three real results that match the JD's top needs (from `profile/facts.md` only), with numbers.
- Paragraph 3: one more relevant strength or project (from `profile/projects_certs.md`) tied to what the team does.
- Close: availability (from the profile's standard answers) and a simple ask for a conversation.
- Header: name, city, phone, email and LinkedIn from `profile/candidate.json`, each separated by " · "; the date; "Dear Hiring Team," unless a name is known.
- Spell like the posting, British or American. Names and official titles never change.
- Never mention a visa, a permit, sponsorship or citizenship, for any country. Write about moving only when `python tools/world.py check --id <id>` allows "Open to relocation". Never invent facts.

Return Markdown: header lines, blank line, paragraphs, "Best regards,", the candidate's full name.

Save it as `resumes_md/<Company>_<Role>_CoverLetter.md`, check it with `python tools/humanize_check.py <file>`, then build `resumes/<prefix>-Letter-<Code>.docx` with `python tools/applyjet.py letter <file> <Code> --id <id>` (it takes the paper of the job's country).

# Outreach: referrals, cold emails and follow-ups

**Drafts only. The candidate sends everything themselves.** Never guess an email address; use only one they provide or one the company publishes. The Outreach Drafter (`.claude/agents/outreach-drafter.md`) follows this file. Facts come only from `python tools/config.py facts`; signature and availability from `profile/candidate.json`. The prompts: `python tools/config.py prompt referral`, `cold_email` or `follow_up`.

## Order

1. **Top-tier company** (list in `tools/companies.py`): ask for a referral first.
   - Their 1st-degree connections at the company: `https://www.linkedin.com/search/results/people/?keywords=<Company>&network=%5B%22F%22%5D`
   - 2nd-degree: the same with `%5B%22S%22%5D`.
   - Public profiles: `python tools/firecrawl.py search 'site:linkedin.com/in "<Company>" "<country of the job>" "<team or role>"'`.
2. **Otherwise, or as well:** a cold email to a recruiter or hiring manager.
   - Find recruiters: `python tools/firecrawl.py search 'site:linkedin.com/in "<Company>" ("talent acquisition" OR recruiter) "<country of the job>"'`.
3. **Follow-up** 7 days after applying, or what Customize says (`python tools/applyjet.py due` lists the ones that are due).

## Formats

- LinkedIn connection note: 300 characters or fewer (prompt `referral`).
- Message to an existing connection: 90 words or fewer, easy to say no to, offers to send the resume.
- Cold email (prompt `cold_email`): subject 3-5 words, lowercase, specific; body 120 words or fewer; first line names a real signal (the job post, a team hire, funding, a product launch); one line linking their matching result (with a number) to that signal; availability; one low-friction ask. Mention an attachment only when one is actually sent.
- Follow-up (prompt `follow_up`, which also says how long): one matching result with a number, one easy question, in the original thread when there is one.
- Plain words, no flattery, no em dashes, facts only from the profile. Run `python tools/humanize_check.py <draft>` before saving.

## Logging

Log each draft in the dashboard's collection `outreach` (its fields: `db/schema.json`) with status `drafted`; the candidate marks it `sent`; set `replied` when Gmail shows a reply.

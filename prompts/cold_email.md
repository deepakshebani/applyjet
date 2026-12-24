# Prompt: cold email to a recruiter or hiring manager

---
Write a short cold email from the candidate (name and facts: `profile/facts.md`; signature and availability: `profile/candidate.json`) to {{name or "the recruiter"}} at {{company}} about the {{role}} role ({{job link}}).

Return JSON only: {"subject": "3-5 words, lowercase, specific to the role, e.g. office manager role, events background", "body": "plain text, 120 words or fewer"}

Body: greeting (first name if known); a first line that names a real signal (the job post, a team hire, funding, a product launch), never "I hope this finds you well"; one line linking the candidate's matching result, with a number, to that signal; availability from the profile; one low-friction ask (a short call, or pointing to the right person). Mention that the tailored resume is attached only when it really is. No sign-off block: the signature from `profile/candidate.json` is added separately.

Style: plain everyday words, short sentences, contractions, no em dashes, no flattery, none of: spearheaded, leveraged, utilised, synergy, seamless, robust, dynamic, results-driven, passionate, excited to, thrilled, delighted, impactful, pivotal, cutting-edge.

Output is a DRAFT. The candidate reviews and sends it.

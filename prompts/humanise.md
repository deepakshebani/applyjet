# Prompt: humanise pass

Run after drafting a resume, letter or email, and after `tools/humanize_check.py` flags anything.

---
Rewrite only the flagged lines so they read like the candidate describing their own work to a friend in the same field:
- Keep every fact, number, title, date and JD keyword exactly.
- Plain verbs (ran, built, grew, sold, booked, cut, won, managed, set up, wrote, led). No: spearheaded, leveraged, utilised, synergy, seamless, robust, dynamic, results-driven, passionate, orchestrated, fostered, impactful, pivotal, cutting-edge, delve, empower, elevate, streamline, unlock, holistic, meticulous (unless the JD itself uses the word).
- No em dashes. Vary how bullets start and how long they are. No bullet that is just a comma list.
- Prefer numbers to adjectives. No flattery, no cliches.
Return the full corrected Markdown.

Flagged lines:
<<<PASTE humanize_check output>>>

Text:
<<<PASTE resumes_md/<Company>_v8.md>>>

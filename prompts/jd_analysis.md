# Prompt: JD analysis

Use after `python tools/applyjet.py jd "<url>"` (which saves `jobs/jd_<Company>_<Role>.txt`). Save the result as `jobs/jd_<Company>_<Role>.json`. This prompt extracts facts and keywords; the build or skip decision and the score come from the job-eval skill (`.claude/skills/job-eval/SKILL.md`).

---
You are screening a job description for the candidate (targets and rules: `profile/candidate.json`; facts: `profile/facts.md`).

Return JSON only:
{
  "company": "", "title": "", "location": "", "work_model": "onsite|hybrid|remote",
  "seniority": "junior|mid|senior", "years_required": 0,
  "languages_required": [], "visa_or_citizenship_rule": "",
  "salary": "", "apply_route": "Workday|Greenhouse|Ashby|Lever|LinkedIn Easy Apply|Indeed|email|other",
  "needs_signin": true, "cover_letter": "yes|no|unknown",
  "must_haves": [], "nice_to_haves": [],
  "keywords": ["exactly 25 skills/phrases as worded in the JD, most important first"],
  "hard_rule_hit": "",
  "fit_reasons": [], "gaps": []
}

Hard rules (fill `hard_rule_hit` when one applies; the Screener then skips): the reason of `python tools/world.py check --id <id>` when it says LEFT OUT (place, way of working, right to work, language, pay: never judge these yourself); more years than `targets.max_years_required` or a title with a word of `targets.avoid_title_words` (without these fields there is no limit); closed. Write `location`, `languages_required`, `visa_or_citizenship_rule` and `salary` in the words of the posting.

Score: do not score here. Run job-eval next: one score from 1 to 5 (build at 4.0+), and the tracker's `fit` = score x 20.

JD:
<<<PASTE JD>>>

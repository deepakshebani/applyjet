# Prompt: analyse a resume that got someone hired (style only)

The candidate sometimes collects resumes of people hired at a target company. Learn the STYLE, never copy their experience. Style lessons never override `prompts/resume_prompt.md`.

---
Analyse this resume of someone hired as {{role}} at {{company}}. Return JSON only:
{
  "why_it_works": "one-line take on why it works",
  "structure": ["section order and lengths"],
  "patterns": ["how bullets are written: verbs, metrics, length"],
  "keywords": ["role/company terms it uses"],
  "metrics": "how numbers are used",
  "tone": "",
  "length": "pages / words",
  "apply_tips": ["what the candidate could adopt, using only their own true facts"]
}

Then, if asked to restyle the candidate's resume: keep every fact from `profile/facts.md`, change only ordering, wording style and emphasis within the rules of `prompts/resume_prompt.md`. Never borrow the other person's employers, metrics or achievements.

Resume text:
<<<PASTE>>>

# Projects and certifications: verified fact sheet (Nora Byrne, made up)

Facts only from the tables below. `tools/pick_projects.py` reads the **Project line library** and the JSON block under **Project match terms**.

## Certifications

| # | Exact name on the certificate | Issuer | Issued | Status |
|---|---|---|---|---|
| C1 | Google Analytics Certification | Google | May 2024 | VERIFIED |
| C2 | Email Marketing Certification | HubSpot Academy | Nov 2023 | VERIFIED |

### Resume-ready certification lines

- `Google Analytics Certification | Google | 2024`
- `Email Marketing Certification | HubSpot Academy | 2023`

**Never list:** nothing else is on the record.

## Projects

| # | Project (name on record) | When | Context | What was built | Tools | Real numbers | URL | Status |
|---|---|---|---|---|---|---|---|---|
| P1 | Cork Coffee Map | Mar 2025 | personal build | A website with a map and a page for every independent cafe in Cork | WordPress, Canva, Google Analytics | 60 cafes, 1,200 visits a month from search | none | VERIFIED |
| P2 | Food Waste Week | Apr 2022 | Lee Valley University module | An Instagram and poster campaign in the student canteen, in a team of 4 | Instagram, Canva | six weeks, 18,000 views, 12% less food waste | none | VERIFIED |
| P3 | Newsletter Benchmark | Aug 2024 | personal build | A dashboard that compares subject lines and send times of public newsletters | Looker Studio, Google Sheets | 40 newsletters over 10 weeks | none | VERIFIED |

## Pool rules for resumes

- **Pool:** P1-P3.
- **Context tags** (only these): "(personal build, 2025)", "(personal build, 2024)", "(Lee Valley University module, 2022)".
- **Public links:** none.
- **Same data:** none.

| JD family | Usual first | Usual second | Usual third |
|---|---|---|---|
| Marketing | P1 | P3 | P2 |

## Project line library

### P1 Cork Coffee Map (personal build, 2025)

| Fits | Line | Words |
|---|---|---|
| M, A, S, O, T | **Cork Coffee Map (personal build, 2025):** Built a WordPress website with a page for each of 60 independent cafes, wrote all the SEO content and grew it to 1,200 visits a month from search. | 28 |

### P2 Food Waste Week (Lee Valley University module, 2022)

| Fits | Line | Words |
|---|---|---|
| M, A, S, O | **Food Waste Week (Lee Valley University module, 2022):** Ran a six-week Instagram and poster campaign in a team of 4 that reached 18,000 views and cut food waste in the student canteen by 12%. | 26 |

### P3 Newsletter Benchmark (personal build, 2024)

| Fits | Line | Words |
|---|---|---|
| M, A, O, T | **Newsletter Benchmark (personal build, 2024):** Built a Looker Studio dashboard that compares subject lines and send times of 40 public email newsletters, logged in Google Sheets over 10 weeks. | 24 |

## Project match terms (read by tools/pick_projects.py)

```json
{
 "pool": {
  "P1": {"name": "Cork Coffee Map", "when": "2025-03", "identify": "Cork Coffee Map|coffee map",
   "terms": [
    {"regex": "WordPress", "weight": 3, "label": "WordPress"},
    {"regex": "SEO|search engine optimi[sz]ation", "weight": 2, "label": "SEO"},
    {"regex": "web ?sites?|web pages?", "weight": 2, "label": "website"},
    {"regex": "content", "weight": 1, "label": "content"},
    {"regex": "Google Analytics", "weight": 2, "label": "Google Analytics"},
    {"regex": "cafes?|hospitality|hotels?", "weight": 1, "label": "hospitality", "kind": "domain"}
   ]},
  "P2": {"name": "Food Waste Week", "when": "2022-04", "identify": "Food Waste Week|food waste",
   "terms": [
    {"regex": "Instagram", "weight": 3, "label": "Instagram"},
    {"regex": "social media", "weight": 2, "label": "social media"},
    {"regex": "campaigns?", "weight": 1, "label": "campaign"},
    {"regex": "sustainab\\w*|charit\\w*|food", "weight": 1, "label": "sustainability", "kind": "domain"}
   ]},
  "P3": {"name": "Newsletter Benchmark", "when": "2024-08", "identify": "Newsletter Benchmark",
   "terms": [
    {"regex": "Looker Studio|Data Studio", "weight": 3, "label": "Looker Studio"},
    {"regex": "newsletters?|email marketing", "weight": 2, "label": "email marketing"},
    {"regex": "dashboards?|reporting", "weight": 2, "label": "reporting"},
    {"regex": "Google Sheets|Excel|spreadsheets?", "weight": 1, "label": "spreadsheets"}
   ]}
 },
 "not_pool": [
  {"regex": "Harbourline|Quillstone", "why": "paid work for an employer stays a bullet under that job"}
 ],
 "same_data_pairs": []
}
```

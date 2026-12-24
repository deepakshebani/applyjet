# Projects and certifications: verified fact sheet (Alex Morgan, made up)

Facts only from the tables below. `tools/pick_projects.py` reads the **Project line library** and the JSON block under **Project match terms**.

## Certifications

| # | Exact name on the certificate | Issuer | Issued | Status |
|---|---|---|---|---|
| C1 | Inbound Sales Certification | HubSpot Academy | Apr 2023 | VERIFIED |
| C2 | Google Analytics Certification | Google | Oct 2024 | VERIFIED |

### Resume-ready certification lines

- `Inbound Sales Certification | HubSpot Academy | 2023`
- `Google Analytics Certification | Google | 2024`

**Never list:** nothing else is on the record.

## Projects

| # | Project (name on record) | When | Context | What was built | Tools | Real numbers | URL | Status |
|---|---|---|---|---|---|---|---|---|
| P1 | CRM Follow-up Reminders | May 2025 | personal build | Automations that remind of every open follow-up and write the call notes into the CRM | HubSpot, Zapier | 300 contacts, no missed follow-up in 6 months | none | VERIFIED |
| P2 | Dublin Event Finder | Sep 2024 | personal build | A website that collects free events in Dublin every night | Python, Google Sheets | 1,400 events, 2,000 visits a month | none | VERIFIED |
| P3 | Call Dashboard | Nov 2023 | personal build | A dashboard that shows which call openings lead to a meeting | Looker Studio, Google Sheets | 1,200 calls over 12 weeks | none | VERIFIED |

## Pool rules for resumes

- **Pool:** P1-P3.
- **Context tags** (only these): "(personal build, 2025)", "(personal build, 2024)", "(personal build, 2023)".
- **Public links:** none.
- **Same data:** none.

| JD family | Usual first | Usual second | Usual third |
|---|---|---|---|
| Sales | P1 | P3 | P2 |
| AI / SaaS | P1 | P2 | P3 |

## Project line library

### P1 CRM Follow-up Reminders (personal build, 2025)

| Fits | Line | Words |
|---|---|---|
| S, A, O, T | **CRM Follow-up Reminders (personal build, 2025):** Built HubSpot and Zapier automations that write call notes into the CRM and remind of every open follow-up, with none missed across 300 contacts in 6 months. | 30 |

### P2 Dublin Event Finder (personal build, 2024)

| Fits | Line | Words |
|---|---|---|
| M, O, T | **Dublin Event Finder (personal build, 2024):** Built a website in Python that collects free events every night, lists 1,400 of them and brings 2,000 visits a month from search. | 27 |

### P3 Call Dashboard (personal build, 2023)

| Fits | Line | Words |
|---|---|---|
| S, A, M, O | **Call Dashboard (personal build, 2023):** Built a Looker Studio dashboard that shows which call openings lead to a meeting, from 1,200 cold calls logged over 12 weeks. | 26 |

## Project match terms (read by tools/pick_projects.py)

```json
{
 "pool": {
  "P1": {"name": "CRM Follow-up Reminders", "when": "2025-05", "identify": "CRM Follow-up Reminders|follow-up reminders",
   "terms": [
    {"regex": "HubSpot", "weight": 3, "label": "HubSpot"},
    {"regex": "Zapier", "weight": 3, "label": "Zapier"},
    {"regex": "CRM", "weight": 2, "label": "CRM"},
    {"regex": "automat\\w+|workflows?", "weight": 2, "label": "automation"},
    {"regex": "follow[- ]ups?", "weight": 1, "label": "follow-up"}
   ]},
  "P2": {"name": "Dublin Event Finder", "when": "2024-09", "identify": "Dublin Event Finder|event finder",
   "terms": [
    {"regex": "Python", "weight": 3, "label": "Python"},
    {"regex": "web ?sites?|web pages?", "weight": 2, "label": "website"},
    {"regex": "scraping|data collection", "weight": 2, "label": "data collection"},
    {"regex": "events?", "weight": 1, "label": "events", "kind": "domain"}
   ]},
  "P3": {"name": "Call Dashboard", "when": "2023-11", "identify": "Call Dashboard",
   "terms": [
    {"regex": "Looker Studio|Data Studio", "weight": 3, "label": "Looker Studio"},
    {"regex": "dashboards?|reporting", "weight": 2, "label": "reporting"},
    {"regex": "cold call\\w*|outbound", "weight": 2, "label": "cold calling"},
    {"regex": "Google Sheets|Excel|spreadsheets?", "weight": 1, "label": "spreadsheets"}
   ]}
 },
 "not_pool": [
  {"regex": "Brightwater|Larkfield", "why": "paid work for an employer stays a bullet under that job"}
 ],
 "same_data_pairs": []
}
```

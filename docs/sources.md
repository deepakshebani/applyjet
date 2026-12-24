# Job sources and how to crawl them

`python tools/applyjet.py find` searches LinkedIn's public listings, the Greenhouse, Ashby and Lever boards and, for "remote only", three remote job feeds in one go (it wraps `tools/find_jobs.py`), and LinkedIn through Firecrawl when there is a key. The other sites you search with your own tools and bring in with `find --offline --import rows.json`. The candidate can switch sites off or add one (Customize, Connections): search only those that `python tools/config.py brief` lists. Firecrawl can *search* LinkedIn but will not *scrape* linkedin.com: read a LinkedIn posting through the guest API (home connection), a browser tool, or the company's own posting.

## Where it searches

- Places, way of working (any, on-site or hybrid, remote only), right to work, visa, languages and lowest pay are settings of each person: Schedule on the dashboard, shown by `python tools/world.py me`. The search takes them from there. For one run only: `python tools/applyjet.py find --place "Berlin, Germany" --place Austria --way remote`.
- A source that wants one place gets up to 3 search places in a run. An area such as Europe stands for its main countries, and more than 3 take turns by the day.
- `tools/world.py` decides on each job. At another place or with another way of working it is not in the list, only counted: "Left out: 31 not in a chosen place, 9 not remote". What fails a later rule (right to work, language, pay) stays in the list with the reason as a flag.
- Remote only: no on-site or hybrid job is listed. A job whose posting nobody has read yet stays with "not known yet if it is remote".
- Write the place of a job into `location` of a row for `--import` exactly as the source says it, also "Hybrid, Berlin, Germany" or "Remote, EMEA". Leave it empty when it is not said; never put the search place there.

In the table, `<place>` is a search place such as Berlin, `<country>` its country, `<xx>` its code. `find` prints these questions ready to use for the sites it cannot search.

| Source | Best method | Fallback | Notes |
|---|---|---|---|
| LinkedIn | `python tools/applyjet.py find` (guest API built in, at most 3 requests for a search word) | `tools/firecrawl.py search 'site:<xx>.linkedin.com/jobs/view "<keyword>" <place>' --location "<place>, <country>" --country <XX> --tbs qdr:w` | Firecrawl refuses to *scrape* linkedin.com, but its *search* returns job URLs, titles and snippets. Always give the country: without one it searches as if from the United States. The countries with an address of their own: `li` in `config/places.json`, else `site:linkedin.com`. The guest API works from a home connection and is blocked in cloud sandboxes (proxy 403). Full JD: `https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/<id>` (home connection) or find the company's own posting. |
| Indeed | Indeed MCP connector: `search_jobs` (`country_code` `<XX>`, `location` `<place>`, or `remote`), once for each search place, then `get_job_details` (job_id) | Firecrawl search `site:<xx>.indeed.com <keyword> <place>` | No public API without the connector. |
| Greenhouse | `tools/ats_boards.py` (boards-api.greenhouse.io/v1/boards/<slug>/jobs?content=true) | Firecrawl search `site:job-boards.greenhouse.io <place> "<keyword>"` + `firecrawl.py scrape` | Direct API blocked in some cloud sandboxes. |
| Ashby | `tools/ats_boards.py` (api.ashbyhq.com/posting-api/job-board/<slug>) | Firecrawl search `site:jobs.ashbyhq.com <place>` | `workplaceType` says how the work is done. `isRemote` counts for nothing: it is true on many hybrid jobs. |
| Lever | `tools/ats_boards.py` (api.lever.co/v0/postings/<slug>?mode=json) | Firecrawl search `site:jobs.lever.co <place>` | |
| Workday | Firecrawl search `site:myworkdayjobs.com <keyword> <country>` | Company careers page | Apply needs the candidate's Workday account per company. |
| IrishJobs / Jobs.ie | Firecrawl search `site:irishjobs.ie <keyword> Ireland` + scrape | | Only when a chosen place is in Ireland (`cc` of the site in the settings). Many recruiter agencies; check the real employer. |
| Company career pages | Firecrawl search `"<Company>" careers <place> <keyword>` + scrape | | Top-tier list in `tools/companies.py`. |
| Recruiters / referrals | Firecrawl search `site:linkedin.com/in "<Company>" (recruiter OR "talent acquisition") <country>` | LinkedIn people search links (candidate opens them) | Returns public profile titles only. Never guess emails. |

The boards are lists in `tools/companies.py`: all jobs of a company, in every country. `OFF` there names the boards that are not asked and why: Ashby `deel` and Lever `spotify` looked dead on 23 Dec 2026.

## Remote job feeds

`tools/remote_feeds.py` asks them only when the way of working is "remote only" and the feed is switched on (Job sites). No key, and only search words and a country go out.

| Feed | Address | What it asks for |
|---|---|---|
| Himalayas | `https://himalayas.app/jobs/api/search?q=<words>&country=<XX>&page=1` | A visible link to them, their job link unchanged, not passed on to job boards. `locationRestrictions` is the list of countries, empty = anywhere |
| Jobicy | `https://jobicy.com/api/jobs?count=100&geo=<country>&tag=<word>` | Credit and their job link. `jobGeo` holds the countries and areas |
| We Work Remotely | `https://weworkremotely.com/categories/remote-sales-and-marketing-jobs.rss` | Links lead back to them. `<country>` counts; without one a narrow `<region>` ("USA Only") counts, "Anywhere in the World" says nothing. Sales and marketing jobs only |

- One request for a feed and run, Himalayas up to 5: more words or countries take turns by the day. An answer counts for 6 hours (`jobs/feeds.json`). After "429 too many requests" the feed is left alone for 6 hours, and the search says so.
- The user agent is "ApplyJet/1.0 (job search for one person)". `source` is the name of the feed and `link` its own address, unchanged: that is the credit. Never shorten or clean these links.
- Not used: Arbeitnow (commercial use only after asking them), Remotive (its robots.txt blocks `/api/`), Remote OK (blocks AI crawlers by name), Working Nomads (terms not read yet). Do not search them with a script.

## Environments

- **Home PC / laptop:** every method works.
- **Claude Code cloud routine:** direct HTTP to linkedin.com and ATS APIs is blocked by the sandbox proxy. Use the Firecrawl and Indeed connectors (MCP) instead.
- **Other agents (GPT, Codex, Gemini and others):** set `FIRECRAWL_API_KEY` and use `tools/firecrawl.py`; direct ATS APIs usually work. `python tools/applyjet.py doctor` says which sources are reachable.

## Firecrawl REST API (used by `tools/firecrawl.py`)

- Search: `POST https://api.firecrawl.dev/v2/search` body `{"query": "...", "limit": 20, "sources": ["web"], "tbs": "qdr:w", "location": "Berlin, Germany", "country": "DE"}` → `data.web[] = {url, title, description}`. About 2 credits per call.
- Scrape: `POST https://api.firecrawl.dev/v2/scrape` body `{"url": "...", "formats": ["markdown"], "onlyMainContent": true}` → `data.markdown`. About 1 credit.
- Header: `Authorization: Bearer $FIRECRAWL_API_KEY`.

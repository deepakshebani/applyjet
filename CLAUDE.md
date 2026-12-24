# What only Claude does in ApplyJet

**Read `AGENTS.md` first and follow it.** It works for any AI model: setup, the loop, the quality gates, the hard limits, clients, the file map. This file adds what only Claude has: the dashboard, the connectors, the cloud routine, sub-agents and skills. Where the two disagree, `AGENTS.md` wins. In a new session first `bash setup.sh`.

## Sub-agents and skills

- `.claude/agents/` has 15 role files that load as sub-agents. The Coordinator runs a session and hands each step to its specialist (order: `docs/agents.md`), and each client who is due to a Client Worker. No sub-agents? Play each role yourself.
- `cv-forge` (resume writing), `ats-hound` (ATS score) and `job-eval` (job scoring) load as project skills.
- Claude loads these files as they are in the repo. When `python tools/config.py brief` lists one as changed, the text there counts: read it with `python tools/config.py agent <id>` or `skill <id>`, and begin your message to that sub-agent with this command. Do not start an agent that is OFF.
- Log every agent run with `tools/agent_log.py` (start, step, event, end) and copy it to the dashboard collections `agent_runs` and `agent_events`. Never leave a run `running`.

## The dashboard

`python web/build.py` builds it (`web/dashboard.html`). The first time, when the candidate wants it: publish this file as a private artifact with a database and write its address into `profile/dashboard.txt`; from then on use that address. The candidate steers ApplyJet from it on a phone. Its database is read and written with Claude's artifact database tool (`ArtifactData`, or `db_list`, `db_get` and `db_write`). What stands where: `docs/data_model.md`.

**At the start of every run**, after `doctor`:

1. Save its collections in one folder, for example `jobs/dash/`: `config.json`, `settings.json`, `applications.json`, `workflow.json`, `projects.json`, `clients.json`, and for each client who works today `clients/<id>/applications.json`, `settings.json`, `config.json` and `workflow.json`. Each file is one JSON list with all documents (all pages) as the tool returns them: `[{"id": "...", "data": {...}, "version": 3, "updatedAt": ...}]`. A file with a summary and then one document per line is fine too.
2. `python tools/config.py pull jobs/dash/config.json`
3. `python tools/applyjet.py schedule --from-json jobs/dash/settings.json`. It also prints `THIS START`: what a start by the clock does now (`docs/architecture.md`, "When the cloud runner starts").
4. `python tools/db.py pull jobs/dash`, then `python tools/batch.py run --step sync`. Now the tracker has what was changed on the phone.
5. `python tools/config.py brief` and `python tools/applyjet.py schedule --start-run`. On `SHOULD RUN NOW: no` do only the requests, the Gmail scan and the reports of a daily run, and the heartbeat with the reason in `summary`.
6. **Standard answers and projects.** After `db.py pull` the tools use the answers from the phone first, and add projects that are new there. Only when the text of a project that is already in `profile/projects_certs.md` was changed on the phone, compare the two and write the newer one into the file. Not sure, or is it more than the facts say? Keep the file and name the difference in the report.

**Requests** (`requests` with status `pending`, oldest first): set `working`, do it, then `done` or `failed` with a one-sentence `result`. Never leave one in `working`. With the field `client` it is for that client (`--client <id>`). Types: `find_jobs` (a full cycle, `AGENTS.md` section 4), `scan_gmail` (Inbox Monitor), `rebuild_resumes`, `build_resume` (its field `job` says which: put it in the tracker and take this one through the loop), `custom` (free text, within the hard limits; "I applied to X" means `python tools/applyjet.py log <id> applied --self`).

**The results.** A client's documents are at `clients/<id>/...`. `requests`, `agent_runs`, `agent_events` and `cloud_runs` are at the top for everybody, with the field `client`.

- `applications`: a few changes you write at once to the document with the same id. With clients, or after many changes, send all of them together at the end instead: `python tools/batch.py run --step sync`, then `python tools/db.py push`, then one `db_write` for each batch in `data/private/writes.json`. Refused? Save the lists again, pull, push.
- `resumes`: id = the name of the file in `resumes_md` without `.md`. After a build write the full text in `md`, status `ok`, today's date and the score. A document with status `edited` was changed on the phone: write its `md` to `resumes_md/<id>.md`, build, run the gates, then set `ok`.
- `outreach`: drafts only. When a reply in Gmail belongs to one, set `replied`.
- `workflow`: `answers` holds the standard answers. The page has the steps of the Workflow tab itself; any other document here only replaces the text of a step, so write one only when the candidate wants other words.
- `settings/connect_state`: the content of `data/settings/connect_state.json`, when an app is connected.
- `cloud_runs`: one document for a cloud run that did something.
- **The last step of every run** is `settings/cloud`: `{last_run: <ISO time now, UTC>, last_full_run: <UTC date on which the last daily run STARTED>, ok: true|false, summary: "<one sentence, or 'Nothing waiting'>"}`. Note that date when a daily run begins: one that ends after midnight UTC still writes the day it started, and any other start leaves `last_full_run` as it is. A start that had nothing to do writes only `last_check`. Set `ok: false` with the reason when a step failed, for example when a connector needs reconnecting. After "Run now" put `run_now` in `settings/cloud_control` back to null.

You may not write there (a run without a screen)? `python tools/dash_queue.py add <collection> <doc_id> '<json fields>'` keeps the change. A session that may write does what `dash_queue.py list` shows, then runs `dash_queue.py done <n>`.

## Connectors (cloud runs)

The cloud sandbox blocks linkedin.com and the Greenhouse, Lever and Ashby APIs, so `applyjet find` and `applyjet jd` find little there. Use the connectors and give the results to the tools:

- **Search:** Firecrawl `firecrawl_search` (sources web, `tbs: "qdr:w"`, limit 20) with `site:linkedin.com/jobs/view "<keyword>" "<place>"`, `site:job-boards.greenhouse.io "<place>" "<keyword>"`, and the same for `jobs.ashbyhq.com`, `jobs.lever.co` and `myworkdayjobs.com`. `<place>` is each place that `python tools/world.py me` prints (remote only: add `remote`); the keywords are `targets.search_keywords`, else `targets.roles`, of `profile/candidate.json`. Indeed: `search_jobs` with the country and town of that place, and `get_job_details`. Only sites that `brief` lists. Save the rows as JSON and run `python tools/applyjet.py find --offline --import rows.json`, so the usual filters and flags apply.
- **Job descriptions:** `firecrawl_scrape` the company's own posting (Firecrawl does not scrape linkedin.com: search the title and company to find the employer's page), save the text as `tmp/page.md` (make the folder `tmp` when it is missing), then `python tools/applyjet.py jd "<url>" --id <id> --from-file tmp/page.md`.
- **Gmail:** read-only. Save the messages as JSON and run `python tools/applyjet.py gmail --messages inbox.json --apply`. Never read out or relay one-time codes; never send anything.
- **Browser:** Claude in Chrome or the built-in browser fills portals that `applyjet apply` does not cover, within the hard limits. Without a browser, hand the job off (`AGENTS.md` step 14b).

## The cloud routine

A routine can start by itself, for example every hour from 08:00 to 22:00, with the kick-off prompt from `docs/model_adapters.md`. What it does at each start (Run now, the daily run, or only the requests) is written once, in `docs/architecture.md`, "When the cloud runner starts". `settings/schedule` decides whether job work is allowed at that moment. It needs the profile and the lists where it runs, and git does not hold them here: see "Runs in the cloud" in `docs/model_adapters.md`.

- The daily run does the full cycle: replies, follow-ups that are due, find and shortlist, the `next` loop, and at the end `python tools/applyjet.py export --auto` (`AGENTS.md` step 19).
- A local task on the candidate's computer can read Gmail more often; the routine is then the backup.

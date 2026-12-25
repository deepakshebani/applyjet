# ApplyJet: the complete process

The full reference: every stage with its commands, rules and exit codes. `AGENTS.md` is the short start page for any AI model and wins where the two differ. Section 9 lists the limits of the tools.

Paths start in the main folder of the repo. "The candidate" is the person jobs are applied for: the owner (`profile/`), or a client (`clients/<id>/profile/`, and `--client <id>` with every command). "Example person" is the made-up one in `profile.example/`: Alex Morgan, Dublin.

---

## 1. The names used in the guides

What ApplyJet does, in ten lines: `AGENTS.md` section 1. How the parts fit together, with a picture: `docs/architecture.md`.

| Name | What it is | Where it lives |
|---|---|---|
| **applyjet** | The one command that leads through everything. Every step is a subcommand; `next` says what to do. | `tools/applyjet.py`, `tools/tracker.py` |
| **Profile** | Everything about the candidate: settings and form answers, true facts, projects and certifications. | `profile/` (blank copy `profile.template/`), loader `tools/profile.py` |
| **Customize** | What the candidate changed in the dashboard: limits, sections, stages, own fields, job sites, and the texts of prompts, agents and skills. | standard: `config/applyjet.json`; read with `tools/config.py`; guide `docs/customize.md` |
| **CV Forge** | The resume writing skill: fact ledger, fit call, evidence match, audit and coach scripts. | `.claude/skills/cv-forge/`, `tools/resume_audit.py` |
| **Resume prompt** | The final rules for a resume. They win over every other resume rule. | `prompts/resume_prompt.md`, read with `python tools/config.py prompt resume` |
| **ATS Hound** | Offline ATS score: how well a resume matches a posting, term by term. | `tools/ats_hound.py`, `data/ats_hound_dict.json`, `docs/ats_hound.md` |
| **job-eval** | Scores a job 1-5 (match table, is the job real, verdict). | `.claude/skills/job-eval/SKILL.md` |
| **Form filler** | Fills Greenhouse, Lever and Ashby forms with Playwright; stops at any wall. | `tools/apply_form.py` (`applyjet apply`) |
| **Roles** | 15 plain texts, one for each role, from Coordinator to Client Worker. Claude loads them as sub-agents; other models read the one for their step. | `.claude/agents/`, `docs/agents.md` |
| **Tracker** | `data/applications.json`, one row for each job. | `tools/tracker.py`, `docs/data_model.md` |
| **Clients** | Other people jobs are applied for, several at the same time, each with their own folder. | `clients/<id>/`, `tools/clients.py`, `batch.py`, `guard.py`, `docs/clients.md` |
| **Database, API** | The data of everybody in one file, and the way for other programs to use it. | `data/applyjet.db`, `tools/db.py`, `tools/api.py`, `docs/database.md` |
| **Connections** | CRMs and other apps, other AI models. | `tools/connect.py`, `ai.py`, `docs/connections.md` |
| **Dashboard** | A page at claude.ai, also for the phone: shows everything, takes requests and settings. Claude reads and writes its database. | `web/`, `CLAUDE.md` |

---

## 2. From start to end

```mermaid
flowchart TD
    T["Trigger<br/>scheduled run, phone request, or a model told to run AGENTS.md"] --> DR["doctor<br/>setup + profile check"]
    DR --> B["settings from the dashboard: config.py pull, brief<br/>Claude: also the requests from the phone"]
    B --> SC{"schedule<br/>SHOULD RUN NOW?"}
    SC -->|no| RP
    SC -->|yes| GM0["gmail --apply, due"]
    SC -->|"yes, for each client who is due"| CW["one Client Worker each<br/>the same loop with their files"]
    CW --> RP
    GM0 --> F["1. find<br/>ATS boards, LinkedIn guest API, --import rows from web search"]
    F --> S["2. shortlist<br/>flags, duplicates, rank"]
    S --> N{{"next<br/>picks the job and step"}}
    N --> O{"3. open-check"}
    O -->|closed| C1["log closed"]
    O -->|unknown| OM["model checks the page, log open or closed"]
    O -->|open| J["4. jd<br/>save JD, 25 keywords"]
    J --> E{"5. evaluate<br/>job-eval score"}
    E -->|"below 3.5, or 3.5-3.9 with no reason"| SK["log skipped"]
    E -->|"4.0+"| W["6. write<br/>resume .md from the resume prompt + profile/"]
    W --> H{"7. humanise clean?"}
    H -->|no| W
    H -->|yes| D["8. build .docx"]
    D --> G{"9. gates<br/>humanise, keywords, projects, ATS 85, 2 pages, clean file"}
    G -->|"FAIL, fixable with true terms"| W
    G -->|"below 85 at the honest ceiling"| HO["handoff WAITING: the human decides"]
    G -->|PASS| CL["10. letter, if the form has a field"]
    CL --> MD{"13. schedule mode"}
    MD -->|"prepare (the default)"| RS["handoff READY_TO_SUBMIT"]
    MD -->|"auto_submit, for a client with their consent"| A{"apply"}
    A -->|"Greenhouse / Lever / Ashby"| AF["applyjet apply --submit<br/>re-checks gates + fresh open-check"]
    A -->|"other portal, model has a browser"| BR["fill per portal_playbook, submit"]
    A -->|"no browser"| RS
    AF -->|"sign-in, code or CAPTCHA wall"| WL{"cleared within 5 min of 30 s re-checks?"}
    BR -->|wall| WL
    WL -->|yes| AF
    WL -->|no| HW["handoff WAITING"]
    AF --> TR["14. log applied<br/>date today, follow_up later"]
    BR --> TR
    TR --> GM["15. gmail replies"]
    GM --> FU["16. followup drafts"]
    FU --> RP["Report, CRM reports, heartbeat"]
    HO --> N
    RS --> N
    HW --> N
```

Steps are numbered as in `docs/workflow.md` (16 steps). Steps 11 (log) and 12 (keep it private) run after the gates and again after applying.

---

## 3. Stage by stage

Every command below is run from the repo root. Where a stage names a file in `prompts/`, `.claude/agents/` or `.claude/skills/`, take the text that counts today with `python tools/config.py prompt|agent|skill <id>`. Every `applyjet` subcommand takes `--json`; exit code 0 means success or PASS. Claude runs also log each role's run with `tools/agent_log.py` (start, step, event, end) and mirror it to the dashboard (`CLAUDE.md`).

### Stage 0. Start of a run

- **Setup check:** `python tools/applyjet.py doctor`. It checks Python packages, the page count engine (LibreOffice), Word for page fill (Windows only), every tool, the profile (`tools/profile.py --check`), the form answers, the tracker, scores.csv and the ATS dictionary, and lists what the model must supply itself (web search, a browser, Gmail, writing, judgement). It ends with `DOCTOR: ready`.
- **Settings:** `python tools/config.py pull <file>` and `python tools/applyjet.py schedule --from-json <file>` take the dashboard's copy, when your runtime can read the dashboard. Then always `python tools/config.py brief`: what counts today. It names the agents that are off; nobody does their step.
- **Schedule:** `python tools/applyjet.py schedule --start-run` prints the schedule and `SHOULD RUN NOW: yes|no (<reason>)`. No means: switched off, paused, not a run day, outside the hours, or a limit is used up. Then no job work: only replies, follow-ups and reports of a daily run. The fields: `docs/data_model.md`, "settings/schedule".
- **Claude in the cloud:** what a start by the clock does is in `docs/architecture.md`, "When the cloud runner starts"; the requests from the phone in `CLAUDE.md`.
- **Clients:** `python tools/batch.py plan` says who is due. Each of them gets one Client Worker, at the same time (`docs/clients.md`).
- **Replies and due follow-ups first:** `python tools/applyjet.py gmail --days 3 --apply` and `python tools/applyjet.py due`.

### Stage 1. Find

- **Owner:** Scout (`.claude/agents/scout.md`), sources in `docs/sources.md`, lists in `tools/companies.py`.
- **Command:** `python tools/applyjet.py find --days 7 --max 40` (runs `tools/find_jobs.py`; `--offline` skips the network).
- **Sources:** 21 Greenhouse, 9 Ashby and 3 Lever company boards (`tools/ats_boards.py`), the LinkedIn guest API, Firecrawl LinkedIn search when `FIRECRAWL_API_KEY` is set, and for remote only three remote job feeds (`tools/remote_feeds.py`). Indeed and general web search come from the model's own tools: save rows `{company, title, url, location, source}` as JSON and run `python tools/applyjet.py find --offline --import rows.json` so the same filters and flags apply. In the cloud, direct ATS and LinkedIn requests are blocked; Claude uses Firecrawl and Indeed connectors (`CLAUDE.md`), other models their own web search. Which sites are switched on: `python tools/config.py brief` (Customize, Connections).
- **Keywords and places:** `targets.search_keywords` of `profile/candidate.json`, else `targets.roles` (the example person uses the keywords in `tools/companies.py` too: `"built_in_search": true`); the places and the way of working of the settings (`python tools/world.py me`; for one search `find --place "Berlin, Germany" --way remote`). A job at another place or with another way of working is left out and only counted ("Left out: ..."). More: `AGENTS.md`, "Work anywhere".
- **Processing:** in-run de-duplication on company plus title, automatic flags (`title to avoid` for a word of `targets.avoid_title_words`, `N+ years` above `targets.max_years_required`, and what `tools/world.py` says about right to work, sponsor, language and pay), `tracked as <id>` for jobs already in the tracker (flagged, not dropped), top-tier marking, sorted unflagged first.
- **Output:** `jobs/candidates.json` (schema `data/schema/candidates.schema.json`). A failing source is reported and the others carry on.

### Stage 2. Shortlist

- **Owner:** Screener (`.claude/agents/screener.md`).
- **Command:** `python tools/applyjet.py shortlist --top 10` adds the best unflagged, untracked candidates to the tracker as `shortlisted` (`--include-flagged` to review flagged ones by hand).
- **Rules** (`profile/candidate.json`, `docs/workflow.md` step 2): place, way of working, right to work, language and pay as `python tools/world.py check --id <id>` says; skip when the job asks for more years than `targets.max_years_required` or the title has a word of `targets.avoid_title_words` (without these fields there is no limit); company rules.
- **Duplicates:** `python tools/tracker.py dup "<Company>" "<Role>"` (exit 1 and `DUPLICATE: <id>` when tracked). Claude also checks the dashboard `applications` collection.

### Stage 3. Open-check

- **Command:** `python tools/applyjet.py open-check "<url>" --id <id>` (`tools/open_check.py`). Exit 0 open, 1 closed, 2 unknown. It recognises LinkedIn, Indeed, Greenhouse, Lever, Ashby, Workday and generic pages; no network gives "unknown", never a crash.
- **Unknown:** `next` asks for `open-check-manual`: the model opens the page itself, then `applyjet log <id> open` or `log <id> closed`. A model with no way to open pages hands the job off.
- **Freshness:** an open-check older than 3 days is redone before more work and before any submit (`tracker.py` `OPEN_TTL_DAYS`).
- **Closed:** `applyjet log <id> closed`; no resume is built.

### Stage 4. Read the job description

- **Command:** `python tools/applyjet.py jd "<url>" --id <id> --role "<Role>"` saves `jobs/jd_<Company>_<Role>.txt` (`tools/jd_fetch.py`: LinkedIn guest posting API, then Greenhouse, Lever or Ashby APIs, then direct HTTP, then Firecrawl). If the tools cannot fetch it, the model reads the page itself, saves the whole text as `tmp/page.md` (make the folder `tmp` when it is missing; git leaves it out) and runs `applyjet jd "<url>" --id <id> --from-file tmp/page.md`. The saved answer of a page tool (JSON with `markdown`) is taken as it is. Each part of the page or answer that is not in the file stands in a line `LEFT OUT` (a cookie banner, similar jobs, a translation, the text about the company): read these lines, and when something there belongs to the advert, run it again with `--take <part>,<part>`, the names of all its parts, or with `--whole` for the whole page. A file with fewer than 350 words is refused until `--whole` says that every sentence of the advert is in it: most adverts have 400 to 1,500 words, and a score against a summary says nothing.
- **Trim:** keep the whole advert, every sentence, also the company text, benefits and equal opportunities: ATS Hound and the sites that employers use count their words. Only menus, cookie text, similar jobs and apply-button text go. The tool leaves out the text about the company only when it is a field of its own in the answer of a job site; `--take` adds it.
- **Keywords (required):** `python tools/keyword_score.py extract <jd file>` gives 25 starting keywords; edit them by hand and record them with `applyjet set <id> "keywords=k1,k2,..."`. After a passing evaluation `next` asks for this as the `keywords` step before `write`, and `gates --id` fails the keyword gate when none are recorded.
- **Analysis (optional):** the prompt `jd_analysis` extracts facts and keywords into `jobs/jd_<Company>_<Role>.json`; it does not score.

### Stage 5. Evaluate

- **Owner:** Screener with the job-eval skill (`.claude/skills/job-eval/SKILL.md`).
- **Steps:** gates (still open, not a duplicate, profile rules), a requirement-by-requirement match table, how likely the job is real, and one score 1-5 with a confidence level. Output `jobs/eval_<Company>_<Role>.md`.
- **Record:** `python tools/applyjet.py log <id> evaluated --score <1-5>` (sets `eval_score` and `fit` = score x 20) and `applyjet set <id> eval_file=jobs/eval_<Company>_<Role>.md`.
- **Gate:** 4.0+ build; 3.5-3.9 only with the candidate's reason (`applyjet set <id> "eval_reason=<reason>" eval_verdict=build`); below 3.5 skip (`applyjet log <id> skipped --note "eval <score>"`). `next` enforces this.

### Stage 6. Write the resume

- **Owner:** Resume Writer with CV Forge.
- **Rules:** the prompt `resume` (`python tools/config.py prompt resume`) wins over every other resume rule; `docs/resume_rules.md` is a summary. Facts come only from `python tools/config.py facts` and `profile/projects_certs.md`; if a fact cannot be proven, stop and flag rather than write.
- **Main rules** (sections of the standard prompt in brackets; what the candidate changed in Customize wins):
  1. Fact ledger and fit call (CV Forge step 0); recruiter gap check: missing skills are never added.
  2. JD analysis: exact title, seniority, must-haves, 20-25 keywords in tiers, the JD's function words.
  3. Job headings are designations: JD function words plus the real level word, 2-5 words, no brackets; never raise seniority; portal fields get the official title from `profile/facts.md` (section 6).
  4. Key Skills: 3-4 groups, at most 5 printed lines, every item proven elsewhere in the resume (section 7).
  5. Bullets in X-Y-Z form with real numbers, no verb more than twice, counts per role from the prompt (section 8).
  6. Projects: only JD-relevant ones, 0-3 one-line projects of 18-28 words. `python tools/applyjet.py projects <jd file>` ranks the pool Direct, Strong, Supporting or Irrelevant and prints the lines to paste; no Projects section when nothing fits.
  7. Summary written last: 3 sentences, 35-50 words, no "I", no current employer name, no claim of the target title (section 10).
  8. No headline line (section 12); the builders ignore anything before the first `## ` heading.
  9. Certifications from the ready lines in `profile/projects_certs.md`, never the never-list.
- **File name:** `next` prints the computed name (`python tools/profile.py --code "<Company>"` shows it: `XYZ Bakery` gives `XYZBakery_v8` and code `XYZ`). Only `*_v8.md` files count; `next` asks for a fresh write when `resume_md` points at an older file.
- **Output:** `resumes_md/<Company>_v8.md` starting at `## Professional Summary` and ending with `## Key Optimizations Summary` (Markdown only, never printed). Record it: `applyjet set <id> resume_md=resumes_md/<file>.md`.

### Stage 7. Humanise

- **Command:** `python tools/humanize_check.py resumes_md/<file>.md "<25 keywords>"`. Must print `Humanise check: clean` (exit 0). It flags AI-sounding words (JD keywords exempt), em dashes and " -- ", repeated openers, uniform bullet lengths, comma-stacked bullets and the word "I".
- **On fail:** rewrite the flagged lines and run it again. The same check is gate 1 of `applyjet gates`.

### Stage 8. Build the .docx

- **Command:** `python tools/applyjet.py build <MdName> <Code> --id <id>` (`tools/md2docx_v7.py`; `<MdName>` may also be given as `resumes_md/<MdName>.md`). Output `resumes/<prefix>-<Code>.docx`, prefix from `profile/candidate.json` (sample: `Alex-Morgan-MH.docx`).
- **Code:** a short capital company code from CamelCase initials or the first three letters (MintHaven MH, OliveFarm OF, NutTV NTV, Tilia TIL, XYZ XYZ); a name that starts with an all-capitals brand keeps it (XYZ Bakery XYZ); next letter if taken; a second role at the same company adds a tag such as `-MH-SDR` (prompt section 15, `python tools/profile.py --code "<Company>"`; `next` prints the code in the `build` hint).
- **Layout** (the standard; Customize, Resume format can change it): Letter paper for a job in the US or Canada, else A4 (with `--id`), Calibri 10.5, name and contact line from the profile, section rules, jobs kept together, body never below 9.5 pt.
- **Metadata** (`tools/docmeta.py`): author from the profile, title "Resume" or "Cover Letter", no tool traces.
- A rebuild clears `gates_passed`, so the gates must run again.

### Stage 9. Gates

- **Command:** `python tools/applyjet.py gates <md> <jd> <docx> --id <id> [--keywords "k1,..."] [--title "<JD title>"]`. One PASS, FAIL, WARN or SKIP line per gate; exit 0 only when every required gate passes. Results go on the tracker row (`gates`, `gates_passed`, `gated_at`, `ats_score`).
- **The gates,** what passes and which are required: `AGENTS.md` section 7. What to do when one fails: section 4 below.
- **Score log:** `gates --id` appends one row to `data/scores.csv` in the header format `Job,ATS score,Technical,Abilities,Other,Title,Date,Resume,Notes` (the ATS Hound result, the .docx and `GATES PASS|FAIL`).
- **Raising the ATS score** (ATS Hound skill): walk the "Biggest gains" list from the top, ignore gains under 0.5, keep a term only if `profile/facts.md` proves it, use the JD's exact form, never repeat a term beyond its JD count, never add a degree or skill the candidate lacks, no hidden text. Rescore each round; stop at 90 or the honest ceiling.
- **On fail:** `next` shows `fix-resume` with the failed gates. Fix only those, with true facts, rebuild and re-run. Below the limit at the honest ceiling the candidate decides: hand off with `WAITING`.
- **Report block** (ATS Hound role):

```
RESUME: <docx>
ATS HOUND: <Co> <role> <score>% (gate 85: PASS|FAIL) tech a/b abil c/d other e/f title <t> yes|no
ADDED (true): ...
MISSING (untrue, skipped): ...
CEILING: <score> | "not reached"
```

### Stage 10. Cover letter (only when the form has a field)

- **Owner:** Cover Letter Writer (`.claude/agents/cover-letter-writer.md`), prompt `cover_letter`.
- **Rule:** any cover letter field or upload gets a tailored letter of 220-300 words: the role and one real company reason, two real numbered results, one strength or project, a close; no clichés, no em dashes, no visa wording, no invented facts.
- **Record the need:** `applyjet set <id> letter_needed=true`; `next` then asks for `letter` before `apply`.
- **Command:** `python tools/applyjet.py letter resumes_md/<Company>_<Role>_CoverLetter.md <Code> --id <id>`: checks 220-300 body words and humanise (the word "I" is allowed in letters), builds `resumes/<prefix>-Letter-<Code>.docx` (`tools/letter2docx.py`) and cleans the metadata.

### Stages 11 and 12. Log, and keep it private

- **Owner:** Tracker (`.claude/agents/tracker.md`).
- **Tracker:** `build --id` and `gates --id` already record the resume, scores and gate results. Status changes go through `python tools/applyjet.py log <id> <status> --note "<...>"` (guarded transitions, `docs/data_model.md`); other fields through `python tools/applyjet.py set <id> key=value`. New rows come from `shortlist` or `python tools/tracker.py add --company ... --role ... --link ... --status shortlisted`.
- **Score log:** `gates --id` writes `data/scores.csv` itself. Never edit that file by hand.
- **Dashboard (Claude):** copy the resume there now; the applications go there all together at the end of the run (`CLAUDE.md`, "The results"). Not possible now: `python tools/dash_queue.py add`.
- **Git:** never commit or push what a run made. Profile, resumes, letters, postings, lists and clients are personal; `.gitignore` keeps them out. The candidate opens the papers on the computer or in the dashboard. Exception: a private repository of your own that a cloud service works in (`docs/model_adapters.md`, "Runs in the cloud"). Deliver the .docx, never a PDF.
- **Connected apps:** `python tools/connect.py --send` at the end of the run.

### Stage 13. Apply and submit

- **Owner:** Apply Assistant (`.claude/agents/apply-assistant.md`), portal rules in `docs/portal_playbook.md`.
- **Permission:** only when all of this is true: the schedule `mode` is `auto_submit`; every required gate has passed; the approval is recorded (the owner: `approvals` in `profile/candidate.json`; a client: `consent_submit_on` in their record). This also counts for cloud runs that nobody watches.
- **Mode `prepare` (the default):** `next` shows `ready_to_submit` instead of `apply`. Check the files and answers, then `applyjet set <id> "handoff=READY_TO_SUBMIT: prepare mode, <portal and answers>"`. `applyjet apply --submit` refuses (exit 7), and `log <id> applied` refuses unless `--self` says that a person has submitted it.
- **Gates before Submit:** open-check `open` within 3 days, eval 4.0+ (or 3.5-3.9 with the reason), `gates_passed` true for exactly this form address, resume and letter (a changed file or link means the gates run again), letter built if needed, not already applied. `next` shows `apply` only when all hold, and `applyjet apply --submit` checks them again (exit 6 if not).
- **Greenhouse, Lever, Ashby:** `python tools/applyjet.py apply <id>` is a dry run (fills, screenshots, reports); `python tools/applyjet.py apply <id> --submit` submits, waits for the thank-you page, saves `data/confirmations/<Company>_<date>.png` and logs `applied`. It uploads the .docx files, fills standard answers from `profile/candidate.json`, leaves demographics blank or "decline", ticks only required consent boxes, and rejects optional cookies. Exit codes: 0 done, 2 Playwright missing, 3 unsupported portal, 4 not sent (wall, unknown required question, or a field or upload that failed), 5 Submit was pressed but nothing confirmed it (UNSURE, a person must look), 6 not sent: something is against it now, 7 not allowed now (mode, consent, hours or limits). It uses Playwright's Chromium, or the installed Chrome or Edge.
- **Other portals** (Workday, LinkedIn Easy Apply, Indeed Apply, company sites): the model fills them in its own browser per `docs/portal_playbook.md`, attaches the tailored .docx, runs `python tools/world.py check --id <id> --send` before the last button (exit 1: hand over), submits, then `applyjet log <id> applied --note "<answers used>"`. Workday needs one account per company tenant, which only the human creates and signs into.
- **Walls:** at a sign-in, account, password, code or CAPTCHA page, tell the human once, re-check the same tab every 30 seconds for up to 5 minutes (`applyjet apply <id> --submit --headed --wait-human 300` does this for the covered portals), carry on if the page has moved on; otherwise hand off: `applyjet set <id> "handoff=WAITING: <what the human must do> <url>"`.
- **No browser:** prepare everything (resume, letter, answers in the notes), then `applyjet set <id> "handoff=READY_TO_SUBMIT: <why>"` and tell the human. `next` lists handed-off jobs under `HUMAN:` and moves on; logging `applied` clears the handoff.
- **Unknown required question:** answer it only from `profile/`; otherwise hand off. Nothing is guessed.
- **On fail:** an error on submit, "already applied" or a stuck portal: `applyjet log <id> skipped --note "<reason>"` and move on. Do not retry.

Standard answers: see `form_answers` and `salary_answers` in `profile/candidate.json`. Every visa, sponsor, citizenship or right-to-work question gets the answer of `python tools/world.py form --id <id> "<question>"`, which reads `rights` for the country of the job; no line for that country means no answer, and a person decides.

### Stage 14. Track

- `applyjet log <id> applied` sets status `applied`, date today and `follow_up` (7 days later, or what Customize says), and is refused until the gates have passed (`--self` when the candidate applied on their own, for example from a phone `custom` request "I applied to X").
- The dashboard gets the row with the exchange at the end of the run (`CLAUDE.md`, "The results").

### Stage 15. Gmail replies

- **Owner:** Inbox Monitor (`.claude/agents/inbox-monitor.md`).
- **Commands:** `python tools/applyjet.py gmail --days 3 --apply` over IMAP (needs `GMAIL_ADDRESS` and `GMAIL_APP_PASSWORD`, read-only, `BODY.PEEK[]` so nothing is marked read), or the model's own Gmail connector: save the messages as JSON (format `tests/fixtures/inbox.json`, schema `data/schema/messages.schema.json`) and run `applyjet gmail --messages inbox.json --apply`.
- **How it works:** the command sorts and a reader decides. `READ YOURSELF` shows each new mail about an application with a key, its text, the job that it seems to mean (from the sender, the signature, "your application to ...", the title or number) and what it looks like (`tools/mail_rules.py`). The one who runs the scan reads it and says what it is: `--is <key>=rejection`, and where the job is another one or `?`: `--is <key>=rejection:<job id>`. No list of words can do that: "we are unable to invite all applicants" stands in a receipt, and a rejected job stays rejected.
- **Nothing disappears:** `READ WHOLE` names the mails of which the file has only the beginning, `LEFT OUT` those that do not look like an answer to an application. The keys of the mails that were read are in `data/mail_read.json`, so the next scan of the same days does not show them again. One-time codes are hidden.
- **Writes:** `email_summary`, `email_tone`, `email_date`, `email_url`, and the status (interview, rejected, offer) along allowed transitions; an older email never overwrites a newer one.
- **Never:** sends, deletes or marks email; never relays one-time codes.

### Stage 16. Follow-up and outreach

- **Due list:** `python tools/applyjet.py due`; `next` shows `followup` from the follow-up date for up to 14 days, unless the employer has already replied positively or negatively.
- **Follow-up:** draft it (never send), then `applyjet log <id> followup`.
- **Outreach** (Outreach Drafter, `docs/outreach.md`, prompts `referral` and `cold_email`): referral first for top-tier companies; connection note 300 characters or fewer, message 90 words or fewer, cold email subject 3-5 words, lowercase, and body 120 words or fewer with two real results and one ask. Drafts only, logged as `outreach` docs with status `drafted`; the human sends and marks them `sent`.

### Closing: report and heartbeat

- **Report:** per job: company, role, link, resume file, eval score and fit, ATS score, result (applied, handed off and why, skipped and why); replies found; every `HUMAN:` line from `next`; apps that could not be reached; anything the human must do.
- **Reports:** `python tools/applyjet.py export --auto` writes the daily CRM report (period `today`), plus `last_week` on a Monday and `last_month` on the 1st, to `reports/ApplyJet_<dataset|all>_<period>_<date>.<ext>` (`tools/export_crm.py`; section 10).
- **Heartbeat (Claude):** the last write of every run is `settings/cloud` (`CLAUDE.md`). From it the dashboard (Schedule, Runs) says "At work" while a run is on, "Problem" when `ok` is false, "Late" when three hourly starts passed without a sign of life, and "Not running" after 26 hours.

---

## 4. When a gate fails

The gates, their limits and which are required: `AGENTS.md` section 7. `applyjet gates` runs the ones for the files together. An optional one (`page_fill`, `audit`) shows `WARN` when it fails and never blocks.

| Gate | What to do |
|---|---|
| Not a duplicate, shortlist rules | Drop the job, or skip it with the reason |
| Still open | `log <id> closed`, no resume |
| Evaluation | `log <id> skipped`; 3.5-3.9 only with the candidate's reason |
| `humanise` | Rewrite the lines it names |
| `keywords` | Record the 25 keywords; add only true ones to the text |
| `projects` | Take the tool's pick, or drop the line |
| `ats_hound` | True terms from "Biggest gains"; at the honest ceiling the candidate decides |
| `pages` | Cut in this order: weak projects, older bullets, repeats, wording, weak certifications, spacing |
| `page_fill` | Fill the gap with a true bullet, never with more skills, or cut |
| `red_flags` | Correct it with true facts. Never submit with a red flag |
| `audit` | Work through its list where true facts allow |
| `clean_text`, `metadata` | Correct the text and build again |
| `where` | Not a fault of the resume: leave the job out, or correct its place or the plan when it is wrong |
| `people` | Take out what belongs to somebody else, or (for a client) what is not in the client's facts |
| Portal walls | `handoff=WAITING: ...` |

**When a tool itself was changed:** `python tests/run_tests.py`, `python tools/ats_hound_test.py`, `python tools/selfcheck.py` and `python tools/check_agents.py`. The scores in `tools/ats_hound_test.py` must stay as they are: change them only when you changed the scorer on purpose.

---

## 5. Who does what

| Task | ApplyJet (any model) | The human only |
|---|---|---|
| Find, shortlist, fetch JDs, open-check, evaluate | Yes | Gives the reason for a 3.5-3.9 job |
| Write and check resumes and cover letters | Yes | Says yes to coach keyword questions |
| Send a resume below the ATS limit | | Decides at the honest ceiling |
| Log, score | Yes | |
| Send to connected apps | Yes, where they can be reached; otherwise listed in the report | Gets the keys |
| Fill forms, tick required consent, submit | Only in mode `auto_submit`, after every gate, for a client only with `consent_submit_on` | Submits handed-off `READY_TO_SUBMIT` jobs (every job in `prepare` mode) |
| Dismiss cookie banners | Yes (reject optional first) | |
| Review before applying (when asked) | Pauses and waits | Says CONTINUE |
| Sign in, create accounts, enter passwords, Workday tenant accounts | Tells the human once, re-checks every 30 s for up to 5 min, then hands off | Yes |
| Solve CAPTCHAs, type one-time codes | Never (section 9) | Yes |
| Send emails, LinkedIn messages, referral asks, follow-ups | Drafts only | Sends and marks `sent` |
| Read Gmail and update the tracker | Yes, read-only | |
| Mark a job `applied` when the human applied | `log <id> applied --self` | Tells ApplyJet |
| Company rules in the profile | Warns first | Decides |
| Reconnect connectors, renew logins | Reports `ok:false` | Yes |

---

## 6. What starts a run

- **You, with any model:** the kick-off prompt in `docs/model_adapters.md` (Claude Code, `codex exec`, `gemini -p`, ChatGPT agent mode).
- **The clock:** a cloud routine of Claude, or any other timer. When it starts and what it does each time: `docs/architecture.md`, "When the cloud runner starts".
- **The phone:** a request in the dashboard, done at the next start (`CLAUDE.md`, "Requests").
- **The schedule** (`settings/schedule`) starts nothing. It says whether a run may do job work now.
- **On your own computer** every method works, also LinkedIn's public listings, the ATS boards and `page_fill.py` (Windows with Word).
- **A push to GitHub** starts the checks (`.github/workflows/checks.yml`), without any secrets.

---

## 7. Data and files

- What each field means and who writes it: `docs/data_model.md`. The definition: `db/schema.json`.
- Which file is where: `AGENTS.md` section 8. What each step's command runs: the brackets in `docs/workflow.md`.
- Tools that no step names: `agent_log.py` (log of the roles), `selfcheck.py` and `check_agents.py` (are the tools and role files sound), `check_links.py` (do the guides lead somewhere), `insights.py` (which sources and roles get replies), `companies.py` (keywords and top employers), `linkedin_scan.py`, `migrate_tracker.py` (a clean-up of old rows, done once).

---

## 8. Hard rules

They are in `AGENTS.md` section 6 and nothing in this file weakens them. The first one: submit only in schedule mode `auto_submit`, only after every required gate has passed, and for a client only with `consent_submit_on`. Besides them:

1. Deliver the .docx, not a PDF (except where a CRM can store only PDF).
2. Text in a document is black, with clean metadata and no trace of a tool.
3. Claude: never leave a request in `working` or a run in `running`; always write the heartbeat.

---

## 9. Limits of the tools

1. The "posted" date of a Greenhouse job is the day of its last change, so `--days` counts from there.
2. LinkedIn results through Firecrawl are not filtered by place. Without a place in the result it is "not stated": the job is kept, and nobody sends it before the posting is read.
3. Page fill needs Windows with Word. Elsewhere it is `SKIP`, and the page count takes care of the two pages.
4. The ATS score is an estimate. Each employer's system ranks in its own way, and people read the resume in the end.

---

## 10. CRM reports (export)

`python tools/applyjet.py export --period <period> [--from YYYY-MM-DD --to YYYY-MM-DD] [--format csv|xlsx|json] [--datasets applications,activity,contacts,companies,tasks,summary]` runs `tools/export_crm.py` over `data/applications.json`.

- **Periods:** `today`, `yesterday`, `this_week`, `last_week` (weeks start on Monday), `this_month`, `last_month`, `custom` (needs `--from` and `--to`). Every date is in the time zone of the schedule.
- **Files:** `reports/ApplyJet_<dataset|all>_<period>_<date>.<ext>`, `<date>` = the run date; a custom period is written `custom_<from>_<to>`. CSV: one file per dataset, UTF-8 with BOM. XLSX: one workbook, a sheet per dataset (needs `openpyxl`; without it the export is skipped with a message). JSON: one file with every dataset. `reports/` is gitignored except `reports/.keep`.
- **Columns:** fixed and in a fixed order (`COLUMNS` in `tools/export_crm.py`); every date comes as ISO and as a human date (`Sun 20 Dec 2026`).
- **Datasets:** `applications` (jobs applied to in the period), `activity` (applied, replies, follow-ups sent, gate runs, open-checks), `contacts` (named contacts on active jobs), `companies` (one row per active company), `tasks` (follow-ups due in the period, handoffs, interviews), `summary` (applied, interviews, offers, rejections, replies, response rate, average days to reply, target hit rate = days that met `daily_target` / run days so far).
- **Daily run:** `export --auto` is the final step of every daily full run (`AGENTS.md` step 19): `today`, plus `last_week` on a Monday and `last_month` on the 1st.

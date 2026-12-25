# What the data means

`db/schema.json` is the one definition of every collection and field: its name, type, allowed words and limits. `python tools/db.py jsonschema applications` prints one collection. To change a field: `db/README.md`. Where the data stands and how it gets there and back: `docs/database.md`.

This page has only what the schema does not say.

- In a file and in the dashboard an empty text means "not set".
- An id is a lowercase slug of company and role, such as `acme-sdr`. It is the same in `data/applications.json` (`{id: fields}`), in the dashboard and in the database.
- `python tools/tracker.py validate` (also part of `doctor`) checks `data/applications.json`.

## Where a job is: three fields

| Field | What it says | Who changes it |
|---|---|---|
| `status` | The main stage: `shortlisted`, `tailored` (resume ready), `applied`, `interview`, `offer`, `rejected`, `dropped` (you said no), `closed` (the job was gone), `skipped` (not worth a resume). Numbers, reports and automation use only this one | you, the inbox, `log <id> <status>` |
| `board_stage` | A stage of your own (Customize, Stages and fields). It counts as one main stage: "Phone screen" as `interview`, for example. Gone as soon as the job goes to another main stage | you, `log <id> <own stage>`, which sets `status` too |
| `stage` | How far the tools are: `shortlisted`, `evaluated`, `tailored`, `gated`, `applied`, `followup`, `interview`, `done` | the tools work it out at every change. Never set it by hand |

A job that you delete can be found again as long as it is online. To keep it away, set it to `skipped` or `dropped` instead.

`custom` holds your own fields: `python tools/applyjet.py set <id> "custom.office=2 days"`. Which ones there are is in the settings (`pipeline.fields`).

### Moves of the status

`python tools/applyjet.py log <id> <status>` allows only these. `--force` goes past it and needs a `--note` that says why. After `log <id> gated --force` the job goes to a person: ApplyJet never sends an application whose gates were forced.

| From | To |
|---|---|
| (new) | shortlisted, tailored, skipped, closed |
| shortlisted | tailored, applied, skipped, closed, dropped |
| tailored | applied, skipped, closed, dropped |
| applied | interview, rejected, offer, dropped, closed |
| interview | interview (the next round), offer, rejected, dropped |
| offer | dropped |
| rejected, dropped, closed, skipped | nothing, this is the end |

- `applied` is refused until `gates_passed` is true, and in the schedule mode `prepare`, in applyjet.py and in tracker.py. With `--self` it says that the person applied on their own, and both do not matter.
- `applied` sets `date` (today, or `--date`), `applied_at` and `follow_up` (the days of `pipeline.follow_days` later, usually 7).
- `closed` also sets `open_check`.
- An email (`gmail --apply`, `tracker.py email --status`) follows the same table and never moves a job back.
- `log` also takes facts that leave the status as it is: `open`, `unknown`, `evaluated` (with `--score`), `gated`, `followup`.

### The next step

`python tools/applyjet.py next` goes through this list from the top and prints the first step that fits. What to do: `AGENTS.md` section 4.

| When | Stage | Step |
|---|---|---|
| rejected, dropped, closed, skipped or offer | done | none |
| interview | interview | none: the person goes there, the Interview Coach helps |
| applied, and the employer has answered | applied | none |
| applied, `follow_up` is reached, no follow-up yet, not more than 14 days late | followup | `followup` |
| applied | applied | none: wait for a reply |
| `sending` is set | gated | none: the job is in the list `HUMAN:` |
| `handoff` is set | as before | none: the job is in the list `HUMAN:` |
| `open_check` is `closed` | shortlisted | `close` |
| `open_check` is `unknown` since today | shortlisted | `open-check-manual` |
| no open-check, or older than 3 days | shortlisted | `open-check` |
| no saved job ad | shortlisted | `jd` |
| no score | shortlisted | `evaluate` |
| score below 3.5, or below 4.0 without `eval_reason` | evaluated | `skip` |
| no `keywords` | evaluated | `keywords` |
| no `resume_md`, or it is not a `*_v8.md` file | evaluated | `write` |
| no Word file, or it is older than its text | evaluated | `build` |
| gates not run, or the link, the resume or the letter is not the approved one | tailored | `gates` |
| a required gate failed | tailored | `fix-resume`; when only `where` failed: `gates`, after the place or the plan was corrected |
| `letter_needed` and no letter | gated | `letter` |
| all done | gated | `apply`; in the mode `prepare`, or when the gates were passed with `--force`, it is `ready_to_submit` |

With many jobs, `close` and `skip` come first, then the job nearest to a submit, follow-ups last. When two are equal: the higher `priority`, then the higher `fit`.

## Who writes the other fields

| Fields | Written by | Good to know |
|---|---|---|
| `open_check`, `open_checked`, `open_reason`; `letter` | `open-check --id`, `log <id> open`; `letter --id` | |
| `jd_file` | `jd --id` | `jobs/jd_<Company>_<Role>.txt`, with `_2` or `_3` behind it when another job has that file. An empty `location` is filled from the text, and `way`, `remote_in` and `marks` are noted again |
| `eval_score`, `eval_verdict`, `fit` | `log <id> evaluated --score 4.2` | `fit` is the score x 20 |
| `eval_file`, `eval_reason`, `keywords`, `letter_needed` | `set <id> field=value` | `eval_reason` is the candidate's reason for a job of 3.5 to 3.9. `keywords` are the 25 words of the job ad, with commas |
| `resume_md`, `resume_code`, `resume` | `build --id`, `gates --id` | the text, the short company code, the Word file. A new build clears `gates_passed` |
| `gates`, `gates_passed`, `gated_at`, `ats_score`, `approved` | `gates --id` | never by hand; one line also goes to `data/scores.csv`. `approved` is the form address and the fingerprints of resume and letter; another link, resume or letter clears it. `forced` in it means a person let the job through with `--force`; then a person sends it |
| `sending` | `apply --submit` | written directly before the click (time, worker). A confirmation clears it. While it is there, the job is UNSURE and a person must look: `log <id> applied` when it arrived, `set <id> sending= handoff=` when it did not |
| `applied_via`, `confirmation` | `apply --submit` | the portal, and the picture of the page that says "received" |
| `handoff` | `set <id> "handoff=..."` | `READY_TO_SUBMIT: <why>` or `WAITING: <what the person must do>`. `applied` clears it; `set <id> handoff=` gives the job back to the AI |
| `way`, `remote_in`, `marks` | the search, and again when the job ad is read | what `tools/world.py` says: `onsite`, `hybrid`, `remote` or empty (not said); where remote work is open, such as `EMEA`; short texts such as `needs a sponsor in Germany`. For showing, filtering and counting only: every check reads `location` and the job ad again |
| `country` | the database, never typed | worked out from `location`: `DE`, an area such as `EMEA` when only that is said, or empty. `python tools/db.py list applications --where country=DE` filters by it |
| `followed_up` | `log <id> followup` | one follow-up for each application |
| `email_summary`, `email_tone`, `email_date`, `email_url` | `gmail --apply --is ...`, `tracker.py email` | the newest email of the employer. `positive`: offer, interview, test. `negative`: rejection. `neutral`: receipt, a question. An older email never replaces a newer one |
| `notes` | everybody | tools add ` \| <date>: <note>` at the end |
| contact, interview, offer, `activity`, `resume_id`, `contact_id` | the dashboard | |

### What `gates --id` saves

`gates` has one word for each gate: `PASS`, `FAIL`, `WARN` or `SKIP`. The gates with their limits: `AGENTS.md` section 7. Their names here: `humanise`, `keywords`, `projects`, `ats_hound`, `pages`, `page_fill`, `red_flags`, `audit`, `clean_text`, `metadata`, `where` (the job itself: place, way of working, right to work, language and pay), and `people` as soon as there are clients. `gates_passed` is true only when every required one is `PASS`.

- `pages`: without LibreOffice it is `SKIP` and the run fails, unless Word on Windows can count the pages (`page_fill`).

## The profile that fills in forms

`tools/apply_form.py` reads `candidate.json` in `profile/` (or in the folder of `APPLYJET_PROFILE`; for a client `clients/<id>/profile/`):

- `name`, and `contact`: a list of `{field, value}` with `city`, `phone`, `email`, `linkedin`, `website`. `personal.address`, `personal.github`, `locations.country_code`.
- `rights`: where the person may work, one line for each country, see "Right to work" below. `relocate` true: the resume for a job in another country may say "Open to relocation".
- `salary_answers`: the answer for each kind of role, such as `{"Office Manager": "EUR 42k"}`. The key whose words all stand in the job title counts, of several the one with the most words. `Planner/Buyer` are two titles, so write each side in full (`Junior Developer/Senior Developer`). SDR, BDR and Sales Development Representative are the same, and so are AE, ISR and Account Executive. No key fits: the first one. With only `SDR/BDR` and `AE/ISR`, SDR and graduate jobs get the first amount and all other jobs the second.
- `form_answers`: `{"question in plain words": "answer"}`. Answers from the dashboard (`workflow/answers`) come first. The filler finds an answer by how its question begins: Authorised to work, Sponsorship, Permanent, Driving, Criminal, Non-compete, 18 or over, Worked for, AI screening, Start date, Notice, Nationality, Pronouns, Prefix. An answer that is an instruction ("Leave blank", "Always fill") is never typed into a form.
- `answers`, if you need more: a list of `{match: "<words or pattern in the question>", answer: "<text>"}`.

Example of a made-up person: `tests/fixtures/candidate.example.json`.

## The other collections

What a run does with `requests`, `resumes`, `outreach`, `workflow`, `cloud_runs`, `agent_runs` and `agent_events`: `CLAUDE.md`, "The dashboard". `answers` is one document there, `workflow/answers`. `inspirations` are resumes of other people, read for their style only, never for facts.

A client has their own copy of each collection below `clients/<id>/`. The ones that the schema marks as `shared` are at the top for everybody, with the field `client`.

| Document in `settings` | What it is for |
|---|---|
| `schedule` | when to work and how much, see below |
| `cloud_control`, `cloud` | the switches of the cloud runner, and what it said last (`running_since`: a run is at work; `last_mail`: when the mail was read last): `docs/architecture.md`, "When the cloud runner starts" |
| `prefs`, `crm` | the weekly goal when the schedule has none; saved filters of the board |
| `connect_state` | what `tools/connect.py` has sent already, so that nothing is sent twice |
| `profile` | not used any more; the facts are in `config/profile` |

`config` has what the person changed in Customize, one document for each part: `docs/architecture.md`, "Where each setting lives". Allowed values: `config/schema.json`.

### settings/schedule

`python tools/applyjet.py schedule` prints what counts now, the reason, and how many applications are left. The dashboard's copy (`data/settings/schedule.json`) wins over `schedule` in `profile/candidate.json`. Example: `data/settings/schedule.example.json`.

| Field | Meaning |
|---|---|
| `enabled` | false: no run does job work |
| `days`, `slots`, `timezone` | the days, and the hours in that time zone in which a run may work. The end of a slot is not included, `24:00` is midnight, a slot may go past midnight. No slot: any time |
| `daily_target`, `weekly_target`, `max_per_run` | the run stops when so many applications have gone out today, this week (Monday to Sunday), or since `schedule --start-run`. Sent means applied, interview, offer or rejected; dropped does not count. 0 or empty: no limit |
| `mode` | `prepare` (the default): never submit. `auto_submit`: submit after every gate has passed; for a client only with `consent_submit_on` |
| `job_families` | such as `SDR / BDR` or `Account Executive`. Empty: any |
| `locations`, `remote_ok` | such as `Dublin`, `Remote (Ireland)`, `Hybrid` (in one of the listed places). A job without a place is kept. `remote_ok` false leaves out jobs that are only remote |
| `places` | where to look, up to 12 names of `config/places.json`: `Berlin, Germany`, `Texas, US`, `Europe`, `Anywhere`. Empty: the whole home country, which is the one of the `city` in the contact line |
| `way` | `any`; `onsite`: on-site or hybrid; `remote`: only remote jobs |
| `remote_from` | the countries where the person can be while working remotely. Empty: the home country |
| `visa` | `all`; `may_work`: only where the person may work already; `sponsor`: a job that needs a sponsor must offer one |
| `languages` | the languages the person works in. Empty: `languages.fluent` of `candidate.json`, without that English |
| `min_pay` | `{"amount": 32000, "currency": "EUR", "period": "year"}` (`year`, `month`, `week`, `day`, `hour`). Empty: `min_salary` of `candidate.json`. Amount 0: no lowest pay |
| `old_was` | written by programs only: `locations` and `remote_ok` as they were saved together with `places` and `way` |
| `min_fit` | jobs with a lower `fit` are left out; jobs without a score are kept |
| `pause_until` | no runs until then, only what you ask for. A date means to the end of that day |

`locations` and `remote_ok` are the old form of `places` and `way`. They stay in the document for older pages and tools and hold only places in the home country: whoever saves `places` or `way` also saves `old_fields(...)` and `old_was`. `settle(doc, home)` in `tools/world.py` reads both: when the old fields are no longer as in `old_was`, an older page has changed them, and the change counts.

On the command line a name of a place has a comma in it, so places are split at `;`: `python tools/clients.py set nora schedule.places="Berlin, Germany; Austria" schedule.min_pay="32000 EUR year"`.

### Right to work

`rights` is in `config/profile` when it was changed in the dashboard, else in `candidate.json`:

```json
{"cc": "DE", "may": false, "sponsor": true, "citizen": false, "note": ""}
```

- `cc`: a country code, `EU`, `EEA`, or `*` for every country without a line. The own line of a country counts first, then `EU` or `EEA`, then `*`.
- `may`: may work there today. `sponsor`: needs a sponsor there, now or later. `citizen`: is a citizen there.
- `note`: up to 200 letters, for the person only. It never goes into a resume, a letter, a log or a text for an AI.
- No line for a country means not noted: a question about it on a form is left to the person and never answered with Yes.
- While the list is empty, the two standard answers "Authorised to work in ..." and "Requires sponsorship ..." count as one line for the home country.

`python tools/world.py me` prints what counts now, `python tools/world.py check --id <id>` says if a job fits, and why not.

## Other files

| Path | What | In git |
|---|---|---|
| `data/last_sync.json` | what the dashboard had at the last exchange, as codes, for a run that starts without the database ([database.md](database.md), part "The dashboard"). Only the tools write it | no |
| `data/mail_read.json` | which mails were read and answered with `gmail --is`: a key for each (no name, no text) and its day, for 90 days. Only the tool writes it | yes, a client's never |
| `jobs/candidates.json` | what `find` found, and what you give to `find --import` (`data/schema/candidates.schema.json`) | no |
| `inbox.json` | messages for `gmail --messages` (`data/schema/messages.schema.json`, example `tests/fixtures/inbox.json`) | no |
| `data/confirmations/` | pictures of the form filler: `_form` filled in, `_blocked` a wall, `_unconfirmed` no clear answer | no |
| `data/settings/` | the copies from the dashboard, and when the run started | no, only the example |


# Many clients

ApplyJet can apply for jobs for many people at the same time. Each of them is a client with an own folder (`clients/<id>/`), own facts, own CV and own schedule. The owner is the client `me`, with the files in the repo itself, and everything works for the owner as before.

Every tool works for the owner, or with `--client nora-byrne` for that client. A client never gets anything of the owner or of another client.

## 1. What they agree to

Ask for a clear yes, in writing, before you save more than their name and email. Note the day.

| They agree that | Noted as | Without it |
|---|---|---|
| we keep their details, CV and applications to find jobs and apply in their name, until the service ends | `consent_on` | no work starts |
| applications are sent without asking each time | `consent_submit_on` | everything is made ready and a person presses Submit |

Tell them who else sees their data: the employers, the AI model that writes the papers, and the services you use with it (for example the dashboard at claude.ai). Tell them that they can see, correct or delete all of it and stop at any time.

## 2. Add a client

```bash
python tools/clients.py add nora-byrne --name "Nora Byrne" --email nora@example.com --phone "+353 20 915 0163" --city "Cork, Ireland" \
       --from-cv nora.docx --plan "3 months" --start 2027-01-04 --end 2027-04-03 --permission "Irish citizen" --consent-on 2026-12-23
python tools/clients.py set nora-byrne schedule.daily_target=3 schedule.days=mon,tue,wed,thu,fri schedule.slots=09:00-18:00
python tools/clients.py set nora-byrne schedule.places="Berlin, Germany; Austria" schedule.way=any            # without places: all of her own country
```

Then fill in `candidate.json` and `facts.md` in `clients/nora-byrne/profile/` with her: about ten fields and one block for each job. Delete the lines you do not need. `projects_certs.md` is optional. `clients/demo-nora/profile/` is a full example. The text of her CV is already at the end of `facts.md`, marked "to be confirmed": move over what is true.

```bash
python tools/clients.py check nora-byrne      # what is still missing
python tools/clients.py resume nora-byrne     # starts the work; refused until nothing is missing
```

A client added in the dashboard gets the folder with `python tools/batch.py run --step sync` (or `python tools/clients.py check <id>`). What was typed there is taken over, and what is still missing is shown at the client. When `facts.md` was changed by hand too, it stays, and `check` shows what to take over from the dashboard. When two clients have the same email or phone, `check` asks for contact details of their own.

Many at once: `python tools/clients.py import data/private/people.csv`, one line for each person. Its columns: `id,name,email,phone,city,start,end,plan,permission,consent_on,schedule.daily_target,schedule.places,schedule.way`. Put each CV in `clients/<id>/profile/` afterwards, as `base_cv.docx` (or `.pdf`, `.txt`).

### Where she wants to work, and where she may

| Set with `clients.py set nora-byrne ...`, or in the dashboard | Values |
|---|---|
| `schedule.places="Berlin, Germany; Austria"` | towns, states, countries, `Europe`, `Anywhere`, with `;` between them. Empty: her own country, which comes from her city |
| `schedule.way=remote` | `any`, `onsite` (on-site or hybrid) or `remote` (only remote jobs) |
| `schedule.remote_from="Ireland; Spain"` | the countries she would work from on a remote job |
| `schedule.visa=may_work` | `all`; `may_work`: only where she may work already; `sponsor`: a job that needs a sponsor must offer one |
| `schedule.languages=English,German` | the languages she can work in |
| `schedule.min_pay="32000 EUR year"` | the lowest pay. It is compared only with pay in the same currency |

Where she may work is a list in the dashboard (**Customize**, **Your profile**, **Right to work**) or in her `candidate.json`:

```json
"rights": [{"cc": "IE", "may": true, "sponsor": false, "citizen": false, "note": ""}, {"cc": "*", "may": false, "sponsor": true, "citizen": false, "note": ""}]
```

`cc` is the code of a country, `EU`, `EEA`, or `*` for every other country. `permission` in her record is a text for you; no rule reads it. Ask her, never guess:

- A question on a form about the right to work, a sponsor, citizenship or moving gets the answer for the country of the job, or none. Nothing of the owner or of another country is used.
- A job is never sent by a program when it is somewhere else than her places, against `schedule.way`, in a country that is not in the list, or when its place is not clear. A person gets it, with the reason.
- `python tools/world.py check --client nora-byrne --id <job> --send` says why for one job.

## 3. Work for all of them

With an AI: ask it to "run the job hunt for all clients". The coordinator starts one `client-worker` for each client who is due, at the same time (`.claude/agents/client-worker.md`). By hand, or to see what it does:

| Command | What it does |
|---|---|
| `python tools/batch.py plan` | who is due now and for what, and why the others are not |
| `python tools/batch.py claim --worker w1` | gives this worker the next client and nobody else. `renew` after each job, and stop when it says STOP; `done`, `fail` or `release` at the end |
| `python tools/batch.py run --step open-check` | one tool for all clients at once, each in its own process: `open-check`, `build`, `score`, `next` or `sync` |
| `python tools/batch.py status`, `report` | who works for whom; one line per client |
| `python tools/clients.py list`, `show nora-byrne` | how everybody is doing, and what waits for you |

- First comes the client with the smallest share of today's target, then the one who has waited longest.
- One worker has one client, and one person is one client (email and phone say so). A worker that crashes loses the client after 30 minutes, and the next one goes on.
- `tools/guard.py` stops a paper with details of anybody else, or with employers, degrees and dates that are not in the client's facts.

| Limit | Usual | Why |
|---|---|---|
| `parallel` | 4 clients at the same time, at most 8 | the computer, and the websites we read |
| `daily_cap` | 12 applications a day for one client | quality, whatever the schedule says |
| `same_job` | 2 of our clients at the same job | near-identical applications for one job hurt all of them |

`parallel` is set on the dashboard's page Clients; the usual values of all three are in `config/applyjet.json`, part `clients`.

## 4. What a client sees

Only their own data. Make a report and give it to them: `python tools/applyjet.py export --period this_week --client nora-byrne`. Never share the dashboard with a client: it shows everybody.

## 5. The end of the service

After the last day nothing new is found or sent. Answers of employers are still noted for 60 days.

```bash
python tools/clients.py end nora-byrne            # before the last day, or when there is none
python tools/clients.py export nora-byrne         # everything about her in one zip, for her
python tools/clients.py delete nora-byrne --yes   # everything here is gone; prints where else there is more
```

The zip is in `clients/_exports/`. Give it to her before you delete: `delete` removes it too. `python tools/db.py push` then takes her out of the dashboard.

## 6. Their data

- **Only what is needed.** No passwords, ID or bank numbers, passport copies, photos or health details. Date of birth, nationality and work permission are never on a resume.
- **Their yes.** When they take it back: `python tools/clients.py set <id> consent_on=` the same day. It pauses the client and nothing is sent any more. Then `delete`.
- **See and correct.** When they ask, `export` gives them everything, within a month. Mistakes are put right with `set` and in `facts.md`.
- **Delete.** When they ask, or when the answers of employers are over. `delete` also lists the copies it cannot reach: the dashboard, connected apps, backups, mails.
- **Never in GitHub.** No real names in commits, issues or tests either.

This is not legal advice. Have the consent text and the privacy notice checked once by somebody who knows data protection law.


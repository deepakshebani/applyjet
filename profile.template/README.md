# Candidate profile template

ApplyJet keeps everything about the candidate in one folder, so the same repo can run a job hunt for anyone. The prompt (`prompts/resume_prompt.md`), the builders (`tools/md2docx_v7.py`, `tools/md2docx.py`, `tools/letter2docx.py`, `tools/docmeta.py`), `tools/pick_projects.py` and `tools/resume_audit.py` all read it through `tools/profile.py`.

For one of many clients you never copy this folder: `python tools/clients.py add nora-byrne --name "Nora Byrne" ...` does it (`docs/clients.md`).

## Fill it in

About ten fields and one block for each job are enough. Replace every `<Placeholder>` with facts the person has confirmed, and delete the lines you do not need.

- `candidate.json`: name, contact line (with the town where the person lives), which jobs, where they may work (`rights`, by country), and the answers that nearly every form asks for.
- `facts.md`: the jobs with official titles and dates, education, tools, and results with numbers. Contact details and work permission are not repeated here.
- `projects_certs.md`: certifications and projects. "None." is a good answer.

More is optional: salary, languages, rules for employers, form answers, a library of project lines. `clients/demo-nora/profile/` is a complete example with all of it.

## Choose where to work

Any town, country or area of the world, on-site, hybrid or remote only. In the dashboard: **Schedule**. Or by command:

```bash
python tools/clients.py set me schedule.places="Berlin, Germany; Austria" schedule.way=any      # a semicolon between two places
python tools/clients.py set me schedule.places=Anywhere schedule.way=remote schedule.remote_from="Portugal"   # only remote jobs, done from Portugal
python tools/world.py me                                                                        # what counts now
```

Your clock: `python tools/clients.py set me schedule.timezone=Asia/Manila` (or the page Schedule). The run hours and all dates follow it; `python tools/applyjet.py doctor` says when it is not the clock of your computer.

With nothing chosen the search covers the whole country of the town on the contact line. Where the person may work is `rights` in `candidate.json`: one line for each country, for example `{"cc": "DE", "may": true, "sponsor": false, "citizen": false, "note": ""}`. A country without a line is never answered with yes, and jobs there wait for the person. For a client write the id of the client in place of `me`. All settings: `AGENTS.md`, "Work anywhere".

## Use this repo for yourself

1. Copy this folder over `profile/`, or copy it to another folder and name that one: `export APPLYJET_PROFILE=profile_<name>`.
2. `python tools/profile.py --check` must print `PROFILE CHECK: OK`, and `python tools/profile.py` shows the name, contact line and file prefix the builders will use.
3. With projects: `python tools/pick_projects.py jobs/jd_<Company>.txt` must list your own.

## What stays the same for every candidate

The rules, gates and formats in `prompts/resume_prompt.md` (designations, Key Skills shape, ATS Hound 85 gate, two pages, no headline, file names) and the hard limits in `AGENTS.md` and `CLAUDE.md`. Examples in the prompt come from the made-up person in `profile.example/`.

## Privacy

A filled profile holds personal details. Git ignores `profile/` and every `profile_<name>/`. Never put passwords, tokens or keys in these files.

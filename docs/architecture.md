# How ApplyJet is built

The parts, how the data moves between them, and where each setting lives. To change something, read [customize.md](customize.md). To connect something, [connections.md](connections.md).

```
  YOU (phone or computer)
   |  look, press, change                                   ^  jobs, papers, scores, answers
   v                                                        |
  1 THE DASHBOARD     web/        one page at claude.ai with its own database
   |                                                        ^
   |  settings, requests, clients                           |  results of the run
   v                                                        |
  2 A RUN             AGENTS.md   an AI model that follows the guides: on a schedule, in a chat or in a terminal
   |                                                        ^
   |  commands, texts it wrote                              |  PASS or FAIL, the next step
   v                                                        |
  3 THE TOOLS         tools/      search, build, check, keep the lists     <-->  job sites and employers' forms
   |                                                        ^              <-->  CRMs, other AIs
   v                                                        |
  4 FILES AND DATABASE            profile/  resumes/  data/applyjet.db     <-->  your other programs (API, SQL, JSON)
```

## The parts

| Part | What it does | Where |
|---|---|---|
| Dashboard | What you see and press. With the connectors of your claude.ai account it can also search jobs and write papers by itself. It cannot fill in an employer's form | `web/` ([README](../web/README.md)) |
| AI model | Judges jobs, writes resumes and letters, fills in forms. Claude, ChatGPT, Gemini or another | [AGENTS.md](../AGENTS.md), [model_adapters.md](model_adapters.md) |
| Instructions | What the AI is told: 9 prompts, 15 agents (roles), 3 skills | `prompts/`, `.claude/agents/`, `.claude/skills/` |
| Tools | Small programs that do what must be exact. One command leads to all of them: `python tools/applyjet.py next` | `tools/` |
| Facts | What is true about the person. Nothing else may stand on a resume | `profile/` |
| Data | Applications, papers, people, history. One definition for all places: `db/schema.json` | `data/`, [database.md](database.md) |

## Where each setting lives

The repo has the standard. The dashboard saves only what you change, so an improved standard still reaches you for everything else. "Reset" puts the standard back.

| What | You change it in | Saved in the dashboard as | The standard is in | The tools read it with |
|---|---|---|---|---|
| Look, menu, stages, own fields, resume format, limits, job sites, apps, AI | Customize | `config/<part>` | `config/applyjet.json` | `tools/config.py` |
| The text of a prompt, agent or skill, and which agents are off | Customize | `config/prompt.<id>`, `agent.<id>`, `skill.<id>` | `prompts/`, `.claude/` | `tools/config.py prompt <id>` and so on |
| Name, contact, facts, rules | Customize, Your profile | `config/profile` | `profile/` | `tools/config.py facts` |
| Days, hours, goals, and who presses Submit | Schedule | `settings/schedule` | `schedule` in `profile/candidate.json` | `tools/applyjet.py schedule` |
| When the cloud runner works | Schedule | `settings/cloud_control` | none | `tools/applyjet.py schedule --from-json <the list settings>` |
| A client: status, dates, what they agreed to | Clients | `clients/<id>` | none | `tools/clients.py` |
| Limits for many clients | Clients (only how many at the same time) | `settings/cloud_control` | `clients` in `config/applyjet.json` | `tools/batch.py` |
| Keys and passwords | nowhere | never | never | environment variables or `.env` ([connections.md](connections.md)) |

## How a change in the dashboard reaches a run

1. You change something. The page saves the difference in its database, collection `config`.
2. Every run begins by saving that collection to a file and calling `python tools/config.py pull <file>`. It is now in `data/settings/config.json`.
3. `python tools/config.py brief` prints what counts today: what you changed, limits, sections, stages, job sites, agents that are off, mode.
4. Every tool reads the same settings by itself. The AI takes prompts, agents and skills with `python tools/config.py prompt|agent|skill <id>` and never from the files.

A change made while a run is working counts from the next run on. A change made with `config.py set` is lost at the next `pull`, unless you make it in the dashboard too.

## How the results come back

A run writes to `data/applications.json` and the files. Claude copies the changes to the dashboard: single documents with its database tool, or everything together with `python tools/db.py pull`, `python tools/batch.py run --step sync`, `python tools/db.py push`, the writes and `python tools/db.py push --done` ([database.md](database.md), part "The dashboard"). `data/last_sync.json` notes what the dashboard has after that, for a run that starts without the database. Another AI, or a run that may not write there, leaves the list for the next one (`python tools/dash_queue.py list`).

## When the cloud runner starts

This is the one place for this rule; `tools/run_schedule.py` (`cloud_plan`) carries it out. The runner starts at each full hour from 8:00 to 22:00 (the clock of the cloud task) and looks at `settings/cloud_control`, and at `settings/cloud`, where the last run wrote:

0. **Another run is still at work**: nothing. A run writes `running_since` when it begins and takes it away at its end. After 3 hours it counts as stopped: the next start goes on with the rules below, and the page shows a problem.
1. **Run now** was pressed: it does that, also when paused, and clears the wish.
2. **The daily run**: the first start at or after the first time slot of your plan, once a day (UTC), not while paused (by the button, or until a day). The dashboard saves this hour as `daily_hour_utc`. The tool works it out again each time, because the clocks change, and also when no hour was saved yet: outside the time slots a run does no job work. Only without a time slot the saved hour counts, and there missing means 7. **`-1` or not an hour means: no daily run.**
3. **Otherwise it only reads your requests**: every hour (`check_every` 1), every second hour (2) or together with the daily run (0; without a daily run at the first start of the day).

`settings/schedule` still decides whether job work is allowed at that moment. On a day off a run reads the mail and writes the reports, and applies for nothing. What you asked for yourself (**Run now**, a request) is done all the same, at most the jobs of one run.

`python tools/applyjet.py schedule --from-json <the list settings>` prints the answer in the line `THIS START`, and under it the writes for the dashboard, ready-made: the time from the clock, the date of the daily run, `run_now` back to null. A run that runs the command a second time names itself, `--run <time>` as the first answer said, and reads `go on`. When it forgets that, the tool still knows it for 45 minutes in a folder that was cloned in the last 3 hours, as every start in the cloud gets one. In an older folder, or later, it says `nothing` and names the command with `--run`: on a computer that stays the next start works in the same folder, and it must not take itself for the run that is still at work. `schedule --start-run`, and `schedule` without a list, are for a run that is at work already and print no `THIS START`. When the list has `settings/schedule` and no `settings/cloud_control`, switches from an earlier list on this computer do not count any more. Each write names the version that was read. So when two starts come together, or the person changes a switch at that moment, the dashboard refuses the second write instead of losing one. A run that was stopped is not repeated by itself on the same day. **Run now** repeats it.

## How a client's run is different

The rules, prompts, gates and tools are the same for everybody. This differs ([clients.md](clients.md)):

| | You (the client `me`) | A client, such as `nora-byrne` |
|---|---|---|
| Files | the main folder | `clients/nora-byrne/`, the same folders inside |
| Commands | as they are written | the same with `--client nora-byrne` |
| In the dashboard | `applications/...` | `clients/nora-byrne/applications/...` |
| Profile, facts, answers, schedule | yours | only her own. When something is missing, the tool says so and takes nothing of yours |
| Resume format, prompts, job sites | yours | the same as yours, unless she has her own |
| Who works | the coordinator and its specialists | one `client-worker` for her alone; several clients at the same time |
| Submit | mode `auto_submit`, approval in `profile/candidate.json`, all gates | mode `auto_submit`, her `consent_submit_on`, all gates, no other person's details in the papers |

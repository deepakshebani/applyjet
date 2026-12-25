# ApplyJet multi-agent design

The work is split into **15 agents** (roles): 1 coordinator, 12 specialists, the Brain (self-repair) and the Client Worker, who does the whole job for one client. Each owns one part of `docs/workflow.md`, reads only the files it needs, and hands a small, well-defined output to the next. The agent files are in `.claude/agents/`. They are plain role instructions that any AI model can follow (Claude, GPT, Codex, Gemini or another); only their `tools:` line is Claude-specific. An agent can be changed, added or switched off in the dashboard: read it with `python tools/config.py agent <id>`, and skip one that `python tools/config.py brief` lists as OFF. Other frameworks (OpenAI Agents SDK, LangGraph, CrewAI) can use the same roles, inputs and outputs. The candidate is defined in `profile/`, a client in `clients/<id>/profile/`.

```mermaid
flowchart LR
  C((Coordinator)) --> S[Scout]
  S -->|jobs/candidates.json| J[Screener]
  J -->|jd + eval, VERDICT build| W[Resume Writer]
  W -->|resumes_md/<Company>_v8.md + .docx| Q[Resume QA]
  Q -->|fails| W
  Q -->|passes| A[ATS Hound]
  A -->|below 85, true gaps| W
  A -->|85+| L[Cover Letter Writer]
  L --> P[Apply Assistant]
  A -->|no letter asked| P
  P -->|DONE / WAITING / SKIPPED| T[Tracker]
  T --> O[Outreach Drafter]
  I[Inbox Monitor] -->|reply labels| T
  I -->|interview| IC[Interview Coach]
  C --> I
```

Order: Scout > Screener > Resume Writer > Resume QA > ATS Hound > Cover Letter Writer (only when the form asks) > Review (only when the candidate asked to see it first) > Apply Assistant > Tracker > Outreach Drafter. Inbox Monitor and Interview Coach run after applying, Salary Scout on demand, Brain repairs failures.

| # | Agent | Owns (workflow steps) | Reads | Commands | Output |
|---|---|---|---|---|---|
| 0 | **Coordinator** | The run: settings, requests, hand-offs, optional review, one Client Worker per client who is due, exchange with the dashboard, report | AGENTS.md, workflow.md, data_model.md, `profile/candidate.json` | `config.py pull`, `brief`; `applyjet.py doctor`, `schedule`, `next`; `batch.py plan`, `report`; `db.py pull`, `push` | Task list, run report, `settings/cloud` heartbeat |
| 1 | **Scout** | 1 Search | sources.md, `profile/candidate.json`, companies.py, `world.py me` | `applyjet.py find` | `jobs/candidates.json` |
| 2 | **Screener** | 2-5 Shortlist, open-check, JD, evaluate | `profile/`, prompt `jd_analysis`, skill `job-eval` | `applyjet.py open-check`, `jd`, `tracker.py dup` | `jobs/jd_<Company>_<Role>.txt` and `.json`, `jobs/eval_<Company>_<Role>.md`, score 1-5, fit = score x 20 |
| 3 | **Resume Writer** | 6-8 Write, humanise, build | prompt `resume`, skill `cv-forge`, resume_rules.md, `profile/` | `applyjet.py projects`, `build` | `resumes_md/<Company>_v8.md`, `resumes/<prefix>-<Code>.docx` |
| 4 | **Resume QA** | 7-9 Humanise check and resume gates | resume_rules.md, prompts `resume` and `humanise`, `profile/` | `applyjet.py gates`, `build` | PASS, or a fix list for the Writer |
| 5 | **ATS Hound** | 9 ATS gate (85, aim 90) on the final .docx | ats-hound skill, ats_hound.md, `profile/facts.md` | `applyjet.py gates`, `tools/ats_hound.py` | Score, ranked true gaps, honest ceiling; `data/scores.csv` |
| 6 | **Cover Letter Writer** | 10 Cover letter, 220-300 words | prompt `cover_letter`, `profile/` | `applyjet.py letter` | `resumes/<prefix>-Letter-<Code>.docx` |
| 7 | **Apply Assistant** | 13 Apply; submit only in mode `auto_submit` and after every gate | portal_playbook.md, `profile/candidate.json` | `applyjet.py next`, `open-check`, `gates`, `log`; a browser tool | `DONE`, `WAITING` or `SKIPPED`; `data/confirmations/` |
| 8 | **Tracker** | 11-12 and 14 Log, track, connected apps | data_model.md | `applyjet.py log`, `connect.py` | Tracker rows, scores.csv |
| 9 | **Inbox Monitor** | 15 Gmail replies | data_model.md, gmail_scan.py, mail_rules.py | Gmail connector or `gmail_scan.py`, `--is` for what each mail says, `applyjet.py log` | Status and email fields; interview alerts |
| 10 | **Outreach Drafter** | 16 Referrals, cold emails, follow-ups, thank-yous (drafts only) | outreach.md, prompts `referral`, `cold_email`, `follow_up`, `profile/` | `applyjet.py next`, `firecrawl.py search`, Gmail create_draft | Drafts and `outreach` rows |
| 11 | **Interview Coach** | Interview prep | `profile/facts.md`, JD, resume | `applyjet.py log` | `prep/<Company>_<Role>_Interview.md` |
| 12 | **Salary Scout** | Pay ranges on demand | `profile/candidate.json` | web search, `applyjet.py jd` | Range table and the number to ask |
| 13 | **Brain** | Self-repair: snapshot, fix, self-check, rollback | agent_log.py events | `applyjet.py doctor`, `tools/selfcheck.py` | Fix summary, agent_log event `--status fixed` |
| 14 | **Client Worker** | The whole pipeline for one client, with that client's files only; several run at the same time | AGENTS.md, `clients/<id>/profile/` | `batch.py claim`, `renew`, `done`; every other command with `--client <id>`; `guard.py check` | That client's jobs ready or sent, one report |

The gates and their limits: `AGENTS.md` section 7. Humanise, keywords, clean text and the audit red flags must pass before ATS Hound runs. Page fill and the CV Forge audit score are optional: report a WARN and fix it where true facts allow, but it never blocks.

ATS Hound gives two scores: job match and completeness (contact, sections, dates, 5+ numbers, length, bullet length, no first person, nothing about a visa or permit).

## Run any agent on its own

Each agent file is self-contained: it says what to read, which commands to run, what to output and how to report. An agent starts with an empty context and reads only its own files, so it stays fast however long the main chat gets. Examples:
- "Use the scout agent to find jobs posted this week."
- "Use the screener agent on https://... ."
- "Use the resume-writer agent for jobs/jd_Fernhill_OfficeManager.txt, then resume-qa."
- "Use ats-hound on resumes/Alex-Morgan-FER.docx with jobs/jd_Fernhill_OfficeManager.txt."
- "Use the inbox-monitor agent." / "Use the outreach-drafter agent for Northgate."
- "Use the coordinator to run today's job hunt." / "Run the job hunt for all clients."

Other AI tools: give the model the repo, and paste the agent file's body as its system prompt (or tell it to read `AGENTS.md` and then the agent file). A runtime without sub-agents can run the whole pipeline as the Coordinator, playing each role in order from its file.

## Reporting (dashboard Agents tab)

Every run reports through `tools/agent_log.py` (start, step, event, end) into `data/agent_log.jsonl`; a runtime with a dashboard write tool (ArtifactData in Claude) mirrors it to the dashboard collections `agent_runs` and `agent_events`, and anything else queues writes with `tools/dash_queue.py`. Levels: info, ok, warn (fault worked around), error (a step failed), bug (defect to fix, open or fixed).

## Rules every agent follows

- Hard limits in `AGENTS.md`: submit only in schedule mode `auto_submit` and after every gate, for a client only with their consent too; never sign in, create accounts, enter passwords or solve CAPTCHAs (tell the human, re-check every 30 seconds for up to 5 minutes, then mark the job WAITING and move on); skip portal errors and "already applied"; never send email or messages; true facts only, from the candidate's own `profile/`.
- Hand off files, not chat: each agent writes its output to the path above so the next agent (or a re-run) can pick it up.
- One owner per file: only the Writer edits resumes in `resumes_md/` and builds `resumes/` (QA rebuilds only after the Writer's fixes); every status change goes through `applyjet.py log`; a client's folder belongs to the one worker who has claimed it.
- Parallel where safe: Scout and Inbox Monitor can run together; Writer, QA and ATS Hound run per job (one set per job); one Client Worker per client; Tracker runs last.

## Why not more agents

More agents means more hand-offs and more cost. Splitting the Writer further (summary agent, bullets agent) made resumes inconsistent in testing; one Writer with a strict QA loop works better. Merge to 4 when budget is tight: Coordinator + Tracker, Scout + Screener, Writer + QA + ATS Hound, Inbox + Outreach.

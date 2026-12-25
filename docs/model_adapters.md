# Running ApplyJet with different AI models

ApplyJet is model-agnostic. The work is done by one command line tool (`python tools/applyjet.py`) and by plain-text prompts and role files that any capable model can follow. `AGENTS.md` is the single start-here file. Each runtime below only needs to (1) find `AGENTS.md`, (2) have a shell to run Python, and ideally (3) web search, a browser and read-only Gmail. What each step needs, and what to do when an ability is missing, is in `AGENTS.md` sections 4 and 5.

The hard limits in `AGENTS.md` section 6 apply in every runtime. No adapter, connector or setting may relax them: never sign in, create accounts, enter passwords or solve CAPTCHAs; never send emails or messages; true facts only; submit only in schedule mode `auto_submit` and after every gate passes, for a client only with their own consent too.

## Runs in the cloud

Your profile, papers and lists are not in git, so a copy that a cloud service makes from GitHub (a Claude routine, Codex cloud, ChatGPT with the GitHub connector) starts without them. Two ways: run ApplyJet on your own computer, or use a **private** repository of your own. Change only this in its `.gitignore`: take out the lines `/profile/`, `/resumes/` and `/resumes_md/`, and put `!/data/applications.json`, `!/data/last_sync.json`, `!/data/mail_read.json` and `!/data/scores.csv` directly under the line `/data/*`. All the rest stays out of git, clients above all. Never do that in a public repository or a public fork.

## The kick-off prompt (same for every model)

Use this as the first message, the scheduled task prompt or the non-interactive prompt:

> Read AGENTS.md and follow it. Start the run as in section 4: `python tools/applyjet.py doctor`, the settings from the dashboard if you can read it, `python tools/config.py brief`, the schedule. Then one ApplyJet cycle: record replies, find and shortlist new jobs if nothing is waiting, then repeat `python tools/applyjet.py next` and do each step until nothing is waiting or 10 jobs have been handled. Obey the hard limits. End with the report from step 16.

Smaller asks work the same way, for example "run the gates for job `minthaven-ae`", "evaluate the next 5 jobs and stop before writing" or "run the job hunt for all clients".

## Claude Code (CLI, desktop, claude.ai/code)

- **What it reads:** `CLAUDE.md` is loaded automatically. It tells Claude to read `AGENTS.md` first and adds the Claude-only extras: the phone dashboard (a claude.ai artifact read and written with the ArtifactData tool), the connectors, and the cloud routine schedule.
- **Agents:** the 15 role files in `.claude/agents/` load as Claude Code sub-agents. The Coordinator hands each step to its specialist (Scout, Screener, Resume Writer, Resume QA, ATS Hound, Cover Letter Writer, Apply Assistant, Tracker, Inbox Monitor, Outreach Drafter, Interview Coach, Salary Scout, Brain); for a client one Client Worker does all of it. `python tools/check_agents.py` checks they are well formed.
- **Skills:** `.claude/skills/cv-forge` (resume writing), `.claude/skills/ats-hound` (ATS score) and `.claude/skills/job-eval` (job scoring) load as project skills.
- **Connectors:** Firecrawl (search and scrape, needed in the cloud where direct ATS and LinkedIn requests are blocked), Indeed (`search_jobs`, `get_job_details`) and Gmail (read-only). Rows found through connectors go in with `applyjet find --offline --import rows.json`; the answers of the Gmail tool go in as they are with `applyjet gmail --messages inbox.json --apply`.
- **Unattended runs:** the cloud routine described in `CLAUDE.md` runs the kick-off prompt on a schedule, with this paragraph after it: "This is a start by the clock in the cloud. Before anything named above, do what `CLAUDE.md`, 'The cloud routine', says. Do only what the line THIS START says, and send the writes that the tool prints exactly as they are. No such line: write `ok: false` and the reason to `settings/cloud`, and stop. Nothing to do: send the write for that, and stop. A start that looks for jobs always searches, also when older ones wait: all keywords on all sites, about 20 searches, not a sample (`CLAUDE.md`, 'Connectors'). It takes the new jobs first, then the older ones, and goes on until the jobs of one run have a resume that passed its gates, 10 were looked at, or nothing waits. In a private repository of your own: commit to the branch `main` and push it." From a terminal, `claude -p "<kick-off prompt>"` runs one cycle non-interactively.
- **Browser:** Claude in Chrome or the built-in browser fills portals that `applyjet apply` does not cover. Without a browser, Claude hands the job off with `READY_TO_SUBMIT`.

## OpenAI Codex (CLI, IDE extension, Codex cloud)

- **What it reads:** Codex reads `AGENTS.md` automatically from the repo root (and any nested `AGENTS.md`), so no extra file is needed.
- **Setup:** in Codex cloud, set the environment's setup script to `bash setup.sh` (add `--browser` if Playwright can be installed there). Locally, run `bash setup.sh` once.
- **Network:** `find`, `jd` and `open-check` need internet access. Turn on internet access for the Codex cloud environment (an allow list with the job boards is enough), or the model works only on jobs already in the tracker. Without network the tools say so and the job is handed off; nothing crashes.
- **Secrets:** add `FIRECRAWL_API_KEY` (optional) as an environment secret in Codex, never in the repo.
- **Non-interactive:** `codex exec "<kick-off prompt>"` runs one cycle; schedule it with your own cron or task scheduler if you want daily runs.
- **Browser:** Codex has no browser of its own. `applyjet apply` covers Greenhouse, Lever and Ashby through Playwright when it is installed; every other portal ends as a `READY_TO_SUBMIT` handoff for the human.

## ChatGPT

- **Agent mode** (ChatGPT agent, which has its own virtual computer with a terminal and a browser): give it the repo through the GitHub connector (or upload a zip of the repo), then send the kick-off prompt. It can run the loop, open job pages, and fill portal forms in its browser. When a site asks for a sign-in it must stop and hand control to the human, which matches the hard limits. Gmail can be read through the Gmail connector; save the messages as JSON and use `applyjet gmail --messages`.
- **Plain chat without a terminal:** ChatGPT cannot run the tools. Use it as the writer only: the human runs `python tools/applyjet.py next`, pastes the output and the files it names (job description, `profile/` files, `prompts/resume_prompt.md`), ChatGPT writes the eval report, resume or letter, and the human saves it and runs the next command. The gates still run on the human's machine.
- **Custom GPT or project:** put `AGENTS.md`, `prompts/resume_prompt.md` and the `profile/` files in its knowledge and the kick-off prompt in its instructions. The same split applies: writing in ChatGPT, commands in a shell.

## Gemini CLI

- **What it reads:** Gemini CLI loads `GEMINI.md` automatically. The repo's `GEMINI.md` is a short pointer that sends Gemini to `AGENTS.md`. If you prefer, set the context file name in `.gemini/settings.json` so it loads `AGENTS.md` directly (see the Gemini CLI configuration docs for the exact key in your version).
- **Setup:** run `bash setup.sh` in the repo. Gemini CLI's shell tool runs the commands; its web search and fetch tools cover the search and page-fetch abilities.
- **Non-interactive:** `gemini -p "<kick-off prompt>"` runs one cycle.
- **Browser:** none built in. Use `applyjet apply` for the three covered portals and `READY_TO_SUBMIT` handoffs for the rest.

## GitHub Copilot (coding agent and Copilot Chat in the IDE)

- **What it reads:** `.github/copilot-instructions.md`, a short pointer to `AGENTS.md`. The Copilot coding agent also reads `AGENTS.md` itself.
- **Use:** good for maintaining ApplyJet (fixing tools, adding tests) and for single steps on the human's machine. Pull requests run `.github/workflows/checks.yml`, which runs `python tests/run_tests.py`.
- **Not for submitting:** the coding agent works in a sandbox without the candidate's browser, so a full run ends in handoffs.

## Any other model or agent (Cursor, Windsurf, Aider, OpenHands, local models)

- If the tool reads `AGENTS.md` (Cursor and many others do), nothing else is needed.
- Otherwise paste `AGENTS.md` as the first message or the system prompt, then the kick-off prompt.
- Without a shell, use the split from "Plain chat" above: the model writes, the human runs the commands.

## Checking a new runtime

1. `python tools/applyjet.py doctor` ends with `DOCTOR: ready` and lists what the model must supply.
2. `python tests/run_tests.py` passes (add `--skip-browser` where Playwright is not installed).
3. `python tools/applyjet.py next` prints a job and a step.
4. Do one job up to `gates` and confirm the PASS table matches what the model reported.

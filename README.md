# ApplyJet

ApplyJet does the daily work of a job search. It finds fresh job adverts anywhere in the world, leaves out what does not fit, writes a resume for each good job (and a letter when one is asked for), checks them, and keeps the list of everything: jobs, papers, replies, follow-ups. An **AI model** (Claude, ChatGPT, Gemini or another) does the thinking and writing with the **tools** in this repo.

![The dashboard of ApplyJet, filled with made-up data](docs/dashboard.png)

## What it does not do

- **It sends no application without your yes.** The usual way: everything is made ready and you press Submit. Only when you choose the mode `auto_submit` does it send, and only when every check has passed.
- It never signs in, makes an account, types a password or a code, or solves a CAPTCHA.
- It never sends an email or a message. Those are drafts for you.
- It never writes what is not in your facts. Good to know: on the resume, the heading of each past job is worded for the posting. Your real level stays, and only work that you did there counts. Forms always get your official title. If you want the official titles on the resume too, change section 6 of [the resume prompt](prompts/resume_prompt.md).

## Start in five steps

You need Python 3.10 or newer (on Windows also [Git Bash](https://git-scm.com)).

1. Get the code: **Code**, **Download ZIP** on this page, or `git clone`. Open a terminal in the folder.
2. `bash setup.sh` installs what is needed and makes your empty folder `profile/`. Only looking around? `bash setup.sh --example` fills it with a made-up person.
3. Fill in `profile/candidate.json` and `profile/facts.md`: about ten fields and one block for each job ([how](profile.template/README.md)). An AI can do it with you from your old CV.
4. `python tools/applyjet.py doctor` says what is still missing, also when the clock of the schedule is not yours (`python tools/clients.py set me schedule.timezone=Asia/Manila`).
5. Open the folder in Claude Code, Codex, Gemini CLI or another AI that can run commands, and say: **"Read AGENTS.md and run the job hunt."**

By hand: `python tools/applyjet.py next` names the next job and the exact step to do. Do it, then run `next` again.

## What do you want to do?

| I want to | Go to |
|---|---|
| see and steer everything on a screen | the dashboard: `python web/build.py` makes `web/dashboard.html`. Your own jobs show there only when it is published in Claude, for which you need a Claude account: ask Claude to publish it as a private artifact ([CLAUDE.md](CLAUDE.md)). Without Claude: `python tools/applyjet.py next`, `python tools/clients.py list` and `python tools/applyjet.py export`. To look around with made-up data: `python web/build.py --test`, then open `web/dist/test.html` |
| choose towns, countries, anywhere, or remote only | `python tools/clients.py set me schedule.places="Berlin, Germany; Austria" schedule.way=remote`, or the page **Schedule**. All settings: [AGENTS.md](AGENTS.md), "Work anywhere" |
| change the resume format, the checks, the prompts or the agents | the page **Customize**: [docs/customize.md](docs/customize.md). The standard is in `config/` |
| connect a CRM, another AI or a website; put in keys | [docs/connections.md](docs/connections.md), `.env.example` |
| apply for several people, each with their own data | [docs/clients.md](docs/clients.md). `clients/demo-nora/` is a made-up example |
| let an AI run it | [AGENTS.md](AGENTS.md); setup for each AI: [docs/model_adapters.md](docs/model_adapters.md) |
| use the data in Excel, SQL or my own program | [docs/database.md](docs/database.md) |
| know how the parts fit together | [docs/architecture.md](docs/architecture.md); every rule: [docs/applyjet_process.md](docs/applyjet_process.md) |

## Your data stays with you

`profile/`, resumes, letters, postings, lists, clients, databases, `.env` and the built dashboard are in `.gitignore`: git does not take them along. Never add them with `git add -f`. What you write is read by the AI model you use, and by the apps you connect.

## Tests

`python tests/run_tests.py` needs no internet and no real data; the others: `for t in tests/test_*.py; do python "$t"; done`. GitHub runs them after each push. Everybody in the tests and examples is made up.

Licence: [MIT](LICENSE). Parts from other projects: [THIRD_PARTY.md](THIRD_PARTY.md).

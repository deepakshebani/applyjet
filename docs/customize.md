# Make ApplyJet yours

Open the dashboard and press **Customize**: the last line of the menu, on a phone under **More**. A change is saved at once (a long text has its own **Save** button), and the next run follows it. **Reset** at the top of a page puts it back to the standard.

## What you can change, page by page

| Page | What you can change there |
|---|---|
| **Your profile** | Your name, the line under it, your name in file names, contact details, and the switch **Open to relocation**. **Right to work**: the countries where you may work and where you need a sponsor. Forms are answered from it for the country of the job; a country without a line is left to you. **Facts**: your jobs, results and tools. Resumes, letters and forms use only what is written there. **Rules**: what the AI must or must not write. **Projects** and **Standard answers** for forms |
| **Look** | Colour (five, or your own), light or dark, glass or solid bars, text size, space |
| **Screens** | The screen that opens first, the cards on the Dashboard, the names of the screens, the order of the menu and what is in it, the bar at the bottom of a phone, the assistant button |
| **Stages and fields** | After how many days to follow up. **Stages**: rename, recolour, move, take off the board, or add your own. **Own fields**: extra boxes in every application, such as salary or office days |
| **Resume format** | Three templates, font and sizes, paper (by the country of the job, or always the same) and margins, headings, sections (name, order, on or off), contact line, file names, and the **checks** a resume must pass. A sample on the page shows every change, and you can save it as a Word file |
| **Prompts** | What the AI is told for a resume, a letter, an email and so on. Change the text, press **Try it**, or add a prompt of your own |
| **Agents and skills** | An agent is one role in a run, such as Scout, who finds jobs. Switch one off (then nobody does its step), change its instructions, or add one |
| **Connections** | Your AI, your CRM, the job sites to search, links to other websites: [connections.md](connections.md) |
| **Backup** | Save your whole setup to a file, load it again, save or bring in your applications, see what you changed, start again. **Tidy up**: jobs rejected by email but still open, the same job twice, empty mail checks, old finished records. Each can be left out and undone |

Two things have their own screen: **Schedule** (where to look for work, remote only or not, days, hours, goals, and who presses Submit) and **Clients** (people you apply for, [clients.md](clients.md)).

## Good to know

- **The small i beside a title** opens a short guide to that screen: three or four steps. The words are in `web/src/js/29_help.js`.
- **A stage of your own** counts as one of the main stages. "Phone screen" can count as Interview, for example. So the numbers and the automation still understand it.
- **The checks** are real limits. A resume with more pages, a lower ATS score or fewer keywords than you allow is not sent. The standard is 2 pages, a score of 85 (aim 90) and 95% of the keywords.
- **In a prompt** you can use `{{role}}`, `{{company}}`, `{{job link}}`, `{{name}}` and `{{applied}}`. The page fills them in from the application.
- **When a client is open**, the list has two parts: what is only for that client (profile, resume format, prompts, job sites) and what is the same for everybody.
- **Light or dark** is only for the device in your hand. The rest is the same everywhere.
- **What nobody can switch off:** true facts only, no work permit on a resume, messages stay drafts, nobody signs in or solves a CAPTCHA for you, and an application is sent only in the mode "Send after every check passes" (for a client only with their own consent too).

## The same from the command line

`<id>` is the id of an application; `python tools/tracker.py list` shows them.

| You want to | Command |
|---|---|
| see what can be changed, and what you changed | `python tools/config.py list` |
| see one part or one value | `python tools/config.py get resume` or `get resume.limits.ats` |
| ask for a higher ATS score | `python tools/config.py set resume.limits.ats 88` |
| leave the projects out of the resume | `python tools/config.py set resume.sections.projects.on false` |
| search Lever too | `python tools/config.py set sources.sites.lever.on true` |
| follow up after 5 days | `python tools/config.py set pipeline.follow_days 5` |
| switch an agent off | `python tools/config.py set agent.salary-scout.on false` |
| use your own text for a prompt | `python tools/config.py set prompt.follow_up.text @my_text.txt` |
| add an own field | `python tools/config.py set pipeline.fields '[{"k":"office","l":"Office days","type":"text","show":true}]'` |
| fill it in for one job | `python tools/applyjet.py set <id> "custom.office=2 days"` |
| one page only, for one client | `python tools/config.py set resume.limits.pages 1 --client nora-byrne` |
| go back to the standard | `python tools/config.py reset resume.limits`, or everything: `reset all --yes` |
| check that all settings are right | `python tools/config.py check` |

**The dashboard is the master.** The next run fetches the settings from there, and a change made only in a terminal is gone. To keep it, save it with `python tools/config.py export --out data/private/setup.json` and load that file in Customize, Backup. It also holds the address of a webhook, which is as good as a key: keep it private.

Fields can be `text`, `number`, `date`, `link`, `yesno` or `choice`. A list, such as `pipeline.fields`, is always saved as a whole.

## A new standard for everybody

The standard itself is in the repo: `config/applyjet.json`, `prompts/`, `.claude/agents/` and `.claude/skills/`. After a change there, `python web/build.py` builds the page again. Then publish it ([web/README.md](../web/README.md)). What a person changed in Customize stays as it is. Where each setting is saved and how it reaches a run: [architecture.md](architecture.md).

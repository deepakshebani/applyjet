# ApplyJet dashboard

One HTML page, published as a claude.ai artifact, built from small files, with its data in the artifact's database. For people: [docs/customize.md](../docs/customize.md) and [docs/connections.md](../docs/connections.md). The whole system: [docs/architecture.md](../docs/architecture.md).

```
python web/build.py              builds web/dashboard.html (the page to publish)
python web/build.py --test       also builds web/dist/test.html with a made-up database
python web/test/harness.py -h    tests it in a real browser: shot, audit, wheel, touch, crawl, selects
python web/test/arrange.py       tests rearranging with a real mouse and a real finger
python web/test/clients.py       does every client stay apart? --part apart, manage or other
python web/test/tidy.py          Tidy up: nothing wrong is joined, Undo brings everything back
python web/test/help.py          the small i beside a title: which screens have one, is every guide short, does it close
python web/test/runner.py        what the page says about the cloud runner: at work, paused, stopped, silent
python web/test/where.py         places anywhere: Schedule, Find jobs, a client, an older page. --part plan, pick, old, client, find, hits or words
python web/test/rights.py        right to work, places in Applications, paper by country. --part list, old, private, client, apps, place or paper
python web/test/place_parity.py  places mean the same here and in tools/world.py (--more 5000 --seed 3 for other texts)
```

Both take `--w 390` for a phone. `build.py` stops when two files use the same top-level name (`check_names`) or the same element id (`check_ids`). Several tests at the same time: build once with `--test`, then set `AJ_NO_BUILD=1` (or `--no-build`), so that they use the page that is there.

`build.py` puts together head.html, css/*, html/*, the defaults of this repo as JSON (`#aj-defaults`: config/, prompts/, .claude/, profile/) and js/* in name order. The page keeps only what the person changed, in the database collection `config`; `tools/config.py` puts the same changes on the same defaults, so they reach every run.

## The files

| js | what it does |
|---|---|
| 00_config | settings store, the list of screens (`SCREENS`), dashboard cards (`CARDS`, `KPIS`) |
| 01_kit | shared parts: rows, switches, choices, sheets, long lists, long text, copy, save file, load a library |
| 02_ai | `sample()`: Claude in the page, or copy and paste with any other AI |
| 03_prompts | names of prompts, agents and skills; the person's facts (`pf`); `promptText()` |
| 04_clients, 47_clients | whose data is on the screen; the Clients screen (see Clients) |
| 05_places | `World`: what a place, a way of working and a saved plan mean, the same as in tools/world.py; `sugBox()`, suggestions under a box. The list is config/places.json |
| 10_helpers | stages, dates, escaping, live data (`rows contacts resumes requests settings dbRef mcp`) |
| 11_theme, 12_nav, 23_search, 72_chrome | look, toasts, `setStatus`; menu, tabs, badges; search and the bell; phone bar and More sheet |
| 14_cloud, 41_control, 70_schedule | the cloud runner, its history and requests, the schedule and the Today card |
| 13_dashboard, 24_calendar, 25_analytics | Dashboard, Calendar, Analytics |
| 20_board, 21_drawer, 22_add, 76_crm | Applications: board, list, companies, tasks, timeline; one application; add form |
| 26_contacts, 40_find, 43_outreach | People, Find jobs |
| 30 to 37, 42_inspiration | Resumes: ATS Hound, quick resume, Word file, preview, editor, inspiration |
| 27_workflow, 31_assistant, 44_agents, 45_office | the Workflow tab, chat helper, agents, the office picture |
| 28_customize, 80_cust_* to 82_cust_* | the Customize screen and its parts |
| 29_help | "How it works": the small i beside a title. The guides are the table `GUIDES`, one for each screen, tab or part of Customize that needs a word of help |
| 75_data | `AJD`: every calculation (periods, report, companies, tasks, `timeline(r)`, `steps(r)`); no drawing |
| 78_export, 82_import | save data to a file, bring data in from a file |
| 83_tidy | `openTidy()` (Customize, Backup): rejected but still open, the same job twice, empty mail checks, old finished records. Looking changes nothing; each can be left out and undone |
| 84_arrange | press and hold to rearrange the menu, the phone bar, More, the number boxes, the cards and the views of Applications |
| 90_boot | draws the page and follows the database. Loads last |

Each js file is its own `<script>` in one shared global space, so a top-level name may exist in one file only. Files that need many private names are wrapped in `(()=>{ ... })();`.

The html files have one screen each (`11_board.html` is Applications); the Dashboard has three (`10_dash`, `10b_today`, `10c_dash`).

## Open things from anywhere

| call | or in markup | what it opens |
|---|---|---|
| `show("res","ins")` | `data-v="res" data-tab-to="ins"` | a screen and a tab in it |
| `openDrawer(id)` | `data-open="<application id>"` | one application |
| `openAdd({company,role,link,...})` | `data-open-add` | the add form, filled in; `findDup(company,role,link)` finds a job that is already here |
| `goApps({status:"interview"},"list")` | `data-kf="interview"` | Applications with a filter (`_sent`, `_open`, `flag:"due"`, `company:"Northgate"`) |
| `openOutreach({type,company,role,link,appId,contactName,contactEmail})` | | the email writer; type `email`, `referral` or `follow_up` |
| `custGo("prompts","cover_letter")` | `data-cust="prompts" data-cust-sub="cover_letter"` | a part of Customize |
| `openExport()`, `openImport()`, `openTidy()` | `data-open-export`, `data-act="open-import"`, `data-act="tidy"` | save to a file, bring in from a file, Tidy up |
| `downloadResume(r)`, `resumeFile(r,"letter")`, `buildDocx(md,"letter")` | | the Word file, its name, its content |

Parts of Customize and their pages: `profile` (`answers`, `projects`, `rights`), `look`, `screens`, `pipeline`, `resume`, `prompts` (a prompt id), `agents` (`agent.scout`, `skill.cv-forge`), `connections` (`ai`, `apps`, `sites`, `links`), `backup`.

Events on `document`: `aj:rows` (applications changed), `aj:client` (another person was opened), `aj:clients` (the list of clients changed), `aj:flow` (workflow and standard answers), `aj:config`, `aj:look`, `aj:cloud`, `aj:sched`, `aj:ai`, `aj:mcp`, `aj:nav`, `aj:view`, `aj:nodb`.

## Clients (04_clients.js)

- `clientId` says whose data is on the screen, `""` = the owner. `openClient(id)` changes it. `dbRef` then reads and writes below `clients/<id>/` by itself; `dbRef.all` has the real paths.
- A file that keeps something typed, found or counted forgets it in `onClient(fn)`. `onClientLeave(fn)` runs before the change and may return a promise: finish a delayed save, stop what is running. `clientAsk(fn)` gives a reason to ask first. `clientKey("name")` is a name in the browser's storage for each person.
- Shared by everybody: `clients`, `requests`, `cloud_runs`, `agent_runs`, `agent_events`, `workflow` (not `workflow/answers`), `settings/cloud`, `cloud_control`, `gmail_watch`, and the settings that are not in `CFG_OWN` (00_config.js). In shared lists the field `client` says whose it is: `isMine(doc)`.
- Every record goes through `docIn()` (10_helpers.js) when it comes in: text is text, a time in milliseconds is a date, a day that does not exist is the last of its month. So the screens need no checks of their own.
- A backup has two shapes, both `{app:"ApplyJet",kind,version,exported_at,data:{applications:{id:doc},...}}`: `everything` (the owner, with each client under `clients.<id>` as `{client,data}`) from 78_export.js, and `client` (one person, their record in `client`) from `clCopy()` in 47_clients.js. 82_import.js and `tools/db_sync.py` read both, and neither puts a file about one person into the data of another.

## Where a job is, and where the person may work

- `World.landOf(r)`, `wayOf(r)` and `areaOf(r)` work out country, way of working and remote area of an application; `placeLine(r)` (20_board.js) is the short line on a card. The filter keys are `cc` (a country code, an area such as `EMEA`, `-` = not stated) and `way` (`onsite`, `hybrid`, `remote`): `goApps({cc:"DE",way:"remote"})`. The page shows `marks` in the drawer and never decides with them. A corrected place empties `way`, `remote_in` and `marks` in the same save (21_drawer.js), so the page works them out from the new place.
- Find jobs keeps no answer to "does it fit": `World.fitsPlace` is asked each time the list is drawn, with the places and the way that count now.
- Right to work is the list `profile.rights` (`{cc,may,sponsor,citizen,note}`; `cc` = a country code, `EU`, `EEA` or `*`), edited in 80_cust_profile.js, read with `World.rightsOf()`. While it is empty, the two old standard answers count as a line for the home country; once that country has a line they are hidden. A client starts with an empty list.
- The note is private: no prompt, no resume, no letter, no list to download. The setup file (`cfgExport`) leaves it out, and loading one keeps the notes that are here. Only a full backup and the copy of a client's data have it.
- Paper "By country" (`resume.page` = `auto`) and "Open to relocation" depend on the job: pass the resume or the application, `buildDocx(md,"resume",r)`, `wordPreview(md,el,{r})`, `resPages(md,r)`. `FMT.look(r)` is the format for that job.

## Settings store (00_config.js)

`cfg("resume").size.body` reads. `cfgSet("resume",{size:{body:11}},"Saved")` writes; `null` puts one value back. `cfgReset("resume")` puts all of it back. `cfgItem("prompt","cover_letter")`, `cfgItems("agent")` for prompts, agents and skills (docs `prompt.<id>`, `agent.<id>`, `skill.<id>`: `{name,note,text,on}`; `custom:true` when the person made it, `changed:true` when it differs). `onCfg(["resume","prompt."],fn)` follows changes. Only differences from the defaults are saved.

The docs are `profile look layout pipeline resume ai sources connections`, and one for each changed prompt, agent and skill. What each may hold: `config/schema.json`; the usual values: `config/applyjet.json`.

An extra board stage sits on top of a core status: the application keeps `status` and gets `board_stage`. Values of extra fields are in `application.custom[k]`. The field `stage` belongs to the command line tools; the page never writes it.

**Never store a key, token or password.** Connections hold the name of an environment variable.

## Screens

`onView("res",fn)` draws a screen when it opens; `redrawView("res")` draws it again only if it is open. Tabs: `data-tabs="sched"` with `data-tab`, panels `data-panel="sched:runs"`, `onTab("sched",fn)`. Red numbers: `setBadge("board",3)`. Old names still open the right place (`ctl`, `people`, `ins`).

## Kit (01_kit.js)

Buttons: `data-act="name"` with `onAct("name",(button,event)=>{})`, one value in `data-arg`. Settings rows in the style of iPhone Settings: `Kit.group(title,[rows],footnote)` with `Kit.row nav button toggle pick step text area color`; give `f:"resume.size.body"` and it saves by itself, or `act:"name"` to handle it (`onAct("name",(element,event,value)=>{})`). Draw again with `redraw(box,html)` so the keyboard focus stays.

Long lists: `more.take(id,list,n,redraw)` then `more.foot(id)` (`more.li`, `more.tr`). Long text: `fold(key,html,lines)`. A sheet: `openSheet({title,body,foot,wide,tip,onClose})`, `closeSheet()`; `tip` is a narrow card for a few lines. Two taps before something is lost: `if(!tap2(button,"Tap again to delete"))return;`. Also `copyText`, `saveFile`, `needDocx`, `needXlsx`, `toast(text,undo)`.

## Customize

A part of the Customize screen adds itself: `custPart({id,l,group,order,ico,tile,note,val(),live,reset,title(sub),render(box,sub)})` (header of 28_customize.js). Groups: 1 You, 2 The app, 3 The work, 4 Connections and backup. `own:true` when a client has these settings on their own.

## Rearranging where things stand (84_arrange.js)

Press and hold (about half a second) a menu entry, an entry of the phone bar or More, a number box, a card or a view of Applications, or tap Rearrange in Customize > Screens (`data-act="arr-start"`). `html.arr` is set while it runs. Drag moves, the minus or Delete hides, the plus under Hidden brings back, the arrow keys move what has the focus. Done, Escape, any other button or another screen ends it. Each drop is saved in `layout`, the same settings as Customize > Screens, so there is no second truth; with a client open it counts for everybody, like there. View only: a hold does nothing, and a refused save ends it. A new place with things to move is one line in `ZONES` and one in `patchOf`.

## The cloud runner (14_cloud.js)

The page can't start it at once; it leaves a note that is read at the next full hour. `queueRun("find"|"gmail"|"rebuild"|"requests"|"full")` is the only "Run now". `addRequest({type,text})` leaves one job. `cloudState()` says how it is doing in plain words; `queuedMsg()` is what to tell the person.

## Rules

1. **Scrolling.** The page is the scroller. No `overflow:auto` or `max-height` boxes inside a screen; use `more` or `fold`. Only the drawer, sheets and menus scroll on their own. Something wide (a table, the board) may scroll sideways, never the page. Never call `preventDefault` on a plain wheel or touch move (only while something is dragged).
2. **Size.** Everything that can be tapped is at least 44 px on a phone and 32 px on a computer. Nothing is wider than the screen from 320 px up.
3. **One place for each thing.** A setting has one home; other screens link to it (`data-cust`, `data-v`).
4. **Words.** Short, plain, everyday. A screen that needs more words gets a guide behind the small i (29_help.js, 3 or 4 short steps), not more text on the screen. Say what happened and what to do next. Labels name the box; no example text inside boxes. No em dashes. The app is called ApplyJet.
5. **Honest.** Never say something is done when it is only queued, or that something works when it isn't connected.
6. **Safe.** Everything from the database or a website goes through `esc()`; links only through `safeUrl()`. Never sign in, submit an application or send an email from the page: drafts only.
7. **View only people.** When `canEdit` is false, controls that save are disabled; reading still works. Without a database, downloads, AI or connectors the page says so and the rest works.
8. **Look.** iOS greys and one accent colour, tokens from css/00_tokens.css only (no fixed colours), light and dark. Glass only on the menu, bars and controls. Status colours through `data-c="green"` and `var(--c)`, `var(--c-t)`, `var(--c-s)`.
9. **Reachable.** Real buttons, labels on every input, `aria-pressed` on choices, visible focus, Escape closes, focus goes back.

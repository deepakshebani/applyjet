# Connect ApplyJet to other apps

There are two ways. **By hand, on the page:** you save a file and bring it into the other app, or you copy and paste. **By itself:** after each run a tool sends new and changed applications to your CRM. For that you need a key and, once, a terminal. The page itself may not call other addresses; a run does it, on your computer or in the cloud.

## 1. What works from the page

All of it is in **Customize**, **Connections**.

| You want to | Do this |
|---|---|
| get your applications into HubSpot, Pipedrive, Salesforce, Zoho, Airtable, Notion or monday.com | **CRM and other apps**, open the app, **Save the file**. The page says where to bring it in |
| get them into any other app | the same with **Another website or app**: plain columns that almost every app can read |
| have them as a table | **Google Sheets** or **Excel or CSV** |
| bring in a list from a CRM, LinkedIn or a spreadsheet | **Bring in a file** |
| use another AI (ChatGPT, Gemini, Copilot, Mistral, Perplexity, DeepSeek or your own) | **AI**, **Another AI**. ApplyJet gives you the text to copy, you paste the answer back |
| choose where to look for jobs | **Job sites**: on or off, the order, or **Add a website** |
| open another website with one tap | **Links in the menu** |

A table with the country and the way of working of each job: `python tools/applyjet.py export --period this_month` (columns `country` and `way_of_working`; the summary counts both).

Indeed, Firecrawl, Gmail (drafts only) and Google Drive are connectors of your claude.ai account. **Check now** shows whether the first two work.

## 2. Your CRM, kept up to date by itself

1. In the dashboard open the app, then **Automatic sync**. Fill in what it asks for and switch on **Include it in the sync**.
2. Get a key from the app (table below) and save it where the runs can find it (part 4).
3. Try it, one step after the other:

   ```bash
   python tools/connect.py --only hubspot                      # shows what it would send. Nothing leaves your computer
   python tools/connect.py --only hubspot --check              # is the key right, are the stages there? Changes nothing
   python tools/connect.py --only hubspot --limit 1 --send     # sends one application. Look at it in the app
   python tools/connect.py --send                              # sends the rest, to every app that is on
   ```

After that each run does the last step by itself. `python tools/connect.py list` shows every app, and `--job <id>` takes one application.

Without the dashboard: `python tools/config.py set connections.list '[{"id":"mysite","preset":"webhook","l":"My site","on":true,"opts":{"url":"http://127.0.0.1:8978/hook"}}]'`. This replaces the whole list, so name every app in it.

| App | Name for the key | Where you get it |
|---|---|---|
| HubSpot | `HUBSPOT_TOKEN` | Settings, Integrations, Service Keys. Permissions: `crm.objects.deals.read` and `crm.objects.deals.write` |
| Pipedrive | `PIPEDRIVE_API_TOKEN` | Your name at the top right, Company settings, Personal preferences, API |
| Salesforce | `SALESFORCE_CLIENT_SECRET` and `SALESFORCE_CLIENT_ID` | Setup, External Client App Manager, a new app with OAuth and the Client Credentials Flow |
| Zoho CRM | `ZOHO_REFRESH_TOKEN`, `ZOHO_CLIENT_ID` and `ZOHO_CLIENT_SECRET` | See below |
| Airtable | `AIRTABLE_TOKEN` | airtable.com/create/tokens: a personal access token with the scope `data.records:write`, for this base only |
| Notion | `NOTION_TOKEN` | notion.so/developers, a new internal connection. Then open the database in Notion, the three dots, Connections, and add it |
| monday.com | `MONDAY_TOKEN` | Your picture at the top right, Developers, API token |
| Zapier, Make, n8n or your own address | none | Make a flow that starts with a webhook and copy its address into the page. The address is a secret too |

What to expect:

- One application becomes one deal, row or item. When it changes here, it changes there.
- It goes one way. Nothing is read back or deleted there, and an empty field here never wipes a field there. For both directions let the other system use the API and its list of changes ([database.md](database.md)).
- After 3 failures in a row it stops and says why.
- `data/settings/connect_state.json` remembers what is already there. Keep it: without it the next run makes everything twice. A cloud run keeps it in the dashboard (`settings/connect_state`).
- For a client add `--client nora-byrne`. Her name then stands behind the title.

**Zoho** gives you the last key in two steps. At api-console.zoho.eu (or .com, .in, .com.au of your region) make a **Self Client** with the scope `ZohoCRM.modules.deals.ALL`. It shows a client ID, a client secret and a code. Save the first two, open a new terminal and change the code into a refresh token within a few minutes:

```bash
curl -s https://accounts.zoho.eu/oauth/v2/token -d grant_type=authorization_code \
     -d "client_id=$ZOHO_CLIENT_ID" -d "client_secret=$ZOHO_CLIENT_SECRET" -d code=THE_CODE
```

Save the `refresh_token` of the answer as `ZOHO_REFRESH_TOKEN`.

## 3. Your AI

- **In the page:** Claude, or any other AI by copy and paste (part 1).
- **For whole runs:** every AI that can read files and use a terminal ([model_adapters.md](model_adapters.md)).
- **For one text from a terminal:** `tools/ai.py` runs one prompt with the AI you choose in Customize, Connections, AI, **For the command line**.

| AI | Name for the key |
|---|---|
| Claude | `ANTHROPIC_API_KEY` |
| ChatGPT | `OPENAI_API_KEY` |
| Gemini | `GEMINI_API_KEY` |
| Mistral, Groq, DeepSeek, OpenRouter | `MISTRAL_API_KEY`, `GROQ_API_KEY`, `DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY` |
| Ollama, LM Studio (free, on your own computer) | none |
| Another address that works like OpenAI's, Azure too | the name you give it |
| Copy and paste with any chat | none |

```bash
python tools/ai.py test                                             # one small question: does it work?
python tools/ai.py models                                           # the models this AI offers you
python tools/ai.py run cover_letter --job <id> --out letter.md      # needs the job ad of this application first
python tools/ai.py run follow_up --job <id> --show                  # only shows the text that would go to the AI
```

The AI gets the prompt, your fact sheet, and the job ad, resume and projects when the prompt needs them. It does not get your address, nationality, work rights or the standard answers for forms.

## 4. Keys: where they go

A key is a password for programs. ApplyJet knows only its **name**; the key itself stays on the computer that does the run: as an "environment variable", or in the file `.env` in the main folder (copy `.env.example` and fill it in). `.env` is the only file for keys, and git never takes it. Never put a key into the dashboard, a chat or any other file.

| Computer | How |
|---|---|
| Windows | In a terminal: `setx HUBSPOT_TOKEN "the key"`. Then open a new terminal |
| Mac, Linux | Add the line `export HUBSPOT_TOKEN="the key"` to `~/.zshrc` or `~/.bashrc`. Then open a new terminal |
| Cloud runner | Add it to the environment variables of the cloud environment. An app or AI must also be on its list of allowed addresses |

`python tools/config.py brief` says for each app and AI whether the key is there. It never shows the key.

## 5. Other websites

- **Job sites:** a site that you add is searched with Firecrawl. A terminal needs `FIRECRAWL_API_KEY` for it. Up to 40 sites.
- **A finder or scraper of your own** works through the same door as every other finder: it writes its jobs into a file and calls `python tools/applyjet.py find --offline --import FILE`. The jobs go through the same filters and the check against your list. For a client it sets `APPLYJET_CLIENT=<id>` first, so they land in that client's folder only.
- **Employers' forms:** Greenhouse, Lever and Ashby are filled in by the tool, all others by the AI in a browser ([portal_playbook.md](portal_playbook.md)). It never signs in anywhere.
- **Your own website or program:** it can read and write through the API, SQL or a JSON file ([database.md](database.md)).

## 6. What was never tried with a real account

The seven CRMs and tables, the webhook and the AIs of part 3 were built from the official guides and tested against stand-ins, never with a real account. So use the four commands of part 2 one after the other, and look at the first application over there before you send the rest.

## 7. For programmers: add an app

An app is one block in `config/crm_presets.json`: copy the one most like yours. `file` has the columns of the file, `needs` what the person fills in, `stages` the names of the stages there, `api` the calls:

| In `api` | Means |
|---|---|
| `base`, `headers`, `pause` | The address, what goes with every call, seconds between two calls |
| `pick` | A part of a link the person pasted, by a pattern: used as `{pick.<name>}` |
| `token` | For apps that sell a short-lived token first: used as `{token}` |
| `find` | Looks up the id of a pipeline or stage by its name: used as `{find.<name>}` |
| `create`, `update` | The two calls. `id` says where the answer has the new id |

| Place | Filled with |
|---|---|
| `{company}` `{role}` `{title}` | title is "company - role", for a client with the name behind it |
| `{stage}` `{stage_id}` `{status}` `{outcome}` | the name and the id of the stage over there, our own status, and `open` or `lost` |
| `{date}` `{follow_up}` `{today}` | applied on, follow up on, today |
| `{link}` `{location}` `{source}` `{fit}` `{notes}` `{contact_name}` `{contact_email}` `{id}` `{client}` | the fields of the application |
| `{about}` | all of it in a few lines, for apps with one text field |
| `{custom}` `{custom.<key>}` | all own fields, or one |
| `{columns}` `{columns_json}` | the columns of `file` as a set |
| `{opt.<k>}` `{key}` `{env.<k>}` `{remote_id}` | what the person filled in, the key, another variable, the id over there |

`{a|b}` takes the first one that is filled in, `{title:120}` at most 120 characters. An empty value is left out. In `file` use only the simple places (company to id, `{stage}`, `{opt.<k>}`, `{custom.<key>}`): the page makes that file. Then run `python tests/test_connect.py`.

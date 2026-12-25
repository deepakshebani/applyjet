# The database

All data of all clients is in one file: `data/applyjet.db` (SQLite). A client is a person jobs are applied for; the owner is the client `me`. `db/schema.json` says which collections and fields there are. In the examples below `nora` is the id of a client: write yours there (`python tools/clients.py list`), or `me`.

| What | Where |
|---|---|
| Everything of every client | `data/applyjet.db` |
| What a person looks at and changes | The dashboard's own database at claude.ai. The owner's documents are at the top (`applications/x`), a client's below them (`clients/nora/applications/x`), and `clients/nora` is her record. `pull` and `push` keep it and this database the same |
| What the tools of a run work with | Files: `data/applications.json`, for a client `clients/nora/data/applications.json`. `python tools/batch.py run --step sync` brings them and the database to the same state, in both directions |
| The files: CVs, letters, job ads | The folders `resumes/` and `jobs/`, for a client those in `clients/nora/`. The database has the list of them (`files`), not the files |

**When another program uses the database, run this `sync` twice:** before it reads, so that it gets the newest results, and after it has changed something, so that the next run sees the change. A worker for a client does it by itself, at the start and at the end.

## The tables

| Table | One row is |
|---|---|
| `clients` | a person: contact, status, dates of the service, what they agreed to, their ids in other systems |
| `applications` | one job for one client, from shortlisted to offer, with its history. The same link to one job, or the same company and role, is the same job |
| `resumes`, `files`, `projects`, `answers`, `inspirations` | a CV, a file, a project, a standard answer, a liked CV |
| `contacts`, `outreach` | a person at a company, a message to one |
| `settings`, `config`, `workflow` | the settings of one subject, such as `settings/schedule` (daily target, days, hours, places, way of working); `config/profile` has where the person may work (`rights`) |
| `requests`, `agent_runs`, `agent_events`, `cloud_runs` | what the agents were asked and what they did |

Every table has `client_id`, `id`, `rev` (counts the changes), `created`, `updated`, one column per field, and `extra` for fields that `db/schema.json` does not know, so nothing gets lost. An older file gets new columns by itself when it is opened; an older copy of ApplyJet then says "Update ApplyJet first". The other tables are for the tools, such as `events` (the change feed) and `api_keys` (only a fingerprint of each key).

## Four ways to use it from another project

### 1. The API

All routes: `db/openapi.json`.

```sh
python tools/api.py key add --name my-site --client nora --rights write    # shows the key once; without --client it is for all clients
python tools/api.py serve                                                  # http://127.0.0.1:8846
export APPLYJET_URL=http://127.0.0.1:8846 APPLYJET_KEY=...                 # for the examples
```

```bash
curl -s -H "Authorization: Bearer $APPLYJET_KEY" "$APPLYJET_URL/v1/clients/nora/applications?status=applied,interview&date>=2026-12-01&sort=-date"

curl -s -H "Authorization: Bearer $APPLYJET_KEY" -H "Idempotency-Key: job-17" "$APPLYJET_URL/v1/clients/nora/applications" \
     -d '{"company": "Acme", "role": "SDR", "link": "https://example.com/jobs/1"}'
```

```python
import json, os, urllib.request

def applyjet(method, path, body=None):
    request = urllib.request.Request(os.environ["APPLYJET_URL"] + path, json.dumps(body).encode() if body else None,
                                     {"Authorization": "Bearer " + os.environ["APPLYJET_KEY"]}, method=method)
    with urllib.request.urlopen(request) as answer:
        return json.load(answer)

job = applyjet("PATCH", "/v1/clients/nora/applications/acme-sdr", {"status": "applied", "date": "2026-12-23"})
print(job["company"], job["status"], "version", job["rev"])
```

- Lists come in pages: ask again with `cursor=` and the `next` of the answer until it is `null`. `limit` is at most 500.
- Jobs by country: `country=DE`, on the command line `python tools/db.py list applications --client nora --where country=DE`. The database works `country` out from `location`; `way` is `onsite`, `hybrid`, `remote` or empty (not said).
- Any short field is a filter: `status=applied,offer`, `date>=2026-12-01`, `fit<=50`, `priority!=low`, `resume=` (not set). `updated_since=` gives only what is new.
- `POST` adds (409 when it is there already, with its id), `PATCH` changes fields (`null` clears one), `PUT` saves a whole record, `DELETE` deletes.
- Two programs, one record: send the `ETag` that you read as `If-Match`. When somebody was faster you get 412: read again, then save.
- The same `Idempotency-Key` within a day is done once: safe to try again after a lost connection.
- No key can set or change what a client agreed to (`consent_on`, `consent_submit_on`): a person notes that in the dashboard. To stop the work, a program sets `status` to `paused`. Nor can it write what the gates and the open-check found (403).
- Deleting a client who has a folder: the answer has the field `left`, the files are still on the computer, and `python tools/clients.py delete nora --yes` deletes them.
- A key for one client gets 404 for every other one. Keys belong in environment variables, never in code or a web page.
- For other computers put a web server with HTTPS in front. Web pages may call it only from the addresses in `--allow-origin`.

### 2. SQL in your own database

The same tables for SQLite, Cloudflare D1, Postgres or MySQL. The data can be loaded again at any time: what was there about these clients is replaced. Tried with SQLite 3.45, Postgres 17 and MySQL 8.0; the service of D1 was not used.

```bash
python tools/db.py ddl --dialect d1 --out tables.sql
python tools/db.py export --client all --format sql --dialect d1 --out data/private/data.sql
```

```sh
npx wrangler d1 execute my-database --remote --file tables.sql && npx wrangler d1 execute my-database --remote --file data/private/data.sql
psql "$DATABASE_URL" -f tables.sql -f data/private/data.sql                # after --dialect postgres
```

### 3. The JSON file

One file per client, or one for all. `import` reads it back, also a CSV, `data/applications.json` and the dashboard's backup. With their CVs too, as a zip: `python tools/clients.py export nora`.

```bash
python tools/db.py export --client nora --out data/private/nora.json
python tools/db.py import data/private/nora.json
```

A file named without a folder goes to `data/private/`, which git leaves out. `import` finds it there by its short name. This folder is the owner's; `data/private/nora/` is for nora. In a run for one client, only files about that client are read there, and a file about others is not written over.

A CSV always has the column `client`, also for one client. An old "everything" backup that does not say whose it is is only taken when the profile in it is the owner's.

```python
import json
nora = json.load(open("data/private/nora.json", encoding="utf-8"))
for id, job in nora["data"]["applications"].items():
    print(id, job["company"], job["status"])
```

### 4. The change feed

Every change has a number. Keep the last one and ask what came after it: which record, which fields, and for `status`, `date` and `board_stage` also the old and the new value. Also: `python tools/db.py changes --since 100`.

```js
let since = 0;                                       // your program keeps this number
for (let more = true; more;) {
  const answer = await fetch(`${process.env.APPLYJET_URL}/v1/changes?since=${since}`, {headers: {Authorization: `Bearer ${process.env.APPLYJET_KEY}`}});
  const {items, next} = await answer.json();
  for (const c of items) if (c.values?.status) console.log(c.client, c.id, c.values.status.join(" -> "));
  since = next;
  more = items.length > 0;
}
```

Python code in this repo needs no server. Several workers can use one file; each claims its step first:

```python
import db
with db.Store() as s:
    s.claim("nora", "apply", "worker-1", seconds=900)          # DbError "busy" when another worker has it
    for job in s.list("nora", "applications", {"status": "tailored", "handoff": None}, order="fit", desc=True, limit=5):
        print(job["id"])
    s.release("nora", "apply", "worker-1")
```

## The dashboard

1. Save the lists you need with Claude's `db_list` (`as_file: true`, `limit: 1000`) in one empty folder: `clients.json`, `applications.json`, `clients/nora/applications.json` and so on. A longer list has pages: the second one is `applications-2.json`. A list without documents comes without a file: save the answer itself. What is not in the files is left alone.
2. `python tools/db.py pull FOLDER` (or `applications=FILE clients/nora/applications=FILE`). Every field is compared with the copy of the last time. Changed on one side: that value. Changed on both: the newer one, and the other one is kept in the change feed as a `conflict`. A list that is cut off, an error, of another collection, or older than the last writes stops the pull, and nothing changes.
3. `python tools/batch.py run --step sync`: the folders, where the tools work, have the changes too. Work. Then the same command again: the database has the results.
4. `python tools/db.py push`, then one `db_write` for each batch in `data/private/writes.json`, in order. When one is refused, stop, save the lists again, pull and push. There is no push before the first pull, and no second one before step 5: it says that the writes are still open and leaves them as they are.
5. **Every** batch was taken: `python tools/db.py push --done`. From then on our values are what the dashboard has: a value that a person puts back there counts as their change, and a new document that is missing later was deleted there. So never say it when a batch was refused or not sent. Without it nothing is lost, only sent once more: that a write to a known document arrived is seen at the next pull.

**A computer without the database.** The database is not in git, and a cloud run starts with a fresh copy of the repo each time. So the sync and the push save beside each `applications.json` a file `last_sync.json`: for every job a short code of each value that the dashboard had at the last exchange and the version of the document, no values. `sent` has the codes of what was sent when nobody said `--done`, and `null` for a job that was removed here and is still to be deleted there. A pull into a new database makes the copy of the last time from it. Then it sees who changed what and which job was deleted there, as on a computer that has kept its database. Nobody writes this file by hand. One limit: a run could not deliver its writes, the next one delivered them, but its commit was lost. Then a value that was put back on the phone after that, or a new job that was deleted there, can come back. When it is lost, nothing breaks: the dashboard counts, except where a row of the file is newer (its `updated`), and a job that is only in the file goes to the dashboard. The file belongs to the `applications.json` beside it: never take one of the two from another commit.

When only the first pages of a list were read, the jobs of the file that are not in them wait: they are not sent and not deleted until a pull has read the rest.

More than 5 documents that are missing in the dashboard are only deleted here with `pull --deletes`; until then they are named at each pull and not sent. A client is never deleted by a pull: an active one is set to paused. To delete them here too: `python tools/clients.py delete nora --yes`. To put them back there: `python tools/db.py push --again nora`, and after the next pull `python tools/clients.py resume nora`.

An email or phone that another client already has is not taken over from the dashboard; the pull says so. A client who is in the dashboard again after being gone is read again and stays paused until `python tools/clients.py resume nora`.

## Care

- `python tools/db.py stats` shows the numbers in the database (`python tools/batch.py report` reads the files, the owner's too), `check` what is wrong in the data, `check --fix` puts right what is certain.
- `python tools/db.py backup` makes a copy in one file, `restore FILE --yes` goes back to it. API keys stay as they are now.
- `db.py set` can't change what the gates and the open-check found.
- `python tools/clients.py delete nora --yes` deletes everything about a person here, their folder too, and the next `push` deletes it in the dashboard. (`db.py delete-client` does only the database, and refuses while the person still has a folder.) Older backups and exports still hold them: delete those by hand.
- The database, its backups and its exports hold personal data. They stay on this computer and out of git.

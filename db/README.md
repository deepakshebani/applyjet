# db: the definition of the data

- `schema.json`: every collection and field with its label, type and limits. `tools/db.py` and `tools/api.py` read it when they start.
- `openapi.json`: the description of the API, made from it. Never edit it.

How another project uses it: [docs/database.md](../docs/database.md).

## To change a field

1. Edit `schema.json` and raise `version` by 1. A new field needs `type` and `label`; the types are explained at the top of the file.
2. `python tools/api.py openapi --out db/openapi.json`
3. `python tests/test_db.py` and `python tests/test_api.py`

Every database file is brought up to date the next time it is opened, and nothing gets lost: values that waited in `extra` move into the new column, and the values of a field that you delete move to `extra`. An older ApplyJet refuses a file that a newer one has changed.

| In a field | Means |
|---|---|
| `required`, `default` | A record can't be saved without it; what it is when nobody says it |
| `max`, `min` | The longest text, or the largest and smallest number |
| `options`, `also` | The words of a `choice`; old words and what they are read as ("" = not set). To rename an option, put the old word in `also` |
| `ref` | The id of a record in that collection, of the same client |
| `true_from` | An old `true` is read as the day in that other field |
| `merge: union` | A list that both sides add to: a sync keeps the entries of both |

`scope` of a collection: `record` (the clients themselves), `client` (each client has their own), `shared` (in the dashboard they are in one place for all, with the field `client`). `indexes` are the fields that lists are filtered by.

# clients/

One folder for each person we apply for. `.gitignore` keeps all of them out of git, except this file and the made-up people (`demo-...`).

```
nora-byrne/
  client.json      who she is, dates of the service, what she agreed to (a copy of the record in data/applyjet.db)
  profile/         candidate.json, facts.md, projects_certs.md and base_cv.docx, her own CV
  data/            applications.json (her jobs), settings/schedule.json (days, hours, daily target), scores.csv
  jobs/            job ads and what we think of them
  resumes_md/      the texts of her resumes and letters
  resumes/         the Word files that are sent
  reports/         exports and the logs of runs
```

- Let `python tools/clients.py add` make a folder and `delete` remove it, not the file manager. A client from the dashboard gets it with the next `python tools/batch.py run --step sync`.
- `demo-nora` is a complete example that nobody works for. See `python tools/clients.py show demo-nora`.
- Everything else: `docs/clients.md`.

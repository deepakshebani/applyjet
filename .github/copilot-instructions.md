# Copilot instructions

This repo is ApplyJet, an automated job hunt that any AI model can run. Read `AGENTS.md` in the repo root first and follow it: setup, the loop (`python tools/applyjet.py next`), the quality gates and the hard limits. Copilot-specific notes are in `docs/model_adapters.md`.

- Hard limits: never sign in, create accounts, enter passwords or solve CAPTCHAs; never send emails or messages (drafts only); true facts only from `profile/`; submit an application only in schedule mode `auto_submit` and after every gate passes, for a client only with `consent_submit_on` in their record too; never commit secrets (`.env`, tokens, keys, cookies).
- Code changes: keep `python tests/run_tests.py` passing (it runs on every push) and update `AGENTS.md` and `docs/applyjet_process.md` when a command or gate changes.
- Docs are plain prose with no em dashes.

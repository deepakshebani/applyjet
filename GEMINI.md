# GEMINI.md

This repo is ApplyJet, an automated job hunt. Gemini CLI loads this file; the real instructions are in `AGENTS.md`.

1. Read `AGENTS.md` first and follow it exactly. It has setup, the loop (`python tools/applyjet.py next`), the quality gates and the hard limits.
2. Gemini-specific notes are in `docs/model_adapters.md` (section "Gemini CLI").
3. Hard limits, always: never sign in, create accounts, enter passwords or solve CAPTCHAs; never send emails or messages (drafts only); true facts only from `profile/`; submit an application only in schedule mode `auto_submit` and after every gate passes, for a client only with `consent_submit_on` in their record too.

## Summary

Haqdar now goes past "you are eligible": it plans, finds the missing document, avoids clashing schemes, looks
ahead, and fights for the money.

**Phase 0: fixes**
- P0.1: the nightly criteria pass no longer overwrites hand-drafted or human criteria (this is why live
  eligibility accuracy had fallen to 54%).
- P0.2: `ssy` (Sukanya Samriddhi) is kept with its official NSI page; myScheme's API no longer returns it.
- P0.3: the README recommends the Supabase transaction pooler (6543).
- P0.4: UI for every existing endpoint: calendar reminder, nearest office, document check, "verdict looks wrong",
  push alerts, saved helper batches, `/admin`.

**Phase 1: hero features**
- F15 Haqdar Plan: a dated week-by-week plan with PDF, `.ics`, WhatsApp share and read aloud.
- F16 Document Unlock Map: ~35 canonical documents (EN/HI/Hinglish aliases) and where to get each.
- F17 Benefit Stacking Optimizer: conflicts (regex, then LLM) and a branch-and-bound best set, with evidence.
- F18 Future Forecast: ages +N years, family members, life events.

**Phase 2: rights and protection**
- F19 Rejection Decoder: text or photo in, then reason, fix steps and re-apply rule.
- F20 Escalation ladder and RTI generator, with legal facts and sources in `backend/data/rti_rules.json`.
- F21 Scam Shield v2: link allowlist, look-alikes, shorteners, red flags, 🟢🟡🔴 verdict, share card, WhatsApp
  auto-check.
- F22 Portal windows: migration file, official-notice seed, home strip, alerts, page-change check.

**Phase 3: reach**
- F23 My Applications: a private tracker in the browser.
- F24 Sahayak mode: voice-first, one question per screen.
- F25 Offline eligibility: TypeScript rule engine with 100% parity with Python (7,020 checks).
- F26 Unclaimed benefits dashboard: groups of 10+ only, plus a PDF village report.

**Phase 4: judging**
- F27 demo personas, F28 landing page, F29 `/impact`, F30 README, demo script and pitch deck.

## Checks

- `pytest -q`: 424 passed, 7 skipped
- Offline eval gate: recall 95%, eligibility 98%, 10/10 trick refusals
- `npm run typecheck`, `npm run build`, `npm run test:engine` (100%)

## Before merging

1. Run the migration `db/migrations/2026-12-19_portal_windows.sql` on the live DB.
2. Run the ingest passes listed in `docs/SPRINT_LOG.md`.
3. Confirm the ₹10 RTI fee, which is marked `verify` in `rti_rules.json`.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

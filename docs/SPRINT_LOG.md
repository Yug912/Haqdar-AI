# Final sprint log

Branch `final-sprint`, 19 Dec 2026. Every phase of the sprint plan is built and committed:

| Commit | What |
| --- | --- |
| `6e52af5` | P0.1–P0.3: protect hand-drafted criteria, keep `ssy`, transaction pooler in the README |
| `54b633a` | P0.4: UI for every existing endpoint |
| `4e3609b` | Phase 1: F15–F18 |
| `48c1145` | Phase 2: F19–F22 |
| `c225e8b` | Phase 3: F23–F26 |
| last commit | Phase 4: F27–F30 and this log |

**Full check (last run):** `pytest -q` gives 424 passed, 7 skipped (Postgres-only tests).
`python -m eval.run_eval --corpus eval/corpus_sample.jsonl --setups 1,2,3,4 --min-recall 0.85` passes (setup 4:
recall 95%, eligibility 98%, 10/10 trick refusals, 0 false refusals). Frontend `npm run typecheck` and
`npm run build` pass (22 routes). `npm run test:engine` reports 7,020/7,020 (100%) parity between the TypeScript
and Python engines.

> **Nothing has been pushed.** This folder came from the ZIP snapshot and had no git remote, so I ran `git init`,
> committed the snapshot as `main` and built `final-sprint` on top of it. Section 4 below shows how to move these
> commits into the real GitHub repository.

---

## Status by feature

| # | Feature | Status | Notes |
| --- | --- | --- | --- |
| P0.1 | Drafted criteria protected | ✅ | `criteria_batch` and `refresh` skip `manual-draft`, `human` and `admin-edit` criteria (`ingest/criteria.py: is_protected`); 5 tests |
| P0.2 | `ssy` kept | ✅ | myScheme's API now returns nothing for `ssy`, so it is listed in `ingest/retained_schemes.json` with the official NSI page and is never marked gone; 6 tests |
| P0.3 | README deploy | ✅ | Transaction pooler (6543) recommended |
| P0.4 | UI for existing endpoints | ✅ | calendar, offices, document check, feedback, push alerts, saved batches, `/admin` |
| F15 | Haqdar Plan | ✅ | `/plan`: PDF, one `.ics`, WhatsApp share, read aloud |
| F16 | Document Unlock Map | ✅ ⚠ | Coverage on the offline sample: 58% of raw strings mapped (64% excluding noise), 80% on the eval schemes, 88% on UP schemes. The **≥ 85% target for the top 300 needs a live run** (command in step 2) |
| F17 | Stacking optimizer | ✅ | Regex pass finds 13 genuine conflicts in the sample; the LLM pass (`--llm`) has **not been run** (needs a Gemini key) |
| F18 | Forecast | ✅ | `/future`: members, years slider, life events |
| F19 | Rejection decoder | ✅ | 17 fixture messages (EN / HI / Hinglish), LLM only as fallback, photo read in memory |
| F20 | Escalation + RTI | ✅ ⚠ | Section 6(1), 6(2), 7(1), 7(5), 19(1), 19(3) and 19(6) were checked against the Act PDF on rti.gov.in. The **₹10 central fee** (RTI Rules 2012) could not be found on an official web page during the sprint, so it is marked `"verify": true` in `backend/data/rti_rules.json`; confirm it before the demo |
| F21 | Scam Shield v2 | ✅ | `/check` stays backwards-compatible; `/check/image`; WhatsApp auto-checks forwards and screenshots |
| F22 | Portal windows | ✅ ⚠ | Migration file only (**not run**). Only NSP has dated rows (official notice: open from 1 Jun 2026, students close 31-12-2026). UP Scholarship dates load by JavaScript and couldn't be read, so they are `null` ("date not announced"), as are the PM-KISAN eKYC row and the 5 state pension portals |
| F23 | My Applications | ✅ | localStorage only, JSON export / import |
| F24 | Sahayak mode | ✅ | 🙋 toggle. Age and income answers by picture are buckets (e.g. "40 to 59" is sent as 50); a spoken number is used exactly |
| F25 | Offline eligibility | ✅ | 100% parity, so no feature flag is needed. Kill switch: `NEXT_PUBLIC_OFFLINE_ENGINE=0` |
| F26 | Dashboard | ✅ | Groups of 10+ only; small groups are pooled or hidden. New optional CSV columns `applied` and `documents` |
| F27 | Demo personas | ✅ | `frontend/data/demo_personas.json` (the root `data/` folder is gitignored) |
| F28 | Landing page | ✅ | Live counters from `/coverage`, big mic, stories, journey strip, "Haqdar also…" (features only) |
| F29 | `/impact` | ✅ | Numbers copied from the README with dates |
| F30 | Docs | ✅ | README (features, endpoints, mermaid, test count), `docs/demo-script.md`, `docs/pitch-deck.md` |

**Not done, or worth knowing:**

- **No browser testing.** The new screens were type-checked and built but not clicked through in a browser.
  Walk through `docs/demo-script.md` once on the deployed app.
- **Nightly job unchanged.** `.github/workflows/daily-refresh.yml` does not yet run `ingest.documents`,
  `ingest.conflicts` or `ingest.portal_windows check`. Add them after the first manual run looks right.
- **Pre-existing alerts noise.** `criteria_batch`'s `set_criteria` bumps `updated_at`, which can trigger "updated
  scheme" alerts. Not changed. The new passes use `set_derived`, which leaves `updated_at` alone.
- **Noisy sample data.** The offline sample's regex criteria are noisy (e.g. a research fellowship shows as
  eligible for Sunita). That is the sample data, not the plan logic; the live drafted and verified criteria fix it.

---

## What I need from Anushka

1. Run the commands in sections 1–3 below, in order, on the live setup.
2. **Env vars** (Vercel, API project):
   - `DATABASE_URL`: switch to the Supabase transaction pooler, `…pooler.supabase.com:6543/postgres`.
   - `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT=mailto:<team address>` for push alerts. Generate them
     with `npx web-push generate-vapid-keys`.
   - `APP_URL=https://haqdar-ai-two.vercel.app` (used in scam "Warn your family" links).
3. **Confirm the ₹10 RTI fee** on an official page and set `"verify": false` in `backend/data/rti_rules.json`.
4. **Portal windows:** read the UP Scholarship schedule on scholarship.up.gov.in, fill in `opens` / `closes`
   (with the notice quoted in `notes`) in `backend/data/portal_windows.json`, then run
   `python -m ingest.portal_windows load` again.
5. **Screenshots** into `docs/screenshots/` (the file names are listed in the README), plus the **demo video**
   following `docs/demo-script.md`.
6. Fill in the ⟨…⟩ items in `docs/pitch-deck.md`: one official statistic with its source, the live eligibility
   number after `apply-drafts`, and the team.

---

## 1. Run the migrations on the live DB

`portal_windows` is the only new table. Every other new piece of data lives inside `criteria` JSON.

```bash
source .venv/bin/activate
psql "$DATABASE_URL" -f db/migrations/2026-12-19_portal_windows.sql
python -m ingest.portal_windows load          # seeds the table from backend/data/portal_windows.json
python -m ingest.portal_windows check         # stores the page hashes (first run: "first" / "unreachable")
```

Until the migration runs, `GET /portal-windows` serves the same seed file, so nothing breaks.

## 2. Run the offline ingest passes

```bash
source .venv/bin/activate
python -m ingest.retained load                # P0.2: puts ssy (Sukanya Samriddhi) back with the official NSI page
python -m ingest.verify apply-drafts          # P0.1: restores the hand-drafted criteria
python -m ingest.documents                    # F16: criteria._documents + coverage report (target ≥ 85% for the top 300)
python -m ingest.conflicts                    # F17: regex pass
GEMINI_API_KEY=… python -m ingest.conflicts --llm --max-calls 100    # F17: LLM pass for the rest (resumable)
LLM_WAIT_ON_LIMIT=1 python -m eval.run_eval --retrieval-only 1,2,3 --answer-sample 30   # live eval
```

Add `--dry-run` to `ingest.documents` or `ingest.conflicts` to see the report without writing anything. Put the
live eval's eligibility number into the README and `docs/pitch-deck.md`.

## 3. Deploy the API and the frontend to Vercel

```bash
# API (repo root, project haqdar-api); set the env vars above first
vercel deploy --prod
curl -s https://haqdar-api.vercel.app/health
curl -s "https://haqdar-api.vercel.app/portal-windows?state=Uttar%20Pradesh" | head -c 400

# Frontend (project haqdar-ai)
cd frontend && vercel deploy --prod && cd ..
```

## 4. Move the commits into GitHub and open the PR

This folder's `main` is the ZIP snapshot, not the GitHub history. Replay the sprint commits on top of the real
`main` from your normal clone of the repository:

```bash
cd <your clone of Haqdar-AI>
git fetch origin
git checkout -b final-sprint origin/main
git remote add sprint ~/Desktop/Haqdar-AI-main
git fetch sprint
git cherry-pick sprint/main..sprint/final-sprint     # replays the sprint commits; resolve any conflicts if origin/main moved on
pytest -q && (cd frontend && npm ci && npm run build)
git push -u origin final-sprint
gh pr create --base main --head final-sprint --title "Final sprint: plan, documents, stacking, forecast, rights, reach (F15-F30)" --body-file docs/pr-body.md
git remote remove sprint
```

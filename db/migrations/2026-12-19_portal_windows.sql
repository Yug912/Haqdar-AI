-- F22 Portal Window Tracker. Run once on the live DB (ask before running):
--   psql "$DATABASE_URL" -f db/migrations/2026-12-19_portal_windows.sql
--   python -m ingest.portal_windows load          # seed rows from backend/data/portal_windows.json
-- Until it runs, GET /portal-windows serves the same seed file straight from the API bundle.
CREATE TABLE IF NOT EXISTS portal_windows (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    key          text NOT NULL UNIQUE,                -- stable id from the seed file, e.g. nsp-csss-fresh-2026
    portal       text NOT NULL,
    title        text,
    state        text NOT NULL DEFAULT 'ALL',         -- 'ALL' for central portals
    scheme_slugs jsonb NOT NULL DEFAULT '[]'::jsonb,
    kind         text NOT NULL CHECK (kind IN ('registration', 'correction', 'renewal', 'ekyc')),
    opens        date,                                -- NULL = not announced (never shown as open)
    closes       date,                                -- NULL with opens set = open, closing date not announced
    source_url   text NOT NULL,                       -- the official notice
    last_checked date,                                -- when a human last read the notice
    notes        text,
    content_hash text,                                -- sha256 of the notice page text (ingest.portal_windows check)
    stale        boolean NOT NULL DEFAULT false,      -- the page changed since a human checked it
    source       text NOT NULL DEFAULT 'seed',
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS portal_windows_state_idx ON portal_windows (state);

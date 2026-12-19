-- Haqdar AI data model (frozen Day 1 contract). Idempotent: safe to run more than once.
-- Embedding dims (768) match gemini-embedding-001 at outputDimensionality=768; change both here and EMBED_DIM if you swap models.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS schemes (
    id                 serial PRIMARY KEY,
    slug               text UNIQUE NOT NULL,
    name               text NOT NULL,
    name_hi            text,
    ministry           text,
    state              text NOT NULL DEFAULT 'ALL',      -- 'ALL' = central scheme
    category           text,
    benefits           text,
    benefits_hi        text,
    documents_required text[] NOT NULL DEFAULT '{}',
    criteria           jsonb NOT NULL DEFAULT '{}'::jsonb,
    verification       text NOT NULL DEFAULT 'auto'  CHECK (verification IN ('verified', 'auto', 'stale')),
    status             text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'inactive')),
    source_url         text,
    pdf_url            text,
    content_hash       text,
    popularity         int NOT NULL DEFAULT 0,               -- ranking signal; never written by refresh
    last_checked       timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now()
);
-- Migrations for databases created before a column existed (no-ops on a fresh database).
ALTER TABLE schemes ADD COLUMN IF NOT EXISTS popularity int NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS scheme_versions (
    id           serial PRIMARY KEY,
    scheme_id    int NOT NULL REFERENCES schemes(id) ON DELETE CASCADE,
    content_hash text,
    raw_text     text,
    criteria     jsonb,
    captured_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chunks (
    id         serial PRIMARY KEY,
    scheme_id  int NOT NULL REFERENCES schemes(id) ON DELETE CASCADE,
    lang       text NOT NULL DEFAULT 'en',               -- en | hi
    section    text NOT NULL,                            -- details | benefits | eligibility | ...
    page       int,
    text       text NOT NULL,
    embedding  vector(768),
    -- 'simple' config: no English stemming, so Devanagari tokens are kept as-is.
    tsv        tsvector GENERATED ALWAYS AS (to_tsvector('simple', coalesce(text, ''))) STORED
);

CREATE TABLE IF NOT EXISTS sessions (
    id         uuid PRIMARY KEY,
    profile    jsonb NOT NULL DEFAULT '{}'::jsonb,
    history    jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS change_log (
    id       serial PRIMARY KEY,
    run_at   timestamptz NOT NULL DEFAULT now(),
    added    int NOT NULL DEFAULT 0,
    updated  int NOT NULL DEFAULT 0,
    inactive int NOT NULL DEFAULT 0,
    details  jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS eval_questions (
    id              serial PRIMARY KEY,
    question        text NOT NULL,
    lang            text NOT NULL,
    profile         jsonb,
    gold_scheme_ids int[] NOT NULL DEFAULT '{}',
    gold_answer     text
);

-- Free self-hosted embeddings (intfloat/multilingual-e5-small, 384 dims) as half-precision vectors:
-- ~770 bytes per chunk, so ~40,000 chunks fit the 500 MB free database. EMBED_PROVIDER=e5 reads this column.
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS embedding_e5 halfvec(384);
CREATE INDEX IF NOT EXISTS chunks_embedding_e5_hnsw ON chunks USING hnsw (embedding_e5 halfvec_cosine_ops);

-- Eligibility tags myScheme itself publishes (gender, caste, occupation, application mode, ...) + listing data.
ALTER TABLE schemes ADD COLUMN IF NOT EXISTS tags jsonb NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE schemes ADD COLUMN IF NOT EXISTS benefit_amount int;     -- rupees per year, when the text states one
-- English eligibility / exclusions / application text, for apply steps and "official rule" evidence
ALTER TABLE schemes ADD COLUMN IF NOT EXISTS sections jsonb NOT NULL DEFAULT '{}'::jsonb;

-- Feature tables. Privacy: no names, phone numbers, Aadhaar or images anywhere below. A WhatsApp subscriber is an
-- HMAC of the number; batches keep the worker's row reference only; profiles hold eligibility fields only.
CREATE TABLE IF NOT EXISTS alerts (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    channel      text NOT NULL CHECK (channel IN ('whatsapp', 'push')),
    endpoint     text NOT NULL,                       -- web-push subscription JSON, or HMAC of the WhatsApp number
    profile      jsonb NOT NULL DEFAULT '{}'::jsonb,
    lang         text NOT NULL DEFAULT 'en',
    created_at   timestamptz NOT NULL DEFAULT now(),
    last_sent_at timestamptz,                         -- at most one message per subscriber per day
    pending      jsonb NOT NULL DEFAULT '[]'::jsonb,  -- WhatsApp: held until the person next messages the bot
    UNIQUE (channel, endpoint)
);

CREATE TABLE IF NOT EXISTS batches (                  -- helper mode; deleted after 30 days
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    label      text,
    rows       jsonb NOT NULL DEFAULT '[]'::jsonb,    -- [{ref, group?, profile}]: a row number, never a name
    results    jsonb NOT NULL DEFAULT '[]'::jsonb,
    totals     jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS batches_created_idx ON batches (created_at);

CREATE TABLE IF NOT EXISTS feedback (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug          text NOT NULL,
    verdict_shown text,
    reason        text,
    profile       jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS feedback_slug_idx ON feedback (slug);

CREATE TABLE IF NOT EXISTS offices (                  -- block offices (LGD) and other public service points
    id         serial PRIMARY KEY,
    lgd_code   text,
    name       text NOT NULL,
    type       text NOT NULL,                         -- block_office | csc | ...
    address    text,
    state      text,
    district   text,
    lat        double precision,
    lng        double precision,
    source     text NOT NULL,                         -- dataset it was loaded from (replaced as a whole)
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS offices_place_idx ON offices (state, district);

-- Indexes: HNSW on embedding, GIN on tsv and criteria, B-tree on state and status.
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_tsv_gin        ON chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS chunks_scheme_idx     ON chunks (scheme_id);
CREATE INDEX IF NOT EXISTS schemes_criteria_gin  ON schemes USING gin (criteria);
CREATE INDEX IF NOT EXISTS schemes_state_idx     ON schemes (state);
CREATE INDEX IF NOT EXISTS schemes_status_idx    ON schemes (status);
CREATE INDEX IF NOT EXISTS schemes_category_idx  ON schemes (category);

-- F22 portal registration / correction windows (also in db/migrations/2026-12-19_portal_windows.sql)
CREATE TABLE IF NOT EXISTS portal_windows (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    key          text NOT NULL UNIQUE,
    portal       text NOT NULL,
    title        text,
    state        text NOT NULL DEFAULT 'ALL',
    scheme_slugs jsonb NOT NULL DEFAULT '[]'::jsonb,
    kind         text NOT NULL CHECK (kind IN ('registration', 'correction', 'renewal', 'ekyc')),
    opens        date,
    closes       date,
    source_url   text NOT NULL,
    last_checked date,
    notes        text,
    content_hash text,
    stale        boolean NOT NULL DEFAULT false,
    source       text NOT NULL DEFAULT 'seed',
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS portal_windows_state_idx ON portal_windows (state);

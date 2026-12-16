CREATE TABLE IF NOT EXISTS tender (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL CHECK (source = 'PLACSP-643'),
    entry_id TEXT NOT NULL,
    updated TEXT NOT NULL,
    status TEXT,
    deadline_at TEXT,
    net_eur_cents INTEGER,
    lighting INTEGER NOT NULL CHECK (lighting IN (0, 1)),
    has_winner INTEGER NOT NULL CHECK (has_winner IN (0, 1)),
    search_text TEXT NOT NULL,
    payload TEXT NOT NULL,
    UNIQUE (source, entry_id)
);

CREATE INDEX IF NOT EXISTS tender_order_idx ON tender (updated DESC, id DESC);
CREATE INDEX IF NOT EXISTS tender_lighting_idx ON tender (lighting, updated DESC, id DESC);
CREATE INDEX IF NOT EXISTS tender_open_idx ON tender (status, deadline_at);
CREATE INDEX IF NOT EXISTS tender_winner_idx ON tender (has_winner, updated DESC);

CREATE TABLE IF NOT EXISTS tender_revision (
    tender_id INTEGER NOT NULL REFERENCES tender (id),
    updated TEXT NOT NULL,
    hash TEXT NOT NULL,
    payload TEXT NOT NULL,
    source_url TEXT NOT NULL,
    retrieved TEXT NOT NULL,
    PRIMARY KEY (tender_id, updated, hash)
);

CREATE TABLE IF NOT EXISTS import_run (
    id INTEGER PRIMARY KEY,
    started TEXT NOT NULL,
    ended TEXT,
    pages INTEGER NOT NULL DEFAULT 0,
    entries INTEGER NOT NULL DEFAULT 0,
    skipped INTEGER NOT NULL DEFAULT 0,
    state TEXT NOT NULL DEFAULT 'running' CHECK (state IN ('running', 'ok', 'error')),
    next_page TEXT,
    error TEXT
);

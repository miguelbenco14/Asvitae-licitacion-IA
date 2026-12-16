CREATE TABLE commercial_opportunity (
    id INTEGER PRIMARY KEY,
    tender_id INTEGER NOT NULL REFERENCES tender (id),
    kind TEXT NOT NULL CHECK (kind IN ('supply', 'bid')),
    company_key TEXT NOT NULL DEFAULT '',
    company TEXT,
    state TEXT NOT NULL CHECK (state IN ('new', 'review', 'contact_pending', 'contacted', 'offered',
                                         'negotiation', 'won', 'lost', 'discarded')),
    owner TEXT NOT NULL DEFAULT '',
    follow_up TEXT,
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    CHECK ((kind = 'bid' AND company_key = '' AND company IS NULL)
           OR (kind = 'supply' AND company_key <> '' AND company IS NOT NULL)),
    UNIQUE (tender_id, kind, company_key)
);

CREATE INDEX commercial_follow_up ON commercial_opportunity (follow_up, state);

CREATE TABLE commercial_activity (
    id INTEGER PRIMARY KEY,
    opportunity_id INTEGER NOT NULL REFERENCES commercial_opportunity (id),
    created TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('state', 'note')),
    value TEXT NOT NULL
);

CREATE INDEX commercial_activity_order ON commercial_activity (opportunity_id, id DESC);

CREATE TABLE commercial_task (
    id INTEGER PRIMARY KEY,
    opportunity_id INTEGER NOT NULL REFERENCES commercial_opportunity (id),
    title TEXT NOT NULL,
    owner TEXT NOT NULL DEFAULT '',
    due TEXT,
    created TEXT NOT NULL,
    completed TEXT
);

CREATE INDEX commercial_task_order ON commercial_task (opportunity_id, completed, due, id);

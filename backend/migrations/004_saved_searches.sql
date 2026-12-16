CREATE TABLE saved_search (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    query TEXT NOT NULL,
    alert_kinds TEXT NOT NULL,
    updated TEXT NOT NULL
);

CREATE TABLE search_alert (
    id INTEGER PRIMARY KEY,
    search_id INTEGER NOT NULL REFERENCES saved_search (id) ON DELETE CASCADE,
    tender_id INTEGER NOT NULL REFERENCES tender (id),
    version TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT,
    created TEXT NOT NULL,
    read_at TEXT,
    UNIQUE (search_id, tender_id, version, kind)
);

CREATE INDEX search_alert_newest ON search_alert (created DESC, id DESC);

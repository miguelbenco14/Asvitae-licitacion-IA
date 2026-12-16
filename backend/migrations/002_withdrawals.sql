CREATE TABLE IF NOT EXISTS tender_withdrawal (
    entry_id TEXT NOT NULL,
    updated TEXT NOT NULL,
    source_url TEXT NOT NULL,
    retrieved TEXT NOT NULL,
    PRIMARY KEY (entry_id, updated)
);

ALTER TABLE import_run ADD COLUMN scope TEXT NOT NULL DEFAULT 'pages' CHECK (scope IN ('pages', 'sample'));

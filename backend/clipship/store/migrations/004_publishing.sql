ALTER TABLE accounts ADD COLUMN status TEXT NOT NULL DEFAULT 'connected';
ALTER TABLE accounts ADD COLUMN extra_json TEXT;
ALTER TABLE publications ADD COLUMN account_id TEXT;
ALTER TABLE publications ADD COLUMN metadata_json TEXT;
ALTER TABLE publications ADD COLUMN upload_session TEXT;
ALTER TABLE publications ADD COLUMN job_id TEXT;
ALTER TABLE publications ADD COLUMN notes TEXT;
CREATE INDEX IF NOT EXISTS idx_publications_project ON publications(project_id);

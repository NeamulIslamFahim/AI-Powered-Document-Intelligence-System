ALTER TABLE processing_jobs ADD COLUMN IF NOT EXISTS available_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS ix_processing_jobs_available_at ON processing_jobs (available_at);

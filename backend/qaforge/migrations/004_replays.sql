ALTER TABLE fixture_jobs ADD COLUMN source_run_id uuid REFERENCES fixture_runs(id);
ALTER TABLE fixture_jobs ADD COLUMN source_state_id text;
ALTER TABLE fixture_jobs ADD COLUMN replay_plan jsonb;
ALTER TABLE fixture_jobs ADD COLUMN replay_result jsonb;
ALTER TABLE fixture_jobs ADD CONSTRAINT fixture_jobs_replay_source CHECK (
    (source_run_id IS NULL AND source_state_id IS NULL AND replay_plan IS NULL AND replay_result IS NULL)
    OR (source_run_id IS NOT NULL AND source_state_id IS NOT NULL AND replay_plan IS NOT NULL)
);

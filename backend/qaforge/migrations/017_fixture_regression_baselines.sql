-- Operator labels are not attested build identities. Never backfill old runs.
ALTER TABLE fixture_suite_runs ADD COLUMN build_ref text
    CHECK (build_ref IS NULL OR build_ref ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$');
CREATE TABLE fixture_regression_baselines (
    suite_id uuid PRIMARY KEY,
    project_id uuid NOT NULL,
    environment_id uuid NOT NULL,
    run_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (project_id,environment_id,run_id,suite_id)
        REFERENCES fixture_suite_runs(project_id,environment_id,id,suite_id)
);

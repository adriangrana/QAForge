-- Immutable references to validated source reports. No arbitrary scripts or network scopes.
ALTER TABLE fixture_runs ADD CONSTRAINT fixture_runs_scoped_identity UNIQUE (project_id,environment_id,id);
CREATE TABLE fixture_saved_tests (
    id uuid PRIMARY KEY CHECK (id <> '00000000-0000-0000-0000-000000000000'),
    project_id uuid NOT NULL,
    environment_id uuid NOT NULL,
    source_run_id uuid NOT NULL,
    source_ref text NOT NULL CHECK (source_ref ~ '^([a-f0-9]{64}|form:[a-z0-9-]{1,32})$'),
    source_report_sha256 text NOT NULL CHECK (source_report_sha256 ~ '^[a-f0-9]{64}$'),
    plan_sha256 text NOT NULL CHECK (plan_sha256 ~ '^[a-f0-9]{64}$'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (source_run_id,source_ref),
    FOREIGN KEY (project_id,environment_id,source_run_id)
        REFERENCES fixture_runs(project_id,environment_id,id)
);
CREATE INDEX fixture_saved_tests_scope ON fixture_saved_tests(project_id,environment_id,created_at DESC,id DESC);

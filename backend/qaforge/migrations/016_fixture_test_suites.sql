-- Immutable bounded suites, atomic execution groups and exact job provenance.
ALTER TABLE fixture_saved_tests ADD CONSTRAINT fixture_saved_tests_scoped_id UNIQUE (project_id,environment_id,id);
ALTER TABLE fixture_jobs ADD CONSTRAINT fixture_jobs_scoped_id UNIQUE (project_id,environment_id,id);
CREATE TABLE fixture_test_suites (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL,
    environment_id uuid NOT NULL,
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (project_id,environment_id,id),
    FOREIGN KEY (project_id,environment_id) REFERENCES fixture_environments(project_id,id)
);
CREATE UNIQUE INDEX fixture_test_suites_name ON fixture_test_suites(project_id,environment_id,lower(name));
CREATE TABLE fixture_suite_members (
    suite_id uuid NOT NULL,
    project_id uuid NOT NULL,
    environment_id uuid NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal BETWEEN 1 AND 10),
    test_id uuid NOT NULL,
    PRIMARY KEY (suite_id,ordinal),
    UNIQUE (suite_id,test_id),
    UNIQUE (suite_id,ordinal,test_id),
    FOREIGN KEY (project_id,environment_id,suite_id) REFERENCES fixture_test_suites(project_id,environment_id,id),
    FOREIGN KEY (project_id,environment_id,test_id) REFERENCES fixture_saved_tests(project_id,environment_id,id)
);
CREATE TABLE fixture_suite_runs (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL,
    environment_id uuid NOT NULL,
    suite_id uuid NOT NULL,
    mode text NOT NULL CHECK (mode IN ('clean','defective')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (project_id,environment_id,id,suite_id),
    FOREIGN KEY (project_id,environment_id,suite_id) REFERENCES fixture_test_suites(project_id,environment_id,id)
);
CREATE INDEX fixture_suite_runs_scope ON fixture_suite_runs(project_id,environment_id,created_at DESC,id DESC);
CREATE TABLE fixture_suite_run_jobs (
    run_id uuid NOT NULL,
    project_id uuid NOT NULL,
    environment_id uuid NOT NULL,
    suite_id uuid NOT NULL,
    ordinal integer NOT NULL,
    test_id uuid NOT NULL,
    job_id uuid NOT NULL UNIQUE,
    PRIMARY KEY (run_id,ordinal),
    FOREIGN KEY (project_id,environment_id,run_id,suite_id) REFERENCES fixture_suite_runs(project_id,environment_id,id,suite_id),
    FOREIGN KEY (suite_id,ordinal,test_id) REFERENCES fixture_suite_members(suite_id,ordinal,test_id),
    FOREIGN KEY (project_id,environment_id,job_id) REFERENCES fixture_jobs(project_id,environment_id,id)
);

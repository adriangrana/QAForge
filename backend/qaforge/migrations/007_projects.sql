CREATE TABLE fixture_projects (
    id uuid PRIMARY KEY,
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
    scope_version text NOT NULL DEFAULT 'http-demo-v1' CHECK (scope_version = 'http-demo-v1'),
    max_actions integer NOT NULL DEFAULT 60 CHECK (max_actions BETWEEN 1 AND 60),
    max_states integer NOT NULL DEFAULT 10 CHECK (max_states BETWEEN 1 AND 10),
    max_requests integer NOT NULL DEFAULT 100 CHECK (max_requests BETWEEN 1 AND 100),
    seconds integer NOT NULL DEFAULT 45 CHECK (seconds BETWEEN 1 AND 45),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE UNIQUE INDEX fixture_projects_name ON fixture_projects (lower(name));
INSERT INTO fixture_projects(id,name) VALUES ('00000000-0000-4000-8000-000000000001','Default fixture');
ALTER TABLE fixture_jobs ADD COLUMN project_id uuid NOT NULL DEFAULT '00000000-0000-4000-8000-000000000001' REFERENCES fixture_projects(id);
ALTER TABLE fixture_runs ADD COLUMN project_id uuid NOT NULL DEFAULT '00000000-0000-4000-8000-000000000001' REFERENCES fixture_projects(id);
CREATE INDEX fixture_jobs_project ON fixture_jobs(project_id,created_at DESC,id DESC);
CREATE INDEX fixture_runs_project ON fixture_runs(project_id,imported_at DESC,id DESC);

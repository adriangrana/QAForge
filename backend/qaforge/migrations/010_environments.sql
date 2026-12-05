-- Immutable fixture environments; project UUID also identifies its default environment.
-- Existing report JSON and report digests are intentionally not rewritten.
CREATE TABLE fixture_environments (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL REFERENCES fixture_projects(id),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
    is_default boolean NOT NULL CHECK (is_default = (id = project_id)),
    scope_version text NOT NULL CHECK (scope_version IN ('http-demo-v1','http-demo-form-v1')),
    max_actions integer NOT NULL CHECK (max_actions BETWEEN 1 AND 60),
    max_states integer NOT NULL CHECK (max_states BETWEEN 1 AND 10),
    max_requests integer NOT NULL CHECK (max_requests BETWEEN 1 AND 100),
    seconds integer NOT NULL CHECK (seconds BETWEEN 1 AND 45),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (project_id,id)
);
CREATE UNIQUE INDEX fixture_environments_name ON fixture_environments(project_id,lower(name));
CREATE UNIQUE INDEX fixture_environments_default ON fixture_environments(project_id) WHERE is_default;
INSERT INTO fixture_environments(id,project_id,name,is_default,scope_version,max_actions,max_states,max_requests,seconds,created_at)
SELECT id,id,'Synthetic fixture',true,scope_version,max_actions,max_states,max_requests,seconds,created_at FROM fixture_projects;

ALTER TABLE fixture_jobs ADD COLUMN environment_id uuid;
UPDATE fixture_jobs SET environment_id=project_id;
ALTER TABLE fixture_jobs ALTER COLUMN environment_id SET NOT NULL;
ALTER TABLE fixture_jobs ADD CONSTRAINT fixture_jobs_environment_fk FOREIGN KEY (project_id,environment_id)
    REFERENCES fixture_environments(project_id,id);
ALTER TABLE fixture_runs ADD COLUMN environment_id uuid;
UPDATE fixture_runs SET environment_id=project_id;
ALTER TABLE fixture_runs ALTER COLUMN environment_id SET NOT NULL;
ALTER TABLE fixture_runs ADD CONSTRAINT fixture_runs_environment_fk FOREIGN KEY (project_id,environment_id)
    REFERENCES fixture_environments(project_id,id);
CREATE INDEX fixture_jobs_environment ON fixture_jobs(project_id,environment_id,created_at DESC,id DESC);
CREATE INDEX fixture_runs_environment ON fixture_runs(project_id,environment_id,imported_at DESC,id DESC);

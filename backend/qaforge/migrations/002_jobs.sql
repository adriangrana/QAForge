CREATE TABLE fixture_jobs (
    id uuid PRIMARY KEY,
    idempotency_key uuid NOT NULL UNIQUE,
    mode text NOT NULL CHECK (mode IN ('clean', 'defective')),
    status text NOT NULL CHECK (status IN ('queued','running','cancelling','completed','cancelled','failed')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    lease_token uuid,
    lease_until timestamptz,
    failure_code text,
    CHECK ((status IN ('running','cancelling')) = (lease_token IS NOT NULL AND lease_until IS NOT NULL))
);
CREATE UNIQUE INDEX fixture_jobs_single_active ON fixture_jobs ((1)) WHERE status IN ('running','cancelling');
CREATE INDEX fixture_jobs_queue ON fixture_jobs (created_at,id) WHERE status = 'queued';
CREATE TABLE fixture_job_events (
    job_id uuid NOT NULL REFERENCES fixture_jobs(id),
    sequence integer NOT NULL,
    status text NOT NULL,
    reason text NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (job_id,sequence)
);

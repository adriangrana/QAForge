CREATE TABLE fixture_job_activity (
    job_id uuid NOT NULL REFERENCES fixture_jobs(id) ON DELETE CASCADE,
    sequence integer NOT NULL CHECK (sequence BETWEEN 1 AND 400),
    payload jsonb NOT NULL,
    received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (job_id,sequence)
);

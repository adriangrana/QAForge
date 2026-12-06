-- A new job kind shares the existing queue, lease, cleanup and events.
-- Historical browser jobs retain their existing fields and no API evidence.
ALTER TABLE fixture_jobs ADD COLUMN job_kind text NOT NULL DEFAULT 'browser'
    CHECK (job_kind IN ('browser','api_json'));
ALTER TABLE fixture_jobs ADD COLUMN api_contract_sha256 text
    CHECK (api_contract_sha256 IS NULL OR api_contract_sha256 ~ '^[a-f0-9]{64}$');
ALTER TABLE fixture_jobs ADD COLUMN api_result jsonb;
ALTER TABLE fixture_jobs ADD COLUMN api_result_sha256 text
    CHECK (api_result_sha256 IS NULL OR api_result_sha256 ~ '^[a-f0-9]{64}$');
ALTER TABLE fixture_jobs ADD CONSTRAINT fixture_jobs_kind_binding CHECK (
    (job_kind='browser' AND api_contract_sha256 IS NULL AND api_result IS NULL AND api_result_sha256 IS NULL)
    OR (job_kind='api_json' AND api_contract_sha256 IS NOT NULL AND source_run_id IS NULL
        AND source_state_id IS NULL AND replay_plan IS NULL AND replay_result IS NULL AND frontier IS NULL
        AND max_actions=3 AND max_states=1 AND max_requests=3 AND seconds=5
        AND ((status='completed' AND api_result IS NOT NULL AND api_result_sha256 IS NOT NULL)
             OR (status<>'completed' AND api_result IS NULL AND api_result_sha256 IS NULL)))
);

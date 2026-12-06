-- Immutable, environment-scoped synthetic OpenAPI subset.
CREATE TABLE fixture_api_contracts (
    id uuid PRIMARY KEY CHECK (id <> '00000000-0000-0000-0000-000000000000'),
    project_id uuid NOT NULL,
    environment_id uuid NOT NULL,
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 80 AND name=btrim(name)),
    contract_sha256 text NOT NULL CHECK (contract_sha256 ~ '^[a-f0-9]{64}$'),
    contract_json text NOT NULL CHECK (octet_length(contract_json) BETWEEN 1 AND 16384),
    operation_count integer NOT NULL CHECK (operation_count BETWEEN 1 AND 3),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (project_id,environment_id) REFERENCES fixture_environments(project_id,id),
    UNIQUE (id,project_id,environment_id,contract_sha256),
    UNIQUE (project_id,environment_id,contract_sha256)
);
CREATE UNIQUE INDEX fixture_api_contracts_name ON fixture_api_contracts(project_id,environment_id,lower(name));
ALTER TABLE fixture_jobs ADD COLUMN api_saved_contract_id uuid;
ALTER TABLE fixture_jobs ADD CONSTRAINT fixture_jobs_saved_api_kind
    CHECK (api_saved_contract_id IS NULL OR job_kind='api_json');
ALTER TABLE fixture_jobs ADD CONSTRAINT fixture_jobs_saved_api_binding
    FOREIGN KEY (api_saved_contract_id,project_id,environment_id,api_contract_sha256)
    REFERENCES fixture_api_contracts(id,project_id,environment_id,contract_sha256);

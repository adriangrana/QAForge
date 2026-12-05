-- Immutable proposed external read configurations and explicit operator approval.
-- No job references or runtime activation. Existing fixture records are unchanged.
CREATE TABLE target_read_policies (
    id uuid PRIMARY KEY CHECK (id <> '00000000-0000-0000-0000-000000000000'),
    project_id uuid NOT NULL,
    environment_id uuid NOT NULL,
    origin text NOT NULL CHECK (length(origin) BETWEEN 9 AND 261),
    paths text[] NOT NULL CHECK (cardinality(paths) BETWEEN 1 AND 100 AND array_ndims(paths)=1 AND array_position(paths,NULL) IS NULL),
    max_requests integer NOT NULL CHECK (max_requests BETWEEN 1 AND 100),
    validity_hours integer NOT NULL CHECK (validity_hours BETWEEN 1 AND 168),
    policy_sha256 text NOT NULL CHECK (policy_sha256 ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    approved_at timestamptz,
    expires_at timestamptz,
    revoked_at timestamptz,
    FOREIGN KEY (project_id,environment_id) REFERENCES fixture_environments(project_id,id),
    CHECK ((approved_at IS NULL AND expires_at IS NULL) OR
           (approved_at IS NOT NULL AND expires_at IS NOT NULL AND
            approved_at >= created_at AND expires_at = approved_at + validity_hours * interval '1 hour')),
    CHECK (revoked_at IS NULL OR (revoked_at >= created_at AND
           (approved_at IS NULL OR revoked_at >= approved_at)))
);
CREATE INDEX target_read_policies_environment ON target_read_policies(project_id,environment_id,created_at DESC,id DESC);

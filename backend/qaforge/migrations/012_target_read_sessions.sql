-- Durable one-session-per-approval admission ledger. No external runtime activation.
ALTER TABLE target_read_policies ADD CONSTRAINT target_read_policy_binding
    UNIQUE (id,project_id,environment_id,policy_sha256);

CREATE TABLE target_read_sessions (
    id uuid PRIMARY KEY CHECK (id <> '00000000-0000-0000-0000-000000000000'),
    project_id uuid NOT NULL,
    environment_id uuid NOT NULL,
    target_id uuid NOT NULL UNIQUE,
    policy_sha256 text NOT NULL,
    max_requests integer NOT NULL CHECK (max_requests BETWEEN 1 AND 100),
    seconds integer NOT NULL CHECK (seconds BETWEEN 1 AND 45),
    requests_used integer NOT NULL DEFAULT 0 CHECK (requests_used BETWEEN 0 AND max_requests),
    created_at timestamptz NOT NULL,
    deadline_at timestamptz NOT NULL,
    closed_at timestamptz,
    close_reason text,
    FOREIGN KEY (target_id,project_id,environment_id,policy_sha256)
        REFERENCES target_read_policies(id,project_id,environment_id,policy_sha256),
    CHECK (deadline_at > created_at AND deadline_at <= created_at + seconds * interval '1 second'),
    CHECK ((closed_at IS NULL AND close_reason IS NULL) OR
           (closed_at IS NOT NULL AND close_reason IS NOT NULL AND
            closed_at >= created_at AND close_reason IN ('completed','failed','cancelled')))
);
CREATE INDEX target_read_sessions_environment ON target_read_sessions(project_id,environment_id,created_at DESC,id DESC);

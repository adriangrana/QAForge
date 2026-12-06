-- Static observations are deliberately separate from confirmed fixture findings.
CREATE TABLE target_static_reports (
    session_id uuid PRIMARY KEY REFERENCES target_read_sessions(id),
    source_kind text NOT NULL CHECK (source_kind = 'controlled_fixture'),
    report_sha256 text NOT NULL CHECK (report_sha256 ~ '^[0-9a-f]{64}$'),
    report jsonb NOT NULL CHECK (jsonb_typeof(report) = 'object'),
    imported_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

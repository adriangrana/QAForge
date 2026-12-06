-- Separate controlled TLS JSON observation evidence. No historical backfill.
CREATE TABLE target_json_reports (
    session_id uuid PRIMARY KEY REFERENCES target_read_sessions(id),
    source_kind text NOT NULL CHECK (source_kind = 'controlled_tls_fixture'),
    launch_manifest text NOT NULL CHECK (octet_length(launch_manifest) BETWEEN 1 AND 65536),
    report_sha256 text NOT NULL CHECK (report_sha256 ~ '^[0-9a-f]{64}$'),
    report jsonb NOT NULL CHECK (jsonb_typeof(report) = 'object'),
    imported_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

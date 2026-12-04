CREATE TABLE IF NOT EXISTS fixture_runs (
    id uuid PRIMARY KEY,
    imported_at timestamptz NOT NULL DEFAULT now(),
    report_sha256 text NOT NULL CHECK (length(report_sha256) = 64),
    defective boolean NOT NULL,
    report jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS fixture_runs_imported_idx
    ON fixture_runs (imported_at DESC, id DESC);

CREATE TABLE fixture_evidence (
    run_id uuid NOT NULL REFERENCES fixture_runs(id) ON DELETE CASCADE,
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    png bytea NOT NULL CHECK (octet_length(png) BETWEEN 8 AND 524288),
    PRIMARY KEY (run_id, sha256)
);

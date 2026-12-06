-- Preserve legacy fixture sessions with NULL; new manifest claims persist exact identity.
ALTER TABLE target_read_sessions
    ADD COLUMN launch_manifest_sha256 text
    CHECK (launch_manifest_sha256 IS NULL OR launch_manifest_sha256 ~ '^[0-9a-f]{64}$');

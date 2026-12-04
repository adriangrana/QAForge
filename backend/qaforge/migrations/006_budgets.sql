ALTER TABLE fixture_jobs ADD COLUMN max_actions integer NOT NULL DEFAULT 60 CHECK (max_actions BETWEEN 1 AND 60);
ALTER TABLE fixture_jobs ADD COLUMN max_states integer NOT NULL DEFAULT 10 CHECK (max_states BETWEEN 1 AND 10);
ALTER TABLE fixture_jobs ADD COLUMN max_requests integer NOT NULL DEFAULT 100 CHECK (max_requests BETWEEN 1 AND 100);
ALTER TABLE fixture_jobs ADD COLUMN seconds integer NOT NULL DEFAULT 45 CHECK (seconds BETWEEN 1 AND 45);

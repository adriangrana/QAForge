ALTER TABLE fixture_projects DROP CONSTRAINT fixture_projects_scope_version_check;
ALTER TABLE fixture_projects ADD CONSTRAINT fixture_projects_scope_version_check
    CHECK (scope_version IN ('http-demo-v1','http-demo-form-v1'));

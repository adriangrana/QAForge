# Shared trusted host helpers for logical M1 backups. No credentials in manifests.
function Invoke-QAForgeDocker {
    $result = & docker.exe @args
    if ($LASTEXITCODE -ne 0) { throw "Docker backup operation failed (exit $LASTEXITCODE)" }
    return $result
}

function Get-QAForgeFingerprintTables([int]$SchemaVersion = 20) {
    $tables = @('qaforge_migrations','fixture_projects','fixture_runs','fixture_evidence',
                'fixture_jobs','fixture_job_events','fixture_job_activity')
    if ($SchemaVersion -notin @(9,10,11,12,13,14,15,16,17,18,19,20)) { throw 'Unsupported fingerprint schema version' }
    if ($SchemaVersion -ge 10) { $tables += 'fixture_environments' }
    if ($SchemaVersion -ge 11) { $tables += 'target_read_policies' }
    if ($SchemaVersion -ge 12) { $tables += 'target_read_sessions' }
    if ($SchemaVersion -ge 13) { $tables += 'target_static_reports' }
    if ($SchemaVersion -ge 15) { $tables += 'fixture_saved_tests' }
    if ($SchemaVersion -ge 16) { $tables += @('fixture_test_suites','fixture_suite_members','fixture_suite_runs','fixture_suite_run_jobs') }
    if ($SchemaVersion -ge 17) { $tables += 'fixture_regression_baselines' }
    if ($SchemaVersion -ge 19) { $tables += 'fixture_api_contracts' }
    if ($SchemaVersion -ge 20) { $tables += 'target_json_reports' }
    return $tables
}

function Get-QAForgeDatabaseSchemaVersion([string]$Container) {
    if ($Container -cnotmatch '^[a-f0-9]{64}$') { throw 'Expected immutable database container ID' }
    $version = ((Invoke-QAForgeDocker exec $Container psql -X -qAt -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c "SELECT string_agg(version::text,',' ORDER BY version) FROM qaforge_migrations;") -join '').Trim()
    switch -CaseSensitive ($version) {
        '1,2,3,4,5,6,7,8,9' { return 9 }
        '1,2,3,4,5,6,7,8,9,10' { return 10 }
        '1,2,3,4,5,6,7,8,9,10,11' { return 11 }
        '1,2,3,4,5,6,7,8,9,10,11,12' { return 12 }
        '1,2,3,4,5,6,7,8,9,10,11,12,13' { return 13 }
        '1,2,3,4,5,6,7,8,9,10,11,12,13,14' { return 14 }
        '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15' { return 15 }
        '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16' { return 16 }
        '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17' { return 17 }
        '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18' { return 18 }
        '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19' { return 19 }
        '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20' { return 20 }
        default { throw 'Unexpected database schema version' }
    }
}

function ConvertFrom-QAForgeFingerprintJson([string]$Json, [int]$SchemaVersion = 20) {
    $tables = @(Get-QAForgeFingerprintTables $SchemaVersion)
    try {
        # Windows PowerShell 5.1 emits a JSON array as one pipeline object,
        # whereas PowerShell 7 normally enumerates it. Assign first, then
        # enumerate the parsed array, not the ConvertFrom-Json pipeline.
        $parsed = ConvertFrom-Json -InputObject $Json -ErrorAction Stop
    } catch {
        throw 'Invalid database fingerprint: JSON parsing failed'
    }
    $items = @($parsed)
    if ($items.Count -ne $tables.Count) {
        throw "Invalid database fingerprint: expected $($tables.Count) tables, got $($items.Count)"
    }
    $seen = @()
    foreach ($item in $items) {
        if ($null -eq $item -or $item.name -cnotin $tables -or $item.name -cin $seen) {
            throw 'Invalid database fingerprint: unknown or duplicate table'
        }
        if ($item.sha256 -isnot [string] -or $item.sha256 -cnotmatch '^[a-f0-9]{64}$') {
            throw 'Invalid database fingerprint: malformed SHA-256'
        }
        if (($item.rows -isnot [int] -and $item.rows -isnot [long]) -or $item.rows -lt 0) {
            throw 'Invalid database fingerprint: invalid row count'
        }
        $seen += $item.name
    }
    return $items
}

function Get-QAForgeDatabaseFingerprint([string]$Container, [int]$SchemaVersion = 0) {
    if ($Container -cnotmatch '^[a-f0-9]{64}$') { throw 'Expected immutable database container ID' }
    # Fixed trusted table names. Hash each complete row, then the sorted row
    # hashes; include empty tables. No raw report, PNG or lease values printed.
    $actualVersion = Get-QAForgeDatabaseSchemaVersion $Container
    if ($SchemaVersion -eq 0) { $SchemaVersion = $actualVersion }
    if ($SchemaVersion -ne $actualVersion) { throw 'Database schema differs from requested fingerprint version' }
    $tables = @(Get-QAForgeFingerprintTables $SchemaVersion)
    $actualTables = @(Invoke-QAForgeDocker exec $Container psql -X -qAt -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename;")
    if (($actualTables -join ',') -cne (($tables | Sort-Object) -join ',')) { throw 'Unexpected database table set' }
    $parts = @()
    foreach ($table in $tables) {
        $parts += "SELECT '$table' AS name, count(*) AS rows, encode(sha256(convert_to(coalesce(string_agg(h,'' ORDER BY h),''),'UTF8')),'hex') AS sha256 FROM (SELECT encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex') AS h FROM public.$table t) hashes"
    }
    $sql = "SET TIME ZONE 'UTC'; SET bytea_output='hex'; SELECT jsonb_agg(to_jsonb(s) ORDER BY name) FROM ($($parts -join ' UNION ALL ')) s;"
    $raw = Invoke-QAForgeDocker exec $Container psql -X -qAt -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c $sql
    return (ConvertFrom-QAForgeFingerprintJson ($raw -join '') $SchemaVersion)
}

function Get-QAForgeFingerprintJson($Items, [int]$SchemaVersion = 20) {
    # Never sort mixed OrderedDictionary / PSCustomObject inputs by an
    # adapted property. Normalize both representations in fixed schema order.
    $tables = @(Get-QAForgeFingerprintTables $SchemaVersion)
    $inputRows = @($Items)
    if ($inputRows.Count -ne $tables.Count) {
        throw 'Invalid fingerprint comparison: unexpected table count'
    }
    $normalized = @(
        foreach ($table in $tables) {
            $matches = @($inputRows | Where-Object { $_.name -ceq $table })
            if ($matches.Count -ne 1) {
                throw 'Invalid fingerprint comparison: missing or duplicate table'
            }
            $row = $matches[0]
            if ($row.sha256 -isnot [string] -or $row.sha256 -cnotmatch '^[a-f0-9]{64}$' -or
                ($row.rows -isnot [int] -and $row.rows -isnot [long]) -or $row.rows -lt 0) {
                throw 'Invalid fingerprint comparison: invalid row count or hash'
            }
            [pscustomobject][ordered]@{name=$table;rows=[long]$row.rows;sha256=[string]$row.sha256}
        }
    )
    return (ConvertTo-Json -InputObject $normalized -Depth 4 -Compress)
}

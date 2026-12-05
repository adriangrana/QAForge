# Shared trusted host helpers for logical M1 backups. No credentials in manifests.
function Invoke-QAForgeDocker {
    $result = & docker.exe @args
    if ($LASTEXITCODE -ne 0) { throw "Docker backup operation failed (exit $LASTEXITCODE)" }
    return $result
}

function Get-QAForgeFingerprintTables {
    $tables = @('qaforge_migrations','fixture_projects','fixture_runs','fixture_evidence',
                'fixture_jobs','fixture_job_events','fixture_job_activity')
    return $tables
}

function ConvertFrom-QAForgeFingerprintJson([string]$Json) {
    $tables = @(Get-QAForgeFingerprintTables)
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

function Get-QAForgeDatabaseFingerprint([string]$Container) {
    if ($Container -cnotmatch '^[a-f0-9]{64}$') { throw 'Expected immutable database container ID' }
    # Fixed trusted table names. Hash each complete row, then the sorted row
    # hashes; include empty tables. No raw report, PNG or lease values printed.
    $tables = @(Get-QAForgeFingerprintTables)
    $parts = @()
    foreach ($table in $tables) {
        $parts += "SELECT '$table' AS name, count(*) AS rows, encode(sha256(convert_to(coalesce(string_agg(h,'' ORDER BY h),''),'UTF8')),'hex') AS sha256 FROM (SELECT encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex') AS h FROM public.$table t) hashes"
    }
    $sql = "SET TIME ZONE 'UTC'; SET bytea_output='hex'; SELECT jsonb_agg(to_jsonb(s) ORDER BY name) FROM ($($parts -join ' UNION ALL ')) s;"
    $raw = Invoke-QAForgeDocker exec $Container psql -X -qAt -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c $sql
    return (ConvertFrom-QAForgeFingerprintJson ($raw -join ''))
}

function Get-QAForgeFingerprintJson($Items) {
    return (ConvertTo-Json -InputObject @($Items | Sort-Object name | ForEach-Object {
        [ordered]@{name=[string]$_.name;rows=[long]$_.rows;sha256=[string]$_.sha256}
    }) -Depth 4 -Compress)
}

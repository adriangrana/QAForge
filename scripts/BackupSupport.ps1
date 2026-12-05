# Shared trusted host helpers for logical M1 backups. No credentials in manifests.
function Invoke-QAForgeDocker {
    $result = & docker.exe @args
    if ($LASTEXITCODE -ne 0) { throw "Docker backup operation failed (exit $LASTEXITCODE)" }
    return $result
}

function Get-QAForgeDatabaseFingerprint([string]$Container) {
    if ($Container -cnotmatch '^[a-f0-9]{64}$') { throw 'Expected immutable database container ID' }
    # Fixed trusted table names. Hash each complete row, then the sorted row
    # hashes; include empty tables. No raw report, PNG or lease values printed.
    $tables = @('qaforge_migrations','fixture_projects','fixture_runs','fixture_evidence',
                'fixture_jobs','fixture_job_events','fixture_job_activity')
    $parts = @()
    foreach ($table in $tables) {
        $parts += "SELECT '$table' AS name, count(*) AS rows, encode(sha256(convert_to(coalesce(string_agg(h,'' ORDER BY h),''),'UTF8')),'hex') AS sha256 FROM (SELECT encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex') AS h FROM public.$table t) hashes"
    }
    $sql = "SET TIME ZONE 'UTC'; SET bytea_output='hex'; SELECT jsonb_agg(to_jsonb(s) ORDER BY name) FROM ($($parts -join ' UNION ALL ')) s;"
    $raw = Invoke-QAForgeDocker exec $Container psql -X -qAt -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c $sql
    $items = @(($raw -join '') | ConvertFrom-Json)
    if ($items.Count -ne $tables.Count -or @($items | Where-Object { $_.name -cnotin $tables -or $_.sha256 -cnotmatch '^[a-f0-9]{64}$' -or $_.rows -lt 0 }).Count) {
        throw 'Invalid database fingerprint'
    }
    return $items
}

function Get-QAForgeFingerprintJson($Items) {
    return (ConvertTo-Json -InputObject @($Items | Sort-Object name | ForEach-Object {
        [ordered]@{name=[string]$_.name;rows=[long]$_.rows;sha256=[string]$_.sha256}
    }) -Depth 4 -Compress)
}

# Restore the local schema-11 backup into a NEW isolated temporary PostgreSQL
# instance; run the exact checkout's real FastAPI startup/migration there.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Folder)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
. (Join-Path $PSScriptRoot 'LocalUpgradeSupport.ps1')
$repo = Split-Path -Parent $PSScriptRoot
$backup = Read-QAForgeUpgradeBackup $Folder
$proofPath = Join-Path $backup.root 'upgrade-verification.json'
$nonce = [guid]::NewGuid().ToString('N')
$dbName = "qaforge-upgrade-db-$nonce"
$apiName = "qaforge-upgrade-api-$nonce"
$db = $null
$api = $null
$image = "qaforge-upgrade:$nonce"
$envNames = @('POSTGRES_PASSWORD','QAFORGE_DB_HOST','QAFORGE_DB_NAME','QAFORGE_DB_USER','QAFORGE_DB_PASSWORD','QAFORGE_API_TOKEN')
$previous = @{}
foreach ($key in $envNames) { $previous[$key] = [Environment]::GetEnvironmentVariable($key,'Process') }
Push-Location $repo
try {
    $commit = Get-QAForgeCleanCommit
    if ((Get-QAForgeCodeSchema) -ne 20) { throw 'Expected schema-20 candidate' }
    if (Test-Path -LiteralPath $proofPath) { Remove-Item -LiteralPath $proofPath -Force }
    Invoke-QAForgeDocker build -f infra/Dockerfile.m1-api -t $image . | Out-Host
    $env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    $db = ((Invoke-QAForgeDocker run -d --name $dbName --pull never --network none --memory 1g --pids-limit 128 -e POSTGRES_PASSWORD -e POSTGRES_USER=qaforge -e POSTGRES_DB=qaforge $backup.manifest.postgres_image_id) -join '').Trim()
    if ($db -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid isolated database identity' }
    $ready = $false
    $deadline = [DateTime]::UtcNow.AddSeconds(60)
    do {
        & docker.exe exec $db pg_isready -q -h 127.0.0.1 -U qaforge -d qaforge
        if ($LASTEXITCODE -eq 0) { $ready=$true; break }
        Start-Sleep -Milliseconds 500
    } while ([DateTime]::UtcNow -lt $deadline)
    if (-not $ready) { throw 'Rehearsal database not ready' }
    $empty = ((Invoke-QAForgeDocker exec $db psql -X -qAt -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c "SELECT count(*) FROM pg_tables WHERE schemaname='public'") -join '').Trim()
    if ($empty -cne '0') { throw 'Rehearsal database not empty' }
    Invoke-QAForgeDocker cp $backup.archive "$($db):/tmp/upgrade.dump" | Out-Null
    Invoke-QAForgeDocker exec $db pg_restore --exit-on-error --single-transaction --no-owner --no-acl -U qaforge -d qaforge /tmp/upgrade.dump | Out-Null
    $before = @(Get-QAForgeDatabaseFingerprint $db 11)
    if ((Get-QAForgeFingerprintJson $before 11) -cne (Get-QAForgeFingerprintJson $backup.manifest.tables 11)) { throw 'Restored schema-11 fingerprint differs' }
    Write-Host 'PASS: original backup restored with exact schema-11 fingerprints'
    $env:QAFORGE_DB_HOST = '127.0.0.1'
    $env:QAFORGE_DB_NAME = 'qaforge'
    $env:QAFORGE_DB_USER = 'qaforge'
    $env:QAFORGE_DB_PASSWORD = $env:POSTGRES_PASSWORD
    $env:QAFORGE_API_TOKEN = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    # Docker owns the retry loop: failed readiness probes never emit a
    # native stderr exception in Windows PowerShell 5.1.
    $apiArgs = @('--network',"container:$db",'--cap-drop','ALL','--security-opt','no-new-privileges','--memory','512m','--pids-limit','128',
        '--health-cmd','python -m qaforge.local_health','--health-interval','2s','--health-timeout','4s','--health-retries','20',
        '-e','QAFORGE_DB_HOST','-e','QAFORGE_DB_NAME','-e','QAFORGE_DB_USER','-e','QAFORGE_DB_PASSWORD','-e','QAFORGE_API_TOKEN')
    $api = ((Invoke-QAForgeDocker run -d --name $apiName --pull never @apiArgs $image) -join '').Trim()
    if ($api -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid rehearsal API identity' }
    $ready = $false
    $deadline = [DateTime]::UtcNow.AddSeconds(60)
    do {
        $state = ((Invoke-QAForgeDocker inspect --format '{{.State.Status}} {{.State.Health.Status}}' $api) -join '').Trim()
        if ($state -ceq 'running healthy') { $ready=$true; break }
        if ($state -cnotin @('running starting','running unhealthy')) { break }
        if ($state -ceq 'running unhealthy') { break }
        Start-Sleep -Milliseconds 500
    } while ([DateTime]::UtcNow -lt $deadline)
    if (-not $ready) {
        # Uvicorn writes normal diagnostics to stderr. Do not mask the
        # actual startup error with PowerShell's NativeCommandError.
        $savedPreference = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            & docker.exe logs --tail 100 $api 2>&1 | Out-Host
            & docker.exe inspect --format '{{json .State.Health}}' $api | Out-Host
        } finally { $ErrorActionPreference = $savedPreference }
        throw "Rehearsal API not healthy (last state: $state)"
    }
    Write-Host 'PASS: exact candidate FastAPI startup and migrations completed'
    Invoke-QAForgeDocker stop $api | Out-Null
    $after = @(Get-QAForgeDatabaseFingerprint $db 20)
    # Migration 018/019 only add the documented default/NULL job columns;
    # all other old data tables must retain their exact row fingerprints.
    $badJobs = ((Invoke-QAForgeDocker exec $db psql -X -qAt -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c "SELECT count(*) FROM fixture_jobs WHERE job_kind IS DISTINCT FROM 'browser' OR api_contract_sha256 IS NOT NULL OR api_result IS NOT NULL OR api_result_sha256 IS NOT NULL OR api_saved_contract_id IS NOT NULL") -join '').Trim()
    if ($badJobs -cne '0') { throw 'Historical jobs gained unexpected API evidence' }
    $jobSql = "SET TIME ZONE 'UTC'; SET bytea_output='hex'; SELECT count(*)::text || ':' || encode(sha256(convert_to(coalesce(string_agg(h,'' ORDER BY h),''),'UTF8')),'hex') FROM (SELECT encode(sha256(convert_to((to_jsonb(t)-'job_kind'-'api_contract_sha256'-'api_result'-'api_result_sha256'-'api_saved_contract_id')::text,'UTF8')),'hex') AS h FROM fixture_jobs t) hashes;"
    $projected = ((Invoke-QAForgeDocker exec $db psql -X -qAt -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c $jobSql) -join '').Trim()
    $oldJobs = @($before | Where-Object name -ceq 'fixture_jobs')[0]
    if ($projected -cne "$($oldJobs.rows):$($oldJobs.sha256)") { throw 'Historical job fingerprint changed' }
    foreach ($row in $before) {
        if ($row.name -cin @('qaforge_migrations','fixture_jobs')) { continue }
        $match = @($after | Where-Object name -ceq $row.name)
        if ($match.Count -ne 1 -or $match[0].rows -ne $row.rows -or $match[0].sha256 -cne $row.sha256) { throw "Historical table changed: $($row.name)" }
    }
    foreach ($row in $after) {
        if ($row.name -cnotin @($before | ForEach-Object name) -and $row.rows -ne 0) { throw "Unexpected new historical evidence: $($row.name)" }
    }
    $versions = @($after | Where-Object name -ceq 'qaforge_migrations')[0]
    if ($versions.rows -ne 20 -or $after.Count -ne 19) { throw 'Unexpected schema-20 structure' }
    Write-Host 'PASS: all original data preserved; only documented columns and empty tables added'
    if ((Get-QAForgeCleanCommit) -cne $commit) { throw 'Checkout changed during rehearsal' }
    $result = [ordered]@{schema='qaforge-local-upgrade-v1';archive_sha256=$backup.manifest.sha256;commit=$commit;
        from_schema=11;to_schema=20;verified=$true;original_tables=$before;upgraded_tables=$after}
} finally {
    try {
        # Only names generated for this invocation; no Compose project or original mounts.
        foreach ($name in @($apiName,$dbName)) {
            $found = ((Invoke-QAForgeDocker ps -a --no-trunc --filter "name=^/$name$" --format '{{.ID}}') -join '').Trim()
            if ($found) {
                if ($found -cnotmatch '^[a-f0-9]{64}$') { throw 'Unexpected rehearsal cleanup identity' }
                Invoke-QAForgeDocker rm -f -v $found | Out-Null
            }
            if (((Invoke-QAForgeDocker ps -a --filter "name=^/$name$" --format '{{.ID}}') -join '').Trim()) { throw 'Rehearsal cleanup not verified' }
        }
        # Image removal is optional; do not let an absent image hide the
        # original failure on Windows PowerShell 5.1.
        $savedPreference = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            & docker.exe image rm $image 2>&1 | Out-Null
        } finally { $ErrorActionPreference = $savedPreference }
    } finally {
        foreach ($key in $envNames) { [Environment]::SetEnvironmentVariable($key,$previous[$key],'Process') }
        Pop-Location
    }
}
$result['container_removed'] = $true
$result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $proofPath -Encoding UTF8
Write-Host 'PASS: isolated upgrade rehearsal and cleanup verified'
[pscustomobject]$result

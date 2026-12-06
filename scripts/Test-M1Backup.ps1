# Verify a trusted backup in a NEW isolated temporary PostgreSQL container.
# No restore to an existing database; no host ports, source mounts or source edits.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Folder)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
. (Join-Path $PSScriptRoot 'BackupSupport.ps1')
$root = (Get-Item -LiteralPath $Folder).FullName
$manifest = Get-Content -Raw -LiteralPath (Join-Path $root 'manifest.json') | ConvertFrom-Json
$schemaVersion = switch -CaseSensitive ($manifest.schema) {
    'qaforge-m1-backup-v1' { 9 }
    'qaforge-m2-backup-v2' { 10 }
    'qaforge-m2-backup-v3' { 11 }
    'qaforge-m2-backup-v4' { 12 }
    'qaforge-m2-backup-v5' { 13 }
    'qaforge-m2-backup-v6' { 14 }
    'qaforge-m2-backup-v7' { 15 }
    'qaforge-m2-backup-v8' { 16 }
    'qaforge-m2-backup-v9' { 17 }
    'qaforge-m2-backup-v10' { 18 }
    'qaforge-m2-backup-v11' { 19 }
    'qaforge-m2-backup-v12' { 20 }
    default { throw 'Invalid backup manifest' }
}
if ($manifest.archive -cne 'database.dump' -or
    $manifest.postgres_image_id -cnotmatch '^sha256:[a-f0-9]{64}$' -or $manifest.sha256 -cnotmatch '^[a-f0-9]{64}$' -or
    @($manifest.tables).Count -ne @(Get-QAForgeFingerprintTables $schemaVersion).Count) { throw 'Invalid backup manifest' }
$expectedFingerprint = Get-QAForgeFingerprintJson $manifest.tables $schemaVersion
$archive = Join-Path $root 'database.dump'
if ((Get-Item -LiteralPath $archive).Length -ne $manifest.bytes -or
    (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ine $manifest.sha256) {
    throw 'Backup archive integrity mismatch; restore refused'
}
$name = 'qaforge-backup-verify-' + [guid]::NewGuid().ToString('N')
$id = $null
$previousPassword = $env:POSTGRES_PASSWORD
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
try {
    $id = ((Invoke-QAForgeDocker run -d --name $name --pull never --network none --memory 1g --pids-limit 128 -e POSTGRES_PASSWORD -e POSTGRES_USER=qaforge -e POSTGRES_DB=qaforge $manifest.postgres_image_id) -join '').Trim()
    if ($id -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid verification container identity' }
    $ready = $false
    $deadline = [DateTime]::UtcNow.AddSeconds(60)
    do {
        & docker.exe exec $id pg_isready -q -h 127.0.0.1 -U qaforge -d qaforge
        if ($LASTEXITCODE -eq 0) { $ready = $true; break }
        Start-Sleep -Milliseconds 500
    } while ([DateTime]::UtcNow -lt $deadline)
    if (-not $ready) { throw 'Fresh PostgreSQL verification container not ready' }
    $empty = ((Invoke-QAForgeDocker exec $id psql -X -qAt -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c "SELECT count(*) FROM pg_tables WHERE schemaname='public';") -join '').Trim()
    if ($empty -cne '0') { throw 'Verification database is not empty' }
    Invoke-QAForgeDocker cp $archive "$($id):/tmp/verify.dump" | Out-Null
    Invoke-QAForgeDocker exec $id pg_restore --exit-on-error --single-transaction --no-owner --no-acl -U qaforge -d qaforge /tmp/verify.dump | Out-Null
    $restored = @(Get-QAForgeDatabaseFingerprint $id $schemaVersion)
    if ((Get-QAForgeFingerprintJson $restored $schemaVersion) -cne $expectedFingerprint) {
        throw 'Restored database differs from backup fingerprint'
    }
    $version = (1..$schemaVersion) -join ','
    $resultSchema = switch ($schemaVersion) { 9 { 'qaforge-m1-backup-verification-v1' } 10 { 'qaforge-m2-backup-verification-v2' } 11 { 'qaforge-m2-backup-verification-v3' } 12 { 'qaforge-m2-backup-verification-v4' } 13 { 'qaforge-m2-backup-verification-v5' } 14 { 'qaforge-m2-backup-verification-v6' } 15 { 'qaforge-m2-backup-verification-v7' } 16 { 'qaforge-m2-backup-verification-v8' } 17 { 'qaforge-m2-backup-verification-v9' } 18 { 'qaforge-m2-backup-verification-v10' } 19 { 'qaforge-m2-backup-verification-v11' } 20 { 'qaforge-m2-backup-verification-v12' } }
    $result = [ordered]@{schema=$resultSchema;archive_sha256=$manifest.sha256;schema_versions=$version;tables=$restored;verified=$true}
}
finally {
    $env:POSTGRES_PASSWORD = $previousPassword
    # Unique name chosen by this invocation, never an existing workspace name.
    if ($id -cmatch '^[a-f0-9]{64}$') {
        Invoke-QAForgeDocker rm -f -v $id | Out-Null
    } else {
        $left = & docker.exe ps -a --filter "name=^/$name$" --format '{{.ID}}'
        if ($LASTEXITCODE -ne 0) { throw 'Unable to verify restore container cleanup' }
        if (($left -join '').Trim()) { Invoke-QAForgeDocker rm -f -v $name | Out-Null }
    }
    $remaining = Invoke-QAForgeDocker ps -a --filter "name=^/$name$" --format '{{.ID}}'
    if (($remaining -join '').Trim()) { throw 'Restore container cleanup not verified' }
}
$result['container_removed'] = $true
[pscustomobject]$result

# Offline logical backup of a quiescent M1 workspace. Never stops services itself.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Project,
    [Parameter(Mandatory=$true)][string]$BackupRoot
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
. (Join-Path $PSScriptRoot 'DispatcherLock.ps1')
. (Join-Path $PSScriptRoot 'BackupSupport.ps1')
$compose = @('compose','-f','compose.m1.yaml','-p',$Project)
$mutex = New-QAForgeDispatcherMutex $Project
$owned = $false
$db = $null
$remote = $null
try {
    try { $owned = $mutex.WaitOne(0) }
    catch [System.Threading.AbandonedMutexException] { $owned = $true }
    if (-not $owned) { throw 'Dispatcher busy; backup refused' }
    $api = Invoke-QAForgeDocker @compose ps --status running -q api
    if (($api -join '').Trim()) { throw 'Stop the API and dispatcher before backup; database must stay running' }
    $db = ((Invoke-QAForgeDocker @compose ps --status running -q db) -join '').Trim()
    if ($db -cnotmatch '^[a-f0-9]{64}$') { throw 'Expected one running database container' }
    $unsafe = ((Invoke-QAForgeDocker exec $db psql -X -qAt -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c "SELECT count(*) FROM fixture_jobs WHERE status IN ('queued','running','cancelling') OR failure_code='lease_expired';") -join '').Trim()
    if ($unsafe -cne '0') { throw 'Backup requires a drained queue and reconciled leases' }
    $image = ((Invoke-QAForgeDocker inspect --format '{{.Image}}' $db) -join '').Trim()
    if ($image -cnotmatch '^sha256:[a-f0-9]{64}$') { throw 'Unexpected database image identity' }
    $schemaVersion = Get-QAForgeDatabaseSchemaVersion $db
    if ($schemaVersion -ge 12) {
        $openTargets = ((Invoke-QAForgeDocker exec $db psql -X -qAt -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c "SELECT count(*) FROM target_read_sessions WHERE closed_at IS NULL;") -join '').Trim()
        if ($openTargets -cne '0') { throw 'Backup requires all target sessions to be terminal and host cleanup reconciled' }
    }
    $before = @(Get-QAForgeDatabaseFingerprint $db $schemaVersion)
    $nonce = [guid]::NewGuid().ToString('N')
    $root = Join-Path ([IO.Path]::GetFullPath($BackupRoot)) "m1-backup-$nonce"
    New-Item -ItemType Directory -Path $root -Force | Out-Null
    $remote = "/tmp/qaforge-backup-$nonce.dump"
    $archive = Join-Path $root 'database.dump'
    Invoke-QAForgeDocker exec $db pg_dump -U qaforge -d qaforge --format=custom --no-owner --no-acl --file=$remote | Out-Null
    Invoke-QAForgeDocker exec $db pg_restore --list $remote | Out-Null
    Invoke-QAForgeDocker cp "$($db):$remote" $archive | Out-Null
    $after = @(Get-QAForgeDatabaseFingerprint $db $schemaVersion)
    if ((Get-QAForgeFingerprintJson $before $schemaVersion) -cne (Get-QAForgeFingerprintJson $after $schemaVersion)) {
        throw 'Database changed during backup; no verified manifest produced'
    }
    $size = (Get-Item -LiteralPath $archive).Length
    if ($size -le 0) { throw 'Empty backup archive' }
    $manifest = [ordered]@{
        schema= $(switch ($schemaVersion) { 9 { 'qaforge-m1-backup-v1' } 10 { 'qaforge-m2-backup-v2' } 11 { 'qaforge-m2-backup-v3' } 12 { 'qaforge-m2-backup-v4' } 13 { 'qaforge-m2-backup-v5' } 14 { 'qaforge-m2-backup-v6' } 15 { 'qaforge-m2-backup-v7' } 16 { 'qaforge-m2-backup-v8' } 17 { 'qaforge-m2-backup-v9' } 18 { 'qaforge-m2-backup-v10' } 19 { 'qaforge-m2-backup-v11' } 20 { 'qaforge-m2-backup-v12' } })
        project=$Project
        created_utc=[DateTime]::UtcNow.ToString('o')
        postgres_image_id=$image
        archive='database.dump'
        bytes=$size
        sha256=(Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
        tables=$before
    }
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $root 'manifest.json') -Encoding UTF8
    [pscustomobject]@{folder=$root;archive=$archive;sha256=$manifest.sha256;bytes=$size}
}
finally {
    if ($remote -and $db) {
        & docker.exe exec $db rm -f $remote | Out-Null
        if ($LASTEXITCODE -ne 0) { Write-Warning 'Temporary database backup cleanup failed; inspect source container' }
    }
    if ($owned) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}

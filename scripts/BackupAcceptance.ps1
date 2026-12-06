# Shared real backup acceptance. Call only with a fresh disposable test project.
# Caller supplies Docker and Check functions; no assertion is skipped in full mode.
function Invoke-M1BackupAcceptance {
    param([string]$Project,[string]$Root,[guid]$RunId,[string]$Base,[hashtable]$Headers)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') {
        throw 'Backup acceptance requires a disposable test project'
    }
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $retentionId = $RunId.ToString()
    $originalDetail = Invoke-RestMethod -Uri "$base/runs/$retentionId" -Headers $headers -TimeoutSec 10
    # Seed and exercise durable session accounting before checking schema-20 archive integrity.
    $targetBase = "$base/projects/$($originalDetail.project_id)/environments/$($originalDetail.environment_id)/targets"
    $targetHeaders = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $target = Invoke-RestMethod -Method Post -Uri $targetBase -Headers $targetHeaders -ContentType 'application/json' -Body '{"origin":"https://example.com","paths":["/catalog"],"max_requests":3,"validity_hours":1}' -TimeoutSec 10
    $approval = @{policy_sha256=$target.policy_sha256;confirm=$true} | ConvertTo-Json -Compress
    $target = Invoke-RestMethod -Method Post -Uri "$targetBase/$($target.id)/approve" -Headers $headers -ContentType 'application/json' -Body $approval -TimeoutSec 10
    if ($target.status -ne 'approved' -or $target.execution_enabled) { throw 'Target backup control invalid' }
    $targetId = $target.id
    Get-Content -Raw -LiteralPath 'backend/tests/target_sessions_control.py' | & docker.exe @compose exec -T api python - $originalDetail.project_id $originalDetail.environment_id $targetId
    Check ($LASTEXITCODE -eq 0) "durable session controls complete with concurrent reservations, revocation, cancellation and deadline"
    $target = @( (Invoke-RestMethod -Uri $targetBase -Headers $headers -TimeoutSec 10).items | Where-Object id -eq $targetId )[0]
    if ($target.status -ne 'revoked' -or $target.execution_enabled) { throw 'Target session revocation control failed' }
    # Real logical backup/restore. Only the disposable project is stopped.
    $backupRoot = Join-Path $root 'backup-control'
    $refused = $false
    try { & ./scripts/Backup-M1.ps1 -Project $project -BackupRoot $backupRoot | Out-Null }
    catch {
        if ($_.Exception.Message -notlike 'Stop the API and dispatcher before backup*') { throw }
        $refused = $true
    }
    Check ($refused -and -not (Test-Path -LiteralPath $backupRoot)) "backup refuses a running API without writing an archive"
    Docker @compose stop api
    $backup = & ./scripts/Backup-M1.ps1 -Project $project -BackupRoot $backupRoot
    $backupManifest = Get-Content -Raw -LiteralPath (Join-Path $backup.folder 'manifest.json') | ConvertFrom-Json
    Check ($backupManifest.schema -eq 'qaforge-m2-backup-v12' -and $backup.bytes -gt 0 -and
        (Get-Item -LiteralPath $backup.archive).Length -eq $backup.bytes -and
        (Get-FileHash -LiteralPath $backup.archive -Algorithm SHA256).Hash -ieq $backup.sha256) "real PostgreSQL archive created with verified SHA-256"
    Check (@($backupManifest.tables).Count -eq 19 -and
        ($backupManifest.tables | Where-Object name -eq 'qaforge_migrations').rows -eq 20 -and
        ($backupManifest.tables | Where-Object name -eq 'fixture_environments').rows -gt 0 -and
        ($backupManifest.tables | Where-Object name -eq 'target_read_policies').rows -gt 0 -and
        ($backupManifest.tables | Where-Object name -eq 'target_read_sessions').rows -eq 4 -and
        ($backupManifest.tables | Where-Object name -eq 'target_static_reports').rows -eq 1 -and
        ($backupManifest.tables | Where-Object name -eq 'fixture_saved_tests').rows -eq 0 -and
        ($backupManifest.tables | Where-Object name -eq 'fixture_runs').rows -gt 0 -and
        ($backupManifest.tables | Where-Object name -eq 'fixture_evidence').rows -ge 3 -and
        ($backupManifest.tables | Where-Object name -eq 'fixture_job_activity').rows -gt 0) "backup includes migrations, projects, environments, target policies, sessions, jobs, reports, evidence and activity"
    $verifiedBackup = & ./scripts/Test-M1Backup.ps1 -Folder $backup.folder
    Check ($verifiedBackup.verified -and $verifiedBackup.container_removed -and
        $verifiedBackup.archive_sha256 -eq $backup.sha256 -and
        $verifiedBackup.schema_versions -eq '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20') "archive restores transactionally into fresh isolated PostgreSQL and temporary container is removed"
    . ./scripts/BackupSupport.ps1
    Check ((Get-QAForgeFingerprintJson $verifiedBackup.tables) -ceq (Get-QAForgeFingerprintJson $backupManifest.tables)) "all seventeen restored table fingerprints match including full reports and PNG bytes"
    $damaged = Join-Path $backupRoot 'damaged-control'
    New-Item -ItemType Directory -Path $damaged | Out-Null
    Copy-Item -LiteralPath $backup.archive -Destination (Join-Path $damaged 'database.dump')
    Copy-Item -LiteralPath (Join-Path $backup.folder 'manifest.json') -Destination $damaged
    [IO.File]::AppendAllText((Join-Path $damaged 'database.dump'), 'intentional corruption')
    $badBackupRefused = $false
    try { & ./scripts/Test-M1Backup.ps1 -Folder $damaged | Out-Null }
    catch {
        if ($_.Exception.Message -cne 'Backup archive integrity mismatch; restore refused') { throw }
        $badBackupRefused = $true
    }
    Check $badBackupRefused "corrupted backup rejected before restore"
    Remove-Item -LiteralPath (Join-Path $damaged 'database.dump'),(Join-Path $damaged 'manifest.json')
    [IO.Directory]::Delete($damaged,$false)
    $sourceDb = ((Docker @compose ps --status running -q db) -join '').Trim()
    Check ((Get-QAForgeFingerprintJson @(Get-QAForgeDatabaseFingerprint $sourceDb)) -ceq (Get-QAForgeFingerprintJson $backupManifest.tables)) "backup and restore verification leave source database unchanged"
    $verifiedBackup | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $backup.folder 'verification.json') -Encoding UTF8
    Docker @compose up -d --wait
    $afterBackup = Invoke-RestMethod -Uri "$base/runs/$retentionId" -Headers $headers -TimeoutSec 10
    $savedTarget = @((Invoke-RestMethod -Uri $targetBase -Headers $headers -TimeoutSec 10).items | Where-Object id -eq $target.id)
    $afterRestartDb = ((Docker @compose ps --status running -q db) -join '').Trim()
    $savedSessionFingerprint = @(Get-QAForgeDatabaseFingerprint $afterRestartDb) | Where-Object name -eq 'target_read_sessions'
    $expectedSessionFingerprint = $backupManifest.tables | Where-Object name -eq 'target_read_sessions'
    if ($savedSessionFingerprint.sha256 -cne $expectedSessionFingerprint.sha256 -or $savedSessionFingerprint.rows -ne $expectedSessionFingerprint.rows) { throw 'Session ledger changed on restart' }
    Check ($afterBackup.report_sha256 -eq $originalDetail.report_sha256 -and (Invoke-RestMethod -Uri "$base/jobs/$retentionId" -Headers $headers -TimeoutSec 10).status -eq 'completed' -and $savedTarget.Count -eq 1 -and $savedTarget[0].policy_sha256 -eq $target.policy_sha256 -and $savedTarget[0].expires_at -eq $target.expires_at -and $savedTarget[0].status -eq 'revoked' -and -not $savedTarget[0].execution_enabled) "source API restarts with original completed report, job and target policy intact"
}

# Native scoped JSON evidence and nonempty schema 20 archive.
function Invoke-QAForgeApiTlsReportsAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[string]$Base,[hashtable]$Headers,[guid]$ProjectId)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'TLS JSON report acceptance requires disposable project' }
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $prefix = "$Base/projects/$ProjectId/environments/$ProjectId/tls-json-reports"
    $before = Invoke-RestMethod -Uri $prefix -Headers $Headers -TimeoutSec 10
    Check (@($before.items).Count -eq 1 -and $before.items[0].report.counts.matched -eq 1 -and $before.items[0].report.counts.value_mismatch -eq 1) "persisted real minimized TLS JSON evidence"
    Docker run --rm --init --network "$($Project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/api_tls_reports_ui_acceptance.py | Tee-Object -FilePath (Join-Path $Root 'tls-json-report-ui.log')
    Check $true "authenticated scoped read-only TLS JSON history and responsive UI"
    # Reconstruct the prior schema only in a separate disposable database,
    # retaining real current policy/session rows without fabricated evidence.
    Docker @compose exec -T db createdb -U qaforge qaforge_migration_control
    try {
        Get-Content -Raw -LiteralPath 'backend/tests/target_json_report_migration_control.py' | & docker.exe @compose exec -T api python - ($ProjectId.ToString())
        Check ($LASTEXITCODE -eq 0) "schema 19 to 20 preserves genuine target policies and terminal sessions without fabricating historical evidence"
    } finally { Docker @compose exec -T db dropdb -U qaforge qaforge_migration_control }
    Docker @compose stop api
    $backup = & ./scripts/Backup-M1.ps1 -Project $Project -BackupRoot (Join-Path $Root 'tls-json-backup')
    $manifest = Get-Content -Raw -LiteralPath (Join-Path $backup.folder 'manifest.json') | ConvertFrom-Json
    $verified = & ./scripts/Test-M1Backup.ps1 -Folder $backup.folder
    $verified | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $backup.folder 'verification.json') -Encoding UTF8
    Check ($manifest.schema -eq 'qaforge-m2-backup-v12' -and @($manifest.tables).Count -eq 19 -and
        ($manifest.tables | Where-Object name -eq 'target_json_reports').rows -eq 1 -and
        ($manifest.tables | Where-Object name -eq 'target_read_sessions').rows -eq 2 -and
        ($manifest.tables | Where-Object name -eq 'target_static_reports').rows -eq 0 -and
        $verified.verified -and $verified.container_removed -and
        $verified.schema_versions -eq '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20') "schema 20 nonempty TLS JSON report archive restores exact fingerprints"
    Docker @compose up -d --wait
    $after = Invoke-RestMethod -Uri $prefix -Headers $Headers -TimeoutSec 10
    Check (@($after.items).Count -eq 1 -and $after.items[0].session_id -ceq $before.items[0].session_id -and
        $after.items[0].report_sha256 -ceq $before.items[0].report_sha256 -and
        $after.items[0].launch_manifest_sha256 -ceq $before.items[0].launch_manifest_sha256) "TLS JSON evidence survives API recreation"
}

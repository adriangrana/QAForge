# Disposable Test library gate; requires genuine fixture source report.
function Invoke-QAForgeTestLibraryAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[string]$Base,[hashtable]$Headers,[guid]$ProjectId,[guid]$SourceRunId,[scriptblock]$RegisterJob)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'Test library requires disposable project' }
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $prefix = "$Base/projects/$ProjectId/environments/$ProjectId/test-library"
    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/test_test_library_model.py | Tee-Object -FilePath (Join-Path $Root 'library-unit.log')
    Check $true "saved case provenance unit controls"
    Docker run --rm --init --network "$($Project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/library_ui_acceptance.py | Tee-Object -FilePath (Join-Path $Root 'library-ui.log')
    Check $true "genuine source cases saved idempotently; dashboard, export and scope isolation verified"
    $library = Invoke-RestMethod -Uri $prefix -Headers $Headers -TimeoutSec 10
    Check (@($library.items).Count -eq 2 -and @($library.candidates).Count -eq 1) "two saved cases survive browser reload without duplicate records"
    foreach ($item in $library.items) {
        $mode = if ($item.kind -eq 'form') { 'defective' } else { 'clean' }
        $h = @{Authorization=$Headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
        $body = @{mode=$mode} | ConvertTo-Json -Compress
        $job = Invoke-RestMethod -Method Post -Uri "$prefix/$($item.id)/replay" -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
        $id = ([guid]$job.id).ToString()
        & $RegisterJob $id
        $retry = Invoke-RestMethod -Method Post -Uri "$prefix/$($item.id)/replay" -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
        Check ($retry.id -eq $job.id -and $job.source_run_id -eq $SourceRunId -and $job.source_state_id -eq $item.source_ref -and $job.environment_id -eq $ProjectId) "saved $($item.kind) replay queued idempotently with exact scope/source"
        & ./scripts/Invoke-M1Worker.ps1 -Project $Project -ArtifactRoot $Root -WorkerImage $WorkerImage -WarningAction Stop
        $result = Invoke-RestMethod -Uri "$Base/jobs/$id" -Headers $Headers -TimeoutSec 10
        $expected = if ($mode -eq 'clean') { 'not_observed' } else { 'reproduced' }
        Check ($result.status -eq 'completed' -and $result.replay_result.outcome -eq $expected) "actual saved $($item.kind) replay completed with expected fixture outcome"
    }
    Docker @compose exec -T db createdb -U qaforge qaforge_migration_control
    try {
        Get-Content -Raw -LiteralPath 'backend/tests/m2_migration_control.py' | & docker.exe @compose exec -T api python - $SourceRunId
        Check ($LASTEXITCODE -eq 0) "schema 9 through 20 preserves genuine history and saved case across suite migration"
    } finally { Docker @compose exec -T db dropdb -U qaforge qaforge_migration_control }
    Docker @compose stop api
    $backup = & ./scripts/Backup-M1.ps1 -Project $Project -BackupRoot (Join-Path $Root 'library-backup')
    $manifest = Get-Content -Raw -LiteralPath (Join-Path $backup.folder 'manifest.json') | ConvertFrom-Json
    $verified = & ./scripts/Test-M1Backup.ps1 -Folder $backup.folder
    $verified | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $backup.folder 'verification.json') -Encoding UTF8
    Check ($manifest.schema -eq 'qaforge-m2-backup-v12' -and @($manifest.tables).Count -eq 19 -and
        ($manifest.tables | Where-Object name -eq 'fixture_saved_tests').rows -eq 2 -and
        $verified.verified -and $verified.container_removed -and
        $verified.schema_versions -eq '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20') "schema 20 backup restores saved tests and replay history"
    Docker @compose up -d --wait
    $after = Invoke-RestMethod -Uri $prefix -Headers $Headers -TimeoutSec 10
    $same = @($after.items).Count -eq @($library.items).Count
    foreach ($item in $library.items) {
        $matches = @($after.items | Where-Object { $_.id -eq $item.id })
        if ($matches.Count -ne 1 -or $matches[0].source_run_id -cne $item.source_run_id -or
            $matches[0].source_ref -cne $item.source_ref -or $matches[0].source_report_sha256 -cne $item.source_report_sha256 -or
            $matches[0].plan_sha256 -cne $item.plan_sha256) { $same = $false }
    }
    Check $same "saved test identities and digests retained after API recreation"
}

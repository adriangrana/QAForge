# Disposable suite gate: genuine saved cases and real dispatcher.
function Invoke-QAForgeTestSuitesAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[string]$Base,[hashtable]$Headers,[guid]$ProjectId,[guid]$SourceRunId,[scriptblock]$RegisterJob)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'Test suites require disposable project' }
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $prefix = "$Base/projects/$ProjectId/environments/$ProjectId/test-suites"
    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/test_suite_model.py | Tee-Object -FilePath (Join-Path $Root 'suite-unit.log')
    Check $true "suite membership and conservative aggregate unit controls"
    Docker run --rm --init --network "$($Project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/suite_ui_acceptance.py | Tee-Object -FilePath (Join-Path $Root 'suite-ui.log')
    Check $true "suite UI creation, scoped identity, atomic capacity rollback and idempotent launch"
    $state = Invoke-RestMethod -Uri $prefix -Headers $Headers -TimeoutSec 10
    Check (@($state.suites).Count -eq 1 -and @($state.runs).Count -eq 1 -and $state.runs[0].status -eq 'queued' -and @($state.runs[0].items).Count -eq 2) "one clean suite with two actual queued jobs"
    $cleanRun = $state.runs[0]
    foreach ($item in $cleanRun.items) { & $RegisterJob ([string]$item.job_id) }
    foreach ($item in $cleanRun.items) { & ./scripts/Invoke-M1Worker.ps1 -Project $Project -ArtifactRoot $Root -WorkerImage $WorkerImage -WarningAction Stop }
    $state = Invoke-RestMethod -Uri $prefix -Headers $Headers -TimeoutSec 10
    $clean = @($state.runs | Where-Object id -eq $cleanRun.id)[0]
    Check ($clean.status -eq 'terminal' -and $clean.outcome -eq 'not_observed' -and $clean.counts.not_observed -eq 2) "actual clean suite completed both replays without original signals"
    $h = @{Authorization=$Headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $body = '{"mode":"defective"}'
    $run = Invoke-RestMethod -Method Post -Uri "$prefix/$($state.suites[0].id)/runs" -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
    $retry = Invoke-RestMethod -Method Post -Uri "$prefix/$($state.suites[0].id)/runs" -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
    foreach ($item in $run.items) { & $RegisterJob ([string]$item.job_id) }
    Check ($retry.id -eq $run.id -and ($retry.items.job_id -join ',') -ceq ($run.items.job_id -join ',')) "defective suite retry preserves exact job identities"
    $cancelled = Invoke-RestMethod -Method Post -Uri "$Base/jobs/$($run.items[0].job_id)/cancel" -Headers $Headers -TimeoutSec 10
    Check ($cancelled.status -eq 'cancelled') "one suite member cancelled before claim"
    & ./scripts/Invoke-M1Worker.ps1 -Project $Project -ArtifactRoot $Root -WorkerImage $WorkerImage -WarningAction Stop
    $state = Invoke-RestMethod -Uri $prefix -Headers $Headers -TimeoutSec 10
    $partial = @($state.runs | Where-Object id -eq $run.id)[0]
    Check ($partial.status -eq 'terminal' -and $partial.outcome -eq 'incomplete' -and $partial.counts.reproduced -eq 1 -and $partial.counts.cancelled -eq 1) "cancelled suite never reports success despite reproduced member"
    Docker @compose exec -T db createdb -U qaforge qaforge_migration_control
    try {
        Get-Content -Raw -LiteralPath 'backend/tests/m2_migration_control.py' | & docker.exe @compose exec -T api python - $SourceRunId
        Check ($LASTEXITCODE -eq 0) "schema 9 through 20 preserves genuine saved case and history"
    } finally { Docker @compose exec -T db dropdb -U qaforge qaforge_migration_control }
    Docker @compose stop api
    $backup = & ./scripts/Backup-M1.ps1 -Project $Project -BackupRoot (Join-Path $Root 'suite-backup')
    $manifest = Get-Content -Raw -LiteralPath (Join-Path $backup.folder 'manifest.json') | ConvertFrom-Json
    $verified = & ./scripts/Test-M1Backup.ps1 -Folder $backup.folder
    $verified | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $backup.folder 'verification.json') -Encoding UTF8
    Check ($manifest.schema -eq 'qaforge-m2-backup-v12' -and @($manifest.tables).Count -eq 19 -and
        ($manifest.tables | Where-Object name -eq 'fixture_saved_tests').rows -eq 2 -and
        ($manifest.tables | Where-Object name -eq 'fixture_test_suites').rows -eq 1 -and
        ($manifest.tables | Where-Object name -eq 'fixture_suite_members').rows -eq 2 -and
        ($manifest.tables | Where-Object name -eq 'fixture_suite_runs').rows -eq 2 -and
        ($manifest.tables | Where-Object name -eq 'fixture_suite_run_jobs').rows -eq 4 -and
        $verified.verified -and $verified.container_removed -and
        $verified.schema_versions -eq '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20') "schema 20 backup restores nonempty suites, execution groups and exact jobs"
    Docker @compose up -d --wait
    $after = Invoke-RestMethod -Uri $prefix -Headers $Headers -TimeoutSec 10
    $same = @($after.suites).Count -eq 1 -and @($after.runs).Count -eq 2
    foreach ($previous in $state.runs) {
        $matches = @($after.runs | Where-Object id -eq $previous.id)
        if ($matches.Count -ne 1 -or $matches[0].outcome -cne $previous.outcome -or ($matches[0].items.job_id -join ',') -cne ($previous.items.job_id -join ',')) { $same = $false }
    }
    Check $same "suite history and exact job identities survive API recreation"
}

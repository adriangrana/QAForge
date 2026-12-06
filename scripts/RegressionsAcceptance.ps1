# Disposable regression gate; no external execution.
function Invoke-QAForgeRegressionsAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[string]$Base,[hashtable]$Headers,[guid]$ProjectId,[guid]$SourceRunId,[scriptblock]$RegisterJob)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'Regression gate requires disposable project' }
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $prefix = "$Base/projects/$ProjectId/environments/$ProjectId"
    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/test_regression_model.py | Tee-Object -FilePath (Join-Path $Root 'regression-model.log')
    Check $true "regression classification, provenance and label unit controls"
    $library = Invoke-RestMethod -Uri "$prefix/test-library" -Headers $Headers -TimeoutSec 10
    $cases = @(@($library.candidates | Where-Object kind -eq 'navigation')[0],@($library.candidates | Where-Object kind -eq 'form')[0])
    $saved = @()
    foreach ($case in $cases) {
        $saved += Invoke-RestMethod -Method Put -Uri "$prefix/test-library/sources/$($case.source_run_id)/$($case.source_ref)" -Headers $Headers -TimeoutSec 10
    }
    $h = @{Authorization=$Headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $suite = Invoke-RestMethod -Method Post -Uri "$prefix/test-suites" -Headers $h -ContentType 'application/json' -Body (@{name='Regression fixture suite';test_ids=@($saved.id)} | ConvertTo-Json -Compress) -TimeoutSec 10
    foreach ($variant in @(@{mode='clean';build_ref='build-1'},@{mode='defective';build_ref='build-2'},@{mode='defective';build_ref='build-3'})) {
        $h = @{Authorization=$Headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
        $body = $variant | ConvertTo-Json -Compress
        $run = Invoke-RestMethod -Method Post -Uri "$prefix/test-suites/$($suite.id)/runs" -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
        foreach ($item in $run.items) { & $RegisterJob ([string]$item.job_id) }
        $retry = Invoke-RestMethod -Method Post -Uri "$prefix/test-suites/$($suite.id)/runs" -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
        if ($retry.id -ne $run.id -or $retry.build_ref -cne $variant.build_ref) { throw 'Suite build identity retry mismatch' }
        foreach ($item in $run.items) {
            if ($variant.build_ref -eq 'build-3') {
                $cancel = Invoke-RestMethod -Method Post -Uri "$Base/jobs/$($item.job_id)/cancel" -Headers $Headers -TimeoutSec 10
                if ($cancel.status -ne 'cancelled') { throw 'Expected queued cancellation' }
            } else {
                & ./scripts/Invoke-M1Worker.ps1 -Project $Project -ArtifactRoot $Root -WorkerImage $WorkerImage -WarningAction Stop
            }
        }
    }
    $state = Invoke-RestMethod -Uri "$prefix/regressions/$($suite.id)" -Headers $Headers -TimeoutSec 10
    Check (@($state.runs).Count -eq 3 -and @($state.runs | Where-Object outcome -eq 'not_observed').Count -eq 1 -and @($state.runs | Where-Object outcome -eq 'reproduced').Count -eq 1 -and @($state.runs | Where-Object outcome -eq 'incomplete').Count -eq 1 -and @($state.eligible_baseline_ids).Count -eq 2) "actual clean and defective labelled groups plus cancelled control persisted"
    Docker run --rm --init --network "$($Project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/regressions_ui_acceptance.py | Tee-Object -FilePath (Join-Path $Root 'regression-ui.log')
    Check $true "scoped immutable baseline, real comparison, incomplete control and responsive UI"
    Docker @compose exec -T db createdb -U qaforge qaforge_migration_control
    try {
        Get-Content -Raw -LiteralPath 'backend/tests/m2_migration_control.py' | & docker.exe @compose exec -T api python - $SourceRunId
        Check ($LASTEXITCODE -eq 0) "schema 9 through 20 preserves historical suite without fabricated label"
    } finally { Docker @compose exec -T db dropdb -U qaforge qaforge_migration_control }
    Docker @compose stop api
    $backup = & ./scripts/Backup-M1.ps1 -Project $Project -BackupRoot (Join-Path $Root 'regression-backup')
    $manifest = Get-Content -Raw -LiteralPath (Join-Path $backup.folder 'manifest.json') | ConvertFrom-Json
    $verified = & ./scripts/Test-M1Backup.ps1 -Folder $backup.folder
    $verified | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $backup.folder 'verification.json') -Encoding UTF8
    Check ($manifest.schema -eq 'qaforge-m2-backup-v12' -and @($manifest.tables).Count -eq 19 -and
        ($manifest.tables | Where-Object name -eq 'fixture_regression_baselines').rows -eq 1 -and
        ($manifest.tables | Where-Object name -eq 'fixture_suite_runs').rows -eq 3 -and
        ($manifest.tables | Where-Object name -eq 'fixture_suite_run_jobs').rows -eq 6 -and
        $verified.verified -and $verified.container_removed -and
        $verified.schema_versions -eq '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20') "schema 20 backup restores baseline and exact labelled suite jobs"
    Docker @compose up -d --wait
    $after = Invoke-RestMethod -Uri "$prefix/regressions/$($suite.id)" -Headers $Headers -TimeoutSec 10
    Check ($after.baseline.build_ref -eq 'build-1' -and @($after.runs).Count -eq 3) "baseline and build labels survive API recreation"
}

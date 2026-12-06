# Disposable native gate; shared host dispatcher, no external target.
function Invoke-QAForgeApiJsonJobsAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[string]$Base,[hashtable]$Headers,[guid]$ProjectId,[guid]$SourceRunId,[scriptblock]$RegisterJob)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'JSON jobs require disposable project' }
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $prefix = "$Base/projects/$ProjectId/environments/$ProjectId/api-json-jobs"
    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/test_api_json_job.py backend/tests/test_api_json_contract.py | Tee-Object -FilePath (Join-Path $Root 'api-json-unit.log')
    Check $true "fixed JSON contract executor and trusted result integrity"
    Docker run --rm --init --network "$($Project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/api_json_jobs_ui_acceptance.py -k queue | Tee-Object -FilePath (Join-Path $Root 'api-json-queue-ui.log')
    Check $true "JSON jobs launched via UI; shared idempotency, scope and queued cancellation controls"
    $state = Invoke-RestMethod -Uri $prefix -Headers $Headers -TimeoutSec 10
    $queued = @($state.items | Where-Object status -eq 'queued')
    Check ($queued.Count -eq 2 -and @($state.items | Where-Object status -eq 'cancelled').Count -eq 1) "two fixed JSON jobs queued and one cancelled"
    foreach ($item in $state.items) { & $RegisterJob ([string]$item.id) }
    foreach ($item in $queued) { & ./scripts/Invoke-M1Worker.ps1 -Project $Project -ArtifactRoot $Root -WorkerImage $WorkerImage -WarningAction Stop }
    $state = Invoke-RestMethod -Uri $prefix -Headers $Headers -TimeoutSec 10
    $clean = @($state.items | Where-Object { $_.mode -eq 'clean' -and $_.status -eq 'completed' })[0]
    $defective = @($state.items | Where-Object { $_.mode -eq 'defective' -and $_.status -eq 'completed' })[0]
    Check ($null -ne $clean -and $clean.api_result.complete -and $clean.api_result.all_matched -and $clean.api_result.counts.matched -eq 3 -and $clean.api_result.audit.accepted -eq 3) "shared dispatcher completed real clean JSON contract"
    Check ($null -ne $defective -and $defective.api_result.complete -and -not $defective.api_result.all_matched -and
        $defective.api_result.counts.schema_mismatch -eq 1 -and $defective.api_result.counts.value_mismatch -eq 1 -and
        $defective.api_result.counts.undeclared_status -eq 1 -and $defective.api_result.audit.accepted -eq 3) "shared dispatcher completed real defective JSON assertions without treating mismatches as transport failure"
    $browserRuns = Invoke-RestMethod -Uri "$Base/runs?project_id=$ProjectId" -Headers $Headers -TimeoutSec 10
    Check (@($browserRuns.items).Count -eq 1) "browser exploration report history excludes JSON jobs"
    Docker run --rm --init --network "$($Project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/api_json_jobs_ui_acceptance.py -k persisted | Tee-Object -FilePath (Join-Path $Root 'api-json-results-ui.log')
    Check $true "persisted exact JSON result hashes and job-specific responsive detail UI"
    Docker @compose exec -T db createdb -U qaforge qaforge_migration_control
    try {
        Get-Content -Raw -LiteralPath 'backend/tests/m2_migration_control.py' | & docker.exe @compose exec -T api python - $SourceRunId
        Check ($LASTEXITCODE -eq 0) "schema 9 through 20 preserves genuine browser history and historical suite"
    } finally { Docker @compose exec -T db dropdb -U qaforge qaforge_migration_control }
    Docker @compose stop api
    $backup = & ./scripts/Backup-M1.ps1 -Project $Project -BackupRoot (Join-Path $Root 'json-jobs-backup')
    $manifest = Get-Content -Raw -LiteralPath (Join-Path $backup.folder 'manifest.json') | ConvertFrom-Json
    $verified = & ./scripts/Test-M1Backup.ps1 -Folder $backup.folder
    $verified | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $backup.folder 'verification.json') -Encoding UTF8
    Check ($manifest.schema -eq 'qaforge-m2-backup-v12' -and @($manifest.tables).Count -eq 19 -and
        ($manifest.tables | Where-Object name -eq 'fixture_jobs').rows -eq 4 -and
        ($manifest.tables | Where-Object name -eq 'fixture_runs').rows -eq 1 -and
        $verified.verified -and $verified.container_removed -and
        $verified.schema_versions -eq '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20') "schema 20 backup restores nonempty JSON and browser job rows"
    Docker @compose up -d --wait
    $after = Invoke-RestMethod -Uri $prefix -Headers $Headers -TimeoutSec 10
    $same = @($after.items).Count -eq 3
    foreach ($previous in $state.items) {
        $matches = @($after.items | Where-Object id -eq $previous.id)
        if ($matches.Count -ne 1 -or $matches[0].status -cne $previous.status -or
            $matches[0].api_result_sha256 -cne $previous.api_result_sha256 -or $matches[0].api_contract_sha256 -cne $previous.api_contract_sha256) { $same = $false }
    }
    Check $same "JSON job status and result identities survive API recreation"
}

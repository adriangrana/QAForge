# Disposable native gate; scoped immutable custom contract and fixed compatibility.
function Invoke-QAForgeApiSavedContractsAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[string]$Base,[hashtable]$Headers,[guid]$ProjectId,[guid]$SourceRunId,[scriptblock]$RegisterJob)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'Saved API contracts require disposable project' }
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $prefix = "$Base/projects/$ProjectId/environments/$ProjectId"
    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/test_api_json_saved.py backend/tests/test_api_json_job.py backend/tests/test_api_json_contract.py | Tee-Object -FilePath (Join-Path $Root 'saved-api-unit.log')
    Check $true "canonical saved contract and supervised custom JSON worker controls"
    Docker run --rm --init --network "$($Project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/api_saved_contracts_ui_acceptance.py -k queue | Tee-Object -FilePath (Join-Path $Root 'saved-api-queue-ui.log')
    Check $true "immutable canonical contract saved and reused via UI; invalid inputs, isolation, shared idempotency and cancellation"
    $state = Invoke-RestMethod -Uri "$prefix/api-json-jobs" -Headers $Headers -TimeoutSec 10
    $queued = @($state.items | Where-Object status -eq 'queued')
    Check ($queued.Count -eq 3 -and @($state.items | Where-Object status -eq 'cancelled').Count -eq 1) "two saved JSON jobs and one built-in job queued, cancelled control retained"
    foreach ($item in $state.items) { & $RegisterJob ([string]$item.id) }
    foreach ($item in $queued) { & ./scripts/Invoke-M1Worker.ps1 -Project $Project -ArtifactRoot $Root -WorkerImage $WorkerImage -WarningAction Stop }
    $state = Invoke-RestMethod -Uri "$prefix/api-json-jobs" -Headers $Headers -TimeoutSec 10
    $catalog = Invoke-RestMethod -Uri "$prefix/api-json-contracts" -Headers $Headers -TimeoutSec 10
    $contract = @($catalog.items)[0]
    $saved = @($state.items | Where-Object { $_.status -eq 'completed' -and $_.api_saved_contract_id -eq $contract.id })
    $builtin = @($state.items | Where-Object { $_.status -eq 'completed' -and $null -eq $_.api_saved_contract_id })[0]
    Check ($saved.Count -eq 2 -and $contract.operation_count -eq 1 -and $null -ne $builtin -and $builtin.api_result.counts.matched -eq 3) "saved subset executed and built-in compatibility retained"
    Docker run --rm --init --network "$($Project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/api_saved_contracts_ui_acceptance.py -k persisted | Tee-Object -FilePath (Join-Path $Root 'saved-api-results-ui.log')
    Check $true "real custom assertion outcomes, exact hashes and responsive detail UI"
    Docker @compose exec -T db createdb -U qaforge qaforge_migration_control
    try {
        Get-Content -Raw -LiteralPath 'backend/tests/m2_migration_control.py' | & docker.exe @compose exec -T api python - $SourceRunId $builtin.id
        Check ($LASTEXITCODE -eq 0) "schema 9 through 20 preserves genuine browser, suite and schema-18 built-in JSON job"
    } finally { Docker @compose exec -T db dropdb -U qaforge qaforge_migration_control }
    Docker @compose stop api
    $backup = & ./scripts/Backup-M1.ps1 -Project $Project -BackupRoot (Join-Path $Root 'saved-api-backup')
    $manifest = Get-Content -Raw -LiteralPath (Join-Path $backup.folder 'manifest.json') | ConvertFrom-Json
    $verified = & ./scripts/Test-M1Backup.ps1 -Folder $backup.folder
    $verified | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $backup.folder 'verification.json') -Encoding UTF8
    Check ($manifest.schema -eq 'qaforge-m2-backup-v12' -and @($manifest.tables).Count -eq 19 -and
        ($manifest.tables | Where-Object name -eq 'fixture_api_contracts').rows -eq 1 -and
        ($manifest.tables | Where-Object name -eq 'fixture_jobs').rows -eq 5 -and
        $verified.verified -and $verified.container_removed -and
        $verified.schema_versions -eq '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20') "schema 20 backup restores saved contract and bound execution history"
    Docker @compose up -d --wait
    $after = Invoke-RestMethod -Uri "$prefix/api-json-jobs" -Headers $Headers -TimeoutSec 10
    $catalogAfter = Invoke-RestMethod -Uri "$prefix/api-json-contracts" -Headers $Headers -TimeoutSec 10
    $same = @($after.items).Count -eq 4 -and @($catalogAfter.items).Count -eq 1 -and $catalogAfter.items[0].id -ceq $contract.id -and $catalogAfter.items[0].contract_sha256 -ceq $contract.contract_sha256
    foreach ($previous in $state.items) {
        $matches = @($after.items | Where-Object id -eq $previous.id)
        if ($matches.Count -ne 1 -or $matches[0].status -cne $previous.status -or
            $matches[0].api_result_sha256 -cne $previous.api_result_sha256 -or $matches[0].api_contract_sha256 -cne $previous.api_contract_sha256 -or $matches[0].api_saved_contract_id -cne $previous.api_saved_contract_id) { $same = $false }
    }
    Check $same "saved contract and exact job identities survive API recreation"
}

# Real environment acceptance, only on the unique disposable fixture project.
function Invoke-QAForgeEnvironmentAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[string]$Base,[hashtable]$Headers,
          [guid]$FormProjectId,[guid]$SourceRunId,[scriptblock]$RegisterJob)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'Environment acceptance requires a disposable project' }
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $defaultProject = '00000000-0000-4000-8000-000000000001'
    $pidText = $FormProjectId.ToString()
    $sourceId = $SourceRunId.ToString()
    $envPath = "$Base/projects/$pidText/environments"
    function Request-EnvPost([string]$Uri,[string]$Body,[guid]$Key) {
        $h = @{Authorization=$Headers.Authorization; 'Idempotency-Key'=$Key.ToString()}
        Invoke-RestMethod -Method Post -Uri $Uri -Headers $h -ContentType 'application/json' -Body $Body -TimeoutSec 10
    }
    function Expect-EnvHttp([string]$Uri,[int]$Expected,[string]$Body='', [guid]$Key=[guid]::Empty) {
        $code = 200
        try {
            if ($Body) {
                if ($Key -eq [guid]::Empty) { $Key = [guid]::NewGuid() }
                Request-EnvPost $Uri $Body $Key | Out-Null
            } else { Invoke-RestMethod -Uri $Uri -Headers $Headers -TimeoutSec 10 | Out-Null }
        } catch {
            if (-not $_.Exception.Response) { throw }
            $code = [int]$_.Exception.Response.StatusCode
        }
        if ($code -ne $Expected) { throw "Expected HTTP $Expected, observed $code" }
    }
    $source = Invoke-RestMethod -Uri "$Base/runs/$sourceId" -Headers $Headers -TimeoutSec 10
    $defaults = @( (Invoke-RestMethod -Uri $envPath -Headers $Headers -TimeoutSec 10).items )
    Check ($defaults.Count -eq 1 -and $defaults[0].is_default -and $defaults[0].id -eq $pidText -and $defaults[0].scope.version -eq 'http-demo-form-v1' -and $source.environment_id -eq $pidText) "default environment preserves project scope and report association"
    $envKey = [guid]::NewGuid()
    $envBody = '{"name":"Navigation QA","scope_version":"http-demo-v1","max_actions":50,"max_states":8,"max_requests":90,"seconds":40}'
    $env = Request-EnvPost $envPath $envBody $envKey
    $envId = $env.id
    $same = Request-EnvPost $envPath $envBody $envKey
    Check ($envId -eq $envKey.ToString() -and $same.id -eq $envId -and $env.project_id -eq $pidText -and -not $env.is_default -and $env.scope.version -eq 'http-demo-v1' -and -not $env.scope.external_targets -and $env.max_actions -eq 50) "environment creation is immutable, scoped and idempotent"
    Expect-EnvHttp $envPath 409 '{"name":"navigation qa"}'
    Expect-EnvHttp $envPath 409 '{"name":"Changed"}' $envKey
    Check $true "duplicate environment name and changed idempotency intent rejected"
    Expect-EnvHttp "$Base/projects/$defaultProject/environments" 422 '{"name":"Widened","scope_version":"http-demo-form-v1"}'
    Expect-EnvHttp $envPath 422 '{"name":"External","origin":"https://example.invalid"}'
    Check $true "environment cannot widen project scope or configure external origin"
    $wrongFilter = "project_id=$defaultProject&environment_id=$envId"
    Expect-EnvHttp "$Base/jobs?$wrongFilter" 404
    Expect-EnvHttp "$Base/runs?$wrongFilter" 404
    Expect-EnvHttp "$Base/runs?environment_id=$envId" 422
    Expect-EnvHttp "$Base/projects/$defaultProject/environments/$envId" 404
    Expect-EnvHttp "$Base/projects/$defaultProject/insights?environment_id=$envId" 404
    Expect-EnvHttp "$Base/jobs" 404 (@{mode='clean';project_id=$defaultProject;environment_id=$envId}|ConvertTo-Json -Compress)
    Expect-EnvHttp "$Base/runs/$sourceId/forms/at-min/replay" 404 (@{mode='clean';project_id=$pidText;environment_id=$envId}|ConvertTo-Json -Compress)
    Check $true "cross-project filter, enqueue and cross-environment replay are rejected"
    $key = [guid]::NewGuid()
    $body = @{mode='defective';project_id=$pidText;environment_id=$envId}|ConvertTo-Json -Compress
    $job = Request-EnvPost "$Base/jobs" $body $key
    & $RegisterJob $job.id
    $retry = Request-EnvPost "$Base/jobs" $body $key
    Check ($job.environment_id -eq $envId -and $job.max_actions -eq 50 -and $job.max_states -eq 8 -and $job.max_requests -eq 90 -and $job.seconds -eq 40 -and $retry.id -eq $job.id) "job inherits environment limits and idempotent environment identity"
    Expect-EnvHttp "$Base/jobs" 409 (@{mode='defective';project_id=$pidText;environment_id=$pidText}|ConvertTo-Json -Compress) $key
    Check $true "same job key cannot silently change environment"
    & ./scripts/Invoke-M1Worker.ps1 -Project $Project -ArtifactRoot $Root -WorkerImage $WorkerImage -WarningAction Stop
    $state = Invoke-RestMethod -Uri "$Base/jobs/$($job.id)" -Headers $Headers -TimeoutSec 10
    $detail = Invoke-RestMethod -Uri "$Base/runs/$($job.id)" -Headers $Headers -TimeoutSec 10
    Check ($state.status -eq 'completed' -and $state.environment_id -eq $envId -and $detail.environment_id -eq $envId -and @($detail.report.worker.findings).Count -eq 2 -and $null -eq $detail.report.worker.form_suite -and -not $detail.report.worker.transport_audit.form_posts) "real navigation-only environment run persists without form POST"
    $allRuns = @( (Invoke-RestMethod -Uri "$Base/runs?project_id=$pidText" -Headers $Headers -TimeoutSec 10).items )
    $envRuns = @( (Invoke-RestMethod -Uri "$Base/runs?project_id=$pidText&environment_id=$envId" -Headers $Headers -TimeoutSec 10).items )
    $defaultRuns = @( (Invoke-RestMethod -Uri "$Base/runs?project_id=$pidText&environment_id=$pidText" -Headers $Headers -TimeoutSec 10).items )
    Check ($allRuns.Count -eq ($envRuns.Count+$defaultRuns.Count) -and $envRuns.Count -eq 1 -and $envRuns[0].id -eq $job.id -and @($defaultRuns | Where-Object environment_id -ne $pidText).Count -eq 0 -and $defaultRuns.id -contains $sourceId) "project and environment report histories remain distinct"
    $finding = $detail.report.worker.findings[0]
    $replay = Request-EnvPost "$Base/runs/$($job.id)/findings/$($finding.state_id)/replay" '{"mode":"clean"}' ([guid]::NewGuid())
    & $RegisterJob $replay.id
    & ./scripts/Invoke-M1Worker.ps1 -Project $Project -ArtifactRoot $Root -WorkerImage $WorkerImage -WarningAction Stop
    $replayState = Invoke-RestMethod -Uri "$Base/jobs/$($replay.id)" -Headers $Headers -TimeoutSec 10
    Expect-EnvHttp "$Base/runs/$($replay.id)" 404
    Check ($replay.environment_id -eq $envId -and $replay.max_actions -eq 50 -and $replayState.status -eq 'completed' -and $replayState.replay_result.outcome -eq 'not_observed') "real replay inherits source environment and does not create full report"
    Docker @compose down
    Docker @compose up -d --wait
    $after = Invoke-RestMethod -Uri "$Base/runs/$($job.id)" -Headers $Headers -TimeoutSec 10
    $envJobs = @( (Invoke-RestMethod -Uri "$Base/jobs?project_id=$pidText&environment_id=$envId" -Headers $Headers -TimeoutSec 10).items )
    Check ($after.report_sha256 -eq $detail.report_sha256 -and $after.environment_id -eq $envId -and $envJobs.Count -eq 2 -and @($envJobs | Where-Object environment_id -ne $envId).Count -eq 0) "environment scope and report digest survive service recreation"

    # Upgrade a separate temporary database containing genuine historical rows.
    # This never alters the source database or the persistent operator workspace.
    Docker @compose exec -T db createdb -U qaforge qaforge_migration_control
    try {
        Get-Content -Raw -LiteralPath 'backend/tests/m2_migration_control.py' | & docker.exe @compose exec -T api python - $sourceId
        Check ($LASTEXITCODE -eq 0) "schema 9 through 14 real-history migration preserves jobs, reports, events, activity and evidence; cross-project FK rejects"
    } finally { Docker @compose exec -T db dropdb -U qaforge qaforge_migration_control }

    Docker run --rm --init --network "$($Project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/environment_acceptance.py
    Check $true "real environment dashboard management and filtered history acceptance"
}

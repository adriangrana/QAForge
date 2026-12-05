# Run from repository root with Docker Desktop running. Isolated disposable test project.
param([ValidateRange(1024,65535)][int]$Port = 18081, [switch]$ColdBuild)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$project = "qaforge-m1-test-" + ([guid]::NewGuid().ToString("N").Substring(0,8))
$compose = @('compose','-f','compose.m1.yaml','-p',$project)
$workerImage = "qaforge-m0:$project"
$imageBuilt = $false
$exportImage = "qaforge-export:$project"
$exportBuilt = $false
$cancelImage = "qaforge-live-cancel:$project"
$cancelBuilt = $false
$liveDispatcher = $null
$lostDispatcherProcess = $null
$oldPassword = $env:QAFORGE_DB_PASSWORD
$oldToken = $env:QAFORGE_API_TOKEN
$oldPort = $env:QAFORGE_API_PORT
$env:QAFORGE_DB_PASSWORD = [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
$env:QAFORGE_API_TOKEN = [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
$env:QAFORGE_API_PORT = [string]$Port
$base = "http://127.0.0.1:$($env:QAFORGE_API_PORT)/api/v1"
$headers = @{ Authorization = "Bearer $($env:QAFORGE_API_TOKEN)" }
$root = Join-Path (Get-Location) "artifacts/$project"
New-Item -ItemType Directory -Path $root -Force | Out-Null
$containers = @()
$checks = 0

function Check([bool]$condition, [string]$message) {
    if (-not $condition) { throw "FAIL: $message" }
    $script:checks++
    Write-Host "PASS: $message"
}
function Docker {
    & docker.exe @args
    if ($LASTEXITCODE -ne 0) { throw "Docker command failed (exit $LASTEXITCODE)" }
}
function Expect-Http([string]$url, [int]$status, [hashtable]$requestHeaders) {
    $observed = 200
    try { Invoke-RestMethod -Uri $url -Headers $requestHeaders -TimeoutSec 10 | Out-Null }
    catch {
        if (-not $_.Exception.Response) { throw }
        $observed = [int]$_.Exception.Response.StatusCode
    }
    Check ($observed -eq $status) "HTTP $status returned as expected"
}

try {
    Write-Host "M1 disposable validation: http://127.0.0.1:$Port (project $project)"
    & ./scripts/Test-M1Fingerprint.ps1
    Check $true "host PowerShell fingerprint parser preserves all seven tables and rejects malformed data"
    $buildFlags = @('--platform','linux/amd64')
    if ($ColdBuild) { $buildFlags += '--no-cache' }
    Docker build @buildFlags -f infra/Dockerfile.m0 -t $workerImage .
    $imageBuilt = $true
    # Keep the existing engine test output locally, including the explicit
    # one-second deadline observation from pytest -rP. No diagnostic suppression.
    $engineLog = Join-Path $root 'engine-acceptance.log'
    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m $workerImage | Tee-Object -FilePath $engineLog
    $diagnostic = @(Select-String -LiteralPath $engineLog -Pattern '^One-second deadline: EPIPE observed=(True|False); worker report available=(True|False)$')
    Check ($diagnostic.Count -eq 1) "one-second deadline diagnostic retained"
    $diagnostic[0].Line | Set-Content -LiteralPath (Join-Path $root 'epipe-diagnostic.txt') -Encoding UTF8
    # Fresh cgroup for the resource profile. Only copy its bounded aggregate
    # JSON, not the browser profile or temporary fixture artifacts.
    $resourceContainer = "$project-resources"
    $containers += $resourceContainer
    Docker run --name $resourceContainer --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m $workerImage python -m pytest -q -rP -p no:cacheprovider backend/tests/resource_acceptance.py
    $profilePath = Join-Path $root 'resource-profile.json'
    Docker cp "$($resourceContainer):/tmp/qaforge-resource-profile.json" $profilePath
    $profile = Get-Content -Raw -LiteralPath $profilePath | ConvertFrom-Json
    Check ($profile.schema -eq 'fixture-resource-profile-v1' -and @($profile.samples).Count -eq 3 -and ($profile.samples.mode -join ',') -eq 'clean,defective,clean' -and $profile.memory_limit_bytes -eq 2147483648 -and $profile.tasks_limit -eq 256 -and $profile.artifact_bytes_total -gt 0) "three isolated runs measured within resource and artifact bounds"
    Docker rm $resourceContainer | Out-Null
    $containers = @($containers | Where-Object { $_ -ne $resourceContainer })
    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/observation_acceptance.py
    Check $true "real browser synthetic secret canaries and output minimization passed"
    $cyclicLog = Join-Path $root 'cyclic-acceptance.log'
    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m $workerImage python -m pytest -q -rP -p no:cacheprovider backend/tests/cyclic_acceptance.py | Tee-Object -FilePath $cyclicLog
    Check $true "larger cyclic graph discovery, deterministic replay and incomplete frontier acceptance passed"
    if ($ColdBuild) { Docker @compose build --no-cache api }
    Docker @compose up -d --build --wait
    Expect-Http "$base/runs" 401 @{}
    Expect-Http "$base/runs" 401 @{Authorization='Bearer invalid'}
    $initial = Invoke-RestMethod -Uri "$base/runs" -Headers $headers -TimeoutSec 10
    Check (@($initial.items).Count -eq 0) "new database contains no fixture runs"

    $runIds = @{}
    $reports = @{}
    foreach ($mode in @('defective','clean')) {
        $container = "$project-$mode"
        $containers += $container
        $target = "/tmp/export/report.json"
        $workerArgs = @('run','--name',$container,'--init','--network','none','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','256','--memory','2g','--shm-size','512m','-e','PYTHONPATH=/app/backend',$workerImage,'python','-m','qaforge.supervisor','--output',$target)
        if ($mode -eq 'clean') { $workerArgs += '--clean' }
        Docker @workerArgs
        $folder = Join-Path $root $mode
        New-Item -ItemType Directory -Path $folder -Force | Out-Null
        Docker cp "$($container):/tmp/export/." $folder
        $reportFile = Join-Path $folder 'report.json'
        $reports[$mode] = Get-Content -Raw -LiteralPath $reportFile
        $id = [guid]::NewGuid().ToString()
        $runIds[$mode] = $id
        $reports[$mode] | & docker.exe @compose exec -T api python -m qaforge.m1_store --run-id $id
        Check ($LASTEXITCODE -eq 0) "$mode real worker report imported"
        & ./scripts/Import-M1Evidence.ps1 -Project $project -RunId $id -Folder $folder
        Check $true "$mode evidence bundle imported"
        $detail = Invoke-RestMethod -Uri "$base/runs/$id" -Headers $headers -TimeoutSec 10
        $graph = Invoke-RestMethod -Uri "$base/runs/$id/graph" -Headers $headers -TimeoutSec 10
        $findings = Invoke-RestMethod -Uri "$base/runs/$id/findings" -Headers $headers -TimeoutSec 10
        Check ($detail.report.supervisor.status -eq 'completed') "$mode completed status persisted"
        Check (@($graph.states).Count -eq 5 -and @($graph.transitions).Count -eq 8) "$mode graph persisted"
        Check ($graph.frontier.navigation_complete -and @($graph.frontier.pending).Count -eq 0 -and -not $graph.frontier.dialog_pending -and $graph.frontier.states_observed -eq 5 -and $graph.frontier.transitions_verified -eq 8) "$mode complete navigation frontier persisted"
        $modal = @($graph.states | Where-Object { $null -ne $_.semantic })
        $baseState = @($graph.states | Where-Object { $_.url -eq "http://qaforge-demo.invalid/catalog" -and $null -eq $_.semantic })
        $modalEdge = @($graph.transitions | Where-Object kind -eq "verified_semantic_click")
        Check ($modal.Count -eq 1 -and $baseState.Count -eq 1 -and $modal[0].url -eq $baseState[0].url -and $modal[0].id -ne $baseState[0].id -and $modal[0].semantic.open -eq $true -and $modalEdge.Count -eq 1 -and $modalEdge[0].from -eq $baseState[0].id -and $modalEdge[0].to -eq $modal[0].id -and $modalEdge[0].action.kind -eq "open_dialog") "$mode same-URL dialog state persisted with verified typed edge"
        $expected = if ($mode -eq 'defective') { 2 } else { 0 }
        Check (@($findings.items).Count -eq $expected) "$mode finding count persisted"
        foreach ($finding in $findings.items) {
            Check ($finding.classification -eq 'confirmed' -and @($finding.replay_details).Count -eq 2) "confirmed finding has two replays"
            Check (@($finding.evidence).Count -eq 1) "confirmed finding has one screenshot"
            foreach ($evidence in $finding.evidence) {
                $file = Join-Path $folder $evidence.file
                $hash = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
                Check ($hash -eq $evidence.sha256) "exported screenshot integrity verified"
            }
        }
    }

    $badEvidence = @(@{sha256=('0'*64);base64='aW52YWxpZA=='})
    Write-Host "[EXPECTED REJECTION] unreferenced evidence rejected (exit 2 expected)"
    ConvertTo-Json -InputObject $badEvidence -Compress | & docker.exe @compose exec -T api python -m qaforge.m1_evidence $runIds['defective']
    Check ($LASTEXITCODE -eq 2) "unreferenced evidence rejected"
    $original = $reports['defective'] | ConvertFrom-Json
    $firstEvidence = $original.worker.findings[0].evidence[0]
    $badEvidence = @(@{sha256=$firstEvidence.sha256;base64='aW52YWxpZA=='})
    Write-Host "[EXPECTED REJECTION] corrupted evidence rejected (exit 2 expected)"
    ConvertTo-Json -InputObject $badEvidence -Compress | & docker.exe @compose exec -T api python -m qaforge.m1_evidence $runIds['defective']
    Check ($LASTEXITCODE -eq 2) "corrupted evidence rejected"
    $reports['defective'] | & docker.exe @compose exec -T api python -m qaforge.m1_store --run-id $runIds['defective']
    Check ($LASTEXITCODE -eq 0) "identical run ID and report import is idempotent"
    Write-Host "[EXPECTED REJECTION] conflicting run ID rejected (exit 2 expected)"
    $reports['clean'] | & docker.exe @compose exec -T api python -m qaforge.m1_store --run-id $runIds['defective']
    Check ($LASTEXITCODE -eq 2) "conflicting run ID rejected"
    Write-Host "[EXPECTED REJECTION] invalid report rejected (exit 2 expected)"
    '{}' | & docker.exe @compose exec -T api python -m qaforge.m1_store
    Check ($LASTEXITCODE -eq 2) "invalid report rejected"
    $unsafe = $reports['defective'] | ConvertFrom-Json
    $unsafe.worker.states[0].heading = 'QAFORGE_SYNTHETIC_SECRET_7f91c2'
    Write-Host "[EXPECTED REJECTION] report with unapproved sensitive observation rejected before persistence (exit 2 expected)"
    ConvertTo-Json -InputObject $unsafe -Depth 50 -Compress | & docker.exe @compose exec -T api python -m qaforge.m1_store
    Check ($LASTEXITCODE -eq 2) "report with unapproved sensitive observation rejected before persistence"
    $listing = Invoke-RestMethod -Uri "$base/runs" -Headers $headers -TimeoutSec 10
    Check (@($listing.items).Count -eq 2) "only two distinct runs persisted"
    Expect-Http "$base/runs/$([guid]::NewGuid())" 404 $headers
    Expect-Http "$base/runs?limit=101" 422 $headers
    Docker @compose down
    Docker @compose up -d --wait
    $listing = Invoke-RestMethod -Uri "$base/runs" -Headers $headers -TimeoutSec 10
    Check (@($listing.items).Count -eq 2) "runs survived database and API container recreation"
    foreach ($mode in @('defective','clean')) {
        $id = $runIds[$mode]
        $detail = Invoke-RestMethod -Uri "$base/runs/$id" -Headers $headers -TimeoutSec 10
        Check ($detail.id -eq $id -and $detail.report.worker.status -eq 'completed') "$mode result still available after recreation"
    }
    # Durable job lifecycle and actual isolated host dispatch.
    function Start-JobRequest([string]$mode, [string]$key) {
        $h = @{Authorization=$headers.Authorization; 'Idempotency-Key'=$key}
        Invoke-RestMethod -Method Post -Uri "$base/jobs" -Headers $h -ContentType 'application/json' -Body (@{mode=$mode} | ConvertTo-Json -Compress) -TimeoutSec 10
    }
    function Get-JobState([string]$id) {
        Invoke-RestMethod -Uri "$base/jobs/$id" -Headers $headers -TimeoutSec 10
    }
    function Check-Events([string]$id, [string]$expected) {
        $events = Invoke-RestMethod -Uri "$base/jobs/$id/events" -Headers $headers -TimeoutSec 10
        Check (($events.items.status -join ',') -eq $expected) "durable event order: $expected"
        for ($i=0; $i -lt @($events.items).Count; $i++) {
            if ($events.items[$i].sequence -ne ($i+1)) { throw "Non-contiguous event sequence" }
        }
        $tail = Invoke-RestMethod -Uri "$base/jobs/$id/events?after=1" -Headers $headers -TimeoutSec 10
        Check (@($tail.items).Count -eq (@($events.items).Count-1)) "event replay cursor honored"
    }
    $key = [guid]::NewGuid().ToString()
    $job = Start-JobRequest 'defective' $key
    Check ($job.status -eq 'queued') "job queued via API"
    $duplicate = Start-JobRequest 'defective' $key
    Check ($duplicate.id -eq $job.id) "job creation idempotent"
    $conflict = 200
    try { Start-JobRequest 'clean' $key | Out-Null }
    catch {
        if (-not $_.Exception.Response) { throw }
        $conflict = [int]$_.Exception.Response.StatusCode
    }
    Check ($conflict -eq 409) "conflicting job key rejected"
    & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage
    $finished = Get-JobState $job.id
    Check ($finished.status -eq 'completed') "queued job dispatched to real isolated browser and committed"
    $detail = Invoke-RestMethod -Uri "$base/runs/$($job.id)" -Headers $headers -TimeoutSec 10
    Check (@($detail.report.worker.findings).Count -eq 2) "job report committed under same UUID"
    Check-Events $job.id 'queued,running,completed'
    $queued = Start-JobRequest 'clean' ([guid]::NewGuid().ToString())
    $cancelled = Invoke-RestMethod -Method Post -Uri "$base/jobs/$($queued.id)/cancel" -Headers $headers -TimeoutSec 10
    Check ($cancelled.status -eq 'cancelled') "queued job cancelled without browser"
    Check-Events $queued.id 'queued,cancelled'

    # Claim/cancellation transaction control: no browser is launched in this case.
    $running = Start-JobRequest 'clean' ([guid]::NewGuid().ToString())
    $claim = (Docker @compose exec -T api python -m qaforge.m1_jobs claim) | ConvertFrom-Json
    Check ($claim.id -eq $running.id) "worker claimed queued job"
    $second = Docker @compose exec -T api python -m qaforge.m1_jobs claim
    Check (($second -join '') -eq 'null') "second worker cannot claim active job"
    $cancelling = Invoke-RestMethod -Method Post -Uri "$base/jobs/$($running.id)/cancel" -Headers $headers -TimeoutSec 10
    Check ($cancelling.status -eq 'cancelling') "claimed job enters cancelling"
    $cancelDenied = (Docker @compose exec -T api python -m qaforge.m1_jobs authorize-start $claim.id $claim.lease_token) | ConvertFrom-Json
    Check (-not $cancelDenied.authorized -and $cancelDenied.reason -eq 'cancel_requested') "cancel request blocks browser start authorization"
    Docker @compose exec -T api python -m qaforge.m1_jobs finish $claim.id $claim.lease_token --stopped --failed | Out-Null
    Check ((Get-JobState $running.id).status -eq 'cancelled') "worker acknowledged cancellation"
    Check-Events $running.id 'queued,running,cancelling,cancelled'

    # Simulate the precise claim-before-create pause using the same real host
    # mutex. A different PowerShell process must not recover or claim.
    . (Join-Path $PSScriptRoot 'DispatcherLock.ps1')
    $raceMutex = New-QAForgeDispatcherMutex $project
    $raceOwned = $false
    $contender = $null
    try {
        $raceOwned = $raceMutex.WaitOne(0)
        if (-not $raceOwned) { throw 'Cannot acquire disposable race control mutex' }
        $lost = Start-JobRequest 'clean' ([guid]::NewGuid().ToString())
        $claim = (Docker @compose exec -T api python -m qaforge.m1_jobs claim) | ConvertFrom-Json
        Check ($claim.id -eq $lost.id) "lease recovery control claimed"
        $permitted = (Docker @compose exec -T api python -m qaforge.m1_jobs authorize-start $claim.id $claim.lease_token) | ConvertFrom-Json
        Check ($permitted.authorized -and $permitted.reason -eq 'running') "current lease authorizes inert container startup"
        $wrong = (Docker @compose exec -T api python -m qaforge.m1_jobs authorize-start $claim.id ([guid]::NewGuid().ToString())) | ConvertFrom-Json
        Check (-not $wrong.authorized -and $wrong.reason -eq 'stale_lease') "wrong lease token cannot authorize browser start"
        $waiting = Start-JobRequest 'clean' ([guid]::NewGuid().ToString())
        # Force expiration deterministically in the disposable test database only.
        Docker @compose exec -T db psql -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c "UPDATE fixture_jobs SET lease_until=clock_timestamp()-interval '1 second' WHERE id='$($lost.id)';" | Out-Null
        $expired = Get-JobState $lost.id
        Check ($expired.status -eq 'failed' -and $expired.failure_code -eq 'lease_expired') "expired lease fails closed"
        $blocked = Docker @compose exec -T api python -m qaforge.m1_jobs claim
        Check (($blocked -join '') -eq 'null') "expired lease blocks subsequent dispatch"
        Write-Host "[EXPECTED REJECTION] expired lease completion rejected (exit 2 expected)"
        & docker.exe @compose exec -T api python -m qaforge.m1_jobs finish $claim.id $claim.lease_token --stopped --failed
        Check ($LASTEXITCODE -eq 2) "expired lease completion rejected"
        $denied = (Docker @compose exec -T api python -m qaforge.m1_jobs authorize-start $claim.id $claim.lease_token) | ConvertFrom-Json
        Check (-not $denied.authorized -and $denied.reason -eq 'stale_lease') "expired lease cannot authorize delayed browser start"
        $contender = Start-Job -ScriptBlock {
            param($repoRoot,$testProject,$artifactRoot,$image,$port,$apiToken,$dbPassword)
            $ErrorActionPreference = 'Stop'
            Set-Location -LiteralPath $repoRoot
            $env:QAFORGE_API_PORT = $port
            $env:QAFORGE_API_TOKEN = $apiToken
            $env:QAFORGE_DB_PASSWORD = $dbPassword
            & ./scripts/Invoke-M1Worker.ps1 -Project $testProject -ArtifactRoot $artifactRoot -WorkerImage $image -WarningAction Stop
        } -ArgumentList @((Get-Location).Path,$project,$root,$workerImage,$env:QAFORGE_API_PORT,$env:QAFORGE_API_TOKEN,$env:QAFORGE_DB_PASSWORD)
        $contenderDone = Wait-Job -Job $contender -Timeout 15
        Check ($null -ne $contenderDone -and $contender.State -eq 'Completed') "competing dispatcher returns while original host owner is paused"
        Receive-Job -Job $contender -ErrorAction Stop
        $stillExpired = Get-JobState $lost.id
        Check ($stillExpired.failure_code -eq 'lease_expired' -and (Get-JobState $waiting.id).status -eq 'queued') "expired lease cannot be reconciled while original host owner holds mutex"
        $oldContainers = Docker ps -a --filter "name=^/qaforge-job-$($lost.id)$" --format '{{.ID}}'
        $nextContainers = Docker ps -a --filter "name=^/qaforge-job-$($waiting.id)$" --format '{{.ID}}'
        Check (-not ($oldContainers -join '').Trim() -and -not ($nextContainers -join '').Trim()) "paused-start race produces no browser containers"
    }
    finally {
        if ($null -ne $contender) {
            if ($contender.State -in @('Running','NotStarted')) { Stop-Job -Job $contender -ErrorAction SilentlyContinue }
            Remove-Job -Job $contender -Force -ErrorAction SilentlyContinue
        }
        if ($raceOwned) { $raceMutex.ReleaseMutex() }
        $raceMutex.Dispose()
    }
    # No container was created for this synthetic lease control.
    Docker @compose exec -T api python -m qaforge.m1_jobs recover $lost.id --verified-container-removed | Out-Null
    & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage
    Check ((Get-JobState $waiting.id).status -eq 'completed') "dispatch resumes after verified recovery"
    Check-Events $lost.id 'queued,running,failed,failed'
    Check-Events $waiting.id 'queued,running,completed'

    Docker @compose down
    Docker @compose up -d --wait
    Check ((Get-JobState $job.id).status -eq 'completed') "job state survived service recreation"
    Check-Events $job.id 'queued,running,completed'
    # UI test browser is not the autonomous engine. It reaches the local API
    # only on the test project's internal Compose network.
    Docker run --rm --init --network "$($project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $workerImage python -m pytest -q -p no:cacheprovider backend/tests/dashboard_acceptance.py
    Check $true "real browser dashboard acceptance passed"
    Docker build @buildFlags -f infra/Dockerfile.m0 --target export-tests -t $exportImage .
    $exportBuilt = $true
    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m $exportImage python -m pytest -q -p no:cacheprovider backend/tests/export_acceptance.py
    Check $true "generated navigation and form TypeScript regressions distinguish defective and clean fixtures"
    # Focused replay: four real browser jobs, same queue and isolated dispatcher.
    $source = Invoke-RestMethod -Uri "$base/runs/$($job.id)" -Headers $headers -TimeoutSec 10
    $before = Invoke-RestMethod -Uri "$base/runs" -Headers $headers -TimeoutSec 10
    function Get-Activity([string]$id) {
        $items = @()
        $cursor = 0
        do {
            $batch = Invoke-RestMethod -Uri "$base/jobs/$id/activity?after=$cursor" -Headers $headers -TimeoutSec 10
            $page = @($batch.items)
            $items += $page
            if ($page.Count -gt 0) { $cursor = $page[-1].sequence }
            if ($items.Count -gt 400) { throw 'Activity exceeded bounds' }
        } while ($page.Count -eq 100)
        return $items
    }
    $activity = @(Get-Activity $job.id)
    Check ($activity.Count -gt 0 -and $activity[-1].kind -eq 'run_finished' -and $activity[-1].status -eq 'completed' -and $activity[-1].actions -eq $source.report.worker.actions) "activity terminal event matches real full report"
    Check (@($activity | Where-Object kind -eq 'state_discovered').Count -eq 5 -and @($activity | Where-Object kind -eq 'finding_confirmed').Count -eq 2) "activity matches observed graph and findings"
    Check ((@($activity | Where-Object kind -eq 'navigation_started').Count + 1) -eq $source.report.worker.actions -and @($activity | Where-Object kind -eq 'navigation_verified').Count -eq @($activity | Where-Object kind -eq 'navigation_started').Count) "activity navigation and semantic events match actual action count"
    Check (@($activity | Where-Object kind -eq 'semantic_action_started').Count -eq 1 -and @($activity | Where-Object kind -eq 'semantic_action_verified').Count -eq 1 -and $null -eq ($activity | Where-Object kind -eq 'semantic_action_verified').http_status) "verified same-route action persisted without fictitious HTTP response"
    $contiguous = $true
    for ($i=0; $i -lt $activity.Count; $i++) {
        if ($activity[$i].sequence -ne ($i+1)) { $contiguous = $false }
    }
    $tail = Invoke-RestMethod -Uri "$base/jobs/$($job.id)/activity?after=$($activity.Count-1)" -Headers $headers -TimeoutSec 10
    Check ($contiguous -and @($tail.items).Count -eq 1 -and $tail.items[0].sequence -eq $activity.Count) "activity cursor and sequence are contiguous"
    $fullState = Get-JobState $job.id
    Check ([DateTimeOffset]$activity[-1].received_at -le [DateTimeOffset]$fullState.updated_at) "activity committed before job completion"
    $late = @{sequence=1;kind='navigation_started';url='http://qaforge-demo.invalid/';http_status=$null;attempt=$null;actions=1;status=$null}
    Write-Host "[EXPECTED REJECTION] terminal job rejects activity ingestion (exit 2 expected)"
    ConvertTo-Json -InputObject @($late) -Compress | & docker.exe @compose exec -T api python -m qaforge.m1_activity $job.id ([guid]::NewGuid().ToString())
    Check ($LASTEXITCODE -eq 2) "terminal job rejects activity ingestion"
    $cleanActivity = @(Get-Activity $waiting.id)
    Check ($cleanActivity.Count -gt 0 -and $cleanActivity[-1].status -eq 'completed' -and @($cleanActivity | Where-Object kind -eq 'anomaly_detected').Count -eq 0 -and @($cleanActivity | Where-Object kind -eq 'finding_confirmed').Count -eq 0) "clean activity has no false anomalies"
    $replayIds = @()
    foreach ($finding in $source.report.worker.findings) {
        $route = "$base/runs/$($job.id)/findings/$($finding.state_id)/replay"
        foreach ($mode in @('defective','clean')) {
            $h = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
            $body = @{mode=$mode} | ConvertTo-Json -Compress
            $replay = Invoke-RestMethod -Method Post -Uri $route -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
            Check ($replay.status -eq 'queued' -and $replay.source_run_id -eq $job.id -and $replay.source_state_id -eq $finding.state_id) "$mode focused replay queued with source"
            $duplicate = Invoke-RestMethod -Method Post -Uri $route -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
            Check ($duplicate.id -eq $replay.id) "focused replay idempotency"
            & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
            Check $true "focused replay dispatcher emitted no warnings"
            $result = Get-JobState $replay.id
            $expected = if ($mode -eq 'defective') { 'reproduced' } else { 'not_observed' }
            Check ($result.status -eq 'completed' -and $result.replay_result.outcome -eq $expected) "focused replay: $expected"
            Check (@($result.replay_result.observations).Count -eq 2 -and $result.replay_result.actions -eq (2*(1+@($finding.path).Count))) "only recorded path replayed twice"
            Check (($result.replay_result.path -join ',') -ceq ($finding.path -join ',')) "focused replay path preserved"
            Check-Events $replay.id 'queued,running,completed'
            $activity = @(Get-Activity $replay.id)
            Check ($activity.Count -gt 0 -and $activity[-1].kind -eq 'run_finished' -and $activity[-1].status -eq 'completed' -and $activity[-1].actions -eq $result.replay_result.actions) "focused replay activity matches actual action count"
            Check (@($activity | Where-Object kind -eq 'replay_started').Count -eq 2 -and @($activity | Where-Object kind -eq 'replay_observed').Count -eq 2 -and @($activity | Where-Object kind -eq 'state_discovered').Count -eq 0) "focused activity records two replays without exploration"
            $replayIds += $replay.id
        }
    }
    $after = Invoke-RestMethod -Uri "$base/runs" -Headers $headers -TimeoutSec 10
    Check (@($before.items).Count -eq @($after.items).Count) "replays do not create or overwrite full reports"
    $again = Invoke-RestMethod -Uri "$base/runs/$($job.id)" -Headers $headers -TimeoutSec 10
    Check ($again.report_sha256 -eq $source.report_sha256) "original source report unchanged"
    Docker @compose down
    Docker @compose up -d --wait
    foreach ($replayId in $replayIds) {
        $result = Get-JobState $replayId
        Check ($result.status -eq 'completed' -and $null -ne $result.replay_result) "focused replay result survived service recreation"
        $activity = @(Get-Activity $replayId)
        Check ($activity.Count -gt 0 -and $activity[-1].kind -eq 'run_finished' -and $activity[-1].actions -eq $result.replay_result.actions) "focused replay activity survived service recreation"
    }
    # Each operator limit is enforced by an actual isolated worker.
    $limitedIds = @()
    foreach ($case in @(
        @{field='max_actions';value=1},
        @{field='max_states';value=1},
        @{field='max_requests';value=1},
        @{field='seconds';value=1}
    )) {
        $body = @{mode='defective';max_actions=60;max_states=10;max_requests=100;seconds=45}
        $body[$case.field] = $case.value
        $h = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
        $limited = Invoke-RestMethod -Method Post -Uri "$base/jobs" -Headers $h -ContentType 'application/json' -Body ($body | ConvertTo-Json -Compress) -TimeoutSec 10
        $field = $case.field
        Check ($limited.status -eq 'queued' -and $limited.$field -eq $case.value) "$field budget persisted at submission"
        & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
        $result = Get-JobState $limited.id
        Check ($result.status -eq 'failed' -and $result.failure_code -eq 'budget_exhausted') "$field exhaustion explicitly marked incomplete"
        $local = Get-Content -Raw -LiteralPath (Join-Path (Join-Path $root $limited.id) 'report.json') | ConvertFrom-Json
        if ($field -eq 'seconds') {
            Check ($local.supervisor.status -eq 'budget_exhausted' -or ($local.supervisor.status -eq 'worker_failed' -and $local.worker.status -eq 'budget_exhausted')) "supervised time budget reached"
        } else {
            Check ($local.worker.status -eq 'budget_exhausted' -and $local.worker.actions -le $body.max_actions -and $local.worker.requests -le $body.max_requests -and @($local.worker.states).Count -le $body.max_states) "$field partial report respects all limits"
            Check ($null -ne $result.frontier -and -not $result.frontier.navigation_complete -and $result.frontier.states_observed -eq @($local.worker.states).Count -and $result.frontier.transitions_verified -eq @($local.worker.transitions).Count -and @($result.frontier.pending).Count -gt 0) "$field partial frontier persisted without success report"
        }
        Expect-Http "$base/runs/$($limited.id)" 404 $headers
        $activity = @(Get-Activity $limited.id)
        Check (@($activity | Where-Object { $_.actions -gt $body.max_actions -or $_.status -eq 'completed' }).Count -eq 0) "incomplete activity has no success claim or action overrun"
        $limitedIds += $limited.id
    }
    $normal = Start-JobRequest 'clean' ([guid]::NewGuid().ToString())
    & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
    $normalResult = Get-JobState $normal.id
    Check ($normalResult.status -eq 'completed') "queue continues after budget exhaustion"
    Check ($normalResult.max_actions -eq 60 -and $normalResult.max_states -eq 10 -and $normalResult.max_requests -eq 100 -and $normalResult.seconds -eq 45) "default budgets preserved"
    Docker @compose down
    Docker @compose up -d --wait
    foreach ($limitedId in $limitedIds) {
        $result = Get-JobState $limitedId
        Check ($result.status -eq 'failed' -and $result.failure_code -eq 'budget_exhausted') "incomplete budget outcome survived service recreation"
        if ($result.seconds -ne 1) { Check ($null -ne $result.frontier -and -not $result.frontier.navigation_complete -and @($result.frontier.pending).Count -gt 0) "partial frontier survived service recreation" }
    }
    # Project grouping: real execution, source association and persistence.
    $defaultProject = '00000000-0000-4000-8000-000000000001'
    $projectHeaders = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $projectBody = @{name='Fixture regression workspace';max_actions=50;seconds=40} | ConvertTo-Json -Compress
    $workspace = Invoke-RestMethod -Method Post -Uri "$base/projects" -Headers $projectHeaders -ContentType 'application/json' -Body $projectBody -TimeoutSec 10
    Check ($workspace.id -ne $defaultProject -and $workspace.max_actions -eq 50 -and $workspace.seconds -eq 40) "project defaults persisted"
    Check ($workspace.scope.origin -eq 'http://qaforge-demo.invalid' -and ($workspace.scope.methods -join ',') -eq 'GET' -and -not $workspace.scope.external_targets -and @($workspace.scope.routes).Count -eq 4) "project scope fixed to isolated fixture"
    $duplicate = Invoke-RestMethod -Method Post -Uri "$base/projects" -Headers $projectHeaders -ContentType 'application/json' -Body $projectBody -TimeoutSec 10
    Check ($duplicate.id -eq $workspace.id) "project creation idempotent"
    $projectJobHeaders = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $projectJobBody = @{mode='defective';project_id=$workspace.id} | ConvertTo-Json -Compress
    $pj = Invoke-RestMethod -Method Post -Uri "$base/jobs" -Headers $projectJobHeaders -ContentType 'application/json' -Body $projectJobBody -TimeoutSec 10
    Check ($pj.project_id -eq $workspace.id -and $pj.max_actions -eq 50 -and $pj.seconds -eq 40) "job inherits selected project defaults"
    & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
    $pjResult = Get-JobState $pj.id
    Check ($pjResult.status -eq 'completed' -and $pjResult.project_id -eq $workspace.id) "real project job completed"
    $pr = Invoke-RestMethod -Uri "$base/runs/$($pj.id)" -Headers $headers -TimeoutSec 10
    Check ($pr.project_id -eq $workspace.id -and @($pr.report.worker.findings).Count -eq 2) "report associated with project"
    $projectRuns = Invoke-RestMethod -Uri "$base/runs?project_id=$($workspace.id)" -Headers $headers -TimeoutSec 10
    Check (@($projectRuns.items).Count -eq 1 -and $projectRuns.items[0].id -eq $pj.id) "project report filter"
    $defaultRuns = Invoke-RestMethod -Uri "$base/runs?project_id=$defaultProject" -Headers $headers -TimeoutSec 10
    Check (@($defaultRuns.items).Count -gt 0 -and @($defaultRuns.items | Where-Object project_id -ne $defaultProject).Count -eq 0) "default reports preserved and filtered"
    $finding = $pr.report.worker.findings[0]
    $rh = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $rp = Invoke-RestMethod -Method Post -Uri "$base/runs/$($pj.id)/findings/$($finding.state_id)/replay" -Headers $rh -ContentType 'application/json' -Body '{"mode":"clean"}' -TimeoutSec 10
    Check ($rp.project_id -eq $workspace.id -and $rp.max_actions -eq 50) "focused replay inherits source project"
    & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
    $rpResult = Get-JobState $rp.id
    Check ($rpResult.status -eq 'completed' -and $rpResult.replay_result.outcome -eq 'not_observed') "project focused replay completed"
    $projectJobs = Invoke-RestMethod -Uri "$base/jobs?project_id=$($workspace.id)" -Headers $headers -TimeoutSec 10
    Check (@($projectJobs.items).Count -eq 2 -and @($projectJobs.items | Where-Object project_id -ne $workspace.id).Count -eq 0) "project job filter includes replay"
    Expect-Http "$base/projects" 401 @{}
    Expect-Http "$base/jobs?project_id=$([guid]::NewGuid())" 404 $headers
    Docker @compose down
    Docker @compose up -d --wait
    $persistedProject = Invoke-RestMethod -Uri "$base/projects/$($workspace.id)" -Headers $headers -TimeoutSec 10
    Check ($persistedProject.name -eq $workspace.name -and $persistedProject.max_actions -eq 50) "project configuration survived service recreation"
    $persistedRuns = Invoke-RestMethod -Uri "$base/runs?project_id=$($workspace.id)" -Headers $headers -TimeoutSec 10
    Check (@($persistedRuns.items).Count -eq 1 -and $persistedRuns.items[0].id -eq $pj.id) "project report association survived recreation"
    $persistedJobs = Invoke-RestMethod -Uri "$base/jobs?project_id=$($workspace.id)" -Headers $headers -TimeoutSec 10
    Check (@($persistedJobs.items).Count -eq 2) "project job association survived recreation"
    # Explicit form scope: real POSTs are limited to synthetic stateless cases.
    $formHeaders = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $formProject = Invoke-RestMethod -Method Post -Uri "$base/projects" -Headers $formHeaders -ContentType 'application/json' -Body '{"name":"Form contract workspace","scope_version":"http-demo-form-v1"}' -TimeoutSec 10
    Check ($formProject.scope.version -eq 'http-demo-form-v1' -and ($formProject.scope.methods -join ',') -eq 'GET,POST' -and ($formProject.scope.write_routes -join ',') -eq '/form-submit' -and -not $formProject.scope.external_targets) "explicit synthetic form scope persisted"
    $readOnlyForms = Invoke-RestMethod -Uri "$base/runs/$($pj.id)/forms" -Headers $headers -TimeoutSec 10
    Check ($null -eq $readOnlyForms.suite -and -not $pr.report.worker.transport_audit.form_posts) "read-only project does not submit forms"
    $formRuns = @()
    foreach ($mode in @('defective','clean')) {
        $h = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
        $body = @{mode=$mode;project_id=$formProject.id} | ConvertTo-Json -Compress
        $formJob = Invoke-RestMethod -Method Post -Uri "$base/jobs" -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
        & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
        $formState = Get-JobState $formJob.id
        Check ($formState.status -eq 'completed' -and $formState.project_id -eq $formProject.id) "$mode form-enabled job completed"
        $formReport = Invoke-RestMethod -Uri "$base/runs/$($formJob.id)" -Headers $headers -TimeoutSec 10
        $formApi = Invoke-RestMethod -Uri "$base/runs/$($formJob.id)/forms" -Headers $headers -TimeoutSec 10
        $cases = @($formApi.suite.cases)
        Check ($formApi.suite.contract -eq 'http-demo-form-v1' -and $cases.Count -eq 6 -and ($cases.id -join ',') -eq 'required,invalid-email,below-min,at-min,at-max,conflict') "$mode six deterministic form cases"
        Check (($cases.expected -join ',') -eq '400,400,400,200,200,409' -and ($cases[0].observed -eq 400) -and ($cases[1].observed -eq 400) -and ($cases[2].observed -eq 400) -and ($cases[4].observed -eq 200) -and ($cases[5].observed -eq 409) -and @($cases | Where-Object { $_.expected -in @(400,409) -and $_.classification -ne 'passed' }).Count -eq 0) "$mode expected validation and boundaries pass"
        $confirmed = @($cases | Where-Object classification -eq 'confirmed')
        if ($mode -eq 'defective') {
            Check ($confirmed.Count -eq 1 -and $confirmed[0].id -eq 'at-min' -and $confirmed[0].observed -eq 500 -and ($confirmed[0].replays -join ',') -eq '500,500') "HTTP 500 contract defect confirmed by two real reproductions"
            $formEvidence = @($confirmed[0].evidence)
            Check ($formEvidence.Count -eq 1 -and $formEvidence[0].replay -eq 2 -and $null -eq $confirmed[0].evidence_omission) "confirmed form evidence attached to second matching replay"
            $item = $formEvidence[0]
            $file = Join-Path (Join-Path $root $formJob.id) $item.file
            Check ((Get-Item -LiteralPath $file).Length -eq $item.bytes -and (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $item.sha256) "local form PNG integrity verified"
            $partial = @()
            foreach ($nav in $formReport.report.worker.findings) {
                foreach ($ev in $nav.evidence) {
                    $bytes = [IO.File]::ReadAllBytes((Join-Path (Join-Path $root $formJob.id) $ev.file))
                    $partial += @{sha256=$ev.sha256;base64=[Convert]::ToBase64String($bytes)}
                }
            }
            Write-Host "[EXPECTED REJECTION] incomplete bundle missing form PNG rejected (exit 2 expected)"
            ConvertTo-Json -InputObject @($partial) -Compress | & docker.exe @compose exec -T api python -m qaforge.m1_evidence $formJob.id
            Check ($LASTEXITCODE -eq 2) "incomplete bundle missing form PNG rejected"
            & ./scripts/Import-M1Evidence.ps1 -Project $project -RunId $formJob.id -Folder (Join-Path $root $formJob.id)
            Check $true "complete three-image evidence bundle reimport is idempotent"
            $expectedPosts = 8
            $expectedNav = 2
        } else {
            Check (@($cases | Where-Object classification -ne 'passed').Count -eq 0) "clean form contract has no false positives"
            Check (@($cases | Where-Object { @($_.evidence).Count -gt 0 }).Count -eq 0) "clean form cases have no defect PNG"
            $expectedPosts = 6
            $expectedNav = 0
        }
        $worker = $formReport.report.worker
        Check ($worker.transport_audit.form_posts -eq $expectedPosts -and $worker.transport_audit.denied -eq 0 -and $worker.transport_audit.budget_denied -eq 0 -and $worker.actions -le 60 -and $worker.requests -le 100) "$mode actual POST audit and budgets"
        $events = @(Get-Activity $formJob.id)
        Check (@($events | Where-Object kind -eq 'form_submitted').Count -eq $expectedPosts -and @($events | Where-Object kind -eq 'form_finding_confirmed').Count -eq $confirmed.Count) "$mode form telemetry matches actual responses"
        Check (@($worker.states).Count -eq 5 -and @($worker.transitions).Count -eq 8 -and @($worker.transitions | Where-Object kind -eq 'verified_click').Count -eq 7 -and @($worker.findings).Count -eq $expectedNav) "$mode original navigation oracles and added semantic state preserved"
        $formRuns += @{id=$formJob.id;mode=$mode;confirmed=$confirmed.Count}
    }
    Docker @compose down
    Docker @compose up -d --wait
    foreach ($r in $formRuns) {
        $formApi = Invoke-RestMethod -Uri "$base/runs/$($r.id)/forms" -Headers $headers -TimeoutSec 10
        Check (@($formApi.suite.cases).Count -eq 6 -and @($formApi.suite.cases | Where-Object classification -eq 'confirmed').Count -eq $r.confirmed) "$($r.mode) form results survived service recreation"
    }
    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/forms_policy_acceptance.py
    Check $true "form generator and independent write policy acceptance passed"
    # Focused form replay: both outcomes, no full report, strict synthetic POST policy.
    $formSourceId = ($formRuns | Where-Object mode -eq 'defective').id
    $formSource = Invoke-RestMethod -Uri "$base/runs/$formSourceId" -Headers $headers -TimeoutSec 10
    $formReplayIds = @()
    foreach ($mode in @('defective','clean')) {
        $h = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
        $route = "$base/runs/$formSourceId/forms/at-min/replay"
        $body = @{mode=$mode} | ConvertTo-Json -Compress
        $job = Invoke-RestMethod -Method Post -Uri $route -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
        Check ($job.status -eq 'queued' -and $job.source_run_id -eq $formSourceId -and $job.source_state_id -eq 'form:at-min' -and $job.project_id -eq $formProject.id) "$mode focused form replay queued with source"
        $duplicate = Invoke-RestMethod -Method Post -Uri $route -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
        Check ($duplicate.id -eq $job.id) "focused form replay idempotency"
        & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
        $result = Get-JobState $job.id
        $outcome = if ($mode -eq 'defective') { 'reproduced' } else { 'not_observed' }
        $code = if ($mode -eq 'defective') { 500 } else { 200 }
        Check ($result.status -eq 'completed' -and $result.replay_result.kind -eq 'form' -and $result.replay_result.outcome -eq $outcome -and $result.replay_result.case_id -eq 'at-min') "$mode focused form replay: $outcome"
        Check (($result.replay_result.observations -join ',') -eq "$code,$code" -and $result.replay_result.expected_status -eq 200 -and $result.replay_result.original_status -eq 500 -and $result.replay_result.actions -eq 8) "focused form replay observed exactly two responses and eight actions"
        $rawReplay = Get-Content -Raw -LiteralPath (Join-Path (Join-Path $root $job.id) 'report.json') | ConvertFrom-Json
        Check ($rawReplay.worker.transport_audit.form_posts -eq 2 -and $rawReplay.worker.transport_audit.denied -eq 0 -and $rawReplay.worker.transport_audit.budget_denied -eq 0 -and @($rawReplay.worker.states).Count -eq 0 -and @($rawReplay.worker.transitions).Count -eq 0) "focused form replay executed only two approved submissions without exploration"
        $activity = @(Get-Activity $job.id)
        Check (@($activity | Where-Object kind -eq 'form_submitted').Count -eq 2 -and @($activity | Where-Object kind -eq 'state_discovered').Count -eq 0 -and $activity[-1].status -eq 'completed') "focused form activity matches real execution"
        Expect-Http "$base/runs/$($job.id)" 404 $headers
        $formReplayIds += $job.id
    }
    $afterForm = Invoke-RestMethod -Uri "$base/runs/$formSourceId" -Headers $headers -TimeoutSec 10
    Check ($afterForm.report_sha256 -eq $formSource.report_sha256) "original form report unchanged"
    $formFullReports = Invoke-RestMethod -Uri "$base/runs?project_id=$($formProject.id)" -Headers $headers -TimeoutSec 10
    Check (@($formFullReports.items).Count -eq 2) "focused form replay does not add full reports"
    Docker @compose down
    Docker @compose up -d --wait
    foreach ($id in $formReplayIds) {
        $result = Get-JobState $id
        Check ($result.status -eq 'completed' -and $result.replay_result.kind -eq 'form' -and @($result.replay_result.observations).Count -eq 2) "focused form replay outcome survived service recreation"
    }
    # Actual in-flight cancellation. A separate acceptance-only image holds
    # a real form browser context after emitting its first verified response.
    Docker build @buildFlags -f infra/Dockerfile.m0 --target live-cancel-tests -t $cancelImage .
    $cancelBuilt = $true
    $h = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $body = @{mode='clean';project_id=$formProject.id} | ConvertTo-Json -Compress
    $liveJob = Invoke-RestMethod -Method Post -Uri "$base/jobs" -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
    $liveContainer = "qaforge-job-$($liveJob.id)"
    $containers += $liveContainer
    $h = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $nextJob = Invoke-RestMethod -Method Post -Uri "$base/jobs" -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
    $containers += "qaforge-job-$($nextJob.id)"
    $liveDispatcher = Start-Job -ScriptBlock {
        param($repoRoot,$testProject,$artifactRoot,$image,$port,$apiToken,$dbPassword)
        $ErrorActionPreference = 'Stop'
        Set-Location -LiteralPath $repoRoot
        $env:QAFORGE_API_PORT = $port
        $env:QAFORGE_API_TOKEN = $apiToken
        $env:QAFORGE_DB_PASSWORD = $dbPassword
        & ./scripts/Invoke-M1Worker.ps1 -Project $testProject -ArtifactRoot $artifactRoot -WorkerImage $image -WarningAction Stop
    } -ArgumentList @((Get-Location).Path,$project,$root,$cancelImage,$env:QAFORGE_API_PORT,$env:QAFORGE_API_TOKEN,$env:QAFORGE_DB_PASSWORD)
    $readyDeadline = [DateTime]::UtcNow.AddSeconds(35)
    $observed = $false
    do {
        $state = Get-JobState $liveJob.id
        if ($state.status -in @('failed','cancelled','completed') -or $liveDispatcher.State -in @('Failed','Stopped','Completed')) {
            throw "Live cancellation control ended before a real active form response"
        }
        $liveEvents = @(Get-Activity $liveJob.id)
        if (@($liveEvents | Where-Object kind -eq 'form_submitted').Count -ge 1 -and $state.status -eq 'running') {
            $observed = $true
            break
        }
        Start-Sleep -Milliseconds 150
    } while ([DateTime]::UtcNow -lt $readyDeadline)
    Check ($observed -and @($liveEvents | Where-Object kind -eq 'run_finished').Count -eq 0) "live cancellation observed a real form response before browser completion"
    $processes = & docker.exe top $liveContainer -eo pid,comm
    Check ($LASTEXITCODE -eq 0 -and (($processes -join "`n") -match '(?im)^\s*\d+\s+(chrome|chromium)(\S*)\s*$')) "actual Chromium processes observed in active worker container"
    Check ((Get-JobState $nextJob.id).status -eq 'queued') "next job remains queued while active browser owns lease"
    & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
    Check ((Get-JobState $liveJob.id).status -eq 'running' -and (Get-JobState $nextJob.id).status -eq 'queued') "second dispatcher cannot claim while real browser is running"
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $cancelled = Invoke-RestMethod -Method Post -Uri "$base/jobs/$($liveJob.id)/cancel" -Headers $headers -TimeoutSec 5
    Check ($cancelled.status -eq 'cancelling') "live API cancellation requests actual worker stop"
    $gone = $false
    $terminal = $false
    do {
        $remaining = & docker.exe ps -a --filter "name=^/$liveContainer$" --format '{{.ID}}'
        if ($LASTEXITCODE -ne 0) { throw "Cannot verify container removal" }
        $gone = -not ($remaining -join '')
        $state = Get-JobState $liveJob.id
        $terminal = $state.status -eq 'cancelled'
        if ($gone -and $terminal) { break }
        Start-Sleep -Milliseconds 100
    } while ($clock.Elapsed.TotalSeconds -lt 5)
    $clock.Stop()
    $elapsed = [Math]::Round($clock.Elapsed.TotalSeconds, 3)
    Check ($gone -and $terminal -and $clock.Elapsed.TotalSeconds -lt 5) "live browser container removed and cancellation acknowledged in $elapsed seconds (<5)"
    $done = Wait-Job -Job $liveDispatcher -Timeout 10
    if ($null -eq $done -or $liveDispatcher.State -ne 'Completed') { throw "Live dispatcher did not exit normally" }
    Receive-Job -Job $liveDispatcher -ErrorAction Stop
    Remove-Job -Job $liveDispatcher
    $liveDispatcher = $null
    Check-Events $liveJob.id 'queued,running,cancelling,cancelled'
    Expect-Http "$base/runs/$($liveJob.id)" 404 $headers
    Check ((Get-JobState $nextJob.id).status -eq 'queued') "cancelled browser releases lease without dispatching a second job implicitly"
    & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
    $nextState = Get-JobState $nextJob.id
    Check ($nextState.status -eq 'completed') "next job completes on unmodified worker after live cancellation"
    $nextResult = Invoke-RestMethod -Uri "$base/runs/$($nextJob.id)/forms" -Headers $headers -TimeoutSec 10
    Check (@($nextResult.suite.cases).Count -eq 6 -and @($nextResult.suite.cases | Where-Object classification -ne 'passed').Count -eq 0) "next real form execution has six passing cases"
    $cancelEvidence = @{job_id=$liveJob.id;next_job_id=$nextJob.id;browser_observed=$observed;container_removed=$gone;terminal_status=$state.status;stop_elapsed_seconds=$elapsed;limit_seconds=5;prior_form_responses=@($liveEvents | Where-Object kind -eq 'form_submitted').Count}
    ConvertTo-Json -InputObject $cancelEvidence -Depth 4 | Set-Content -LiteralPath (Join-Path $root 'live-cancellation.json') -Encoding UTF8
    $containers = @($containers | Where-Object { $_ -ne $liveContainer -and $_ -ne "qaforge-job-$($nextJob.id)" })
    # Force termination of the host dispatcher while a real paused Chromium
    # worker owns its lease. The interrupted job is quarantined, never retried.
    $lostHeaders = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $lostBody = @{mode='clean';project_id=$formProject.id} | ConvertTo-Json -Compress
    $lostJob = Invoke-RestMethod -Method Post -Uri "$base/jobs" -Headers $lostHeaders -ContentType 'application/json' -Body $lostBody -TimeoutSec 10
    $lostContainer = "qaforge-job-$($lostJob.id)"
    $containers += $lostContainer
    $recoveryHeaders = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $successorJob = Invoke-RestMethod -Method Post -Uri "$base/jobs" -Headers $recoveryHeaders -ContentType 'application/json' -Body $lostBody -TimeoutSec 10
    $containers += "qaforge-job-$($successorJob.id)"
    $dispatcherOut = Join-Path $root 'lost-dispatcher.stdout.log'
    $dispatcherErr = Join-Path $root 'lost-dispatcher.stderr.log'
    $dispatcherArgs = @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + (Resolve-Path './scripts/Invoke-M1Worker.ps1').Path + '"'),'-Project',$project,'-ArtifactRoot',('"' + $root + '"'),'-WorkerImage',$cancelImage)
    $lostDispatcherProcess = Start-Process -FilePath 'powershell.exe' -ArgumentList $dispatcherArgs -PassThru -RedirectStandardOutput $dispatcherOut -RedirectStandardError $dispatcherErr -WindowStyle Hidden
    $lossReadyDeadline = [DateTime]::UtcNow.AddSeconds(35)
    $lossObserved = $false
    do {
        $lostState = Get-JobState $lostJob.id
        if ($lostState.status -in @('failed','cancelled','completed') -or $lostDispatcherProcess.HasExited) {
            throw "Dispatcher-loss control ended before a real active form response"
        }
        $lostEventsBefore = @(Get-Activity $lostJob.id)
        if (@($lostEventsBefore | Where-Object kind -eq 'form_submitted').Count -ge 1 -and $lostState.status -eq 'running') {
            $lossObserved = $true
            break
        }
        Start-Sleep -Milliseconds 150
    } while ([DateTime]::UtcNow -lt $lossReadyDeadline)
    Check $lossObserved "dispatcher loss test observes a real persisted form response"
    $lostProcesses = & docker.exe top $lostContainer -eo pid,comm
    Check ($LASTEXITCODE -eq 0 -and (($lostProcesses -join "`n") -match '(?im)^\s*\d+\s+(chrome|chromium)(\S*)\s*$')) "dispatcher-loss job has live Chromium before interruption"
    $lostDockerId = (Docker inspect --format '{{.Id}}' $lostContainer).Trim()
    if ($lostDockerId -cnotmatch '^[a-f0-9]{64}$') { throw "Invalid lost container ID" }
    Stop-Process -Id $lostDispatcherProcess.Id -Force
    Wait-Process -Id $lostDispatcherProcess.Id -Timeout 10
    Check ($lostDispatcherProcess.HasExited) "dispatcher process was forcibly interrupted"
    $orphanPresent = & docker.exe ps -a --filter "name=^/$lostContainer$" --format '{{.ID}}'
    Check ($LASTEXITCODE -eq 0 -and ($orphanPresent -join '').Trim()) "forced dispatcher loss leaves the exact browser container orphaned"
    Check ((Get-JobState $lostJob.id).status -eq 'running') "lost dispatcher leaves job running until lease expiry"
    Docker @compose exec -T db psql -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c "UPDATE fixture_jobs SET lease_until=clock_timestamp()-interval '1 second' WHERE id='$($lostJob.id)';" | Out-Null
    $expiredLost = Get-JobState $lostJob.id
    Check ($expiredLost.status -eq 'failed' -and $expiredLost.failure_code -eq 'lease_expired') "real interrupted job fails closed on lease expiry"
    Check ((Get-JobState $successorJob.id).status -eq 'queued') "successor waits while the orphan is unreconciled"
    & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
    $remainingLost = & docker.exe ps -a --filter "name=^/$lostContainer$" --format '{{.ID}}'
    Check ($LASTEXITCODE -eq 0 -and -not ($remainingLost -join '').Trim()) "recovery verifies removal of the real orphan container"
    Write-Host '[EXPECTED REJECTION] Starting the removed container ID must fail; Docker will report No such container.'
    & docker.exe start $lostDockerId | Out-Null
    Check ($LASTEXITCODE -ne 0) "removed immutable container ID cannot be started after recovery"
    $recoveredLost = Get-JobState $lostJob.id
    Check ($recoveredLost.status -eq 'failed' -and $recoveredLost.failure_code -eq 'lease_expired_recovered') "interrupted job is quarantined and not retried"
    $lostEventsAfter = @(Get-Activity $lostJob.id)
    Check ($lostEventsAfter.Count -eq $lostEventsBefore.Count -and @($lostEventsAfter | Where-Object kind -eq 'form_submitted').Count -ge 1) "recovery preserves persisted activity"
    Expect-Http "$base/runs/$($lostJob.id)" 404 $headers
    $beforeRepeat = @(Invoke-RestMethod -Uri "$base/jobs/$($lostJob.id)/events" -Headers $headers -TimeoutSec 10).items
    $repeat = (Docker @compose exec -T api python -m qaforge.m1_jobs recover $lostJob.id --verified-container-removed) | ConvertFrom-Json
    $afterRepeat = @(Invoke-RestMethod -Uri "$base/jobs/$($lostJob.id)/events" -Headers $headers -TimeoutSec 10).items
    $repeatState = Get-JobState $lostJob.id
    Check ($repeat.recovered -and $repeat.idempotent -and $repeat.id -eq $lostJob.id) "lease recovery acknowledgement is idempotent"
    Check ((ConvertTo-Json -InputObject @($beforeRepeat) -Depth 6 -Compress) -ceq (ConvertTo-Json -InputObject @($afterRepeat) -Depth 6 -Compress) -and $repeatState.updated_at -eq $recoveredLost.updated_at -and $repeatState.failure_code -eq 'lease_expired_recovered') "repeated recovery does not modify job or duplicate events"
    $successorState = Get-JobState $successorJob.id
    Check ($successorState.status -eq 'completed' -and $null -eq $successorState.replay_result) "queue continues with one successor execution"
    $successorForms = Invoke-RestMethod -Uri "$base/runs/$($successorJob.id)/forms" -Headers $headers -TimeoutSec 10
    Check (@($successorForms.suite.cases).Count -eq 6 -and @($successorForms.suite.cases | Where-Object classification -ne 'passed').Count -eq 0) "successor has six passing real form cases without duplication"
    $lostEventStates = @(Invoke-RestMethod -Uri "$base/jobs/$($lostJob.id)/events" -Headers $headers -TimeoutSec 10).items
    Check (($lostEventStates.status -join ',') -eq 'queued,running,failed,failed') "dispatcher loss and verified cleanup are durably audited"
    $containers = @($containers | Where-Object { $_ -ne $lostContainer -and $_ -ne "qaforge-job-$($successorJob.id)" })
    Docker run --rm --init --network "$($project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $workerImage python -m pytest -q -p no:cacheprovider backend/tests/forms_dashboard_acceptance.py
    Check $true "real form dashboard acceptance passed"

    # Retention is tested on a separate duplicate of a fully backed-up run.
    # Only the disposable test database is aged/temporarily altered. The
    # original local acceptance artifacts must remain intact.
    $retentionId = ([guid]$formSourceId).ToString()
    $retentionRoot = Join-Path $root 'retention-control'
    New-Item -ItemType Directory -Path $retentionRoot | Out-Null
    $originalFolder = Join-Path $root $retentionId
    Copy-Item -LiteralPath $originalFolder -Destination $retentionRoot -Recurse
    $retentionFolder = Join-Path $retentionRoot $retentionId
    $retentionReport = Join-Path $retentionFolder 'report.json'
    $retentionArgs = @{Project=$project;ArtifactRoot=$retentionRoot;RunId=$retentionId}
    $fresh = & ./scripts/Remove-M1LocalArtifacts.ps1 @retentionArgs -Apply
    Check ($fresh.status -eq 'retained' -and $fresh.reason -eq 'retention_age_not_reached' -and (Test-Path -LiteralPath $retentionReport)) "retention does not prune recent completed job"
    Docker @compose exec -T db psql -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c "UPDATE fixture_jobs SET updated_at=clock_timestamp()-interval '31 days' WHERE id='$retentionId';" | Out-Null
    $agedState = Get-JobState $retentionId
    $originalDetail = Invoke-RestMethod -Uri "$base/runs/$retentionId" -Headers $headers -TimeoutSec 10
    $retentionEvidence = @()
    foreach ($finding in (@($originalDetail.report.worker.findings) + @($originalDetail.report.worker.form_suite.cases))) {
        foreach ($item in $finding.evidence) { $retentionEvidence += $item }
    }
    if ($retentionEvidence.Count -ne 3) { throw 'Retention control requires complete three-image bundle' }
    $first = $retentionEvidence[0]
    $digest = $first.sha256
    if ($digest -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid retention control digest' }
    Docker @compose exec -T db psql -v ON_ERROR_STOP=1 -U qaforge -d qaforge -c "DELETE FROM fixture_evidence WHERE run_id='$retentionId' AND sha256='$digest';" | Out-Null
    $missingBackup = & ./scripts/Remove-M1LocalArtifacts.ps1 @retentionArgs -Apply
    Check ($missingBackup.status -eq 'retained' -and $missingBackup.reason -eq 'evidence_bundle_not_backed_up' -and (Test-Path -LiteralPath $retentionReport)) "retention refuses incomplete persisted evidence bundle"
    & ./scripts/Import-M1Evidence.ps1 -Project $project -RunId $retentionId -Folder $originalFolder
    $preview = & ./scripts/Remove-M1LocalArtifacts.ps1 @retentionArgs
    Check ($preview.status -eq 'eligible' -and $preview.bytes -gt 0 -and (Test-Path -LiteralPath $retentionReport)) "retention defaults to non-destructive dry run"
    $extra = Join-Path $retentionFolder 'unrecognized.txt'
    'synthetic retention control' | Set-Content -LiteralPath $extra
    $unexpected = & ./scripts/Remove-M1LocalArtifacts.ps1 @retentionArgs -Apply
    Check ($unexpected.status -eq 'retained' -and $unexpected.reason -eq 'unexpected_local_entry' -and (Test-Path -LiteralPath $extra)) "retention refuses unknown local files"
    Remove-Item -LiteralPath $extra
    $firstLocal = Join-Path $retentionFolder $first.file
    [IO.File]::AppendAllText($firstLocal, 'synthetic mismatch')
    $badLocal = & ./scripts/Remove-M1LocalArtifacts.ps1 @retentionArgs -Apply
    Check ($badLocal.status -eq 'retained' -and $badLocal.reason -eq 'local_evidence_mismatch' -and (Test-Path -LiteralPath $firstLocal)) "retention refuses altered local evidence"
    Copy-Item -LiteralPath (Join-Path $originalFolder $first.file) -Destination $firstLocal -Force
    $altered = Get-Content -Raw -LiteralPath $retentionReport | ConvertFrom-Json
    $altered.supervisor.elapsed_seconds = [double]$altered.supervisor.elapsed_seconds + 1
    $altered | ConvertTo-Json -Depth 50 | Set-Content -LiteralPath $retentionReport -Encoding UTF8
    $badReport = & ./scripts/Remove-M1LocalArtifacts.ps1 @retentionArgs -Apply
    Check ($badReport.status -eq 'retained' -and $badReport.reason -eq 'report_mismatch' -and (Test-Path -LiteralPath $retentionReport)) "retention refuses local report digest mismatch"
    Copy-Item -LiteralPath (Join-Path $originalFolder 'report.json') -Destination $retentionReport -Force
    $applied = & ./scripts/Remove-M1LocalArtifacts.ps1 @retentionArgs -Apply
    Check ($applied.status -eq 'removed' -and $applied.bytes -eq $preview.bytes -and -not (Test-Path -LiteralPath $retentionFolder)) "retention prunes only verified aged duplicate local artifact copy"
    $afterRetention = Invoke-RestMethod -Uri "$base/runs/$retentionId" -Headers $headers -TimeoutSec 10
    $afterRetentionJob = Get-JobState $retentionId
    Check ($afterRetention.report_sha256 -eq $originalDetail.report_sha256 -and $afterRetentionJob.updated_at -eq $agedState.updated_at -and $afterRetentionJob.status -eq 'completed') "retention preserves database report and job history"
    $remainingProof = Get-Content -Raw -LiteralPath (Join-Path $originalFolder 'report.json') | & docker.exe @compose exec -T api python -m qaforge.m1_retention $retentionId
    if ($LASTEXITCODE -ne 0) { throw 'Post-retention integrity check failed' }
    $remainingProof = $remainingProof | ConvertFrom-Json
    Check ($remainingProof.eligible -and @($remainingProof.files).Count -eq 3 -and (Test-Path -LiteralPath (Join-Path $originalFolder 'report.json'))) "retention preserves original acceptance artifacts and verified database PNGs"
    $againRetention = & ./scripts/Remove-M1LocalArtifacts.ps1 @retentionArgs -Apply
    Check ($againRetention.status -eq 'retained' -and $againRetention.reason -eq 'local_copy_absent') "retention is idempotent after local copy removal"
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
    Check ($backupManifest.schema -eq 'qaforge-m1-backup-v1' -and $backup.bytes -gt 0 -and
        (Get-Item -LiteralPath $backup.archive).Length -eq $backup.bytes -and
        (Get-FileHash -LiteralPath $backup.archive -Algorithm SHA256).Hash -ieq $backup.sha256) "real PostgreSQL archive created with verified SHA-256"
    Check (@($backupManifest.tables).Count -eq 7 -and
        ($backupManifest.tables | Where-Object name -eq 'qaforge_migrations').rows -eq 9 -and
        ($backupManifest.tables | Where-Object name -eq 'fixture_runs').rows -gt 0 -and
        ($backupManifest.tables | Where-Object name -eq 'fixture_evidence').rows -ge 3 -and
        ($backupManifest.tables | Where-Object name -eq 'fixture_job_activity').rows -gt 0) "backup includes migrations, projects, jobs, reports, evidence and activity"
    $verifiedBackup = & ./scripts/Test-M1Backup.ps1 -Folder $backup.folder
    Check ($verifiedBackup.verified -and $verifiedBackup.container_removed -and
        $verifiedBackup.archive_sha256 -eq $backup.sha256 -and
        $verifiedBackup.schema_versions -eq '1,2,3,4,5,6,7,8,9') "archive restores transactionally into fresh isolated PostgreSQL and temporary container is removed"
    . ./scripts/BackupSupport.ps1
    Check ((Get-QAForgeFingerprintJson $verifiedBackup.tables) -ceq (Get-QAForgeFingerprintJson $backupManifest.tables)) "all seven restored table fingerprints match including full reports and PNG bytes"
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
    Check ($afterBackup.report_sha256 -eq $originalDetail.report_sha256 -and (Get-JobState $retentionId).status -eq 'completed') "source API restarts with original completed report and job intact"
    Write-Host "M1 acceptance: $checks checks passed. Reports retained at $root"
}
finally {
    if ($null -ne $liveDispatcher) { Stop-Job -Job $liveDispatcher -ErrorAction SilentlyContinue; Remove-Job -Job $liveDispatcher -Force -ErrorAction SilentlyContinue }
    if ($null -ne $lostDispatcherProcess -and -not $lostDispatcherProcess.HasExited) { Stop-Process -Id $lostDispatcherProcess.Id -Force -ErrorAction SilentlyContinue }
    foreach ($container in $containers) { & docker.exe rm -f $container | Out-Null }
    # This project has a unique random name; never delete existing QAForge volumes.
    & docker.exe @compose down -v
    if ($cancelBuilt) { & docker.exe image rm $cancelImage | Out-Null }
    if ($exportBuilt) { & docker.exe image rm $exportImage | Out-Null }
    if ($imageBuilt) { & docker.exe image rm $workerImage | Out-Null }
    $env:QAFORGE_DB_PASSWORD = $oldPassword
    $env:QAFORGE_API_TOKEN = $oldToken
    $env:QAFORGE_API_PORT = $oldPort
}

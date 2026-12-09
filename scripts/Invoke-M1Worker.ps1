# Trusted host-side dispatcher. Processes at most one queued fixed-fixture job.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Project,
    [Parameter(Mandatory=$true)][string]$ArtifactRoot,
    [string]$WorkerImage = 'qaforge-m0',
    [string]$LabWorkerImage,
    [switch]$RecoverInterruptedLab
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$compose = @('compose','-f','compose.m1.yaml','-p',$Project)
$base = "http://127.0.0.1:$($env:QAFORGE_API_PORT)/api/v1"
$headers = @{ Authorization = "Bearer $($env:QAFORGE_API_TOKEN)" }
if (-not $env:QAFORGE_API_PORT -or -not $env:QAFORGE_API_TOKEN) { throw "Configure local API environment" }
. (Join-Path $PSScriptRoot 'DispatcherLock.ps1')

function Reconcile-ExpiredLeases {
    $rawExpired = & docker.exe @compose exec -T api python -m qaforge.m1_jobs expired-leases
    if ($LASTEXITCODE -ne 0) { throw "Expired lease inspection failed" }
    if (-not ($rawExpired -join '').Trim()) { throw "Empty expired lease response" }
    if (($rawExpired -join '').Trim() -eq '[]') { return }
    $expired = @($rawExpired | ConvertFrom-Json)
    foreach ($lost in $expired) {
        $lostId = ([guid]$lost.id).ToString()
        $orphan = "qaforge-job-$lostId"
        $present = & docker.exe ps -a --no-trunc --filter "name=^/$orphan$" --format '{{.ID}}'
        if ($LASTEXITCODE -ne 0) { throw "Cannot inspect expired job container $orphan" }
        if (($present -join '').Trim()) {
            $orphanId = ($present -join '').Trim()
            if ($orphanId -cnotmatch '^[a-f0-9]{64}$') { throw "Invalid orphan container identity" }
            & docker.exe rm -f $orphanId | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "Cannot remove expired job container $orphan" }
        }
        $remaining = & docker.exe ps -a --filter "name=^/$orphan$" --format '{{.ID}}'
        if ($LASTEXITCODE -ne 0 -or ($remaining -join '').Trim()) {
            throw "Expired job container removal is not verified: $orphan"
        }
        & docker.exe @compose exec -T api python -m qaforge.m1_jobs recover $lostId --verified-container-removed | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Expired lease reconciliation was rejected for $lostId" }
        Write-Host "Recovered dispatcher loss for $lostId; interrupted job remains failed and will not retry."
    }
}


# Keep exclusion through reconciliation, claim, create/start, verified removal
# and commit. A suspended dispatcher is still the owner, even after DB expiry.
$dispatcherMutex = New-QAForgeDispatcherMutex $Project
$ownsDispatcherMutex = $false
try {
    try { $ownsDispatcherMutex = $dispatcherMutex.WaitOne(0) }
    catch [System.Threading.AbandonedMutexException] {
        $ownsDispatcherMutex = $true
        Write-Host 'Previous dispatcher exited while holding the host mutex.'
    }
    if (-not $ownsDispatcherMutex) {
        Write-Host 'Dispatcher busy; no reconciliation or claim attempted.'
        return
    }
    Reconcile-ExpiredLeases
    . (Join-Path $PSScriptRoot 'LabDispatcher.ps1')
    if (Invoke-QAForgeLabDispatch -Project $Project -ArtifactRoot $ArtifactRoot -WorkerImage $LabWorkerImage -Recover:$RecoverInterruptedLab) { return }

    $raw = & docker.exe @compose exec -T api python -m qaforge.m1_jobs claim
    if ($LASTEXITCODE -ne 0) { throw "Claim failed" }
    $job = $raw | ConvertFrom-Json
    if ($null -eq $job) { Write-Host "No available job"; return }
    $id = ([guid]$job.id).ToString()
    $token = ([guid]$job.lease_token).ToString()
    $container = "qaforge-job-$id"
    $folder = Join-Path $ArtifactRoot $id
    $created = $false
    $removed = $false
    $staleBeforeStart = $false
    $report = $null
    $activityCount = 0

    function Sync-Activity([int]$previousCount, [bool]$requireCompleted) {
        $lines = & docker.exe logs $container
        if ($LASTEXITCODE -ne 0) { throw "Activity log read failed" }
        $prefix = 'QAFORGE_ACTIVITY '
        $items = @()
        foreach ($line in $lines) {
            if ($line.StartsWith($prefix, [StringComparison]::Ordinal)) {
                $items += ($line.Substring($prefix.Length) | ConvertFrom-Json)
            }
        }
        if ($items.Count -gt 400 -or $items.Count -lt $previousCount) { throw "Activity log bounds or history violated" }
        if ($requireCompleted -and ($items.Count -eq 0 -or $items[-1].kind -ne 'run_finished' -or $items[-1].status -ne 'completed')) {
            throw "Successful worker missing terminal activity"
        }
        if ($items.Count -gt $previousCount) {
            $accepted = ConvertTo-Json -InputObject @($items) -Depth 5 -Compress | & docker.exe @compose exec -T api python -m qaforge.m1_activity $id $token
            if ($LASTEXITCODE -ne 0 -or [string]$accepted -ne [string]$items.Count) { throw "Activity ingestion failed" }
        }
        return $items.Count
    }
    try {
        if ($job.job_kind -ceq 'api_json') {
            if ($job.mode -cnotin @('clean','defective') -or $job.api_contract_sha256 -cnotmatch '^[a-f0-9]{64}$' -or
                $null -ne $job.replay_plan -or $job.max_actions -ne 3 -or $job.max_states -ne 1 -or
                $job.max_requests -ne 3 -or $job.seconds -ne 5) { throw 'Invalid fixed API job claim' }
            $workerArgs = @('create','--name',$container,'--init','--network','none','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','64','--memory','256m','--pull','never','-e','PYTHONPATH=/app/backend',$WorkerImage,'python','-m','qaforge.api_json_job','--mode',[string]$job.mode,'--contract-sha256',[string]$job.api_contract_sha256,'--output','/tmp/export/report.json')
            if ($null -ne $job.api_saved_contract_id) {
                if ($job.api_contract_base64 -isnot [string] -or $job.api_contract_base64.Length -gt 21848 -or
                    $job.api_contract_base64 -cnotmatch '^[A-Za-z0-9+/]+={0,2}$') { throw 'Invalid saved contract envelope' }
                $workerArgs += @('--contract-file','/tmp/qaforge-api-contract.json')
            } elseif ($null -ne $job.api_contract_base64) { throw 'Unexpected saved contract data' }
        } elseif ($job.job_kind -ceq 'browser') {
        $workerArgs = @('create','--name',$container,'--init','--network','none','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','256','--memory','2g','--shm-size','512m','--pull','never','-e','PYTHONPATH=/app/backend',$WorkerImage,'python','-m','qaforge.supervisor','--output','/tmp/export/report.json','--seconds',[string]$job.seconds,'--max-actions',[string]$job.max_actions,'--max-states',[string]$job.max_states,'--max-requests',[string]$job.max_requests,'--activity')
        if ($job.scope_version -eq 'http-demo-form-v1' -and ($null -eq $job.replay_plan -or $job.replay_plan.kind -ceq 'form')) { $workerArgs += '--forms' }
        elseif ($job.scope_version -cnotin @('http-demo-v1','http-demo-form-v1')) { throw 'Unsupported fixture scope' }
        if ($job.mode -eq 'clean') { $workerArgs += '--clean' }
        elseif ($job.mode -ne 'defective') { throw "Unknown fixture mode" }
        if ($null -ne $job.replay_plan -and $job.replay_plan.kind -ceq 'form') {
            if ($job.scope_version -cne 'http-demo-form-v1' -or $job.replay_plan.id -cnotin @('required','invalid-email','below-min','at-min','at-max','conflict')) { throw 'Invalid form replay scope' }
            $workerArgs += @('--form-replay',[string]$job.replay_plan.id)
        } elseif ($null -ne $job.replay_plan) {
            foreach ($step in $job.replay_plan.path) {
                if ($step -cnotin @('http://qaforge-demo.invalid/','http://qaforge-demo.invalid/catalog','http://qaforge-demo.invalid/status','http://qaforge-demo.invalid/broken')) { throw 'Invalid replay step' }
                $workerArgs += @('--replay-step', [string]$step)
            }
        }
        } else { throw 'Unknown dispatcher job kind' }
        # Creation is inert. A lost host cannot later launch a container by name:
        # start is a separate command addressing only the immutable Docker ID.
        $createdId = & docker.exe @workerArgs
        if ($LASTEXITCODE -ne 0) { throw "Browser container creation uncertain; inspect before recovery" }
        $createdId = ($createdId -join '').Trim()
        if ($createdId -cnotmatch '^[a-f0-9]{64}$') { throw "Invalid created container identity; inspect before recovery" }
        $container = $createdId
        $created = $true
        if ($job.job_kind -ceq 'api_json' -and $null -ne $job.api_saved_contract_id) {
            $contractBytes = [Convert]::FromBase64String($job.api_contract_base64)
            if ($contractBytes.Length -lt 1 -or $contractBytes.Length -gt 16384) { throw 'Invalid saved contract size' }
            $hasher = [Security.Cryptography.SHA256]::Create()
            try { $actualDigest = ([BitConverter]::ToString($hasher.ComputeHash($contractBytes))).Replace('-','').ToLowerInvariant() }
            finally { $hasher.Dispose() }
            if ($actualDigest -cne $job.api_contract_sha256) { throw 'Saved contract digest mismatch' }
            # Copy exact bytes into the inert isolated container. Never pass the contract in argv.
            $stage = [IO.Path]::Combine([IO.Path]::GetTempPath(), 'qaforge-contract-' + [guid]::NewGuid().ToString('N') + '.json')
            try {
                [IO.File]::WriteAllBytes($stage, $contractBytes)
                & docker.exe cp $stage "${container}:/tmp/qaforge-api-contract.json"
                if ($LASTEXITCODE -ne 0) { throw 'Saved contract staging failed' }
            } finally { Remove-Item -LiteralPath $stage -Force -ErrorAction Stop }
        }
        $authorization = & docker.exe @compose exec -T api python -m qaforge.m1_jobs authorize-start $id $token
        if ($LASTEXITCODE -ne 0) { throw "Browser start authorization failed" }
        $authorization = $authorization | ConvertFrom-Json
        if ($authorization.authorized -ne $true) {
            if ($authorization.reason -eq 'stale_lease') { $staleBeforeStart = $true }
            elseif ($authorization.reason -ne 'cancel_requested') { throw "Unknown browser start authorization" }
            Write-Host "Browser start denied: $($authorization.reason)"
            return
        }
        & docker.exe start $container | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Browser container startup failed; inspect before recovery" }
        $deadline = [DateTime]::UtcNow.AddSeconds([int]$job.seconds + 20)
        while ($true) {
            $state = Invoke-RestMethod -Uri "$base/jobs/$id" -Headers $headers -TimeoutSec 5
            if ($state.status -ne 'running') { break }
            $info = & docker.exe inspect --format '{{json .State}}' $container
            if ($LASTEXITCODE -ne 0) { throw "Container inspection failed" }
            $info = $info | ConvertFrom-Json
            if ($job.job_kind -ceq 'browser') {
                $activityCount = Sync-Activity $activityCount (-not $info.Running -and $info.ExitCode -eq 0)
            }
            if (-not $info.Running) {
                if ($info.ExitCode -eq 0 -or ($job.job_kind -ceq 'browser' -and $info.ExitCode -eq 2)) {
                    New-Item -ItemType Directory -Path $folder -Force | Out-Null
                    & docker.exe cp "$($container):/tmp/export/." $folder
                    if ($LASTEXITCODE -ne 0) { throw "Report export failed" }
                    $report = Get-Content -Raw -LiteralPath (Join-Path $folder 'report.json')
                }
                break
            }
            if ([DateTime]::UtcNow -ge $deadline) { throw "Dispatcher deadline exceeded" }
            Start-Sleep -Milliseconds 250
        }
    }
    finally {
        if ($created) {
            & docker.exe rm -f $container | Out-Null
            if ($LASTEXITCODE -eq 0) {
                $remaining = & docker.exe ps -a --no-trunc --filter "id=$container" --format '{{.ID}}'
                $removed = $LASTEXITCODE -eq 0 -and -not ($remaining -join '').Trim()
            }
        }
        # Do not release the active lease if container removal cannot be established.
        if ($removed -and $staleBeforeStart) {
            Reconcile-ExpiredLeases
        } elseif ($removed) {
            if ($null -eq $report) {
                & docker.exe @compose exec -T api python -m qaforge.m1_jobs finish $id $token --stopped --failed
            } else {
                $report | & docker.exe @compose exec -T api python -m qaforge.m1_jobs finish $id $token --stopped
            }
            if ($LASTEXITCODE -ne 0) { throw "Job completion rejected; inspect job status" }
            if ($null -ne $report) {
                $final = Invoke-RestMethod -Uri "$base/jobs/$id" -Headers $headers -TimeoutSec 5
                # Only full exploration jobs have a fixture_runs row and PNG bundle.
                if ($final.status -eq 'completed' -and $job.job_kind -ceq 'browser' -and $null -eq $job.replay_plan -and $null -eq $final.source_run_id) {
                    try { & ./scripts/Import-M1Evidence.ps1 -Project $Project -RunId $id -Folder $folder }
                    catch { Write-Warning "Report saved, evidence import failed; local PNG files retained at $folder" }
                }
            }
        } else {
            Write-Warning "Container cleanup unverified. Lease will expire and block dispatch; inspect $container before operator recovery."
        }
    }
}
finally {
    if ($ownsDispatcherMutex) { $dispatcherMutex.ReleaseMutex() }
    $dispatcherMutex.Dispose()
}

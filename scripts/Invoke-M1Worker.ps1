# Trusted host-side dispatcher. Processes at most one queued fixed-fixture job.
param(
    [Parameter(Mandatory=$true)][string]$Project,
    [Parameter(Mandatory=$true)][string]$ArtifactRoot,
    [string]$WorkerImage = 'qaforge-m0'
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$compose = @('compose','-f','compose.m1.yaml','-p',$Project)
$base = "http://127.0.0.1:$($env:QAFORGE_API_PORT)/api/v1"
$headers = @{ Authorization = "Bearer $($env:QAFORGE_API_TOKEN)" }
if (-not $env:QAFORGE_API_PORT -or -not $env:QAFORGE_API_TOKEN) { throw "Configure local API environment" }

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
$report = $null
try {
    $workerArgs = @('run','-d','--name',$container,'--init','--network','none','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','256','--memory','2g','--shm-size','512m','--pull','never','-e','PYTHONPATH=/app/backend',$WorkerImage,'python','-m','qaforge.supervisor','--output','/tmp/export/report.json','--seconds','45')
    if ($job.mode -eq 'clean') { $workerArgs += '--clean' }
    elseif ($job.mode -ne 'defective') { throw "Unknown fixture mode" }
    if ($null -ne $job.replay_plan) {
        foreach ($step in $job.replay_plan.path) {
            if ($step -notmatch '^http://qaforge-demo\.invalid/(catalog|status|broken)?
    if ($LASTEXITCODE -ne 0) { throw "Browser container startup failed; inspect before recovery" }
    $created = $true
    $deadline = [DateTime]::UtcNow.AddSeconds(65)
    while ($true) {
        $state = Invoke-RestMethod -Uri "$base/jobs/$id" -Headers $headers -TimeoutSec 5
        if ($state.status -ne 'running') { break }
        $info = & docker.exe inspect --format '{{json .State}}' $container
        if ($LASTEXITCODE -ne 0) { throw "Container inspection failed" }
        $info = $info | ConvertFrom-Json
        if (-not $info.Running) {
            if ($info.ExitCode -eq 0) {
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
        $removed = $LASTEXITCODE -eq 0
    }
    # Do not release the active lease if container removal cannot be established.
    if ($removed) {
        if ($null -eq $report) {
            & docker.exe @compose exec -T api python -m qaforge.m1_jobs finish $id $token --stopped --failed
        } else {
            $report | & docker.exe @compose exec -T api python -m qaforge.m1_jobs finish $id $token --stopped
        }
        if ($LASTEXITCODE -ne 0) { throw "Job completion rejected; inspect job status" }
        if ($null -ne $report) {
            $final = Invoke-RestMethod -Uri "$base/jobs/$id" -Headers $headers -TimeoutSec 5
            if ($final.status -eq 'completed' -and $null -eq $job.replay_plan) {
                try { & ./scripts/Import-M1Evidence.ps1 -Project $Project -RunId $id -Folder $folder }
                catch { Write-Warning "Report saved, evidence import failed; local PNG files retained at $folder" }
            }
        }
    } else {
        Write-Warning "Container cleanup unverified. Lease will expire and block dispatch; inspect $container before operator recovery."
    }
}
) { throw 'Invalid replay step' }
            $workerArgs += @('--replay-step', [string]$step)
        }
    }
    & docker.exe @workerArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Browser container startup failed; inspect before recovery" }
    $created = $true
    $deadline = [DateTime]::UtcNow.AddSeconds(65)
    while ($true) {
        $state = Invoke-RestMethod -Uri "$base/jobs/$id" -Headers $headers -TimeoutSec 5
        if ($state.status -ne 'running') { break }
        $info = & docker.exe inspect --format '{{json .State}}' $container
        if ($LASTEXITCODE -ne 0) { throw "Container inspection failed" }
        $info = $info | ConvertFrom-Json
        if (-not $info.Running) {
            if ($info.ExitCode -eq 0) {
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
        $removed = $LASTEXITCODE -eq 0
    }
    # Do not release the active lease if container removal cannot be established.
    if ($removed) {
        if ($null -eq $report) {
            & docker.exe @compose exec -T api python -m qaforge.m1_jobs finish $id $token --stopped --failed
        } else {
            $report | & docker.exe @compose exec -T api python -m qaforge.m1_jobs finish $id $token --stopped
        }
        if ($LASTEXITCODE -ne 0) { throw "Job completion rejected; inspect job status" }
        if ($null -ne $report) {
            $final = Invoke-RestMethod -Uri "$base/jobs/$id" -Headers $headers -TimeoutSec 5
            if ($final.status -eq 'completed') {
                try { & ./scripts/Import-M1Evidence.ps1 -Project $Project -RunId $id -Folder $folder }
                catch { Write-Warning "Report saved, evidence import failed; local PNG files retained at $folder" }
            }
        }
    } else {
        Write-Warning "Container cleanup unverified. Lease will expire and block dispatch; inspect $container before operator recovery."
    }
}

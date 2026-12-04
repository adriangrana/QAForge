# Run from repository root with Docker Desktop running. Isolated disposable test project.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$project = "qaforge-m1-test-" + ([guid]::NewGuid().ToString("N").Substring(0,8))
$compose = @('compose','-f','compose.m1.yaml','-p',$project)
$oldPassword = $env:QAFORGE_DB_PASSWORD
$oldToken = $env:QAFORGE_API_TOKEN
$oldPort = $env:QAFORGE_API_PORT
$env:QAFORGE_DB_PASSWORD = [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
$env:QAFORGE_API_TOKEN = [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
$env:QAFORGE_API_PORT = '18080'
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
    Docker build -f infra/Dockerfile.m0 -t qaforge-m0 .
    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m qaforge-m0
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
        $workerArgs = @('run','--name',$container,'--init','--network','none','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','256','--memory','2g','--shm-size','512m','-e','PYTHONPATH=/app/backend','qaforge-m0','python','-m','qaforge.supervisor','--output',$target)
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
        $detail = Invoke-RestMethod -Uri "$base/runs/$id" -Headers $headers -TimeoutSec 10
        $graph = Invoke-RestMethod -Uri "$base/runs/$id/graph" -Headers $headers -TimeoutSec 10
        $findings = Invoke-RestMethod -Uri "$base/runs/$id/findings" -Headers $headers -TimeoutSec 10
        Check ($detail.report.supervisor.status -eq 'completed') "$mode completed status persisted"
        Check (@($graph.states).Count -eq 4 -and @($graph.transitions).Count -eq 7) "$mode graph persisted"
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

    $reports['defective'] | & docker.exe @compose exec -T api python -m qaforge.m1_store --run-id $runIds['defective']
    Check ($LASTEXITCODE -eq 0) "identical run ID and report import is idempotent"
    $reports['clean'] | & docker.exe @compose exec -T api python -m qaforge.m1_store --run-id $runIds['defective']
    Check ($LASTEXITCODE -eq 2) "conflicting run ID rejected"
    '{}' | & docker.exe @compose exec -T api python -m qaforge.m1_store
    Check ($LASTEXITCODE -eq 2) "invalid report rejected"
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
    Write-Host "M1 acceptance: $checks checks passed. Reports retained at $root"
}
finally {
    foreach ($container in $containers) { & docker.exe rm -f $container | Out-Null }
    # This project has a unique random name; never delete existing QAForge volumes.
    & docker.exe @compose down -v
    $env:QAFORGE_DB_PASSWORD = $oldPassword
    $env:QAFORGE_API_TOKEN = $oldToken
    $env:QAFORGE_API_PORT = $oldPort
}

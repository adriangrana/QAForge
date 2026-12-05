# Disposable integrated PostgreSQL/TLS/IPC/Chromium gate. Never a live-target launcher.
function Invoke-QAForgeTargetPipelineAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[string]$Base,[hashtable]$Headers,[guid]$ProjectId)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'Target pipeline requires a disposable project' }
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $net = "$($Project)_storage"
    $internal = (& docker.exe network inspect --format '{{.Internal}}' $net)
    if ($LASTEXITCODE -ne 0 -or $internal -cne 'true') { throw 'Pipeline requires internal-only broker network' }
    $apiId = ((Docker @compose ps --status running -q api) -join '').Trim()
    if ($apiId -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid disposable API container identity' }
    $apiImage = ((Docker inspect --format '{{.Image}}' $apiId) -join '').Trim()
    if ($apiImage -cnotmatch '^sha256:[a-f0-9]{64}$') { throw 'Invalid disposable broker image identity' }
    $pidText = $ProjectId.ToString()
    $targetBase = "$Base/projects/$pidText/environments/$pidText/targets"
    $requestHeaders = @{Authorization=$Headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $target = Invoke-RestMethod -Method Post -Uri $targetBase -Headers $requestHeaders -ContentType 'application/json' -Body '{"origin":"https://example.com","paths":["/","/catalog"],"max_requests":2,"validity_hours":1}' -TimeoutSec 10
    $approval = @{policy_sha256=$target.policy_sha256;confirm=$true} | ConvertTo-Json -Compress
    $target = Invoke-RestMethod -Method Post -Uri "$targetBase/$($target.id)/approve" -Headers $Headers -ContentType 'application/json' -Body $approval -TimeoutSec 10
    if ($target.status -ne 'approved' -or $target.execution_enabled) { throw 'Invalid inactive fixture approval' }
    $sessionId = [guid]::NewGuid().ToString()
    $ipcVol = "$Project-pipeline-ipc"
    $certVol = "$Project-pipeline-cert"
    $brokerName = "$Project-pipeline-broker"
    $ipcCreated = $false
    $certCreated = $false
    $brokerId = $null
    try {
        Docker volume create $ipcVol | Out-Null
        $ipcCreated = $true
        Docker volume create $certVol | Out-Null
        $certCreated = $true
        $ipcMount = "type=volume,source=$ipcVol,target=/ipc"
        $certMount = "type=volume,source=$certVol,target=/cert"
        # These unique disposable volumes are the only paths changed by root.
        Docker run --rm --network none --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --mount $ipcMount --workdir /ipc $WorkerImage python -c 'import os; os.chmod(os.getcwd(), 448); os.chown(os.getcwd(), 10001, 10001)'
        Docker run --rm --network none --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --mount $certMount --workdir /cert $WorkerImage python -c 'import os; os.chmod(os.getcwd(), 448); os.chown(os.getcwd(), 10001, 10001)'
        Docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --mount $certMount --workdir /cert $WorkerImage openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=example.com -addext subjectAltName=DNS:example.com -keyout key.pem -out cert.pem
        # Trusted broker alone sees the disposable DB password and ephemeral TLS key.
        $brokerId = ((Docker create --name $brokerName --init --network $net --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m --mount $ipcMount --mount "$certMount,readonly" -e QAFORGE_DB_HOST=db -e QAFORGE_DB_NAME=qaforge -e QAFORGE_DB_USER=qaforge -e QAFORGE_DB_PASSWORD $apiImage python /tmp/target_pipeline_broker.py $pidText $pidText $target.id $sessionId $target.policy_sha256) -join '').Trim()
        if ($brokerId -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid disposable broker identity' }
        Docker cp backend/tests/target_pipeline_broker.py "$($brokerId):/tmp/target_pipeline_broker.py" | Out-Null
        Docker start $brokerId | Out-Null
        $ready = $false
        for ($i=0; $i -lt 100; $i++) {
            & docker.exe exec $brokerId test -S /ipc/bridge.sock
            if ($LASTEXITCODE -eq 0) { $ready=$true; break }
            Start-Sleep -Milliseconds 100
        }
        if (-not $ready) { Docker logs $brokerId; throw 'Durable pipeline broker failed readiness' }
        Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m --mount "$ipcMount,readonly" $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/target_pipeline_acceptance.py | Tee-Object -FilePath (Join-Path $Root 'pipeline-browser.log')
        $exitCode = ((Docker wait $brokerId) -join '').Trim()
        Docker logs $brokerId | Tee-Object -FilePath (Join-Path $Root 'pipeline-broker.log')
        if ($exitCode -cne '0') { throw 'Supervised pipeline broker did not complete successfully' }
        Check $true "isolated Chromium received exactly two verified TLS documents using durable PostgreSQL admission; budget exhausted and session closed"
    } finally {
        try {
            if ($brokerId -cmatch '^[a-f0-9]{64}$') { Docker rm -f $brokerId | Out-Null }
        } finally {
            try {
                if ($certCreated) { Docker volume rm $certVol | Out-Null }
            } finally {
                if ($ipcCreated) { Docker volume rm $ipcVol | Out-Null }
            }
        }
    }
}

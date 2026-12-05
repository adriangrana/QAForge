# Controlled two-container gateway bridge acceptance. No public target or DB.
function Invoke-QAForgeBridgeAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'Bridge acceptance requires a disposable project' }
    $net = "$Project-bridge-net"
    $vol = "$Project-bridge-ipc"
    $broker = "$Project-bridge-broker"
    $networkCreated = $false
    $volumeCreated = $false
    $brokerAttempted = $false
    try {
        Docker network create --internal $net | Out-Null
        $networkCreated = $true
        $internal = (& docker.exe network inspect --format '{{.Internal}}' $net)
        if ($LASTEXITCODE -ne 0 -or $internal -cne 'true') { throw 'Fixture broker network is not internal' }
        Docker volume create $vol | Out-Null
        $volumeCreated = $true
        $mount = "type=volume,source=$vol,target=/ipc"
        # Narrow root setup only for this unique disposable Unix-socket volume.
        # Windows PowerShell 5.1 removes embedded double quotes from native argv.
        # Fix the container working directory and avoid embedded string literals.
        Docker run --rm --network none --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --mount $mount --workdir /ipc $WorkerImage python -c 'import os; os.chmod(os.getcwd(), 448); os.chown(os.getcwd(), 10001, 10001)'
        $brokerAttempted = $true
        Docker run -d --name $broker --init --network $net --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m --mount $mount -e PYTHONPATH=/app/backend $WorkerImage python backend/tests/target_bridge_container_acceptance.py --broker | Out-Null
        $ready = $false
        for ($i=0; $i -lt 50; $i++) {
            & docker.exe exec $broker test -S /ipc/bridge.sock
            if ($LASTEXITCODE -eq 0) { $ready=$true; break }
            Start-Sleep -Milliseconds 100
        }
        if (-not $ready) { throw 'Fixture broker failed readiness' }
        $address = (& docker.exe inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' $broker)
        if ($LASTEXITCODE -ne 0 -or $address -notmatch '^\d{1,3}(\.\d{1,3}){3}$') { throw 'Missing broker canary IPv4' }
        Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m --mount $mount -e "QAFORGE_BRIDGE_CANARY=$address" $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/target_bridge_container_acceptance.py | Tee-Object -FilePath (Join-Path $Root 'bridge-container.log')
        $exitCode = (& docker.exe wait $broker)
        if ($LASTEXITCODE -ne 0 -or $exitCode -cne '0') { throw 'Fixture broker did not complete successfully' }
        Docker logs $broker | Tee-Object -FilePath (Join-Path $Root 'bridge-broker.log')
        Check $true "isolated browser has no direct network and only approved static documents cross separate broker IPC"
    } finally {
        if ($brokerAttempted) {
            $left = & docker.exe ps -a --no-trunc --filter "name=^/$broker$" --format '{{.ID}}'
            if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect disposable broker cleanup' }
            if (($left -join '').Trim()) { Docker rm -f $left | Out-Null }
        }
        if ($volumeCreated) { Docker volume rm $vol | Out-Null }
        if ($networkCreated) { Docker network rm $net | Out-Null }
    }
}

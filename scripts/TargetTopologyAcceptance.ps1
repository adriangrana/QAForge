# Disposable integrated split connector gate; never a production launcher.
function Invoke-QAForgeTargetTopologyAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[string]$Base,[hashtable]$Headers,[guid]$ProjectId)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'Split topology requires a disposable project' }
    . ./scripts/TargetFirewallAcceptance.ps1
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $storage = "$($Project)_storage"
    $net = "$Project-split-net"
    $ids = @()
    $vols = @()
    $networkCreated = $false
    $apiId = ((Docker @compose ps --status running -q api) -join '').Trim()
    if ($apiId -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid disposable API identity' }
    $apiImage = ((Docker inspect --format '{{.Image}}' $apiId) -join '').Trim()
    if ($apiImage -cnotmatch '^sha256:[a-f0-9]{64}$') { throw 'Invalid broker image identity' }
    $pidText = $ProjectId.ToString()
    $targetBase = "$Base/projects/$pidText/environments/$pidText/targets"
    $h = @{Authorization=$Headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
    $target = Invoke-RestMethod -Method Post -Uri $targetBase -Headers $h -ContentType 'application/json' -Body '{"origin":"https://example.com","paths":["/","/catalog"],"max_requests":2,"validity_hours":1}' -TimeoutSec 10
    $approval = @{policy_sha256=$target.policy_sha256;confirm=$true} | ConvertTo-Json -Compress
    $target = Invoke-RestMethod -Method Post -Uri "$targetBase/$($target.id)/approve" -Headers $Headers -ContentType 'application/json' -Body $approval -TimeoutSec 10
    if ($target.status -ne 'approved' -or $target.execution_enabled) { throw 'Invalid inactive fixture approval' }
    $identity = @($pidText,$pidText,$target.id,([guid]::NewGuid().ToString()),$target.policy_sha256)
    $control = 'backend/tests/target_firewall_control.py'
    $fixture = 'backend/tests/target_split_topology.py'
    $material = 'backend/tests/target_pipeline_material.py'
    $common = @('--init','--user','10001:10001','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','64','--memory','256m','-e','PYTHONPATH=/app/backend')
    try {
        Docker network create --internal $net | Out-Null
        $networkCreated = $true
        foreach ($network in @($net,$storage)) {
            if (((Docker network inspect --format '{{.Internal}}' $network) -join '').Trim() -cne 'true') { throw 'Fixture network not internal' }
        }
        $mounts = @{}
        foreach ($name in @('ipc','connector','cert','trust')) {
            $vol = "$Project-split-$name"
            Docker volume create $vol | Out-Null
            $vols += $vol
            $mounts[$name] = "type=volume,source=$vol,target=/$name,volume-nocopy"
            Docker run --rm --network none --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --mount $mounts[$name] $WorkerImage python $material init "/$name"
        }
        Docker run --rm --network none --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges --mount $mounts.cert --mount $mounts.trust $WorkerImage python $material certificate-and-trust
        $server = ((Docker run -d --name "$Project-split-upstream" @common --network $net --sysctl net.ipv4.ip_unprivileged_port_start=0 --mount "$($mounts.cert),readonly" $WorkerImage python $fixture upstream) -join '').Trim()
        if ($server -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid upstream identity' }; $ids += $server
        $canary = ((Docker run -d --name "$Project-split-canary" @common --network $net --sysctl net.ipv4.ip_unprivileged_port_start=0 $WorkerImage python $control serve) -join '').Trim()
        if ($canary -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid canary identity' }; $ids += $canary
        $holder = ((Docker run -d --name "$Project-split-holder" @common --network $net $WorkerImage python $control hold) -join '').Trim()
        if ($holder -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid namespace identity' }; $ids += $holder
        $upstreamIp = Wait-QAForgeFirewallFixture -Id $server -Network $net -ReadyMarker 'Split TLS upstream ready' -Log (Join-Path $Root 'split-upstream-start.log')
        $canaryIp = Wait-QAForgeFirewallFixture -Id $canary -Network $net -ReadyMarker 'Fixture TCP and UDP listeners ready' -Log (Join-Path $Root 'split-canary-start.log')
        $holderIp = Wait-QAForgeFirewallFixture -Id $holder -Network $net -ReadyMarker 'Fixture connector namespace ready' -Log (Join-Path $Root 'split-holder-start.log')
        if (@(@($upstreamIp,$canaryIp,$holderIp) | Select-Object -Unique).Count -ne 3) { throw 'Fixture addresses not distinct' }
        Docker exec $holder python $fixture baseline $canaryIp
        $setup = @('--rm','--network',"container:$holder",'--user','0:0','--cap-drop','ALL','--cap-add','NET_ADMIN','--security-opt','no-new-privileges','--pids-limit','32','--memory','128m','-e','PYTHONPATH=/app/backend')
        Docker run @setup $WorkerImage python $control apply $upstreamIp
        # The connector starts only after the policy was installed. No DB network or TLS key.
        $connector = ((Docker run -d --name "$Project-split-connector" @common --network "container:$holder" --mount $mounts.connector --mount "$($mounts.trust),readonly" $WorkerImage python $fixture connector @identity $upstreamIp $canaryIp) -join '').Trim()
        if ($connector -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid connector identity' }; $ids += $connector
        $ready = $false
        for ($i=0; $i -lt 100; $i++) {
            & docker.exe exec $connector test -S /connector/transport.sock
            if ($LASTEXITCODE -eq 0) { $ready=$true; break }
            Start-Sleep -Milliseconds 100
        }
        if (-not $ready) { throw 'Split connector failed readiness' }
        # The trusted broker only joins the existing disposable DB network.
        # The logical host record is synthetic, never public DNS.
        $broker = ((Docker create --name "$Project-split-broker" @common --network $storage --add-host example.com.:1.1.1.1 --mount $mounts.ipc --mount "$($mounts.connector),readonly" -e QAFORGE_DB_HOST=db -e QAFORGE_DB_NAME=qaforge -e QAFORGE_DB_USER=qaforge -e QAFORGE_DB_PASSWORD $apiImage python /tmp/target_split_topology.py broker @identity) -join '').Trim()
        if ($broker -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid broker identity' }; $ids += $broker
        Docker cp $fixture "$($broker):/tmp/target_split_topology.py" | Out-Null
        Docker cp backend/tests/target_pipeline_broker.py "$($broker):/tmp/target_pipeline_broker.py" | Out-Null
        Docker start $broker | Out-Null
        $ready = $false
        for ($i=0; $i -lt 100; $i++) {
            & docker.exe exec $broker test -S /ipc/bridge.sock
            if ($LASTEXITCODE -eq 0) { $ready=$true; break }
            Start-Sleep -Milliseconds 100
        }
        if (-not $ready) { throw 'Split broker failed readiness' }
        Docker run --rm --init --network none --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m --mount "$($mounts.ipc),readonly" $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/target_pipeline_acceptance.py | Tee-Object -FilePath (Join-Path $Root 'split-browser.log')
        foreach ($item in @(@{id=$broker;name='broker'},@{id=$connector;name='connector'},@{id=$server;name='upstream'})) {
            $code = ((Docker wait $item.id) -join '').Trim()
            Docker logs $item.id | Tee-Object -FilePath (Join-Path $Root "split-$($item.name).log")
            if ($code -cne '0') { throw "Split $($item.name) did not complete successfully" }
        }
        Docker run @setup $WorkerImage python $control inspect | Tee-Object -FilePath (Join-Path $Root 'split-firewall-counters.log')
        Check $true "split Chromium, durable DB broker and independent kernel-filtered TLS connector completed two approved reads"
    } catch {
        $failure = $_
        $ErrorActionPreference = 'Continue'
        foreach ($id in $ids) {
            & docker.exe logs $id 2>&1 | Out-String | Set-Content -LiteralPath (Join-Path $Root "split-$id-failure.log") -Encoding UTF8
        }
        $ErrorActionPreference = 'Stop'
        throw $failure
    } finally {
        try {
            if ($ids.Count -gt 0) {
                # Remove namespace users before the namespace holder.
                [array]::Reverse($ids)
                Docker rm -f @ids | Out-Null
            }
        } finally {
            try {
                if ($vols.Count -gt 0) { Docker volume rm @vols | Out-Null }
            } finally {
                if ($networkCreated) { Docker network rm $net | Out-Null }
            }
        }
    }
}

# Disposable JSON topology, no public launcher or external network.
function Invoke-QAForgeTargetJsonTopologyAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[guid]$ProjectId,[switch]$PersistReport,[switch]$RecoveryRun)
    . ./scripts/TargetHostSupervisor.ps1
    $forward = @{}
    foreach ($key in $PSBoundParameters.Keys) { $forward[$key] = $PSBoundParameters[$key] }
    Invoke-QAForgeControlledSupervisor -Project $Project -Operation { Invoke-QAForgeTargetJsonTopologyAcceptanceCore @forward }
}

function Invoke-QAForgeTargetJsonTopologyAcceptanceCore {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[guid]$ProjectId,[switch]$PersistReport,[switch]$RecoveryRun)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'JSON topology requires disposable project' }
    . ./scripts/TargetTopologyAcceptance.ps1
    . ./scripts/TargetFirewallAcceptance.ps1
    . ./scripts/TargetRecovery.ps1
    . ./scripts/TargetResourceJournal.ps1
    . ./scripts/BoundedNative.ps1
    function Docker { Invoke-QAForgeTopologyDocker -Arguments ([string[]]$args) }
    if ($RecoveryRun -and $PersistReport) { throw 'Recovery cannot persist a report' }
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $storage = "$($Project)_storage"
    $net = "$Project-json-net"
    $ids = @()
    $journal = $null
    $fixture = 'backend/tests/target_json_topology.py'
    $control = 'backend/tests/target_firewall_control.py'
    $material = 'backend/tests/target_pipeline_material.py'
    $apiId = ((Docker @compose ps --status running -q api) -join '').Trim()
    if ($apiId -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid disposable API identity' }
    $apiImage = ((Docker inspect --format '{{.Image}}' $apiId) -join '').Trim()
    if ($apiImage -cnotmatch '^sha256:[a-f0-9]{64}$') { throw 'Invalid disposable broker image' }
    $common = @('--init','--user','10001:10001','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','64','--memory','256m','-e','PYTHONPATH=/app/backend')
    try {
        # The API container only executes trusted local fixture preparation and final checks.
        Docker cp $fixture "$($apiId):/home/qaforge/target_json_topology.py" | Out-Null
        $prepareRole = if ($RecoveryRun) { "prepare-recovery" } else { "prepare" }
        $lines = @(Docker exec $apiId python /home/qaforge/target_json_topology.py $prepareRole ($ProjectId.ToString()))
        if ($lines.Count -ne 2 -or $lines[1] -cnotmatch '^[a-f0-9]{64}$') { throw 'JSON manifest preparation failed' }
        $planText = [string]$lines[0]
        $sessionId = [guid](($planText | ConvertFrom-Json).session_id)
        $ownership = @("--label","qaforge.json.session=$sessionId","--label","qaforge.json.manifest=$($lines[1])","--label","qaforge.json.project=$Project")
        $digest = [string]$lines[1]
        $planPath = Join-Path $Root 'controlled-json-launch.json'
        [IO.File]::WriteAllText($planPath,$planText,[Text.Encoding]::ASCII)
        if ((Get-FileHash -LiteralPath $planPath -Algorithm SHA256).Hash.ToLowerInvariant() -cne $digest) { throw 'JSON manifest hash mismatch' }
        [IO.File]::WriteAllText((Join-Path $Root 'controlled-json-launch.sha256'),$digest,[Text.Encoding]::ASCII)
        Check $true "real PostgreSQL preflight nonmutating; stale, revoked and duplicate claims denied; exactly one concurrent claim"
        $journal = New-QAForgeSplitResourceJournal -Root $Root -Project $Project -SessionId $sessionId -Digest $digest -Profile json
        Docker network create --internal @ownership $net | Out-Null
        foreach ($network in @($net,$storage)) {
            if (((Docker network inspect --format '{{.Internal}}' $network) -join '').Trim() -cne 'true') { throw 'JSON fixture network is not internal' }
        }
        $mounts = @{}
        foreach ($name in @('connector','cert','trust','plan')) {
            $vol = "$Project-json-$name"
            Docker volume create @ownership $vol | Out-Null
            $mounts[$name] = "type=volume,source=$vol,target=/$name,volume-nocopy"
            Docker run --rm --name "$Project-json-init-$name" @ownership --network none --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --mount $mounts[$name] $WorkerImage python $material init "/$name"
        }
        Docker run --rm --name "$Project-json-certificate" @ownership --network none --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges --mount $mounts.cert --mount $mounts.trust $WorkerImage python $material certificate-and-trust
        Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments (@('run','--rm','-i','--name',"$Project-json-stage") + $ownership + @('--network','none') + $common + @('--mount',$mounts.plan,$WorkerImage,'python',$fixture,'stage',$digest)) -InputText $planText)
        $planMount = "$($mounts.plan),readonly"
        Check $true "same verified JSON launch staged write-once and mounted readonly"
        $server = ((Docker run -d --name "$Project-json-upstream" @common @ownership --network $net --sysctl net.ipv4.ip_unprivileged_port_start=0 --mount "$($mounts.cert),readonly" $WorkerImage python $fixture upstream) -join '').Trim()
        if ($server -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid JSON upstream identity' }; $ids += $server
        $canary = ((Docker run -d --name "$Project-json-canary" @common @ownership --network $net --sysctl net.ipv4.ip_unprivileged_port_start=0 $WorkerImage python $control serve) -join '').Trim()
        if ($canary -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid JSON canary identity' }; $ids += $canary
        $holder = ((Docker run -d --name "$Project-json-holder" @common @ownership --network $net $WorkerImage python $control hold) -join '').Trim()
        if ($holder -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid JSON namespace identity' }; $ids += $holder
        $upstreamIp = Wait-QAForgeFirewallFixture -Id $server -Network $net -ReadyMarker 'JSON TLS upstream ready' -Log (Join-Path $Root 'json-upstream-start.log')
        $canaryIp = Wait-QAForgeFirewallFixture -Id $canary -Network $net -ReadyMarker 'Fixture TCP and UDP listeners ready' -Log (Join-Path $Root 'json-canary-start.log')
        $holderIp = Wait-QAForgeFirewallFixture -Id $holder -Network $net -ReadyMarker 'Fixture connector namespace ready' -Log (Join-Path $Root 'json-holder-start.log')
        if (@(@($upstreamIp,$canaryIp,$holderIp) | Select-Object -Unique).Count -ne 3) { throw 'JSON fixture addresses not distinct' }
        Docker exec $holder python backend/tests/target_split_topology.py baseline $canaryIp
        $setup = @('--rm','--name',"$Project-json-firewall") + $ownership + @('--network',"container:$holder",'--user','0:0','--cap-drop','ALL','--cap-add','NET_ADMIN','--security-opt','no-new-privileges','--pids-limit','32','--memory','128m','-e','PYTHONPATH=/app/backend')
        Docker run @setup $WorkerImage python $control apply $upstreamIp
        $kernelBefore = Get-QAForgeRoutedFirewallSnapshot -Setup $setup -WorkerImage $WorkerImage -Allowed $upstreamIp -Holder $holder -Path (Join-Path $Root 'json-firewall-before.json')
        $connector = ((Docker run -d --name "$Project-json-connector" @common @ownership --network "container:$holder" --mount $mounts.connector --mount "$($mounts.trust),readonly" --mount $planMount $WorkerImage python $fixture connector $digest $upstreamIp $canaryIp) -join '').Trim()
        if ($connector -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid JSON connector identity' }; $ids += $connector
        $ready = $false
        for ($i=0; $i -lt 100; $i++) {
            $probe = Invoke-QAForgeBoundedDocker -Arguments @('exec',$connector,'test','-S','/connector/transport.sock') -TimeoutSeconds 5
            if ($probe.exit_code -eq 0) { $ready=$true; break }
            Start-Sleep -Milliseconds 100
        }
        if (-not $ready) { throw 'JSON connector failed readiness' }
        $brokerRole = if ($RecoveryRun) { "broker-recovery" } else { "broker" }
        $broker = ((Docker create --name "$Project-json-broker" @common @ownership --network $storage --add-host example.com.:1.1.1.1 --mount "$($mounts.connector),readonly" --mount $planMount -e QAFORGE_DB_HOST=db -e QAFORGE_DB_NAME=qaforge -e QAFORGE_DB_USER=qaforge -e QAFORGE_DB_PASSWORD $apiImage python /tmp/target_json_topology.py $brokerRole $digest) -join '').Trim()
        if ($broker -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid JSON broker identity' }; $ids += $broker
        Docker cp $fixture "$($broker):/tmp/target_json_topology.py" | Out-Null
        $clock = [Diagnostics.Stopwatch]::StartNew()
        Docker start $broker | Out-Null
        if ($RecoveryRun) {
            $barrier = $false
            while ($clock.Elapsed.TotalSeconds -lt 12) {
                $logs = (Docker logs $broker) -join "`n"
                if ($logs.Contains('JSON recovery barrier after first admitted GET')) { $barrier = $true; break }
                Start-Sleep -Milliseconds 100
            }
            if (-not $barrier) { throw 'JSON recovery barrier not reached' }
            Docker kill $broker | Out-Null
            $upstreamLog = @(Docker logs $server)
            if (@($upstreamLog | Where-Object { $_ -ceq "JSON upstream completed one approved TLS read" }).Count -ne 1) { throw "Recovery did not observe exactly one TLS read" }
            $upstreamLog | Set-Content -LiteralPath (Join-Path $Root "json-upstream-recovery.log") -Encoding UTF8
            Docker logs $broker | Set-Content -LiteralPath (Join-Path $Root "json-broker-recovery.log") -Encoding UTF8
            Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments @('exec','-i',$apiId,'python','/home/qaforge/target_json_topology.py','recovery-control',$digest,'before') -InputText $planText)
            Check $true "abrupt JSON broker loss retains one committed attempt; premature recovery denied"
            $kernelAfter = Get-QAForgeRoutedFirewallSnapshot -Setup $setup -WorkerImage $WorkerImage -Allowed $upstreamIp -Holder $holder -Path (Join-Path $Root 'json-firewall-after.json')
            Assert-QAForgeRoutedFirewallTraffic -Before $kernelBefore -After $kernelAfter -Log (Join-Path $Root 'json-firewall-counters.log')
            $wrongDigest = if ($digest -ceq ('0' * 64)) { '1' * 64 } else { '0' * 64 }
            $refused = $false
            try { Remove-QAForgeOwnedSplitContainers -Project $Project -SessionId $sessionId -Digest $wrongDigest -Profile json }
            catch { if ($_.Exception.Message -cne 'Conflicting controlled recovery labels') { throw }; $refused = $true }
            if (-not $refused) { throw 'Wrong JSON ownership digest was accepted' }
            foreach ($id in $ids) {
                if (((Docker inspect --format '{{.Id}}' $id) -join '').Trim() -cne $id) { throw 'Recovery ownership refusal modified a role' }
            }
            Check $true "mismatched ownership digest refused before any role deletion"
            $storageSpec = Read-QAForgeSplitResourceJournal -Path $journal -Project $Project -SessionId $sessionId -Digest $digest -Profile json
            $storageBefore = Get-QAForgeOwnedSplitStorage $storageSpec
            if (-not $storageBefore.network_id -or $storageBefore.volumes.Count -ne 4) { throw 'JSON owned storage not fully registered' }
            $wrongSpec = Get-QAForgeSplitResourceSpec -Project $Project -SessionId $sessionId -Digest $wrongDigest -Profile json
            $storageRefused = $false
            try { $null = Get-QAForgeOwnedSplitStorage $wrongSpec }
            catch { if ($_.Exception.Message -cne 'Conflicting controlled storage ownership') { throw }; $storageRefused = $true }
            if (-not $storageRefused) { throw 'Wrong JSON storage digest was accepted' }
            Check $true "mismatched storage ownership refused"
            Remove-QAForgeJournaledSplitResources -Path $journal -Project $Project -SessionId $sessionId -Digest $digest -Profile json
            $ids = @()
            # Reopen journal and repeat exact discovery to prove idempotent absence.
            Remove-QAForgeJournaledSplitResources -Path $journal -Project $Project -SessionId $sessionId -Digest $digest -Profile json
            Check $true "exact manifest-owned JSON roles, network and volumes removed without wildcard deletion"
            Start-Sleep -Seconds 21
            Invoke-QAForgeJournaledSessionRecovery -Path $journal -Project $Project -SessionId $sessionId -Digest $digest -Profile json
            Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments @('exec','-i',$apiId,'python','/home/qaforge/target_json_topology.py','recovery-control',$digest,'after') -InputText $planText)
            Check $true "expired JSON session failed idempotently; no refund, relaunch or success report"
            return
        }
        Wait-QAForgeSplitExit -Id $broker -Clock $clock -Limit 37
        Docker logs $broker | Tee-Object -FilePath (Join-Path $Root 'json-broker.log')
        if (((Docker inspect --format '{{.State.Running}}' $connector) -join '').Trim() -cne 'true') { throw 'JSON connector exited before trusted completion' }
        Docker exec $connector python $fixture signal $digest
        Wait-QAForgeSplitExit -Id $connector -Clock $clock -Limit 40
        Wait-QAForgeSplitExit -Id $server -Clock $clock -Limit 40
        Docker logs $connector | Tee-Object -FilePath (Join-Path $Root 'json-connector.log')
        Docker logs $server | Tee-Object -FilePath (Join-Path $Root 'json-upstream.log')
        $kernelAfter = Get-QAForgeRoutedFirewallSnapshot -Setup $setup -WorkerImage $WorkerImage -Allowed $upstreamIp -Holder $holder -Path (Join-Path $Root 'json-firewall-after.json')
        Assert-QAForgeRoutedFirewallTraffic -Before $kernelBefore -After $kernelAfter -Log (Join-Path $Root 'json-firewall-counters.log')
        Check $true "actual isolated JSON TLS GETs and independent kernel firewall enforced"
        $reportPath = Join-Path $Root 'controlled-json-observations.json'
        Docker cp "$($broker):/tmp/json-observations.json" $reportPath | Out-Null
        $report = Get-Content -Raw -LiteralPath $reportPath | ConvertFrom-Json
        # The stopped trusted broker exported only minimized assertions. Verify after all exact worker removals.
        Remove-QAForgeJournaledSplitResources -Path $journal -Project $Project -SessionId $sessionId -Digest $digest -Profile json
        $ids = @()
        Check $true "exact JSON topology role containers and owned storage removed before final verification"
        $envelope = @{plan=$planText;report=$report} | ConvertTo-Json -Depth 16 -Compress
        Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments @('exec','-i',$apiId,'python','/home/qaforge/target_json_topology.py','verify',$digest) -InputText $envelope)
        Check $true "exact ordered durable reservations, canonical manifest and minimized real assertions verified; static import denied"
        if ($PersistReport) {
            Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments @('exec','-i',$apiId,'python','/home/qaforge/target_json_topology.py','persist',$digest) -InputText $envelope)
            Check $true "trusted completed JSON report imported idempotently; wrong, partial and changed reports denied"
        }
    } catch {
        $failure = $_
        $ErrorActionPreference = 'Continue'
        foreach ($id in $ids) {
            try {
                $diagnostic = Invoke-QAForgeBoundedDocker -Arguments @('logs',$id) -TimeoutSeconds 5
                ($diagnostic.stdout + $diagnostic.stderr) | Set-Content -LiteralPath (Join-Path $Root "json-$id-failure.log") -Encoding UTF8
            } catch { Write-Warning 'Bounded fixture diagnostics unavailable' }
        }
        $ErrorActionPreference = 'Stop'
        throw $failure
    } finally {
        try {
            if ($journal) { Remove-QAForgeJournaledSplitResources -Path $journal -Project $Project -SessionId $sessionId -Digest $digest -Profile json }
        } finally { Docker exec $apiId rm -f /home/qaforge/target_json_topology.py | Out-Null }
    }
}

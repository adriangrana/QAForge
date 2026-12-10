# Bounded polling of exact owned container IDs; Docker CLI responsiveness is
# still a prerequisite. Never use a name-pattern deletion or unbounded wait.
function Wait-QAForgeSplitExit {
    param([string]$Id,[Diagnostics.Stopwatch]$Clock,[int]$Limit)
    if ($Id -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid split container identity' }
    do {
        if ($Clock.Elapsed.TotalSeconds -ge $Limit) { throw 'Split role exceeded host deadline' }
        $running = ((Docker inspect --format '{{.State.Running}}' $Id) -join '').Trim()
        if ($running -ceq 'false') { break }
        if ($running -cne 'true') { throw 'Invalid split role state' }
        Start-Sleep -Milliseconds 100
    } while ($true)
    if (((Docker inspect --format '{{.State.ExitCode}}' $Id) -join '').Trim() -cne '0') { throw 'Split role failed' }
}

# Disposable integrated split connector gate; never a production launcher.
function Invoke-QAForgeTargetTopologyAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[string]$Base,[hashtable]$Headers,[guid]$ProjectId,[switch]$PersistReport,[switch]$VerifyDashboard,[switch]$ManifestRun,[switch]$CancelRun,[switch]$RecoveryRun,[switch]$ComparisonRun,[ValidateSet('clean','defective')][string]$LabProfile,[pscustomobject]$LabRequest,[string]$WorkspaceProject)
    . ./scripts/TargetHostSupervisor.ps1
    $forward = @{}
    foreach ($key in $PSBoundParameters.Keys) { $forward[$key] = $PSBoundParameters[$key] }
    Invoke-QAForgeControlledSupervisor -Project $Project -Operation { Invoke-QAForgeTargetTopologyAcceptanceCore @forward }
}

# Host independently reads the committed row through the trusted local API
# container, not broker stdout or a browser-provided observation.
function Read-QAForgeStaticTerminalReceipt {
    param([string[]]$Compose,[string]$PlanText,[string]$Digest,[string]$SessionId,
          [ValidateSet('completed','cancelled','failed')][string]$Reason,
          [int]$ExpectedRequests,[string]$Path)
    if ($Digest -cnotmatch '^[a-f0-9]{64}$' -or $ExpectedRequests -lt 0 -or $ExpectedRequests -gt 100) {
        throw 'Invalid static receipt expectation'
    }
    $result = Invoke-QAForgeBoundedDocker -Arguments ($Compose + @('exec','-T','api','python','-m','qaforge.m2_target_launch','receipt',$Digest)) -InputText $PlanText
    if ($result.exit_code -ne 0 -or $result.stderr.Length -ne 0 -or
        $result.stdout.Length -lt 1 -or $result.stdout.Length -gt 1024) {
        throw 'Static terminal receipt unavailable'
    }
    $record = $result.stdout | ConvertFrom-Json
    $fields = @($record.PSObject.Properties.Name | Sort-Object)
    if (($fields -join ',') -cne 'close_reason,manifest_sha256,requests_used,schema,session_id' -or
        $record.schema -cne 'qaforge-static-broker-receipt-v1' -or
        $record.session_id -cne $SessionId -or $record.manifest_sha256 -cne $Digest -or
        $record.close_reason -cne $Reason -or
        ($record.requests_used -isnot [int] -and $record.requests_used -isnot [long]) -or
        $record.requests_used -ne $ExpectedRequests) {
        throw 'Static terminal receipt does not match trusted run outcome'
    }
    [IO.File]::WriteAllText($Path,$result.stdout,[Text.Encoding]::ASCII)
    Write-Host "Verified independent durable terminal receipt: $Reason, $ExpectedRequests reservations"
}

function Invoke-QAForgeTargetTopologyAcceptanceCore {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[string]$Base,[hashtable]$Headers,[guid]$ProjectId,[switch]$PersistReport,[switch]$VerifyDashboard,[switch]$ManifestRun,[switch]$CancelRun,[switch]$RecoveryRun,[switch]$ComparisonRun,[ValidateSet('clean','defective')][string]$LabProfile,[pscustomobject]$LabRequest,[string]$WorkspaceProject)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'Split topology requires a disposable project' }
    if ($VerifyDashboard -and -not $PersistReport) { throw 'Dashboard gate requires real persisted observations' }
    $abnormalRun = $CancelRun -or $RecoveryRun
    if ($LabProfile -and (-not $ManifestRun -or -not $PersistReport -or $abnormalRun -or $ComparisonRun -or $VerifyDashboard)) { throw 'Lab requires completed isolated manifest mode' }
    $approvedPaths = if ($LabProfile) { @('/','/catalog','/orders','/support') } else { @('/','/catalog') }
    $readBudget = @($approvedPaths).Count
    $operatorLab = $null -ne $LabRequest
    $labCleanupVerified = $false
    if ($operatorLab) {
        if (-not $LabProfile -or $WorkspaceProject -cnotmatch '^qaforge-m1-(local|(test|focus)-[a-f0-9]{8})$' -or
            $WorkspaceProject -ceq $Project -or $LabRequest.status -cne 'queued' -or
            $LabRequest.external_execution -ne $false -or $LabRequest.profile -cne $LabProfile -or
            $LabRequest.origin -cne "https://northstar-$LabProfile.qaforge.example" -or
            $LabRequest.project_id -cne $ProjectId.ToString() -or $LabRequest.policy_sha256 -cnotmatch '^[a-f0-9]{64}$' -or
            $LabRequest.max_requests -ne 4 -or $LabRequest.seconds -ne 35 -or $null -ne $LabRequest.session_id) {
            throw 'Invalid operator lab request'
        }
        $labId = ([guid]$LabRequest.id).ToString()
        if ($labId -cne $LabRequest.id -or $Project -cne ('qaforge-m1-focus-' + ([guid]$labId).ToString('N').Substring(0,8))) { throw 'Invalid lab resource identity' }
        $eidText = ([guid]$LabRequest.environment_id).ToString()
        $hostname = "northstar-$LabProfile.qaforge.example"
    } else {
        if ($WorkspaceProject) { throw 'Workspace override is restricted to fixed lab requests' }
        $WorkspaceProject = $Project
        $eidText = $ProjectId.ToString()
        $hostname = 'example.com'
    }
    if ($CancelRun -and $RecoveryRun) { throw 'Choose exactly one abnormal lifecycle gate' }
    if ($ComparisonRun -and (-not $ManifestRun -or -not $PersistReport -or $abnormalRun)) { throw 'Comparison requires completed manifest observation' }
    if ($abnormalRun -and (-not $ManifestRun -or $PersistReport -or $VerifyDashboard)) { throw 'Abnormal lifecycle requires isolated manifest mode without report import' }
    if ($ManifestRun -and (-not $abnormalRun -and (-not $PersistReport -or $VerifyDashboard))) { throw 'Manifest gate requires report persistence without unrelated UI/backup checks' }
    . ./scripts/TargetRecovery.ps1
    . ./scripts/TargetResourceJournal.ps1
    . ./scripts/BoundedNative.ps1
    function Docker { Invoke-QAForgeTopologyDocker -Arguments ([string[]]$args) }
    . ./scripts/TargetFirewallAcceptance.ps1
    $compose = @('compose','-f','compose.m1.yaml','-p',$WorkspaceProject)
    $storage = "$($WorkspaceProject)_storage"
    $net = "$Project-split-net"
    $ids = @()
    $vols = @()
    $networkCreated = $false
    $journal = $null
    $apiId = ((Docker @compose ps --status running -q api) -join '').Trim()
    if ($apiId -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid disposable API identity' }
    if ($operatorLab) {
        $apiInfo = @(((Docker inspect $apiId) -join "`n" | ConvertFrom-Json))[0]
        if ($apiInfo.Id -cne $apiId -or $apiInfo.Config.Labels.'com.docker.compose.project' -cne $WorkspaceProject -or
            $apiInfo.Config.Labels.'com.docker.compose.service' -cne 'api' -or -not $apiInfo.State.Running -or
            $null -eq $apiInfo.NetworkSettings.Networks.PSObject.Properties[$storage]) { throw 'Lab workspace API identity mismatch' }
    }
    $apiImage = ((Docker inspect --format '{{.Image}}' $apiId) -join '').Trim()
    if ($apiImage -cnotmatch '^sha256:[a-f0-9]{64}$') { throw 'Invalid broker image identity' }
    $pidText = $ProjectId.ToString()
    if ($operatorLab) {
        $labBase = "$Base/projects/$pidText/environments/$eidText/lab-runs/$labId"
        $current = Invoke-RestMethod -Uri $labBase -Headers $Headers -TimeoutSec 10
        if ($current.status -cne 'queued' -or $current.policy_sha256 -cne $LabRequest.policy_sha256 -or
            $current.id -cne $labId -or $current.origin -cne $LabRequest.origin -or
            $current.project_id -cne $pidText -or $current.environment_id -cne $eidText) { throw 'Lab request no longer launchable' }
        $target = $current
        $identity = @($pidText,$eidText,$labId,$labId,$current.policy_sha256)
    } else {
        $targetBase = "$Base/projects/$pidText/environments/$pidText/targets"
        $h = @{Authorization=$Headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
        $targetRequest = @{origin='https://example.com';paths=@($approvedPaths);max_requests=$readBudget;validity_hours=1} | ConvertTo-Json -Compress
        $target = Invoke-RestMethod -Method Post -Uri $targetBase -Headers $h -ContentType 'application/json' -Body $targetRequest -TimeoutSec 10
        $approval = @{policy_sha256=$target.policy_sha256;confirm=$true} | ConvertTo-Json -Compress
        $target = Invoke-RestMethod -Method Post -Uri "$targetBase/$($target.id)/approve" -Headers $Headers -ContentType 'application/json' -Body $approval -TimeoutSec 10
        if ($target.status -ne 'approved' -or $target.execution_enabled) { throw 'Invalid inactive fixture approval' }
        $identity = @($pidText,$pidText,$target.id,([guid]::NewGuid().ToString()),$target.policy_sha256)
    }
    $planText = $null
    $planDigest = $null
    if ($ManifestRun) {
        $duration = if ($RecoveryRun) { 20 } else { 35 }
        $request = @{session_id=$identity[3];project_id=$pidText;environment_id=$eidText;target_id=$target.id;
            policy_sha256=$target.policy_sha256;max_requests=$readBudget;seconds=$duration;addresses=@('1.1.1.1');start_path='/';max_pages=$readBudget;confirmed=$true}
        $prepared = Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_target_launch','prepare')) -InputText ($request | ConvertTo-Json -Compress)
        $lines = @(Write-QAForgeDockerOutput $prepared)
        if ($lines.Count -ne 2 -or $lines[1] -cnotmatch '^[a-f0-9]{64}$') { throw 'Manifest preparation failed' }
        $planText = [string]$lines[0]
        $planDigest = [string]$lines[1]
        $planPath = Join-Path $Root 'controlled-launch-plan.json'
        [IO.File]::WriteAllText($planPath,$planText,[Text.Encoding]::ASCII)
        if ((Get-FileHash -LiteralPath $planPath -Algorithm SHA256).Hash.ToLowerInvariant() -cne $planDigest) { throw 'Host manifest digest mismatch' }
        [IO.File]::WriteAllText((Join-Path $Root 'controlled-launch-plan.sha256'),$planDigest,[Text.Encoding]::ASCII)
    }
    $control = 'backend/tests/target_firewall_control.py'
    $fixture = 'backend/tests/target_split_topology.py'
    $material = 'backend/tests/target_pipeline_material.py'
    $common = @('--init','--user','10001:10001','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','64','--memory','256m','-e','PYTHONPATH=/app/backend')
    $runLabels = @()
    if ($ManifestRun) {
        $runLabels = @('--label',"qaforge.static.session=$($identity[3])",'--label',"qaforge.static.manifest=$planDigest",'--label',"qaforge.static.project=$Project")
        $common += $runLabels
    }
    try {
        if ($ManifestRun) { $journal = New-QAForgeSplitResourceJournal -Root $Root -Project $Project -SessionId ([guid]$identity[3]) -Digest $planDigest -Profile static }
        Docker network create --internal @runLabels $net | Out-Null
        $networkCreated = $true
        foreach ($network in @($net,$storage)) {
            if (((Docker network inspect --format '{{.Internal}}' $network) -join '').Trim() -cne 'true') { throw 'Fixture network not internal' }
        }
        $mounts = @{}
        $volumeNames = @('ipc','connector','cert','trust')
        if ($ManifestRun) { $volumeNames += 'plan' }
        foreach ($name in $volumeNames) {
            $vol = "$Project-split-$name"
            Docker volume create @runLabels $vol | Out-Null
            $vols += $vol
            $mounts[$name] = "type=volume,source=$vol,target=/$name,volume-nocopy"
            Docker run --rm --name "$Project-split-init-$name" @runLabels --network none --user 0:0 --cap-drop ALL --cap-add CHOWN --security-opt no-new-privileges --mount $mounts[$name] $WorkerImage python $material init "/$name"
        }
        Docker run --rm --name "$Project-split-certificate" @runLabels --network none --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges --mount $mounts.cert --mount $mounts.trust $WorkerImage python $material certificate-and-trust $hostname
        $planMountArgs = @()
        if ($ManifestRun) {
            $stageResult = Invoke-QAForgeBoundedDocker -Arguments (@('run','--rm','-i','--name',"$Project-split-stage") + $runLabels + @('--network','none','--user','10001:10001','--cap-drop','ALL','--security-opt','no-new-privileges','-e','PYTHONPATH=/app/backend','--mount',$mounts.plan,$WorkerImage,'python','-m','qaforge.target_runtime','stage',$planDigest)) -InputText $planText
            Write-QAForgeDockerOutput $stageResult
            $planMountArgs = @('--mount',"$($mounts.plan),readonly")
            Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_target_launch','check',$planDigest)) -InputText $planText)
            $review = Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_target_launch','review-provisioning',$planDigest)) -InputText $planText
            $reviewText = (Write-QAForgeDockerOutput $review) -join "`n"
            $reviewData = $reviewText | ConvertFrom-Json
            if ($reviewData.manifest_sha256 -cne $planDigest -or $reviewData.session_id -cne $identity[3] -or
                $reviewData.external_execution -ne $false -or $reviewData.kernel_verified -ne $false -or
                $reviewData.images_verified -ne $false -or $reviewData.firewall_sha256 -cnotmatch '^[a-f0-9]{64}$') {
                throw 'Invalid read-only provisioning review'
            }
            [IO.File]::WriteAllText((Join-Path $Root 'provisioning-review.json'),$reviewText,[Text.Encoding]::ASCII)
            Check $true "same canonical launch manifest staged once with verified digest and readonly mounts; read-only public firewall review retained, no external activation"
        }
        $upstreamRole = if ($ComparisonRun) { 'upstream-clean' } else { 'upstream' }
        $upstreamArgs = if ($LabProfile) { @('-m','testlab.app','--variant',$LabProfile,'--port','443','--pilot','--pilot-host',$hostname) } else { @($fixture,$upstreamRole) }
        $server = ((Docker run -d --name "$Project-split-upstream" @common --network $net --sysctl net.ipv4.ip_unprivileged_port_start=0 --mount "$($mounts.cert),readonly" $WorkerImage python @upstreamArgs) -join '').Trim()
        if ($server -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid upstream identity' }; $ids += $server
        $canary = ((Docker run -d --name "$Project-split-canary" @common --network $net --sysctl net.ipv4.ip_unprivileged_port_start=0 $WorkerImage python $control serve) -join '').Trim()
        if ($canary -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid canary identity' }; $ids += $canary
        $holder = ((Docker run -d --name "$Project-split-holder" @common --network $net $WorkerImage python $control hold) -join '').Trim()
        if ($holder -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid namespace identity' }; $ids += $holder
        $upstreamIp = Wait-QAForgeFirewallFixture -Id $server -Network $net -ReadyMarker 'Split TLS upstream ready' -Log (Join-Path $Root 'split-upstream-start.log')
        $canaryIp = Wait-QAForgeFirewallFixture -Id $canary -Network $net -ReadyMarker 'Fixture TCP and UDP listeners ready' -Log (Join-Path $Root 'split-canary-start.log')
        $holderIp = Wait-QAForgeFirewallFixture -Id $holder -Network $net -ReadyMarker 'Fixture connector namespace ready' -Log (Join-Path $Root 'split-holder-start.log')
        if (@(@($upstreamIp,$canaryIp,$holderIp) | Select-Object -Unique).Count -ne 3) { throw 'Fixture addresses not distinct' }
        # This fixed synthetic probe contains no credentials or target content.
        # Retain its own traceback before any container teardown; the generic
        # native adapter deliberately does not echo arbitrary stderr.
        $baseline = Invoke-QAForgeBoundedDocker -Arguments @('exec',$holder,'python',$fixture,'baseline',$canaryIp)
        ($baseline.stdout + "`n" + $baseline.stderr) | Set-Content -LiteralPath (Join-Path $Root 'split-baseline.log') -Encoding UTF8
        if ($baseline.exit_code -ne 0) {
            throw "Split baseline probe failed (exit $($baseline.exit_code)); see split-baseline.log"
        }
        Write-QAForgeDockerOutput $baseline
        $setup = @('--rm','--name',"$Project-split-firewall") + $runLabels + @('--network',"container:$holder",'--user','0:0','--cap-drop','ALL','--cap-add','NET_ADMIN','--security-opt','no-new-privileges','--pids-limit','32','--memory','128m','-e','PYTHONPATH=/app/backend')
        Docker run @setup $WorkerImage python $control apply $upstreamIp
        $kernelBefore = Get-QAForgeRoutedFirewallSnapshot -Setup $setup -WorkerImage $WorkerImage -Allowed $upstreamIp -Holder $holder -Path (Join-Path $Root 'split-firewall-before.json')
        # The connector starts only after the policy was installed. No DB network or TLS key.
        $connectorArgs = @('connector') + $identity + @($upstreamIp,$canaryIp)
        $terminalReason = if ($operatorLab) { 'operator' } elseif ($abnormalRun) { 'cancelled' } else { 'completed' }
        if ($ManifestRun) { $connectorArgs = @('manifest-connector',$planDigest,$upstreamIp,$canaryIp,$terminalReason) }
        if ($LabProfile) { $connectorArgs[0] = 'lab-manifest-connector' }
        $connector = ((Docker run -d --name "$Project-split-connector" @common --network "container:$holder" --mount $mounts.connector --mount "$($mounts.trust),readonly" @planMountArgs $WorkerImage python $fixture @connectorArgs) -join '').Trim()
        if ($connector -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid connector identity' }; $ids += $connector
        $ready = $false
        for ($i=0; $i -lt 100; $i++) {
            $probe = Invoke-QAForgeBoundedDocker -Arguments @('exec',$connector,'test','-S','/connector/transport.sock') -TimeoutSeconds 5
            if ($probe.exit_code -eq 0) { $ready=$true; break }
            Start-Sleep -Milliseconds 100
        }
        if (-not $ready) { throw 'Split connector failed readiness' }
        # The trusted broker only joins the existing disposable DB network.
        # The logical host record is synthetic, never public DNS.
        $brokerArgs = @('broker') + $identity
        if ($ManifestRun) { $brokerArgs = @('manifest-broker',$planDigest) }
        if ($abnormalRun) { $brokerArgs = @('manifest-cancel-broker',$planDigest) }
        if ($LabProfile) { $brokerArgs[0] = 'lab-manifest-broker' }
        $broker = ((Docker create --name "$Project-split-broker" @common --network $storage --add-host "$($hostname).:1.1.1.1" --mount $mounts.ipc --mount "$($mounts.connector),readonly" @planMountArgs -e QAFORGE_DB_HOST=db -e QAFORGE_DB_NAME=qaforge -e QAFORGE_DB_USER=qaforge -e QAFORGE_DB_PASSWORD $apiImage python /tmp/target_split_topology.py @brokerArgs) -join '').Trim()
        if ($broker -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid broker identity' }; $ids += $broker
        Docker cp $fixture "$($broker):/tmp/target_split_topology.py" | Out-Null
        Docker cp backend/tests/target_pipeline_broker.py "$($broker):/tmp/target_pipeline_broker.py" | Out-Null
        $executionClock = [Diagnostics.Stopwatch]::StartNew()
        Docker start $broker | Out-Null
        $ready = $false
        for ($i=0; $i -lt 100; $i++) {
            $probe = Invoke-QAForgeBoundedDocker -Arguments @('exec',$broker,'test','-S','/ipc/bridge.sock') -TimeoutSeconds 5
            if ($probe.exit_code -eq 0) { $ready=$true; break }
            Start-Sleep -Milliseconds 100
        }
        if (-not $ready) { throw 'Split broker failed readiness' }
        if ($ManifestRun) {
            $browserArgs = @('-m','qaforge.target_runtime','browser',$planDigest)
            if ($abnormalRun) { $browserArgs = @('backend/tests/target_cancel_browser.py',$planDigest) }
            $browserId = ((Docker create --name "$Project-split-browser" --init --network none --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m --mount "$($mounts.ipc),readonly" @planMountArgs @runLabels -e PYTHONPATH=/app/backend $WorkerImage python @browserArgs) -join '').Trim()
            if ($browserId -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid browser identity' }; $ids += $browserId
            function Stop-QAForgeRevokedLab {
                # A revocation is already durable. Stop the exact browser,
                # publish trusted cancellation to the supervised roles and
                # let the manifest-owned finally path verify all cleanup.
                Docker rm -f $browserId | Out-Null
                Docker exec $broker python -m qaforge.target_lifecycle signal $planDigest cancelled
                Wait-QAForgeSplitExit -Id $broker -Clock $executionClock -Limit 35
                Docker exec $connector python -m qaforge.target_lifecycle signal $planDigest cancelled
                Wait-QAForgeSplitExit -Id $connector -Clock $executionClock -Limit 38
                Write-Host 'Lab revocation acknowledged by both supervised roles'
            }
            if ($operatorLab) {
                $live = Invoke-RestMethod -Uri $labBase -Headers $Headers -TimeoutSec 5
                if ($live.status -ceq 'revoking') { Stop-QAForgeRevokedLab; return }
                if ($live.status -cne 'running') { throw 'Lab admission stopped before browser start' }
            }
            Docker start $browserId | Out-Null
            if ($abnormalRun) {
                $barrierLimit = if ($RecoveryRun) { 12 } else { 20 }
                do {
                    $browserLog = (Docker logs $browserId) -join "`n"
                    if ($browserLog -match 'Live Chromium reached cancellation barrier after approved read') { break }
                    if ($executionClock.Elapsed.TotalSeconds -ge $barrierLimit -or ((Docker inspect --format '{{.State.Running}}' $browserId) -join '').Trim() -cne 'true') { throw 'Live cancellation barrier not reached' }
                    Start-Sleep -Milliseconds 100
                } while ($true)
                if (((Docker top $browserId) -join "`n") -notmatch '(?i)(chrome|chromium)') { throw 'Expected actual live Chromium process' }
                Check $true "actual live Chromium paused after one approved TLS read"
                if ($RecoveryRun) {
                    # Model an abrupt supervisor loss, not an orderly terminal decision.
                    Docker rm -f $broker | Out-Null
                    $ids = @($ids | Where-Object { $_ -cne $broker })
                    Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-','interrupted') + $identity + @($planDigest)) -InputText (Get-Content -Raw -LiteralPath 'backend/tests/target_recovery_control.py'))
                    $ErrorActionPreference = 'Continue'
                    try {
                        $denial = Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_target_launch','recover-expired',$planDigest,'cleanup-verified')) -InputText $planText
                        ($denial.stdout + $denial.stderr) | Set-Content -LiteralPath (Join-Path $Root 'early-recovery-denial.log')
                        $earlyRecovery = $denial.exit_code
                    } finally { $ErrorActionPreference = 'Stop' }
                    if ($earlyRecovery -ne 2) { throw 'Expected explicit premature recovery denial (exit 2)' }
                    Check $true "abrupt broker loss leaves spent attempt durable; premature recovery denied"
                    $kernelAfter = Get-QAForgeRoutedFirewallSnapshot -Setup $setup -WorkerImage $WorkerImage -Allowed $upstreamIp -Holder $holder -Path (Join-Path $Root 'recovery-firewall-after.json')
                    Assert-QAForgeRoutedFirewallTraffic -Before $kernelBefore -After $kernelAfter -Log (Join-Path $Root 'recovery-firewall-counters.log')
                    $storageSpec = Read-QAForgeSplitResourceJournal -Path $journal -Project $Project -SessionId ([guid]$identity[3]) -Digest $planDigest -Profile static
                    $storageBefore = Get-QAForgeOwnedSplitStorage $storageSpec
                    if (-not $storageBefore.network_id -or $storageBefore.volumes.Count -ne 5) { throw 'Static owned storage not fully registered' }
                    Remove-QAForgeJournaledSplitResources -Path $journal -Project $Project -SessionId ([guid]$identity[3]) -Digest $planDigest -Profile static
                    Remove-QAForgeJournaledSplitResources -Path $journal -Project $Project -SessionId ([guid]$identity[3]) -Digest $planDigest -Profile static
                    foreach ($id in $ids) {
                        if (((Docker ps -a --no-trunc --filter "id=$id" --format '{{.ID}}') -join '').Trim()) { throw 'Previously registered recovery container still present' }
                    }
                    $ids = @()
                    Check $true "interrupted session role containers and owned storage discovered by exact identity and removed idempotently"
                    # The DB clock is authoritative; allow startup/claim offset without busy waiting.
                    $remaining = 23 - $executionClock.Elapsed.TotalSeconds
                    if ($remaining -gt 0) { Start-Sleep -Milliseconds ([int][math]::Ceiling($remaining*1000)) }
                    Invoke-QAForgeJournaledSessionRecovery -Path $journal -Project $Project -SessionId ([guid]$identity[3]) -Digest $planDigest -Profile static
                    Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-','recovered') + $identity + @($planDigest)) -InputText (Get-Content -Raw -LiteralPath 'backend/tests/target_recovery_control.py'))
                    Read-QAForgeStaticTerminalReceipt -Compose $compose -PlanText $planText -Digest $planDigest -SessionId $identity[3] -Reason failed -ExpectedRequests 1 -Path (Join-Path $Root 'static-terminal-receipt.json')
                    Check $true "expired interrupted session marked failed idempotently; no report or reused budget"
                    return
                }
                Docker exec $broker python -m qaforge.target_lifecycle signal $planDigest cancelled
                Wait-QAForgeSplitExit -Id $broker -Clock $executionClock -Limit 28
                Docker exec $connector python -m qaforge.target_lifecycle signal $planDigest cancelled
                Wait-QAForgeSplitExit -Id $connector -Clock $executionClock -Limit 30
                Docker logs $broker | Tee-Object -FilePath (Join-Path $Root 'cancel-broker.log')
                Docker logs $connector | Tee-Object -FilePath (Join-Path $Root 'cancel-connector.log')
                Docker rm -f $browserId | Out-Null
                $ids = @($ids | Where-Object { $_ -cne $browserId })
                if (((Docker ps -a --no-trunc --filter "id=$browserId" --format '{{.ID}}') -join '').Trim()) { throw 'Cancelled browser still present' }
                Check $true "trusted cancellation closed broker and connector and removed exact live Chromium container"
                Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-') + $identity) -InputText (Get-Content -Raw -LiteralPath 'backend/tests/target_cancel_control.py'))
                Check $true "cancelled durable session rejects new reads, relaunch, success close and report import"
                $kernelAfter = Get-QAForgeRoutedFirewallSnapshot -Setup $setup -WorkerImage $WorkerImage -Allowed $upstreamIp -Holder $holder -Path (Join-Path $Root 'cancel-firewall-after.json')
                Assert-QAForgeRoutedFirewallTraffic -Before $kernelBefore -After $kernelAfter -Log (Join-Path $Root 'cancel-firewall-counters.log')
                Read-QAForgeStaticTerminalReceipt -Compose $compose -PlanText $planText -Digest $planDigest -SessionId $identity[3] -Reason cancelled -ExpectedRequests 1 -Path (Join-Path $Root 'static-terminal-receipt.json')
                Check $true "independent kernel egress remained enforced during live cancellation"
                return
            }
            do {
                if ($operatorLab) {
                    $live = Invoke-RestMethod -Uri $labBase -Headers $Headers -TimeoutSec 5
                    if ($live.status -ceq 'revoking') { Stop-QAForgeRevokedLab; return }
                    if ($live.status -cne 'running') { throw 'Lab admission stopped during execution' }
                }
                $browserRunning = ((Docker inspect --format '{{.State.Running}}' $browserId) -join '').Trim()
                if ($browserRunning -ceq 'false') { break }
                if ($browserRunning -cne 'true' -or $executionClock.Elapsed.TotalSeconds -ge 35) { throw 'Manifest browser exceeded execution deadline' }
                Start-Sleep -Milliseconds 100
            } while ($true)
            if ($executionClock.Elapsed.TotalSeconds -ge 35) { throw 'Manifest browser exceeded execution deadline' }
            Docker logs $browserId | Tee-Object -FilePath (Join-Path $Root 'split-browser.log')
            if (((Docker inspect --format '{{.State.ExitCode}}' $browserId) -join '').Trim() -cne '0') { throw 'Manifest browser worker failed' }
            if (((Docker inspect --format '{{.State.Running}}' $broker) -join '').Trim() -cne 'true') { throw 'Broker exited before trusted browser completion' }
            if ($operatorLab) {
                $live = Invoke-RestMethod -Uri $labBase -Headers $Headers -TimeoutSec 5
                if ($live.status -ceq 'revoking') { Stop-QAForgeRevokedLab; return }
                if ($live.status -cne 'running') { throw 'Lab admission stopped before completion' }
            }
            Docker exec $broker python -m qaforge.target_lifecycle signal $planDigest completed
            Check $true "broker stayed alive until the host verified successful browser exit and published terminal decision"
            Wait-QAForgeSplitExit -Id $broker -Clock $executionClock -Limit 35
            if (((Docker inspect --format '{{.State.Running}}' $connector) -join '').Trim() -cne 'true') { throw 'Connector exited before trusted terminal decision' }
            Docker exec $connector python -m qaforge.target_lifecycle signal $planDigest completed
            Wait-QAForgeSplitExit -Id $connector -Clock $executionClock -Limit 38
        } elseif ($PersistReport) {
            $browserId = ((Docker create --name "$Project-split-browser" --init --network none --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m --mount "$($mounts.ipc),readonly" -e QAFORGE_CONTROLLED_REPORT=1 $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/target_pipeline_acceptance.py) -join '').Trim()
            if ($browserId -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid browser identity' }; $ids += $browserId
            Docker start -a $browserId | Tee-Object -FilePath (Join-Path $Root 'split-browser.log')
            if (((Docker inspect --format '{{.State.ExitCode}}' $browserId) -join '').Trim() -cne '0') { throw 'Browser report producer failed' }
        } else {
        Docker run --rm --init --network none --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m --mount "$($mounts.ipc),readonly" $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/target_pipeline_acceptance.py | Tee-Object -FilePath (Join-Path $Root 'split-browser.log')
        }
        foreach ($item in @(@{id=$broker;name='broker'},@{id=$connector;name='connector'},@{id=$server;name='upstream'})) {
            if ($ManifestRun) {
                Wait-QAForgeSplitExit -Id $item.id -Clock $executionClock -Limit 40
                $code = '0'
            } else { $code = ((Docker wait $item.id) -join '').Trim() }
            Docker logs $item.id | Tee-Object -FilePath (Join-Path $Root "split-$($item.name).log")
            if ($code -cne '0') { throw "Split $($item.name) did not complete successfully" }
        }
        $kernelAfter = Get-QAForgeRoutedFirewallSnapshot -Setup $setup -WorkerImage $WorkerImage -Allowed $upstreamIp -Holder $holder -Path (Join-Path $Root 'split-firewall-after.json')
        Assert-QAForgeRoutedFirewallTraffic -Before $kernelBefore -After $kernelAfter -Log (Join-Path $Root 'split-firewall-counters.log')
        if ($ManifestRun) {
            Read-QAForgeStaticTerminalReceipt -Compose $compose -PlanText $planText -Digest $planDigest -SessionId $identity[3] -Reason completed -ExpectedRequests $readBudget -Path (Join-Path $Root 'static-terminal-receipt.json')
        }
        Check $true "split Chromium, durable DB broker and independent kernel-filtered TLS connector completed $readBudget approved reads"
        if ($PersistReport) {
            $payloadFile = Join-Path $Root 'controlled-observations.json'
            Docker cp "$($browserId):/tmp/static-observations.json" $payloadFile | Out-Null
            if ((Get-Item -LiteralPath $payloadFile).Length -gt 1048576) { throw 'Observation payload exceeds limit' }
            $reportBase = "$Base/projects/$pidText/environments/$eidText/static-reports"
            $sessionId = $identity[3]
            $payload = Get-Content -Raw -LiteralPath $payloadFile
            $importArgs = $identity
            $importPayload = $payload
            if ($ManifestRun) {
                $importArgs = @('manifest',$planDigest)
                $importPayload = @{plan=$planText;payload=($payload | ConvertFrom-Json)} | ConvertTo-Json -Depth 12 -Compress
            }
            if ($operatorLab) {
                # Publish only after exact owned resource removal. Do not create
                # test control projects or assert seeded outcomes in user runs.
                Remove-QAForgeJournaledSplitResources -Path $journal -Project $Project -SessionId ([guid]$identity[3]) -Digest $planDigest -Profile static
                $labCleanupVerified = $true
                $ids = @()
                $publication = Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_target_reports') + $importArgs) -InputText $importPayload
                if ($publication.exit_code -ne 0) {
                    $live = Invoke-RestMethod -Uri $labBase -Headers $Headers -TimeoutSec 5
                    if ($live.status -ceq 'revoked' -and $null -eq $live.report_sha256) {
                        Write-Host 'Lab revoked before report publication; cleanup verified'
                        return
                    }
                }
                Write-QAForgeDockerOutput $publication
                $saved = Invoke-RestMethod -Uri "$reportBase/$sessionId" -Headers $Headers -TimeoutSec 10
                if ($saved.session_id -cne $sessionId -or $saved.target_id -cne $labId -or
                    $saved.project_id -cne $pidText -or $saved.environment_id -cne $eidText -or
                    $saved.origin -cne $LabRequest.origin -or $saved.report_sha256 -cnotmatch '^[a-f0-9]{64}$') {
                    throw 'Operator lab report identity mismatch'
                }
                $saved | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $Root 'persisted-static-report.json') -Encoding UTF8
                Write-Host "Lab report saved: $sessionId"
                return
            }
            Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_target_reports') + $importArgs) -InputText $importPayload)
            $first = Invoke-RestMethod -Uri "$reportBase/$sessionId" -Headers $Headers -TimeoutSec 10
            if ($ManifestRun) {
                Docker cp $planPath "$($apiId):/home/qaforge/qaforge-controlled-manifest.json" | Out-Null
                try {
                    Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-',$planDigest)) -InputText (Get-Content -Raw -LiteralPath 'backend/tests/target_manifest_binding_control.py'))
                    Check $true "claimed manifest digest persisted; alternate or omitted manifest cannot import report"
                } finally { Docker exec $apiId rm -f /home/qaforge/qaforge-controlled-manifest.json | Out-Null }
            }
            Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_target_reports') + $importArgs) -InputText $importPayload)
            $again = Invoke-RestMethod -Uri "$reportBase/$sessionId" -Headers $Headers -TimeoutSec 10
            $list = Invoke-RestMethod -Uri $reportBase -Headers $Headers -TimeoutSec 10
            $states = @($first.report.states)
            $catalogStatus = if ($ComparisonRun -or $LabProfile -eq 'clean') { 200 } else { 404 }
            $reportCount = if ($ComparisonRun) { 2 } else { 1 }
            if ($first.source_kind -ne 'controlled_fixture' -or $first.report.classification -ne 'observations_only' -or
                $first.report.requests_used -ne $readBudget -or $states.Count -ne $readBudget -or $states[0].path -ne '/' -or $states[0].http_status -ne 200 -or
                $states[1].path -ne '/catalog' -or $states[1].http_status -ne $catalogStatus -or
                $first.report_sha256 -cne $again.report_sha256 -or $first.imported_at -ne $again.imported_at -or @($list.items).Count -ne $reportCount -or
                $list.items[0].session_id -ne $sessionId) { throw 'Persisted observation contract mismatch' }
            if ($LabProfile) {
                $ordersStatus = if ($LabProfile -ceq 'clean') { 200 } else { 500 }
                Check ($states[2].path -ceq '/orders' -and $states[2].http_status -eq $ordersStatus -and
                    $states[3].path -ceq '/support' -and $states[3].http_status -eq 200 -and
                    @($states | Where-Object outcome -ne 'observed').Count -eq 0 -and
                    $first.report.stop_reason -ceq 'frontier_exhausted') "independent $LabProfile lab has four observed pages and exact seeded HTTP statuses"
            }
            $changed = $payload | ConvertFrom-Json
            $changed.states[1].http_status = 500
            $ErrorActionPreference = 'Continue'
            try {
                $changedPayload = $changed | ConvertTo-Json -Depth 10 -Compress
                if ($ManifestRun) { $changedPayload = @{plan=$planText;payload=$changed} | ConvertTo-Json -Depth 12 -Compress }
                $conflict = Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_target_reports') + $importArgs) -InputText $changedPayload
                ($conflict.stdout + $conflict.stderr) | Set-Content -LiteralPath (Join-Path $Root 'report-conflict.log')
                $conflictCode = $conflict.exit_code
            } finally { $ErrorActionPreference = 'Stop' }
            if ($conflictCode -eq 0) { throw 'Changed report unexpectedly accepted' }
            if ($ComparisonRun) {
                $otherProject = @((Invoke-RestMethod -Uri "$Base/projects" -Headers $Headers -TimeoutSec 10).items | Where-Object { $_.name -ceq 'Report isolation control' })[0]
                if (-not $otherProject) { throw 'Comparison isolation control project missing' }
            } else {
                $other = @{Authorization=$Headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
                $controlName = if ($LabProfile) { "Lab $LabProfile isolation control" } else { 'Report isolation control' }
                $otherProject = Invoke-RestMethod -Method Post -Uri "$Base/projects" -Headers $other -ContentType 'application/json' -Body (@{name=$controlName} | ConvertTo-Json -Compress) -TimeoutSec 10
            }
            $otherBase = "$Base/projects/$($otherProject.id)/environments/$($otherProject.id)/static-reports"
            if (@((Invoke-RestMethod -Uri $otherBase -Headers $Headers -TimeoutSec 10).items).Count -ne 0) { throw 'Report leaked to other project' }
            $missing = $false
            try { Invoke-RestMethod -Uri "$otherBase/$sessionId" -Headers $Headers -TimeoutSec 10 | Out-Null }
            catch { if ([int]$_.Exception.Response.StatusCode -ne 404) { throw }; $missing=$true }
            if (-not $missing) { throw 'Cross-project report detail leaked' }
            $final = Invoke-RestMethod -Uri "$reportBase/$sessionId" -Headers $Headers -TimeoutSec 10
            Check ($final.report_sha256 -ceq $first.report_sha256) "actual Chromium observations persisted, idempotent and scope-filtered; changed report refused"
            $first | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $Root 'persisted-static-report.json') -Encoding UTF8
            if ($VerifyDashboard) {
                Docker run --rm --init --network $storage --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $WorkerImage python -m pytest -q -p no:cacheprovider backend/tests/static_reports_ui_acceptance.py | Tee-Object -FilePath (Join-Path $Root 'static-report-dashboard.log')
                Check $true "real dashboard shows persisted static observations, JSON export and scope isolation"
            } elseif (-not $ManifestRun) {
            Docker @compose stop api
            $backup = & ./scripts/Backup-M1.ps1 -Project $Project -BackupRoot (Join-Path $Root 'static-report-backup')
            $manifest = Get-Content -Raw -LiteralPath (Join-Path $backup.folder 'manifest.json') | ConvertFrom-Json
            $verified = & ./scripts/Test-M1Backup.ps1 -Folder $backup.folder
            $verified | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $backup.folder 'verification.json') -Encoding UTF8
            Check ($manifest.schema -eq 'qaforge-m2-backup-v12' -and @($manifest.tables).Count -eq 19 -and
                ($manifest.tables | Where-Object name -eq 'target_static_reports').rows -eq 1 -and $verified.verified -and
                $verified.container_removed -and $verified.schema_versions -eq '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20') "nonempty static report survives isolated schema-20 archive restore"
            Docker @compose up -d --wait
            $restored = Invoke-RestMethod -Uri "$reportBase/$sessionId" -Headers $Headers -TimeoutSec 10
            Check ($restored.report_sha256 -ceq $first.report_sha256) "source static report survives service restart"
            }
        }
    } catch {
        $failure = $_
        $ErrorActionPreference = 'Continue'
        foreach ($id in $ids) {
            try {
                $diagnostic = Invoke-QAForgeBoundedDocker -Arguments @('logs',$id) -TimeoutSeconds 5
                ($diagnostic.stdout + $diagnostic.stderr) | Set-Content -LiteralPath (Join-Path $Root "split-$id-failure.log") -Encoding UTF8
            } catch { Write-Warning 'Bounded fixture diagnostics unavailable' }
        }
        $ErrorActionPreference = 'Stop'
        throw $failure
    } finally {
        if ($ManifestRun) {
            if ($journal -and -not $labCleanupVerified) { Remove-QAForgeJournaledSplitResources -Path $journal -Project $Project -SessionId ([guid]$identity[3]) -Digest $planDigest -Profile static }
        } else {
        try {
            if ($ids.Count -gt 0) {
                # Remove namespace users before the namespace holder.
                [array]::Reverse($ids)
                Docker rm -f @ids | Out-Null
                foreach ($id in $ids) {
                    if (((Docker ps -a --no-trunc --filter "id=$id" --format '{{.ID}}') -join '').Trim()) { throw 'Split container cleanup not verified' }
                }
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
}

# Kernel egress acceptance only: dedicated internal network, no host firewall changes.
function Wait-QAForgeFirewallFixture {
    param([string]$Id,[string]$Network,[string]$ReadyMarker,[string]$Log)
    . ./scripts/BoundedNative.ps1
    $deadline = [DateTime]::UtcNow.AddSeconds(12)
    do {
        $state = @((Docker inspect $Id | Out-String | ConvertFrom-Json))[0]
        if (-not $state.State.Running) { break }
        $logResult = Invoke-QAForgeBoundedDocker -Arguments @('logs',$Id) -TimeoutSeconds 5
        if ($logResult.exit_code -ne 0) { throw 'Cannot read disposable fixture logs' }
        $logText = $logResult.stdout + "`n" + $logResult.stderr
        $logText | Set-Content -LiteralPath $Log -Encoding UTF8
        if ($logText.Contains($ReadyMarker)) {
            $networks = @($state.NetworkSettings.Networks.PSObject.Properties)
            if ($networks.Count -ne 1 -or $networks[0].Name -cne $Network) {
                throw 'Fixture not attached exclusively to its dedicated network'
            }
            $ip = [string]$networks[0].Value.IPAddress
            if ($ip -notmatch '^\d{1,3}(\.\d{1,3}){3}$') {
                throw 'Ready fixture does not have a valid IPv4 address'
            }
            return $ip
        }
        Start-Sleep -Milliseconds 150
    } while ([DateTime]::UtcNow -lt $deadline)
    # Native stderr is useful here: preserve startup traceback even on PS 5.1.
    $ErrorActionPreference = 'Continue'
    try {
        $logResult = Invoke-QAForgeBoundedDocker -Arguments @('logs',$Id) -TimeoutSeconds 5
        $logText = $logResult.stdout + "`n" + $logResult.stderr
    } catch { $logText = 'Bounded fixture diagnostics unavailable' }
    $logText | Set-Content -LiteralPath $Log -Encoding UTF8
    Write-Host "Fixture startup failed. Container $Id. Status: $($state.State.Status); exit: $($state.State.ExitCode)"
    Write-Host $logText
    throw "Disposable firewall fixture failed readiness ($ReadyMarker)"
}
function Invoke-QAForgeTargetFirewallAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$') { throw 'Firewall acceptance requires a disposable project' }
    $net = "$Project-firewall-net"
    $created = $false
    $ids = @()
    try {
        Docker network create --internal $net | Out-Null
        $created = $true
        $internal = ((Docker network inspect --format '{{.Internal}}' $net) -join '').Trim()
        if ($internal -cne 'true') { throw 'Firewall fixture network must be internal' }
        $common = @('--init','--network',$net,'--sysctl','net.ipv4.ip_unprivileged_port_start=0','--user','10001:10001','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','32','--memory','128m','-e','PYTHONPATH=/app/backend')
        $control = 'backend/tests/target_firewall_control.py'
        $allowedId = ((Docker run -d --name "$Project-firewall-allowed" @common $WorkerImage python $control serve) -join '').Trim()
        if ($allowedId -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid fixture identity' }
        $ids += $allowedId
        $deniedId = ((Docker run -d --name "$Project-firewall-denied" @common $WorkerImage python $control serve) -join '').Trim()
        if ($deniedId -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid fixture identity' }
        $ids += $deniedId
        $clientId = ((Docker run -d --name "$Project-firewall-client" @common $WorkerImage python $control hold) -join '').Trim()
        if ($clientId -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid connector identity' }
        $ids += $clientId
        $allowed = Wait-QAForgeFirewallFixture -Id $allowedId -Network $net -ReadyMarker 'Fixture TCP and UDP listeners ready' -Log (Join-Path $Root 'firewall-allowed-startup.log')
        $denied = Wait-QAForgeFirewallFixture -Id $deniedId -Network $net -ReadyMarker 'Fixture TCP and UDP listeners ready' -Log (Join-Path $Root 'firewall-denied-startup.log')
        $client = Wait-QAForgeFirewallFixture -Id $clientId -Network $net -ReadyMarker 'Fixture connector namespace ready' -Log (Join-Path $Root 'firewall-client-startup.log')
        if (@(@($allowed,$denied,$client) | Select-Object -Unique).Count -ne 3) { throw 'Fixture IPv4 destinations must be distinct' }
        Docker exec $clientId python $control before $allowed $denied | Tee-Object -FilePath (Join-Path $Root 'firewall-baseline.log')
        # Only the temporary setup process has NET_ADMIN, solely in the
        # disposable client's network namespace. The client never has it.
        $setup = @('--rm','--network',"container:$clientId",'--user','0:0','--cap-drop','ALL','--cap-add','NET_ADMIN','--security-opt','no-new-privileges','--pids-limit','32','--memory','128m','-e','PYTHONPATH=/app/backend')
        Docker run @setup $WorkerImage python $control apply $allowed | Tee-Object -FilePath (Join-Path $Root 'firewall-install.log')
        Docker exec $clientId python $control after $allowed $denied | Tee-Object -FilePath (Join-Path $Root 'firewall-probe.log')
        Docker run @setup $WorkerImage python $control inspect | Tee-Object -FilePath (Join-Path $Root 'firewall-counters.log')
        Check $true "kernel namespace firewall admits only reviewed IPv4 TCP/443; positive baseline, denied direct sockets and packet counters verified"
    } catch {
        # Preserve evidence without masking the original exception.
        $failure = $_
        $oldPreference = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            foreach ($id in $ids) {
                & docker.exe logs $id 2>&1 | Out-String | Set-Content -LiteralPath (Join-Path $Root "firewall-$id.log") -Encoding UTF8
                & docker.exe inspect --format '{{json .State}}' $id 2>&1 | Out-String | Set-Content -LiteralPath (Join-Path $Root "firewall-$id-state.log") -Encoding UTF8
            }
        } finally {
            $ErrorActionPreference = $oldPreference
        }
        throw $failure
    } finally {
        try {
            if ($ids.Count -gt 0) { Docker rm -f @ids | Out-Null }
        } finally {
            if ($created) { Docker network rm $net | Out-Null }
        }
    }
}

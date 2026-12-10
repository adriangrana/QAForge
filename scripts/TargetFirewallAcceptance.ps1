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
# Capture the full ruleset in a separate, mount-free NET_ADMIN process.
# The expected private IP comes only from the inspected disposable endpoint.
function Get-QAForgeRoutedFirewallSnapshot {
    param([string[]]$Setup,[string]$WorkerImage,[string]$Allowed,[string]$Holder,[string]$Path)
    $expectedNamespace = ((Docker exec $Holder readlink /proc/self/ns/net) -join '').Trim()
    if ($expectedNamespace -cnotmatch '^net:\[\d+\]$') { throw 'Invalid fixture namespace identity' }
    $lines = @(Docker run @Setup $WorkerImage python backend/tests/target_firewall_control.py inspect $Allowed)
    if ($lines.Count -ne 1) { throw 'Expected one fixture kernel snapshot record' }
    $record = $lines[0] | ConvertFrom-Json
    if ($record.schema -cne 'qaforge-fixture-kernel-snapshot-v1' -or
        $record.namespace -cne $expectedNamespace -or $record.allowed -cne $Allowed -or
        $record.policy_sha256 -cnotmatch '^[a-f0-9]{64}$' -or $record.snapshot_sha256 -cnotmatch '^[a-f0-9]{64}$' -or
        $record.docker_nat_sha256 -cnotmatch '^[a-f0-9]{64}$' -or
        $null -eq $record.accepted -or $null -eq $record.denied -or
        $record.accepted -lt 0 -or $record.denied -lt 0) { throw 'Invalid fixture kernel snapshot identity' }
    $raw = [Convert]::FromBase64String([string]$record.snapshot_base64)
    if ($raw.Length -lt 1 -or $raw.Length -gt 65536) { throw 'Invalid fixture kernel snapshot size' }
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $digest = [BitConverter]::ToString($sha.ComputeHash($raw)).Replace('-','').ToLowerInvariant() }
    finally { $sha.Dispose() }
    if ($digest -cne $record.snapshot_sha256) { throw 'Fixture kernel snapshot digest mismatch' }
    [IO.File]::WriteAllBytes($Path,$raw)
    $record.PSObject.Properties.Remove('snapshot_base64')
    $record | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath "$Path.evidence.json" -Encoding UTF8
    return $record
}

function Assert-QAForgeRoutedFirewallTraffic {
    param($Before,$After,[string]$Log)
    if ($Before.namespace -cne $After.namespace -or $Before.allowed -cne $After.allowed -or
        $Before.policy_sha256 -cne $After.policy_sha256 -or
        $Before.docker_nat_sha256 -cne $After.docker_nat_sha256 -or
        $After.accepted -le $Before.accepted -or ($After.denied - $Before.denied) -lt 3) {
        throw 'Fixture kernel policy or packet counter delta mismatch'
    }
    $line = "Kernel counters: accepted=$($After.accepted), denied=$($After.denied)"
    $line | Set-Content -LiteralPath $Log -Encoding UTF8
    Write-Host $line
    Write-Host "Verified same complete policy before and after traffic: $($After.policy_sha256)"
    Write-Host "Docker DNS NAT shape unchanged: $($After.docker_nat_sha256)"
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
        $kernelBefore = Get-QAForgeRoutedFirewallSnapshot -Setup $setup -WorkerImage $WorkerImage -Allowed $allowed -Holder $clientId -Path (Join-Path $Root 'firewall-before.json')
        Check $true "complete kernel ruleset independently verified before fixture traffic"
        Docker exec $clientId python $control after $allowed $denied | Tee-Object -FilePath (Join-Path $Root 'firewall-probe.log')
        $kernelAfter = Get-QAForgeRoutedFirewallSnapshot -Setup $setup -WorkerImage $WorkerImage -Allowed $allowed -Holder $clientId -Path (Join-Path $Root 'firewall-after.json')
        Assert-QAForgeRoutedFirewallTraffic -Before $kernelBefore -After $kernelAfter -Log (Join-Path $Root 'firewall-counters.log')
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

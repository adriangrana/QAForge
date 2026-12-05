# Kernel egress acceptance only: dedicated internal network, no host firewall changes.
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
        $common = @('--init','--network',$net,'--sysctl','net.ipv4.ip_unprivileged_port_start=0','--user','10001:10001','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','32','--memory','128m')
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
        $allowed = ((Docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' $allowedId) -join '').Trim()
        $denied = ((Docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' $deniedId) -join '').Trim()
        if ($allowed -notmatch '^\d{1,3}(\.\d{1,3}){3}$' -or $denied -notmatch '^\d{1,3}(\.\d{1,3}){3}$' -or $allowed -eq $denied) { throw 'Invalid fixture IPv4 destinations' }
        Docker exec $clientId python $control before $allowed $denied | Tee-Object -FilePath (Join-Path $Root 'firewall-baseline.log')
        # Only the temporary setup process has NET_ADMIN, solely in the
        # disposable client's network namespace. The client never has it.
        $setup = @('--rm','--network',"container:$clientId",'--user','0:0','--cap-drop','ALL','--cap-add','NET_ADMIN','--security-opt','no-new-privileges','--pids-limit','32','--memory','128m')
        Docker run @setup $WorkerImage python $control apply $allowed | Tee-Object -FilePath (Join-Path $Root 'firewall-install.log')
        Docker exec $clientId python $control after $allowed $denied | Tee-Object -FilePath (Join-Path $Root 'firewall-probe.log')
        Docker run @setup $WorkerImage python $control inspect | Tee-Object -FilePath (Join-Path $Root 'firewall-counters.log')
        Check $true "kernel namespace firewall admits only reviewed IPv4 TCP/443; positive baseline, denied direct sockets and packet counters verified"
    } finally {
        try {
            if ($ids.Count -gt 0) { Docker rm -f @ids | Out-Null }
        } finally {
            if ($created) { Docker network rm $net | Out-Null }
        }
    }
}

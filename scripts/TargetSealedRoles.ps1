# Negative integration of the real private IPC protocols. No database or IP access.
# Called only by the journal-owning sealed supervisor after kernel verification.
function Invoke-QAForgeSealedRoles {
    param([string]$Project,[string]$Holder,[string]$Namespace,[string]$ImageId,
          [string]$Digest,[string[]]$Common,[hashtable]$Mounts,$Spec)

    function Assert-SealedRole($Id,$Role,$Network,$ExpectedMounts,$Running) {
        $info = @(((Docker inspect $Id) -join "`n" | ConvertFrom-Json))[0]
        Assert-QAForgeSplitLabels $info.Config.Labels $Spec
        if ($info.Id -cne $Id -or $info.Name -cne "/$Project-split-$Role" -or $info.Image -cne $ImageId -or
            $info.State.Running -ne $Running -or $info.HostConfig.NetworkMode -cne $Network -or
            $info.HostConfig.Privileged -ne $false -or $info.HostConfig.ReadonlyRootfs -ne $true -or
            $info.Config.User -cne '10001:10001' -or
            @($info.HostConfig.CapDrop | Where-Object { $_ -ceq 'ALL' }).Count -ne 1 -or
            @($info.HostConfig.CapAdd | Where-Object { $_ }).Count -or
            @($info.HostConfig.SecurityOpt | Where-Object { $_ -in @('no-new-privileges','no-new-privileges:true') }).Count -ne 1 -or
            @($info.HostConfig.PortBindings.PSObject.Properties | Where-Object { $_ }).Count) {
            throw 'Unexpected sealed role configuration'
        }
        $actualMounts = @($info.Mounts | Where-Object { $_ })
        if ($actualMounts.Count -ne $ExpectedMounts.Count) { throw 'Unexpected sealed role mount count' }
        foreach ($destination in $ExpectedMounts.Keys) {
            $matching = @($actualMounts | Where-Object Destination -ceq $destination)
            if ($matching.Count -ne 1 -or $matching[0].Type -cne 'volume' -or
                $matching[0].Name -cne "$Project-split-$($destination.Substring(1))" -or
                $matching[0].RW -ne $ExpectedMounts[$destination]) {
                throw 'Unexpected sealed role mount identity or access'
            }
        }
        return $info
    }

    function New-SealedRole($Role,$Network,$ExpectedMounts,$RoleArgs) {
        $arguments = @('create','--name',"$Project-split-$Role") + $Common + @('--network',$Network,'--user','10001:10001')
        foreach ($destination in $ExpectedMounts.Keys) {
            $mount = $Mounts[$destination.Substring(1)]
            if (-not $ExpectedMounts[$destination]) { $mount += ',readonly' }
            $arguments += @('--mount',$mount)
        }
        $arguments += @($ImageId,'python','-m','qaforge.target_sealed_roles') + $RoleArgs
        $id = ((Docker @arguments) -join '').Trim()
        if ($id -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid sealed role identity' }
        $null = Assert-SealedRole $id $Role $Network $ExpectedMounts $false
        return $id
    }

    function Wait-SealedReady($Id,$Role) {
        $clock = [Diagnostics.Stopwatch]::StartNew()
        do {
            $result = Invoke-QAForgeBoundedDocker -Arguments @('logs',$Id) -TimeoutSeconds 5
            if ($result.exit_code -ne 0 -or $result.stderr) { throw 'Sealed role readiness failed' }
            if ($result.stdout.Trim() -cmatch "^Sealed $Role ready (net:\[\d+\])$") { return $Matches[1] }
            if ($result.stdout) { throw 'Unexpected sealed role readiness output' }
            Start-Sleep -Milliseconds 100
        } while ($clock.Elapsed.TotalSeconds -lt 10)
        throw 'Sealed role readiness not established'
    }

    $connectorMounts = @{'/plan'=$false; '/connector'=$true}
    $brokerMounts = @{'/plan'=$false; '/connector'=$false; '/ipc'=$true}
    $browserMounts = @{'/plan'=$false; '/ipc'=$false}
    $connectorNetwork = "container:$Holder"
    $connector = New-SealedRole connector $connectorNetwork $connectorMounts @('connector',$Digest,$Namespace)
    Docker start $connector | Out-Null
    if ((Wait-SealedReady $connector connector) -cne $Namespace) { throw 'Connector namespace mismatch' }
    $null = Assert-SealedRole $connector connector $connectorNetwork $connectorMounts $true

    $broker = New-SealedRole broker none $brokerMounts @('broker',$Digest)
    Docker start $broker | Out-Null
    $brokerNamespace = Wait-SealedReady $broker broker
    if ($brokerNamespace -ceq $Namespace) { throw 'Broker shares connector namespace' }
    $null = Assert-SealedRole $broker broker none $brokerMounts $true

    $browser = New-SealedRole browser none $browserMounts @('browser',$Digest)
    $result = Invoke-QAForgeBoundedDocker -Arguments @('start','-a',$browser) -TimeoutSeconds 20
    if ($result.exit_code -ne 0 -or $result.stderr) { throw 'Sealed browser IPC probe failed' }
    $probe = Read-SealedJson $result
    $browserInfo = Assert-SealedRole $browser browser none $browserMounts $false
    if ($browserInfo.State.ExitCode -ne 0 -or $probe.schema -cne 'qaforge-sealed-browser-probe-v1' -or
        $probe.manifest_sha256 -cne $Digest -or $probe.namespace -cnotmatch '^net:\[\d+\]$' -or
        $probe.namespace -ceq $Namespace -or $probe.namespace -ceq $brokerNamespace -or
        $probe.reservation_denied -ne $true -or $probe.external_execution -ne $false) {
        throw 'Sealed browser probe evidence mismatch'
    }
    # Exact fixed messages prove both protocol denials occurred, not merely
    # a failed connect or readiness timeout. No target body is retained.
    $connectorLogs = @(Docker logs $connector)
    $brokerLogs = @(Docker logs $broker)
    if ($connectorLogs.Count -ne 2 -or $connectorLogs[0] -cne "Sealed connector ready $Namespace" -or
        $connectorLogs[1] -cne 'Sealed connector transport denied' -or
        $brokerLogs.Count -ne 2 -or $brokerLogs[0] -cne "Sealed broker ready $brokerNamespace" -or
        $brokerLogs[1] -cne 'Sealed broker reservation denied') {
        throw 'Sealed role denial evidence mismatch'
    }
    $null = Assert-SealedRole $connector connector $connectorNetwork $connectorMounts $true
    $null = Assert-SealedRole $broker broker none $brokerMounts $true
    [pscustomobject]@{
        schema='qaforge-sealed-role-evidence-v1'; manifest_sha256=$Digest
        connector_namespace=$Namespace; broker_namespace=$brokerNamespace; browser_namespace=$probe.namespace
        connector_transport_denied=$true; browser_reservation_denied=$true; external_execution=$false
        connector_id=$connector; broker_id=$broker; browser_id=$browser
    }
}

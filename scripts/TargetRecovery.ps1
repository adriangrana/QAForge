
# Controlled split topology only. No production launch or automatic restart.
# A trusted host owns Docker and retains the canonical manifest/digest privately.
# Refuse ambiguous identities; never use prefix/wildcard deletion.
# Exact known helper names are part of the same ownership contract. Helpers
# precede namespace holders and mounted resources in cleanup order.
function Get-QAForgeSplitRoles {
    param([ValidateSet('static','json')][string]$Profile)
    $helpers = @('init-connector','init-cert','init-trust','init-plan','certificate','stage','firewall')
    if ($Profile -ceq 'static') { $helpers += 'init-ipc'; $helpers += 'browser' }
    return @($helpers + @('broker','connector','holder','canary','upstream'))
}

function Get-QAForgeOwnedSplitContainers {
    param([string]$Project,[guid]$SessionId,[string]$Digest,[ValidateSet('static','json')][string]$Profile='static')
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$' -or
        $SessionId -eq [guid]::Empty -or $Digest -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid controlled recovery identity' }
    $prefix = if ($Profile -ceq "json") { "json" } else { "split" }
    $sessionKey = "qaforge.$Profile.session"
    $manifestKey = "qaforge.$Profile.manifest"
    $projectKey = "qaforge.$Profile.project"
    $sessionLabel = "$sessionKey=$($SessionId.ToString())"
    $owned = @((Docker ps -a --no-trunc --filter "label=$sessionLabel" --format '{{.ID}}') | Where-Object { $_ })
    $roles = @(Get-QAForgeSplitRoles -Profile $Profile)
    $byRole = @{}
    # Independent exact-name query detects missing/mismatched ownership labels.
    $expectedNames = @($roles | ForEach-Object { "$Project-$prefix-$_" })
    $named = @((Docker ps -a --no-trunc --format '{{.ID}} {{.Names}}') | Where-Object {
        $parts = $_ -split ' ',2
        $parts.Count -eq 2 -and $expectedNames -ccontains $parts[1]
    })
    foreach ($entry in $named) {
        $id = ($entry -split ' ',2)[0]
        if ($owned -cnotcontains $id) { throw 'Controlled role name has conflicting ownership' }
    }
    # Complete validation before any deletion. Inspect exact IDs, not user names.
    foreach ($id in $owned) {
        if ($id -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid discovered container identity' }
        $items = (Docker inspect $id) -join "`n" | ConvertFrom-Json
        $item = @($items)[0]
        $labels = $item.Config.Labels
        if ($item.Id -cne $id -or $labels.$sessionKey -cne $SessionId.ToString() -or
            $labels.$manifestKey -cne $Digest -or $labels.$projectKey -cne $Project) {
            throw 'Conflicting controlled recovery labels'
        }
        $role = @($roles | Where-Object { $item.Name -ceq "/$Project-$prefix-$_" })
        if ($role.Count -ne 1 -or $byRole.ContainsKey($role[0])) { throw 'Unknown or duplicate controlled role' }
        $byRole[$role[0]] = $id
    }
    return [pscustomobject]@{roles=$roles;by_role=$byRole;ids=$owned;expected_names=$expectedNames;session_label=$sessionLabel}
}

function Remove-QAForgeOwnedSplitContainers {
    param([string]$Project,[guid]$SessionId,[string]$Digest,[ValidateSet('static','json')][string]$Profile='static')
    $inventory = Get-QAForgeOwnedSplitContainers -Project $Project -SessionId $SessionId -Digest $Digest -Profile $Profile
    $roles = $inventory.roles
    $byRole = $inventory.by_role
    $owned = $inventory.ids
    $expectedNames = $inventory.expected_names
    $sessionLabel = $inventory.session_label
    foreach ($role in $roles) {
        if ($byRole.ContainsKey($role)) { Docker rm -f $byRole[$role] | Out-Null }
    }
    foreach ($id in $owned) {
        if (((Docker ps -a --no-trunc --filter "id=$id" --format '{{.ID}}') -join '').Trim()) { throw 'Recovered container remains present' }
    }
    if (((Docker ps -a --no-trunc --filter "label=$sessionLabel" --format '{{.ID}}') -join '').Trim()) { throw 'Recovered session still owns containers' }
    if (@((Docker ps -a --format '{{.Names}}') | Where-Object { $expectedNames -ccontains $_ }).Count) { throw 'Controlled role name still present' }
}

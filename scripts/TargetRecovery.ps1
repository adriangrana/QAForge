
# Controlled split topology only. No production launch or automatic restart.
# A trusted host owns Docker and retains the canonical manifest/digest privately.
# Refuse ambiguous identities; never use prefix/wildcard deletion.
function Remove-QAForgeOwnedSplitContainers {
    param([string]$Project,[guid]$SessionId,[string]$Digest,[ValidateSet('static','json')][string]$Profile='static')
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$' -or
        $SessionId -eq [guid]::Empty -or $Digest -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid controlled recovery identity' }
    $prefix = if ($Profile -ceq "json") { "json" } else { "split" }
    $sessionKey = "qaforge.$Profile.session"
    $manifestKey = "qaforge.$Profile.manifest"
    $projectKey = "qaforge.$Profile.project"
    $sessionLabel = "$sessionKey=$($SessionId.ToString())"
    $owned = @((Docker ps -a --no-trunc --filter "label=$sessionLabel" --format '{{.ID}}') | Where-Object { $_ })
    $roles = if ($Profile -ceq 'json') { @('broker','connector','holder','canary','upstream') } else { @('browser','broker','connector','holder','canary','upstream') }
    $byRole = @{}
    # Independent exact-name query detects missing/mismatched ownership labels.
    foreach ($role in $roles) {
        $name = "^/$Project-$prefix-$role$"
        $named = @((Docker ps -a --no-trunc --filter "name=$name" --format '{{.ID}}') | Where-Object { $_ })
        if ($named.Count -gt 1 -or ($named.Count -eq 1 -and $owned -cnotcontains $named[0])) { throw 'Controlled role name has conflicting ownership' }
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
    foreach ($role in $roles) {
        if ($byRole.ContainsKey($role)) { Docker rm -f $byRole[$role] | Out-Null }
    }
    foreach ($id in $owned) {
        if (((Docker ps -a --no-trunc --filter "id=$id" --format '{{.ID}}') -join '').Trim()) { throw 'Recovered container remains present' }
    }
    if (((Docker ps -a --no-trunc --filter "label=$sessionLabel" --format '{{.ID}}') -join '').Trim()) { throw 'Recovered session still owns containers' }
    foreach ($role in $roles) {
        $name = "^/$Project-$prefix-$role$"
        if (((Docker ps -a --no-trunc --filter "name=$name" --format '{{.ID}}') -join '').Trim()) { throw 'Controlled role name still present' }
    }
}

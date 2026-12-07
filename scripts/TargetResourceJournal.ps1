# Trusted local host, disposable manifest-bound split topologies only.
# No automatic launch/restart, no external traffic, no Docker prune or force-volume removal.
function Get-QAForgeSplitResourceSpec {
    param([string]$Project,[guid]$SessionId,[string]$Digest,[ValidateSet('static','json')][string]$Profile)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$' -or
        $SessionId -eq [guid]::Empty -or $Digest -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid controlled resource identity' }
    $prefix = if ($Profile -ceq 'json') { 'json' } else { 'split' }
    $suffixes = @('connector','cert','trust','plan')
    if ($Profile -ceq 'static') { $suffixes += 'ipc' }
    $roles = @(Get-QAForgeSplitRoles -Profile $Profile)
    [pscustomobject]@{
        project=$Project; session=$SessionId.ToString(); digest=$Digest; profile=$Profile
        network="$Project-$prefix-net"
        volumes=@($suffixes | ForEach-Object { "$Project-$prefix-$_" })
        containers=@($roles | ForEach-Object { "$Project-$prefix-$_" })
        labels=@('--label',"qaforge.$Profile.session=$SessionId",'--label',"qaforge.$Profile.manifest=$Digest",'--label',"qaforge.$Profile.project=$Project")
        manifest=$(if ($Profile -ceq 'json') { 'controlled-json-launch.json' } else { 'controlled-launch-plan.json' })
    }
}

function Assert-QAForgeSplitManifest {
    param($Spec,[string]$Root)
    $path = Join-Path $Root $Spec.manifest
    $item = Get-Item -LiteralPath $path -ErrorAction Stop
    if ($item.PSIsContainer -or $item.Length -lt 1 -or $item.Length -gt 262144) { throw 'Invalid retained manifest file' }
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $Spec.digest) { throw 'Retained manifest digest mismatch' }
    $manifest = Get-Content -Raw -LiteralPath $path -Encoding UTF8 | ConvertFrom-Json
    if ($manifest.session_id -cne $Spec.session) { throw 'Retained manifest session mismatch' }
}

function Assert-QAForgeSplitLabels {
    param($Labels,$Spec)
    $p = $Spec.profile
    if ($null -eq $Labels -or $Labels."qaforge.$p.session" -cne $Spec.session -or
        $Labels."qaforge.$p.manifest" -cne $Spec.digest -or $Labels."qaforge.$p.project" -cne $Spec.project) {
        throw 'Conflicting controlled storage ownership'
    }
}

# Enumerate independently by exact names and session labels; reject extras.
# Network IDs are immutable; Docker volumes have names only.
function Get-QAForgeOwnedSplitStorage {
    param($Spec)
    $sessionLabel = "qaforge.$($Spec.profile).session=$($Spec.session)"
    $networkIds = @((Docker network ls --no-trunc --filter "label=$sessionLabel" --format '{{.ID}}') | Where-Object { $_ })
    $networkNames = @((Docker network ls --format '{{.Name}}') | Where-Object { $_ -ceq $Spec.network })
    if ($networkNames.Count -gt 1 -or $networkIds.Count -ne $networkNames.Count) { throw 'Conflicting controlled network identity' }
    $networkId = $null
    if ($networkIds.Count -eq 1) {
        $networkId = $networkIds[0]
        if ($networkId -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid controlled network ID' }
        $net = @(((Docker network inspect $networkId) -join "`n" | ConvertFrom-Json))[0]
        if ($net.Id -cne $networkId -or $net.Name -cne $Spec.network -or $net.Internal -ne $true) { throw 'Conflicting controlled network identity' }
        Assert-QAForgeSplitLabels $net.Labels $Spec
    }
    $labelled = @((Docker volume ls --filter "label=$sessionLabel" --format '{{.Name}}') | Where-Object { $_ })
    $named = @((Docker volume ls --format '{{.Name}}') | Where-Object { $Spec.volumes -ccontains $_ })
    if ($labelled.Count -ne $named.Count -or @($labelled | Where-Object { $named -cnotcontains $_ }).Count) { throw 'Conflicting controlled volume identity' }
    foreach ($name in $named) {
        $volume = @(((Docker volume inspect $name) -join "`n" | ConvertFrom-Json))[0]
        if ($volume.Name -cne $name -or $volume.Driver -cne 'local') { throw 'Conflicting controlled volume identity' }
        Assert-QAForgeSplitLabels $volume.Labels $Spec
    }
    [pscustomobject]@{network_id=$networkId;volumes=$named}
}

function New-QAForgeSplitResourceJournal {
    param([string]$Root,[string]$Project,[guid]$SessionId,[string]$Digest,[ValidateSet('static','json')][string]$Profile)
    $spec = Get-QAForgeSplitResourceSpec -Project $Project -SessionId $SessionId -Digest $Digest -Profile $Profile
    Assert-QAForgeSplitManifest $spec $Root
    $storage = Get-QAForgeOwnedSplitStorage $spec
    $label = "qaforge.$Profile.session=$($spec.session)"
    $existing = @((Docker ps -a --filter "label=$label" --format '{{.Names}}') | Where-Object { $_ })
    $named = @((Docker ps -a --format '{{.Names}}') | Where-Object { $spec.containers -ccontains $_ })
    if ($storage.network_id -or $storage.volumes.Count -or $existing.Count -or $named.Count) { throw 'Controlled topology is not fresh' }
    $path = Join-Path $Root 'controlled-resources.json'
    $record = [ordered]@{schema='qaforge-controlled-resources-v1';project=$Project;session_id=$spec.session;manifest_sha256=$Digest;profile=$Profile}
    $bytes = [Text.Encoding]::ASCII.GetBytes(($record | ConvertTo-Json -Compress))
    # CreateNew and Flush(true): no overwrite, intent on disk before Docker provisioning.
    # An incomplete write is rejected on read; no provisioning follows a failed write.
    $stream = [IO.File]::Open($path,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
    try { $stream.Write($bytes,0,$bytes.Length); $stream.Flush($true) }
    finally { $stream.Dispose() }
    return $path
}

function Read-QAForgeSplitResourceJournal {
    param([string]$Path,[string]$Project,[guid]$SessionId,[string]$Digest,[ValidateSet('static','json')][string]$Profile)
    $spec = Get-QAForgeSplitResourceSpec -Project $Project -SessionId $SessionId -Digest $Digest -Profile $Profile
    $item = Get-Item -LiteralPath $Path -ErrorAction Stop
    if ($item.PSIsContainer -or $item.Name -cne 'controlled-resources.json' -or $item.Length -lt 1 -or $item.Length -gt 2048) { throw 'Invalid controlled resource journal' }
    $record = Get-Content -Raw -LiteralPath $item.FullName -Encoding ASCII | ConvertFrom-Json
    $fields = @($record.PSObject.Properties.Name)
    if ($fields.Count -ne 5 -or @($fields | Where-Object { @('schema','project','session_id','manifest_sha256','profile') -cnotcontains $_ }).Count -or
        $record.schema -cne 'qaforge-controlled-resources-v1' -or $record.project -cne $Project -or
        $record.session_id -cne $spec.session -or $record.manifest_sha256 -cne $Digest -or $record.profile -cne $Profile) {
        throw 'Controlled resource journal identity mismatch'
    }
    Assert-QAForgeSplitManifest $spec $item.DirectoryName
    return $spec
}

# Caller must own the disposable topology and ensure no competing provisioner.
# Reopen durable intent; validate all storage before removing any role.
# A Docker refusal (e.g. unknown attached container) blocks cleanup acknowledgement.
function Remove-QAForgeJournaledSplitResources {
    param([string]$Path,[string]$Project,[guid]$SessionId,[string]$Digest,[ValidateSet('static','json')][string]$Profile)
    $spec = Read-QAForgeSplitResourceJournal -Path $Path -Project $Project -SessionId $SessionId -Digest $Digest -Profile $Profile
    $null = Get-QAForgeOwnedSplitStorage $spec
    Remove-QAForgeOwnedSplitContainers -Project $Project -SessionId $SessionId -Digest $Digest -Profile $Profile
    $storage = Get-QAForgeOwnedSplitStorage $spec
    foreach ($name in $storage.volumes) { Docker volume rm $name | Out-Null }
    if ($storage.network_id) { Docker network rm $storage.network_id | Out-Null }
    $remaining = Get-QAForgeOwnedSplitStorage $spec
    if ($remaining.network_id -or $remaining.volumes.Count) { throw 'Controlled storage cleanup not verified' }
}

# Called only while owning the project supervisor mutex; may be retried after
# database expiry. Never infer a terminal DB result from Docker absence alone.
function Invoke-QAForgeJournaledSessionRecovery {
    param([string]$Path,[string]$Project,[guid]$SessionId,[string]$Digest,[ValidateSet('static','json')][string]$Profile)
    $spec = Read-QAForgeSplitResourceJournal -Path $Path -Project $Project -SessionId $SessionId -Digest $Digest -Profile $Profile
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $api = @((Docker @compose ps --status running -q api) | Where-Object { $_ })
    if ($api.Count -ne 1 -or $api[0] -cnotmatch '^[a-f0-9]{64}$') { throw 'Exact running disposable API required for ledger recovery' }
    $item = @(((Docker inspect $api[0]) -join "`n" | ConvertFrom-Json))[0]
    if ($item.Id -cne $api[0] -or $item.Config.Labels.'com.docker.compose.project' -cne $Project -or
        $item.Config.Labels.'com.docker.compose.service' -cne 'api' -or -not $item.State.Running) {
        throw 'Conflicting disposable API recovery identity'
    }
    Remove-QAForgeJournaledSplitResources -Path $Path -Project $Project -SessionId $SessionId -Digest $Digest -Profile $Profile
    $manifestPath = Join-Path (Split-Path -Parent (Get-Item -LiteralPath $Path).FullName) $spec.manifest
    Assert-QAForgeSplitManifest $spec (Split-Path -Parent $manifestPath)
    . ./scripts/BoundedNative.ps1
    $result = Invoke-QAForgeBoundedDocker -Arguments @('exec','-i',$api[0],'python','-m','qaforge.controlled_recovery',$Profile,$Digest,'cleanup-verified') -InputText (Get-Content -Raw -Encoding UTF8 -LiteralPath $manifestPath)
    if ($result.exit_code -ne 0) { throw 'Expired controlled ledger recovery denied; resource absence alone is not session recovery' }
    Write-QAForgeDockerOutput $result
}

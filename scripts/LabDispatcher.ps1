# Fixed-profile local lab dispatcher. Must run under the existing workspace
# dispatcher mutex. No browser-supplied Docker args, public target, or host port.
. "$PSScriptRoot/BoundedNative.ps1"
. "$PSScriptRoot/TargetHostSupervisor.ps1"
. "$PSScriptRoot/TargetRecovery.ps1"
. "$PSScriptRoot/TargetResourceJournal.ps1"
. "$PSScriptRoot/TargetTopologyAcceptance.ps1"

function Invoke-QAForgeLabDispatch {
    param([string]$Project,[string]$ArtifactRoot,[string]$WorkerImage,[switch]$Recover)
    if ($Project -cnotmatch '^qaforge-m1-(local|(test|focus)-[a-f0-9]{8})$') { throw 'Unsupported lab workspace' }
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $base = "http://127.0.0.1:$($env:QAFORGE_API_PORT)/api/v1"
    $headers = @{Authorization="Bearer $($env:QAFORGE_API_TOKEN)"}
    $marker = Join-Path $ArtifactRoot 'lab-dispatch-active.json'
    function Docker { Invoke-QAForgeTopologyDocker -Arguments ([string[]]$args) }
    function Check([bool]$condition,[string]$message) {
        if (-not $condition) { throw $message }
        Write-Host "PASS: $message"
    }
    function Lab-Command([string[]]$Command) {
        $lines = @(Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_lab_runs') + $Command)))
        if ($lines.Count -ne 1) { throw 'Invalid lab command output' }
        $lines[0] | ConvertFrom-Json
    }
    if (Test-Path -LiteralPath $marker) {
        if (-not $Recover) {
            Write-Warning 'Lab dispatch blocked by retained active marker. Stop dispatcher and restart with -RecoverInterruptedLab after Docker is stable.'
            return $true
        }
        $file = Get-Item -LiteralPath $marker -ErrorAction Stop
        if ($file.PSIsContainer -or $file.Length -lt 1 -or $file.Length -gt 2048 -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Invalid active lab marker'
        }
        $m = Get-Content -Raw -Encoding ASCII -LiteralPath $marker | ConvertFrom-Json
        $fields = @('schema','workspace_project','request_id','project_id','environment_id','resource_project','policy_sha256','profile')
        if (@($m.PSObject.Properties.Name).Count -ne $fields.Count -or
            @($m.PSObject.Properties.Name | Where-Object { $fields -cnotcontains $_ }).Count -or
            $m.schema -cne 'qaforge-lab-dispatch-v1' -or $m.workspace_project -cne $Project -or
            $m.profile -cnotin @('clean','defective') -or $m.policy_sha256 -cnotmatch '^[a-f0-9]{64}$') {
            throw 'Active lab marker identity mismatch'
        }
        foreach ($name in @('request_id','project_id','environment_id')) {
            if (([guid]$m.$name).ToString() -cne $m.$name -or ([guid]$m.$name) -eq [guid]::Empty) { throw 'Invalid lab marker UUID' }
        }
        $expectedProject = 'qaforge-m1-focus-' + ([guid]$m.request_id).ToString('N').Substring(0,8)
        if ($m.resource_project -cne $expectedProject -or $expectedProject -ceq $Project) { throw 'Invalid lab resource marker' }
        $identity = @($m.project_id,$m.environment_id,$m.request_id)
        $current = Lab-Command (@('get') + $identity)
        if ($current.id -cne $m.request_id -or $current.project_id -cne $m.project_id -or
            $current.environment_id -cne $m.environment_id -or $current.policy_sha256 -cne $m.policy_sha256 -or
            $current.profile -cne $m.profile -or $current.external_execution -ne $false -or
            $current.origin -cne "https://northstar-$($m.profile).qaforge.example" -or
            ($null -ne $current.session_id -and $current.session_id -cne $m.request_id)) { throw 'Lab recovery request binding mismatch' }
        # Revoke first; already published reports remain immutable. The
        # operator explicitly confirmed the old dispatcher stopped.
        $null = Lab-Command (@('revoke') + $identity)
        $root = Join-Path $ArtifactRoot "lab-$($m.request_id)"
        $journal = Join-Path $root 'controlled-resources.json'
        $plan = Join-Path $root 'controlled-launch-plan.json'
        $digest = '0' * 64
        if (Test-Path -LiteralPath $plan) {
            $planFile = Get-Item -LiteralPath $plan
            if ($planFile.PSIsContainer -or $planFile.Length -lt 1 -or $planFile.Length -gt 65536 -or ($planFile.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                throw 'Invalid retained lab plan'
            }
            $digest = (Get-FileHash -LiteralPath $plan -Algorithm SHA256).Hash.ToLowerInvariant()
            $rawPlan = Get-Content -Raw -Encoding ASCII -LiteralPath $plan
            $planData = $rawPlan | ConvertFrom-Json
            if ($planData.session_id -cne $m.request_id -or $planData.target_id -cne $m.request_id -or
                $planData.project_id -cne $m.project_id -or $planData.environment_id -cne $m.environment_id -or
                $planData.policy_sha256 -cne $m.policy_sha256 -or $planData.origin -cne $current.origin) {
                throw 'Retained lab plan does not match active marker'
            }
        }
        Invoke-QAForgeControlledSupervisor -Project $expectedProject -Recovery -Operation {
            if (Test-Path -LiteralPath $journal) {
                Remove-QAForgeJournaledSplitResources -Path $journal -Project $expectedProject -SessionId ([guid]$m.request_id) -Digest $digest -Profile static
            }
            # Missing journal is never permission to delete. Confirm exact
            # named and labelled resources absent, or leave dispatch blocked.
            $spec = Get-QAForgeSplitResourceSpec -Project $expectedProject -SessionId ([guid]$m.request_id) -Digest $digest -Profile static
            $storage = Get-QAForgeOwnedSplitStorage $spec
            $roles = Get-QAForgeOwnedSplitContainers -Project $expectedProject -SessionId ([guid]$m.request_id) -Digest $digest -Profile static
            if ($storage.network_id -or $storage.volumes.Count -or $roles.ids.Count) { throw 'Lab resource absence not established' }
        }
        $clock = [Diagnostics.Stopwatch]::StartNew()
        do {
            $current = Lab-Command (@('get') + $identity)
            if ($current.status -cnotin @('running','revoking')) { break }
            if ($clock.Elapsed.TotalSeconds -ge 45) { throw 'Lab expiry not established; marker retained' }
            Start-Sleep -Milliseconds 500
        } while ($true)
        if ($current.status -ceq 'interrupted') {
            if (-not (Test-Path -LiteralPath $plan) -or -not (Test-Path -LiteralPath $journal)) { throw 'Interrupted lab lacks complete retained evidence' }
            $result = Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.controlled_recovery','static',$digest,'cleanup-verified')) -InputText $rawPlan
            Write-QAForgeDockerOutput $result | Out-Host
            $current = Lab-Command (@('get') + $identity)
        }
        if ($current.status -cnotin @('completed','revoked','failed')) { throw 'Lab terminal recovery unverified' }
        Remove-Item -LiteralPath $marker -ErrorAction Stop
        Write-Host 'Interrupted lab reconciled; no retry or budget refund.'
        return $true
    }
    $request = Lab-Command @('pending')
    if ($null -eq $request) { return $false }
    if ($request.blocked -eq $true) {
        Write-Warning 'Unreconciled lab ledger; no further dispatch.'
        return $true
    }
    if (-not $WorkerImage) {
        Write-Warning 'Lab request queued; start a lab-enabled local dispatcher.'
        return $true
    }
    if ($request.status -cne 'queued' -or $request.profile -cnotin @('clean','defective') -or
        $request.origin -cne "https://northstar-$($request.profile).qaforge.example" -or $request.external_execution -ne $false -or
        $request.policy_sha256 -cnotmatch '^[a-f0-9]{64}$' -or $request.max_requests -ne 4 -or $request.seconds -ne 35 -or
        $null -ne $request.session_id) { throw 'Invalid fixed lab queue request' }
    foreach ($name in @('id','project_id','environment_id')) {
        if (([guid]$request.$name).ToString() -cne $request.$name -or ([guid]$request.$name) -eq [guid]::Empty) { throw 'Invalid lab request UUID' }
    }
    $resourceProject = 'qaforge-m1-focus-' + ([guid]$request.id).ToString('N').Substring(0,8)
    if ($resourceProject -ceq $Project) { throw 'Lab resource project collision' }
    $image = ((Docker image inspect --format '{{.Id}}' $WorkerImage) -join '').Trim()
    if ($image -cnotmatch '^sha256:[a-f0-9]{64}$') { throw 'Expected immutable lab worker image ID' }
    $root = Join-Path $ArtifactRoot "lab-$($request.id)"
    if (Test-Path -LiteralPath $root) { throw 'Lab artifact root already exists; no relaunch' }
    $record = [ordered]@{schema='qaforge-lab-dispatch-v1';workspace_project=$Project;request_id=$request.id;
        project_id=$request.project_id;environment_id=$request.environment_id;resource_project=$resourceProject;
        policy_sha256=$request.policy_sha256;profile=$request.profile}
    $bytes = [Text.Encoding]::ASCII.GetBytes(($record | ConvertTo-Json -Compress))
    $stream = [IO.File]::Open($marker,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
    try { $stream.Write($bytes,0,$bytes.Length); $stream.Flush($true) }
    finally { $stream.Dispose() }
    try {
        New-Item -ItemType Directory -Path $root -ErrorAction Stop | Out-Null
        Invoke-QAForgeTargetTopologyAcceptance -Project $resourceProject -WorkspaceProject $Project -Root $root -WorkerImage $image -Base $base -Headers $headers -ProjectId ([guid]$request.project_id) -PersistReport -ManifestRun -LabProfile $request.profile -LabRequest $request | Out-Host
        $final = Lab-Command @('get',$request.project_id,$request.environment_id,$request.id)
        $completed = $final.status -ceq 'completed' -and $final.session_id -ceq $request.id -and $final.report_sha256 -cmatch '^[a-f0-9]{64}$'
        $revoked = $final.status -ceq 'revoked' -and $final.session_id -ceq $request.id -and $null -eq $final.report_sha256 -and $final.close_reason -cin @('cancelled','completed')
        if (-not ($completed -or $revoked)) { throw 'Lab completion or acknowledged revocation not established' }
        Remove-Item -LiteralPath $marker -ErrorAction Stop
    } catch {
        # An unknown daemon outcome is not evidence of absence. Revoke
        # admission and retain the marker; require explicit recovery.
        try { $null = Lab-Command @('revoke',$request.project_id,$request.environment_id,$request.id) }
        catch { Write-Warning 'Lab revocation could not be confirmed' }
        Write-Warning ("Lab execution stopped; retained recovery marker. " + $_.Exception.Message)
    }
    return $true
}

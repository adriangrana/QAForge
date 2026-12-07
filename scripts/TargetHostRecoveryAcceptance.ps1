# Native process-loss control. No DB, public traffic, or production project.
function Invoke-QAForgeHostRecoveryAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage)
    . ./scripts/TargetHostSupervisor.ps1
    . ./scripts/TargetRecovery.ps1
    . ./scripts/TargetResourceJournal.ps1
    $sessionId = [guid]::NewGuid()
    $plan = Join-Path $Root 'controlled-json-launch.json'
    [IO.File]::WriteAllText($plan,('{"session_id":"' + $sessionId.ToString() + '"}'),[Text.Encoding]::ASCII)
    $digest = (Get-FileHash -LiteralPath $plan -Algorithm SHA256).Hash.ToLowerInvariant()
    $spec = Get-QAForgeSplitResourceSpec -Project $Project -SessionId $sessionId -Digest $digest -Profile json
    $journal = Join-Path $Root 'controlled-resources.json'
    $ready = Join-Path $Root 'host-recovery-ready'
    $guardVolume = "$Project-unrelated"
    $child = $null
    $guardCreated = $false
    # Use an encoded command only to preserve exact Windows path quoting. No secrets.
    function Literal([string]$value) { return "'" + $value.Replace("'","''") + "'" }
    $command = @(
        '$ErrorActionPreference = "Stop"'
        ('Set-Location -LiteralPath ' + (Literal (Get-Location).Path))
        '. ./scripts/TargetHostSupervisor.ps1'
        '. ./scripts/TargetRecovery.ps1'
        '. ./scripts/TargetResourceJournal.ps1'
        'function Docker { & docker.exe @args; if ($LASTEXITCODE -ne 0) { throw "child Docker failed" } }'
        ('$Project = ' + (Literal $Project))
        ('$Root = ' + (Literal $Root))
        ('$WorkerImage = ' + (Literal $WorkerImage))
        ('$SessionId = [guid]' + (Literal $sessionId.ToString()))
        ('$Digest = ' + (Literal $digest))
        ('$ready = ' + (Literal $ready))
        'Invoke-QAForgeControlledSupervisor -Project $Project -Operation {'
        '    $spec = Get-QAForgeSplitResourceSpec -Project $Project -SessionId $SessionId -Digest $Digest -Profile json'
        '    $null = New-QAForgeSplitResourceJournal -Root $Root -Project $Project -SessionId $SessionId -Digest $Digest -Profile json'
        '    $labels = $spec.labels'
        '    Docker network create --internal @labels $spec.network | Out-Null'
        '    $volume = $spec.volumes[0]'
        '    Docker volume create @labels $volume | Out-Null'
        '    Docker run -d --rm --name "$Project-json-init-connector" @labels --network none --cap-drop ALL --security-opt no-new-privileges --mount "type=volume,source=$volume,target=/connector" $WorkerImage python -c "import time; time.sleep(120)" | Out-Null'
        '    [IO.File]::WriteAllText($ready,"ready")'
        '    Start-Sleep -Seconds 120'
        '}'
    ) -join "`n"
    try {
        if (@((Docker volume ls --format '{{.Name}}') | Where-Object { $_ -ceq $guardVolume }).Count) { throw 'Unrelated control volume already exists' }
        Docker volume create $guardVolume | Out-Null
        $guardCreated = $true
        $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($command))
        $child = Start-Process -FilePath powershell.exe -ArgumentList @('-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-EncodedCommand',$encoded) -PassThru -RedirectStandardOutput (Join-Path $Root 'host-child.out.log') -RedirectStandardError (Join-Path $Root 'host-child.err.log')
        $clock = [Diagnostics.Stopwatch]::StartNew()
        while (-not (Test-Path -LiteralPath $ready)) {
            if ($child.HasExited -or $clock.Elapsed.TotalSeconds -ge 60) { throw 'Controlled child failed to provision; inspect child logs' }
            Start-Sleep -Milliseconds 100
        }
        $busy = $false
        try { Invoke-QAForgeControlledSupervisor -Project $Project -Recovery -Operation { throw 'Unexpected concurrent supervisor entry' } }
        catch { if ($_.Exception.Message -cne 'Controlled supervisor is already active') { throw }; $busy = $true }
        Check $busy "live independent host supervisor excludes competing recovery"
        Stop-Process -Id $child.Id -Force
        if (-not $child.WaitForExit(10000)) { throw 'Controlled child did not exit' }
        $state = Get-QAForgeOwnedSplitStorage $spec
        $owned = @((Docker ps -a --filter "label=qaforge.json.session=$sessionId" --format '{{.Names}}') | Where-Object { $_ })
        Check ($state.network_id -and $state.volumes.Count -eq 1 -and $owned.Count -eq 1 -and $owned[0] -ceq "$Project-json-init-connector") "abrupt host process loss retains partial labelled topology and intent"
        $wrong = if ($digest -ceq ('0' * 64)) { '1' * 64 } else { '0' * 64 }
        $denied = $false
        try { & ./scripts/Recover-M2ControlledResources.ps1 -Path $journal -Project $Project -SessionId $sessionId -Digest $wrong -Profile json -ConfirmInterrupted }
        catch { if ($_.Exception.Message -cne 'Controlled resource journal identity mismatch') { throw }; $denied = $true }
        $after = Get-QAForgeOwnedSplitStorage $spec
        Check ($denied -and $after.network_id -ceq $state.network_id -and $after.volumes.Count -eq 1) "wrong recovery identity cannot remove partially provisioned resources"
        $inspection = & ./scripts/Reconcile-M2ControlledRun.ps1 -Journal $journal
        Check ($inspection.mode -ceq 'inspect' -and -not $inspection.cleanup_verified -and $inspection.containers -eq 1 -and $inspection.volumes -eq 1 -and $inspection.network_present) "journal-only reconciliation inspection is nonmutating"
        $reconciled = & ./scripts/Reconcile-M2ControlledRun.ps1 -Journal $journal -ConfirmInterrupted
        Check ($reconciled.mode -ceq 'reconciled' -and $reconciled.cleanup_verified -and $reconciled.database_transition -ceq 'not_requested') "independent journal-only reconciliation verifies exact resource absence"
        & ./scripts/Recover-M2ControlledResources.ps1 -Path $journal -Project $Project -SessionId $sessionId -Digest $digest -Profile json -ConfirmInterrupted
        $remaining = Get-QAForgeOwnedSplitStorage $spec
        $remainingRoles = @((Docker ps -a --filter "label=qaforge.json.session=$sessionId" --format '{{.Names}}') | Where-Object { $_ })
        Check (-not $remaining.network_id -and $remaining.volumes.Count -eq 0 -and $remainingRoles.Count -eq 0) "independent recovery removes orphaned helper, partial volume and network; retry is idempotent"
        Check (@((Docker volume ls --format '{{.Name}}') | Where-Object { $_ -ceq $guardVolume }).Count -eq 1) "unrelated exact-name control volume untouched"
    } finally {
        try {
            if ($child -and -not $child.HasExited) { Stop-Process -Id $child.Id -Force; $null = $child.WaitForExit(10000) }
            if (Test-Path -LiteralPath $journal) {
                & ./scripts/Recover-M2ControlledResources.ps1 -Path $journal -Project $Project -SessionId $sessionId -Digest $digest -Profile json -ConfirmInterrupted
            }
        } finally {
            if ($guardCreated) { Docker volume rm $guardVolume | Out-Null }
            if ($child) { $child.Dispose() }
        }
    }
}

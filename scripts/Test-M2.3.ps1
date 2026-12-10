# One entry point for the complete *controlled* M2.3 regression matrix.
# External pilot and production launcher approval are deliberately not included.
[CmdletBinding()]
param(
    [ValidateRange(1024,65535)][int]$Port=18084,
    [switch]$ColdBuild,
    [ValidateRange(60,14400)][int]$StageTimeoutSeconds=1800
)
$ErrorActionPreference = 'Stop'
if ($Port -eq 18080) { throw 'Use a disposable validation port, never the persistent dashboard port' }
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
Push-Location -LiteralPath $repo
try {
    . ./scripts/ValidationEvidence.ps1
    $source = Get-QAForgeSourceIdentity
    if ($source.dirty) { throw 'M2.3 batch requires a clean working tree' }
    $suites = @('TargetHostRecovery','TargetReadiness','GatewayBridge','TargetPipeline','TargetEgress','TargetFirewall','TargetConnector','TargetLaunch','TargetReports','TargetReportUI','TargetLifecycle','TargetLifecycleBatch','ApiJsonRecovery','ApiJsonLaunch','ApiTlsReports','TargetLab','TargetSealed')
    $root = Join-Path $repo ('artifacts/m2-3-acceptance-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $root -ErrorAction Stop | Out-Null
    $summaryPath = Join-Path $root 'summary.json'
    $stages = @($suites | ForEach-Object { [ordered]@{suite=$_;status='not_run'} })
    $summary = [ordered]@{schema='qaforge-m2-3-controlled-acceptance-v1';commit=$source.commit;source=$source;started_at_utc=[DateTime]::UtcNow.ToString('o');port=$Port;cold_build=[bool]$ColdBuild;stage_timeout_seconds=$StageTimeoutSeconds;status='running';external_pilot='not_run_requires_authorization_and_production_gates';stages=$stages}
    function Save-Summary {
        $summary | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $summaryPath -Encoding UTF8
    }
    # Start-Process joins ArgumentList into a native command line. Windows
    # filesystem paths cannot contain double quotes; quote absolute file paths.
    function Quote-StagePath([string]$value) {
        if ($value.Contains('"') -or -not [IO.Path]::IsPathRooted($value)) { throw 'Invalid stage file path' }
        return ('"' + $value + '"')
    }
    Save-Summary
    Write-Host "M2.3 controlled acceptance at $($source.commit)"
    Write-Host "Evidence directory: $root"
    $summary.syntax_preflight = [ordered]@{status='running'}
    Save-Summary
    try {
        $syntax = & ./scripts/Test-PowerShellSyntax.ps1
        if ($syntax.status -cne 'passed' -or $syntax.parser_errors -ne 0 -or $syntax.files -lt 1) { throw 'Invalid PowerShell syntax preflight result' }
        $summary.syntax_preflight = $syntax
        Save-Summary
        Write-Host "PASS: PowerShell syntax preflight ($($syntax.files) tracked files)"
    } catch {
        $summary.syntax_preflight = [ordered]@{status='failed';error=$_.Exception.Message}
        Save-Summary
        throw
    }
    foreach ($stage in $stages) {
        $name = $stage.suite
        $stage.status = 'running'
        $stage.started_at_utc = [DateTime]::UtcNow.ToString('o')
        $stdout = Join-Path $root "$name.out.log"
        $stderr = Join-Path $root "$name.err.log"
        $resultPath = Join-Path $root "$name.result.json"
        $stage.stdout = "$name.out.log"
        $stage.stderr = "$name.err.log"
        Save-Summary
        Write-Host ("[{0}/{1}] {2}" -f ([array]::IndexOf($suites,$name)+1),$suites.Count,$name)
        $child = $null
        try {
            $current = Get-QAForgeSourceIdentity
            if ($current.dirty -or $current.commit -cne $source.commit) { throw 'Source changed during M2.3 batch' }
            $entry = Join-Path $repo 'scripts/Invoke-M2AcceptanceStage.ps1'
            $childArgs = @('-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',(Quote-StagePath $entry),'-Suite',$name,'-Port',([string]$Port),'-BatchResultPath',(Quote-StagePath $resultPath))
            if ($ColdBuild) { $childArgs += '-ColdBuild' }
            $child = Start-Process -FilePath powershell.exe -ArgumentList $childArgs -PassThru -WorkingDirectory $repo -RedirectStandardOutput $stdout -RedirectStandardError $stderr
            # Retain the native process handle before it exits. Windows
            # PowerShell Start-Process may otherwise lose ExitCode after exit.
            $null = $child.Handle
            # Bound the host-side stage. If the child is killed on timeout,
            # Docker work may remain; fail closed and retain the evidence.
            $stage.process_id = $child.Id
            Save-Summary
            $stageClock = [Diagnostics.Stopwatch]::StartNew()
            while (-not $child.WaitForExit(2000)) {
                if ($stageClock.Elapsed.TotalSeconds -ge $StageTimeoutSeconds) {
                    Stop-Process -Id $child.Id -Force -ErrorAction Stop
                    $null = $child.WaitForExit(10000)
                    throw "Stage $name exceeded watchdog; child stopped, Docker cleanup unverified. Inspect logs and retained journal before any retry."
                }
            }
            $child.WaitForExit()
            $exitCode = $child.ExitCode
            $stage.exit_code = $exitCode
            $stage.result_present = [bool](Test-Path -LiteralPath $resultPath -PathType Leaf)
            if (Test-Path -LiteralPath $stdout) { Get-Content -LiteralPath $stdout -Tail 8 | ForEach-Object { Write-Host $_ } }
            if ($null -eq $exitCode) { throw "Stage $name exit code unavailable; result_present=$($stage.result_present). No acceptance." }
            if ($exitCode -ne 0) { throw "Stage $name exited $exitCode; result_present=$($stage.result_present). See stage stderr." }
            if (-not $stage.result_present) { throw "Stage $name exited 0 but omitted post-teardown evidence." }
            $result = Get-Content -Raw -LiteralPath $resultPath | ConvertFrom-Json
            if ($result.suite -cne $name -or $result.project -cnotmatch '^qaforge-m1-focus-[a-f0-9]{8}$' -or
                $result.source.commit -cne $source.commit -or $result.source.dirty -or $result.cleanup_verified -ne $true -or $result.checks -lt 1) {
                throw 'Invalid stage result or source provenance'
            }
            $expectedRoot = Join-Path $repo "artifacts/$($result.project)"
            if ((Get-Item -LiteralPath $expectedRoot).FullName -cne (Get-Item -LiteralPath $result.artifact_root).FullName) { throw 'Unexpected stage artifact path' }
            $evidencePath = Join-Path $expectedRoot 'validation-evidence.json'
            $evidence = Get-Content -Raw -LiteralPath $evidencePath | ConvertFrom-Json
            if ($evidence.suite -cne $name -or $evidence.source_start.commit -cne $source.commit -or
                $evidence.source_end.commit -cne $source.commit -or $evidence.clean_source_at_endpoints -ne $true -or
                $evidence.script_checks_passed -ne $result.checks) { throw 'Stage validation evidence mismatch' }
            $stage.status = 'passed'
            $stage.checks = $result.checks
            $stage.seconds = $result.seconds
            $stage.artifact = $result.project
            $stage.cleanup_verified = $true
            $stage.evidence_sha256 = (Get-FileHash -LiteralPath $evidencePath -Algorithm SHA256).Hash.ToLowerInvariant()
            Write-Host "PASS: $name ($($result.checks) script checks)"
        } catch {
            $stage.status = 'failed'
            $stage.error = $_.Exception.Message
            $summary.status = 'failed'
            # Keep raw redirected stderr private in its file. Legacy CLIXML
            # may contain a very long line and host/user metadata.
            if (Test-Path -LiteralPath $stderr) {
                Write-Host "Stage stderr: $stderr"
                Get-Content -LiteralPath $stderr -Tail 8 | ForEach-Object {
                    if ($_.Length -le 500 -and $_ -notmatch '^#< CLIXML|^<Objs') { Write-Host $_ }
                }
            }
            throw
        } finally {
            if ($child) { $child.Dispose() }
            $stage.finished_at_utc = [DateTime]::UtcNow.ToString('o')
            Save-Summary
        }
    }
    $end = Get-QAForgeSourceIdentity
    if ($end.dirty -or $end.commit -cne $source.commit) { throw 'Source changed by batch completion' }
    $summary.status = 'passed'
    $summary.finished_at_utc = [DateTime]::UtcNow.ToString('o')
    $summary.script_checks_total = ($stages | ForEach-Object { $_.checks } | Measure-Object -Sum).Sum
    Save-Summary
    Write-Host "PASS: $($suites.Count)/$($suites.Count) controlled M2.3 stages; $($summary.script_checks_total) script checks (overlap possible)"
    Write-Host "Summary: $summaryPath"
    Write-Host 'External staging pilot and production release are NOT accepted by this batch.'
} catch {
    if ($summary) { $summary.status='failed'; $summary.finished_at_utc=[DateTime]::UtcNow.ToString('o'); Save-Summary; Write-Host "Summary: $summaryPath" }
    throw
} finally { Pop-Location }

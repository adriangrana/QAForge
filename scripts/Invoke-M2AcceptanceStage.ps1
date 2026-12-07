# Child entry point: use -File rather than -EncodedCommand to keep normal
# Windows PowerShell console streams. Exit 0 only after durable stage evidence.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Suite,
    [Parameter(Mandatory=$true)][ValidateRange(1024,65535)][int]$Port,
    [Parameter(Mandatory=$true)][string]$BatchResultPath,
    [switch]$ColdBuild
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {
    if (-not [IO.Path]::IsPathRooted($BatchResultPath) -or (Test-Path -LiteralPath $BatchResultPath)) {
        throw 'Stage result path must be absolute and unused'
    }
    if ($Suite -in @('TargetLifecycle','ApiTlsReports')) {
        $profile = if ($Suite -eq 'TargetLifecycle') { 'static' } else { 'json' }
        & "$PSScriptRoot/Invoke-M2ControlledRun.ps1" -Profile $profile -Port $Port -ConfirmControlledFixture -BatchResultPath $BatchResultPath -ColdBuild:$ColdBuild
    } else {
        & "$PSScriptRoot/Test-M1Focused.ps1" -Suite $Suite -Port $Port -BatchResultPath $BatchResultPath -ColdBuild:$ColdBuild
    }
    if (-not (Test-Path -LiteralPath $BatchResultPath -PathType Leaf)) {
        throw 'Stage returned without its post-teardown record'
    }
    exit 0
} catch {
    [Console]::Error.WriteLine(('Stage failure: ' + $_.Exception.Message))
    [Console]::Error.WriteLine($_.ScriptStackTrace)
    exit 1
}

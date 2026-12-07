# Explicit operator recovery of a previously interrupted disposable topology.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Path,
    [Parameter(Mandatory=$true)][string]$Project,
    [Parameter(Mandatory=$true)][guid]$SessionId,
    [Parameter(Mandatory=$true)][string]$Digest,
    [Parameter(Mandatory=$true)][ValidateSet('static','json')][string]$Profile,
    [switch]$ConfirmInterrupted
)
$ErrorActionPreference = 'Stop'
if (-not $ConfirmInterrupted) { throw 'Explicit interrupted topology confirmation required' }
. "$PSScriptRoot/TargetHostSupervisor.ps1"
. "$PSScriptRoot/TargetRecovery.ps1"
. "$PSScriptRoot/TargetResourceJournal.ps1"
function Docker {
    & docker.exe @args
    if ($LASTEXITCODE -ne 0) { throw "Docker recovery command failed (exit $LASTEXITCODE)" }
}
Invoke-QAForgeControlledSupervisor -Project $Project -Recovery -Operation {
    Remove-QAForgeJournaledSplitResources -Path $Path -Project $Project -SessionId $SessionId -Digest $Digest -Profile $Profile
}
Write-Host 'PASS: interrupted disposable topology resources absent; no database transition or restart performed'

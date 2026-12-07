# Explicit operator recovery of a previously interrupted disposable topology.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Path,
    [Parameter(Mandatory=$true)][string]$Project,
    [Parameter(Mandatory=$true)][guid]$SessionId,
    [Parameter(Mandatory=$true)][string]$Digest,
    [Parameter(Mandatory=$true)][ValidateSet('static','json')][string]$Profile,
    [switch]$ConfirmInterrupted,
    [switch]$RecoverExpiredSession
)
$ErrorActionPreference = 'Stop'
if (-not $ConfirmInterrupted) { throw 'Explicit interrupted topology confirmation required' }
. "$PSScriptRoot/TargetHostSupervisor.ps1"
. "$PSScriptRoot/TargetRecovery.ps1"
. "$PSScriptRoot/TargetResourceJournal.ps1"
. "$PSScriptRoot/BoundedNative.ps1"
function Docker {
    Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments ([string[]]$args))
}
$journalPath = (Get-Item -LiteralPath $Path -ErrorAction Stop).FullName
Push-Location -LiteralPath (Join-Path $PSScriptRoot '..')
try {
    Invoke-QAForgeControlledSupervisor -Project $Project -Recovery -Operation {
        if ($RecoverExpiredSession) {
            Invoke-QAForgeJournaledSessionRecovery -Path $journalPath -Project $Project -SessionId $SessionId -Digest $Digest -Profile $Profile
        } else {
            Remove-QAForgeJournaledSplitResources -Path $journalPath -Project $Project -SessionId $SessionId -Digest $Digest -Profile $Profile
        }
    }
    if ($RecoverExpiredSession) { Write-Host 'PASS: interrupted disposable resources absent and expired ledger recovered; no restart performed' }
    else { Write-Host 'PASS: interrupted disposable topology resources absent; no database transition or restart performed' }
} finally { Pop-Location }

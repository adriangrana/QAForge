# Selected retained journal only; inspect by default. Never scan/delete by prefix.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Journal,
    [switch]$ConfirmInterrupted,
    [switch]$RecoverExpiredSession
)
$ErrorActionPreference = 'Stop'
if ($RecoverExpiredSession -and -not $ConfirmInterrupted) { throw 'Explicit interrupted confirmation is required for ledger recovery' }
. "$PSScriptRoot/BoundedNative.ps1"
. "$PSScriptRoot/TargetHostSupervisor.ps1"
. "$PSScriptRoot/TargetRecovery.ps1"
. "$PSScriptRoot/TargetResourceJournal.ps1"
function Docker { Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments ([string[]]$args)) }
$item = Get-Item -LiteralPath $Journal -ErrorAction Stop
if ($item.PSIsContainer -or $item.Name -cne 'controlled-resources.json' -or
    $item.Length -lt 1 -or $item.Length -gt 2048 -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'Invalid controlled resource journal'
}
$record = Get-Content -Raw -LiteralPath $item.FullName -Encoding ASCII | ConvertFrom-Json
$project = [string]$record.project
$profile = [string]$record.profile
$sessionId = [guid]$record.session_id
$digest = [string]$record.manifest_sha256
$journalPath = $item.FullName
# The operator selects an intact private host journal; labels and the exact
# manifest hash are independently rechecked. This is not a signed authority.
$spec = Read-QAForgeSplitResourceJournal -Path $journalPath -Project $project -SessionId $sessionId -Digest $digest -Profile $profile
Push-Location -LiteralPath (Join-Path $PSScriptRoot '..')
try {
    Invoke-QAForgeControlledSupervisor -Project $project -Recovery -Operation {
        $storage = Get-QAForgeOwnedSplitStorage $spec
        $containers = Get-QAForgeOwnedSplitContainers -Project $project -SessionId $sessionId -Digest $digest -Profile $profile
        $before = [ordered]@{
            schema='qaforge-controlled-reconciliation-v1';project=$project;session_id=$spec.session;manifest_sha256=$digest;profile=$profile
            mode='inspect';containers=@($containers.ids).Count;volumes=@($storage.volumes).Count;network_present=[bool]$storage.network_id
            database_transition='not_requested';cleanup_verified=$false
        }
        if (-not $ConfirmInterrupted) { [pscustomobject]$before; return }
        if ($RecoverExpiredSession) {
            Invoke-QAForgeJournaledSessionRecovery -Path $journalPath -Project $project -SessionId $sessionId -Digest $digest -Profile $profile | Out-Host
            $before.database_transition='expired_session_failed'
        } else {
            Remove-QAForgeJournaledSplitResources -Path $journalPath -Project $project -SessionId $sessionId -Digest $digest -Profile $profile
        }
        $afterStorage = Get-QAForgeOwnedSplitStorage $spec
        $afterRoles = Get-QAForgeOwnedSplitContainers -Project $project -SessionId $sessionId -Digest $digest -Profile $profile
        if ($afterStorage.network_id -or $afterStorage.volumes.Count -or $afterRoles.ids.Count) { throw 'Reconciliation absence unverified' }
        $before.mode='reconciled'
        $before.cleanup_verified=$true
        [pscustomobject]$before
    }
} finally { Pop-Location }

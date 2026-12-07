# Host-only acceptance: disposable Git repository and linked worktree, no Docker.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
. (Join-Path $PSScriptRoot 'LocalWorkspaceSupport.ps1')
function Invoke-WorkspaceTestGit {
    & git @args | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Disposable Git setup failed' }
}
function Assert-Workspace([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
    Write-Host "PASS: $Message"
}
$root = Join-Path ([IO.Path]::GetTempPath()) ('qaforge-workspace-' + [guid]::NewGuid().ToString('N'))
$primary = Join-Path $root 'primary checkout'
$linked = Join-Path $root 'linked checkout'
try {
    New-Item -ItemType Directory -Path $primary -Force | Out-Null
    Invoke-WorkspaceTestGit -C $primary init --quiet
    Invoke-WorkspaceTestGit -C $primary -c user.name=QAForge -c user.email=fixture@example.invalid -c commit.gpgsign=false -c ("core.hooksPath=" + $root) commit --quiet --allow-empty -m fixture
    Invoke-WorkspaceTestGit -C $primary worktree add --quiet --detach $linked HEAD
    $original = Get-QAForgeLocalWorkspace -Checkout $primary
    Assert-Workspace ($original.primary -ieq (Get-Item -LiteralPath $primary).FullName -and -not $original.linked) 'Primary checkout resolves to itself'
    $refused = $false
    try { $null = Get-QAForgeLocalWorkspace -Checkout $linked }
    catch {
        if ($_.Exception.Message -notlike 'Persistent startup from linked worktree refused*') { throw }
        $refused = $true
    }
    Assert-Workspace $refused 'Linked worktree requires explicit opt-in'
    $alternate = Get-QAForgeLocalWorkspace -Checkout $linked -AllowLinkedWorktree
    Assert-Workspace ($alternate.linked -and $alternate.checkout -ieq (Get-Item -LiteralPath $linked).FullName -and $alternate.primary -ieq $original.primary) 'Code checkout and persistent identity remain distinct'
    Assert-Workspace ($alternate.config_path -ieq $original.config_path -and $alternate.artifact_root -ieq $original.artifact_root) 'Both checkouts resolve the exact same config and artifact paths'
    Assert-Workspace (-not (Test-Path -LiteralPath $original.artifact_root)) 'Resolution does not create config or artifacts'
    New-Item -ItemType Directory -Path (Join-Path $linked 'artifacts/m1-local') -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $linked 'artifacts/m1-local/local-config.json') -Value 'not a real credential'
    $alternate = Get-QAForgeLocalWorkspace -Checkout $linked -AllowLinkedWorktree
    Assert-Workspace ($alternate.config_path -ieq $original.config_path -and -not (Test-Path -LiteralPath $alternate.config_path)) 'Stale validation config is ignored; no silent credential fallback'
    Write-Host 'Local workspace identity: 6 checks passed.'
}
finally {
    if (Test-Path -LiteralPath $root) { Remove-Item -LiteralPath $root -Recurse -Force }
}

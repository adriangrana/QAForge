# Resolve the persistent workspace independently of the executing Git worktree.
# This helper is read-only and does not access credentials or Docker.
function Get-QAForgeLocalWorkspace([string]$Checkout, [switch]$AllowLinkedWorktree) {
    $checkoutItem = Get-Item -LiteralPath $Checkout -ErrorAction Stop
    if (-not $checkoutItem.PSIsContainer) { throw 'Expected a QAForge checkout directory' }
    $checkoutPath = $checkoutItem.FullName
    $top = @(& git -C $checkoutPath rev-parse --show-toplevel)
    if ($LASTEXITCODE -ne 0 -or $top.Count -ne 1) { throw 'Cannot resolve Git checkout' }
    $topPath = (Get-Item -LiteralPath $top[0] -ErrorAction Stop).FullName
    if ($topPath -ine $checkoutPath) { throw 'Expected QAForge checkout root' }
    $common = @(& git -C $checkoutPath rev-parse --path-format=absolute --git-common-dir)
    if ($LASTEXITCODE -ne 0 -or $common.Count -ne 1) { throw 'Cannot resolve Git common directory' }
    $commonItem = Get-Item -LiteralPath $common[0] -Force -ErrorAction Stop
    if (-not $commonItem.PSIsContainer -or $commonItem.Name -ine '.git') {
        throw 'Unsupported Git layout; use the original non-bare checkout'
    }
    $primary = $commonItem.Parent.FullName
    $primaryTop = @(& git -C $primary rev-parse --show-toplevel)
    if ($LASTEXITCODE -ne 0 -or $primaryTop.Count -ne 1 -or
        (Get-Item -LiteralPath $primaryTop[0] -ErrorAction Stop).FullName -ine $primary) {
        throw 'Cannot verify original Git checkout'
    }
    $linked = $checkoutPath -ine $primary
    if ($linked -and -not $AllowLinkedWorktree) {
        throw 'Persistent startup from linked worktree refused; use original checkout (or explicitly pass -AllowLinkedWorktree)'
    }
    $root = Join-Path $primary 'artifacts/m1-local'
    return [pscustomobject]@{
        checkout = $checkoutPath
        primary = $primary
        linked = $linked
        artifact_root = $root
        config_path = (Join-Path $root 'local-config.json')
    }
}

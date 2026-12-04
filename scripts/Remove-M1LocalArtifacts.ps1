# Explicit local retention command. Default is dry-run; PostgreSQL is never modified.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Project,
    [Parameter(Mandatory=$true)][string]$ArtifactRoot,
    [Parameter(Mandatory=$true)][guid]$RunId,
    [ValidateRange(1,3650)][int]$MinAgeDays = 30,
    [switch]$Apply
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
. (Join-Path $PSScriptRoot 'DispatcherLock.ps1')
$compose = @('compose','-f','compose.m1.yaml','-p',$Project)
$id = $RunId.ToString()

function Result([string]$status, [string]$reason, [long]$bytes = 0) {
    [pscustomobject]@{run_id=$id;status=$status;reason=$reason;bytes=$bytes}
}

function Assert-PlainPath([string]$Path) {
    $entry = Get-Item -LiteralPath $Path -Force
    while ($null -ne $entry) {
        if (($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw 'Retention refuses reparse points or linked paths'
        }
        if ($entry.PSIsContainer) { $entry = $entry.Parent }
        else { $entry = $entry.Directory }
    }
}

$mutex = New-QAForgeDispatcherMutex $Project
$owned = $false
try {
    try { $owned = $mutex.WaitOne(0) }
    catch [System.Threading.AbandonedMutexException] {
        # An abandoned owner might have left a live container; check below.
        $owned = $true
    }
    if (-not $owned) { return (Result 'retained' 'dispatcher_busy') }
    $root = (Get-Item -LiteralPath $ArtifactRoot -Force).FullName
    Assert-PlainPath $root
    $folder = Join-Path $root $id
    if (-not (Test-Path -LiteralPath $folder)) { return (Result 'retained' 'local_copy_absent') }
    Assert-PlainPath $folder
    if (-not (Get-Item -LiteralPath $folder -Force).PSIsContainer) {
        throw 'Retention target is not a directory'
    }
    $reportPath = Join-Path $folder 'report.json'
    if (-not (Test-Path -LiteralPath $reportPath -PathType Leaf)) {
        return (Result 'retained' 'local_report_absent')
    }
    Assert-PlainPath $reportPath
    $reportInfo = Get-Item -LiteralPath $reportPath -Force
    if ($reportInfo.Length -gt 524288) { return (Result 'retained' 'local_report_too_large') }
    $reportHash = (Get-FileHash -LiteralPath $reportPath -Algorithm SHA256).Hash
    $report = Get-Content -Raw -LiteralPath $reportPath -Encoding UTF8
    $proof = $report | & docker.exe @compose exec -T api python -m qaforge.m1_retention $id --min-age-days $MinAgeDays
    if ($LASTEXITCODE -ne 0) { throw 'Retention proof failed; no local deletion performed' }
    $proof = ($proof -join '') | ConvertFrom-Json
    if ($proof.eligible -ne $true) { return (Result 'retained' ([string]$proof.reason)) }
    if ($proof.reason -cne 'verified_database_copy' -or @($proof.files).Count -gt 3) {
        throw 'Unexpected retention proof'
    }
    $expected = @{'report.json'=$reportHash}
    $expectedDirs = @()
    foreach ($item in $proof.files) {
        if ($item.path -cnotmatch '^http-evidence-[A-Za-z0-9_-]+/[a-f0-9]{64}\.png$' -or
            $item.sha256 -cnotmatch '^[a-f0-9]{64}$' -or $item.bytes -lt 8 -or $item.bytes -gt 524288) {
            throw 'Unexpected retention manifest'
        }
        $parts = $item.path.Split('/')
        if ($expected.ContainsKey($item.path)) { throw 'Duplicate retention manifest path' }
        $expected[$item.path] = $item.sha256
        if ($expectedDirs -cnotcontains $parts[0]) { $expectedDirs += $parts[0] }
        $file = Join-Path (Join-Path $folder $parts[0]) $parts[1]
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
            return (Result 'retained' 'local_evidence_missing')
        }
        Assert-PlainPath $file
        if ((Get-Item -LiteralPath $file -Force).Length -ne $item.bytes) {
            return (Result 'retained' 'local_evidence_mismatch')
        }
    }

    # Never recursively delete a folder. Require an exact, bounded manifest;
    # reject additional files, directories, symlinks, junctions and surprises.
    $actual = @()
    foreach ($entry in @(Get-ChildItem -LiteralPath $folder -Force)) {
        Assert-PlainPath $entry.FullName
        if ($entry.PSIsContainer) {
            if ($expectedDirs -cnotcontains $entry.Name) { return (Result 'retained' 'unexpected_local_entry') }
            foreach ($child in @(Get-ChildItem -LiteralPath $entry.FullName -Force)) {
                Assert-PlainPath $child.FullName
                if ($child.PSIsContainer) { return (Result 'retained' 'unexpected_local_entry') }
                $actual += "$($entry.Name)/$($child.Name)"
            }
        } else {
            $actual += $entry.Name
        }
    }
    if ($actual.Count -ne $expected.Count -or @($actual | Where-Object { $expected.Keys -cnotcontains $_ }).Count) {
        return (Result 'retained' 'unexpected_local_entry')
    }
    $bytes = 0L
    foreach ($relative in $actual) {
        $file = Join-Path $folder $relative
        if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ine $expected[$relative]) {
            return (Result 'retained' 'local_file_mismatch')
        }
        $bytes += (Get-Item -LiteralPath $file -Force).Length
    }
    $present = & docker.exe ps -a --filter "name=^/qaforge-job-$id$" --format '{{.ID}}'
    if ($LASTEXITCODE -ne 0) { throw 'Container state unknown; no local deletion performed' }
    if (($present -join '').Trim()) { return (Result 'retained' 'container_present') }
    if (-not $Apply) { return (Result 'eligible' 'verified_database_copy' $bytes) }

    # Local trusted filesystem and cooperative dispatcher are prerequisites.
    # Delete only the verified files; nonrecursive directory deletion fails
    # rather than erasing any unexpected entry created by another process.
    foreach ($relative in @($actual | Where-Object { $_ -cne 'report.json' }) + @('report.json')) {
        $file = Join-Path $folder $relative
        Assert-PlainPath $file
        if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ine $expected[$relative]) {
            throw 'Local file changed during retention; stopped'
        }
        [IO.File]::Delete($file)
    }
    foreach ($dir in $expectedDirs) {
        $path = Join-Path $folder $dir
        Assert-PlainPath $path
        [IO.Directory]::Delete($path, $false)
    }
    Assert-PlainPath $folder
    [IO.Directory]::Delete($folder, $false)
    return (Result 'removed' 'verified_database_copy' $bytes)
}
finally {
    if ($owned) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}

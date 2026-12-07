# Operator-facing disposable controlled run. Not a real-target launcher.
# Reuses the native acceptance topology, retains genuine evidence after teardown.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateSet('static','json')][string]$Profile,
    [ValidateRange(1024,65535)][int]$Port=18084,
    [switch]$ConfirmControlledFixture,
    [switch]$ColdBuild,
    [string]$BatchResultPath
)
$ErrorActionPreference = 'Stop'
if (-not $ConfirmControlledFixture) { throw 'Explicit controlled fixture confirmation required' }
if ($Port -eq 18080) { throw 'Persistent dashboard port refused' }
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
Push-Location -LiteralPath $repo
try {
    . ./scripts/ValidationEvidence.ps1
    $source = Get-QAForgeSourceIdentity
    if ($source.dirty) { throw 'Controlled run requires clean checkout' }
    $suite = if ($Profile -ceq 'static') { 'TargetLifecycle' } else { 'ApiTlsReports' }
    $root = Join-Path $repo ('artifacts/controlled-run-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $root -ErrorAction Stop | Out-Null
    if ($BatchResultPath -and (-not [IO.Path]::IsPathRooted($BatchResultPath) -or (Test-Path -LiteralPath $BatchResultPath))) {
        throw 'Batch result path must be absolute and unused'
    }
    $resultPath = Join-Path $root 'run-result.json'
    Write-Host "Controlled $Profile fixture run at $($source.commit); no real target contacted"
    & ./scripts/Test-M1Focused.ps1 -Suite $suite -Port $Port -BatchResultPath $resultPath -ColdBuild:$ColdBuild
    $result = Get-Content -Raw -LiteralPath $resultPath | ConvertFrom-Json
    if ($result.suite -cne $suite -or $result.source.commit -cne $source.commit -or
        $result.source.dirty -or -not $result.cleanup_verified) { throw 'Controlled run result identity mismatch' }
    $expectedRoot = Join-Path $repo "artifacts/$($result.project)"
    if ($result.project -cnotmatch '^qaforge-m1-focus-[a-f0-9]{8}$' -or
        (Get-Item -LiteralPath $expectedRoot).FullName -cne (Get-Item -LiteralPath $result.artifact_root).FullName) {
        throw 'Controlled run artifact identity mismatch'
    }
    $evidencePath = Join-Path $expectedRoot 'validation-evidence.json'
    $evidence = Get-Content -Raw -LiteralPath $evidencePath | ConvertFrom-Json
    if ($evidence.suite -cne $suite -or $evidence.source_start.commit -cne $source.commit -or
        $evidence.source_end.commit -cne $source.commit -or -not $evidence.clean_source_at_endpoints -or
        $evidence.script_checks_passed -ne $result.checks) { throw 'Controlled run provenance mismatch' }
    $summary = [ordered]@{
        schema='qaforge-controlled-run-v1';profile=$Profile;commit=$source.commit;status='completed';
        artifact=$result.project;checks=$result.checks;cleanup_verified=$true;external_execution=$false;
        evidence_sha256=(Get-FileHash -LiteralPath $evidencePath -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    $summary | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $root 'summary.json') -Encoding UTF8
    if ($BatchResultPath) { Copy-Item -LiteralPath $resultPath -Destination $BatchResultPath -ErrorAction Stop }
    Write-Host "Controlled run summary: $(Join-Path $root 'summary.json')"
} finally { Pop-Location }

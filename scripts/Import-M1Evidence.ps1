# Trusted local import: report must already exist in PostgreSQL under RunId.
param(
    [Parameter(Mandatory=$true)][string]$Project,
    [Parameter(Mandatory=$true)][guid]$RunId,
    [Parameter(Mandatory=$true)][string]$Folder
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$compose = @('compose','-f','compose.m1.yaml','-p',$Project)
$report = Get-Content -Raw -LiteralPath (Join-Path $Folder 'report.json') | ConvertFrom-Json
$items = @()
foreach ($finding in (@($report.worker.findings) + @($report.worker.form_suite.cases))) {
    foreach ($evidence in $finding.evidence) {
        if ($evidence.kind -ne 'fixture_screenshot' -or $evidence.file -notmatch '^http-evidence-[A-Za-z0-9_-]+/[a-f0-9]{64}\.png$') {
            throw 'Unexpected evidence filename or type'
        }
        $file = Join-Path $Folder $evidence.file
        $info = Get-Item -LiteralPath $file
        if ($info.Length -gt 524288 -or $info.Length -ne $evidence.bytes) { throw 'Evidence size mismatch' }
        $bytes = [IO.File]::ReadAllBytes($info.FullName)
        $items += @{sha256=$evidence.sha256; base64=[Convert]::ToBase64String($bytes)}
    }
}
if ($items.Count -gt 3) { throw 'Too many fixture screenshots' }
ConvertTo-Json -InputObject @($items) -Depth 4 -Compress | & docker.exe @compose exec -T api python -m qaforge.m1_evidence $RunId
if ($LASTEXITCODE -ne 0) { throw 'Evidence ingestion failed' }

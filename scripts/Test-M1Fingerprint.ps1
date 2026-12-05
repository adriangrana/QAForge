# Fast regression for JSON parsing under the actual host PowerShell version.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'BackupSupport.ps1')
$sample = @(Get-QAForgeFingerprintTables | ForEach-Object {
    [ordered]@{name=$_;rows=0;sha256=('a' * 64)}
})
$json = ConvertTo-Json -InputObject $sample -Depth 4 -Compress
$observed = @(ConvertFrom-QAForgeFingerprintJson $json)
if ($observed.Count -ne 7 -or (Get-QAForgeFingerprintJson $observed) -cne (Get-QAForgeFingerprintJson $sample)) {
    throw 'Fingerprint parser did not preserve the seven rows'
}
function Expect-FingerprintRejection([string]$Json, [string]$Reason) {
    $rejected = $false
    try { ConvertFrom-QAForgeFingerprintJson $Json | Out-Null }
    catch {
        if ($_.Exception.Message -cne "Invalid database fingerprint: $Reason") { throw }
        $rejected = $true
    }
    if (-not $rejected) { throw "Fingerprint parser accepted invalid input ($Reason)" }
}
Expect-FingerprintRejection '[' 'JSON parsing failed'
Expect-FingerprintRejection (ConvertTo-Json -InputObject @($sample[0..5]) -Compress) 'expected 7 tables, got 6'
$duplicate = @($sample[0..5]) + @($sample[0])
Expect-FingerprintRejection (ConvertTo-Json -InputObject $duplicate -Compress) 'unknown or duplicate table'
Expect-FingerprintRejection ($json.Replace(('a' * 64), 'bad')) 'malformed SHA-256'
Expect-FingerprintRejection ($json.Replace('"rows":0', '"rows":-1')) 'invalid row count'
Write-Host "Fingerprint parser acceptance passed (PowerShell $($PSVersionTable.PSVersion))"

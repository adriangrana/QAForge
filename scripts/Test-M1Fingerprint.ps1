# Fast regression for v9 through v20 JSON parsing under the actual host PowerShell version.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'BackupSupport.ps1')

function Expect-FingerprintRejection([string]$Json, [string]$Reason, [int]$SchemaVersion) {
    $rejected = $false
    try { ConvertFrom-QAForgeFingerprintJson $Json $SchemaVersion | Out-Null }
    catch {
        if ($_.Exception.Message -cne "Invalid database fingerprint: $Reason") { throw }
        $rejected = $true
    }
    if (-not $rejected) { throw "Fingerprint parser accepted invalid input ($Reason)" }
}

foreach ($version in @(9,10,11,12,13,14,15,16,17,18,19,20)) {
    $tables = @(Get-QAForgeFingerprintTables $version)
    $count = [math]::Min($version,13) - 2
    if ($version -ge 15) { $count++ }
    if ($version -ge 16) { $count += 4 }
    if ($version -ge 17) { $count++ }
    if ($version -ge 19) { $count++ }
    if ($version -ge 20) { $count++ }
    if ($tables.Count -ne $count) { throw 'Incorrect fingerprint table set' }
    $sample = @($tables | ForEach-Object { [ordered]@{name=$_;rows=0;sha256=('a' * 64)} })
    $json = ConvertTo-Json -InputObject $sample -Depth 4 -Compress
    $observed = @(ConvertFrom-QAForgeFingerprintJson $json $version)
    if ($observed.Count -ne $count) { throw 'Incorrect fingerprint parser row count' }
    $expectedJson = Get-QAForgeFingerprintJson $sample $version
    if ((Get-QAForgeFingerprintJson $observed $version) -cne $expectedJson) {
        throw 'Fingerprint comparison did not preserve all rows'
    }
    $reversed = @($observed[($count-1)..0])
    if ((Get-QAForgeFingerprintJson $reversed $version) -cne $expectedJson) {
        throw 'Fingerprint comparison depends on input order'
    }
    $observed[0].rows = 1
    if ((Get-QAForgeFingerprintJson $observed $version) -ceq $expectedJson) { throw 'Missed changed row count' }
    $observed[0].rows = 0
    $observed[0].sha256 = 'b' * 64
    if ((Get-QAForgeFingerprintJson $observed $version) -ceq $expectedJson) { throw 'Missed changed hash' }
    Expect-FingerprintRejection 'not-json' 'JSON parsing failed' $version
    $missing = @($sample[0..($count-2)])
    Expect-FingerprintRejection (ConvertTo-Json -InputObject $missing -Compress) "expected $count tables, got $($count-1)" $version
    $duplicate = $missing + @($sample[0])
    Expect-FingerprintRejection (ConvertTo-Json -InputObject $duplicate -Compress) 'unknown or duplicate table' $version
    Expect-FingerprintRejection ($json.Replace(('a' * 64), 'bad')) 'malformed SHA-256' $version
    Expect-FingerprintRejection ($json.Replace('"rows":0', '"rows":-1')) 'invalid row count' $version
}
Write-Host "Fingerprint parser acceptance passed for schemas 9 through 20 (PowerShell $($PSVersionTable.PSVersion))"

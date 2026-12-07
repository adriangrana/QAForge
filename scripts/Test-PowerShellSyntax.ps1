# Parse all tracked PowerShell scripts without running or dot-sourcing them.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
Push-Location -LiteralPath $repo
try {
    $paths = @(& git -c core.quotepath=false ls-files -- '*.ps1' '*.psm1' '*.psd1')
    if ($LASTEXITCODE -ne 0 -or $paths.Count -eq 0) { throw 'Cannot enumerate tracked PowerShell sources' }
    $failures = @()
    foreach ($path in $paths) {
        $tokens = $null
        $errors = $null
        $file = (Get-Item -LiteralPath (Join-Path $repo $path) -ErrorAction Stop).FullName
        $null = [System.Management.Automation.Language.Parser]::ParseFile($file,[ref]$tokens,[ref]$errors)
        foreach ($err in $errors) {
            $failures += [pscustomobject]@{path=$path;line=$err.Extent.StartLineNumber;column=$err.Extent.StartColumnNumber;error_id=$err.ErrorId;message=$err.Message}
        }
    }
    if ($failures.Count) {
        foreach ($failure in $failures) { Write-Host ("{0}:{1}:{2}: {3} ({4})" -f $failure.path,$failure.line,$failure.column,$failure.message,$failure.error_id) }
        throw "PowerShell syntax preflight failed: $($failures.Count) parser errors"
    }
    [pscustomobject]@{status='passed';files=$paths.Count;parser_errors=0;powershell_version=$PSVersionTable.PSVersion.ToString()}
} finally { Pop-Location }

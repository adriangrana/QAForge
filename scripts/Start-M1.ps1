# Local development workspace. Run from repository root in the foreground.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$project = 'qaforge-m1-local'
$compose = @('compose','-f','compose.m1.yaml','-p',$project)
$root = Join-Path (Get-Location) 'artifacts/m1-local'
New-Item -ItemType Directory -Path $root -Force | Out-Null
$configPath = Join-Path $root 'local-config.json'
if (-not (Test-Path -LiteralPath $configPath)) {
    @{
        db_password = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
        api_token = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    } | ConvertTo-Json | Set-Content -LiteralPath $configPath -Encoding UTF8
}
$config = Get-Content -Raw -LiteralPath $configPath | ConvertFrom-Json
if (-not $config.db_password -or -not $config.api_token) { throw 'Local configuration invalid' }
$oldPassword = $env:QAFORGE_DB_PASSWORD
$oldToken = $env:QAFORGE_API_TOKEN
$oldPort = $env:QAFORGE_API_PORT
$env:QAFORGE_DB_PASSWORD = $config.db_password
$env:QAFORGE_API_TOKEN = $config.api_token
$env:QAFORGE_API_PORT = '18080'
try {
    & docker.exe build -f infra/Dockerfile.m0 -t qaforge-m0 .
    if ($LASTEXITCODE -ne 0) { throw 'Browser image build failed' }
    & docker.exe @compose up -d --build --wait
    if ($LASTEXITCODE -ne 0) { throw 'Local services failed to start' }
    Write-Host 'QAForge dashboard: http://127.0.0.1:18080/'
    Write-Host "Operator token: $($config.api_token)"
    Write-Host 'Keep this terminal open for automatic job dispatch. Ctrl+C stops the foreground dispatcher. PostgreSQL data is retained.'
    while ($true) {
        & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root
        Start-Sleep -Seconds 2
    }
}
finally {
    & docker.exe @compose stop
    $env:QAFORGE_DB_PASSWORD = $oldPassword
    $env:QAFORGE_API_TOKEN = $oldToken
    $env:QAFORGE_API_PORT = $oldPort
}

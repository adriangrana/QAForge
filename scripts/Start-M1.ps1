# Persistent local workspace; code follows the script, data follows the original Git checkout.
[CmdletBinding()]
param([string]$VerifiedBackupFolder, [switch]$AllowLinkedWorktree,[switch]$RecoverInterruptedLab)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
. (Join-Path $PSScriptRoot 'LocalUpgradeSupport.ps1')
. (Join-Path $PSScriptRoot 'DispatcherLock.ps1')
. (Join-Path $PSScriptRoot 'LocalWorkspaceSupport.ps1')
$repo = Split-Path -Parent $PSScriptRoot
$workspace = Get-QAForgeLocalWorkspace -Checkout $repo -AllowLinkedWorktree:$AllowLinkedWorktree
$project = 'qaforge-m1-local'
$compose = @('compose','-f','compose.m1.yaml','-p',$project)
$root = $workspace.artifact_root
$configPath = $workspace.config_path
if ($VerifiedBackupFolder) { $VerifiedBackupFolder = (Get-Item -LiteralPath $VerifiedBackupFolder).FullName }
$names = @('QAFORGE_DB_PASSWORD','QAFORGE_API_TOKEN','QAFORGE_API_PORT','PGPASSWORD')
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name,'Process') }
$mutex = New-QAForgeDispatcherMutex $project
$owned = $false
$started = $false
$upgradeProof = $null
Push-Location $repo
try {
    try { $owned = $mutex.WaitOne(0) }
    catch [System.Threading.AbandonedMutexException] { $owned = $true }
    if (-not $owned) { throw 'Local dispatcher busy; startup refused' }
    $running = @(Invoke-QAForgeDocker ps --filter 'name=^/qaforge-m1-local-api-1$' --format '{{.ID}}')
    if (($running -join '').Trim()) { throw 'Local API already running; stop the existing dispatcher first' }
    $volumes = @(Invoke-QAForgeDocker volume ls --format '{{.Name}}')
    $existingVolume = 'qaforge-m1-local_db-data' -cin $volumes
    if (-not (Test-Path -LiteralPath $configPath)) {
        if ($existingVolume) { throw 'Persistent database exists but the original checkout has no local-config.json; recover the original configuration' }
        New-Item -ItemType Directory -Path $root -Force | Out-Null
        @{db_password=[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N');
          api_token=[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N')} |
            ConvertTo-Json | Set-Content -LiteralPath $configPath -Encoding UTF8
    }
    $config = Get-Content -Raw -LiteralPath $configPath | ConvertFrom-Json
    if (-not $config.db_password -or -not $config.api_token) { throw 'Local configuration invalid' }
    $env:QAFORGE_DB_PASSWORD = $config.db_password
    $env:QAFORGE_API_TOKEN = $config.api_token
    $env:QAFORGE_API_PORT = '18080'
    $env:PGPASSWORD = $config.db_password
    # Start only PostgreSQL, without recreating an existing container before authentication.
    $started = $true
    Invoke-QAForgeDocker @compose up -d --wait --no-recreate db | Out-Host
    $db = ((Invoke-QAForgeDocker @compose ps --status running -q db) -join '').Trim()
    if ($db -cnotmatch '^[a-f0-9]{64}$') { throw 'Expected one local database container' }
    # Use the service network address, not the potentially trust-authenticated Unix/loopback socket.
    $authenticated = & docker.exe exec -e PGPASSWORD $db psql -w -h db -X -qAt -U qaforge -d qaforge -v ON_ERROR_STOP=1 -c "SELECT current_user"
    if ($LASTEXITCODE -ne 0 -or ($authenticated -join '').Trim() -cne 'qaforge') {
        throw 'PostgreSQL authentication failed; use the original repository local-config.json'
    }
    Write-Host 'PASS: PostgreSQL credentials verified'
    Write-Host "Persistent workspace: $($workspace.primary)"
    $tableCount = ((Invoke-QAForgeDocker exec $db psql -X -qAt -U qaforge -d qaforge -v ON_ERROR_STOP=1 -c "SELECT count(*) FROM pg_tables WHERE schemaname='public'") -join '').Trim()
    $codeSchema = Get-QAForgeCodeSchema
    if ($tableCount -cne '0') {
        $dbSchema = Get-QAForgeDatabaseSchemaVersion $db
        if ($dbSchema -gt $codeSchema) { throw 'Database newer than checkout; downgrade refused' }
        if ($dbSchema -lt $codeSchema) {
            $upgradeProof = Assert-QAForgeLocalUpgrade $db $VerifiedBackupFolder $dbSchema $codeSchema
        }
    }
    Invoke-QAForgeDocker build -f infra/Dockerfile.m0 -t qaforge-m0 . | Out-Host
    Invoke-QAForgeDocker build -f infra/Dockerfile.m0 --target firewall-tests -t qaforge-lab-worker . | Out-Host
    $labImage = ((Invoke-QAForgeDocker image inspect --format '{{.Id}}' qaforge-lab-worker) -join '').Trim()
    if ($labImage -cnotmatch '^sha256:[a-f0-9]{64}$') { throw 'Expected immutable local lab worker image' }
    # Only after authentication and upgrade checks, align the DB container configuration.
    Invoke-QAForgeDocker @compose up -d --wait db | Out-Host
    & docker.exe @compose up -d --build --wait --no-deps api
    if ($LASTEXITCODE -ne 0) {
        & docker.exe @compose logs --tail 100 api | Out-Host
        throw 'Local API failed to start; inspect the startup traceback above'
    }
    if ($null -ne $upgradeProof) {
        $db = ((Invoke-QAForgeDocker @compose ps --status running -q db) -join '').Trim()
        $actual = @(Get-QAForgeDatabaseFingerprint $db $codeSchema)
        if ((Get-QAForgeFingerprintJson $actual $codeSchema) -cne (Get-QAForgeFingerprintJson $upgradeProof.upgraded_tables $codeSchema)) {
            throw 'Live upgraded database differs from rehearsal; stop and inspect before dispatch'
        }
        Write-Host 'PASS: actual upgraded database matches rehearsal fingerprints'
    }
    # The worker acquires the same mutex for each dispatch; do not retain
    # startup ownership across the foreground dispatch loop.
    $mutex.ReleaseMutex()
    $owned = $false
    Write-Host 'QAForge dashboard: http://127.0.0.1:18080/'
    Write-Host "Operator token: $($config.api_token)"
    Write-Host 'Keep this terminal open for automatic job dispatch. Ctrl+C stops the foreground dispatcher. PostgreSQL data is retained.'
    while ($true) {
        & (Join-Path $PSScriptRoot 'Invoke-M1Worker.ps1') -Project $project -ArtifactRoot $root -LabWorkerImage $labImage -RecoverInterruptedLab:$RecoverInterruptedLab
        # Explicit recovery applies only to the initial retained marker, not
        # to any later failure in this dispatcher lifetime.
        $RecoverInterruptedLab = $false
        Start-Sleep -Seconds 2
    }
} finally {
    try {
        if ($started) { & docker.exe @compose stop }
    } finally {
        foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$previous[$name],'Process') }
        if ($owned) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
        Pop-Location
    }
}

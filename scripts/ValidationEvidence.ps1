# Record local validation provenance; not a signature or a release approval.
# Call from the repository root, before building and before removing images.
function Get-QAForgeSourceIdentity {
    $sha = (& git.exe rev-parse --verify HEAD)
    if ($LASTEXITCODE -ne 0 -or $sha -cnotmatch '^[a-f0-9]{40}$') { throw 'Cannot determine validation source revision' }
    $status = @(& git.exe status --porcelain=v1 --untracked-files=normal)
    if ($LASTEXITCODE -ne 0) { throw 'Cannot determine validation working tree status' }
    $locks = [ordered]@{}
    foreach ($path in @('backend/requirements-linux-py313-hashes.lock','backend/requirements-m1-linux-py313.lock','frontend/package-lock.json','infra/export-dependencies/package-lock.json','infra/Dockerfile.m0','infra/Dockerfile.m1-api','compose.m1.yaml')) {
        $locks[$path] = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    # Never include paths from git status, credentials, Docker environment or host identity.
    return [ordered]@{commit=$sha; dirty=($status.Count -gt 0); inputs_sha256=$locks}
}

function New-QAForgeValidationEvidence([string]$Suite, [bool]$ColdBuild) {
    $dockerVersion = (& docker.exe version --format '{{.Server.Version}}')
    if ($LASTEXITCODE -ne 0 -or -not $dockerVersion) { throw 'Cannot determine Docker server version' }
    $composeVersion = (& docker.exe compose version --short)
    if ($LASTEXITCODE -ne 0 -or -not $composeVersion) { throw 'Cannot determine Compose version' }
    return [ordered]@{
        schema='qaforge-local-validation-v1'
        suite=$Suite
        cold_build_requested=$ColdBuild
        started_at_utc=[DateTime]::UtcNow.ToString('o')
        source_start=(Get-QAForgeSourceIdentity)
        powershell_version=$PSVersionTable.PSVersion.ToString()
        docker_server_version=$dockerVersion
        compose_version=$composeVersion
    }
}

function Get-QAForgeValidationImage([string]$Image) {
    $identity = (& docker.exe image inspect --format '{{.Id}}' $Image)
    if ($LASTEXITCODE -ne 0 -or $identity -cnotmatch '^sha256:[a-f0-9]{64}$') { throw 'Cannot determine validation image identity' }
    return $identity
}

function Get-QAForgeValidationServiceImage([string[]]$Compose, [string]$Service) {
    $containers = @(& docker.exe @Compose ps -q $Service)
    if ($LASTEXITCODE -ne 0 -or $containers.Count -ne 1 -or $containers[0] -cnotmatch '^[a-f0-9]{12,64}$') { throw 'Cannot determine validation service container' }
    $identity = (& docker.exe inspect --format '{{.Image}}' $containers[0])
    if ($LASTEXITCODE -ne 0 -or $identity -cnotmatch '^sha256:[a-f0-9]{64}$') { throw 'Cannot determine validation service image identity' }
    return $identity
}

function Save-QAForgeValidationEvidence($Evidence, [string]$Root, [int]$Checks, $Images) {
    $Evidence.source_end = Get-QAForgeSourceIdentity
    $same = $Evidence.source_start.commit -ceq $Evidence.source_end.commit
    foreach ($key in $Evidence.source_start.inputs_sha256.Keys) {
        if ($Evidence.source_start.inputs_sha256[$key] -cne $Evidence.source_end.inputs_sha256[$key]) { $same = $false }
    }
    $Evidence.clean_source_at_endpoints = ($same -and -not $Evidence.source_start.dirty -and -not $Evidence.source_end.dirty)
    $Evidence.images = $Images
    $Evidence.script_checks_passed = $Checks
    $Evidence.completed_checks_at_utc = [DateTime]::UtcNow.ToString('o')
    # This file records completed assertions before teardown. It does not certify
    # cleanup, an uncached native package snapshot, or an unchanged worktree between samples.
    $Evidence.cleanup_verified_by_manifest = $false
    $Evidence | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $Root 'validation-evidence.json') -Encoding UTF8
}

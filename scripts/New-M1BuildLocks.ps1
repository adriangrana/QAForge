# Explicit build-time candidate generation; does not modify tracked files.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
Push-Location -LiteralPath $repo
try {
    $platform = 'linux/amd64'
    $revision = & git.exe rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or ($revision -join '') -cnotmatch '^[a-f0-9]{40}$') {
        throw 'Cannot identify source commit'
    }
    $dirty = & git.exe status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0 -or ($dirty -join '').Trim()) {
        throw 'Commit or discard tracked changes before generating lock candidates'
    }

    function Resolve-Base([string]$Tag) {
        # Inspect the registry manifest without repointing the existing local
        # mutable image tags used by the normal QAForge workspace.
        $lines = & docker.exe buildx imagetools inspect $Tag
        if ($LASTEXITCODE -ne 0) { throw "Cannot resolve registry manifest for $Tag" }
        $digests = @()
        foreach ($line in $lines) {
            if ($line -cmatch '^Digest:\s+(sha256:[a-f0-9]{64})\s*$') {
                $digests += $Matches[1]
            }
        }
        if ($digests.Count -ne 1) { throw "Ambiguous or missing registry digest for $Tag" }
        return "$Tag@$($digests[0])"
    }
    $python = Resolve-Base 'docker.io/library/python:3.13-slim'
    $node = Resolve-Base 'docker.io/library/node:22-bookworm-slim'
    $postgres = Resolve-Base 'docker.io/library/postgres:17'
    $folder = 'm1-lock-candidates-' + [guid]::NewGuid().ToString('N').Substring(0,8)
    $root = Join-Path $repo "artifacts/$folder"
    if ($root.Contains(',')) { throw 'BuildKit local output path cannot contain a comma' }
    New-Item -ItemType Directory -Path $root | Out-Null
    Write-Host "Resolving and verifying dependency candidates for $platform"
    & docker.exe buildx build --platform $platform --no-cache --file infra/Dockerfile.lock-candidates --build-arg "PYTHON_BASE=$python" --build-arg "NODE_BASE=$node" --output "type=local,dest=$root" .
    if ($LASTEXITCODE -ne 0) { throw 'Lock candidate build or installation verification failed' }
    $files = @(
        'backend/requirements-linux-py313-hashes.lock',
        'backend/requirements-m1-linux-py313.lock',
        'frontend/package-lock.json',
        'infra/export-dependencies/package-lock.json'
    )
    $manifest = [ordered]@{
        schema='qaforge-build-lock-candidates-v1'
        source_commit=($revision -join '')
        platform=$platform
        resolved_utc=[DateTime]::UtcNow.ToString('o')
        bases=[ordered]@{python=$python;node=$node;postgres=$postgres}
        files=@()
    }
    foreach ($relative in $files) {
        $path = Join-Path $root $relative
        $info = Get-Item -LiteralPath $path
        if ($info.Length -le 0 -or $info.Length -gt 2097152) {
            throw "Unexpected candidate lock size: $relative"
        }
        $manifest.files += [ordered]@{
            path=$relative
            bytes=$info.Length
            sha256=(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
        }
    }
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $root 'manifest.json') -Encoding UTF8
    $archive = "$root.zip"
    Compress-Archive -Path (Join-Path $root '*') -DestinationPath $archive
    Write-Host "Build lock candidates verified: $archive"
    Write-Host 'No tracked files or runtime images changed. Review candidates before adoption.'
}
finally {
    Pop-Location
}

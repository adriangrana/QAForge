# Trusted local upgrade checks. Never change a database or print credentials.
. (Join-Path $PSScriptRoot 'BackupSupport.ps1')

function Get-QAForgeCleanCommit {
    $commit = ((& git rev-parse HEAD) -join '').Trim()
    if ($LASTEXITCODE -ne 0 -or $commit -cnotmatch '^[a-f0-9]{40}$') { throw 'Cannot determine checkout identity' }
    $dirty = @(& git status --porcelain)
    if ($LASTEXITCODE -ne 0 -or $dirty.Count -ne 0) { throw 'Upgrade requires a clean checkout' }
    return $commit
}

function Get-QAForgeCodeSchema {
    $versions = @(Get-ChildItem -LiteralPath 'backend/qaforge/migrations' -Filter '*.sql' -File |
        ForEach-Object { if ($_.Name -cnotmatch '^[0-9]{3}_') { throw 'Unexpected migration filename' }; [int]$_.Name.Substring(0,3) } |
        Sort-Object)
    if ($versions.Count -eq 0 -or ($versions -join ',') -cne ((1..$versions.Count) -join ',')) {
        throw 'Migration files are not contiguous'
    }
    return $versions.Count
}

function Read-QAForgeUpgradeBackup([string]$Folder) {
    $root = (Get-Item -LiteralPath $Folder -ErrorAction Stop).FullName
    $manifest = Get-Content -Raw -LiteralPath (Join-Path $root 'manifest.json') | ConvertFrom-Json
    if ($manifest.project -cne 'qaforge-m1-local' -or $manifest.schema -cne 'qaforge-m2-backup-v3' -or
        $manifest.archive -cne 'database.dump' -or $manifest.postgres_image_id -cnotmatch '^sha256:[a-f0-9]{64}$' -or
        $manifest.sha256 -cnotmatch '^[a-f0-9]{64}$') { throw 'Expected a local schema-11 backup' }
    $archive = Join-Path $root 'database.dump'
    if ((Get-Item -LiteralPath $archive).Length -ne $manifest.bytes -or
        (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ine $manifest.sha256) { throw 'Backup archive integrity mismatch' }
    $null = Get-QAForgeFingerprintJson $manifest.tables 11
    return [pscustomobject]@{root=$root;archive=$archive;manifest=$manifest}
}

function Assert-QAForgeLocalUpgrade([string]$Container,[string]$Folder,[int]$From,[int]$To) {
    if ($From -ne 11 -or $To -ne 20 -or -not $Folder) {
        throw 'Persistent schema upgrade refused: this checkpoint supports only an explicitly rehearsed schema 11 -> 20 upgrade'
    }
    $backup = Read-QAForgeUpgradeBackup $Folder
    $commit = Get-QAForgeCleanCommit
    $proof = Get-Content -Raw -LiteralPath (Join-Path $backup.root 'upgrade-verification.json') | ConvertFrom-Json
    if ($proof.schema -cne 'qaforge-local-upgrade-v1' -or $proof.verified -isnot [bool] -or -not $proof.verified -or
        $proof.container_removed -isnot [bool] -or -not $proof.container_removed -or
        $proof.archive_sha256 -cne $backup.manifest.sha256 -or $proof.commit -cne $commit -or
        $proof.from_schema -ne $From -or $proof.to_schema -ne $To) { throw 'Exact checkout and backup rehearsal required' }
    if ((Get-QAForgeFingerprintJson $proof.original_tables $From) -cne (Get-QAForgeFingerprintJson $backup.manifest.tables $From)) { throw "Rehearsal original fingerprint mismatch" }
    $null = Get-QAForgeFingerprintJson $proof.upgraded_tables $To
    $current = @(Get-QAForgeDatabaseFingerprint $Container $From)
    if ((Get-QAForgeFingerprintJson $current $From) -cne (Get-QAForgeFingerprintJson $backup.manifest.tables $From)) {
        throw 'Persistent database changed since backup; create and rehearse a new backup'
    }
    Write-Host "Verified backup and exact migration rehearsal: schema $From -> $To"
    return $proof
}

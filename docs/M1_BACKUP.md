# M1 logical backup and restore verification

This workflow operates on the fixed-fixture PostgreSQL database. The backup is not an export for public sharing. It contains complete persisted project/report/job/evidence data. Store the folder in a private location and copy it to a separate protected drive for disaster recovery.

## Prerequisites

Drain the queue and reconcile any expired leases; finish or cancel active jobs. Stop the foreground dispatcher and all old dispatchers. Stop the API, but leave the database running. No other local writer may change the database during the backup. Use PowerShell from the repository root with the usual Compose project configuration. If Start-M1.ps1 was stopped with Ctrl+C, it also stopped PostgreSQL, so start only the DB. Do not start a dispatcher while maintaining this workspace.

For the existing local workspace, the following loads its local credentials into environment variables without printing them:

```powershell
$config = Get-Content -Raw -LiteralPath .\artifacts\m1-local\local-config.json | ConvertFrom-Json
$env:QAFORGE_DB_PASSWORD = $config.db_password
$env:QAFORGE_API_TOKEN = $config.api_token
$env:QAFORGE_API_PORT = '18080'
docker compose -f compose.m1.yaml -p qaforge-m1-local stop api
docker compose -f compose.m1.yaml -p qaforge-m1-local up -d --wait db
```

Use the currently compatible source database image/configuration; before changing the pinned image of an existing workspace, back up using its currently working image and Compose definition. Do not blindly start a different PostgreSQL major version over an existing volume.

## Create and verify

```powershell
$backup = .\scripts\Backup-M1.ps1 -Project qaforge-m1-local -BackupRoot .\artifacts\backups
$verified = .\scripts\Test-M1Backup.ps1 -Folder $backup.folder
$verified | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $backup.folder 'verification.json') -Encoding UTF8
```

A successful backup contains database.dump and manifest.json. The verification command checks the archive digest before starting a fresh network-isolated database, restores it transactionally, compares seven complete table fingerprints and migration versions, and removes only its disposable container and anonymous volume. It does not replace the source database. Preserve the archive and manifest together. A failed operation is not a verified backup, even if an incomplete archive exists.

Resume the normal workspace after maintenance. Clear the credentials from the maintenance shell or close it. Do not share the archive, local-config.json or credentials.

## Scope and limitations

Only the qaforge database is included; host files, unimported PNGs, local configuration, roles and global database settings are outside this dump. Preserve these independently and protect credentials. This tests logical restoration with the same locally available PostgreSQL image, not recovery of a permanent workspace, in-place restore, cross-version compatibility, an offsite copy or encrypted backup storage. No automatic backup scheduling or deletion. A matching SHA-256 does not authenticate an untrusted archive. Never restore archives from untrusted sources. For actual recovery, keep the original volume intact and plan restoration into a new workspace with verified image/schema compatibility before switching over. The verification command deliberately cannot target an existing database.


## Development branch schema 10 compatibility

On feature/m2-environments the logical backup manifest is qaforge-m2-backup-v2 for schema 10; it includes fixture_environments as an eighth table. The verifier recognizes both v9 qaforge-m1-backup-v1 and v10 qaforge-m2-backup-v2, validates exact supported schema and table set, compares all row hashes and restores only into a fresh isolated database. A v9 backup is verified as v9, never automatically migrated during verification. The existing persistent workspace must be backed up and verified while quiescent before any schema upgrade. Do not switch a persistent schema-10 volume back to M1 code expecting schema 9; use disposable test projects until acceptance. Actual v10 restore and existing-archive compatibility remain pending Windows/Docker execution.

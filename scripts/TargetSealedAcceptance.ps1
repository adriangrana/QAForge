# Native controlled acceptance: two different canonical public-address plans,
# no destination contact, real Linux namespace/ruleset and read-only ledger.
function Invoke-QAForgeTargetSealedAcceptance {
    param([string]$Project,[string]$Root,[string]$WorkerImage,[string]$Base,[hashtable]$Headers,[guid]$ProjectId)
    . "$PSScriptRoot/BoundedNative.ps1"
    . "$PSScriptRoot/TargetRecovery.ps1"
    . "$PSScriptRoot/TargetResourceJournal.ps1"
    $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
    $scope = "$Base/projects/$ProjectId/environments/$ProjectId/targets"
    $before = @(Docker @compose exec -T db psql -U qaforge -d qaforge -At -c 'SELECT to_jsonb(s) FROM target_read_sessions s ORDER BY id')
    $evidence = @()
    foreach ($variant in @('single','multi')) {
        $caseRoot = Join-Path $Root "sealed-$variant"
        New-Item -ItemType Directory -Path $caseRoot -ErrorAction Stop | Out-Null
        $paths = if ($variant -ceq 'single') { @('/','/catalog') } else { @('/docs','/support','/status') }
        $addresses = if ($variant -ceq 'single') { @('1.1.1.1') } else { @('8.8.8.8','9.9.9.9') }
        $body = @{origin="https://sealed-$variant.qaforge.example";paths=@($paths);max_requests=@($paths).Count;validity_hours=1}
        $h = @{Authorization=$Headers.Authorization;'Idempotency-Key'=[guid]::NewGuid().ToString()}
        $target = Invoke-RestMethod -Method Post -Uri $scope -Headers $h -ContentType 'application/json' -Body ($body | ConvertTo-Json -Compress) -TimeoutSec 10
        $approval = @{policy_sha256=$target.policy_sha256;confirm=$true} | ConvertTo-Json -Compress
        $target = Invoke-RestMethod -Method Post -Uri "$scope/$($target.id)/approve" -Headers $Headers -ContentType 'application/json' -Body $approval -TimeoutSec 10
        Check ($target.status -ceq 'approved' -and $target.execution_enabled -eq $false) "sealed $variant target approval remains inactive"
        $session = [guid]::NewGuid().ToString()
        $request = @{session_id=$session;project_id=$ProjectId.ToString();environment_id=$ProjectId.ToString();target_id=$target.id;
            policy_sha256=$target.policy_sha256;max_requests=@($paths).Count;seconds=20;addresses=@($addresses);start_path=$paths[0];max_pages=@($paths).Count;confirmed=$true}
        $prepared = Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_target_launch','prepare')) -InputText ($request | ConvertTo-Json -Compress)
        $lines = @(Write-QAForgeDockerOutput $prepared)
        if ($lines.Count -ne 2 -or $lines[1] -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid sealed test manifest' }
        $file = Join-Path $caseRoot 'controlled-launch-plan.json'
        [IO.File]::WriteAllText($file,[string]$lines[0],[Text.Encoding]::ASCII)
        $digest = [string]$lines[1]
        $journal = Join-Path $caseRoot 'controlled-resources.json'
        $bad = $false
        try { & "$PSScriptRoot/Invoke-M2SealedProvisioning.ps1" -Project $Project -Manifest $file -Digest ('0' * 64) -WorkerImage $WorkerImage -ConfirmSealed | Out-Null }
        catch { $bad = $_.Exception.Message -ceq 'Sealed manifest digest mismatch' }
        Check ($bad -and -not (Test-Path -LiteralPath $journal)) "sealed $variant mismatched digest denied before resources"
        $result = & "$PSScriptRoot/Invoke-M2SealedProvisioning.ps1" -Project $Project -Manifest $file -Digest $digest -WorkerImage $WorkerImage -ConfirmSealed -VerifyRoles
        Check ($result.kernel_verified -eq $true -and $result.network_sealed -eq $true -and $result.cleanup_verified -eq $true -and
            $result.session_claimed -eq $false -and $result.external_execution -eq $false -and
            $result.manifest_sha256 -ceq $digest -and ($result.addresses -join ',') -ceq (($addresses | Sort-Object) -join ',')) "sealed $variant real kernel policy independently verified with no destination traffic"
        $roleEvidence = $result.role_integration
        Check ($roleEvidence.schema -ceq 'qaforge-sealed-role-evidence-v1' -and
            $roleEvidence.manifest_sha256 -ceq $digest -and $roleEvidence.connector_namespace -ceq $result.namespace -and
            $roleEvidence.broker_namespace -cnotmatch '^$' -and $roleEvidence.browser_namespace -cnotmatch '^$' -and
            $roleEvidence.broker_namespace -cne $result.namespace -and $roleEvidence.browser_namespace -cne $result.namespace -and
            $roleEvidence.broker_namespace -cne $roleEvidence.browser_namespace -and
            $roleEvidence.connector_transport_denied -eq $true -and $roleEvidence.browser_reservation_denied -eq $true -and
            $roleEvidence.external_execution -eq $false -and $roleEvidence.kernel_policy_sha256 -ceq $result.kernel_policy_sha256) "sealed $variant real private role IPC denials and unchanged kernel policy"
        $spec = Read-QAForgeSplitResourceJournal -Path $journal -Project $Project -SessionId ([guid]$session) -Digest $digest -Profile static
        $roles = Get-QAForgeOwnedSplitContainers -Project $Project -SessionId ([guid]$session) -Digest $digest -Profile static
        $storage = Get-QAForgeOwnedSplitStorage $spec
        Check (-not $roles.ids.Count -and -not $storage.volumes.Count -and -not $storage.network_id) "sealed $variant exact resources absent after provisioning"
        $inspection = & "$PSScriptRoot/Reconcile-M2ControlledRun.ps1" -Journal $journal
        Check ($inspection.mode -ceq 'inspect' -and $inspection.containers -eq 0 -and $inspection.volumes -eq 0 -and -not $inspection.network_present) "sealed $variant retained journal independently inspectable"
        $evidence += $result
        # A separate root with the same manifest, after explicit revocation:
        # denial must occur before creating another journal or resource.
        $target = Invoke-RestMethod -Method Post -Uri "$scope/$($target.id)/revoke" -Headers $Headers -ContentType 'application/json' -Body $approval -TimeoutSec 10
        if ($target.status -cne 'revoked') { throw 'Expected revoked sealed approval' }
        $revokedRoot = Join-Path $Root "sealed-$variant-revoked"
        New-Item -ItemType Directory -Path $revokedRoot -ErrorAction Stop | Out-Null
        $revokedFile = Join-Path $revokedRoot 'controlled-launch-plan.json'
        Copy-Item -LiteralPath $file -Destination $revokedFile
        $denied = $false
        try { & "$PSScriptRoot/Invoke-M2SealedProvisioning.ps1" -Project $Project -Manifest $revokedFile -Digest $digest -WorkerImage $WorkerImage -ConfirmSealed | Out-Null }
        catch { $denied = $_.Exception.Message -ceq 'Docker command failed (exit 2)' }
        Check ($denied -and -not (Test-Path -LiteralPath (Join-Path $revokedRoot 'controlled-resources.json'))) "sealed $variant revoked live approval denied before provisioning"
    }
    $after = @(Docker @compose exec -T db psql -U qaforge -d qaforge -At -c 'SELECT to_jsonb(s) FROM target_read_sessions s ORDER BY id')
    Check ($before.Count -eq 0 -and $after.Count -eq 0 -and $evidence.Count -eq 2 -and
        $evidence[0].kernel_policy_sha256 -cne $evidence[1].kernel_policy_sha256) "different exact kernel address sets; no durable session or reservation created"
}

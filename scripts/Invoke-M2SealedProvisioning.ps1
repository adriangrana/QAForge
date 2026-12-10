# Trusted host provisioning of a real, disconnected kernel boundary.
# No production workspace, no external activation, no session claim.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Project,
    [Parameter(Mandatory=$true)][string]$Manifest,
    [Parameter(Mandatory=$true)][string]$Digest,
    [Parameter(Mandatory=$true)][string]$WorkerImage,
    [switch]$ConfirmSealed,
    [switch]$VerifyRoles
)
$ErrorActionPreference = 'Stop'
if (-not $ConfirmSealed -or $Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$' -or
    $Digest -cnotmatch '^[a-f0-9]{64}$') { throw 'Explicit disposable sealed provisioning required' }
. "$PSScriptRoot/BoundedNative.ps1"
. "$PSScriptRoot/TargetHostSupervisor.ps1"
. "$PSScriptRoot/TargetRecovery.ps1"
. "$PSScriptRoot/TargetResourceJournal.ps1"
function Docker { Invoke-QAForgeTopologyDocker -Arguments ([string[]]$args) }
function Read-SealedJson($Result) {
    $lines = @(Write-QAForgeDockerOutput $Result)
    if ($lines.Count -ne 1) { throw 'Expected one sealed evidence record' }
    $lines[0] | ConvertFrom-Json
}
$item = Get-Item -LiteralPath $Manifest -ErrorAction Stop
if ($item.PSIsContainer -or $item.Name -cne 'controlled-launch-plan.json' -or
    $item.Length -lt 1 -or $item.Length -gt 65536 -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'Invalid sealed launch manifest file'
}
if ((Get-FileHash -LiteralPath $item.FullName -Algorithm SHA256).Hash.ToLowerInvariant() -cne $Digest) {
    throw 'Sealed manifest digest mismatch'
}
$root = $item.DirectoryName
$raw = Get-Content -Raw -Encoding ASCII -LiteralPath $item.FullName
$plan = $raw | ConvertFrom-Json
$sessionId = [guid]$plan.session_id
if ($sessionId -eq [guid]::Empty -or $sessionId.ToString() -cne $plan.session_id) { throw 'Invalid sealed session identity' }
$spec = Get-QAForgeSplitResourceSpec -Project $Project -SessionId $sessionId -Digest $Digest -Profile static
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
Push-Location -LiteralPath $repo
try {
    Invoke-QAForgeControlledSupervisor -Project $Project -Operation {
        # The DB preflight is read-only and uses the exact disposable API,
        # not a browser-supplied database, hostname or Docker command.
        $compose = @('compose','-f','compose.m1.yaml','-p',$Project)
        $api = @((Docker @compose ps --status running -q api) | Where-Object { $_ })
        if ($api.Count -ne 1 -or $api[0] -cnotmatch '^[a-f0-9]{64}$') { throw 'Expected exact disposable API' }
        $apiId = $api[0]
        $apiInfo = @(((Docker inspect $apiId) -join "`n" | ConvertFrom-Json))[0]
        if ($apiInfo.Id -cne $apiId -or $apiInfo.Config.Labels.'com.docker.compose.project' -cne $Project -or
            $apiInfo.Config.Labels.'com.docker.compose.service' -cne 'api' -or -not $apiInfo.State.Running) {
            throw 'Conflicting disposable API identity'
        }
        $image = @(((Docker image inspect $WorkerImage) -join "`n" | ConvertFrom-Json))
        if ($image.Count -ne 1 -or $image[0].Id -cnotmatch '^sha256:[a-f0-9]{64}$' -or
            $image[0].Os -cne 'linux' -or $image[0].Architecture -cne 'amd64') { throw 'Expected one local Linux amd64 worker image' }
        $imageId = $image[0].Id
        $preflightArgs = @('exec','-i',$apiId,'python','-m','qaforge.m2_target_launch','check',$Digest)
        Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments $preflightArgs -InputText $raw) | Out-Host
        $review = Read-SealedJson (Invoke-QAForgeBoundedDocker -Arguments @('exec','-i',$apiId,'python','-m','qaforge.m2_target_launch','review-provisioning',$Digest) -InputText $raw)
        if ($review.manifest_sha256 -cne $Digest -or $review.session_id -cne $spec.session -or
            $review.external_execution -ne $false -or $review.kernel_verified -ne $false -or
            $review.firewall_sha256 -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid sealed review identity' }
        $journal = $null
        $uncertain = $false
        $evidence = $null
        try {
            $journal = New-QAForgeSplitResourceJournal -Root $root -Project $Project -SessionId $sessionId -Digest $Digest -Profile static
            $labels = $spec.labels
            $common = @('--pull','never','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','32','--memory','128m','-e','PYTHONPATH=/app/backend') + $labels
            $holder = ((Docker run -d --name "$Project-split-holder" @common --network none --user 10001:10001 $imageId python -m qaforge.target_sealed_runtime hold) -join '').Trim()
            if ($holder -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid sealed holder identity' }
            $namespace = ''
            $clock = [Diagnostics.Stopwatch]::StartNew()
            do {
                $logs = Invoke-QAForgeBoundedDocker -Arguments @('logs',$holder) -TimeoutSeconds 5
                if ($logs.exit_code -ne 0) { throw 'Cannot read sealed holder readiness' }
                $namespace = $logs.stdout.Trim()
                if ($namespace -cmatch '^net:\[\d+\]$') { break }
                if ($logs.stderr) { throw 'Sealed holder failed readiness' }
                Start-Sleep -Milliseconds 100
            } while ($clock.Elapsed.TotalSeconds -lt 10)
            if ($namespace -cnotmatch '^net:\[\d+\]$') { throw 'Sealed namespace readiness not established' }
            function Assert-Holder {
                $info = @(((Docker inspect $holder) -join "`n" | ConvertFrom-Json))[0]
                Assert-QAForgeSplitLabels $info.Config.Labels $spec
                if ($info.Id -cne $holder -or $info.Name -cne "/$Project-split-holder" -or $info.Image -cne $imageId -or
                    -not $info.State.Running -or $info.HostConfig.NetworkMode -cne 'none' -or $info.HostConfig.Privileged -ne $false -or
                    $info.HostConfig.ReadonlyRootfs -ne $true -or $info.Config.User -cne '10001:10001' -or
                    @($info.HostConfig.CapDrop | Where-Object { $_ -ceq 'ALL' }).Count -ne 1 -or
                    @($info.HostConfig.CapAdd | Where-Object { $_ }).Count -or
                    @($info.HostConfig.SecurityOpt | Where-Object { $_ -in @('no-new-privileges','no-new-privileges:true') }).Count -ne 1 -or
                    @($info.Mounts | Where-Object { $_ }).Count -or
                    @($info.NetworkSettings.Networks.PSObject.Properties | Where-Object Name -cne 'none').Count -or
                    @($info.HostConfig.PortBindings.PSObject.Properties | Where-Object { $_ }).Count) {
                    throw 'Unexpected sealed holder configuration'
                }
            }
            Assert-Holder
            $mounts = @{}
            foreach ($name in @('plan','connector','ipc')) {
                $volume = "$Project-split-$name"
                Docker volume create @labels $volume | Out-Null
                $mounts[$name] = "type=volume,source=$volume,target=/$name,volume-nocopy"
                Docker run --rm --name "$Project-split-init-$name" @common --network none --user 0:0 --cap-add CHOWN --mount $mounts[$name] $imageId python -m qaforge.target_sealed_runtime init-volume "/$name" | Out-Host
            }
            $stageArgs = @('run','--rm','-i','--name',"$Project-split-stage") + $common + @('--network','none','--user','10001:10001','--mount',$mounts.plan,$imageId,'python','-m','qaforge.target_runtime','stage',$Digest)
            Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments $stageArgs -InputText $raw -TimeoutSeconds 60) | Out-Host
            # Read back the immutable staged bytes as their unprivileged owner.
            # NET_ADMIN alone cannot traverse UID-10001 mode-0700 directories.
            $readbackArgs = @('run','--rm','--name',"$Project-split-stage") + $common + @('--network','none','--user','10001:10001','--mount',"$($mounts.plan),readonly",$imageId,'python','-m','qaforge.target_sealed_runtime','read-staged',$Digest)
            $readback = Invoke-QAForgeBoundedDocker -Arguments $readbackArgs -TimeoutSeconds 30
            if ($readback.exit_code -ne 0 -or $readback.stderr -or $readback.stdout -cne $raw) { throw 'Sealed staged manifest readback failed' }
            # Both privileged helpers receive the verified bytes via stdin;
            # neither mounts private storage nor gains DAC capabilities.
            # One ephemeral NET_ADMIN process installs. A different process
            # reads the complete live ruleset; both verify the exact namespace.
            $setup = @('run','--rm','-i','--name',"$Project-split-firewall") + $common + @('--network',"container:$holder",'--user','0:0','--cap-add','NET_ADMIN',$imageId,'python','-m','qaforge.target_sealed_runtime')
            $installResult = Invoke-QAForgeBoundedDocker -Arguments ($setup + @('install',$Digest,$namespace)) -InputText $readback.stdout -TimeoutSeconds 30
            $installResult | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath (Join-Path $root 'sealed-install-private.json') -Encoding UTF8
            if ($installResult.exit_code -ne 0) { throw 'Sealed kernel installation failed; see private install artifact' }
            $installed = Read-SealedJson $installResult
            if ($installed.manifest_sha256 -cne $Digest -or $installed.namespace -cne $namespace -or
                $installed.firewall_sha256 -cne $review.firewall_sha256 -or $installed.installed -ne $true -or
                $installed.kernel_verified -ne $false -or $installed.external_execution -ne $false) { throw 'Installation evidence mismatch' }
            $inspectResult = Invoke-QAForgeBoundedDocker -Arguments ($setup + @('inspect',$Digest,$namespace)) -InputText $readback.stdout -TimeoutSeconds 30
            $inspectResult | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath (Join-Path $root 'sealed-inspect-private.json') -Encoding UTF8
            if ($inspectResult.exit_code -ne 0) { throw 'Independent kernel inspection failed; see private inspect artifact' }
            $evidence = Read-SealedJson $inspectResult
            if ($evidence.schema -cne 'qaforge-sealed-kernel-evidence-v1' -or $evidence.session_id -cne $spec.session -or
                $evidence.manifest_sha256 -cne $Digest -or $evidence.namespace -cne $namespace -or
                $evidence.firewall_sha256 -cne $review.firewall_sha256 -or
                ($evidence.addresses -join ',') -cne ($review.addresses -join ',') -or
                $evidence.kernel_snapshot_sha256 -cnotmatch '^[a-f0-9]{64}$' -or $evidence.kernel_policy_sha256 -cnotmatch '^[a-f0-9]{64}$' -or
                $evidence.kernel_verified -ne $true -or $evidence.network_sealed -ne $true -or $evidence.external_execution -ne $false) {
                throw 'Independent kernel evidence mismatch'
            }
            $snapshot = [Convert]::FromBase64String([string]$evidence.kernel_snapshot_base64)
            if ($snapshot.Length -lt 1 -or $snapshot.Length -gt 65536) { throw 'Invalid bounded kernel snapshot' }
            $sha = [Security.Cryptography.SHA256]::Create()
            try { $snapshotDigest = [BitConverter]::ToString($sha.ComputeHash($snapshot)).Replace('-','').ToLowerInvariant() }
            finally { $sha.Dispose() }
            if ($snapshotDigest -cne $evidence.kernel_snapshot_sha256) { throw 'Kernel snapshot digest mismatch' }
            [IO.File]::WriteAllBytes((Join-Path $root 'sealed-kernel-ruleset.json'),$snapshot)
            $evidence.PSObject.Properties.Remove('kernel_snapshot_base64')
            Docker exec $holder python -m qaforge.target_sealed_runtime unprivileged $namespace | Out-Host
            Assert-Holder
            $roles = Get-QAForgeOwnedSplitContainers -Project $Project -SessionId $sessionId -Digest $Digest -Profile static
            $storage = Get-QAForgeOwnedSplitStorage $spec
            if ($roles.ids.Count -ne 1 -or $roles.ids[0] -cne $holder -or $storage.network_id -or
                $storage.volumes.Count -ne 3 -or @($storage.volumes | Where-Object { @("$Project-split-plan","$Project-split-ipc","$Project-split-connector") -cnotcontains $_ }).Count) {
                throw 'Unexpected sealed resource inventory'
            }
            # A separate explicit negative role integration gate, still no DB or IP access.
            if ($VerifyRoles) {
                . "$PSScriptRoot/TargetSealedRoles.ps1"
                $roleEvidence = Invoke-QAForgeSealedRoles -Project $Project -Holder $holder -Namespace $namespace -ImageId $imageId -Digest $Digest -Common $common -Mounts $mounts -Spec $spec
                $roleInventory = Get-QAForgeOwnedSplitContainers -Project $Project -SessionId $sessionId -Digest $Digest -Profile static
                if ($roleInventory.ids.Count -ne 4 -or $roleInventory.by_role.holder -cne $holder -or
                    $roleInventory.by_role.connector -cne $roleEvidence.connector_id -or
                    $roleInventory.by_role.broker -cne $roleEvidence.broker_id -or
                    $roleInventory.by_role.browser -cne $roleEvidence.browser_id) {
                    throw 'Unexpected sealed role inventory'
                }
                Assert-Holder
                $postResult = Invoke-QAForgeBoundedDocker -Arguments ($setup + @('inspect',$Digest,$namespace)) -InputText $readback.stdout -TimeoutSeconds 30
                $postResult | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath (Join-Path $root 'sealed-inspect-after-roles-private.json') -Encoding UTF8
                $post = Read-SealedJson $postResult
                if ($post.schema -cne 'qaforge-sealed-kernel-evidence-v1' -or $post.session_id -cne $spec.session -or
                    $post.manifest_sha256 -cne $Digest -or $post.namespace -cne $namespace -or
                    $post.firewall_sha256 -cne $evidence.firewall_sha256 -or $post.kernel_policy_sha256 -cne $evidence.kernel_policy_sha256 -or
                    ($post.addresses -join ',') -cne ($evidence.addresses -join ',') -or
                    $post.kernel_verified -ne $true -or $post.network_sealed -ne $true -or $post.external_execution -ne $false) {
                    throw 'Sealed kernel policy changed after role integration'
                }
                $postSnapshot = [Convert]::FromBase64String([string]$post.kernel_snapshot_base64)
                if ($postSnapshot.Length -lt 1 -or $postSnapshot.Length -gt 65536) { throw 'Invalid post-role kernel snapshot' }
                $postSha = [Security.Cryptography.SHA256]::Create()
                try { $postDigest = [BitConverter]::ToString($postSha.ComputeHash($postSnapshot)).Replace('-','').ToLowerInvariant() }
                finally { $postSha.Dispose() }
                if ($postDigest -cne $post.kernel_snapshot_sha256) { throw 'Post-role kernel snapshot digest mismatch' }
                [IO.File]::WriteAllBytes((Join-Path $root 'sealed-kernel-after-roles.json'),$postSnapshot)
                $roleEvidence | Add-Member -NotePropertyName kernel_policy_sha256 -NotePropertyValue $post.kernel_policy_sha256
                $evidence | Add-Member -NotePropertyName role_integration -NotePropertyValue $roleEvidence
            }
            # Check live approval again before returning evidence; no claim,
            # reservation or report import.
            Write-QAForgeDockerOutput (Invoke-QAForgeBoundedDocker -Arguments $preflightArgs -InputText $raw) | Out-Host
        } catch {
            if ($_.Exception.Message -match 'deadline exceeded|stdin write failed|output capture failed|exit code unavailable') {
                $uncertain = $true
                Write-Warning 'Uncertain daemon outcome; retained journal requires explicit reconciliation'
            }
            throw
        } finally {
            if ($journal -and -not $uncertain) {
                Remove-QAForgeJournaledSplitResources -Path $journal -Project $Project -SessionId $sessionId -Digest $Digest -Profile static
            }
        }
        if ($null -eq $evidence) { throw 'Missing verified sealed evidence' }
        $evidence | Add-Member -NotePropertyName worker_image -NotePropertyValue $imageId
        $evidence | Add-Member -NotePropertyName cleanup_verified -NotePropertyValue $true
        $evidence | Add-Member -NotePropertyName session_claimed -NotePropertyValue $false
        $evidence | Add-Member -NotePropertyName image_provenance_verified -NotePropertyValue $false
        $evidence | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $root 'sealed-provisioning-evidence.json') -Encoding UTF8
        $evidence
    }
} finally { Pop-Location }

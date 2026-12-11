# Run one focused suite; never represents full M1 acceptance.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('Fingerprint','Regression','Navigation','Isolation','Observation','Cyclic','Resources','FormPolicy','Exports','Backup','Dashboard','Environments','TargetPolicy','UIProbe','Targets','TargetReadiness','GatewayBridge','TargetPipeline','TargetEgress','TargetFirewall','TargetConnector','TargetTopology','TargetReports','TargetReportUI','TargetLaunch','TargetProvision','TargetLifecycle','TargetLifecycleBatch','TestLibrary','TestSuites','TestRegressions','ApiStatusContracts','ApiJsonContracts','ApiJsonJobs','ApiSavedContracts','ApiScalarAssertions','ApiTlsTransport','ApiJsonLaunch','ApiTlsReports','ApiJsonRecovery','TargetStaticRecovery','TargetHostRecovery','TargetLab','UxRemediation','TargetSealed','AuthFixture','AuthEnvironment')]
    [string]$Suite,
    [ValidateRange(1024,65535)][int]$Port = 18082,
    [switch]$ColdBuild,
    [string]$BatchResultPath
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
Push-Location -LiteralPath $repo
$clock = [Diagnostics.Stopwatch]::StartNew()
$project = 'qaforge-m1-focus-' + ([guid]::NewGuid().ToString('N').Substring(0,8))
$compose = @('compose','-f','compose.m1.yaml','-p',$project)
$root = Join-Path $repo "artifacts/$project"
$workerImage = "qaforge-focus:$project"
$imageBuilt = $false
$composeAttempted = $false
$jobId = $null
$jobIds = @()
$oldPassword = $env:QAFORGE_DB_PASSWORD
$oldToken = $env:QAFORGE_API_TOKEN
$oldPort = $env:QAFORGE_API_PORT
$checks = 0

function Check([bool]$condition, [string]$message) {
    if (-not $condition) { throw "FAIL: $message" }
    $script:checks++
    Write-Host "PASS: $message"
}
function Docker {
    & docker.exe @args
    if ($LASTEXITCODE -ne 0) { throw "Docker command failed (exit $LASTEXITCODE)" }
}

try {
    Write-Host "M1 focused validation: $Suite (not full milestone acceptance)"
    Write-Host "Disposable project: $project; artifacts: $root"
    if ($Suite -eq 'Fingerprint') {
        & ./scripts/Test-M1Fingerprint.ps1
        Check $true "host fingerprint parser"
    } else {
        New-Item -ItemType Directory -Path $root -Force | Out-Null
        . ./scripts/ValidationEvidence.ps1
        $validationEvidence = New-QAForgeValidationEvidence -Suite $Suite -ColdBuild ([bool]$ColdBuild)
        if ($Suite -in @('TargetLab','UxRemediation','TargetSealed')) {
            $syntax = & ./scripts/Test-PowerShellSyntax.ps1
            if ($syntax.status -cne 'passed' -or $syntax.parser_errors -ne 0 -or $syntax.files -lt 1) { throw 'Invalid syntax preflight' }
            $syntax | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $root 'syntax-preflight.json') -Encoding UTF8
            Check $true "native PowerShell syntax preflight ($($syntax.files) tracked files)"
        }
        $buildFlags = @('--platform','linux/amd64')
        if ($ColdBuild) { $buildFlags += '--no-cache' }
        $target = if ($Suite -eq 'Exports') { 'export-tests' } elseif ($Suite -in @('TargetFirewall','TargetTopology','TargetReports','TargetReportUI','TargetProvision','TargetLifecycle','TargetLifecycleBatch','ApiStatusContracts','ApiJsonLaunch','ApiTlsReports','ApiJsonRecovery','TargetStaticRecovery','TargetLab','UxRemediation','TargetSealed')) { 'firewall-tests' } else { 'runtime' }
        Docker build @buildFlags -f infra/Dockerfile.m0 --target $target -t $workerImage .
        $imageBuilt = $true
        if ($Suite -eq 'TargetHostRecovery') {
            . ./scripts/BoundedNativeAcceptance.ps1
            Invoke-QAForgeBoundedNativeAcceptance
            . ./scripts/TargetHostRecoveryAcceptance.ps1
            Invoke-QAForgeHostRecoveryAcceptance -Project $project -Root $root -WorkerImage $workerImage
        } elseif ($Suite -notin @('Backup','Dashboard','Environments','Targets','TargetReadiness','TargetPipeline','TargetTopology','TargetReports','TargetReportUI','TargetLaunch','TargetProvision','TargetLifecycle','TargetLifecycleBatch','TestLibrary','TestSuites','TestRegressions','ApiStatusContracts','ApiJsonJobs','ApiSavedContracts','ApiJsonLaunch','ApiTlsReports','ApiJsonRecovery','TargetStaticRecovery','TargetLab','UxRemediation','TargetSealed','AuthEnvironment')) {
            $testArgs = @('-q','-rP','-p','no:cacheprovider')
            switch ($Suite) {
                'Navigation' { $testArgs += 'backend/tests/http_browser_acceptance.py' }
                'Isolation' { $testArgs += 'backend/tests/isolated_acceptance.py' }
                'Observation' { $testArgs += 'backend/tests/observation_acceptance.py' }
                'Cyclic' { $testArgs += 'backend/tests/cyclic_acceptance.py' }
                'Resources' { $testArgs += 'backend/tests/resource_acceptance.py' }
                'FormPolicy' { $testArgs += 'backend/tests/forms_policy_acceptance.py' }
                'AuthFixture' { $testArgs += @('backend/tests/test_auth_fixture.py','backend/tests/auth_browser_acceptance.py','backend/tests/test_auth_plan.py') }
                'Exports' { $testArgs += 'backend/tests/export_acceptance.py' }
                'TargetPolicy' { $testArgs += @('backend/tests/test_target_scope.py','backend/tests/test_target_authorization.py','backend/tests/test_target_gateway.py','backend/tests/test_target_transport.py','backend/tests/test_target_tls.py','backend/tests/test_target_deadline.py','backend/tests/test_target_configuration.py','backend/tests/test_target_session.py','backend/tests/test_target_session_read.py') }
                'UIProbe' { $testArgs += @('backend/tests/test_ui_probe.py','backend/tests/ui_probe_acceptance.py') }
                'GatewayBridge' { $testArgs += @('backend/tests/test_target_bridge.py','backend/tests/target_bridge_acceptance.py') }
                'TargetEgress' { $testArgs += @('backend/tests/test_target_egress.py','backend/tests/test_target_bound_gateway.py') }
                'TargetFirewall' { $testArgs += @('backend/tests/test_target_firewall.py','backend/tests/test_target_kernel.py') }
                'TargetConnector' { $testArgs += @('backend/tests/test_target_connector.py','backend/tests/test_target_connector_gateway.py','backend/tests/test_target_session_read.py','backend/tests/test_target_bound_gateway.py') }
                'ApiJsonContracts' { $testArgs += 'backend/tests/test_api_json_contract.py' }
                'ApiScalarAssertions' { $testArgs += @('backend/tests/test_api_scalar_rules.py','backend/tests/test_api_json_contract.py','backend/tests/test_api_json_job.py','backend/tests/test_api_json_saved.py') }
                'ApiTlsTransport' { $testArgs += @('backend/tests/test_target_json_gateway.py','backend/tests/test_target_transport.py','backend/tests/test_target_connector.py','backend/tests/test_target_connector_gateway.py') }
                'Regression' { }
                default { throw 'Unknown focused engine suite' }
            }
            Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m $workerImage python -m pytest @testArgs | Tee-Object -FilePath (Join-Path $root 'focused-pytest.log')
            Check $true "$Suite pytest suite completed"
            if ($Suite -eq 'GatewayBridge') {
                . ./scripts/BridgeAcceptance.ps1
                Invoke-QAForgeBridgeAcceptance -Project $project -Root $root -WorkerImage $workerImage
            } elseif ($Suite -eq 'TargetEgress') {
                Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m --add-host resolver.example.com.:1.1.1.1 --add-host resolver-denied.example.com.:127.0.0.1 $workerImage python -m pytest -q -p no:cacheprovider backend/tests/target_egress_acceptance.py | Tee-Object -FilePath (Join-Path $root 'native-resolver.log')
                Check $true "native IPv4 resolver accepts only reviewed disposable hosts records with no external network"
            } elseif ($Suite -eq 'TargetFirewall') {
                . ./scripts/TargetFirewallAcceptance.ps1
                Invoke-QAForgeTargetFirewallAcceptance -Project $project -Root $root -WorkerImage $workerImage
            }
        } else {
            & ./scripts/Test-M1Fingerprint.ps1
            Check $true "host fingerprint parser"
            if ($Suite -eq 'TargetReadiness') {
                Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/test_target_scope.py backend/tests/test_target_authorization.py backend/tests/test_target_gateway.py backend/tests/test_target_transport.py backend/tests/test_target_tls.py backend/tests/test_target_deadline.py backend/tests/test_target_configuration.py backend/tests/test_target_session.py backend/tests/test_target_session_read.py | Tee-Object -FilePath (Join-Path $root 'target-policy.log')
                Check $true "TargetPolicy pytest suite completed"
            }
            $env:QAFORGE_DB_PASSWORD = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
            $env:QAFORGE_API_TOKEN = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
            $env:QAFORGE_API_PORT = [string]$Port
            $base = "http://127.0.0.1:$Port/api/v1"
            $headers = @{Authorization="Bearer $($env:QAFORGE_API_TOKEN)"}
            $composeAttempted = $true
            if ($ColdBuild) { Docker @compose build --no-cache api }
            Docker @compose up -d --build --wait
            $h = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
            $formProject = Invoke-RestMethod -Method Post -Uri "$base/projects" -Headers $h -ContentType 'application/json' -Body '{"name":"Focused backup fixture","scope_version":"http-demo-form-v1"}' -TimeoutSec 10
            Check ($formProject.scope.version -eq 'http-demo-form-v1' -and -not $formProject.scope.external_targets) "focused fixture project uses synthetic form scope"
            if ($Suite -eq 'AuthEnvironment') {
                . ./scripts/BoundedNative.ps1
                Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/test_auth_plan.py backend/tests/test_auth_fixture.py backend/tests/auth_browser_acceptance.py | Tee-Object -FilePath (Join-Path $root 'auth-unit-browser.log')
                Check $true "canonical scoped identities, HTTP role enforcement and existing authentication journey"
                $eh = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
                $environment = Invoke-RestMethod -Method Post -Uri "$base/projects/$($formProject.id)/environments" -Headers $eh -ContentType 'application/json' -Body '{"name":"Read only authentication fixture","scope_version":"http-demo-v1"}' -TimeoutSec 10
                $projectId = ([guid]$formProject.id).ToString()
                $readerId = ([guid]$environment.id).ToString()
                $denied = Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_auth_plan',$projectId,$readerId,'fixture:editor','confirm-synthetic'))
                if ($denied.exit_code -ne 2 -or $denied.stdout.Trim()) { throw 'Read-only environment accepted editor' }
                $missing = Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_auth_plan',$projectId,([guid]::NewGuid().ToString()),'fixture:reader','confirm-synthetic'))
                if ($missing.exit_code -ne 2 -or $missing.stdout.Trim()) { throw 'Missing environment accepted' }
                Check $true "trusted PostgreSQL scope lookup refuses editor in narrowed environment and missing identity"
                foreach ($item in @(@{role='reader';envId=$readerId;requests=8;mutate=$false},@{role='editor';envId=$projectId;requests=10;mutate=$true})) {
                    $identity = 'fixture:' + $item.role
                    $prepared = Invoke-QAForgeBoundedDocker -Arguments ($compose + @('exec','-T','api','python','-m','qaforge.m2_auth_plan',$projectId,$item.envId,$identity,'confirm-synthetic'))
                    $lines = @(Write-QAForgeDockerOutput $prepared)
                    if ($lines.Count -ne 2 -or $lines[1] -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid authentication plan output' }
                    $planFile = Join-Path $root "auth-$($item.role)-plan.json"
                    [IO.File]::WriteAllText($planFile,$lines[0],[Text.Encoding]::ASCII)
                    if ((Get-FileHash -LiteralPath $planFile -Algorithm SHA256).Hash.ToLowerInvariant() -cne $lines[1]) { throw 'Auth plan digest mismatch' }
                    $workerArgs = @('run','--rm','-i','--init','--network','none','--user','10001:10001','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','256','--memory','2g','--shm-size','512m',$workerImage,'python','-m','qaforge.auth_runner','scoped',$lines[1],$projectId,$item.envId)
                    $observed = Invoke-QAForgeBoundedDocker -Arguments $workerArgs -InputText $lines[0] -TimeoutSeconds 60
                    if ($observed.exit_code -ne 0 -or $observed.stderr.Length -ne 0 -or $observed.stdout.Length -gt 2048) { throw 'Scoped auth worker failed' }
                    $receipt = $observed.stdout | ConvertFrom-Json
                    if ($receipt.schema -cne 'qaforge-auth-fixture-v1' -or $receipt.project_id -cne $projectId -or
                        $receipt.environment_id -cne $item.envId -or $receipt.identity_ref -cne $identity -or
                        $receipt.plan_sha256 -cne $lines[1] -or $receipt.status -cne 'completed' -or
                        $receipt.requests -ne $item.requests -or $receipt.controlled_mutation -ne $item.mutate -or
                        $receipt.unauthenticated_denied -ne $true -or $receipt.authenticated_read -ne $true -or
                        $receipt.stale_session_denied -ne $true -or $receipt.seed_restored -ne $true -or
                        $receipt.external_execution -ne $false) { throw 'Scoped auth receipt mismatch' }
                    [IO.File]::WriteAllText((Join-Path $root "auth-$($item.role)-receipt.json"),$observed.stdout,[Text.Encoding]::ASCII)
                    Check $true "actual isolated $($item.role) Chromium journey matches exact environment and plan"
                }
            } elseif ($Suite -eq 'TargetSealed') {
                Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/test_target_kernel.py backend/tests/test_target_launch.py backend/tests/test_target_runtime.py | Tee-Object -FilePath (Join-Path $root 'sealed-kernel-unit.log')
                Check $true "exact full kernel ruleset inspection and manifest integrity tests"
                . ./scripts/TargetSealedAcceptance.ps1
                Invoke-QAForgeTargetSealedAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id
            } elseif ($Suite -in @('TargetLab','UxRemediation')) {
                Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/test_testlab.py | Tee-Object -FilePath (Join-Path $root 'testlab-http.log')
                Check $true "standalone fictional application HTTP contracts and write refusal"
                . ./scripts/TargetTopologyAcceptance.ps1
                foreach ($variant in @('clean','defective')) {
                    $labRoot = Join-Path $root "lab-$variant"
                    New-Item -ItemType Directory -Path $labRoot | Out-Null
                    $lh = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
                    $labProject = Invoke-RestMethod -Method Post -Uri "$base/projects" -Headers $lh -ContentType 'application/json' -Body (@{name="Northstar $variant";scope_version='http-demo-form-v1'} | ConvertTo-Json -Compress) -TimeoutSec 10
                    Invoke-QAForgeTargetTopologyAcceptance -Project $project -Root $labRoot -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $labProject.id -PersistReport -ManifestRun -LabProfile $variant
                }
                Check $true "both independent fictional application variants explored and persisted in isolated project scopes"
                # Actual dashboard queues two runs and revokes a third before claim.
                $storage = "$($project)_storage"
                $ui = 'backend/tests/lab_dashboard_ui_acceptance.py'
                Docker run --rm --init --network $storage --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $workerImage python -m pytest -q -p no:cacheprovider $ui -k queue_from_dashboard | Tee-Object -FilePath (Join-Path $root 'lab-dashboard-queue.log')
                Check $true "actual dashboard queued both lab variants, denied arbitrary URLs and revoked a queued run"
                $labEnv = @((Invoke-RestMethod -Uri "$base/projects/$($formProject.id)/environments" -Headers $headers -TimeoutSec 10).items | Where-Object name -ceq 'Northstar dashboard QA')[0]
                $labBase = "$base/projects/$($formProject.id)/environments/$($labEnv.id)/lab-runs"
                if (-not $labEnv -or $labEnv.id -eq $formProject.id) { throw 'Expected independent lab environment' }
                foreach ($i in 1..2) {
                    & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -LabWorkerImage $workerImage
                    if (Test-Path -LiteralPath (Join-Path $root 'lab-dispatch-active.json')) { throw 'Dashboard lab left a recovery marker' }
                }
                $launched = @((Invoke-RestMethod -Uri $labBase -Headers $headers -TimeoutSec 10).items)
                Check (@($launched | Where-Object status -ceq 'completed').Count -eq 2 -and @($launched | Where-Object status -ceq 'revoked').Count -eq 1) "same local dispatcher completed two scoped one-use lab requests"
                # Model a crash after a durable host intent, before any
                # provisioned resource or session. Explicit recovery must
                # revoke only this request and never launch it.
                $lh = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
                $pendingLab = Invoke-RestMethod -Method Post -Uri $labBase -Headers $lh -ContentType 'application/json' -Body '{"profile":"clean","confirm":true}' -TimeoutSec 10
                $resourceProject = 'qaforge-m1-focus-' + ([guid]$pendingLab.id).ToString('N').Substring(0,8)
                $activeMarker = Join-Path $root 'lab-dispatch-active.json'
                $intent = [ordered]@{schema='qaforge-lab-dispatch-v1';workspace_project=$project;request_id=$pendingLab.id;
                    project_id=$formProject.id;environment_id=$labEnv.id;resource_project=$resourceProject;
                    policy_sha256=$pendingLab.policy_sha256;profile='clean'}
                [IO.File]::WriteAllText($activeMarker,($intent | ConvertTo-Json -Compress),[Text.Encoding]::ASCII)
                & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -LabWorkerImage $workerImage
                $beforeRecovery = Invoke-RestMethod -Uri "$labBase/$($pendingLab.id)" -Headers $headers -TimeoutSec 10
                Check ((Test-Path -LiteralPath $activeMarker) -and $beforeRecovery.status -ceq 'queued' -and $null -eq $beforeRecovery.session_id) "retained host intent blocks blind redispatch"
                & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -LabWorkerImage $workerImage -RecoverInterruptedLab
                $afterRecovery = Invoke-RestMethod -Uri "$labBase/$($pendingLab.id)" -Headers $headers -TimeoutSec 10
                Check (-not (Test-Path -LiteralPath $activeMarker) -and $afterRecovery.status -ceq 'revoked' -and $null -eq $afterRecovery.session_id) "explicit recovery verifies absence and revokes unclaimed request without retry"
                Docker run --rm --init --network $storage --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $workerImage python -m pytest -q -p no:cacheprovider $ui -k results_from_dashboard | Tee-Object -FilePath (Join-Path $root 'lab-dashboard-results.log')
                Check $true "actual dashboard shows the two genuine scoped reports and no report for either revoked request"
                if ($Suite -eq 'UxRemediation') {
                    Docker run --rm --init --network $storage --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $workerImage python -m pytest -q -p no:cacheprovider backend/tests/ux_remediation_ui_acceptance.py | Tee-Object -FilePath (Join-Path $root 'ux-remediation-ui.log')
                    Check $true "UX remediation and review edge-case Playwright suite passed across 5 resolutions"
                }
                # Verify exact per-request resource absence independently of the
                # workspace prefix; this catches leaked split resources even
                # though the outer focused cleanup uses a different project.
                . ./scripts/TargetRecovery.ps1
                . ./scripts/TargetResourceJournal.ps1
                foreach ($request in $launched | Where-Object status -ceq 'completed') {
                    $resourceProject = 'qaforge-m1-focus-' + ([guid]$request.id).ToString('N').Substring(0,8)
                    $labRunRoot = Join-Path $root "lab-$($request.id)"
                    $planFile = Join-Path $labRunRoot 'controlled-launch-plan.json'
                    $digest = (Get-FileHash -LiteralPath $planFile -Algorithm SHA256).Hash.ToLowerInvariant()
                    $spec = Read-QAForgeSplitResourceJournal -Path (Join-Path $labRunRoot 'controlled-resources.json') -Project $resourceProject -SessionId ([guid]$request.id) -Digest $digest -Profile static
                    $roles = Get-QAForgeOwnedSplitContainers -Project $resourceProject -SessionId ([guid]$request.id) -Digest $digest -Profile static
                    $volumes = Get-QAForgeOwnedSplitStorage $spec
                    Check (-not $roles.ids.Count -and -not $volumes.volumes.Count -and -not $volumes.network_id) "dashboard lab exact resource absence independently verified"
                }
            } elseif ($Suite -eq 'TargetStaticRecovery') {
                . ./scripts/TargetTopologyAcceptance.ps1
                Invoke-QAForgeTargetTopologyAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -ManifestRun -RecoveryRun
            } elseif ($Suite -eq 'ApiJsonRecovery') {
                . ./scripts/TargetJsonTopologyAcceptance.ps1
                Invoke-QAForgeTargetJsonTopologyAcceptance -Project $project -Root $root -WorkerImage $workerImage -ProjectId $formProject.id -RecoveryRun
            } elseif ($Suite -eq 'ApiTlsReports') {
                Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/test_target_json_report.py | Tee-Object -FilePath (Join-Path $root 'tls-json-report-unit.log')
                Check $true "strict controlled TLS JSON observation evidence controls"
                . ./scripts/TargetJsonTopologyAcceptance.ps1
                Invoke-QAForgeTargetJsonTopologyAcceptance -Project $project -Root $root -WorkerImage $workerImage -ProjectId $formProject.id -PersistReport
                . ./scripts/ApiTlsReportsAcceptance.ps1
                Invoke-QAForgeApiTlsReportsAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id
            } elseif ($Suite -eq 'ApiJsonLaunch') {
                Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/test_target_json_launch.py backend/tests/test_target_json_gateway.py backend/tests/test_target_launch.py | Tee-Object -FilePath (Join-Path $root 'json-launch-unit.log')
                Check $true "canonical JSON launch, static manifest regression and TLS component controls"
                . ./scripts/TargetJsonTopologyAcceptance.ps1
                Invoke-QAForgeTargetJsonTopologyAcceptance -Project $project -Root $root -WorkerImage $workerImage -ProjectId $formProject.id
            } elseif ($Suite -eq 'ApiStatusContracts') {
                Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/test_api_status_contract.py | Tee-Object -FilePath (Join-Path $root 'api-status-unit.log')
                Check $true "offline OpenAPI status classification and bound evidence integrity controls"
                . ./scripts/TargetTopologyAcceptance.ps1
                Invoke-QAForgeTargetTopologyAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -PersistReport -ManifestRun
                $before = @(Docker @compose exec -T db psql -U qaforge -d qaforge -At -c "SELECT to_jsonb(s) FROM target_read_sessions s ORDER BY id")
                Docker run --rm --init --network "$($project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $workerImage python -m pytest -q -p no:cacheprovider backend/tests/api_status_ui_acceptance.py | Tee-Object -FilePath (Join-Path $root 'api-status-ui.log')
                Check $true "genuine saved TLS responses checked through scoped API and responsive dashboard"
                $after = @(Docker @compose exec -T db psql -U qaforge -d qaforge -At -c "SELECT to_jsonb(s) FROM target_read_sessions s ORDER BY id")
                Check ($before.Count -eq 1 -and ($before -join '') -ceq ($after -join '')) "offline contract checks do not change durable admission ledger"
            } elseif ($Suite -in @('TargetProvision','TargetLifecycle','TargetLifecycleBatch')) {
                if ($Suite -in @('TargetLifecycle','TargetLifecycleBatch')) {
                    $lifecycleTests = @('backend/tests/test_target_lifecycle.py','backend/tests/test_target_static_gateway.py','backend/tests/test_target_comparison.py','backend/tests/test_openapi_preview.py')
                    if ($Suite -eq 'TargetLifecycleBatch') { $lifecycleTests += 'backend/tests/test_target_runtime.py' }
                    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $workerImage python -m pytest -q -p no:cacheprovider @lifecycleTests | Tee-Object -FilePath (Join-Path $root 'target-lifecycle-unit.log')
                    Check $true "trusted write-once terminal decisions, socket lifecycle and supervisor accounting"
                } else {
                    Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/test_target_runtime.py | Tee-Object -FilePath (Join-Path $root 'manifest-runtime-unit.log')
                    Check $true "write-once canonical manifest staging controls"
                }
                . ./scripts/TargetTopologyAcceptance.ps1
                Invoke-QAForgeTargetTopologyAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -PersistReport -ManifestRun
                if ($Suite -eq 'TargetLifecycleBatch') {
                    $cancelRoot = Join-Path $root 'live-cancellation'
                    New-Item -ItemType Directory -Path $cancelRoot | Out-Null
                    Invoke-QAForgeTargetTopologyAcceptance -Project $project -Root $cancelRoot -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -ManifestRun -CancelRun
                    Check $true "live cancellation topology fully cleaned before disposable project teardown"
                    $recoveryRoot = Join-Path $root 'interrupted-recovery'
                    New-Item -ItemType Directory -Path $recoveryRoot -Force | Out-Null
                    Invoke-QAForgeTargetTopologyAcceptance -Project $project -Root $recoveryRoot -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -ManifestRun -RecoveryRun
                    Check $true "interrupted topology fully cleaned before disposable project teardown"
                    $comparisonRoot = Join-Path $root 'comparison-clean'
                    New-Item -ItemType Directory -Path $comparisonRoot -Force | Out-Null
                    Invoke-QAForgeTargetTopologyAcceptance -Project $project -Root $comparisonRoot -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -PersistReport -ManifestRun -ComparisonRun
                    $storage = "$($project)_storage"
                    Docker run --rm --init --network $storage --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $workerImage python -m pytest -q -p no:cacheprovider backend/tests/static_comparison_ui_acceptance.py backend/tests/openapi_preview_ui_acceptance.py | Tee-Object -FilePath (Join-Path $root 'static-comparison-ui.log')
                    Check $true "actual persisted Chromium reports compared through scoped API and responsive dashboard; offline OpenAPI preview scoped and minimized"

                    # A genuine fixture run supplies historical row material for
                    # the separate schema 9 -> 20 migration control.
                    $h = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
                    $body = @{mode='defective';project_id=$formProject.id} | ConvertTo-Json -Compress
                    $job = Invoke-RestMethod -Method Post -Uri "$base/jobs" -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
                    $jobId = ([guid]$job.id).ToString()
                    $jobIds += $jobId
                    & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
                    $detail = Invoke-RestMethod -Uri "$base/runs/$jobId" -Headers $headers -TimeoutSec 10
                    Check ($detail.project_id -eq $formProject.id -and @($detail.report.worker.findings).Count -eq 2) "genuine fixture history available for migration control"
                    Docker @compose exec -T db createdb -U qaforge qaforge_migration_control
                    try {
                        Get-Content -Raw -LiteralPath 'backend/tests/m2_migration_control.py' | & docker.exe @compose exec -T api python - $jobId
                        Check ($LASTEXITCODE -eq 0) "schema 9 through 20 migration preserves genuine history and legacy unbound report"
                    } finally { Docker @compose exec -T db dropdb -U qaforge qaforge_migration_control }
                    Docker @compose stop api
                    $backup = & ./scripts/Backup-M1.ps1 -Project $project -BackupRoot (Join-Path $root 'lifecycle-backup')
                    $manifest = Get-Content -Raw -LiteralPath (Join-Path $backup.folder 'manifest.json') | ConvertFrom-Json
                    $verified = & ./scripts/Test-M1Backup.ps1 -Folder $backup.folder
                    $verified | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $backup.folder 'verification.json') -Encoding UTF8
                    Check ($manifest.schema -eq 'qaforge-m2-backup-v12' -and @($manifest.tables).Count -eq 19 -and
                        ($manifest.tables | Where-Object name -eq 'target_read_sessions').rows -eq 4 -and
                        ($manifest.tables | Where-Object name -eq 'target_static_reports').rows -eq 2 -and
                        $verified.verified -and $verified.container_removed -and
                        $verified.schema_versions -eq '1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20') "schema 20 archive restores all terminal sessions and both genuine observation reports"
                    Docker @compose up -d --wait
                    $saved = Invoke-RestMethod -Uri "$base/projects/$($formProject.id)/environments/$($formProject.id)/static-reports" -Headers $headers -TimeoutSec 10
                    Check (@($saved.items).Count -eq 2) "source static reports survive API recreation after verified backup"
                }
            } elseif ($Suite -eq 'TargetLaunch') {
                Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/test_target_launch.py | Tee-Object -FilePath (Join-Path $root 'launch-plan-unit.log')
                Check $true "canonical launch manifest policy and integrity controls"
                $manifestLines = @(Get-Content -Raw -LiteralPath 'backend/tests/target_launch_control.py' | & docker.exe @compose exec -T api python - $formProject.id)
                if ($LASTEXITCODE -ne 0 -or $manifestLines.Count -ne 2 -or $manifestLines[1] -cnotmatch '^[a-f0-9]{64}$') { throw 'Trusted launch manifest DB control failed' }
                $manifestPath = Join-Path $root 'consumed-controlled-launch-plan.json'
                [IO.File]::WriteAllText($manifestPath,[string]$manifestLines[0],[Text.Encoding]::ASCII)
                $actualDigest = (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash.ToLowerInvariant()
                if ($actualDigest -cne $manifestLines[1]) { throw 'Persisted launch manifest digest mismatch' }
                [IO.File]::WriteAllText((Join-Path $root 'consumed-controlled-launch-plan.sha256'),$actualDigest,[Text.Encoding]::ASCII)
                Check $true "real PostgreSQL preflight is nonmutating; revoked, stale and duplicate launches denied; exactly one concurrent claim; persisted manifest digest matches"
            } elseif ($Suite -eq 'TargetReportUI') {
                . ./scripts/TargetTopologyAcceptance.ps1
                Invoke-QAForgeTargetTopologyAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -PersistReport -VerifyDashboard
            } elseif ($Suite -eq 'TargetReports') {
                Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 256m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/test_target_report.py | Tee-Object -FilePath (Join-Path $root 'static-report-unit.log')
                Check $true "static observation report validation"
                . ./scripts/TargetTopologyAcceptance.ps1
                Invoke-QAForgeTargetTopologyAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -PersistReport
            } elseif ($Suite -eq 'TargetTopology') {
                . ./scripts/TargetTopologyAcceptance.ps1
                Invoke-QAForgeTargetTopologyAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id
            } elseif ($Suite -eq 'TargetPipeline') {
                Docker run --rm --init --network none --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m $workerImage python -m pytest -q -p no:cacheprovider backend/tests/test_target_static_gateway.py backend/tests/test_target_static_transport.py backend/tests/test_target_pipeline.py backend/tests/test_target_static_explorer.py | Tee-Object -FilePath (Join-Path $root 'pipeline-unit.log')
                Check $true "static gateway, real local TLS and supervised deadline controls"
                . ./scripts/TargetPipelineAcceptance.ps1
                Invoke-QAForgeTargetPipelineAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id
            } else {
            $h = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
            $body = @{mode='defective';project_id=$formProject.id} | ConvertTo-Json -Compress
            $job = Invoke-RestMethod -Method Post -Uri "$base/jobs" -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
            $jobId = ([guid]$job.id).ToString()
            $jobIds += $jobId
            & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
            $state = Invoke-RestMethod -Uri "$base/jobs/$jobId" -Headers $headers -TimeoutSec 10
            $detail = Invoke-RestMethod -Uri "$base/runs/$jobId" -Headers $headers -TimeoutSec 10
            $cases = @($detail.report.worker.form_suite.cases)
            Check ($state.status -eq 'completed' -and $state.project_id -eq $formProject.id -and @($detail.report.worker.findings).Count -eq 2 -and $cases.Count -eq 6 -and @($cases | Where-Object classification -eq 'confirmed').Count -eq 1) "real completed form-enabled job with navigation and form defects"
            if ($Suite -eq 'ApiSavedContracts') {
                . ./scripts/ApiSavedContractsAcceptance.ps1
                Invoke-QAForgeApiSavedContractsAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -SourceRunId $jobId -RegisterJob { param($id) $script:jobIds += $id }
            } elseif ($Suite -eq 'ApiJsonJobs') {
                . ./scripts/ApiJsonJobsAcceptance.ps1
                Invoke-QAForgeApiJsonJobsAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -SourceRunId $jobId -RegisterJob { param($id) $script:jobIds += $id }
            } elseif ($Suite -eq 'TestRegressions') {
                . ./scripts/RegressionsAcceptance.ps1
                Invoke-QAForgeRegressionsAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -SourceRunId $jobId -RegisterJob { param($id) $script:jobIds += $id }
            } elseif ($Suite -eq 'TestSuites') {
                . ./scripts/TestSuitesAcceptance.ps1
                Invoke-QAForgeTestSuitesAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -SourceRunId $jobId -RegisterJob { param($id) $script:jobIds += $id }
            } elseif ($Suite -eq 'TestLibrary') {
                . ./scripts/TestLibraryAcceptance.ps1
                Invoke-QAForgeTestLibraryAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -ProjectId $formProject.id -SourceRunId $jobId -RegisterJob { param($id) $script:jobIds += $id }
            } elseif ($Suite -eq 'TargetReadiness') {
                . ./scripts/EnvironmentAcceptance.ps1
                Invoke-QAForgeEnvironmentAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -FormProjectId $formProject.id -SourceRunId $jobId -RegisterJob { param($id) $script:jobIds += $id }
                Docker run --rm --init --network "$($project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $workerImage python -m pytest -q -p no:cacheprovider backend/tests/target_configuration_acceptance.py | Tee-Object -FilePath (Join-Path $root 'target-configuration.log')
                Check $true "real target proposal and approval API/Chromium acceptance"
                . ./scripts/BackupAcceptance.ps1
                Invoke-M1BackupAcceptance -Project $project -Root $root -RunId $jobId -Base $base -Headers $headers
            } elseif ($Suite -eq 'Targets') {
                Docker run --rm --init --network "$($project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $workerImage python -m pytest -q -p no:cacheprovider backend/tests/target_configuration_acceptance.py | Tee-Object -FilePath (Join-Path $root 'focused-pytest.log')
                Check $true "real target proposal and approval API/Chromium acceptance"
            } elseif ($Suite -eq 'Backup') {
                . ./scripts/BackupAcceptance.ps1
                Invoke-M1BackupAcceptance -Project $project -Root $root -RunId $jobId -Base $base -Headers $headers
            } elseif ($Suite -eq 'Environments') {
                . ./scripts/EnvironmentAcceptance.ps1
                Invoke-QAForgeEnvironmentAcceptance -Project $project -Root $root -WorkerImage $workerImage -Base $base -Headers $headers -FormProjectId $formProject.id -SourceRunId $jobId -RegisterJob { param($id) $script:jobIds += $id }
            } else {
                $h = @{Authorization=$headers.Authorization; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
                $body = @{mode='clean';project_id=$formProject.id} | ConvertTo-Json -Compress
                $job = Invoke-RestMethod -Method Post -Uri "$base/jobs" -Headers $h -ContentType 'application/json' -Body $body -TimeoutSec 10
                $jobId = ([guid]$job.id).ToString()
                $jobIds += $jobId
                & ./scripts/Invoke-M1Worker.ps1 -Project $project -ArtifactRoot $root -WorkerImage $workerImage -WarningAction Stop
                $state = Invoke-RestMethod -Uri "$base/jobs/$jobId" -Headers $headers -TimeoutSec 10
                $detail = Invoke-RestMethod -Uri "$base/runs/$jobId" -Headers $headers -TimeoutSec 10
                $cases = @($detail.report.worker.form_suite.cases)
                Check ($state.status -eq 'completed' -and @($detail.report.worker.findings).Count -eq 0 -and $cases.Count -eq 6 -and @($cases | Where-Object classification -ne 'passed').Count -eq 0) "real completed clean form-enabled job"
                Docker run --rm --init --network "$($project)_storage" --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 --memory 2g --shm-size 512m -e QAFORGE_API_TOKEN -e QAFORGE_UI_TEST_URL=http://api:8000 $workerImage python -m pytest -q -p no:cacheprovider backend/tests/workspace_sections_acceptance.py | Tee-Object -FilePath (Join-Path $root 'focused-pytest.log')
                Check $true "real sidebar workspace browser acceptance"
            }
            }
        }
        $validationImages = [ordered]@{worker=(Get-QAForgeValidationImage $workerImage)}
        if ($composeAttempted) {
            $validationImages.api = Get-QAForgeValidationServiceImage -Compose $compose -Service api
            $validationImages.db = Get-QAForgeValidationServiceImage -Compose $compose -Service db
        }
        Save-QAForgeValidationEvidence -Evidence $validationEvidence -Root $root -Checks $checks -Images $validationImages
    }
}
finally {
    if ($composeAttempted) {
        foreach ($jobId in $jobIds) {
            # Only jobs created by this invocation, never arbitrary names.
            $left = & docker.exe ps -a --no-trunc --filter "name=^/qaforge-job-$jobId$" --format '{{.ID}}'
            if ($LASTEXITCODE -eq 0 -and ($left -join '').Trim()) {
                & docker.exe rm -f $left | Out-Null
            }
        }
    }
    try {
        if ($composeAttempted) { Docker @compose down -v | Out-Null }
        if ($imageBuilt) { Docker image rm $workerImage | Out-Null }
    } finally {
        $env:QAFORGE_DB_PASSWORD = $oldPassword
        $env:QAFORGE_API_TOKEN = $oldToken
        $env:QAFORGE_API_PORT = $oldPort
        Pop-Location
        $clock.Stop()
    }
}
# Written only after successful suite assertions and teardown. The parent batch
# verifies the independent evidence revision and this post-teardown record.
if ($BatchResultPath) {
    $left = @()
    foreach ($kind in @('ps','network','volume')) {
        $names = if ($kind -eq 'ps') { @(Docker ps -a --format '{{.Names}}') }
                 else { @(Docker $kind ls --format '{{.Name}}') }
        $left += @($names | Where-Object { $_ -clike "$project-*" -or $_ -clike "$($project)_*" })
    }
    foreach ($id in $jobIds) {
        $left += @((Docker ps -a --filter "name=^/qaforge-job-$id$" --format '{{.Names}}') | Where-Object { $_ })
    }
    if ($left.Count) { throw 'Disposable project resources remain after suite teardown' }
    Push-Location -LiteralPath $repo
    try { $source = Get-QAForgeSourceIdentity } finally { Pop-Location }
    $record = [ordered]@{suite=$Suite;project=$project;artifact_root=$root;checks=$checks;seconds=[math]::Round($clock.Elapsed.TotalSeconds,2);cleanup_verified=$true;source=$source}
    $record | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $BatchResultPath -Encoding UTF8
    Write-Host 'PASS: post-teardown batch record written'
}

Write-Host ("M1 focused {0}: {1} checks passed in {2} seconds. NOT full acceptance." -f $Suite,$checks,[math]::Round($clock.Elapsed.TotalSeconds,2))
if ($Suite -ne 'Fingerprint') { Write-Host "Reports retained at $root" }

# Read-only diagnostic of Docker-generated nftables objects in a fresh internal
# namespace. Never install, flush, delete or modify any rule; no target traffic.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
Push-Location -LiteralPath $repo
. "$PSScriptRoot/BoundedNative.ps1"
function Docker { Invoke-QAForgeTopologyDocker -Arguments ([string[]]$args) }
$project = 'qaforge-m1-focus-' + ([guid]::NewGuid().ToString('N').Substring(0,8))
$root = Join-Path $repo "artifacts/$project"
$tag = "qaforge-focus:$project"
$network = "$project-diagnostic-net"
$holder = $null
$networkId = $null
$imageBuilt = $false
try {
    New-Item -ItemType Directory -Path $root -ErrorAction Stop | Out-Null
    Write-Host "Diagnostic artifacts: $root"
    # The focused gate removes its image tag in finally. Reuse Docker build
    # cache to recreate the same firewall-tests stage, not a cold build.
    & docker.exe build --platform linux/amd64 -f infra/Dockerfile.m0 --target firewall-tests -t $tag .
    if ($LASTEXITCODE -ne 0) { throw 'Diagnostic image build failed' }
    $imageBuilt = $true
    $imageId = ((Docker image inspect --format '{{.Id}}' $tag) -join '').Trim()
    if ($imageId -cnotmatch '^sha256:[a-f0-9]{64}$') { throw 'Invalid diagnostic image identity' }
    $networkId = ((Docker network create --internal $network) -join '').Trim()
    if ($networkId -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid diagnostic network identity' }
    $netInfo = @(((Docker network inspect $networkId) -join "`n" | ConvertFrom-Json))[0]
    if ($netInfo.Id -cne $networkId -or $netInfo.Name -cne $network -or
        $netInfo.Internal -ne $true -or $netInfo.Driver -cne 'bridge') {
        throw 'Expected exact internal bridge network'
    }
    $holder = ((Docker run -d --name "$project-diagnostic-holder" --pull never --network $networkId --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges --pids-limit 32 --memory 128m --read-only $imageId python -c 'import time; time.sleep(60)') -join '').Trim()
    if ($holder -cnotmatch '^[a-f0-9]{64}$') { throw 'Invalid diagnostic holder identity' }
    $info = @(((Docker inspect $holder) -join "`n" | ConvertFrom-Json))[0]
    $attachments = @($info.NetworkSettings.Networks.PSObject.Properties)
    if ($info.Id -cne $holder -or -not $info.State.Running -or
        $attachments.Count -ne 1 -or $attachments[0].Value.NetworkID -cne $networkId) {
        throw 'Unexpected diagnostic namespace attachment'
    }
    $namespace = ((Docker exec $holder readlink /proc/self/ns/net) -join '').Trim()
    if ($namespace -cnotmatch '^net:\[\d+\]$') { throw 'Invalid diagnostic namespace identity' }
    $result = Invoke-QAForgeBoundedDocker -Arguments @('run','--rm','--pull','never','--network',"container:$holder",'--user','0:0','--cap-drop','ALL','--cap-add','NET_ADMIN','--security-opt','no-new-privileges','--pids-limit','32','--memory','128m','--read-only',$imageId,'python','-c','import os,subprocess,sys; assert os.readlink("/proc/self/ns/net")==sys.argv[1]; subprocess.run(["nft","-j","list","ruleset"],check=True,timeout=5)',$namespace) -TimeoutSeconds 20
    if ($result.exit_code -ne 0) { throw 'Diagnostic ruleset read failed' }
    if ($result.stdout.Length -lt 1 -or $result.stdout.Length -gt 65536) { throw 'Invalid diagnostic ruleset size' }
    $null = $result.stdout | ConvertFrom-Json
    [IO.File]::WriteAllText((Join-Path $root 'docker-initial-ruleset.json'),$result.stdout,[Text.Encoding]::ASCII)
    $result.stderr | Set-Content -LiteralPath (Join-Path $root 'docker-initial-ruleset-stderr.log') -Encoding UTF8
    Write-Host "Initial ruleset (namespace $namespace):"
    Write-Host $result.stdout
} finally {
    try {
        if ($holder -and $holder -cmatch '^[a-f0-9]{64}$') { Docker rm -f $holder | Out-Null }
    } finally {
        try {
            if ($networkId -and $networkId -cmatch '^[a-f0-9]{64}$') { Docker network rm $networkId | Out-Null }
        } finally {
            if ($imageBuilt) { Docker image rm $tag | Out-Null }
            Pop-Location
        }
    }
}

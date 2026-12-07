function Invoke-QAForgeBoundedNativeAcceptance {
    . ./scripts/BoundedNative.ps1
    $exe = (Get-Command powershell.exe -CommandType Application -ErrorAction Stop).Source
    $prefix = @('-NoProfile','-NonInteractive','-EncodedCommand')
    function Encode-Probe([string]$Script) { [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($Script)) }
    $command = '$ProgressPreference="SilentlyContinue"; [Console]::Out.WriteLine("stdout"); [Console]::Error.WriteLine("stderr"); exit 7'
    $result = Invoke-QAForgeBoundedNative -Executable $exe -Arguments ($prefix + @((Encode-Probe $command))) -TimeoutSeconds 10
    Check ($result.exit_code -eq 7 -and $result.stdout.Trim() -ceq 'stdout' -and $result.stderr.Trim() -ceq 'stderr') "native runner preserves stdout, stderr and nonzero exit"
    $text = '{"key":"value","path":"C:\\a b\\"}'
    $command = '$ProgressPreference="SilentlyContinue"; $s=[Console]::In.ReadToEnd(); [Console]::Out.Write($s); exit 0'
    $result = Invoke-QAForgeBoundedNative -Executable $exe -Arguments ($prefix + @((Encode-Probe $command))) -InputText $text -TimeoutSeconds 10
    Check ($result.exit_code -eq 0 -and $result.stdout -ceq $text) "native runner preserves input bytes for ASCII canonical manifests"
    Check ((ConvertTo-QAForgeWindowsArgument 'a b\') -ceq '"a b\\"' -and (ConvertTo-QAForgeWindowsArgument 'a"b') -ceq '"a\"b"') "Windows native argument quoting handles spaces, trailing slash and quotes"
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $timedOut = $false
    try {
        $null = Invoke-QAForgeBoundedNative -Executable $exe -Arguments ($prefix + @((Encode-Probe 'Start-Sleep -Seconds 30; exit 0'))) -TimeoutSeconds 2
    } catch {
        if ($_.Exception.Message -cne 'Native command deadline exceeded; daemon outcome unverified') { throw }
        $timedOut = $true
    }
    Check ($timedOut -and $clock.Elapsed.TotalSeconds -lt 10) "native runner fails closed on watchdog without reporting success"
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $timedOut = $false
    try {
        $null = Invoke-QAForgeBoundedNative -Executable $exe -Arguments ($prefix + @((Encode-Probe 'Start-Sleep -Seconds 30; exit 0'))) -InputText ('x' * 1048576) -TimeoutSeconds 2
    } catch {
        if ($_.Exception.Message -cne 'Native command deadline exceeded; daemon outcome unverified') { throw }
        $timedOut = $true
    }
    Check ($timedOut -and $clock.Elapsed.TotalSeconds -lt 10) "native watchdog covers a child that does not read a large stdin payload"
    $exe = (Get-Command docker.exe -CommandType Application -ErrorAction Stop).Source
    $result = Invoke-QAForgeBoundedNative -Executable $exe -Arguments @('version','--format','{{.Server.Version}}') -TimeoutSeconds 20
    Check ($result.exit_code -eq 0 -and $result.stdout.Trim().Length -gt 0) "bounded native runner reaches Docker daemon with quoted format"
}

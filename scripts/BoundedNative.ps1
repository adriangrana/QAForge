# Windows PowerShell 5.1 native process boundary. No shell expansion.
# A timed-out client does NOT imply its Docker daemon operation was cancelled.
function ConvertTo-QAForgeWindowsArgument {
    param([AllowEmptyString()][string]$Value)
    if ($Value -match '[\x00\r\n]') { throw 'Invalid native argument' }
    # CommandLineToArgvW-compatible quoting: escape backslashes preceding a quote,
    # and double trailing backslashes before the closing quote.
    $escaped = [regex]::Replace($Value, '(\\*)"', '$1$1\"')
    $escaped = [regex]::Replace($escaped, '(\\+)$', '$1$1')
    return '"' + $escaped + '"'
}

function Invoke-QAForgeBoundedNative {
    param([string]$Executable,[string[]]$Arguments,[ValidateRange(1,600)][int]$TimeoutSeconds=20,
          [AllowEmptyString()][string]$InputText='')
    if (-not [IO.Path]::IsPathRooted($Executable) -or -not (Test-Path -LiteralPath $Executable -PathType Leaf)) { throw 'Native executable must be an existing absolute file' }
    if ($InputText.Length -gt 2097152) { throw 'Native input exceeds bound' }
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = $Executable
    $start.Arguments = (($Arguments | ForEach-Object { ConvertTo-QAForgeWindowsArgument ([string]$_) }) -join ' ')
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardInput = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $start.StandardOutputEncoding = [Text.Encoding]::UTF8
    $start.StandardErrorEncoding = [Text.Encoding]::UTF8
    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $start
    $started = $false
    $clock = [Diagnostics.Stopwatch]::StartNew()
    try {
        $started = $process.Start()
        if (-not $started) { throw 'Native process did not start' }
        $null = $process.Handle
        # Drain both pipes concurrently. The writer is also asynchronous so a
        # process that never reads stdin cannot block the host watchdog.
        $outTask = $process.StandardOutput.ReadToEndAsync()
        $errTask = $process.StandardError.ReadToEndAsync()
        $pipe = $process.StandardInput.BaseStream
        $inputBytes = [Text.Encoding]::UTF8.GetBytes($InputText)
        $inTask = $null
        $closed = $false
        if ($inputBytes.Length -eq 0) { $pipe.Close(); $closed = $true }
        else { $inTask = $pipe.WriteAsync($inputBytes,0,$inputBytes.Length) }
        while ($true) {
            if ($clock.Elapsed.TotalSeconds -ge $TimeoutSeconds) {
                if (-not $process.HasExited) { $process.Kill(); $null = $process.WaitForExit(3000) }
                throw 'Native command deadline exceeded; daemon outcome unverified'
            }
            if (-not $closed -and $inTask.IsCompleted) {
                if ($inTask.IsFaulted -or $inTask.IsCanceled) { throw 'Native stdin write failed' }
                $pipe.Close()
                $closed = $true
            }
            if ($process.HasExited -and $outTask.IsCompleted -and $errTask.IsCompleted -and $closed) { break }
            Start-Sleep -Milliseconds 20
        }
        if ($outTask.IsFaulted -or $errTask.IsFaulted -or $outTask.IsCanceled -or $errTask.IsCanceled) { throw 'Native output capture failed' }
        $out = $outTask.Result
        $err = $errTask.Result
        if ($out.Length -gt 4194304 -or $err.Length -gt 4194304) { throw 'Native captured output exceeds bound' }
        $code = $process.ExitCode
        if ($null -eq $code) { throw 'Native exit code unavailable' }
        return [pscustomobject]@{exit_code=$code;stdout=$out;stderr=$err}
    } finally {
        if ($started -and -not $process.HasExited) {
            try { $process.Kill(); $null = $process.WaitForExit(3000) } catch { }
        }
        $process.Dispose()
    }
}

function Invoke-QAForgeBoundedDocker {
    param([string[]]$Arguments,[ValidateRange(1,600)][int]$TimeoutSeconds=20,
          [AllowEmptyString()][string]$InputText='')
    $exe = (Get-Command docker.exe -CommandType Application -ErrorAction Stop).Source
    Invoke-QAForgeBoundedNative -Executable $exe -Arguments $Arguments -TimeoutSeconds $TimeoutSeconds -InputText $InputText
}

function Write-QAForgeDockerOutput {
    param($Result)
    if ($Result.exit_code -ne 0) { throw "Docker command failed (exit $($Result.exit_code))" }
    if ($Result.stdout.Length) {
        $Result.stdout.TrimEnd([char[]]@([char]13,[char]10)) -split '\r?\n'
    }
}

# Trusted fixture command wrapper, not a general user-facing command endpoint.
# Attached fixture commands can legitimately wait for their own bounded process.
function Invoke-QAForgeTopologyDocker {
    param([string[]]$Arguments)
    if (-not $Arguments.Count) { throw 'Missing topology command' }
    $limit = if ($Arguments[0] -in @('run','wait','start')) { 120 } else { 20 }
    $result = Invoke-QAForgeBoundedDocker -Arguments $Arguments -TimeoutSeconds $limit
    if ($Arguments[0] -ceq 'logs') {
        if ($result.exit_code -ne 0) { throw "Docker logs failed (exit $($result.exit_code))" }
        $log = ($result.stdout + "`n" + $result.stderr).TrimEnd([char[]]@([char]13,[char]10))
        if ($log.Length) { $log -split '\r?\n' }
    } else { Write-QAForgeDockerOutput $result }
}

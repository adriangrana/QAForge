# Exclusive cooperative Windows host boundary for disposable split topologies.
# No external launch and no automatic restart of expired sessions.
function Invoke-QAForgeControlledSupervisor {
    param([string]$Project,[scriptblock]$Operation,[switch]$Recovery)
    if ($Project -cnotmatch '^qaforge-m1-(test|focus)-[a-f0-9]{8}$' -or $null -eq $Operation) {
        throw 'Invalid controlled supervisor request'
    }
    $mutex = [System.Threading.Mutex]::new($false,"Global\QAForge.M2.Controlled.$Project")
    $held = $false
    try {
        try { $held = $mutex.WaitOne(0) }
        catch [System.Threading.AbandonedMutexException] {
            $held = $true
            if (-not $Recovery) { throw 'Abandoned controlled supervisor; explicit recovery required' }
        }
        if (-not $held) { throw 'Controlled supervisor is already active' }
        & $Operation
    } finally {
        if ($held) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}

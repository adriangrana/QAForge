# Windows single-host dispatcher exclusion. Compose project names identify the
# local database/queue; the mutex must not depend on checkout or artifact paths.
function New-QAForgeDispatcherMutex([string]$Project) {
    if ($Project -cnotmatch '^[a-z0-9][a-z0-9_-]*$' -or $Project.Length -gt 100) {
        throw 'Invalid local Compose project name'
    }
    return [System.Threading.Mutex]::new($false, "Global\QAForge.M1.Dispatcher.$Project")
}

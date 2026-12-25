$perfPort = 8032
$perfBaseUrl = "http://127.0.0.1:$perfPort"
$perfState = Join-Path $runtime 'perf-uvicorn.json'
$perfStdout = Join-Path $runtime 'perf-uvicorn.stdout.log'
$perfStderr = Join-Path $runtime 'perf-uvicorn.stderr.log'

function Invoke-PerfPython {
    & $conda run --no-capture-output -n fastapi-perf python -m performance.experiment @args
    if ($LASTEXITCODE -ne 0) { throw "Performance command failed: $args (exit $LASTEXITCODE)." }
}

function Get-PerfApp {
    if (!(Test-Path -LiteralPath $perfState)) { return }
    $state = Get-Content -LiteralPath $perfState -Raw | ConvertFrom-Json
    $process = Get-Process -Id $state.pid -ErrorAction SilentlyContinue
    if ($process.Path -eq $python -and $process.StartTime.ToUniversalTime().Ticks -eq [long]$state.started_ticks) {
        return $process
    }
}

function Test-PerfApp {
    $app = Get-PerfApp
    if (!$app -or $app.Id -notin (Get-PortOwners $perfPort)) { return $false }
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri ($perfBaseUrl + '/api/v1/utils/health-check/') -TimeoutSec 3
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Start-PerfApp {
    $app = Start-Process -FilePath $python -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', $perfPort, '--no-access-log', '--workers', 1) `
        -WorkingDirectory $backend -WindowStyle Hidden -RedirectStandardOutput $perfStdout -RedirectStandardError $perfStderr -PassThru
    try {
        $state = @{ pid = $app.Id; started_ticks = [string]$app.StartTime.ToUniversalTime().Ticks }
        [IO.File]::WriteAllText($perfState, ($state | ConvertTo-Json))
        for ($attempt = 0; $attempt -lt 30; $attempt++) {
            if ($app.HasExited) { break }
            if (Test-PerfApp) { return }
            Start-Sleep -Seconds 1
        }
        throw "Performance uvicorn did not become ready. Check $perfStderr."
    } catch {
        if (!$app.HasExited) { Stop-Process -InputObject $app -ErrorAction SilentlyContinue }
        Remove-Item -LiteralPath $perfState -ErrorAction SilentlyContinue
        throw
    }
}

function Initialize-Perf {
    $app = Get-PerfApp
    if ($app) {
        if (!(Test-PerfApp)) { throw "Managed performance uvicorn is unhealthy. Check $perfStderr." }
    } elseif (Get-PortOwners $perfPort) {
        throw "Port $perfPort is already in use outside this script's control."
    }
    if (!(Test-QaPostgres)) {
        if (Get-PortOwners $postgresPort) { throw "Port $postgresPort already has a listener or PostgreSQL is unhealthy." }
        & (Join-Path $root 'scripts\qa-postgres.ps1') -LogPath (Join-Path $runtime 'postgresql.log')
        if (!(Test-QaPostgres)) { throw 'The local QA PostgreSQL instance did not become ready.' }
    }

    Invoke-PerfPython init-db
    $previousDsn = $env:DATABASE_URL
    $env:DATABASE_URL = 'postgresql+psycopg://postgres:qa-local-database@127.0.0.1:55432/app_perf'
    try {
        Push-Location $backend
        try {
            & $python -m alembic upgrade head
            if ($LASTEXITCODE -ne 0) { throw 'Performance Alembic upgrade failed.' }
        } finally {
            Pop-Location
        }
        Invoke-PerfPython seed
        $dependencies = & $python -m pip list --format=json | Out-String
        if ($LASTEXITCODE -ne 0) { throw 'Could not record backend packages.' }
        $version = & $python --version
        if ($LASTEXITCODE -ne 0) { throw 'Could not record backend Python version.' }
        $backendInfo = [ordered]@{
            conda_environment = $environment
            python = $version
            packages = @(foreach ($package in (ConvertFrom-Json -InputObject $dependencies)) {
                @{ name = $package.name; version = $package.version }
            })
            uvicorn_workers = 1
            uvicorn_access_log = $false
        }
        [IO.File]::WriteAllText((Join-Path $runtime 'perf-backend.json'), ($backendInfo | ConvertTo-Json -Depth 4))
        if (!$app) { Start-PerfApp }
        Write-Host "Performance service ready at $perfBaseUrl (database app_perf)."
    } finally {
        if ($null -eq $previousDsn) {
            Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
        } else {
            $env:DATABASE_URL = $previousDsn
        }
    }
}

function Invoke-PerfRun {
    if (!(Test-QaPostgres) -or !(Test-PerfApp)) { throw 'Run qa.ps1 perf -PerfStep prepare first.' }
    Invoke-PerfPython run
}

function Invoke-Perf {
    switch ($PerfStep) {
        'all' { Initialize-Perf; Invoke-PerfRun }
        'prepare' { Initialize-Perf }
        'run' { Invoke-PerfRun }
        'analyze' { Invoke-PerfPython analyze $PerfRunId }
        'audit' { Invoke-PerfPython audit $PerfRunId }
        'cleanup' { Invoke-PerfPython cleanup }
        'status' {
            if (!(Test-QaPostgres) -or !(Test-PerfApp)) { throw 'Performance service is unavailable.' }
            Write-Host "PostgreSQL is running. Performance service is ready at $perfBaseUrl."
        }
        'stop' {
            $app = Get-PerfApp
            if ($app) {
                Stop-Process -InputObject $app
                if (!$app.WaitForExit(10000)) { throw 'Timed out waiting for performance uvicorn to stop.' }
            }
            if (Test-Path -LiteralPath $perfState) { Remove-Item -LiteralPath $perfState }
            Write-Host 'Managed performance uvicorn is stopped.'
        }
    }
}

param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateSet('start', 'stop', 'status', 'regression', 'perf', 'triage')]
    [string]$Action,

    [switch]$Drill,

    [ValidateSet('all', 'prepare', 'run', 'analyze', 'audit', 'cleanup', 'status', 'stop')]
    [string]$PerfStep = 'all',

    [string]$PerfRunId,

    [ValidatePattern('^\d{8}T\d{9}-(local|ci)-[a-z0-9-]+$')]
    [string]$RunId
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$root = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $root '.qa-runtime'
$backend = Join-Path $root 'backend'
$environment = 'fastapi-qa314'
$appPort = 8031
$postgresPort = 55432
$baseUrl = "http://127.0.0.1:$appPort"
$postgresData = Join-Path $env:LOCALAPPDATA 'FastapiQa\pgdata18'
$appState = Join-Path $runtime 'uvicorn.json'
$appStdout = Join-Path $runtime 'uvicorn.stdout.log'
$appStderr = Join-Path $runtime 'uvicorn.stderr.log'
$allure = Join-Path $env:LOCALAPPDATA 'FastapiQa\tools\allure-2.34.1\bin\allure.bat'

function Get-PortOwners([int]$Port) {
    Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique
}

function Test-QaPostgres {
    $pidFile = Join-Path $postgresData 'postmaster.pid'
    if (!(Test-Path -LiteralPath $pidFile)) { return $false }
    $postmasterPid = (Get-Content -LiteralPath $pidFile -TotalCount 1) -as [int]
    if (!$postmasterPid -or $postmasterPid -notin (Get-PortOwners $postgresPort)) { return $false }
    $process = Get-Process -Id $postmasterPid -ErrorAction SilentlyContinue
    if ($process.Path -ne (Join-Path $env:CONDA_PREFIX 'Library\bin\postgres.exe')) { return $false }
    & pg_isready.exe -q -h 127.0.0.1 -p $postgresPort
    return $LASTEXITCODE -eq 0
}

function Get-QaAppProcess {
    if (!(Test-Path -LiteralPath $appState)) { return }
    $state = Get-Content -LiteralPath $appState -Raw | ConvertFrom-Json
    $process = Get-Process -Id $state.pid -ErrorAction SilentlyContinue
    if ($process.Path -eq $python -and $process.StartTime.ToUniversalTime().Ticks -eq [long]$state.started_ticks) {
        return $process
    }
}

function Test-AppHttp {
    try {
        foreach ($path in '/api/v1/utils/health-check/', '/docs', '/login') {
            $response = Invoke-WebRequest -UseBasicParsing -Uri ($baseUrl + $path) -Headers @{ Accept = 'text/html' } -TimeoutSec 3
            if ($response.StatusCode -ne 200) { return $false }
        }
        return $true
    } catch {
        return $false
    }
}

function Test-QaApp {
    $process = Get-QaAppProcess
    return ($process -and $process.Id -in (Get-PortOwners $appPort) -and (Test-AppHttp))
}

function Assert-LocalDatabase {
    Push-Location $backend
    try {
        @'
from app.core.config import settings

dsn = settings.DATABASE_URL
hosts = dsn.hosts()
if (
    len(hosts) != 1
    or hosts[0]["host"] != "127.0.0.1"
    or hosts[0]["port"] != 55432
    or dsn.path != "/fastapi_qa"
    or dsn.query
):
    raise SystemExit("DATABASE_URL must point to the local QA database at 127.0.0.1:55432/fastapi_qa.")
'@ | & $python -
        if ($LASTEXITCODE -ne 0) { throw 'Local QA database configuration check failed.' }
    } finally {
        Pop-Location
    }
}

function Start-QaServices {
    if (!(Test-Path -LiteralPath (Join-Path $backend 'app\frontend\index.html'))) {
        throw 'Build the frontend using README.md before starting QA services.'
    }
    if (!(Test-Path -LiteralPath (Join-Path $root '.env'))) {
        Copy-Item -LiteralPath (Join-Path $root '.env.example') -Destination (Join-Path $root '.env')
    }
    Assert-LocalDatabase

    $app = Get-QaAppProcess
    if ($app) {
        if (!(Test-QaApp)) { throw "Managed uvicorn is unhealthy. Check $appStderr." }
    } elseif (Get-PortOwners $appPort) {
        throw "Port $appPort already has a listener outside this script's control."
    }

    if (!(Test-QaPostgres)) {
        if (Get-PortOwners $postgresPort) { throw "Port $postgresPort already has a listener or PostgreSQL is unhealthy." }
        & (Join-Path $PSScriptRoot 'qa-postgres.ps1') -LogPath (Join-Path $runtime 'postgresql.log')
        if (!(Test-QaPostgres)) { throw 'The local QA PostgreSQL instance did not become ready.' }
    }
    if ($app) {
        Write-Output 'PostgreSQL and uvicorn are already running.'
        return
    }

    Push-Location $backend
    try {
        & $python -m alembic upgrade head
        if ($LASTEXITCODE -ne 0) { throw 'Alembic upgrade failed.' }
        & $python -m app.initial_data
        if ($LASTEXITCODE -ne 0) { throw 'Initial data setup failed.' }
    } finally {
        Pop-Location
    }

    $app = Start-Process -FilePath $python -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', $appPort) `
        -WorkingDirectory $backend -WindowStyle Hidden -RedirectStandardOutput $appStdout -RedirectStandardError $appStderr -PassThru
    try {
        $state = @{ pid = $app.Id; started_ticks = [string]$app.StartTime.ToUniversalTime().Ticks }
        [IO.File]::WriteAllText($appState, ($state | ConvertTo-Json))
        for ($attempt = 0; $attempt -lt 30; $attempt++) {
            if ($app.HasExited) { break }
            if ($app.Id -in (Get-PortOwners $appPort) -and (Test-AppHttp)) {
                Write-Output "PostgreSQL is ready on 127.0.0.1:$postgresPort. Uvicorn is ready at $baseUrl."
                return
            }
            Start-Sleep -Seconds 1
        }
        throw "Uvicorn failed to become ready. Check $appStderr."
    } catch {
        if (!$app.HasExited) { Stop-Process -InputObject $app -ErrorAction SilentlyContinue }
        Remove-Item -LiteralPath $appState -ErrorAction SilentlyContinue
        throw
    }
}

function Stop-QaServices {
    $app = Get-QaAppProcess
    if ($app) {
        Stop-Process -InputObject $app
        if (!$app.WaitForExit(10000)) { throw 'Timed out waiting for uvicorn to stop.' }
    }
    if (Test-Path -LiteralPath $appState) { Remove-Item -LiteralPath $appState }
    & (Join-Path $PSScriptRoot 'qa-postgres.ps1') -Stop
    Write-Output 'Local QA PostgreSQL and managed uvicorn are stopped.'
}

function Show-QaStatus {
    $postgresRunning = Test-QaPostgres
    $appRunning = Test-QaApp
    $postgresStatus = if ($postgresRunning) { 'running' } else { 'unavailable' }
    $appStatus = if ($appRunning) { 'running' } else { 'unavailable (managed uvicorn)' }
    Write-Host "PostgreSQL: $postgresStatus (127.0.0.1:$postgresPort)"
    Write-Host "Application: $appStatus ($baseUrl)"
    return [int](!$postgresRunning -or !$appRunning)
}

function Get-QaJUnitScope([string]$Directory, [string[]]$Suites) {
    foreach ($name in $Suites) {
        [xml]$report = [IO.File]::ReadAllText((Join-Path $Directory "$name.xml"))
        $cases = $report.SelectNodes('//testcase')
        if (!$cases.Count) { throw "No test cases in $name.xml." }
        $cases | ForEach-Object { "$name/$($_.classname)::$($_.name)" } | Sort-Object
    }
}

function Write-QaAllureReport([string]$RunPath, [System.Collections.IDictionary]$Meta) {
    $results = Join-Path $RunPath 'allure-results'
    $report = Join-Path $RunPath 'allure-report'
    $null = New-Item -ItemType Directory -Path $results -Force
    Copy-Item -LiteralPath (Join-Path $root 'qa_tests\allure_categories.json') -Destination (Join-Path $results 'categories.json')
    [IO.File]::WriteAllLines((Join-Path $results 'environment.properties'), [string[]]@(
        "Python=$($Meta.python_version)", "OS=$([Environment]::OSVersion.VersionString)",
        "BaseURL=$($Meta.base_url)", "Suite=$($Meta.suite)", "Conda=$environment"
    ))
    $executor = @{ name = 'Local PowerShell'; reportName = $Meta.run_id }
    [IO.File]::WriteAllText((Join-Path $results 'executor.json'), ($executor | ConvertTo-Json))

    if ($Meta.complete) {
        $suites = @($Meta.commands | ForEach-Object { $_.suite })
        $scope = Get-QaJUnitScope $RunPath $suites
        $previousRuns = Get-ChildItem -LiteralPath (Split-Path -Parent $RunPath) -Directory -Filter "*-local-$($Meta.suite)" |
            Where-Object { $_.Name -lt $Meta.run_id } | Sort-Object Name -Descending
        foreach ($previous in $previousRuns) {
            $history = Join-Path $previous.FullName 'allure-report\history'
            if (!(Test-Path -LiteralPath (Join-Path $history 'history-trend.json'))) { continue }
            try {
                $prior = Get-Content -LiteralPath (Join-Path $previous.FullName 'meta.json') -Raw | ConvertFrom-Json
                if (!$prior.complete -or $prior.run_id -ne $previous.Name -or $prior.environment -ne 'local' -or
                    $prior.suite -ne $Meta.suite -or $prior.pytest_config -ne $Meta.pytest_config -or
                    $prior.python_version -ne $Meta.python_version -or $prior.base_url -ne $Meta.base_url -or
                    $prior.conda_environment -ne $Meta.conda_environment -or
                    $prior.environment_variables.QA_MASK_SCREENSHOTS -ne $Meta.environment_variables.QA_MASK_SCREENSHOTS) { continue }
                $priorScope = Get-QaJUnitScope $previous.FullName $suites
            } catch {
                continue
            }
            if (Compare-Object -ReferenceObject $scope -DifferenceObject $priorScope -CaseSensitive) { continue }
            Copy-Item -LiteralPath $history -Destination (Join-Path $results 'history') -Recurse
            Write-Host "Allure history: $($previous.Name)"
            break
        }
    }

    & $allure generate $results --output $report | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Allure report generation failed with exit code $LASTEXITCODE." }
}

function Invoke-Regression {
    if (!(Test-QaPostgres) -or !(Test-QaApp)) { throw 'Run qa.ps1 start before running regression.' }
    if (!(Test-Path -LiteralPath $allure)) { throw "Allure 2.34.1 is missing at $allure. See README.md." }
    Assert-LocalDatabase
    $env:QA_BASE_URL = $baseUrl
    Remove-Item Env:QA_DATABASE_URL -ErrorAction SilentlyContinue
    $env:QA_RUN_TOKEN = [guid]::NewGuid().ToString('N')
    $env:QA_ENABLE_DRILL = if ($Drill) { '1' } else { '0' }

    $commit = & git rev-parse HEAD
    if ($LASTEXITCODE -ne 0) { throw 'Could not determine the Git commit.' }
    $changes = & git status --porcelain=v1
    if ($LASTEXITCODE -ne 0) { throw 'Could not determine the working tree status.' }
    $pythonVersion = & $python --version
    if ($LASTEXITCODE -ne 0) { throw 'Could not determine the Python version.' }
    $config = [IO.File]::ReadAllText((Join-Path $root 'pytest.ini')).Replace("`r`n", "`n")
    $hash = [Security.Cryptography.SHA256]::Create()
    try {
        $configHash = [BitConverter]::ToString($hash.ComputeHash([Text.Encoding]::UTF8.GetBytes($config))).Replace('-', '')
    } finally {
        $hash.Dispose()
    }
    $started = [DateTime]::UtcNow
    $suite = if ($Drill) { 'drill' } else { 'regression' }
    $uiMarker = if ($Drill) { 'drill' } else { 'ui' }
    $screenshotMode = if ($env:QA_MASK_SCREENSHOTS -eq '1') { 'off' } else { 'only-on-failure' }
    $runId = $started.ToString("yyyyMMdd'T'HHmmssfff", [Globalization.CultureInfo]::InvariantCulture) + "-local-$suite"
    $runDir = "artifacts/runs/$runId"
    $null = New-Item -ItemType Directory -Path 'artifacts/runs' -Force
    $null = New-Item -ItemType Directory -Path $runDir
    $runPath = Join-Path $root $runDir
    $allureOption = "--alluredir=$runDir/allure-results"
    $commands = @(
        if (!$Drill) {
            @{ suite = 'api'; arguments = @('-m', 'pytest', '-m', 'api', "--junitxml=$runDir/api.xml", $allureOption) }
        }
        @{ suite = 'ui'; arguments = @('-m', 'pytest', '-m', $uiMarker, '--browser', 'chromium', "--junitxml=$runDir/ui.xml",
            "--output=$runDir/playwright", '--tracing=retain-on-failure', "--screenshot=$screenshotMode", $allureOption) }
    )
    $meta = [ordered]@{
        run_id = $runId
        git_commit = $commit
        working_tree_dirty = [bool]$changes
        environment = 'local'
        suite = $suite
        conda_environment = $environment
        python_version = $pythonVersion
        base_url = $baseUrl
        pytest_config = $configHash
        environment_variables = @{
            QA_RUN_TOKEN = $env:QA_RUN_TOKEN
            QA_ENABLE_DRILL = $env:QA_ENABLE_DRILL
            QA_MASK_SCREENSHOTS = [int]($screenshotMode -eq 'off')
        }
        started_at = $started.ToString('o')
        finished_at = $null
        commands = @()
        residue_check = $null
        exit_code = 0
        complete = $false
    }
    Write-Host "Run: $runDir"
    foreach ($command in $commands) {
        $testArguments = $command.arguments
        Write-Host "python $($testArguments -join ' ')"
        $testExit = 1
        try {
            & $python @testArguments | Out-Host
            $testExit = $LASTEXITCODE
        } catch {
            [Console]::Error.WriteLine($_.Exception.Message)
        }
        $meta.commands += [ordered]@{
            suite = $command.suite
            command = "python $($testArguments -join ' ')"
            exit_code = $testExit
        }
        if ($meta.exit_code -eq 0) { $meta.exit_code = $testExit }
    }
    $meta.complete = @(foreach ($result in $meta.commands) {
        if ($result.exit_code -in 0, 1 -and (Test-Path -LiteralPath (Join-Path $runPath "$($result.suite).xml"))) {
            $result
        }
    }).Count -eq $commands.Count
    if (!$meta.complete -and $meta.exit_code -eq 0) {
        [Console]::Error.WriteLine('The run did not produce all required JUnit reports.')
        $meta.exit_code = 1
    }

    # Check the database after pytest has run its fixture finalizers, including on failures.
    $residueArguments = @('-m', 'qa_tests.residue', "$runDir/residue.json")
    $residueCommand = "python $($residueArguments -join ' ')"
    Write-Host $residueCommand
    $residueExit = 1
    try {
        & $python @residueArguments | Out-Host
        $residueExit = $LASTEXITCODE
    } catch {
        [Console]::Error.WriteLine($_.Exception.Message)
    }
    $meta.residue_check = @{ command = $residueCommand; exit_code = $residueExit }
    if ($meta.exit_code -eq 0) { $meta.exit_code = $residueExit }
    if (!(Test-Path -LiteralPath (Join-Path $runPath 'residue.json'))) {
        [Console]::Error.WriteLine('The run did not produce residue.json.')
        $meta.complete = $false
        if ($meta.exit_code -eq 0) { $meta.exit_code = 1 }
    }

    # Preserve the application log even when tests or the residue check fail.
    try {
        $null = New-Item -ItemType Directory -Path (Join-Path $runPath 'playwright') -Force
        $log = foreach ($stream in $appStdout, $appStderr) {
            "=== $(Split-Path -Leaf $stream) ==="
            Get-Content -LiteralPath $stream -Encoding UTF8
        }
        [IO.File]::WriteAllLines((Join-Path $runPath 'server.log'), [string[]]$log)
    } catch {
        [Console]::Error.WriteLine($_.Exception.Message)
        if ($meta.exit_code -eq 0) { $meta.exit_code = 1 }
        $meta.complete = $false
    }
    try {
        Write-QaAllureReport $runPath $meta
    } catch {
        [Console]::Error.WriteLine($_.Exception.Message)
        if ($meta.exit_code -eq 0) { $meta.exit_code = 1 }
    }
    $meta.finished_at = [DateTime]::UtcNow.ToString('o')
    try {
        [IO.File]::WriteAllText((Join-Path $runPath 'meta.json'), ($meta | ConvertTo-Json -Depth 5))
    } catch {
        [Console]::Error.WriteLine($_.Exception.Message)
        if ($meta.exit_code -eq 0) { $meta.exit_code = 1 }
    }
    return $meta.exit_code
}

if ($Drill -and $Action -ne 'regression') {
    [Console]::Error.WriteLine('-Drill is only supported with regression.')
    exit 1
}

if ($RunId -and $Action -ne 'triage') {
    [Console]::Error.WriteLine('-RunId is only supported with triage.')
    exit 1
}

$lock = $null
Push-Location $root
try {
    $conda = if ($env:CONDA_EXE) { $env:CONDA_EXE } else { (Get-Command conda.exe).Source }
    if ($Action -eq 'triage') {
        $triageArgs = @('scripts/qa_run_triage.py')
        if ($RunId) { $triageArgs += $RunId }
        & $conda run --no-capture-output -n qa-triage python @triageArgs
        exit $LASTEXITCODE
    }
    $activation = & $conda shell.powershell activate $environment | Out-String
    if ($LASTEXITCODE -ne 0) { throw "Could not activate Conda environment $environment." }
    Invoke-Expression $activation
    $python = Join-Path $env:CONDA_PREFIX 'python.exe'
    if ($Action -ne 'status') {
        $null = New-Item -ItemType Directory -Path $runtime -Force
        $lock = [IO.File]::Open((Join-Path $runtime 'operation.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
    }
    switch ($Action) {
        'start' { Start-QaServices }
        'stop' { Stop-QaServices }
        'status' { exit (Show-QaStatus) }
        'regression' { exit (Invoke-Regression) }
        'perf' {
            . (Join-Path $root 'performance\qa-perf.ps1')
            Invoke-Perf
        }
    }
    exit 0
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
} finally {
    if ($lock) { $lock.Dispose() }
    Pop-Location
}

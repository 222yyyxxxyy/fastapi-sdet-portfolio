param(
    [switch]$Stop,
    [string]$LogPath
)

$ErrorActionPreference = 'Stop'
$runtime = Join-Path $env:LOCALAPPDATA 'FastapiQa'
$data = Join-Path $runtime 'pgdata18'
$versionFile = Join-Path $data 'PG_VERSION'

function Invoke-PostgresCommand {
    param([scriptblock]$Command)
    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "PostgreSQL command failed with exit code $LASTEXITCODE"
    }
}

if ($Stop) {
    if (Test-Path -LiteralPath $versionFile) {
        pg_ctl status -D $data *> $null
        if ($LASTEXITCODE -eq 0) {
            Invoke-PostgresCommand { pg_ctl stop -D $data -m fast -w }
        }
    }
    return
}

New-Item -ItemType Directory -Path $runtime -Force | Out-Null
if (!(Test-Path -LiteralPath $versionFile)) {
    $passwordFile = Join-Path $runtime "initdb-$([guid]::NewGuid().ToString('N')).txt"
    try {
        Set-Content -LiteralPath $passwordFile -Encoding ascii 'qa-local-database'
        Invoke-PostgresCommand {
            initdb -D $data -U postgres --locale=C -E UTF8 -A scram-sha-256 "--pwfile=$passwordFile"
        }
    } finally {
        if (Test-Path -LiteralPath $passwordFile) { Remove-Item -LiteralPath $passwordFile }
    }
}

pg_ctl status -D $data *> $null
if ($LASTEXITCODE -ne 0) {
    $log = if ($LogPath) { $LogPath } else { Join-Path $runtime 'postgresql.log' }
    Invoke-PostgresCommand { pg_ctl start -D $data -l $log -o '-h 127.0.0.1 -p 55432' -w }
}

$adminDsn = 'postgresql://postgres:qa-local-database@127.0.0.1:55432/postgres'
$databaseExists = Invoke-PostgresCommand {
    psql -X -w -d $adminDsn -Atc "SELECT 1 FROM pg_database WHERE datname = 'fastapi_qa'"
}
if ($databaseExists -ne '1') {
    Invoke-PostgresCommand { createdb -w "--maintenance-db=$adminDsn" fastapi_qa }
}

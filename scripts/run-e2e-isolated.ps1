param(
    [int]$ApiPort = 28887,
    [int]$FrontendPort = 28888,
    [string]$TestFile = ''
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot

$pythonExe = Join-Path $projectRoot '.venv\Scripts\python.exe'
$nodeExe = (Get-Command node -ErrorAction Stop).Source
$viteFile = Join-Path $projectRoot 'frontend\node_modules\vite\bin\vite.js'
if (-not (Test-Path -LiteralPath $pythonExe)) { throw 'Install the local virtual environment first.' }
if (-not (Test-Path -LiteralPath $viteFile)) { throw 'Install frontend dependencies first with npm ci.' }

foreach ($port in @($ApiPort, $FrontendPort)) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "E2E port $port is already in use. Existing processes have been left untouched."
    }
}

$runId = "{0}-{1}" -f (Get-Date -Format 'yyyyMMdd-HHmmss'), $PID
$runtimeRoot = Join-Path $projectRoot '.runtime\tests\e2e'
New-Item -ItemType Directory -Path $runtimeRoot -Force | Out-Null
$databasePath = Join-Path $runtimeRoot "recruitment-$runId.db"
$databaseUrl = 'sqlite:///' + ($databasePath -replace '\\', '/')
$logRoot = Join-Path $runtimeRoot $runId
New-Item -ItemType Directory -Path $logRoot -Force | Out-Null

# Use a fresh SQLite file under .runtime/tests so the fixture and the app share
# an isolated database and never mutate the development database.
$env:APP_ENV = 'testing'
$env:DATABASE_URL = $databaseUrl
$env:TEST_DATABASE_URL = $databaseUrl
$env:REDIS_URL = 'memory://local'
$env:RATE_LIMIT_STORAGE_URI = 'memory://local'
$env:FRONTEND_ORIGIN = "http://localhost:$FrontendPort"
$env:COOKIE_SECURE = 'false'
$env:ALLOWED_HOSTS = '["localhost","127.0.0.1","testserver"]'
$env:API_PROXY_TARGET = "http://127.0.0.1:$ApiPort"
$env:E2E_BASE_URL = "http://localhost:$FrontendPort"

& $pythonExe -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw 'Isolated E2E database migration failed.' }
& $pythonExe -m backend.seed
if ($LASTEXITCODE -ne 0) { throw 'Isolated E2E demo seed failed.' }

$apiProcess = $null
$uiProcess = $null
$exitCode = 1

function Wait-LocalHttp([string]$url, [int]$timeoutSeconds = 45) {
    $deadline = (Get-Date).AddSeconds($timeoutSeconds)
    do {
        try {
            $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3
            if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 500) { return }
        } catch { }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    throw "Service did not become ready: $url. Inspect $logRoot."
}

try {
    $apiProcess = Start-Process -FilePath $pythonExe -ArgumentList '-m','uvicorn','backend.main:app','--host','127.0.0.1','--port',"$ApiPort",'--no-access-log' -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logRoot 'api.log') -RedirectStandardError (Join-Path $logRoot 'api-error.log')
    $uiProcess = Start-Process -FilePath $nodeExe -ArgumentList $viteFile,'--host','localhost','--port',"$FrontendPort",'--strictPort' -WorkingDirectory (Join-Path $projectRoot 'frontend') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logRoot 'frontend.log') -RedirectStandardError (Join-Path $logRoot 'frontend-error.log')

    Wait-LocalHttp "http://127.0.0.1:$ApiPort/api/health"
    Wait-LocalHttp "http://localhost:$FrontendPort"

    Push-Location (Join-Path $projectRoot 'frontend')
    try {
        if ($TestFile) {
            & npm run test:e2e -- $TestFile
        } else {
            & npm run test:e2e
        }
        $exitCode = $LASTEXITCODE
    } finally {
        Pop-Location
    }
} finally {
    foreach ($process in @($apiProcess, $uiProcess)) {
        if ($process -and -not $process.HasExited) {
            Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
        }
    }
}

if ($exitCode -eq 0) {
    Remove-Item -LiteralPath $databasePath -Force -ErrorAction SilentlyContinue
}
exit $exitCode

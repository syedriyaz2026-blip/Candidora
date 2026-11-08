param([switch]$Seed)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
# The Windows local runner uses a direct database worker and does not start a
# Redis service. Keep Redis for Docker/production, but make local sign-in and
# rate limiting work without an extra dependency.
$env:REDIS_URL = 'memory://local'
$env:RATE_LIMIT_STORAGE_URI = 'memory://local'
$env:TEMP = Join-Path $projectRoot '.runtime\tmp'
$env:TMP = $env:TEMP
$env:npm_config_cache = Join-Path $projectRoot '.cache\npm'
$env:UV_CACHE_DIR = Join-Path $projectRoot '.cache\uv'
New-Item -ItemType Directory -Path $env:TEMP -Force | Out-Null
$pythonExe = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) { throw 'Install the local virtual environment first; see README.md.' }
& $pythonExe -m backend.bootstrap
if ($LASTEXITCODE -ne 0) { throw 'Configuration bootstrap failed.' }
& $pythonExe scripts\ensure-local-mysql.py
if ($LASTEXITCODE -ne 0) { throw 'Configured MySQL instance is not available.' }
& $pythonExe -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw 'Migration failed.' }
if ($Seed) { & $pythonExe -m backend.seed }
foreach ($port in @(28777, 28778)) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $port is already in use. Existing processes have been left untouched."
    }
}
$apiProcess = Start-Process -FilePath $pythonExe -ArgumentList '-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','28777','--no-access-log' -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput '.runtime\api.log' -RedirectStandardError '.runtime\api-error.log'
$workerProcess = Start-Process -FilePath $pythonExe -ArgumentList '-m','workers.runner' -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput '.runtime\worker.log' -RedirectStandardError '.runtime\worker-error.log'
$schedulerProcess = Start-Process -FilePath $pythonExe -ArgumentList '-m','scheduler.service','--local' -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput '.runtime\scheduler.log' -RedirectStandardError '.runtime\scheduler-error.log'
$nodeExe = (Get-Command node).Source
$viteFile = Join-Path $projectRoot 'frontend\node_modules\vite\bin\vite.js'
$uiProcess = Start-Process -FilePath $nodeExe -ArgumentList $viteFile,'--host','localhost','--port','28778','--strictPort' -WorkingDirectory (Join-Path $projectRoot 'frontend') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $projectRoot '.runtime\frontend.log') -RedirectStandardError (Join-Path $projectRoot '.runtime\frontend-error.log')

function Wait-LocalHttp([string]$url, [int]$timeoutSeconds = 30) {
    $deadline = (Get-Date).AddSeconds($timeoutSeconds)
    do {
        try {
            $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3
            if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 500) { return }
        } catch { }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    throw "Service did not become ready: $url. Inspect .runtime logs."
}

try {
    Wait-LocalHttp 'http://127.0.0.1:28777/api/health'
    Wait-LocalHttp 'http://localhost:28778'
} catch {
    foreach ($process in @($apiProcess, $workerProcess, $schedulerProcess, $uiProcess)) {
        if ($process -and -not $process.HasExited) { Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue }
    }
    throw
}

Write-Host "Started healthy local services: API $($apiProcess.Id), worker $($workerProcess.Id), scheduler $($schedulerProcess.Id), frontend $($uiProcess.Id)."
Write-Host "Open http://localhost:28778. API: http://127.0.0.1:28777. Logs are in $projectRoot\.runtime."
Write-Host 'This local runner uses the database configured in .env and a direct database worker. Docker uses Celery + Redis.'

param([switch]$Seed)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$pythonExe = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) { throw 'Install the local virtual environment first.' }
& $pythonExe -m backend.bootstrap --sqlite
if ($LASTEXITCODE -ne 0) { throw 'Configuration bootstrap failed.' }
$env:DATABASE_URL = 'sqlite:///.runtime/dev.db'
$env:REDIS_URL = 'memory://local'
$env:APP_ENV = 'development'
New-Item -ItemType Directory -Path (Join-Path $projectRoot '.runtime') -Force | Out-Null
& $pythonExe -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw 'SQLite migration failed.' }
if ($Seed) { & $pythonExe -m backend.seed }
foreach ($port in @(28777, 28778)) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { throw "Port $port is already in use." }
}
$apiProcess = Start-Process -FilePath $pythonExe -ArgumentList '-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','28777','--no-access-log' -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput '.runtime\api.log' -RedirectStandardError '.runtime\api-error.log'
$workerProcess = Start-Process -FilePath $pythonExe -ArgumentList '-m','workers.runner' -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput '.runtime\worker.log' -RedirectStandardError '.runtime\worker-error.log'
$schedulerProcess = Start-Process -FilePath $pythonExe -ArgumentList '-m','scheduler.service','--local' -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput '.runtime\scheduler.log' -RedirectStandardError '.runtime\scheduler-error.log'
$nodeExe = (Get-Command node).Source
$viteFile = Join-Path $projectRoot 'frontend\node_modules\vite\bin\vite.js'
$uiProcess = Start-Process -FilePath $nodeExe -ArgumentList $viteFile,'--host','localhost','--port','28778','--strictPort' -WorkingDirectory (Join-Path $projectRoot 'frontend') -WindowStyle Hidden -PassThru -RedirectStandardOutput '.runtime\frontend.log' -RedirectStandardError '.runtime\frontend-error.log'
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
Write-Host "Started healthy SQLite local fallback: API 28777 (PID $($apiProcess.Id)), worker $($workerProcess.Id), scheduler $($schedulerProcess.Id), frontend $($uiProcess.Id)."
Write-Host 'This mode requires no MySQL, Redis, cloud credentials, or provider accounts.'

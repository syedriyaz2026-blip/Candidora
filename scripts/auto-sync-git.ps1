<#
Reusable automatic Git commit-and-push watcher for any repository.
Uses the repository's configured origin and current branch. It waits for a
quiet edit window, optionally verifies, then commits and pushes. Failed checks
or pushes are retried without deleting or resetting local work.

Examples:
  powershell -ExecutionPolicy Bypass -File .\auto-sync-git.ps1
  powershell -ExecutionPolicy Bypass -File .\auto-sync-git.ps1 -RepoPath C:\Work\MyApp -VerifyCommand "npm test"
#>
param(
  [string]$RepoPath = (Get-Location).Path,
  [string]$Branch = "",
  [int]$QuietSeconds = 30,
  [int]$PollSeconds = 5,
  [string]$VerifyCommand = "",
  [string]$CommitPrefix = "chore: auto-sync verified changes",
  [switch]$Once,
  [switch]$SkipChecks
)

$ErrorActionPreference = "Stop"
$repo = (Resolve-Path $RepoPath).Path
Set-Location $repo

function Invoke-Git([string[]]$Arguments) {
  & git @Arguments
  if ($LASTEXITCODE -ne 0) { throw "git $($Arguments -join ' ') failed with exit code $LASTEXITCODE" }
}
function Get-CurrentBranch {
  $value = (git branch --show-current).Trim()
  if ([string]::IsNullOrWhiteSpace($value)) { throw "The repository is in detached HEAD state." }
  return $value
}
if (-not (Test-Path (Join-Path $repo ".git"))) { throw "$repo is not a Git repository." }
$remote = (git remote get-url origin 2>$null).Trim()
if ([string]::IsNullOrWhiteSpace($remote)) { throw "No origin remote is configured for $repo." }
if ([string]::IsNullOrWhiteSpace($Branch)) { $Branch = Get-CurrentBranch }

function Get-WorktreeSignature { return ((git status --porcelain=v1) -join "`n") }

function Invoke-Verification {
  if ($SkipChecks) { return }
  if (-not [string]::IsNullOrWhiteSpace($VerifyCommand)) {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Set-Location -LiteralPath '$repo'; $VerifyCommand"
    if ($LASTEXITCODE -ne 0) { throw "Verification command failed: $VerifyCommand" }
    return
  }
  if (Test-Path (Join-Path $repo "pyproject.toml")) {
    $pythonTarget = if (Test-Path (Join-Path $repo "backend")) { "backend" } else { "." }
    python -m compileall -q $pythonTarget
    if ($LASTEXITCODE -ne 0) { throw "Python compilation failed." }
  }
  $package = Join-Path $repo "package.json"
  if (-not (Test-Path $package) -and (Test-Path (Join-Path $repo "frontend/package.json"))) { Push-Location (Join-Path $repo "frontend"); $package = (Resolve-Path "package.json").Path }
  if (Test-Path $package) {
    $json = Get-Content $package -Raw | ConvertFrom-Json
    if ($json.scripts -and $json.scripts.typecheck) {
      npm run typecheck
      if ($LASTEXITCODE -ne 0) { throw "Frontend typecheck failed." }
    }
  }
  if ((Get-Location).Path -ne $repo) { Pop-Location }
}

function Sync-Repository {
  $status = Get-WorktreeSignature
  $remoteRef = "origin/$Branch"
  $ahead = 0
  if (git show-ref --verify --quiet "refs/remotes/$remoteRef") {
    $ahead = [int]((git rev-list --count "$remoteRef..HEAD") | Select-Object -Last 1)
  }
  if ([string]::IsNullOrWhiteSpace($status) -and $ahead -le 0) { return $false }
  if ([string]::IsNullOrWhiteSpace($status) -and $ahead -gt 0) {
    Invoke-Git @("push", "origin", "HEAD:$Branch")
    Write-Host "[$(Get-Date -Format s)] Pushed pending commits to origin/$Branch."
    return $true
  }
  Invoke-Verification
  Invoke-Git @("add", "-A")
  if ([string]::IsNullOrWhiteSpace((Get-WorktreeSignature))) { return $false }
  Invoke-Git @("commit", "-m", "$CommitPrefix ($(Get-Date -Format 'yyyy-MM-dd HH:mm'))")
  Invoke-Git @("push", "origin", "HEAD:$Branch")
  Write-Host "[$(Get-Date -Format s)] Pushed verified changes to origin/$Branch."
  return $true
}

$lastSignature = Get-WorktreeSignature
$lastChanged = Get-Date
Write-Host "Git auto-sync active: $repo -> origin/$Branch"
Write-Host "Quiet window: ${QuietSeconds}s. Press Ctrl+C to stop."
while ($true) {
  Start-Sleep -Seconds $PollSeconds
  $current = Get-WorktreeSignature
  if ($current -ne $lastSignature) { $lastSignature = $current; $lastChanged = Get-Date }
  $hasPendingCommit = $false
  if (git show-ref --verify --quiet "refs/remotes/origin/$Branch") {
    $hasPendingCommit = ([int]((git rev-list --count "origin/$Branch..HEAD") | Select-Object -Last 1)) -gt 0
  }
  if ((-not [string]::IsNullOrWhiteSpace($current) -or $hasPendingCommit) -and ((Get-Date) - $lastChanged).TotalSeconds -ge $QuietSeconds) {
    try {
      if (Sync-Repository) { $lastSignature = Get-WorktreeSignature; $lastChanged = Get-Date; if ($Once) { break } }
    } catch { Write-Warning "Automatic Git sync failed: $($_.Exception.Message)"; $lastChanged = Get-Date }
  }
}

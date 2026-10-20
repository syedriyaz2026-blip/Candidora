param(
  [int]$QuietSeconds = 30,
  [int]$PollSeconds = 5,
  [switch]$Once
)

$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $repo

function Invoke-Git([string[]]$Arguments) {
  & git @Arguments
  if ($LASTEXITCODE -ne 0) { throw "git $($Arguments -join ' ') failed with exit code $LASTEXITCODE" }
}

function Get-WorktreeSignature {
  return ((git status --porcelain=v1) -join "`n")
}

function Test-Checks {
  python -m compileall -q backend scheduler
  if ($LASTEXITCODE -ne 0) { return $false }
  Push-Location (Join-Path $repo "frontend")
  try {
    npm run typecheck
    return $LASTEXITCODE -eq 0
  } finally { Pop-Location }
}

function Sync-Repository {
  $status = Get-WorktreeSignature
  $ahead = [int]((git rev-list --count origin/main..HEAD 2>$null) | Select-Object -Last 1)
  if ([string]::IsNullOrWhiteSpace($status) -and $ahead -le 0) { return $false }
  if ([string]::IsNullOrWhiteSpace($status) -and $ahead -gt 0) {
    Invoke-Git @("push", "origin", "HEAD:main")
    Write-Host "[$(Get-Date -Format s)] Pushed pending commits to origin/main."
    return $true
  }
  Write-Host "[$(Get-Date -Format s)] Changes detected; waiting for checks..."
  if (-not (Test-Checks)) { Write-Warning "Checks failed; changes were not committed or pushed."; return $false }
  Invoke-Git @("add", "-A")
  $afterAdd = Get-WorktreeSignature
  if ([string]::IsNullOrWhiteSpace($afterAdd)) { return $false }
  $message = "chore: sync verified workspace changes"
  Invoke-Git @("commit", "-m", $message)
  Invoke-Git @("push", "origin", "HEAD:main")
  Write-Host "[$(Get-Date -Format s)] Pushed verified changes to origin/main."
  return $true
}

$lastSignature = Get-WorktreeSignature
$lastChanged = Get-Date
Write-Host "Git auto-sync active for $repo (quiet window: ${QuietSeconds}s). Press Ctrl+C to stop."

while ($true) {
  Start-Sleep -Seconds $PollSeconds
  $current = Get-WorktreeSignature
  if ($current -ne $lastSignature) {
    $lastSignature = $current
    $lastChanged = Get-Date
  }
  if (-not [string]::IsNullOrWhiteSpace($current) -and ((Get-Date) - $lastChanged).TotalSeconds -ge $QuietSeconds) {
    try {
      if (Sync-Repository) {
        $lastSignature = Get-WorktreeSignature
        $lastChanged = Get-Date
        if ($Once) { break }
      } else {
        # Wait for a new edit before retrying a failed check.
        $lastChanged = Get-Date
      }
    } catch {
      Write-Warning "Automatic Git sync failed: $($_.Exception.Message)"
      # Keep watching so a later authentication or remote fix is retried.
      $lastChanged = Get-Date
    }
  }
}

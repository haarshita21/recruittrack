# Starts the demo: the merged app (backend.main:app on port 8000 + website) on the separate databases
# recruittrack_merged_demo (MySQL + MongoDB). Log in with the demo accounts (docs/DEMO_CHECKLIST.md).
#   powershell -ExecutionPolicy Bypass -File scripts\start_demo.ps1 -Reset
# -Reset      rebuild the demo data first (do this before every demo)
# -NoBrowser  don't open the browser
# Stop the demo by closing the two windows it opens. Nothing here touches recruittrack_merged or recruittrack_demo.
param([switch]$Reset, [switch]$NoBrowser, [int]$ApiPort = 8000, [int]$WebPort = 5173)

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root ".venv\Scripts\python.exe"
$demo = Join-Path $root "scripts\demo.py"

if (-not (Test-Path $python)) { Write-Host "No .venv found. See 'Running things' in CLAUDE.md." -ForegroundColor Red; exit 1 }

foreach ($port in $ApiPort, $WebPort) {
    $used = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
    if ($used) {
        Write-Host "Port $port is already in use. Close your development server (uvicorn / npm run dev) and run this again." -ForegroundColor Red
        exit 1
    }
}

if ($Reset) {
    & $python $demo reset --port $ApiPort
    if ($LASTEXITCODE -ne 0) { Write-Host "The reset failed." -ForegroundColor Red; exit 1 }
}

& $python $demo check
if ($LASTEXITCODE -ne 0) { Write-Host "Fix the FAIL lines first (is the demo data missing? add -Reset)." -ForegroundColor Red; exit 1 }

Start-Process powershell -WorkingDirectory $root -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command",
    "`$Host.UI.RawUI.WindowTitle = 'DEMO backend'; & '$python' '$demo' serve --port $ApiPort"

Start-Process powershell -WorkingDirectory (Join-Path $root "frontend") -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command",
    "`$Host.UI.RawUI.WindowTitle = 'DEMO website'; `$env:API_PORT = '$ApiPort'; npm.cmd run dev -- --port $WebPort --strictPort"

function Wait-Url($url, $seconds) {
    for ($i = 0; $i -lt $seconds * 2; $i++) {
        try { return Invoke-RestMethod $url -TimeoutSec 2 } catch { Start-Sleep -Milliseconds 500 }
    }
    return $null
}

$health = Wait-Url "http://127.0.0.1:$ApiPort/api/health" 60
if (-not $health -or -not $health.demo) { Write-Host "The backend did not start on the demo database. Look at its window." -ForegroundColor Red; exit 1 }
$site = Wait-Url "http://localhost:$WebPort/api/health" 60
if (-not $site) { Write-Host "The website did not start. Look at its window." -ForegroundColor Red; exit 1 }

Write-Host "Loading spaCy and Whisper (about 10 seconds)..."
& $python $demo warm --port $ApiPort

Write-Host "`nDemo is running: http://localhost:$WebPort   (close the two DEMO windows to stop)" -ForegroundColor Green
if (-not $NoBrowser) { Start-Process "http://localhost:$WebPort" }

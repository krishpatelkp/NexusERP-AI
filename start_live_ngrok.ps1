param(
    [string]$StaticDomain = ""
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"
$PythonExe = Join-Path $RootDir "venv\Scripts\python.exe"

function Test-PortListening([int]$Port) {
    $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    return $null -ne $conn
}

function Find-NgrokExe {
    $cmd = Get-Command ngrok -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) { return $cmd.Source }
    $wingetPath = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links\ngrok.exe"
    if (Test-Path $wingetPath) { return $wingetPath }
    throw "ngrok.exe not found in PATH or WinGet Links."
}

$NgrokExe = Find-NgrokExe

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host " NexusERP-AI One-Click Live Launcher (ngrok)" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan

# 1. Start Ollama (port 11434)
if (Test-PortListening 11434) {
    Write-Host "[OK] Ollama already running on port 11434." -ForegroundColor Green
} else {
    Write-Host "[..] Starting Ollama server..." -ForegroundColor Yellow
    Start-Process -FilePath "ollama" -ArgumentList "serve" -WindowStyle Minimized
}

# 2. Start Django Backend (port 8000)
if (Test-PortListening 8000) {
    Write-Host "[OK] Django Backend already running on port 8000." -ForegroundColor Green
} else {
    Write-Host "[..] Starting Django Backend on http://127.0.0.1:8000 ..." -ForegroundColor Yellow
    Start-Process -FilePath "powershell.exe" `
        -ArgumentList "-NoExit", "-Command", "Set-Location '$BackendDir'; & '$PythonExe' manage.py runserver 127.0.0.1:8000" `
        -WindowStyle Minimized
}

# 3. Start Vite Frontend (port 3000)
if (Test-PortListening 3000) {
    Write-Host "[OK] Vite Frontend already running on port 3000." -ForegroundColor Green
} else {
    Write-Host "[..] Starting Vite Frontend on http://localhost:3000 ..." -ForegroundColor Yellow
    Start-Process -FilePath "powershell.exe" `
        -ArgumentList "-NoExit", "-Command", "Set-Location '$FrontendDir'; npm run dev" `
        -WindowStyle Minimized
}

# 4. Wait briefly for local servers before opening ngrok
for ($i = 0; $i -lt 15; $i++) {
    if ((Test-PortListening 8000) -and (Test-PortListening 3000)) { break }
    Start-Sleep -Seconds 1
}

# 5. Start ngrok (port 4040 web inspection API)
if (Test-PortListening 4040) {
    Write-Host "[OK] ngrok already running on port 4040." -ForegroundColor Green
} else {
    Write-Host "[..] Starting ngrok HTTPS tunnel for port 3000..." -ForegroundColor Yellow
    $ngrokArgs = if ($StaticDomain) { @("http", "--domain=$StaticDomain", "3000") } else { @("http", "3000") }
    Start-Process -FilePath $NgrokExe -ArgumentList $ngrokArgs -WindowStyle Minimized
}

# 6. Fetch active public HTTPS URL from ngrok local API
$PublicUrl = $null
for ($i = 0; $i -lt 20; $i++) {
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:4040/api/tunnels" -TimeoutSec 2
        $tunnel = $resp.tunnels | Where-Object { $_.public_url -like "https://*" } | Select-Object -First 1
        if ($tunnel) {
            $PublicUrl = $tunnel.public_url
            break
        }
    } catch {
        # Tunnel still initializing
    }
    Start-Sleep -Seconds 1
}

Write-Host ""
if ($PublicUrl) {
    $LoginUrl = "$PublicUrl/login"
    try { Set-Clipboard -Value $LoginUrl } catch {}
    Write-Host "==================================================" -ForegroundColor Green
    Write-Host " LIVE ONLINE!" -ForegroundColor Green
    Write-Host " Direct Login URL (copied to clipboard): $LoginUrl" -ForegroundColor White
    Write-Host " Landing URL:                            $PublicUrl" -ForegroundColor White
    Write-Host "==================================================" -ForegroundColor Green
    Write-Host ""
    Write-Host "Demo Accounts (Apex Dynamics Technologies):" -ForegroundColor Cyan
    Write-Host "  Admin    : founder@apexdynamics.io   / NewSecurePassword456!"
    Write-Host "  HR       : hr@apexdynamics.io        / Password123!"
    Write-Host "  Manager  : manager@apexdynamics.io   / Password123!"
    Write-Host "  Employee : employee@apexdynamics.io  / Password123!"
    Write-Host "  Auditor  : auditor@apexdynamics.io   / Password123!"
    Write-Host ""
    Write-Host "Tip: Keep this laptop awake during the demo. Run .\stop_live_ngrok.bat to stop all servers." -ForegroundColor DarkGray
} else {
    Write-Host "[ERROR] ngrok tunnel did not come up in time. Check ngrok window/authtoken." -ForegroundColor Red
    exit 1
}

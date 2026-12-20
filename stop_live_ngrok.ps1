$Ports = @(3000, 8000, 4040)
foreach ($port in $Ports) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($conns) {
        $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique
        foreach ($procId in $pids) {
            if ($procId -gt 0) {
                try {
                    Stop-Process -Id $procId -Force -ErrorAction Stop
                    Write-Host "[STOPPED] Process $procId on port $port" -ForegroundColor Yellow
                } catch {
                    Write-Host "[WARN] Could not stop PID $procId on port $port" -ForegroundColor DarkYellow
                }
            }
        }
    } else {
        Write-Host "[IDLE] Nothing listening on port $port" -ForegroundColor DarkGray
    }
}
Write-Host "NexusERP-AI local web/tunnel processes stopped." -ForegroundColor Green

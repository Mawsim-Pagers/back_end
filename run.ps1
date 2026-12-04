# Serve the HarvestFlow API on the local network so the Flutter app on another PC can reach it.
# Usage: .\run.ps1            (port 8000)
#        .\run.ps1 -Port 9000 -Reload
param([int]$Port = 8000, [switch]$Reload)

Set-Location $PSScriptRoot
$ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.PrefixOrigin -ne 'WellKnown' } |
    Select-Object -ExpandProperty IPAddress

Write-Host "HarvestFlow API starting on port $Port" -ForegroundColor Green
Write-Host "  This PC : http://127.0.0.1:$Port/docs"
foreach ($ip in $ips) { Write-Host "  Flutter : http://${ip}:$Port/api/v1   (docs: http://${ip}:$Port/docs)" }
Write-Host "If the other PC cannot connect, allow the port once in an admin PowerShell:" -ForegroundColor Yellow
Write-Host "  New-NetFirewallRule -DisplayName 'HarvestFlow API' -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Private"

$uvArgs = @('run', 'uvicorn', 'app.main:app', '--host', '0.0.0.0', '--port', "$Port")
if ($Reload) { $uvArgs += '--reload' }
uv @uvArgs

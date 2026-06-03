# 启动实时行情 API + 前端
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "Starting live market API on :8000 ..."
Start-Process python -ArgumentList "live_market_server.py" -WorkingDirectory $root -WindowStyle Normal

Start-Sleep -Seconds 3
Set-Location "$root\us-narrative-market"
Write-Host "Starting Vite on :5173 ..."
npm run dev

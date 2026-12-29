@echo off
title KRX rule feed - install
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; $f=Join-Path $env:TEMP 'krx_setup.ps1'; try { Invoke-WebRequest 'https://raw.githubusercontent.com/schung-pixel/krx-rule-feed/main/pc/setup.ps1' -OutFile $f -UseBasicParsing -ErrorAction Stop } catch { Write-Host 'Download failed. Check your internet connection.'; exit 1 }; & $f"
echo.
pause

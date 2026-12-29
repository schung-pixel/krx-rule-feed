@echo off
title KRX rule feed - uninstall
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; $f=Join-Path $env:TEMP 'krx_uninstall.ps1'; try { Invoke-WebRequest 'https://raw.githubusercontent.com/schung-pixel/krx-rule-feed/main/pc/uninstall.ps1' -OutFile $f -UseBasicParsing -ErrorAction Stop } catch { Write-Host 'Download failed. Check your internet connection.'; exit 1 }; & $f"
echo.
pause

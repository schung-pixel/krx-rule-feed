# 자동 실행 등록과 수집기 폴더를 지운다. Git과 GitHub 로그인 정보는 그대로 둔다.
Unregister-ScheduledTask -TaskName "KRX 법무포털 수집" -Confirm:$false -ErrorAction SilentlyContinue
$Base = Join-Path $env:LOCALAPPDATA "krx-rule-feed"
Set-Location $env:TEMP
if (Test-Path $Base) { Remove-Item $Base -Recurse -Force }
Write-Host "수집기를 지웠습니다."

# 평일 하루 한 번 작업 스케줄러가 실행하는 수집 작업. 저장소 최신화 -> 수집 -> GitHub 반영 순서로 돈다.
param([switch]$FirstRun)
$ErrorActionPreference = "Continue"
$Repo = Split-Path -Parent $PSScriptRoot
$Base = Split-Path -Parent $Repo
$Log = Join-Path $Base "collect.log"
$RetryWait = 60
if ($env:KRX_RETRY_WAIT) { $RetryWait = [int]$env:KRX_RETRY_WAIT }
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
$env:GIT_TERMINAL_PROMPT = "0"
if (-not $FirstRun) { $env:GCM_INTERACTIVE = "never" }   # 예약 실행 중에는 로그인 창을 띄우지 않는다

function Write-Log([string]$Text) {
    $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Text
    Add-Content -Path $Log -Value $line -Encoding UTF8
    if ($FirstRun) { Write-Host "  $Text" }
}
function Stop-Run([string]$Text, [int]$Code) { Write-Log "실패: $Text"; exit $Code }

if ((Test-Path $Log) -and ((Get-Item $Log).Length -gt 1MB)) { Move-Item $Log "$Log.old" -Force }

$cfg = Get-Content (Join-Path $Base "config.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$Git = $cfg.git
$Python = $cfg.python

# 1. 저장소 최신화(노트북이 막 깨어나 네트워크가 늦게 붙는 경우를 대비해 다시 시도)
$ok = $false
foreach ($i in 1..5) {
    & $Git -C $Repo fetch -q origin main 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) { $ok = $true; break }
    if ($i -lt 5) { Start-Sleep -Seconds $RetryWait }
}
if (-not $ok) { Stop-Run "GitHub에 연결하지 못했습니다." 2 }
& $Git -C $Repo checkout -q -- data 2>&1 | Out-Null
& $Git -C $Repo rebase -q origin/main 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    & $Git -C $Repo rebase --abort 2>&1 | Out-Null
    & $Git -C $Repo reset -q --hard origin/main 2>&1 | Out-Null
}

# 2. 수집
$ok = $false
foreach ($i in 1..3) {
    $out = (& $Python -X utf8 (Join-Path $Repo "scripts/collect.py") 2>&1 | ForEach-Object { "$_" }) -join "`n"
    if ($LASTEXITCODE -eq 0) { $ok = $true; break }
    if ($i -lt 3) { Start-Sleep -Seconds $RetryWait }
}
if (-not $ok) { Stop-Run ("법무포털 수집에 실패했습니다. " + ($out -split "`n")[-1]) 3 }
Write-Log ("수집: " + $out)

# 3. GitHub 반영
& $Git -C $Repo add data 2>&1 | Out-Null
& $Git -C $Repo diff --cached --quiet 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    & $Git -C $Repo commit -q -m ("KRX 법무포털 수집 " + (Get-Date -Format "yyyy-MM-dd HH:mm") + " (PC)") 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Stop-Run "변경 내용을 저장하지 못했습니다." 4 }
}
$out = (& $Git -C $Repo push -q origin HEAD:main 2>&1 | ForEach-Object { "$_" }) -join "`n"
if ($LASTEXITCODE -ne 0) { Stop-Run ("GitHub에 올리지 못했습니다. 로그인이 풀렸으면 설치 파일을 다시 실행하세요. " + $out) 5 }
Write-Log "완료: GitHub에 반영했습니다."
exit 0

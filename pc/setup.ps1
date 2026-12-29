# KRX 법무포털 수집기 설치. 다시 실행하면 재설치와 GitHub 재로그인으로 쓸 수 있다.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Base = Join-Path $env:LOCALAPPDATA "krx-rule-feed"
$Repo = Join-Path $Base "repo"
$TaskName = "KRX 법무포털 수집"
$RepoUrl = "https://schung-pixel@github.com/schung-pixel/krx-rule-feed.git"
$PyUrl = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
$PyHash = "4ACBED6DD1C744B0376E3B1CF57CE906F9DC9E95E68824584C8099A63025A3C3"
$UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

function Find-Git {
    $c = Get-Command git.exe -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    foreach ($p in @("$env:ProgramFiles\Git\cmd\git.exe", "$env:LOCALAPPDATA\Programs\Git\cmd\git.exe")) {
        if (Test-Path $p) { return $p }
    }
    return $null
}

try {
    Write-Host ""
    Write-Host "KRX 법무포털 수집기를 설치합니다." -ForegroundColor Cyan
    Write-Host ""

    Write-Host "[1/6] 법무포털 접속 확인"
    try { Invoke-WebRequest "https://rule.krx.co.kr/out/index.do" -UserAgent $UA -UseBasicParsing -TimeoutSec 30 | Out-Null }
    catch { throw "이 PC에서도 법무포털에 접속할 수 없습니다. VPN을 켜 두셨다면 끄고 다시 실행하세요. ($($_.Exception.Message))" }

    New-Item -ItemType Directory -Force $Base | Out-Null

    Write-Host "[2/6] Git 확인"
    $Git = Find-Git
    if (-not $Git) {
        if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) { throw "Git이 없습니다. https://git-scm.com 에서 Git을 설치한 뒤 다시 실행하세요." }
        Write-Host "  Git을 설치합니다. 허용을 묻는 창이 뜨면 [예]를 누르세요."
        & winget.exe install --id Git.Git -e --source winget --silent --accept-package-agreements --accept-source-agreements
        $Git = Find-Git
        if (-not $Git) { throw "Git 설치를 마치지 못했습니다. https://git-scm.com 에서 직접 설치한 뒤 다시 실행하세요." }
    }

    Write-Host "[3/6] 전용 Python 준비(PC의 다른 Python은 건드리지 않습니다)"
    $PyDir = Join-Path $Base "python"
    $Python = Join-Path $PyDir "python.exe"
    if (-not (Test-Path $Python)) {
        $zip = Join-Path $Base "python.zip"
        Invoke-WebRequest $PyUrl -OutFile $zip -UseBasicParsing
        if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $PyHash) { Remove-Item $zip; throw "내려받은 Python 파일이 원본과 다릅니다. 다시 실행하세요." }
        Expand-Archive $zip $PyDir -Force
        Remove-Item $zip
    }

    Write-Host "[4/6] 수집 프로그램 받기"
    $ErrorActionPreference = "Continue"   # git은 안내 문구도 오류 통로로 내보내므로 종료 코드로만 판단한다
    if (Test-Path (Join-Path $Repo ".git")) {
        & $Git -C $Repo fetch -q origin main
        if ($LASTEXITCODE -eq 0) { & $Git -C $Repo reset -q --hard origin/main }
    } else {
        & $Git clone -q --branch main $RepoUrl $Repo
    }
    if ($LASTEXITCODE -ne 0) { throw "GitHub에서 수집 프로그램을 받지 못했습니다. 인터넷 연결을 확인하세요." }
    & $Git -C $Repo config user.name "krx-rule-feed PC"
    & $Git -C $Repo config user.email "schung-pixel@users.noreply.github.com"
    $ErrorActionPreference = "Stop"
    $json = @{ git = $Git; python = $Python } | ConvertTo-Json
    [IO.File]::WriteAllText((Join-Path $Base "config.json"), $json, (New-Object Text.UTF8Encoding($false)))

    Write-Host "[5/6] 첫 수집과 GitHub 로그인"
    Write-Host "  로그인 창이 뜨면 [Sign in with your browser]를 누르고 schung-pixel 계정으로 로그인하세요."
    $Run = Join-Path $Repo "pc\run.ps1"
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $Run -FirstRun
    if ($LASTEXITCODE -ne 0) { throw "첫 수집에 실패했습니다. 위 메시지를 확인한 뒤 다시 실행하세요." }

    Write-Host "[6/6] 평일 자동 실행 등록"
    $action = New-ScheduledTaskAction -Execute "conhost.exe" -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$Run`""
    $trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At "08:30"
    $set = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $set -Description "KRX 법무포털 제개정 목록을 받아 GitHub krx-rule-feed에 올립니다." -Force | Out-Null

    Write-Host ""
    Write-Host "설치를 마쳤습니다. 평일 오전 8시 30분에 자동으로 수집합니다." -ForegroundColor Green
    Write-Host "그때 PC가 꺼져 있으면 다음에 켰을 때 수집합니다."
    Write-Host "기록 파일: $Base\collect.log"
    exit 0
} catch {
    Write-Host ""
    Write-Host "설치를 마치지 못했습니다: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

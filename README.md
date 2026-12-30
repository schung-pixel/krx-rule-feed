# krx-rule-feed

KRX 법무포털(rule.krx.co.kr) 첫 화면의 「최근개정 규정」과 「규정 제·개정예고」 목록을 한국에 있는 PC에서 평일 오전 9시 30분에 수집해 `data/krx_rules.json`에 누적합니다. 상장규정 Q&A 앱의 제개정 탭이 이 파일을 읽습니다.

## 파일

| 경로 | 내용 |
|---|---|
| `data/krx_rules.json` | 수집한 항목 누적본. 내용이 바뀐 날만 커밋 |
| `data/status.json` | 마지막 확인 시각과 화면에 보인 항목 수 |
| `data/full/` | 코스닥과 전문평가 관련 규정의 조문 화면 전체(번호_시행일.html.gz). 앱 원문 교체에 사용 |
| `data/watch.json` | 최근개정 목록에 없어도 원문을 받아 두는 규정(시장감시규정)의 내부 번호와 확인 결과 |
| `data/files/` | 위 규정의 별표와 서식, 코스닥 예고의 첨부 파일(번호별 폴더, 이름은 index.json) |
| `scripts/collect.py` | 수집 스크립트(표준 라이브러리만 사용) |
| `pc/krx_install.bat` | PC 설치 파일(더블클릭). Git과 전용 Python 준비, GitHub 로그인, 작업 스케줄러 등록 |
| `pc/run.ps1` | 예약 실행되는 수집 작업. 저장소 최신화, 수집, GitHub 반영 |
| `pc/krx_mac.sh` | 맥북용 수동 수집(자동 실행 없음). 첫 실행 때 준비와 GitHub 로그인까지 함 |
| `pc/krx_uninstall.bat` | 자동 실행 해제와 삭제 |
| `.github/workflows/collect.yml` | 예전 GitHub Actions 수집. 법무포털이 GitHub 서버 접속을 거부(403)해 예약 실행은 꺼 둠 |

## 항목 필드

- 공통: `kind`(`recent` 최근 개정, `notice` 제·개정 예고), `id`(법무포털 내부 번호), `title`, `date`(법무포털 표시일), `market`(코스닥, 유가증권, 코넥스, 파생상품, 금시장, 공통), `first_seen`
- 예고: `points`(주요 내용), `body`(본문 전체), `due`(의견 제출기한), `files`(첨부 파일명)
- 최근 개정: `history`(최근 개정 이력 최대 5건: 구분, 날짜, 번호)

## 원칙

- 새 항목이나 날짜가 바뀐 항목만 상세 화면을 열고, 요청 사이에 2초 간격을 둡니다.
- 첨부 파일은 코스닥과 전문평가 관련 규정, 코스닥 예고만 내려받습니다. 나머지는 법무포털에서 확인합니다.
- 수집 내용은 법무포털 게시 내용을 옮긴 것이며, 법적 효력이 있는 원문은 KRX 법무포털입니다.

## PC 수집

- 설치 위치는 `%LOCALAPPDATA%\krx-rule-feed`, 기록은 그 안의 `collect.log`입니다.
- 예약 시각에 PC가 꺼져 있거나 절전 중이면 다음에 켰을 때 실행합니다.
- PC는 실행할 때마다 이 저장소의 최신 코드를 받아 쓰므로, 수집 프로그램을 고치면 다음 실행부터 적용됩니다.
- GitHub 로그인이 풀리면 `krx_install.bat`을 다시 실행합니다.

## 맥북 수집(수동)

터미널에 아래 한 줄을 붙여넣습니다. 한 번 성공하면 바탕화면의 `KRX_수집.command`를 더블클릭해도 됩니다.

```
bash <(curl -fsSL https://raw.githubusercontent.com/schung-pixel/krx-rule-feed/main/pc/krx_mac.sh)
```

- 설치 위치는 `~/Library/Application Support/krx-rule-feed`입니다. 지우려면 이 폴더와 바탕화면 파일을 삭제합니다.
- 윈도우 PC와 같은 저장소에 올리므로 이미 받은 항목은 건너뜁니다.

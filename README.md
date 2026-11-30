# krx-rule-feed

KRX 법무포털(rule.krx.co.kr) 첫 화면의 「최근개정 규정」과 「규정 제·개정예고」 목록을 평일 오전 8시 17분(KST)에 GitHub Actions로 수집해 `data/krx_rules.json`에 누적합니다. 상장규정 Q&A 앱의 제개정 탭이 이 파일을 읽습니다.

## 파일

| 경로 | 내용 |
|---|---|
| `data/krx_rules.json` | 수집한 항목 누적본. 내용이 바뀐 날만 커밋 |
| `data/status.json` | 마지막 확인 시각과 화면에 보인 항목 수 |
| `scripts/collect.py` | 수집 스크립트(표준 라이브러리만 사용) |
| `.github/workflows/collect.yml` | 평일 1회 예약 실행, 수동 실행 가능 |

## 항목 필드

- 공통: `kind`(`recent` 최근 개정, `notice` 제·개정 예고), `id`(법무포털 내부 번호), `title`, `date`(법무포털 표시일), `market`(코스닥, 유가증권, 코넥스, 파생상품, 금시장, 공통), `first_seen`
- 예고: `points`(주요 내용), `body`(본문 전체), `due`(의견 제출기한), `files`(첨부 파일명)
- 최근 개정: `history`(최근 개정 이력 최대 5건: 구분, 날짜, 번호)

## 원칙

- 새 항목이나 날짜가 바뀐 항목만 상세 화면을 열고, 요청 사이에 2초 간격을 둡니다.
- 첨부 파일(PDF, HWP)은 내려받지 않습니다. 원문은 법무포털에서 확인합니다.
- 수집 내용은 법무포털 게시 내용을 옮긴 것이며, 법적 효력이 있는 원문은 KRX 법무포털입니다.

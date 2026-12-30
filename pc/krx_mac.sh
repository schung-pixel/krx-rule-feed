#!/bin/bash
# KRX 법무포털 수집(맥북, 필요할 때 수동 실행). 첫 실행은 준비까지 하고, 다시 실행하면 수집만 한다.
#   bash <(curl -fsSL https://raw.githubusercontent.com/schung-pixel/krx-rule-feed/main/pc/krx_mac.sh)
# 자동 실행은 등록하지 않는다(평일 자동 수집은 윈도우 PC가 맡는다).

BASE="${KRX_BASE:-$HOME/Library/Application Support/krx-rule-feed}"
REPO="$BASE/repo"
URL="${KRX_REPO_URL:-https://github.com/schung-pixel/krx-rule-feed.git}"
PORTAL="${KRX_PORTAL:-https://rule.krx.co.kr/out/index.do}"
ICON="${KRX_ICON:-$HOME/Desktop/KRX_수집.command}"
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
export GIT_TERMINAL_PROMPT=0

die() { printf '\n중단했습니다: %s\n' "$1"; exit 1; }

install_gh() {  # GitHub 로그인용 공식 도구를 수집기 폴더 안에만 둔다
  local tag ver arch name tmp want got
  tag=$(curl -fsSL -o /dev/null -w '%{url_effective}' https://github.com/cli/cli/releases/latest) || return 1
  case "$tag" in
    */tag/v*) ver="${tag##*/v}" ;;
    *) ver=$(curl -fsSL https://api.github.com/repos/cli/cli/releases/latest | sed -n 's/.*"tag_name": *"v\([^"]*\)".*/\1/p') ;;
  esac
  [ -n "$ver" ] || return 1
  if [ "$(uname -m)" = arm64 ]; then arch=arm64; else arch=amd64; fi
  name="gh_${ver}_macOS_${arch}"
  tmp=$(mktemp -d) || return 1
  curl -fsSL -o "$tmp/$name.zip" "https://github.com/cli/cli/releases/download/v$ver/$name.zip" || return 1
  want=$(curl -fsSL "https://github.com/cli/cli/releases/download/v$ver/gh_${ver}_checksums.txt" | awk -v f="$name.zip" '$2 == f {print $1}')
  got=$(shasum -a 256 "$tmp/$name.zip" | awk '{print $1}')
  [ -n "$want" ] && [ "$want" = "$got" ] || return 1
  unzip -q "$tmp/$name.zip" -d "$tmp" && mkdir -p "$BASE/bin" && cp "$tmp/$name/bin/gh" "$BASE/bin/gh" && chmod +x "$BASE/bin/gh"
  rm -rf "$tmp"
}

setup_certs() {  # python.org판 Python은 인증서 목록이 비어 있어 맥의 목록을 모아 넘겨준다(인증서 검증은 그대로 한다)
  local pem="$BASE/cacert.pem"
  { cat /etc/ssl/cert.pem
    security find-certificate -a -p /System/Library/Keychains/SystemRootCertificates.keychain; } > "$pem" 2>/dev/null
  if grep -q "BEGIN CERTIFICATE" "$pem"; then export SSL_CERT_FILE="$pem"; fi
}

main() {
  local gh out n
  printf '\nKRX 법무포털 수집을 시작합니다.\n\n'

  echo "[1/5] 법무포털 접속 확인"
  curl -fsS -m 30 -A "$UA" -o /dev/null "$PORTAL" || die "법무포털에 접속할 수 없습니다. VPN을 켜 두셨다면 끄고 다시 실행하세요."

  echo "[2/5] Git과 Python 확인"
  if [ "$(uname)" = Darwin ] && ! xcode-select -p >/dev/null 2>&1; then
    xcode-select --install >/dev/null 2>&1
    die "애플 개발자 도구가 필요합니다. 화면에 뜬 창에서 [설치]를 누르고, 설치가 끝나면 다시 실행하세요."
  fi
  git --version >/dev/null 2>&1 && python3 --version >/dev/null 2>&1 || die "Git이나 Python을 실행할 수 없습니다."
  mkdir -p "$BASE" || die "폴더를 만들지 못했습니다: $BASE"

  echo "[3/5] GitHub 로그인 확인"
  gh=$(command -v gh || true)
  [ -n "$gh" ] || gh="$BASE/bin/gh"
  [ -x "$gh" ] || install_gh || die "GitHub 로그인 도구를 받지 못했습니다. 인터넷 연결을 확인하고 다시 실행하세요."
  if ! "$gh" auth status --hostname github.com >/dev/null 2>&1; then
    echo "  화면에 나오는 8자리 코드를 복사하고 Enter를 누르면 브라우저가 열립니다."
    echo "  schung-pixel 계정으로 로그인한 뒤 코드를 붙여넣으세요."
    "$gh" auth login --hostname github.com --git-protocol https --web --skip-ssh-key || die "GitHub 로그인을 마치지 못했습니다."
  fi

  echo "[4/5] 최신 수집 프로그램 받기와 수집"
  if [ -d "$REPO/.git" ]; then
    git -C "$REPO" fetch -q origin main && git -C "$REPO" reset -q --hard origin/main && git -C "$REPO" clean -fdq data || die "GitHub에서 최신본을 받지 못했습니다."
  else
    git clone -q --branch main "$URL" "$REPO" || die "GitHub에서 수집 프로그램을 받지 못했습니다."
  fi
  git -C "$REPO" config user.name "krx-rule-feed Mac"
  git -C "$REPO" config user.email "schung-pixel@users.noreply.github.com"
  git -C "$REPO" config --replace-all credential.helper ""
  git -C "$REPO" config --add credential.helper "!'$gh' auth git-credential"
  [ "$(uname)" = Darwin ] && setup_certs
  echo "  첨부 파일까지 받느라 몇 분 걸릴 수 있습니다."
  PYTHONDONTWRITEBYTECODE=1 python3 -u -X utf8 "$REPO/scripts/collect.py" 2>&1 | sed 's/^/  /'
  [ "${PIPESTATUS[0]}" -eq 0 ] || die "법무포털 수집에 실패했습니다. 위 메시지를 그대로 알려 주세요."

  echo "[5/5] GitHub에 올리기"
  git -C "$REPO" add data
  if ! git -C "$REPO" diff --cached --quiet; then
    git -C "$REPO" commit -q -m "KRX 법무포털 수집 $(date '+%Y-%m-%d %H:%M') (Mac)" || die "변경 내용을 저장하지 못했습니다."
  fi
  for n in 1 2 3; do  # 그사이 씽크패드가 먼저 올렸으면 그 위에 다시 얹는다
    out=$(git -C "$REPO" push -q origin HEAD:main 2>&1) && break
    [ "$n" -lt 3 ] && git -C "$REPO" pull -q --rebase -X theirs origin main >/dev/null 2>&1 && continue
    git -C "$REPO" rebase --abort >/dev/null 2>&1
    die "GitHub에 올리지 못했습니다. schung-pixel 계정으로 로그인했는지 확인하세요. $out"
  done

  if [ ! -e "$ICON" ]; then
    if { printf '#!/bin/bash\nbash "%s"\necho\nread -r -p "Enter를 누르면 닫습니다." _\n' "$REPO/pc/krx_mac.sh" > "$ICON"; } 2>/dev/null; then
      chmod +x "$ICON"
      echo "  바탕화면에 KRX_수집.command를 만들었습니다. 다음부터는 이 파일을 더블클릭하세요."
    fi
  fi
  printf '\n완료했습니다. GitHub에 반영됐습니다.\n'
}

main "$@"; exit

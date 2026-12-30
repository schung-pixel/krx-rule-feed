"""KRX 법무포털 첫 화면의 「최근개정 규정」과 「규정 제·개정예고」 목록을 수집해 data/krx_rules.json에 누적한다.

- 표준 라이브러리만 사용한다.
- 새 항목이나 날짜가 바뀐 항목만 상세 화면을 연다(사이트 부담 최소화, 요청 사이 2초 간격).
- 내용이 바뀌었을 때만 krx_rules.json을 다시 쓰고, 확인 시각은 data/status.json에 남긴다.
"""
import gzip
import html
import http.cookiejar
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = "https://rule.krx.co.kr"
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "krx_rules.json"
STATUS = ROOT / "data" / "status.json"
FULL = ROOT / "data" / "full"  # 규정 보기 화면 전체(앱 원문 교체용). <내부 번호>_<시행일>.html.gz
FILES = ROOT / "data" / "files"  # 별표, 서식, 예고 첨부. <내부 번호>/<서버 파일명>, 이름은 index.json
KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


use_curl = False  # 이 PC의 Python이 인증서를 확인하지 못하면 켠다
curl_jar = None


def request(path, body, timeout):
    """법무포털에 요청하고 응답 바이트를 돌려준다. Python에 인증서 목록이 없는 PC(맥의 python.org판 등)에서는
    운영체제의 인증서를 쓰는 curl로 바꿔 요청한다. 인증서 검증은 두 방법 모두 그대로 한다."""
    global use_curl
    url, head = BASE + path, {"User-Agent": UA, "Referer": BASE + "/out/index.do"}
    if not use_curl:
        try:
            with opener.open(urllib.request.Request(url, data=body, headers=head), timeout=timeout) as r:
                return r.read(20_000_000)
        except urllib.error.URLError as e:
            if "CERTIFICATE_VERIFY_FAILED" not in str(e) or not shutil.which("curl"):
                raise
            print("Python의 인증서 확인이 안 되어 curl로 수집합니다.")
            use_curl = True
    return curl_request(url, body, head, timeout)


def curl_request(url, body, head, timeout):
    global curl_jar
    if curl_jar is None:
        curl_jar = tempfile.TemporaryDirectory()
    cookies = str(Path(curl_jar.name) / "cookies.txt")
    cmd = ["curl", "-sS", "-f", "-L", "-m", str(timeout), "-b", cookies, "-c", cookies]
    for k, v in head.items():
        cmd += ["-H", f"{k}: {v}"]
    if body is not None:
        cmd += ["--data-binary", "@-"]
    p = subprocess.run(cmd + [url], input=body or b"", capture_output=True)
    if p.returncode:
        raise OSError("curl: " + p.stderr.decode("utf-8", errors="replace").strip())
    return p.stdout


def fetch(path, data=None):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    return request(path, body, 30).decode("utf-8", errors="replace")


def text_of(fragment):
    s = re.sub(r"(?is)<(script|style).*?</\1>", "", fragment)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", "", s)).replace("﻿", "").replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", l).strip() for l in s.splitlines()]
    return "\n".join(l for l in lines if l)


def wants_full(item):
    """앱 원문을 교체하는 데 쓰는 규정만 화면 전체를 보관한다."""
    t = item["title"]
    return item["kind"] == "recent" and ("코스닥" in t or any(k in t for k in ("전문평가", "전문가회의", "기술성장기업", "중복상장", "상장적격성", "시장감시규정")))


def full_path(item):
    return FULL / f'{item["id"]}_{item.get("date") or "nodate"}.html.gz'


def file_links(page):
    """화면의 첨부 목록: (표시 이름, 서버 파일명, 폴더). 표시 이름은 'A'+'_'+'B.hwp' 꼴의 문자열 이음일 수 있다."""
    out, seen = [], set()
    for name, server, folder in re.findall(r"downFile(?:View)?\((.+?),\s*'([^',]+)',\s*'(ATTACH|BBS)'\)", page):
        if server not in seen:
            seen.add(server)
            out.append((html.unescape("".join(re.findall(r"'([^']*)'", name))), server, folder))
    return out


def fetch_file(name, server, folder, csrf):
    """화면의 내려받기 단추와 같은 요청. 문서 파일이 아니면(오류 화면) None."""
    data = urllib.parse.urlencode({"Serverfile": server, "Pcfilename": name, "folder": folder, "_csrf": csrf}).encode()
    for path in ("/Download.do", "/out/Download.do"):
        time.sleep(2)
        try:
            b = request(path, data, 60)
        except Exception as e:
            print(f"첨부 요청 실패 {path} {server}: {e}", file=sys.stderr)
            continue
        if b[:4] in (b"\xd0\xcf\x11\xe0", b"%PDF", b"PK\x03\x04") or b[:8] == b"HWP Docu":
            return b
        print(f"문서가 아닌 응답 {path} {server}: {len(b)}바이트 {b[:60]!r}", file=sys.stderr)
    return None


def save_files(item, csrf, budget):
    """코스닥과 전문평가 관련 규정의 별표, 서식과 코스닥 예고의 첨부를 한 번만 받는다."""
    if item["kind"] == "recent":
        if not wants_full(item) or not full_path(item).exists():
            return budget
        page = gzip.decompress(full_path(item).read_bytes()).decode("utf-8")
    elif item.get("market") != "코스닥" or item.get("files_done"):
        return budget
    else:
        time.sleep(2)
        page = fetch("/out/pds/pdsViewPop.do", {"BBSID": item["id"], "Menuid": item.get("menu", "10000016"), "_csrf": csrf})
    d = FILES / item["id"]
    idx = d / "index.json"
    have = json.loads(idx.read_text(encoding="utf-8")) if idx.exists() else {"title": item["title"], "date": item.get("date", ""), "files": {}}
    links, fails = file_links(page), 0
    for name, server, folder in links:
        safe = re.sub(r"[^\w.\-]", "_", server)
        if safe in have["files"]:
            continue
        if budget <= 0 or fails >= 2:
            return budget
        budget -= 1
        b = fetch_file(name, server, folder, csrf)
        if b is None:
            fails += 1
            continue
        d.mkdir(parents=True, exist_ok=True)
        (d / safe).write_bytes(b)
        have["files"][safe] = name
        idx.write_text(json.dumps(have, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"첨부 보관: {name}")
    if links and not fails and item["kind"] == "notice":
        item["files_done"] = True
    return budget


def write_gz(path, page):
    page = re.sub(r'(<[^>]*_csrf[^>]*>)', "", page)
    page = re.sub(r'(_csrf["\']?\s*[,:=]\s*(?:value\s*:\s*)?["\'])[^"\']+', r"\1", page)
    page = re.sub(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "", page)  # 접속 토큰
    FULL.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(page.encode("utf-8"), 9, mtime=0))


def edition_of(page):
    """화면에 실제로 뜬 판의 내부 번호. 시행 전 규정을 열면 현행판이 먼저 뜬다."""
    m = re.search(r'id="BOOKID"\s+value="(\d+)"', page)
    return m.group(1) if m else ""


def fetch_edition(item, csrf):
    """요청한 판의 화면을 받는다. 시행 전 규정은 「시행예정규정보기」 버튼과 같은 값(oldyn)을 더해야 새 판이 뜬다."""
    base = {"bookid": item["id"], "noformyn": "N", "_csrf": csrf}
    page = fetch("/out/regulation/regulationViewPop.do", base)
    if edition_of(page) not in ("", item["id"]):
        time.sleep(2)
        page = fetch("/out/regulation/regulationViewPop.do", {**base, "oldyn": "N"})
        if edition_of(page) != item["id"]:
            print(f'시행 예정판을 열지 못함: {item["title"]} (표시된 판 {edition_of(page)})', file=sys.stderr)
    return page


def save_full(item, page):
    if len(page) < 5000 or "Mjo" not in page:  # 오류 화면은 보관하지 않는다
        print(f'조문 화면이 아니어서 보관하지 않음: {item["title"]}', file=sys.stderr)
        return
    page = re.sub(r"(?is)<script.*?</script>", "", page)
    write_gz(full_path(item), page)
    print(f'원문 보관: {item["title"]} {item.get("date", "")}')


def norm_date(s):
    m = re.search(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})", s or "")
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else ""


def market_of(title):
    for key, name in (("코스닥", "코스닥"), ("유가증권", "유가증권"), ("코넥스", "코넥스"), ("파생상품", "파생상품"), ("금시장", "금시장")):
        if key in title:
            return name
    return "공통"


def parse_index(page):
    csrf = re.search(r'name:"_csrf", value:"([^"]+)"', page)
    recent = [
        {"kind": "recent", "id": bid, "title": html.unescape(t).strip(), "date": norm_date(d)}
        for bid, t, d in re.findall(r"goView\('(\d+)','[YN]'\)\">([^<]+)</p><span>([^<]+)</span>", page)
    ]
    notice = [
        {"kind": "notice", "id": bid, "menu": menu, "title": html.unescape(t).strip(), "date": norm_date(d)}
        for bid, menu, t, d in re.findall(r"goViewpds\('(\d+)','(\d+)'\)\">([^<]+)</p><span>([^<]+)</span>", page)
    ]
    return (csrf.group(1) if csrf else ""), recent, notice


def notice_detail(item, csrf):
    page = fetch("/out/pds/pdsViewPop.do", {"BBSID": item["id"], "Menuid": item.get("menu", "10000016"), "_csrf": csrf})
    m = re.search(r"<th>내용</th>\s*<td>(.*?)</td>", page, re.S)
    body = text_of(m.group(1)) if m else ""
    body = re.sub(r"※\s*자세한 내용은 첨부파일을 참고하시기 바랍니다\.?", "", body).strip()
    due = re.search(r"제출\s*기한\)?\s*[:：]?\s*([0-9]{4}\.\s*[0-9]{1,2}\.\s*[0-9]{1,2})", body)
    files = [html.unescape(f) for f in re.findall(r"downFile\('([^']+)','[^']+','BBS'\)", page)]
    points = [re.sub(r"^ㅇ\s*", "", l) for l in body.splitlines() if l.startswith("ㅇ") and not re.search(r"제출\s*기한|제출\s*방식|담당\s*부서|문의|의견\s*제출", l)]
    return {"body": body, "points": points, "due": norm_date(due.group(1)) if due else "", "files": files}


MARK = re.compile(r"[<\[](신설|개정|삭제|전문개정|본조신설|제목개정|종전[^>\]]*)\s*((?:\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.?,?\s*)+)[>\]]")


def parse_articles(page):
    """규정 보기 화면에서 조문 단위로 (조문명, 본문, 개정 표시, 강조 부분)을 뽑는다."""
    arts = []
    for blk in re.split(r'<div id="\d+">', page)[1:]:
        if 'class="Mjo"' not in blk:
            continue
        lab = re.search(r"<strong>(.*?)</strong>", blk, re.S)
        if not lab:
            continue
        label = text_of(lab.group(1))
        raw = html.unescape(blk)
        marks = []
        for kind, dates in MARK.findall(raw):
            for d in re.findall(r"\d{4}\.\s*\d{1,2}\.\s*\d{1,2}", dates):
                marks.append({"type": kind, "date": norm_date(d)})
        hl = [text_of(h) for h in re.findall(r"background-color:\s*#f1d0a7;'>(.*?)</span>", blk, re.S)]
        body = text_of(blk[blk.find("</strong>") + 9:] if "</strong>" in blk else blk)
        arts.append({"label": label, "text": body, "marks": marks, "highlight": [h for h in hl if h]})
    return arts


def recent_detail(item, csrf):
    page = fetch_edition(item, csrf)
    shown = edition_of(page) in ("", item["id"])
    if wants_full(item) and shown:
        save_full(item, page)
        time.sleep(2)
        try:  # 「개정조문」 화면(바뀐 조문 확인용)
            write_gz(FULL / f'rev_{item["id"]}.html.gz', fetch("/out/regulation/revJoPop.do", {"bookid": item["id"], "_csrf": csrf}))
        except Exception as e:
            print(f'개정조문 화면 실패 {item["title"]}: {e}', file=sys.stderr)
    hist = []
    for kind, d, no in re.findall(r"(?:제\d+차\s*)?(일부개정|전부개정|개정|제정)\s*(\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.)\s*[^<\d]*?(제\s*\d+\s*호)", page):
        entry = {"type": kind, "date": norm_date(d), "no": re.sub(r"\s+", "", no)}
        if entry not in hist:
            hist.append(entry)
        if len(hist) >= 5:
            break
    out = {"history": hist, "changes": [], "buchik": "", "pending": not shown}
    if not hist or not shown:  # 시행 예정판을 열지 못했으면 현행판에서 뽑은 조문을 개정 내용으로 쓰지 않는다
        return out
    latest = hist[0]["date"]
    arts = parse_articles(page)
    hit = [a for a in arts if any(m["date"] == latest for m in a["marks"])]
    if not hit:  # 개정 표시 날짜가 시행일과 다른 경우, 화면에서 최신 개정으로 강조한 조문을 쓴다
        hit = [a for a in arts if a["highlight"]]
    for a in hit:
        if True:
            out["changes"].append({
                "label": a["label"],
                "kinds": sorted({m["type"] for m in a["marks"] if m["date"] == latest}),
                "text": a["text"][:6000],
                "highlight": a["highlight"][:10],
            })
    # 최신 개정의 부칙(시행일, 경과조치)
    no = hist[0]["no"].replace("제", "").replace("호", "")
    m = re.search(r"부칙\s*&lt;제" + no + r"호[^&]*&gt;\s*</a></p>(.*?)<p class=\"buchik_title\"", page, re.S)
    if m:
        out["buchik"] = text_of(m.group(1))[:3000]
    out["article_count"] = len(arts)
    return out


# 첫 화면의 최근개정 목록에 없어도 원문을 받아 둘 규정(앱에 새로 넣을 원문)
WATCH = ["시장감시규정"]


def find_rule(title, page):
    """화면에서 이름이 정확히 같은 규정의 내부 번호를 찾는다."""
    name = r"\s*".join(map(re.escape, title.replace(" ", "")))
    for pat in (r"""\(\s*['"](\d{6,})['"][^)]*\)[^<>]*>\s*(?:<[^>]+>\s*)*""" + name + r"\s*<",
                r"""['"]?(?:bookid|id|key)['"]?\s*[:=]\s*['"]?(\d{6,})['"]?[^{}<>]{0,300}?['">]\s*""" + name + r"""\s*['"<]"""):
        m = re.search(pat, page, re.I)
        if m:
            return m.group(1)
    return ""


def collect_watch(index_page, csrf):
    """WATCH 규정의 원문을 한 번 받아 둔다. 첫 화면과 거기서 이어지는 목록 화면(최대 8곳)에서 번호를 찾고,
    못 찾으면 첫 화면 사본을 남겨 다음에 경로를 고칠 수 있게 한다. 받은 뒤의 개정은 최근개정 목록으로 수집한다."""
    path = ROOT / "data" / "watch.json"
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    today = datetime.now(KST).date()
    todo = [t for t in WATCH if not state.get(t, {}).get("id")
            and (today - datetime.fromisoformat(state.get(t, {}).get("tried", "2000-01-01")).date()).days >= 7]
    if not todo:
        return
    pages, seen = [("/out/index.do", index_page)], {"/out/index.do"}
    links = [u for u in re.findall(r"""['"]((?:/out|/web)/[A-Za-z0-9_/]+\.do)['"?]""", index_page)
             if not re.search(r"ViewPop|Download|login|logout|print|excel|save|delete|update|insert|regist|modify|proc", u, re.I)]
    for u in dict.fromkeys(links):
        if u in seen or len(pages) > 8:
            continue
        seen.add(u); time.sleep(2)
        try:
            pages.append((u, fetch(u, {"_csrf": csrf})))
        except Exception as e:
            print(f"목록 화면 실패 {u}: {e}", file=sys.stderr)
    for title in todo:
        rec = {"tried": today.isoformat(), "paths": [u for u, _ in pages]}
        for u, page in pages:
            bid = find_rule(title, page)
            if not bid:
                continue
            time.sleep(2)
            item = {"kind": "recent", "id": bid, "title": title, "date": today.isoformat()}
            save_full(item, fetch("/out/regulation/regulationViewPop.do", {"bookid": bid, "noformyn": "N", "_csrf": csrf}))
            if full_path(item).exists():
                rec.update(id=bid, found=u, file=full_path(item).name)
                break
        if "id" not in rec:
            for n, (u, page) in enumerate(pages):
                write_gz(FULL / f"nav_{n}.html.gz", f"<!-- {u} -->\n" + page)
            print(f"{title}의 번호를 찾지 못해 목록 화면 사본을 남김", file=sys.stderr)
        state[title] = rec
    path.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main():
    now = datetime.now(KST).isoformat(timespec="seconds")
    store = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {"source": BASE + "/out/index.do", "items": []}
    before = json.dumps(store["items"], ensure_ascii=False, sort_keys=True)
    known = {(i["kind"], i["id"]): i for i in store["items"]}

    index_page = fetch("/out/index.do")
    csrf, recent, notice = parse_index(index_page)
    if not recent and not notice:
        print("목록을 찾지 못했습니다. 법무포털 화면 구조가 바뀌었을 수 있습니다.", file=sys.stderr)
        sys.exit(1)

    for item in recent + notice:
        key = (item["kind"], item["id"])
        old = known.get(key)
        if old and old.get("date") == item["date"] and (old.get("body") is not None or old.get("changes") is not None) \
                and not old.get("pending") and ("pending" in old or item["kind"] == "notice" or item["date"] <= now[:10] and item["date"]) \
                and (not wants_full(item) or full_path(item).exists()):
            old["title"] = item["title"]
            continue
        time.sleep(2)
        try:
            extra = notice_detail(item, csrf) if item["kind"] == "notice" else recent_detail(item, csrf)
        except Exception as e:  # 상세 화면 실패는 목록만 저장하고 다음 실행에 다시 시도
            print(f"상세 수집 실패 {key}: {e}", file=sys.stderr)
            extra = {}
        if old and item["kind"] == "recent" and not extra.get("history"):  # 오류 화면이면 기존 내용을 지키고 다음에 다시 시도
            extra = {}
        merged = {**(old or {}), **item, **extra, "market": market_of(item["title"])}
        merged.setdefault("first_seen", now[:10])
        known[key] = merged

    budget = 40  # 한 번 실행에 받는 첨부 수 상한
    for item in recent + notice:
        try:
            budget = save_files(known[(item["kind"], item["id"])], csrf, budget)
        except Exception as e:
            print(f'첨부 수집 실패 {item["title"]}: {e}', file=sys.stderr)

    try:
        collect_watch(index_page, csrf)
    except Exception as e:
        print(f"추가 규정 수집 실패: {e}", file=sys.stderr)

    items = sorted(known.values(), key=lambda i: (i.get("date", ""), i["id"]), reverse=True)
    store["items"] = items
    after = json.dumps(items, ensure_ascii=False, sort_keys=True)
    if after != before:
        store["updated_at"] = now
        DATA.write_text(json.dumps(store, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"갱신: 항목 {len(items)}건")
    else:
        print("변경 없음")
    STATUS.write_text(json.dumps({"checked_at": now, "recent_on_page": len(recent), "notice_on_page": len(notice)}, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

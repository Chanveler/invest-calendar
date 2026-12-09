#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""투자 캘린더 — 구독용 .ics 5개를 만들어 GitHub Pages에 올림 (토큰 0).

  python3 build.py                 전부 다시 만들고 올림(매일 05:30 크론)
  python3 build.py --no-push       만들기만
  python3 build.py add <corpday|visit> <YYYY-MM-DD> "<제목>" ["<메모>"] [HH:MM]   콥데이·탐방 일정 추가
  python3 build.py week            다음 7일 일정(디스코드 주간 글 본문) 출력

캘린더: overseas(해외 실적) · kr(국내 실적) · macro(매크로) · corpday(콥데이) · visit(탐방)
"""
import os, re, sys, json, glob, time, hashlib, datetime, subprocess, urllib.request, urllib.parse
from zoneinfo import ZoneInfo

BASE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(BASE, "docs")
DATA = os.path.join(BASE, "data")
KST = ZoneInfo("Asia/Seoul"); ET = ZoneInfo("America/New_York")
TODAY = datetime.datetime.now(KST).date()
SITE = "https://chanveler.github.io/invest-calendar"
CALS = {"overseas": "해외 실적", "kr": "국내 실적", "macro": "매크로", "corpday": "콥데이", "visit": "탐방"}
OVERSEAS = os.path.expanduser("~/Claude/11. 해외 기업 분석/캘린더/data/companies.json")
ALIAS = {"HD현대건설기계": "HD건설기계", "KC텍": "케이씨텍", "LIG넥스원": "LIG디펜스앤에어로스페이스",
         "LS일렉트릭": "엘에스일렉트릭", "SKIET": "SK아이이테크놀로지", "에스에프에이": "SFA",
         "와이지원": "와이지-원", "포스코홀딩스": "POSCO홀딩스", "현대차": "현대자동차", "효성첨단소재": "HS효성첨단소재", "LG CNS": "LG씨엔에스"}
os.makedirs(DOCS, exist_ok=True); os.makedirs(os.path.join(DATA, "dart"), exist_ok=True)


# ───────────────────────── ICS
def esc(s):
    return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    b = line.encode("utf-8")
    if len(b) <= 74:
        return line
    out, cur = [], b""
    for ch in line:
        c = ch.encode("utf-8")
        if len(cur) + len(c) > 74:
            out.append(cur.decode("utf-8")); cur = b" "
        cur += c
    out.append(cur.decode("utf-8"))
    return "\r\n".join(out)


def ics(cal, events):
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//chanveler//invest-calendar//KO", "CALSCALE:GREGORIAN",
         "METHOD:PUBLISH", f"X-WR-CALNAME:{CALS[cal]}", "X-WR-TIMEZONE:Asia/Seoul",
         "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for e in sorted(events, key=lambda e: (e["date"], e["title"])):
        uid = hashlib.md5(f"{cal}|{e['key']}".encode()).hexdigest() + "@invest-calendar"
        L += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}"]
        if e.get("dt"):                                # 시각 있는 일정(UTC)
            s = e["dt"].astimezone(datetime.timezone.utc)
            L += [f"DTSTART:{s:%Y%m%dT%H%M%SZ}", f"DTEND:{s + datetime.timedelta(minutes=e.get('min', 30)):%Y%m%dT%H%M%SZ}"]
        else:                                          # 종일 일정(한국 날짜)
            d = e["date"]
            L += [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + datetime.timedelta(days=1):%Y%m%d}",
                  "TRANSP:TRANSPARENT"]
        L.append(f"SUMMARY:{esc(e['title'])}")
        if e.get("desc"):
            L.append(f"DESCRIPTION:{esc(e['desc'])}")
        if e.get("url"):
            L.append(f"URL:{e['url']}")
        L.append("END:VEVENT")
    L.append("END:VCALENDAR")
    return "\r\n".join(fold(x) for x in L) + "\r\n"


def D(s):
    return datetime.date.fromisoformat(s)


# ───────────────────────── 해외 실적
def overseas():
    c = json.load(open(OVERSEAS, encoding="utf-8"))
    sec = c.get("sectors", {})
    ev = []
    for x in c["companies"]:
        for q in x.get("quarters") or []:
            ds = q.get("dateKST") or q.get("dateLocal")
            if not ds:
                continue
            d = D(ds)
            if d < TODAY - datetime.timedelta(days=120):
                continue
            est = q.get("status") != "confirmed"
            ses = {"BMO": "장 전", "AMC": "장 후"}.get(q.get("session") or "", "")
            ko = ", ".join(f"{k['name']}({k.get('note', '')})" for k in (x.get("koChain") or [])[:4])
            desc = [f"{x['nameEn']} · {x['displayTicker']} · {sec.get(x['sector'], {}).get('ko', '')}",
                    f"분기 {q['calQuarter']}" + (f" · 현지 {ses}" if ses else "") + (" · 날짜 추정(확정되면 바뀜)" if est else " · 확정"),
                    f"왜 보나: {x.get('why', '')}"]
            if ko:
                desc.append(f"관련 국내 기업: {ko}")
            ev.append({"key": f"{x['id']}|{q['calQuarter']}", "date": d,
                       "title": f"{'(예상) ' if est else ''}{x['nameKo']} {q['calQuarter'][2:]} 실적",
                       "desc": "\n".join(desc), "url": x.get("irUrl")})
    return ev


# ───────────────────────── 국내 실적 (DART)
def dart_key():
    return open(os.path.expanduser("~/.opendart_key")).read().strip()


def universe():
    L = json.load(open(os.path.join(DATA, "dart_listed.json"), encoding="utf-8"))
    names = {}
    for f in glob.glob(os.path.expanduser("~/Claude/10. 국내 기업 분석/reports/*/*_종합리포트.html")):
        names.setdefault(os.path.basename(f).split("_")[0], set()).add("기업분석 리포트")
    for f in glob.glob(os.path.expanduser("~/Claude/70. 섹터 백과/IR·탐방·세미나 원문/*/*/*정리.md")):
        names.setdefault(f.split("/")[-2], set()).add("IR·탐방 정리")
    for x in json.load(open(OVERSEAS, encoding="utf-8"))["companies"]:
        for k in x.get("koChain") or []:
            names.setdefault(k["name"], set()).add("해외 밸류체인")
    extra = os.path.join(DATA, "kr_extra.json")                 # 손으로 더하는 종목
    for n in (json.load(open(extra, encoding="utf-8")) if os.path.exists(extra) else []):
        names.setdefault(n, set()).add("직접 추가")
    out, miss = {}, []
    for n, s in names.items():
        m = ALIAS.get(n, n)
        if m in L:
            o = out.setdefault(m, {"corp_code": L[m][0], "code": L[m][1], "src": set()})
            o["src"] |= s
        else:
            miss.append(n)
    json.dump({k: {**v, "src": sorted(v["src"])} for k, v in out.items()},
              open(os.path.join(DATA, "kr_universe.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out, sorted(miss)


def dart_list(cc, ty, bgn):
    p = os.path.join(DATA, "dart", f"{cc}_{ty}.json")
    if os.path.exists(p) and time.time() - os.path.getmtime(p) < 20 * 3600:
        return json.load(open(p))
    rows, page = [], 1
    while True:
        q = urllib.parse.urlencode({"crtfc_key": dart_key(), "corp_code": cc, "bgn_de": bgn,
                                    "end_de": TODAY.strftime("%Y%m%d"), "pblntf_ty": ty, "page_no": page, "page_count": 100})
        r = json.load(urllib.request.urlopen("https://opendart.fss.or.kr/api/list.json?" + q, timeout=30))
        if r.get("status") not in ("000", "013"):
            raise RuntimeError(r)
        rows += r.get("list", [])
        if page >= int(r.get("total_page", 1) or 1):
            break
        page += 1
    json.dump(rows, open(p, "w"))
    time.sleep(0.15)
    return rows


def ir_date(rcept_no):
    """IR 개최 안내공시 본문에서 개최일을 뽑음(캐시)."""
    cp = os.path.join(DATA, "dart", "ir_dates.json")
    cache = json.load(open(cp)) if os.path.exists(cp) else {}
    if rcept_no in cache:
        return cache[rcept_no]
    import zipfile, io
    try:
        z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(
            f"https://opendart.fss.or.kr/api/document.xml?crtfc_key={dart_key()}&rcept_no={rcept_no}", timeout=30).read()))
        t = re.sub(r"<[^>]+>", " ", z.read(z.namelist()[0]).decode("utf-8", "ignore"))
        t = re.sub(r"\s+", " ", t)
        i = t.find("일시"); seg = t[i:i + 200] if i >= 0 else t[:2000]
        m = re.search(r"(20\d\d)\s*[-.년]\s*(\d{1,2})\s*[-.월]\s*(\d{1,2})", seg)
        v = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else None
    except Exception:
        v = None
    cache[rcept_no] = v
    json.dump(cache, open(cp, "w"))
    return v


def quarter_of(d):
    """잠정실적 공시일 → 대상 분기. 분기 실적 철이 아니면 None(월별 매출 공시 등은 버림)."""
    m = d.month
    if m in (1, 2, 3):
        return f"{d.year - 1}Q4" if (m, d.day) >= (1, 5) else None
    return {4: f"{d.year}Q1", 5: f"{d.year}Q1", 7: f"{d.year}Q2", 8: f"{d.year}Q2",
            10: f"{d.year}Q3", 11: f"{d.year}Q3"}.get(m)


def kr():
    uni, miss = universe()
    ev = []
    for name, u in sorted(uni.items()):
        cc = u["corp_code"]
        try:
            rows = dart_list(cc, "I", "20250101")
        except Exception as e:
            print("DART 실패", name, e, file=sys.stderr); continue
        src = ", ".join(u["src"])
        rows = [r for r in rows if "정정" not in r["report_nm"]]
        pre = [r for r in rows if "영업(잠정)실적" in r["report_nm"]]
        if any("연결" in r["report_nm"] for r in pre):      # 연결 기준이 있으면 그것만(별도 월별 매출 공시 제외)
            pre = [r for r in pre if "연결" in r["report_nm"]]
        byq = {}
        for r in pre:
            d = D(f"{r['rcept_dt'][:4]}-{r['rcept_dt'][4:6]}-{r['rcept_dt'][6:]}")
            q = quarter_of(d)
            if q:
                byq.setdefault(q, []).append((d, r["rcept_no"]))
        have = {}
        for q, lst in byq.items():
            lst = sorted(set(lst))
            first = lst[0]
            second = next((x for x in lst if (x[0] - first[0]).days >= 7), None)   # 잠정 뒤 실적발표가 따로 있는 회사
            have[q] = (first[0], second[0] if second else None)
            for kind, x in (("잠정실적", first), ("실적발표", second)):
                if x and x[0] >= TODAY - datetime.timedelta(days=120):
                    ev.append({"key": f"{cc}|{kind}|{q}", "date": x[0], "title": f"{name} {q[2:]} {kind}",
                               "desc": f"종목코드 {u['code']} · 공시 완료\n목록: {src}",
                               "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={x[1]}"})
        for r in rows:
            nm = r["report_nm"]
            d = D(f"{r['rcept_dt'][:4]}-{r['rcept_dt'][4:6]}-{r['rcept_dt'][6:]}")
            if "기업설명회" in nm and d >= TODAY - datetime.timedelta(days=60):
                ds = ir_date(r["rcept_no"])
                if ds and D(ds) >= TODAY - datetime.timedelta(days=30):
                    ev.append({"key": f"{cc}|IR|{ds}", "date": D(ds), "title": f"{name} 기업설명회(IR)",
                               "desc": f"종목코드 {u['code']} · DART 안내공시 기준 확정\n목록: {src}",
                               "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={r['rcept_no']}"})
        # 예상: 작년 같은 분기 발표일 + 364일(같은 요일). 이미 발표됐거나 그 근처에 IR이 잡혔으면 넣지 않음
        for q, (d1, d2) in list(have.items()):
            nq = f"{int(q[:4]) + 1}{q[4:]}"
            if nq in have:
                continue
            for kind, d in (("잠정실적", d1), ("실적발표", d2)):
                if not d:
                    continue
                nd = d + datetime.timedelta(days=364)
                if nd < TODAY:
                    continue
                if kind == "실적발표" and any(e["key"].startswith(f"{cc}|IR|") and abs((e["date"] - nd).days) <= 20 for e in ev):
                    continue
                ev.append({"key": f"{cc}|E{kind}|{nq}", "date": nd, "title": f"(예상) {name} {nq[2:]} {kind}",
                           "desc": f"종목코드 {u['code']} · 작년 같은 분기 {kind}일({d})을 기준으로 한 추정. DART 공시가 나오면 확정으로 바뀜\n목록: {src}"})
    print(f"국내 유니버스 {len(uni)}곳, DART 이름 못 찾음 {len(miss)}: {miss}", file=sys.stderr)
    return ev


# ───────────────────────── 매크로
def macro():
    m = json.load(open(os.path.join(BASE, "macro.json"), encoding="utf-8"))
    ev = []

    def at(ds, hh, mm, tz):
        return datetime.datetime.combine(D(ds), datetime.time(hh, mm), tz)
    for ds in m["fomc"]["결정일_ET_14시"]:
        dt = at(ds, 14, 0, ET)
        ev.append({"key": f"fomc|{ds}", "date": dt.astimezone(KST).date(), "dt": dt, "min": 60,
                   "title": "FOMC 금리 결정", "desc": f"발표 14:00 ET, 의장 회견 14:30 ET\n출처: {m['fomc']['출처']}"})
    for ds in m["fomc"]["전략회의"]:
        ev.append({"key": f"fomcs|{ds}", "date": D(ds), "title": "FOMC 전략 회의(금리 결정 없음)",
                   "desc": f"출처: {m['fomc']['출처']}"})
    for k, t in (("cpi_ET_0830", "미국 CPI"), ("고용_ET_0830", "미국 고용지표")):
        for ds in m["bls"][k]:
            dt = at(ds, 8, 30, ET)
            ev.append({"key": f"{k}|{ds}", "date": dt.astimezone(KST).date(), "dt": dt,
                       "title": t, "desc": f"발표 08:30 ET\n출처: {m['bls']['출처']}"})
    for ds in m["bok"]["통화정책방향_결정"]:
        dt = at(ds, 10, 0, KST)          # 결정문 공개 시각 관례(오전), 총재 기자간담회는 이후
        ev.append({"key": f"bok|{ds}", "date": D(ds), "dt": dt, "min": 60, "title": "한국은행 금통위 금리 결정",
                   "desc": f"통화정책방향 결정회의(결정문 오전 공개 후 총재 기자간담회)\n출처: {m['bok']['출처']}"})
    for ds in m["bok"]["금융안정회의"]:
        ev.append({"key": f"bokfs|{ds}", "date": D(ds), "title": "한국은행 금융안정회의(금리 결정 없음)",
                   "desc": f"출처: {m['bok']['출처']}"})
    for ym in m["kr_trade"]["월"]:
        ds = ym + "-01"
        ev.append({"key": f"trade|{ym}", "date": D(ds), "dt": at(ds, 9, 0, KST),
                   "title": "한국 수출입동향(전월)", "desc": m["kr_trade"]["출처"]})
    return [e for e in ev if e["date"] >= TODAY - datetime.timedelta(days=60)]


# ───────────────────────── 콥데이·탐방(손으로 추가)
MAN = os.path.join(DATA, "manual.json")


def manual(cal):
    rows = json.load(open(MAN, encoding="utf-8")) if os.path.exists(MAN) else []
    ev = []
    for r in rows:
        if r["cal"] != cal:
            continue
        e = {"key": r["id"], "date": D(r["date"]), "title": r["title"], "desc": r.get("memo", "")}
        if r.get("time"):
            hh, mm = map(int, r["time"].split(":"))
            e["dt"] = datetime.datetime.combine(e["date"], datetime.time(hh, mm), KST); e["min"] = 60
        ev.append(e)
    return ev


def add(cal, ds, title, memo="", tm=None):
    assert cal in ("corpday", "visit"), "corpday 또는 visit"
    D(ds)
    rows = json.load(open(MAN, encoding="utf-8")) if os.path.exists(MAN) else []
    rid = hashlib.md5(f"{cal}|{ds}|{title}".encode()).hexdigest()[:12]
    rows = [r for r in rows if r["id"] != rid] + [{"id": rid, "cal": cal, "date": ds, "time": tm, "title": title, "memo": memo}]
    json.dump(rows, open(MAN, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return rid


# ───────────────────────── 만들기·올리기
def build_all():
    allev = {"overseas": overseas(), "kr": kr(), "macro": macro(), "corpday": manual("corpday"), "visit": manual("visit")}
    for cal, ev in allev.items():
        open(os.path.join(DOCS, f"{cal}.ics"), "w", encoding="utf-8", newline="").write(ics(cal, ev))
    json.dump({c: [{**e, "date": str(e["date"]), "dt": e["dt"].isoformat() if e.get("dt") else None} for e in ev]
               for c, ev in allev.items()}, open(os.path.join(DATA, "events.json"), "w", encoding="utf-8"), ensure_ascii=False)
    import shutil
    shutil.copy(os.path.join(DATA, "events.json"), os.path.join(DOCS, "events.json"))   # 웹 달력이 읽음
    rows = "".join(f"<tr><td>{CALS[c]}</td><td>{len(e)}</td><td><code>{SITE}/{c}.ics</code></td>"
                   f"<td><a href='webcal://chanveler.github.io/invest-calendar/{c}.ics'>애플 캘린더에 추가</a> · "
                   f"<a href='https://calendar.google.com/calendar/r?cid={urllib.parse.quote('webcal://chanveler.github.io/invest-calendar/' + c + '.ics')}'>구글 캘린더에 추가</a></td></tr>"
                   for c, e in allev.items())
    open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8").write(f"""<!doctype html><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>투자 캘린더</title>
<style>body{{font-family:-apple-system,'Apple SD Gothic Neo',sans-serif;background:#0f1319;color:#eef1f7;max-width:960px;margin:40px auto;padding:0 16px;line-height:1.6}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #2a3340;padding:8px;text-align:left}}a{{color:#8ab4ff}}code{{color:#cfd8e3;font-size:13px}}</style>
<h1>투자 캘린더</h1><p><a href='calendar.html'>달력으로 보기</a></p><p>구독하면 매일 새벽 자동으로 갱신됩니다(구글은 반나절~하루 늦게 반영).</p>
<table><tr><th>캘린더</th><th>일정 수</th><th>구독 주소</th><th>바로 추가</th></tr>{rows}</table>
<p>갱신: {datetime.datetime.now(KST):%Y-%m-%d %H:%M} KST</p>""")
    return {c: len(e) for c, e in allev.items()}


def push():
    def g(*a):
        return subprocess.run(["git", "-C", BASE, *a], capture_output=True, text=True)
    g("add", "-A")
    if g("diff", "--cached", "--quiet").returncode:
        g("commit", "-m", f"갱신 {datetime.datetime.now(KST):%Y-%m-%d %H:%M}")
        r = g("push", "-q", "origin", "main")
        if r.returncode:
            raise RuntimeError(r.stderr[-300:])


def week(days=7):
    ev = json.load(open(os.path.join(DATA, "events.json"), encoding="utf-8"))
    end = TODAY + datetime.timedelta(days=days)
    rows = []
    for c, es in ev.items():
        for e in es:
            d = D(e["date"])
            if TODAY <= d < end:
                t = datetime.datetime.fromisoformat(e["dt"]).astimezone(KST).strftime("%H:%M") if e.get("dt") else ""
                rows.append((d, t, CALS[c], e["title"]))
    W = "월화수목금토일"
    out = [f"## 이번 주 일정 ({TODAY:%m/%d}~{end - datetime.timedelta(days=1):%m/%d})"]
    for d in sorted({r[0] for r in rows}):
        out += ["", f"**{d:%m/%d}({W[d.weekday()]})**"]
        for _, t, c, ti in sorted(r for r in rows if r[0] == d):
            out.append(f"- [{c}] {ti}" + (f" · {t}" if t else ""))
    if len(out) == 1:
        out.append("일정 없음")
    return "\n".join(out)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "add":
        print(add(a[1], a[2], a[3], a[4] if len(a) > 4 else "", a[5] if len(a) > 5 else None))
        print(build_all()); push()
    elif a and a[0] == "week":
        print(week())
    else:
        print(build_all())
        if "--no-push" not in a:
            push()

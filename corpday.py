#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""증권사 콥데이 찾기 — DART 거래소공시에서 모든 상장사의 «기업설명회(IR) 개최» 안내공시를 훑어
본문의 후원기관(증권사)·행사명으로 «증권사 콥데이»만 골라냄. 토큰 0.

사용자 지시(2026-12-10): «일반 투자자라 Corporate day에만 참가 가능 → 증권사 콥데이 일정을 DART로 확정하면
어떤 기업들이 있는지 확인해 공유하고 달력에 넣어줘.»

  python3 corpday.py            스캔 + 새로 확정된 콥데이를 #투자-캘린더에 게시
  python3 corpday.py --list     다가오는 콥데이 출력만
"""
import os, re, io, sys, json, time, zipfile, datetime, urllib.request, urllib.parse
from zoneinfo import ZoneInfo

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
KST = ZoneInfo("Asia/Seoul")
TODAY = datetime.datetime.now(KST).date()
CACHE = os.path.join(DATA, "corpday_docs.json")       # rcept_no → 파싱 결과
SEEN = os.path.join(DATA, "corpday_posted.json")      # 디스코드에 올린 묶음 키
# 행사 이름에 이런 말이 있거나, 후원 증권사 이름이 목적에 들어 있으면 «증권사 행사»
EVENT = re.compile(r"Corporate\s*Day|코퍼레이트|콥데이|Conference|컨퍼런스|콘퍼런스|Forum|포럼|Summit|서밋|"
                   r"붐업\s*데이|Day\b|데이|IR\s*Day|Invest(or|ment)\s*(Day|Week)|Week", re.I)
NOT = re.compile(r"실적\s*발표|실적발표|컨퍼런스\s*콜|Conference\s*Call|NDR|Non[- ]?Deal", re.I)


def key():
    return open(os.path.expanduser("~/.opendart_key")).read().strip()


def dart_ir(days=45):
    rows, page = [], 1
    bgn = (TODAY - datetime.timedelta(days=days)).strftime("%Y%m%d")
    while True:
        q = urllib.parse.urlencode({"crtfc_key": key(), "bgn_de": bgn, "end_de": TODAY.strftime("%Y%m%d"),
                                    "pblntf_ty": "I", "page_no": page, "page_count": 100})
        r = json.load(urllib.request.urlopen("https://opendart.fss.or.kr/api/list.json?" + q, timeout=30))
        rows += r.get("list", [])
        if page >= int(r.get("total_page", 1) or 1):
            break
        page += 1; time.sleep(0.1)
    return [x for x in rows if "기업설명회" in x["report_nm"] and "정정" not in x["report_nm"] and x.get("stock_code")]


def field(t, *names):
    for n in names:
        m = re.search(rf"\d+\.\s*{n}\s*(.+?)\s+\d+\.\s", t)
        if m:
            return m.group(1).strip(" -")
    return ""


def parse(no):
    z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(
        f"https://opendart.fss.or.kr/api/document.xml?crtfc_key={key()}&rcept_no={no}", timeout=30).read()))
    t = re.sub(r"<[^>]+>", " ", z.read(z.namelist()[0]).decode("utf-8", "ignore"))
    import html as _h; t = _h.unescape(re.sub(r"\s+", " ", t))
    i = t.find("일시")
    seg = t[i:i + 300] if i >= 0 else t[:1500]
    ds = re.findall(r"(20\d\d)-(\d\d)-(\d\d)", seg)
    tm = re.search(r"\b(\d{1,2}:\d\d)\b", seg)
    return {"date": "-".join(ds[0]) if ds else None, "end": "-".join(ds[1]) if len(ds) > 1 else None,
            "time": tm.group(1) if tm else "",
            "broker": field(t, "후원기관"), "purpose": field(t, "개최목적", "실시목적"),
            "how": field(t, "개최방법", "실시방법"), "target": field(t, "참가 대상자", "대상자"),
            "place": field(t, "장소")}


def scan(days=45):
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    for x in dart_ir(days):
        no = x["rcept_no"]
        if no in cache:
            continue
        try:
            d = parse(no)
        except Exception as e:
            print("본문 실패", x["corp_name"], e, file=sys.stderr); continue
        d.update({"corp": x["corp_name"], "code": x["stock_code"], "rcept_dt": x["rcept_dt"],
                  "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={no}"})
        cache[no] = d
        time.sleep(0.12)
    json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
    return cache


def broker_of(d):
    txt = re.sub(r"\s+", "", " ".join([d.get("broker") or "", d.get("how") or "", d.get("purpose") or ""]))
    txt = txt.replace("IBK급융그룹", "IBK금융그룹").replace("IBK금융그룹", "IBK투자증권")
    names = re.findall(r"([가-힣A-Za-z&·.]{1,25}?(?:투자)?증권)", txt)
    names = [n for n in names if n not in ("투자증권", "증권")]
    return names[0] if names else ""


def _txt(d):
    return f"{d.get('purpose', '')} {d.get('how', '')}"


# 외국계 증권사 행사(해외 기관 대상) — 일반 투자자 참가 불가라 뺌(사용자 지시 2026-12-10)
FOREIGN = re.compile(r"Morgan|Stanley|모건|Macquarie|맥쿼리|JP|J\.P|제이피|Goldman|골드만|Citi|씨티|UBS|CLSA|Nomura|노무라|"
                     r"Jefferies|제프리스|HSBC|BofA|Merrill|메릴|BNP|Daiwa|다이와|Barclays|바클레이즈|Credit|CS|Mizuho|미즈호|"
                     r"SMBC|Bernstein|번스타인|Deutsche|도이치|Citigroup|Macq|외국계", re.I)


def is_corpday(d):
    """증권사 주관 행사만(사용자 지시: 일반 투자자가 갈 수 있는 증권사 콥데이). 1:1 NDR·실적발표·회사 자체 행사 제외."""
    b = broker_of(d)
    if not b or not d.get("date") or FOREIGN.search(b) or FOREIGN.search(d.get("broker") or ""):
        return False
    t = _txt(d)
    strong = re.search(r"Corporate|코퍼레이트|콥데이|붐업|Day|데이|Conference(?!\s*Call)|컨퍼런스(?!\s*콜)|콘퍼런스|Forum|포럼|Summit|서밋|Week", t, re.I)
    if NOT.search(t) and not re.search(r"Corporate|콥데이|붐업", t, re.I):
        return False
    return bool(strong)


def event_name(d):
    parts = (d.get("how", ""), d.get("purpose", ""))
    for pat in (r"Corporate|콥데이|붐업", r"Day|데이|Conference(?!\s*Call)|컨퍼런스(?!\s*콜)|Forum|포럼|Summit|Week"):
      for part in parts:
        if re.search(pat, part, re.I):
            return re.sub(r"\s*(참가|참석|참여|주관|개최)\s*$", "", part).strip(" '\"‘’“”-")[:60]
    return ""


def bkey(b):
    return re.sub(r"\s|투자|주식회사|\(주\)", "", b or "").replace("증권", "")


INVITES = os.path.join(DATA, "invites.json")     # 초대장 그림에서 읽은 행사(초대장이 가장 정확: BNK 12/2~4 DART 3곳 vs 초대장 11곳)
WEBADD = os.path.join(DATA, "corpday_web.json")  # 인터넷 검색으로 더 찾은 참가사 {"<날짜>|<증권사>": [{"corp","time","url"}]}


def groups(cache):
    G = {}

    def grp(date, broker):
        return G.setdefault((date, bkey(broker)), {"date": date, "broker": broker, "event": "", "place": "", "note": "", "cos": []})

    def add(g, corp, time_, how, url, src, no=None):
        for c in g["cos"]:
            if re.sub(r"\s", "", c["corp"]).lower() == re.sub(r"\s", "", corp).lower():
                if src not in c["src"]:
                    c["src"].append(src)
                c["time"] = c.get("time") or time_
                c["url"] = c.get("url") or url
                return
        g["cos"].append({"corp": corp, "time": time_, "how": how, "url": url, "src": [src], "no": no})

    for inv in (json.load(open(INVITES, encoding="utf-8")) if os.path.exists(INVITES) else []):
        for day in inv["days"]:
            g = grp(day["date"], inv["broker"])
            g["broker"], g["event"], g["place"] = inv["broker"], inv["event"], inv.get("place", "")
            g["note"] = inv.get("note", "")
            for c in day["cos"]:
                add(g, c["corp"], c.get("time"), "", "", "초대장")
    for no, d in cache.items():
        if not is_corpday(d):
            continue
        g = grp(d["date"], broker_of(d))
        if not g["event"] or (len(event_name(d)) > len(g["event"]) and "초대장" not in str(g["cos"])):
            g["event"] = g["event"] or event_name(d)
        add(g, d["corp"], d.get("time"), d.get("how"), d["url"], "DART", no)
    web = json.load(open(WEBADD, encoding="utf-8")) if os.path.exists(WEBADD) else {}
    for k, cos in web.items():
        date, broker = k.split("|", 1)
        g = grp(date, broker)
        for c in cos:
            add(g, c["corp"], c.get("time"), "", c.get("url", ""), "웹")
    out = sorted(G.values(), key=lambda g: (g["date"], -len(g["cos"])))
    for g in out:
        g["cos"].sort(key=lambda c: (c.get("time") or "99", c["corp"]))
    return out


def post_new(gs):
    sys.path.insert(0, os.path.expanduser("~/.hermes/scripts"))
    from daily_forum import api, split
    ch = open(os.path.join(DATA, "discord_channel.txt")).read().strip()
    seen = json.load(open(SEEN)) if os.path.exists(SEEN) else {}
    W = "월화수목금토일"
    new = []
    for g in gs:
        if g["date"] < str(TODAY):
            continue
        k = f"{g['date']}|{g['broker']}"
        names = sorted(c["corp"] for c in g["cos"])
        if seen.get(k) == names:
            continue
        added = [n for n in names if n not in (seen.get(k) or [])]
        new.append((g, added, k in seen)); seen[k] = names
    if not new:
        return 0
    L = ["## 새로 확인된 증권사 콥데이", "출처: 초대장(가장 정확) · DART 기업설명회 공시 · 웹. 링크가 있는 회사는 DART 원문(시간·장소·IR 자료 위치)."]
    for g, added, upd in new:
        d = datetime.date.fromisoformat(g["date"])
        L += ["", f"**{d:%m/%d}({W[d.weekday()]}) {g['broker']}**" + (f" · {g['event']}" if g["event"] else "")
              + (f" · 추가 {len(added)}곳" if upd else f" · {len(g['cos'])}곳") + (f" · {g['place']}" if g.get("place") else "")]
        if g.get("note"):
            L.append(f"(참고: {g['note']})")
        for c in g["cos"]:
            if upd and c["corp"] not in added:
                continue
            nm = f"[{c['corp']}](<{c['url']}>)" if c.get("url") else c["corp"]
            L.append(f"- {nm}" + (f" {c['time']}" if c.get("time") else "") + f" · {'·'.join(c['src'])}")
    for part in split("\n".join(L)):
        api("POST", f"/channels/{ch}/messages", {"content": part, "flags": 4})
    json.dump(seen, open(SEEN, "w"), ensure_ascii=False, indent=1)
    return len(new)


if __name__ == "__main__":
    gs = groups(scan())
    up = [g for g in gs if g["date"] >= str(TODAY)]
    if "--list" in sys.argv:
        for g in up:
            print(g["date"], g["broker"], "|", g["event"], "|", ", ".join(c["corp"] for c in g["cos"]))
    else:
        print("새 콥데이 묶음", post_new(gs))

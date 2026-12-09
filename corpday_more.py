#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""콥데이 참가사 보강 — 초대장 그림·인터넷 검색 대기열 (크론 문지기 + 기록 도구, 토큰 0).

  python3 corpday_more.py pending                  할 일 목록(바뀔 때만 에이전트가 깨어남)
      invite|<키>|<그림 경로>                         텔레그램 방에 올라온 콥데이 초대장으로 보이는 그림(OCR로 거름)
      web|<날짜>|<증권사>|<행사명>|<이미 아는 회사>     DART로 확정됐지만 초대장이 없는 다가오는 콥데이
  python3 corpday_more.py invite <키> [<읽은 결과.json>]   초대장 결과 기록(json 없으면 «초대장 아님»으로 처리)
      json 형식 = invites.json 한 항목: {"broker","event","place","note","days":[{"date","cos":[{"corp","time"}]}]}
  python3 corpday_more.py web "<날짜>|<증권사>" [<찾은 회사.json>]   [{"corp","time","url"}] (없으면 «더 못 찾음»)
"""
import os, re, sys, json, glob, hashlib, datetime
from zoneinfo import ZoneInfo

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
SRC = os.path.expanduser("~/Claude/50. 투자 정보 자료방/daily")
DONE = os.path.join(DATA, "invite_done.json")
WEBDONE = os.path.join(DATA, "corpday_websearched.json")
TODAY = datetime.datetime.now(ZoneInfo("Asia/Seoul")).date()
PAT = re.compile(r"Corporate|Corp\.?\s*Day|콥데이|코퍼레이트|Conference|컨퍼런스|붐업|Forum|포럼|Summit|서밋", re.I)
BRK = re.compile(r"증권|투자|Securities|Investment|NH|KB|BNK|IBK|meritz|DB|Hanwha|Samsung|Mirae", re.I)


def load(p, d):
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else d


def candidates():
    done, seen, out = load(DONE, {}), set(), []
    for f in sorted(glob.glob(f"{SRC}/*/ocr/*.txt")):
        if os.path.getmtime(f) < (datetime.datetime.now() - datetime.timedelta(days=21)).timestamp():
            continue
        t = open(f, errors="ignore").read()
        if not (PAT.search(t) and BRK.search(t)):
            continue
        h = hashlib.md5(re.sub(r"\W", "", t)[:300].encode()).hexdigest()[:12]     # 같은 그림이 여러 방에 올라와도 한 번만
        room, mid = f.split("/")[-3], os.path.basename(f).split(".")[0]
        key = f"{room}/{mid}"
        if key in done or h in done or h in seen:
            continue
        img = next(iter(glob.glob(f"{SRC}/{room}/media/{mid}.*")), "")
        if img:
            seen.add(h); out.append((key, h, img))
    return out


def web_pending():
    sys.path.insert(0, BASE)
    import corpday
    cache = load(os.path.join(DATA, "corpday_docs.json"), {})
    done = load(WEBDONE, {})
    out = []
    for g in corpday.groups(cache):
        if g["date"] < str(TODAY) or g["date"] > str(TODAY + datetime.timedelta(days=21)):
            continue
        if any("초대장" in c["src"] for c in g["cos"]):
            continue
        k = f"{g['date']}|{g['broker']}"
        if k in done:
            continue
        out.append((k, g["event"], ", ".join(c["corp"] for c in g["cos"])))
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "pending":
        for key, h, img in candidates():
            print(f"invite|{key}|{img}")
        for k, ev, cos in web_pending():
            print(f"web|{k}|{ev}|{cos}")
    elif a[0] == "invite":
        done = load(DONE, {})
        key = a[1]
        hit = [c for c in candidates() if c[0] == key]
        if len(a) > 2:
            inv = json.load(open(a[2], encoding="utf-8"))
            inv["image"] = key; inv.setdefault("src", "초대장(텔레그램)")
            invs = [x for x in load(os.path.join(DATA, "invites.json"), []) if x.get("image") != key]
            json.dump(invs + [inv], open(os.path.join(DATA, "invites.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            done[key] = "초대장"
        else:
            done[key] = "초대장 아님"
        if hit:
            done[hit[0][1]] = done[key]
        json.dump(done, open(DONE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("기록:", key, done[key])
    elif a[0] == "web":
        done = load(WEBDONE, {})
        k = a[1]
        if len(a) > 2:
            found = json.load(open(a[2], encoding="utf-8"))
            w = load(os.path.join(DATA, "corpday_web.json"), {})
            w[k] = w.get(k, []) + found
            json.dump(w, open(os.path.join(DATA, "corpday_web.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            done[k] = len(found)
        else:
            done[k] = 0
        json.dump(done, open(WEBDONE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("기록:", k, done[k])

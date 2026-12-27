#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""주간 표(일~토): 정기 작업 상태 + 시장 일정. 토큰 0.
  python3 week.py            docs/week.json·docs/img/week.png 만들기
  python3 week.py --live     바뀐 게 있을 때만 그림·디스코드 맨 위 메시지·사이트 갱신(10분마다 크론)
상태 근거: 글을 올리는 작업 = 그 날짜의 포럼 글, 글이 없는 작업 = 크론 실행 기록 파일.
"""
import os, re, sys, json, glob, fcntl, datetime, subprocess
sys.path.insert(0, os.path.expanduser("~/.hermes/scripts"))
import daily_forum as D
import render as R
from PIL import Image, ImageDraw

BASE = os.path.dirname(os.path.abspath(__file__))
KST = R.KST
H = os.path.expanduser("~/.hermes")
SITE = "https://chanveler.github.io"
TECH = "1584577922210070548"
CH = open(os.path.join(BASE, "data/discord_channel.txt")).read().strip()
ALL, WD, SAT = {0, 1, 2, 3, 4, 5, 6}, {0, 1, 2, 3, 4}, {1, 2, 3, 4, 5}      # 월=0
# (시각, 이름, 요일, 프로필, 크론 id, 글 찾는 방법, 글 없을 때 링크, 실행됐는데 글이 없을 때 문구)
TASKS = [
    ("06:45", "머니맵(미국·유럽)", SAT, "", "014be99d49d6", None, SITE + "/money-map/", ""),
    ("07:00", "주간 투자 일정", {0}, "", "fafe6af10c51", None, f"https://discord.com/channels/{D.GUILD}/{CH}", ""),
    ("07:30", "매크로 브리핑", ALL, "", "82b2dd675599", "macro", "", "글 없음"),
    ("08:00", "기술분석 주간 해석", {6}, "tech", "944490917983", "techw", "", "글 없음"),
    ("08:20", "3개월 이익 수정 순위", ALL, "", "17819d33de10", None, SITE + "/company-notes/rev.html", ""),
    ("08:40", "해외 실적", WD, "", "74137a958d79", "overseas", "", "새 실적 없음"),
    ("09:30", "산업 델타", ALL, "", "f3cefb549040", "delta", "", "새 글 없음"),
    ("18:00", "기업 리포트 정리", ALL, "", "71a83a65050d", "firm", "", "새 리포트 없음"),
    ("18:40", "머니맵(아시아)", WD, "", "08f73d17bdd2", None, SITE + "/money-map/", ""),
    ("19:05", "기술분석 일간", WD, "tech", "1f784b915c6c", "techd", "", "글 없음"),
    ("22:00", "섹터 자료 주간 보충", {6}, "", "9e913f44b7c4", None, "", ""),
]
# 2026-12-28부터 섹터 봇이 돌리는 작업: 본체 크론 id → 섹터 프로필 크론 id
MOVED = {"17819d33de10": "e98f8498b506", "f3cefb549040": "8466cded52e9", "9e913f44b7c4": "6ca3aa67a475"}
COL = {"완료": "#7ee787", "늦게 완료": "#ffb454", "진행 중": "#79c0ff", "안 됨": "#ff8a8a", "일부 실패": "#ff8a8a", "예정": "#eef1f7", "없음": "#c9d1dc"}
LATE = datetime.timedelta(hours=2)
BAD = re.compile(r"읽기 실패|command not found|Traceback|주간 메우기 실패")
KRX = dict(json.load(open(os.path.join(BASE, "macro.json"), encoding="utf-8"))["krx"]["일정"])


def fix_ids():
    """머니맵 크론은 이름으로 찾음(번호가 바뀌어도 따라가게)."""
    J = {j["name"]: j for j in json.load(open(H + "/cron/jobs.json"))["jobs"]}
    out = []
    for t in TASKS:
        t = list(t)
        for n, j in J.items():
            if (t[1] == "머니맵(미국·유럽)" and "머니맵 am" in n) or (t[1] == "머니맵(아시아)" and "머니맵 pm" in n):
                t[4] = j["id"]
        out.append(t)
    return out


def posts():
    """포럼 글 목록. 보관된 글도 잃지 않게 data/week_posts.json에 쌓음."""
    p = os.path.join(BASE, "data/week_posts.json")
    old = json.load(open(p)) if os.path.exists(p) else {}
    par = {v: k for k, v in D.FORUMS.items()}; par[TECH] = "기술"
    cs = D.api("GET", f"/guilds/{D.GUILD}/threads/active")["threads"]
    if not old:
        for f in par:
            cs += D.api("GET", f"/channels/{f}/threads/archived/public?limit=50")["threads"]
    lim = int((datetime.datetime.now(KST) - datetime.timedelta(days=25)).timestamp() * 1000)
    ts = lambda i: (int(i) >> 22) + 1420070400000
    act = {c["id"] for c in cs}
    for c in cs:
        if c["parent_id"] in par and ts(c["id"]) > lim:
            old[c["id"]] = {"f": par[c["parent_id"]], "n": c["name"], "t": ts(c["id"])}
    old = {k: v for k, v in old.items() if v["t"] > lim}
    json.dump(old, open(p, "w"), ensure_ascii=False)
    return [dict(v, id=k) for k, v in sorted(old.items(), key=lambda x: int(x[0]))]


def match(kind, d, P):
    y = d.strftime("%y%m%d"); md = d.strftime("%m/%d")
    f = {"macro": lambda p: p["f"] == "매크로" and f"{d.month}월 {d.day}일" in p["n"] and "아침 브리핑" in p["n"],
         "techw": lambda p: p["f"] == "기술" and p["n"].startswith(f"[주간] {md}"),
         "techd": lambda p: p["f"] == "기술" and p["n"].startswith(f"[일간] {md}"),
         "delta": lambda p: p["f"] == "산업" and f"{y} 델타" in p["n"],
         "firm": lambda p: "기업 리포트 정리" in p["n"] and y in p["n"],
         "overseas": lambda p: p["f"] == "해외기업" and datetime.datetime.fromtimestamp(p["t"] / 1000, KST).date() == d}[kind]
    return [p for p in P if not p["n"].startswith("(이전판)") and f(p)]


def runs(prof, jid):
    b = f"{H}/profiles/{prof}/cron/output" if prof else f"{H}/cron/output"
    r = []
    for f in glob.glob(f"{b}/{jid}/*.md"):
        m = re.match(r"(\d{4}-\d\d-\d\d)_(\d\d)-(\d\d)", os.path.basename(f))
        if m:
            r.append(datetime.datetime.fromisoformat(f"{m[1]}T{m[2]}:{m[3]}:00+09:00"))
    return sorted(r)


def broken(prof, jid, r):
    """글이 없는 작업: 실행 기록에 실패 흔적이 있으면 True"""
    b = f"{H}/profiles/{prof}/cron/output" if prof else f"{H}/cron/output"
    return any(BAD.search(re.split(r"^## Prompt", open(f, encoding="utf-8").read(), flags=re.M)[0])
               for f in glob.glob(f"{b}/{jid}/{r:%Y-%m-%d_%H-%M}-*.md"))


def born(prof, jid):
    f = f"{H}/profiles/{prof}/cron/jobs.json" if prof else H + "/cron/jobs.json"
    return next((str(j.get("created_at"))[:10] for j in json.load(open(f))["jobs"] if j["id"] == jid), "")


def last_bad(prof, jid):
    f = f"{H}/profiles/{prof}/cron/jobs.json" if prof else H + "/cron/jobs.json"
    for j in json.load(open(f))["jobs"]:
        if j["id"] == jid:
            return j.get("last_status") not in (None, "ok"), str(j.get("last_run_at"))[:10]
    return False, ""


def cell(t, d, P, now):
    hm, name, days, prof, jid, kind, link, empty = t
    if jid in MOVED and d >= datetime.date(2026, 12, 28):
        prof, jid = "sector", MOVED[jid]
    if d.weekday() not in days:
        return None
    due = datetime.datetime.combine(d, datetime.time.fromisoformat(hm), KST)
    nxt = due + datetime.timedelta(days=7)
    rs = runs(prof, jid)
    same = [r for r in rs if r.date() == d and r >= due - datetime.timedelta(minutes=5)]
    if kind:
        ps = match(kind, d, P)
        if ps:
            at = datetime.datetime.fromtimestamp(ps[0]["t"] / 1000, KST)
            return {"s": "늦게 완료" if at - due > LATE else "완료", "n": len(ps), "at": at.strftime("%m/%d %H:%M"),
                    "links": [[p["n"], f"https://discord.com/channels/{D.GUILD}/{p['id']}"] for p in ps]}
    if d.isoformat() < born(prof, jid):
        return None
    if kind == "techd" and "휴장" in KRX.get(d.isoformat(), ""):
        return {"s": "없음", "txt": "휴장"}
    if now < due:
        return {"s": "예정"}
    bad, when = last_bad(prof, jid)
    if same:
        if bad and when == d.isoformat():
            return {"s": "안 됨", "at": same[-1].strftime("%m/%d %H:%M")}
        r = same[0]
        if kind:
            return {"s": "없음", "txt": empty, "at": r.strftime("%m/%d %H:%M")}
        if broken(prof, jid, r):
            return {"s": "일부 실패", "at": r.strftime("%m/%d %H:%M")}
        return {"s": "늦게 완료" if r - due > LATE else "완료", "at": r.strftime("%m/%d %H:%M"), "links": [[name, link]] if link else []}
    if now - due < LATE:
        return {"s": "진행 중"}
    later = [r for r in rs if due < r < nxt]
    if not kind and later:                       # 늘 최신 상태로 덮는 작업은 뒤늦은 실행이 그날 몫을 채움
        return {"s": "늦게 완료", "at": later[0].strftime("%m/%d %H:%M"), "links": [[name, link]] if link else []}
    if kind in ("overseas", "firm") and later:   # 뒤늦은 실행이 지난 날짜까지 훑었는데 글이 없음 = 새 자료 없음
        return {"s": "없음", "txt": empty, "at": later[0].strftime("%m/%d %H:%M")}
    return {"s": "안 됨"}


def data():
    now = datetime.datetime.now(KST); td = now.date()
    sun = td - datetime.timedelta(days=(td.weekday() + 1) % 7)
    P, ev, T, W = posts(), R.load(), fix_ids(), []
    for k in (-1, 0, 1):
        ds = [sun + datetime.timedelta(days=7 * k + i) for i in range(7)]
        W.append({"days": [d.isoformat() for d in ds],
                  "market": [[[c, ("~" if e else "") + t] for c, t, e in sorted(ev.get(d, []), key=lambda x: (R.STY[x[0]][1], x[1]))] for d in ds],
                  "tasks": [{"hm": t[0], "name": t[1], "cells": [cell(t, d, P, now) for d in ds]} for t in T]})
    return {"weeks": W, "today": td.isoformat()}


def label(c):
    s = c.get("txt") or c["s"]
    if c.get("n", 1) > 1:
        s += f" {c['n']}개"
    return s


def png(w, today):
    LW, CW, RH = 300, 217, 58
    F = R.F
    nm = max([1] + [min(len(x), 6) for x in w["market"]])
    MH = max(70, 20 + nm * 26)
    HD, DH = 96, 50
    W_ = LW + CW * 7 + 20; Ht = HD + DH + MH + RH * len(w["tasks"]) + 60
    im = Image.new("RGB", (W_, Ht), R.BG); d = ImageDraw.Draw(im)
    a, b = (datetime.date.fromisoformat(w["days"][i]) for i in (0, 6))
    d.text((20, 24), f"이번 주 할 일  {a.month}/{a.day}(일) ~ {b.month}/{b.day}(토)", font=F(40, True), fill=R.INK)
    d.text((W_ - 20 - d.textlength(TS(), font=F(22)), 42), TS(), font=F(22), fill=R.INK)

    def fit(s, f, m):
        if d.textlength(s, font=f) <= m:
            return s
        while d.textlength(s + "…", font=f) > m:
            s = s[:-1]
        return s + "…"
    for i, x in enumerate(w["days"]):
        q = datetime.date.fromisoformat(x); x0 = LW + CW * i
        d.text((x0 + 12, HD + 8), f"{'일월화수목금토'[i]} {q.month}/{q.day}", font=F(26, True),
               fill="#ff8a8a" if i == 0 else "#8ab4ff" if i == 6 else R.INK)
    y = HD + DH
    d.rectangle((10, y, W_ - 10, y + MH), fill="#1d2430")
    d.text((22, y + 14), "시장 일정", font=F(24, True), fill=R.INK)
    for i, es in enumerate(w["market"]):
        show = es if len(es) <= 6 else es[:5]
        for k, (c, t) in enumerate(show):
            d.text((LW + CW * i + 12, y + 10 + k * 26), fit(t, F(20), CW - 20), font=F(20), fill=R.STY[c][0])
        if len(es) > 6:
            d.text((LW + CW * i + 12, y + 10 + 5 * 26), f"외 {len(es) - 5}건", font=F(20), fill=R.INK)
    y += MH
    for r, t in enumerate(w["tasks"]):
        d.rectangle((10, y, W_ - 10, y + RH), fill=R.CARD if r % 2 == 0 else R.BG)
        d.text((22, y + 16), t["hm"], font=F(20), fill="#8ab4ff")
        d.text((84, y + 14), fit(t["name"], F(22, True), LW - 90), font=F(22, True), fill=R.INK)
        for i, c in enumerate(t["cells"]):
            if c:
                f = F(21, c["s"] != "예정")
                d.text((LW + CW * i + 12, y + 15), fit(label(c), f, CW - 20), font=f, fill=COL[c["s"]])
        y += RH
    for i in range(8):
        d.line((LW + CW * i, HD, LW + CW * i, y), fill=R.LINE)
    if today in w["days"]:
        i = w["days"].index(today)
        d.rectangle((LW + CW * i, HD, LW + CW * (i + 1), y), outline="#8ab4ff", width=4)
    d.text((20, y + 16), "결과 글 링크와 지난주·다음 주: chanveler.github.io/invest-calendar/calendar.html", font=F(21), fill=R.INK)
    p = os.path.join(R.OUT, "week.png"); im.save(p, optimize=True)
    return p


def TS():
    return datetime.datetime.now(KST).strftime("%m/%d %H:%M 기준")


def make():
    x = data(); p = os.path.join(BASE, "docs/week.json")
    old = json.load(open(p)) if os.path.exists(p) else {}
    ch = {k: old.get(k) for k in x} != x
    if ch:
        json.dump(dict(x, built=TS()), open(p, "w"), ensure_ascii=False)
        png(x["weeks"][1], x["today"])
    return ch


def top_images():
    t = R.TODAY; n = (t.replace(day=1) + datetime.timedelta(days=32))
    return [os.path.join(R.OUT, f) for f in ("week.png", f"{t:%Y-%m}.png", f"{n:%Y-%m}.png")]


def push_top():
    sys.path.insert(0, BASE)                  # ~/.hermes/scripts에도 같은 이름 파일이 있음
    from discord_post import GUIDE
    mid = open(os.path.join(BASE, "data/discord_top_msg.txt")).read().strip()
    D.api("PATCH", f"/channels/{CH}/messages/{mid}", {"content": GUIDE, "flags": 4, "attachments": []}, top_images())


if __name__ == "__main__":
    os.chdir(BASE)
    lk = open(os.path.join(BASE, "data/.week.lock"), "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(0)
    ch = make()
    if "--live" in sys.argv:
        flag = os.path.join(BASE, "data/.week_pending")      # 실패하면 남아 다음 회차에 다시 시도
        if ch:
            open(flag, "w").close()
        if os.path.exists(flag):
            push_top()
            os.remove(flag)
            subprocess.run(["git", "add", "docs/week.json", "docs/img/week.png", "docs/calendar.html"], check=True)
            subprocess.run(["git", "commit", "-qm", "주간 표 " + TS(), "--", "docs/week.json", "docs/img/week.png", "docs/calendar.html"])
        if subprocess.run(["git", "log", "origin/main..HEAD", "--oneline"], capture_output=True, text=True).stdout.strip():
            r = subprocess.run(["git", "push", "-q", "origin", "main"], capture_output=True, text=True)
            if r.returncode:
                print("투자 캘린더 주간 표 배포 실패:", r.stderr[-300:])
    else:
        print("바뀜" if ch else "그대로")

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""달력 그림(이번 달·다음 달 PNG) + 디스코드 #투자-캘린더 맨 위 메시지 갱신. 토큰 0.
  python3 render.py            그림 만들기 + 디스코드 맨 위 메시지 교체
  python3 render.py --no-post  그림만
"""
import os, sys, json, calendar, datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "docs", "img"); os.makedirs(OUT, exist_ok=True)
KST = ZoneInfo("Asia/Seoul")
TODAY = datetime.datetime.now(KST).date()
FONT = "/System/Library/Fonts/AppleSDGothicNeo.ttc"
F = lambda s, bold=False: ImageFont.truetype(FONT, s, index=6 if bold else 0)
# 캘린더별 색(어두운 배경 위 대비 확보) · 우선순위(작을수록 먼저)
STY = {"macro": ("#ffb454", 0, "매크로"), "corpday": ("#c792ea", 1, "콥데이"), "visit": ("#ff7eb6", 1, "탐방"),
       "kr": ("#7ee787", 2, "국내 실적"), "overseas": ("#79c0ff", 3, "해외 실적")}
BG, CARD, INK, LINE, DIM = "#0f1319", "#161b23", "#eef1f7", "#2a3340", "#c9d1dc"
W, HEAD, DOWH, CELLH, PAD = 1820, 120, 44, 232, 10
CW = W // 7


def short(e):
    t = e["title"].replace("(예상) ", "")
    for a, b in ((" 잠정실적", " 잠정"), ("콥데이 · ", ""), (" 실적발표", " 실적"), (" 기업설명회(IR)", " IR"), (" 금리 결정", ""), ("국내 증시 휴장", "휴장"), ("12월 결산 배당락일", "배당락일"),
                 ("한국은행 금통위", "금통위"), ("한국은행 금융안정회의(금리 결정 없음)", "금융안정회의"),
                 ("한국 수출입동향(전월)", "수출입동향"), ("FOMC 전략 회의(금리 결정 없음)", "FOMC 전략회의")):
        t = t.replace(a, b)
    import re
    t = re.sub(r" \d\dQ\d", "", t)            # 분기 표기는 칸에서 뺌(달력 날짜로 충분)
    return t, e["title"].startswith("(예상)")


def month_img(y, m, ev):
    days = calendar.Calendar(firstweekday=6).monthdatescalendar(y, m)     # 일요일 시작
    H = HEAD + DOWH + CELLH * len(days) + 70
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    d.text((24, 26), f"{y}년 {m}월 투자 캘린더", font=F(46, True), fill=INK)
    x = W - 24
    for cal in ("overseas", "kr", "macro", "visit", "corpday"):         # 범례(오른쪽부터)
        c, _, name = STY[cal]
        tw = d.textlength(name, font=F(24)); x -= tw
        d.text((x, 44), name, font=F(24), fill=INK); x -= 26
        d.rounded_rectangle((x, 48, x + 18, 66), 4, fill=c); x -= 26
    for i, w in enumerate("일월화수목금토"):
        d.text((i * CW + PAD, HEAD + 6), w, font=F(26, True), fill="#ff8a8a" if i == 0 else ("#8ab4ff" if i == 6 else INK))
    fs, lh = F(20), 25
    for r, wk in enumerate(days):
        for c, day in enumerate(wk):
            x0, y0 = c * CW, HEAD + DOWH + r * CELLH
            inm = day.month == m
            d.rectangle((x0 + 2, y0 + 2, x0 + CW - 2, y0 + CELLH - 2), fill=CARD if inm else BG,
                        outline="#8ab4ff" if day == TODAY else LINE, width=3 if day == TODAY else 1)
            if not inm:
                continue
            d.text((x0 + PAD, y0 + 6), str(day.day), font=F(26, True), fill=INK)
            items = sorted(ev.get(day, []), key=lambda t: (STY[t[0]][1], t[2], t[1]))
            maxn = (CELLH - 44) // lh
            show = items if len(items) <= maxn else items[:maxn - 1]
            yy = y0 + 42
            for cal, txt, est in show:
                col = STY[cal][0]
                d.rounded_rectangle((x0 + PAD, yy + 7, x0 + PAD + 8, yy + 19), 2, fill=col)
                s = ("~" if est else "") + txt
                while d.textlength(s, font=fs) > CW - PAD * 2 - 16 and len(s) > 2:
                    s = s[:-1]
                d.text((x0 + PAD + 14, yy), s, font=fs, fill=col)
                yy += lh
            if len(items) > len(show):
                d.text((x0 + PAD + 14, yy), f"외 {len(items) - len(show)}건", font=fs, fill=INK)
    d.text((24, H - 52), "~ = 예상일(작년 같은 분기 기준, 공시되면 확정)   전체 목록: chanveler.github.io/invest-calendar/calendar.html",
           font=F(22), fill=DIM)
    p = os.path.join(OUT, f"{y}-{m:02d}.png")
    im.save(p, optimize=True)
    return p


def load():
    raw = json.load(open(os.path.join(BASE, "data", "events.json"), encoding="utf-8"))
    ev = {}
    for cal, es in raw.items():
        for e in es:
            day = datetime.datetime.fromisoformat(e["dt"]).astimezone(KST).date() if e.get("dt") else datetime.date.fromisoformat(e["date"])
            t, est = short(e)
            ev.setdefault(day, []).append((cal, t, est))
    return ev


def render():
    ev = load()
    y, m = TODAY.year, TODAY.month
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return [month_img(y, m, ev), month_img(ny, nm, ev)]


if __name__ == "__main__":
    ps = render(); print(ps)
    if "--no-post" not in sys.argv:
        sys.path.insert(0, os.path.expanduser("~/.hermes/scripts"))
        from daily_forum import api
        sys.path.insert(0, BASE)
        from discord_post import GUIDE, CH
        mid = open(os.path.join(BASE, "data", "discord_top_msg.txt")).read().strip()
        api("PATCH", f"/channels/{CH}/messages/{mid}", {"content": GUIDE, "flags": 4, "attachments": []}, [os.path.join(OUT, "week.png")] * os.path.exists(os.path.join(OUT, "week.png")) + ps)
        print("디스코드 맨 위 메시지 갱신")

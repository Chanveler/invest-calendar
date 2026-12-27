#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""#투자-캘린더 채널 — 안내 글(고정) 게시 / 주간 일정 게시. 토큰 0.
  python3 discord_post.py guide     안내 글 올리고 고정(한 번)
  python3 discord_post.py week      이번 주 일정 글(월요일 07:00 크론)
"""
import os, sys, subprocess
sys.path.insert(0, os.path.expanduser("~/.hermes/scripts"))
from daily_forum import api, split
BASE = os.path.dirname(os.path.abspath(__file__))
CH = open(os.path.join(BASE, "data/discord_channel.txt")).read().strip()
SITE = "https://chanveler.github.io/invest-calendar"
NAMES = [("overseas", "해외 실적", "해외 기업 282개사 실적 발표일, 관련 국내 기업"),
         ("kr", "국내 실적", "삼성전자·SK하이닉스 잠정실적·실적발표"),
         ("macro", "매크로", "FOMC, 미국 CPI·고용, 한국은행 금통위, 한국 수출입동향"),
         ("corpday", "콥데이", "DART 기업설명회 공시에서 고른 증권사 주관 콥데이(매일 새벽 확인, 새로 잡히면 이 채널에 공유) + 공유해 주시는 일정"),
         ("visit", "탐방", "공유해 주시는 탐방 일정")]

GUIDE = "\n".join(
    ["## 투자 캘린더", "", f"아래 그림 = 이번 주 할 일 표(작업이 끝날 때마다 갱신)와 이번 달·다음 달 달력(매일 05:30 갱신). 결과 글 링크와 전체 일정 보기: <{SITE}/calendar.html>", "", "**구독 방법**", "캘린더 5개를 따로 구독하면 색을 다르게 정하고 켜고 끌 수 있습니다. 매일 05:30에 자동 갱신됩니다.", ""]
    + [f"**{i}. {n}**: {d}\n<{SITE}/{c}.ics>" for i, (c, n, d) in enumerate(NAMES, 1)]
    + ["", "**구글 캘린더(PC)**: 왼쪽 «다른 캘린더» 옆 + → «URL로 추가» → 위 주소 붙여넣기. 휴대폰에는 자동으로 따라옵니다. 반영은 반나절~하루 늦습니다.",
       "**애플 캘린더(아이폰)**: 설정 → 캘린더 → 계정 → 계정 추가 → 기타 → «구독 캘린더 추가» → 위 주소. 맥은 캘린더 앱 «파일 → 새로운 캘린더 구독». 갱신 주기는 직접 정할 수 있습니다.",
       f"**한 번에 누르기**: <{SITE}/> 에서 캘린더마다 «애플·구글에 추가» 버튼",
       "", "읽기 전용입니다. 이름 앞 «(예상)»은 작년 같은 분기 발표일로 잡은 날짜이고, 회사가 공시하면 확정일로 바뀝니다.",
       "콥데이·탐방 일정은 채팅으로 보내 주시면 넣습니다."])

if __name__ == "__main__":
    if sys.argv[1] == "guide":
        m = api("POST", f"/channels/{CH}/messages", {"content": GUIDE, "flags": 4})
        api("PUT", f"/channels/{CH}/pins/{m['id']}")
        print(m["id"])
    elif sys.argv[1] == "week":
        body = subprocess.run([sys.executable, os.path.join(BASE, "build.py"), "week"], capture_output=True, text=True).stdout
        for p in split(body.strip()):
            api("POST", f"/channels/{CH}/messages", {"content": p, "flags": 4})
        print("ok")

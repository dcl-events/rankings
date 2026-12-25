#!/usr/bin/env python3
"""DCL抽選会：朝のTikTokルーティン最後に呼ぶ。エントリー(参加)の増加を Slack 用文面にする。
  python3 slack_post.py          → ===PARENT=== / ===THREAD=== を出す（状態は変えない）
  python3 slack_post.py --commit → 投稿できた後に呼ぶ。今回の参加者を「投稿済み」に記録
本番開始(12/27)を過ぎたら何も出さずに SKIP と出す。"""
import json, os, sys, datetime as dt
D = os.path.dirname(os.path.abspath(__file__))
SP = os.path.join(D, "posted_entries.json")
today = dt.date.today()
if today > dt.date(2026, 12, 27): print("SKIP"); sys.exit(0)
s = open(os.path.join(D, "data_embed.js"), encoding="utf-8").read()
R = json.loads(s[s.index("rounds:[") + 8: s.index("],\ncalc")])
ent = {x["id"]: x["name"] for x in R["livers"] if x.get("e")}
old = json.load(open(SP)) if os.path.exists(SP) else []
if "--commit" in sys.argv:
    json.dump(sorted(ent), open(SP, "w")); print("committed", len(ent)); sys.exit(0)
new = [ent[i] for i in ent if i not in set(old)]
md = f"{today.month}/{today.day}"
print("===PARENT===")
print(f"🎍ゆく年くる年キャンペーン　🎍\nDCL抽選会 エントリー状況（{md}）\n参加 {len(ent)}人（前回から +{len(new)}人）｜締切 12/26(土)23:59")
print("===THREAD===")
body = "🆕 新しくエントリーした人\n" + ("\n".join("・" + n for n in new) if new else "（なし）")
body += "\n\n📋 エントリー管理シート（ストーリー✅はここで）\nhttps://docs.google.com/spreadsheets/d/1A-WSX4mteR-E5kY8V82dTUqoTcD0GDLA0Uq0qiDTzh4/edit#gid=679627492"
body += "\n🎫 抽選券ページ\nhttps://dcl-events.github.io/rankings/lottery-9c2100c99fbb3d8d/"
print(body)

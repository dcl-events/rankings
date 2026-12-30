#!/usr/bin/env python3
"""DCL抽選会：朝のTikTokルーティン最後に呼ぶ。エントリー(参加)の増加を Slack 用文面にする。
  python3 slack_post.py          → ===PARENT=== / ===THREAD=== を出す（状態は変えない）
  python3 slack_post.py --commit → 投稿できた後に呼ぶ。今回の参加者を「投稿済み」に記録
本番開始(12/27)を過ぎたら何も出さずに SKIP と出す。"""
import json, os, sys, datetime as dt
D = os.path.dirname(os.path.abspath(__file__))
SP = os.path.join(D, "posted_entries.json")
today = dt.date.today()
s = open(os.path.join(D, "data_embed.js"), encoding="utf-8").read()
R = json.loads(s[s.index("rounds:[") + 8: s.index("],\ncalc")])
if today > dt.date(2026, 12, 27):
    # 本番期間：掲載者（参加＋ストーリー✅＋1枚以上）を投稿。前回投稿と同じ集計日なら SKIP
    LP = os.path.join(D, "posted_listed.json")
    f = R.get("filled", 0)
    def tk(l):
        ds = l["daily"][:f]
        return sum(1 for x in ds if x["min"] >= 60) + sum(x["hm"] for x in ds) // 10
    rows = sorted(((tk(l), l) for l in R["livers"] if l.get("e") and l.get("s")), key=lambda t: -t[0])
    zero = [l for t, l in rows if t < 1]
    rows = [(t, l) for t, l in rows if t >= 1]
    prev = json.load(open(LP)) if os.path.exists(LP) else {"asof": "", "ids": []}
    if not f or prev.get("asof") == R.get("asof"): print("SKIP"); sys.exit(0)
    if "--commit" in sys.argv:
        json.dump({"asof": R["asof"], "ids": [l["id"] for _, l in rows]}, open(LP, "w"), ensure_ascii=False); print("committed", len(rows)); sys.exit(0)
    old = set(prev.get("ids", []))
    print("===PARENT===")
    print(f"🎍ゆく年くる年キャンペーン　🎍\nDCL抽選会 抽選券の状況（{R['asof']}時点）\n掲載 {len(rows)}人・合計 {sum(t for t,_ in rows)}枚\nhttps://dcl-events.github.io/rankings/lottery-9c2100c99fbb3d8d/")
    print("===THREAD===")
    body = f"🎫 本日掲載した人（{R['asof']}時点・🆕は今回から掲載）\n"
    body += "\n".join(f"・{'🆕' if l['id'] not in old else ''}{l['name']}　{t}枚" for t, l in rows) if rows else "（なし）"
    body += f"\n\n⏳ チケット未獲得で未掲載：{len(zero)}人（ストーリー✅済み・1時間以上の配信で掲載）"
    body += "\n\n📋 チェックシート（ストーリー✅はここで）\nhttps://docs.google.com/spreadsheets/d/1A-WSX4mteR-E5kY8V82dTUqoTcD0GDLA0Uq0qiDTzh4/edit#gid=679627492"
    print(body); sys.exit(0)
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

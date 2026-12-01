#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DCL LEAGUE（12月〜・旧RISE）ランキングの **デザイン試作** をローカルに出す。

  python3 design/make_draft.py      → design/preview/{index,tiktok-202612-dcl1..dcl4}.html

★公開しない。本番の docs/ ・ data/events.json ・毎朝のルーティンには触らない
  （design/preview と design/draft は .gitignore 済み）。

やっていること:
  1. 最新の creator_data TSV から、12月式のポイントと各ボーナスを計算（★試算）
  2. 当月ptで DCL1〜DCL4 に振り分け（★本番は前月pt。ここは見た目確認のための仮置き）
  3. 既存サイトと同じ形のCSV（name,point,livetime,days,fans,… ＋ matches/battle/heartbonus）を
     design/draft/ に書き、design/events-de-draft.json を作って build.py に流す

つまり **ページの作りは今のRISEのまま**で、白基調のテーマと DCL LEAGUE のロゴ・名称、
それにデザイン仕様書で足りないと書かれた指標（⚔️ LIVE Match とボーナス3種）を足した状態。

正本:
  ポイント  Notion「12月からのDCLリーグ仕様書（旧RISE）」423ba32c1d9c81ac975afe8a3ca9b193
  デザイン  Notion「DCLリーグ サイトデザイン仕様書（12月〜）」425ba32c1d9c8151bd2afda67c7542a0
"""
import csv
import glob
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESIGN = os.path.join(ROOT, "design")
DRAFT = os.path.join(DESIGN, "draft")
OUT = os.path.join(DESIGN, "preview")
TSV_DIR = os.path.expanduser("~/Claude/tiktok-automation/out")

# ---- 12月のポイント式（仕様書そのまま。試算用）----
UNIT, BATTLE_CAP, FAN_CAP = 4000, 50, 50
KEIZOKU_PT, KEIZOKU_DAYS, KEIZOKU_HOURS = 50000, 18, 70
MULT_STEP, MULT_CAP = 10, 20                      # アクティブファン10人ごと+1%・上限+20%

# ---- リーグ（境界は 20万 / 80万 / 300万pt）----
LEAGUES = [
    # DCL1＝ダイヤモンド。右上の一点から放射するカット面（conic）＋プリズムの色かぶり
    # （シアン/バイオレット/ピンク）で、金属のDCL2・DCL3とは別物に見せる。
    {"n": 1, "min": 3000000, "max": None, "up": None,
     "hero": ("radial-gradient(62% 72% at 84% 6%,rgba(110,228,255,.42) 0%,rgba(110,228,255,0) 60%),"
              "radial-gradient(52% 62% at 99% 54%,rgba(188,150,255,.34) 0%,rgba(188,150,255,0) 62%),"
              "radial-gradient(48% 58% at 64% 96%,rgba(255,168,220,.30) 0%,rgba(255,168,220,0) 62%),"
              "conic-gradient(from 208deg at 80% 10%,#ffffff 0deg,#d7e8f8 36deg,#ffffff 74deg,"
              "#c8dff3 116deg,#ffffff 158deg,#e4f0fb 202deg,#ffffff 248deg,#d2e5f6 300deg,#ffffff 360deg),"
              "#f7fbff"),
     "line": "rgba(96,158,205,.52)", "accent": "#2e7fb8", "accent2": "#8fd8f5",
     "top1edge": "#6cc5e8", "top1glow": "rgba(108,197,232,.34)", "top1glow2": "rgba(70,165,215,.24)",
     "pagebg": ("radial-gradient(1200px 520px at 50% -10%,rgba(126,203,255,.46) 0%,rgba(126,203,255,0) 62%),"
                "linear-gradient(180deg,#d9e8f8 0%,#f6fbff 40%,#dfedfa 100%) fixed"),
     "entry": "前月の獲得ポイントが300万pt以上のライバー",
     "clear": "最上位リーグなのでクリア（卒業）はありません。300万pt以上の方は居続けます"},
    {"n": 2, "min": 800000, "max": 3000000, "up": "DCL1",
     "hero": "linear-gradient(135deg,#fffdf3 0%,#f3dfa6 42%,#fffae8 66%,#e4c36e 100%)",
     "line": "rgba(168,132,42,.34)", "accent": "#b08426", "accent2": "#f0cf7a",
     "pagebg": ("radial-gradient(1200px 520px at 50% -10%,rgba(226,172,70,.50) 0%,rgba(226,172,70,0) 62%),"
                "linear-gradient(180deg,#f1e0ba 0%,#fdf7e8 40%,#efdcb2 100%) fixed"),
     "entry": "前月の獲得ポイントが80万〜300万ptのライバー",
     "clear": "当月300万pt到達で DCL1 へ昇格（その時点で DCL1 のランキングに移り、ポイントは引き継ぎ）"},
    {"n": 3, "min": 200000, "max": 800000, "up": "DCL2",
     "hero": "linear-gradient(135deg,#fcfdfe 0%,#dbe2e9 42%,#f4f7f9 66%,#c3ccd6 100%)",
     "line": "rgba(107,118,132,.30)", "accent": "#6b7684", "accent2": "#b9c3cd",
     "pagebg": ("radial-gradient(1200px 520px at 50% -10%,rgba(124,144,170,.38) 0%,rgba(124,144,170,0) 62%),"
                "linear-gradient(180deg,#e0e6ee 0%,#f8fafc 40%,#e3e9f0 100%) fixed"),
     "entry": "前月の獲得ポイントが20万〜80万ptのライバー",
     "clear": "当月80万pt到達で DCL2 へ昇格（その時点で DCL2 のランキングに移り、ポイントは引き継ぎ）"},
    {"n": 4, "min": 0, "max": 200000, "up": "DCL3",
     "hero": "linear-gradient(135deg,#ffffff 0%,#f3f5f7 58%,#e7eaee 100%)",
     "line": "rgba(20,25,40,.12)", "accent": "#7b8characters", "accent2": "#c9ced6",
     "pagebg": "linear-gradient(180deg,#e8ebee 0%,#fbfcfd 42%,#e9eced 100%) fixed",
     "entry": "前月の獲得ポイントが20万pt未満のライバー（デビュー直後は全員 DCL4 スタート）",
     "clear": "当月20万pt到達で DCL3 へ昇格（昇格は1段ずつ。80万ptに届いても DCL3 を経由します）"},
]
LEAGUES[3]["accent"] = "#7b8694"

POINT_RULES = [
    "通常ダイヤポイント：ダイヤ数 × 10pt",
    "バトルダイヤポイント：ダイヤ数 × 5pt（通常ポイントに上乗せ）",
    "バトル回数ポイント：1回 4,000pt（上限50回＝最大200,000pt）",
    "新規ハートミーポイント：当月に新しく付いたハートミー（新規ファン）1人 4,000pt（上限50人＝最大200,000pt）",
    "継続ボーナス：有効LIVE日数18日以上 かつ LIVE時間70時間以上で 50,000pt（月間・1回）",
    "継続ハートミーボーナス：アクティブファン10人ごとに合計ポイント+1%（上限+20%）",
]
CSV_COLS = ["name", "point", "livetime", "days", "fans", "bonus", "fanpct", "fanbonus",
            "matches", "battle", "heartbonus", "user"]


def to_i(v):
    try:
        return int(float(str(v).replace(",", "").strip() or 0))
    except ValueError:
        return 0


def hm(v):
    """「84時間 35分 34秒」→ ("84h35m", 84.59)。表記は既存サイトと同じ 62h30m 形式。"""
    s = str(v or "")
    h = int(re.search(r"(\d+)\s*時間", s).group(1)) if re.search(r"(\d+)\s*時間", s) else 0
    m = int(re.search(r"(\d+)\s*分", s).group(1)) if re.search(r"(\d+)\s*分", s) else 0
    return f"{h}h{m}m", h + m / 60


def latest_tsv():
    f = sorted(glob.glob(os.path.join(TSV_DIR, "creator_data_*.tsv")))
    if not f:
        raise SystemExit("❌ creator_data_*.tsv が無い")
    return f[-1]


def load_rows():
    path = latest_tsv()
    rows, seen = [], set()
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            cid = (r.get("クリエイターID") or "").strip()
            dia = to_i(r.get("ダイヤモンド"))
            if not (r.get("ライバー名") or "").strip():
                continue                            # 名前が空の行（試作データの欠け）は出さない
            if not cid or cid in seen or dia < 1:   # 参加条件＝当月1ダイヤ以上（4リーグ共通）
                continue
            seen.add(cid)
            matches = to_i(r.get("LIVE Match数"))
            newfans = to_i(r.get("新規ファン"))
            active = to_i(r.get("ファンクラブのアクティブなファン"))
            days = to_i(r.get("有効LIVE日数"))
            lt, hours = hm(r.get("LIVE時間"))
            battle = min(matches, BATTLE_CAP) * UNIT
            heart = min(newfans, FAN_CAP) * UNIT
            keep = KEIZOKU_PT if (days >= KEIZOKU_DAYS and hours >= KEIZOKU_HOURS) else 0
            pct = min(active // MULT_STEP, MULT_CAP)
            base = dia * 10 + to_i(r.get("LIVE Matchで獲得したダイヤモンド数")) * 5 + battle + heart + keep
            rows.append({
                "name": (r.get("ライバー名") or "").strip(),
                "point": int(base * (1 + pct / 100)),
                "livetime": lt, "days": days, "fans": active,
                "bonus": keep, "fanpct": pct, "fanbonus": int(base * pct / 100),
                "matches": matches, "battle": battle, "heartbonus": heart,
                "user": (r.get("クリエイターのユーザー名") or "").strip(),
            })
    rows.sort(key=lambda x: -x["point"])
    return rows, os.path.basename(path)


# 上下リーグへのリンクを出すか（2026-12-01 ユーザー指示で一旦オフ）
LEAGUE_NAV = False

# 行き先リーグの色（上下リンクのボタンに着せる）
TONE = {lg["n"]: (lg["hero"], lg["line"]) for lg in LEAGUES}


def event(lg, n_rows):
    key = f'dcl{lg["n"]}'
    return {
        "id": f"tiktok-202612-{key}",
        "platform": "TikTok LIVE",
        "source": "csv",
        "data_file": f"../design/draft/{key}.csv",
        "title": f'🏆DCL LEAGUE　DCL{lg["n"]}🏆12月ランキング🎁',
        "hero_sub": f'🏆DCL LEAGUE　DCL{lg["n"]}🏆12月ランキング🎁',   # ロゴの下に出す見出し
        "card_title": f'🏆DCL LEAGUE　DCL{lg["n"]}🏆12月ランキング🎁',  # 一覧（index）のカード
        "period_start": "2026-12-01",
        "period_end": "2026-12-31",
        "score_field": "point", "score_label": "🎁point",
        "time_field": "livetime", "days_field": "days",
        "fans_field": "fans", "fans_label": "💖 アクティブファン",
        "bonus_field": "bonus", "fanpct_field": "fanpct", "fanbonus_field": "fanbonus",
        # デザイン仕様書で足りないとされた指標
        "matches_field": "matches", "battle_field": "battle", "heartbonus_field": "heartbonus",
        "show_fanpct": True,
        "display": "value", "format": "int",
        "show_gap": False,          # 「あと◯ptで1人抜き」は書かない（デザイン仕様書 §6・確定）
        "top_n": 500, "list_all_members": True, "icons": True,
        "skin": "dcl",
        # 上下のリーグへのリンク（左＝上位／右＝下位）。
        # 2026-12-01 ユーザー指示で「一旦なし」。LEAGUE_NAV = True に戻せば復活する。
        "leaguenav": {} if not LEAGUE_NAV else {k: v for k, v in (
            ("up", {"label": f'DCL{lg["n"] - 1}', "url": f'tiktok-202612-dcl{lg["n"] - 1}.html',
                    "icon": "assets/dcl_league_favicon.png",
                    "img": f'assets/dcl{lg["n"] - 1}_wordmark.png',
                    "bg": TONE[lg["n"] - 1][0], "line": TONE[lg["n"] - 1][1]}
                   if lg["n"] > 1 else None),
            ("down", {"label": f'DCL{lg["n"] + 1}', "url": f'tiktok-202612-dcl{lg["n"] + 1}.html',
                      "icon": "assets/dcl_league_favicon.png",
                      "img": f'assets/dcl{lg["n"] + 1}_wordmark.png',
                      "bg": TONE[lg["n"] + 1][0], "line": TONE[lg["n"] + 1][1]}
                     if lg["n"] < 4 else None),
        ) if v},
        "order": lg["n"] * 10,
        "rules": [
            {"h": "参加ルール", "items": [lg["entry"], "当月1ダイヤ以上で掲載（4リーグ共通）"]},
            {"h": "昇格ルール" if lg["up"] else "リーグについて", "items": [lg["clear"]]},
            {"h": "ポイントルール", "items": POINT_RULES},
        ],
        "links": [{"label": "⚡ TikTok LIVE 公式イベントはこちら",
                   "url": "https://dcl-event.github.io/dcl-tiktok-event-calendar/"}],
        "theme": {k: v for k, v in {
            "logo": f"assets/{key}_logo.png",
            "favicon": "assets/dcl_league_favicon.png",   # 余白を落とした正方形（タブで潰れないように）
            "brandlogo": "assets/dcl_logo.png",
            "hero": lg["hero"], "heroink": "#22242a", "heroline": lg["line"],
            "pagebg": lg["pagebg"],
            "logoheight": "clamp(76px,20vw,104px)",   # 4リーグでエンブレムの大きさを揃える
            "accent": lg["accent"], "accent2": lg["accent2"],
            # 1位カードの縁（DCL1だけダイヤ色。他リーグは未指定＝従来どおり）
            "top1edge": lg.get("top1edge"), "top1glow": lg.get("top1glow"),
            "top1glow2": lg.get("top1glow2"),
        }.items() if v is not None},
    }


def main():
    rows, tsv_name = load_rows()
    for d in (DRAFT, OUT):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
    # アセット＝本番の docs/assets をそのまま＋DCL LEAGUE のロゴを上書き
    shutil.copytree(os.path.join(ROOT, "docs", "assets"), os.path.join(OUT, "assets"))
    for f in os.listdir(os.path.join(DESIGN, "assets")):
        shutil.copy(os.path.join(DESIGN, "assets", f), os.path.join(OUT, "assets", f))
    # 本番のアイコンは「icons:true のイベントに載っている人」しか取っていないので、
    # 旧RISE卒業組（＝新DCL1層）が抜ける。試作用に拾った分を上書きする。
    extra = os.path.join(DESIGN, "_src", "avatars")
    if os.path.isdir(extra):
        for f in os.listdir(extra):
            shutil.copy(os.path.join(extra, f), os.path.join(OUT, "assets", "avatars", f))

    events = []
    for lg in LEAGUES:
        mem = [r for r in rows
               if r["point"] >= lg["min"] and (lg["max"] is None or r["point"] < lg["max"])]
        with open(os.path.join(DRAFT, f'dcl{lg["n"]}.csv'), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(CSV_COLS)
            for r in mem:
                w.writerow([r[c] for c in CSV_COLS])
        events.append(event(lg, len(mem)))
        print(f'  下書き: dcl{lg["n"]}.csv  DCL{lg["n"]} {len(mem)}名')
    cfg = {"_comment": "DCL LEAGUE（12月〜）のデザイン試作用。公開しない。本番は data/events.json",
           "events": events}
    cfg_path = os.path.join(DESIGN, "events-de-draft.json")
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)

    subprocess.run([sys.executable, "build.py", "--events", cfg_path, "--out", OUT,
                    "--only", "tiktok-202612-dcl"], cwd=ROOT, check=True)
    print(f"→ design/preview/（TSV {tsv_name}・参加 {len(rows)}名／公開していません）")


if __name__ == "__main__":
    main()

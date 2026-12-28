#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DCL LEAGUE（2026-12〜）のポイント計算。**ここが式の唯一の置き場所**。

正本: Notion「12月からのDeリーグ仕様書（旧RISE）」423ba32c1d9c81ac975afe8a3ca9b193

    pt =（ダイヤ×10
        ＋ バトルダイヤ×5
        ＋ min(バトル回数, 50)×4,000
        ＋ min(新規ファン, 50)×4,000
        ＋ 継続ボーナス 50,000 ）
       ×（1 ＋ アクティブファン10人ごとに1%、上限+20%）

4リーグとも完全に同じ式（リーグごとの分岐なし）。
11月までのRISEとの違い：バトル回数が1,000pt無制限→4,000pt上限50回、
新規ファン（ハートミー）が RISE3限定5,000pt→4リーグ共通4,000pt上限50人。

tools/daily_dcl.py と tools/build_prev_month_points_dcl.py が共用する。
"""
import re

UNIT = 4000              # バトル1回／新規ファン1人あたり
BATTLE_CAP = 50          # バトル回数の上限
FAN_CAP = 50             # 新規ファンの上限
KEIZOKU_PT = 50000       # 継続ボーナス
KEIZOKU_DAYS = 18        # 継続ボーナスの有効LIVE日数
KEIZOKU_HOURS = 70       # 継続ボーナスのLIVE時間
MULT_STEP = 10           # アクティブファン何人ごとに+1%か
MULT_CAP = 20            # 倍率の上限（%）

# リーグの境界（前月pt）。上から DCL1/DCL2/DCL3/DCL4
BANDS = ((1, 3000000), (2, 800000), (3, 200000), (4, 0))
# 昇格ライン（当月pt）。そのリーグから1つ上へ上がる値。DCL1は昇格・クリアなし。
PROMOTE = {4: 200000, 3: 800000, 2: 3000000}


def toint(v):
    if v in (None, "-", ""):
        return 0
    try:
        return int(float(str(v).replace(",", "").strip()))
    except ValueError:
        return 0


def live_hours(v):
    """「84時間 35分 34秒」→ 84.59（時間）。"""
    s = str(v or "")
    h = re.search(r"(\d+)\s*時間", s)
    m = re.search(r"(\d+)\s*分", s)
    sec = re.search(r"(\d+)\s*秒", s)
    return ((int(h.group(1)) if h else 0) + (int(m.group(1)) if m else 0) / 60
            + (int(sec.group(1)) if sec else 0) / 3600)


def hm(v):
    """「84時間 35分 34秒」→「84h35m」（サイト表示用）。"""
    s = str(v or "")
    h = re.search(r"(\d+)\s*時間", s)
    m = re.search(r"(\d+)\s*分", s)
    if h or m:
        return f"{int(h.group(1)) if h else 0}h{int(m.group(1)) if m else 0}m"
    return ""


def calc_pt(row):
    """TSVの1行（dict）から (pt, 内訳dict) を返す。"""
    dia = toint(row.get("ダイヤモンド"))
    mdia = toint(row.get("LIVE Matchで獲得したダイヤモンド数"))
    matches = toint(row.get("LIVE Match数"))
    newfans = toint(row.get("新規ファン"))
    active = toint(row.get("ファンクラブのアクティブなファン"))
    days = toint(row.get("有効LIVE日数"))
    hours = live_hours(row.get("LIVE時間"))

    battle = min(matches, BATTLE_CAP) * UNIT
    heart = min(newfans, FAN_CAP) * UNIT
    keizoku = KEIZOKU_PT if (days >= KEIZOKU_DAYS and hours >= KEIZOKU_HOURS) else 0
    base = dia * 10 + mdia * 5 + battle + heart + keizoku
    pct = min(active // MULT_STEP, MULT_CAP)
    fanbonus = base * pct // 100
    return base + fanbonus, {
        "dia": dia, "matches": matches, "newfans": newfans, "active": active,
        "days": days, "livetime": hm(row.get("LIVE時間")),
        "battle": battle, "heartbonus": heart, "bonus": keizoku,
        "fanpct": pct, "fanbonus": fanbonus,
    }


def band_of(prev_pt):
    """前月ptから所属リーグ番号（1〜4）。"""
    for n, lo in BANDS:
        if prev_pt >= lo:
            return n
    return 4


def league_of(prev_pt, cur_pt):
    """当月ptでの昇格（即時）を加味した「いまのリーグ」と「所属リーグ」を返す。

    昇格は1段ずつ各リーグを **経由** するが、月内に上がれる段数に上限は無い
    （正本: Notion「12月からのDCLリーグ仕様書（旧RISE）」＋2026-12-28 伊藤確認）。
    例: 前月0pt（DCL4）で当月90万pt → DCL4を経由・DCL3を経由して DCL2 に載る。
        経由したリーグのページには「DCL◯へ昇格」として残る（passed_leagues）。
    """
    base = band_of(prev_pt)
    cur = base
    while True:
        line = PROMOTE.get(cur)
        if line is None or cur_pt < line:
            break
        cur -= 1                       # 1段上へ（ラインを超えている限り続けて上がる）
    return cur, base                   # 昇格後, 元のリーグ


def passed_leagues(prev_pt, cur_pt):
    """当月に「昇格して出ていった」リーグ番号のリスト（所属リーグ 〜 昇格後の1つ下）。

    例: base=4, cur=2 → [4, 3]（DCL4とDCL3の昇格枠に載る）／昇格なしなら []。
    """
    cur, base = league_of(prev_pt, cur_pt)
    return list(range(base, cur, -1))

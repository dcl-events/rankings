#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""クリア（昇格・卒業）日を **実際にラインを超えた日＝達成日** に直す。

  python3 tools/fix_clear_dates.py --month 2026-11 [--apply]   # RISE
  python3 tools/fix_clear_dates.py --month 2026-12 [--apply]   # DCL LEAGUE

これまでは「検知した実行日」を記録していたため、Backstageの2日遅れぶん後ろにズレていた
（例: 11/4の実行で11/2ぶんのデータを読んで「11/4クリア」）。
日次TSVが全部残っているので、各日のデータでポイントを計算し直し、
**初めてラインを超えたデータ期間末**を達成日として入れ直す。

・TSVの「データ期間」でその日の対象月ぶんだけを使い、期間末の古い順に見る。
・TSVが残っていない期間に既に超えていた人（月初の数人）は、記録の実行日−2日
  （＝検知時点のデータ期間末。そこで既に超えていたことは確実）を使う。
・掲載終了日(drop_on)も達成日＋猶予で引き直す。

既定はドライラン。--apply で data/*.json を書き換える。
"""
import argparse
import csv
import glob
import io
import json
import os
import re
import sys
from datetime import datetime, timedelta

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(REPO, "data")
TSV_DIR = os.path.expanduser("~/Claude/tiktok-automation/out")
BONUS_PT, BONUS_DAYS, BONUS_HOURS, FAN_CAP = 50000, 18, 70, 200
DATE_KEYS = ("cleared_on", "graduated_on", "achieved_on")
MD_KEYS = {"cleared_on": "clear_md", "graduated_on": "grad_md", "achieved_on": "achieved_md"}

# (記録ファイル, ライン, ハートミー単価(0なら無し), 掲載猶予日数)
# 〜2026-11 の RISE（式は当時のまま）
SRC_RISE = [
    ("rise3_cleared.json", 200000, 5000, 1),
    ("beginner_graduated.json", 2000000, 0, 7),
    ("rise_milestone.json", 4000000, 0, None),
]
# 2026-12〜 の DCL LEAGUE。式は tools/dcl_points.py（4リーグ共通）、ラインは PROMOTE。
# DCL1に昇格は無いので記録ファイルも無い。猶予はDCLでは使わない（昇格者は枠に残す）。
SRC_DCL = [("dcl4_cleared.json", 200000, None, None),
           ("dcl3_cleared.json", 800000, None, None),
           ("dcl2_cleared.json", 3000000, None, None)]


def toint(v):
    if v in (None, "-", ""):
        return 0
    try:
        return int(float(str(v).replace(",", "").strip()))
    except ValueError:
        return 0


def live_hours(v):
    s = str(v or "")
    h = re.search(r"(\d+)\s*時間", s)
    m = re.search(r"(\d+)\s*分", s)
    sec = re.search(r"(\d+)\s*秒", s)
    return ((int(h.group(1)) if h else 0) + (int(m.group(1)) if m else 0) / 60
            + (int(sec.group(1)) if sec else 0) / 3600)


def calc_pt(r, heart_pt):
    """11月RISEの式。ハートミー（新規ファン）単価はリーグで違う。"""
    cur = toint(r.get("ダイヤモンド"))
    ah = toint(r.get("LIVE Matchで獲得したダイヤモンド数"))
    ag = toint(r.get("LIVE Match数"))
    days = toint(r.get("有効LIVE日数"))
    newf = toint(r.get("新規ファン"))
    fans = toint(r.get("ファンクラブのアクティブなファン"))
    keizoku = BONUS_PT if (days >= BONUS_DAYS and live_hours(r.get("LIVE時間")) >= BONUS_HOURS) else 0
    base = cur * 10 + ah * 5 + ag * 1000 + keizoku + newf * heart_pt
    return base + base * (min(fans, FAN_CAP) // 10) // 100


def daily_tsvs(month):
    """[(データ期間末, path)] をデータ期間末の古い順で返す（対象月ぶんだけ）。

    ★TSVの「データ期間」列はエクスポート時に指定した月の範囲（2026-11-01 ~ 2026-11-30）が
      入っているだけで、実際の締め日ではない。締め日は tools/data_asof.py と同じく
      **ファイル名のDL日 − 2日**（Backstageの反映遅れ）で求める。
    """
    out = []
    for f in sorted(glob.glob(os.path.join(TSV_DIR, "creator_data_*.tsv"))):
        m = re.search(r"creator_data_(\d{4})-(\d{2})-(\d{2})_", os.path.basename(f))
        if not m:
            continue
        dl = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        asof = (dl - timedelta(days=2)).strftime("%Y-%m-%d")
        if asof.startswith(month):
            out.append((asof, f))
    out.sort()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", default="2026-11")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    dcl = a.month >= "2026-12"
    SRC = SRC_DCL if dcl else SRC_RISE
    if dcl:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from dcl_points import calc_pt as dcl_calc_pt
    tsvs = daily_tsvs(a.month)
    if not tsvs:
        raise SystemExit(f"❌ {a.month} のTSVが無い")
    print(f"{a.month} の日次TSV {len(tsvs)}本（{tsvs[0][0]} 〜 {tsvs[-1][0]}）")

    # 日ごとの pt を一度だけ読む（RISEはハートミー単価別に2通り／DCLは共通式1通り）
    pts = {None: {}} if dcl else {0: {}, 5000: {}}   # 単価 → {データ期間末: {cid: pt}}
    for asof, path in tsvs:
        with io.open(path, encoding="utf-8") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        rows = [r for r in rows if (r.get("クリエイターID") or "").strip().isdigit()]
        for hp in pts:
            pts[hp][asof] = {
                (r.get("クリエイターID") or "").strip():
                    (dcl_calc_pt(r)[0] if hp is None else calc_pt(r, hp))
                for r in rows}
    days = [d for d, _ in tsvs]

    for fname, line, heart_pt, grace in SRC:
        p = os.path.join(DATA, fname)
        doc = json.load(io.open(p, encoding="utf-8"))
        if doc.get("month") != a.month:
            print(f"-- {fname}: 月が {doc.get('month')} なので対象外")
            continue
        print(f"-- {fname}（ライン {line:,}pt"
              + ("・DCL共通式）" if heart_pt is None else f"・ハートミー {heart_pt:,}pt/人）"))
        changed = 0
        for cid, v in (doc.get("livers") or {}).items():
            k = next((x for x in DATE_KEYS if x in v), None)
            if not k:
                continue
            rec = v[k]
            # 検知時点のデータ期間末＝記録されている実行日の2日前（そこでは確実に超えていた）
            detect = (datetime.strptime(rec, "%Y-%m-%d") - timedelta(days=2)).strftime("%Y-%m-%d")
            hit = next((d for d in days if pts[heart_pt][d].get(cid, 0) >= line), None)
            new = min([x for x in (hit, detect) if x])
            if new == rec:
                continue
            v[k] = new
            v[MD_KEYS[k]] = f"{int(new[5:7])}/{int(new[8:10])}"
            if grace is not None and v.get("drop_on"):
                v["drop_on"] = (datetime.strptime(new, "%Y-%m-%d")
                                + timedelta(days=grace)).strftime("%Y-%m-%d")
            src = "TSVで到達日を特定" if hit and hit == new else "TSV未収録→検知時点のデータ期間末"
            print(f"   {v.get('name','')[:18]:<20} {rec} → {new}  ({src})")
            changed += 1
        print(f"   変更 {changed}件 / 全 {len(doc.get('livers') or {})}件")
        if changed and a.apply:
            json.dump(doc, io.open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("※ ドライラン（--apply で書き込み）" if not a.apply else "※ 書き込みました")


if __name__ == "__main__":
    sys.exit(main())

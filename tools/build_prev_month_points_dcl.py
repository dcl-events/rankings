#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""前月の獲得ポイントを **DCL LEAGUE（12月〜）の式** で計算して凍結する。

  python3 tools/build_prev_month_points_dcl.py --month 2026-11
    → data/prev_month_points_<YYYYMM>_dcl.json
       {"month":"2026-11","formula":"dcl","livers":{cid:{"pt":…,"name":…,"user":…}}}

12月から所属リーグは「前月ptを新しい式で再計算した値」で決まる（仕様書「旧RISEからの読み替え」）。
TSVは当月ぶんしか持たないので、締まった時点で前月の値をこのファイルに固定しておく必要がある。
式は tools/daily_dcl.py と厳密一致（dcl_points.py を共用）。

旧 `prev_month_points_<YYYYMM>.json`（RISEの式）はRISE側が使うので消さない。
"""
import argparse
import csv
import glob
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dcl_points import calc_pt, toint        # 12月式の計算（daily_dcl.py と共用）

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TSV_DIR = os.path.expanduser("~/Claude/tiktok-automation/out")


def latest_tsv_for(month):
    """データ期間が <month> のTSVのうち最新のもの（＝その月の確定値）。"""
    want = month + "-01"
    hit = []
    for f in sorted(glob.glob(os.path.join(TSV_DIR, "creator_data_*.tsv"))):
        try:
            with io.open(f, encoding="utf-8") as fh:
                hdr = next(csv.reader(fh, delimiter="\t"))
                row = next(csv.reader(fh, delimiter="\t"))
            i = hdr.index("データ期間")
            if str(row[i]).strip().startswith(want):
                hit.append(f)
        except Exception:
            continue
    return hit[-1] if hit else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", required=True, help="凍結する月（例 2026-11）")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    tsv = latest_tsv_for(a.month)
    if not tsv:
        raise SystemExit(f"❌ データ期間が {a.month} のTSVが見つからない")
    livers = {}
    with io.open(tsv, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            cid = (r.get("クリエイターID") or "").strip()
            if not cid.isdigit():
                continue                      # 退会ライバー（IDが文章）は除外
            pt, _parts = calc_pt(r)
            livers[cid] = {"pt": pt,
                           "name": (r.get("ライバー名") or "").strip(),
                           "user": (r.get("クリエイターのユーザー名") or "").strip()}
    out = os.path.join(REPO, "data", f"prev_month_points_{a.month.replace('-', '')}_dcl.json")
    band = {"DCL1": 0, "DCL2": 0, "DCL3": 0, "DCL4": 0}
    for v in livers.values():
        p = v["pt"]
        band["DCL1" if p >= 3000000 else "DCL2" if p >= 800000 else
             "DCL3" if p >= 200000 else "DCL4"] += 1
    print(f"source: {os.path.basename(tsv)} → {len(livers)}名")
    print("  12月の所属見込み: " + " / ".join(f"{k} {v}名" for k, v in band.items()))
    if a.dry_run:
        print("[dry-run] 書き込みなし")
        return
    json.dump({"month": a.month, "formula": "dcl", "livers": livers},
              io.open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("→", os.path.relpath(out, REPO))


if __name__ == "__main__":
    main()

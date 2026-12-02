#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DCL1〜DCL4タブに「前月ptで振り分けた名簿」を 0pt で置く（月初の初期表示用）。

  ~/Claude/pococha/.venv/bin/python tools/seed_dcl_sheets.py [--dry-run]

12月のptはまだ出ていないが、所属は前月（11月確定）ptで決まっているので、
各リーグの対象者だけ先に並べておく（ユーザー指示 2026-12-02）。

  ・並び順 … 前月ptの大きい順（当月ptが全員0で順位が付かないため）
  ・ポイント … 0
  ・当日順位/前日順位/順位変動/クリア時ポイント/昇格・卒業 … 空欄
  ・列と体裁は export_rank_sheets.py と同一（毎朝の書き出しがそのまま上書きできる）

★ snapshot と data/sheet_rank_prev.json には触らない。翌朝の daily_dcl.py / export_rank_sheets.py が
   「初回」として素直に動くようにするため（偽の前日順位を作らない）。
"""
import argparse
import csv
import glob
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_rank_sheets as ex                 # 列定義と書き込み処理を共用
from dcl_points import band_of

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(REPO, "data")
TSV_DIR = os.path.expanduser("~/Claude/tiktok-automation/out")
MONTH = "2026-12"
PREV = "202611"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    doc = json.load(io.open(os.path.join(DATA, f"prev_month_points_{PREV}_dcl.json"),
                            encoding="utf-8"))
    livers = doc.get("livers") or {}
    print(f"前月pt: prev_month_points_{PREV}_dcl.json（{len(livers)}名）")

    tsv_path = sorted(glob.glob(os.path.join(TSV_DIR, "creator_data_*.tsv")))[-1]
    tsv = {}
    with io.open(tsv_path, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            cid = (r.get("クリエイターID") or "").strip()
            if cid:
                tsv[cid] = r
    print(f"TSV: {os.path.basename(tsv_path)}（{len(tsv)}名・リンクと名前の取得元）")

    gc = None if a.dry_run else ex.gspread.authorize(
        ex.Credentials.from_service_account_file(ex.CREDS, scopes=ex.SCOPES))
    firstbc = ex.load_first_broadcast(gc, ex.CHECK_GID_DCL)
    print(f"初配信日: DCL LEAGUEチェックシートから {len(firstbc)}名")

    period = ex.event_period(MONTH, "dcl1") or "2026-12-01 ~ 2026-12-31"
    by_league = {1: [], 2: [], 3: [], 4: []}
    for cid, v in livers.items():
        by_league[band_of(int(v.get("pt") or 0))].append((cid, v))
    for n in by_league:
        by_league[n].sort(key=lambda kv: -int(kv[1].get("pt") or 0))

    for n in (1, 2, 3, 4):
        rows = []
        for cid, v in by_league[n]:
            t = tsv.get(cid) or {}
            rows.append([
                (t.get("ライバー名") or v.get("name") or "").strip(),
                (t.get("バックステージリンク") or "").strip(),
                (t.get("Liny URL") or "").strip(),
                period,
                cid,                                   # 19桁なので文字列のまま（RAW書き込み）
                (t.get("クリエイターのユーザー名") or v.get("user") or "").strip(),
                firstbc.get(cid, ""),
                "",                                    # 当日順位（まだ付かない）
                "",                                    # 前日順位
                "",                                    # 順位変動
                0,                                     # ポイント＝0（12月はこれから）
                "",                                    # クリア時ポイント
                "",                                    # 昇格・卒業
            ])
        gid = ex.LEAGUES_DCL[f"dcl{n}"][1]
        title = ex.write_sheet(gc, gid, rows, dry=a.dry_run, label=f"DCL{n}")
        print(f"✅ {title}: {len(rows)}名（ポイント0・前月ptの大きい順）")


if __name__ == "__main__":
    sys.exit(main())

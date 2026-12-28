#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DCL LEAGUE（2026-12〜・旧RISE）の日次更新。1リーグぶんのCSV／スナップショット／
昇格記録を書き、Slack用の本文を標準出力に出す。

  python3 tools/daily_dcl.py --league 4 [--month 2026-12] [--date 12/1] [--bare] [--dry-run] [--asof YYYY-MM-DD]

旧 daily_rise.py / daily_beginner.py / daily_rise3.py の3本を1本にまとめたもの。
リーグごとの違いは「境界」だけで、ポイントの式は4リーグ共通（tools/dcl_points.py）。

ルール（正本: Notion「12月からのDeリーグ仕様書（旧RISE）」）:
  ・所属は **前月pt** で決まる（DCL1 300万〜／DCL2 80万〜300万／DCL3 20万〜80万／DCL4 20万未満）。
    前月ptは tools/build_prev_month_points_dcl.py が凍結した *_dcl.json を使う（無ければ中止）。
  ・掲載とpt計算は4リーグ共通で **当月1ダイヤ以上**。
  ・昇格は当月ptでそのリーグの昇格ラインに到達した時点で即時。1段ずつ各リーグを**経由**するが、
    月内に上がれる段数に上限は無い（DCL4の人が当月300万ptならDCL1まで上がる。2026-12-28 伊藤確認）。
    昇格した人は上のリーグのランキングへ移り、元のリーグのページでは「DCL◯へ昇格」欄に残る
    （＝CSVには残し、data/dcl<N>_cleared.json に記録して build.py が別枠へ出す）。
  ・DCL1にクリア（卒業）は無い。報酬はリーグと切り離され当月pt 200万／400万超で判定（サイトでは扱わない）。

出力ファイル:
  data/tiktok-<YYYYMM>-dcl<N>.csv   掲載者＋当月このリーグから昇格した人
  data/dcl<N>_snapshot.json         {"month","ranks":{cid:{rank,name,pt}}}（CSVと同じ並び）
  data/dcl<N>_cleared.json          {"month","livers":{cid:{name,user,cleared_on,clear_md,clear_pt,to}}}
"""
import argparse
import csv
import glob
import io
import json
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import excluded                  # 掲載NG（data/excluded_livers.json）

NG = excluded.ids()
import debut                                  # 参加日/参加時順位（RISEと共用）
from dcl_points import (BANDS, PROMOTE, calc_pt, band_of, league_of, passed_leagues)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(REPO, "data")
TSV_DIR = os.path.expanduser("~/Claude/tiktok-automation/out")
MENTION = "<@U0A6WU3P3LL>"                    # ito_sukeaki
JST = timezone(timedelta(hours=9))
SITE = "https://dcl-events.github.io/rankings"
CSV_COLS = ["name", "point", "livetime", "days", "fans", "bonus", "fanpct", "fanbonus",
            "matches", "battle", "heartbonus", "user"]
STAR = {1: "⭐️⭐️⭐️", 2: "⭐️⭐️", 3: "⭐️", 4: ""}


def err(*a):
    print(*a, file=sys.stderr)


def prev_ym(month):
    y, m = int(month[:4]), int(month[5:7])
    return f"{y-1}12" if m == 1 else f"{y}{m-1:02d}"


def load_prev_points(month):
    """前月pt（DCLの式で凍結したもの）。無ければ中止＝誤配属を防ぐ（fail-closed）。"""
    p = os.path.join(DATA, f"prev_month_points_{prev_ym(month)}_dcl.json")
    if not os.path.exists(p):
        err(f"❌ 前月ポイントが未生成: {os.path.basename(p)}")
        err(f"   先に実行: python3 tools/build_prev_month_points_dcl.py "
            f"--month {prev_ym(month)[:4]}-{prev_ym(month)[4:]}")
        sys.exit(1)
    doc = json.load(io.open(p, encoding="utf-8"))
    return {cid: int((v or {}).get("pt") or 0) for cid, v in (doc.get("livers") or {}).items()}


def latest_tsv():
    f = sorted(glob.glob(os.path.join(TSV_DIR, "creator_data_*.tsv")))
    if not f:
        err("❌ TSVなし:", TSV_DIR)
        sys.exit(1)
    return f[-1]


def load_state(path, month, key="livers"):
    """月が変わったらリセットして読む。"""
    st = {"month": month, key: {}}
    if os.path.exists(path):
        try:
            loaded = json.load(io.open(path, encoding="utf-8"))
            if loaded.get("month") == month:
                st = loaded
                st.setdefault(key, {})
        except Exception:
            pass
    return st


def drop_topnote(event_id):
    """events.json の topnote（「これは表示見本です」）を消す。本データを入れたら不要なので。"""
    p = os.path.join(DATA, "events.json")
    try:
        doc = json.load(io.open(p, encoding="utf-8"))
        hit = False
        for ev in doc.get("events", []):
            if ev.get("id") == event_id and ev.pop("topnote", None) is not None:
                hit = True
        if hit:
            json.dump(doc, io.open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            err(f"  （{event_id} の「表示見本」注記を外した）")
    except Exception as e:
        err(f"  ⚠️ topnote を外せなかった: {e}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--league", type=int, required=True, choices=[1, 2, 3, 4])
    ap.add_argument("--month", default=(datetime.now(JST) - timedelta(days=2)).strftime("%Y-%m"))
    ap.add_argument("--date", default="")      # 「12/1」等。見出しに出すデータ期間末
    ap.add_argument("--asof", default="")      # 実行日を固定したいとき（テスト用）
    ap.add_argument("--bare", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    n = a.league
    month, ym = a.month, a.month.replace("-", "")
    today = a.asof or datetime.now(JST).strftime("%Y-%m-%d")
    name_ja = f"DCL{n}"
    url = f"{SITE}/tiktok-{ym}-dcl{n}.html"
    up_url = f"{SITE}/tiktok-{ym}-dcl{n-1}.html" if n > 1 else ""
    csv_out = os.path.join(DATA, f"tiktok-{ym}-dcl{n}.csv")
    snap_p = os.path.join(DATA, f"dcl{n}_snapshot.json")
    clr_p = os.path.join(DATA, f"dcl{n}_cleared.json")

    prev_pt = load_prev_points(month)
    tsv = latest_tsv()
    err(f"source: {os.path.basename(tsv)} / {name_ja} / 前月pt {len(prev_pt)}名")

    cstate = load_state(clr_p, month)
    clivers = cstate["livers"]

    listed, promoted, newclear = [], [], []
    user_by_cid = {}
    with io.open(tsv, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            cid = (r.get("クリエイターID") or "").strip()
            if not cid.isdigit():
                continue                       # 退会ライバー（IDが文章）は除外
            if cid in NG:
                continue                       # 掲載NG（data/excluded_livers.json）
            nm = (r.get("ライバー名") or "").strip()
            us = (r.get("クリエイターのユーザー名") or "").strip()
            user_by_cid[cid] = us
            pt, p = calc_pt(r)
            if p["dia"] < 1:
                continue                       # 掲載・pt計算は当月1ダイヤ以上（4リーグ共通）
            cur_lg, _base_lg = league_of(prev_pt.get(cid, 0), pt)
            passed = passed_leagues(prev_pt.get(cid, 0), pt)
            if cur_lg != n and n not in passed:
                continue                       # このリーグに関係ない人
            row = {"cid": cid, "name": nm, "user": us, "pt": pt, **p}
            if cur_lg == n:
                listed.append(row)             # このリーグのランキングに載る
            else:                              # n in passed ＝ このリーグを経由して上へ
                promoted.append(row)           # このリーグから上へ昇格した人
                cv = clivers.get(cid)
                if not cv:
                    clivers[cid] = {
                        "name": nm, "user": us, "cleared_on": today,
                        "clear_md": f"{int(today[5:7])}/{int(today[8:10])}",
                        "clear_pt": int(pt), "to": f"DCL{n-1}",
                    }
                    newclear.append(row)

    # 昇格ラインを下回った人（ラインの変更等）は記録から外す
    live_cids = {r["cid"] for r in promoted}
    for cid in [c for c in clivers if c not in live_cids]:
        err(f"  （昇格記録から除外: {clivers[cid].get('name')} ＝ 条件を満たさなくなった）")
        del clivers[cid]

    listed.sort(key=lambda x: -x["pt"])
    promoted.sort(key=lambda x: (clivers[x["cid"]]["cleared_on"], -x["pt"]))
    rows = promoted + listed                   # CSVはサイトと同じ並び（上＝昇格枠）

    if a.dry_run:
        err(f"[dry-run] CSV未更新（掲載 {len(listed)}名／昇格 {len(promoted)}名）")
    else:
        with io.open(csv_out, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(CSV_COLS)
            for b in rows:
                w.writerow([b["name"], b["pt"], b["livetime"], b["days"], b["active"],
                            b["bonus"], b["fanpct"], b["fanbonus"],
                            b["matches"], b["battle"], b["heartbonus"], b["user"]])
    err(f"CSV {len(rows)}名（掲載 {len(listed)}／昇格 {len(promoted)}／本日昇格 {len(newclear)}）")

    # 順位変動＝サイトと同じ採番（昇格者を除いて繰り上げ）で前回と比べる
    prev_snap = {}
    if os.path.exists(snap_p):
        try:
            s = json.load(io.open(snap_p, encoding="utf-8"))
            prev_snap = (s.get("ranks") or {}) if s.get("month") == month else {}
        except Exception:
            prev_snap = {}
    site_rank = {b["cid"]: i + 1 for i, b in enumerate(listed)}
    prev_rank, skip = {}, set(clivers)
    for cid, v in sorted(prev_snap.items(), key=lambda kv: kv[1].get("rank", 10 ** 9)):
        if cid in skip:
            continue
        prev_rank[cid] = len(prev_rank) + 1
    climbers = []
    for b in listed:
        pr, rk = prev_rank.get(b["cid"]), site_rank[b["cid"]]
        if pr and rk < pr:
            climbers.append((b["name"], b["cid"], pr, rk, pr - rk))
    climbers.sort(key=lambda x: x[3])

    def uh(cid):
        u = user_by_cid.get(cid, "")
        return f"｜@{u}" if u else ""

    newly = debut.record_debut(month, f"dcl{n}",
                               [{"cid": b["cid"], "name": b["name"], "pt": b["pt"],
                                 "rank": site_rank[b["cid"]]} for b in listed],
                               today, dry=a.dry_run)

    # ---- Slack本文 ----
    head = f"🏆DCL LEAGUE　{name_ja}{STAR[n]}🏆"
    if a.bare:
        msg = [head, url, ""]
    else:
        msg = [f"{head} 更新（{a.date}時点）" if a.date else f"{head} 更新", MENTION, url, ""]
    if not prev_snap:
        msg.append("（初回更新。順位変動の比較は次回から）")
    elif climbers:
        msg.append("📈 上のランクを抜いた人")
        for nm, cid_c, pr, rk, k in climbers[:10]:
            msg.append(f"・{nm}{uh(cid_c)}：{pr}位→{rk}位（{k}人抜き）")
    else:
        msg.append("📊 上位を抜いた人はいませんでした（順位変動なし）")
    if prev_snap:
        debuts, unknown = debut.filter_new_debuts(newly)
        msg += debut.slack_lines(debuts, uh)
        if unknown:
            err("初配信日が未登録で判定できなかった新規: "
                + " / ".join(r["name"] for _c, r in unknown))
    if newclear:
        line = PROMOTE.get(n)
        msg.append("")
        msg.append(f"🎓 本日 DCL{n-1} へ昇格（当月{line//10000}万pt到達）"
                   f"＝ランキングから上部の昇格枠へ移り、DCL{n-1} に入ります")
        for b in newclear:
            msg.append(f"・{b['name']}{uh(b['cid'])}：{b['pt']:,}pt")
        if not a.bare and up_url:
            msg.append(up_url)
    print("\n".join(msg))

    if a.dry_run:
        err("[dry-run] snapshot/昇格記録は未更新")
        return
    json.dump({"month": month,
               "ranks": {b["cid"]: {"rank": i + 1, "name": b["name"], "pt": b["pt"]}
                         for i, b in enumerate(rows)}},
              io.open(snap_p, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    drop_topnote(f"tiktok-{ym}-dcl{n}")        # 本データが入ったら「表示見本」の注記を外す
    cstate["month"] = month
    cstate["livers"] = clivers
    json.dump(cstate, io.open(clr_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    err("snapshot / 昇格記録 updated")


if __name__ == "__main__":
    main()

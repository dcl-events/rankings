#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DCL LEAGUE の日々のランキングを **日付タブ** として別スプレッドシートに積む（保存用）。

  ~/Claude/pococha/.venv/bin/python tools/archive_dcl_daily.py                 # 最新日だけ
  ~/Claude/pococha/.venv/bin/python tools/archive_dcl_daily.py --date 2026-12-01
  ~/Claude/pococha/.venv/bin/python tools/archive_dcl_daily.py --from 2026-12-01 --to 2026-12-05
  （--dry-run でスプレッドシートに触らずに中身だけ確認）

「TikTokLIVEハイタッチ確認」のDCL1〜DCL4タブは毎朝 export_rank_sheets.py が洗い替える＝
前日以前が残らないので、こちらに 1日1タブ で記録を残す。4リーグを1タブにまとめ、
どのリーグかは「リーグ名」列で持つ。

列（1行目=最終更新、2行目=見出し、3行目〜=データ。freeze 2行）:
  ライバー名 / バックステージリンク / Liny URL / データ期間 / クリエイターID /
  クリエイターのユーザー名 / 初配信日 / リーグ名 / 当日順位 / 前日順位 / 順位変動 / ポイント

・過去日は git履歴から復元する。毎朝のコミット「daily: … (2026-12 / 12/1)」に
  その日の data/dcl*_snapshot.json（＝公開した順位そのもの）が入っているので、
  日付→コミットを引いて `git show` で読む。12/1まで遡れる。
・前日順位は「1日前のコミットのsnapshot」から同じやり方で採番して比べる（export_rank_sheets と同じ
  考え方＝クリア者を外して繰り上げ再採番）。1日前が無い日は「新規掲載」。
・昇格者はサイト／シートと同じく元のリーグの行として残し、当日順位は空欄（上に置く）。
・ライバー名・リンク・ユーザー名は その日のTSV（creator_data_<日付+2>_*.tsv）から突合。
・初配信日は「DCL LEAGUEチェックシート_Claude」の現在値（日付ごとには持っていない）。
"""
import argparse
import csv
import glob
import io
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_rank_sheets as ex          # 採番・順位変動の文言・列ユーティリティを共用

import gspread
from google.oauth2.service_account import Credentials

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(REPO, "data")
TSV_DIR = os.path.expanduser("~/Claude/tiktok-automation/out")
ARCHIVE_ID = "11UEzlqPTaluJbzHk3j4txelv4fLA2-GlJVmmuxMJAZs"   # 保存用スプレッドシート
ARCHIVE_URL = ("https://docs.google.com/spreadsheets/d/" + ARCHIVE_ID
               + "/edit?gid={gid}#gid={gid}")
STATE = os.path.join(DATA, "archive_dcl_last.json")       # Slackスレッド報告用の記録
KEEP_DAYS = 45

# Liny URL は TSV の列から取るが、新人は「【管理】ライバー一覧マスター」に配信アプリIDが
# 入るのが朝のTSV生成より後になることがあり、その日は空欄のまま載ってしまう（2026-12-22 まるまる）。
# → tiktok-automation/out/liny_map.json（liny-map.py が作る最新の対応表）で空欄だけ補う。
LINY_MAP = os.path.expanduser("~/Claude/tiktok-automation/out/liny_map.json")


def liny_map():
    try:
        return json.load(io.open(LINY_MAP, encoding="utf-8")) or {}
    except Exception:
        return {}
TAB_FMT = "%Y-%m-%d"

HEADER = ["ライバー名", "バックステージリンク", "Liny URL", "データ期間", "クリエイターID",
          "クリエイターのユーザー名", "初配信日", "リーグ名", "当日順位", "前日順位",
          "順位変動", "ポイント"]
LINK_COLS = ("バックステージリンク", "Liny URL")
C_CID = HEADER.index("クリエイターID")


def err(*a):
    print(*a, file=sys.stderr)


def git_show(commit, rel):
    """コミット時点のファイル中身（commit=None は作業ツリーの現物。無ければ None）。"""
    if commit is None:                       # 今朝のぶんがまだコミット前のとき
        try:
            return io.open(os.path.join(REPO, rel), encoding="utf-8").read()
        except OSError:
            return None
    r = subprocess.run(["git", "show", f"{commit}:{rel}"],
                       cwd=REPO, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def current_asof():
    """最新TSVのDL日−2＝今朝のデータ期間末（tools/data_asof.py と同じ求め方）。"""
    f = sorted(glob.glob(os.path.join(TSV_DIR, "creator_data_*.tsv")))
    m = re.search(r"creator_data_(\d{4}-\d{2}-\d{2})_", os.path.basename(f[-1])) if f else None
    if not m:
        return ""
    return (datetime.strptime(m.group(1), "%Y-%m-%d") - timedelta(days=2)).strftime("%Y-%m-%d")


def daily_commits():
    """データ期間末(YYYY-MM-DD) → コミットハッシュ。毎朝のコミット件名から拾う。"""
    log = subprocess.run(
        ["git", "log", "--format=%H%x09%s", "--", "data/dcl1_snapshot.json"],
        cwd=REPO, capture_output=True, text=True, check=True)
    out = {}
    for line in log.stdout.splitlines():
        h, _, subj = line.partition("\t")
        m = re.search(r"\((\d{4})-(\d{2}) / (\d{1,2})/(\d{1,2})\)", subj)
        if m:
            out.setdefault(f"{m.group(1)}-{m.group(2)}-{int(m.group(4)):02d}", h)
    today = current_asof()                   # まだコミットしていない今朝のぶんは作業ツリーから
    if today and today not in out:
        try:
            doc = json.load(io.open(os.path.join(DATA, "dcl1_snapshot.json"), encoding="utf-8"))
        except OSError:
            doc = {}
        if (doc.get("month") or "") == today[:7]:
            out[today] = None                # None＝作業ツリーの現物を読む
    return out


def snapshot_at(commit, league):
    """そのコミットの dcl<N>_snapshot.json → (month, ranks)。"""
    s = git_show(commit, f"data/{ex.LEAGUES_DCL[league][0]}")
    if not s:
        return "", {}
    doc = json.loads(s)
    ranks = {cid: v for cid, v in (doc.get("ranks") or {}).items()
             if cid not in ex.excluded.ids()}     # 掲載NGは日付タブにも出さない
    return doc.get("month", ""), ranks


def clears_at(commit, league, month):
    """そのコミットの昇格記録 → {cid: {...}}（export_rank_sheets.load_clears と同じ形）。"""
    fname, _gid, _sfx, cfname, clabel = ex.LEAGUES_DCL[league]
    if not cfname:
        return {}
    s = git_show(commit, f"data/{cfname}")
    if not s:
        return {}
    doc = json.loads(s)
    if month and doc.get("month") and doc.get("month") != month:
        return {}
    out = {}
    for cid, v in (doc.get("livers") or {}).items():
        d = next((v[k] for k in ex.DATE_KEYS if v.get(k)), "")
        md = v.get("clear_md") or (f"{int(d[5:7])}/{int(d[8:10])}" if len(d) >= 10 else "")
        out[cid] = {"text": f"{md} {clabel}".strip(), "on": d or "9999-99-99"}
    return out


def tsv_for(date):
    """データ期間末が date のTSV（＝DL日 date+2）を読む。無ければ最新で代用。"""
    dl = (datetime.strptime(date, "%Y-%m-%d") + timedelta(days=2)).strftime("%Y-%m-%d")
    cand = sorted(glob.glob(os.path.join(TSV_DIR, f"creator_data_{dl}_*.tsv")))
    if not cand:
        cand = sorted(glob.glob(os.path.join(TSV_DIR, "creator_data_*.tsv")))[-1:]
        err(f"  ⚠️ {dl} のTSVが無いので最新で代用（名前・リンクだけなので順位には影響なし）")
    out = {}
    with io.open(cand[-1], encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            cid = (r.get("クリエイターID") or "").strip()
            if cid:
                out[cid] = r
    return out, os.path.basename(cand[-1])


def rows_for_date(date, commits, firstbc):
    """その日の全リーグぶんの行を作る（DCL1→DCL4の順、各リーグ内は 昇格者→順位順）。"""
    commit = commits.get(date)
    if date not in commits:
        raise SystemExit(f"❌ {date} のコミットが git履歴に無い（遡れるのは "
                         f"{min(commits)} 〜 {max(commits)}）")
    prev_date = (datetime.strptime(date, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    prev_commit = commits.get(prev_date) if prev_date in commits else None
    tsv, tsv_name = tsv_for(date)
    _liny = liny_map()
    period = f"{date[:8]}01 ~ {date}"
    rows, stat = [], []

    for n in (1, 2, 3, 4):
        lg = f"dcl{n}"
        month, ranks = snapshot_at(commit, lg)
        if not ranks:
            stat.append(f"DCL{n} 0名")
            continue
        clears = clears_at(commit, lg, month)
        cur = ex.renumber({cid: v.get("rank", 10 ** 9) for cid, v in ranks.items()}, clears)
        prv = {}
        if prev_commit:
            _m, pranks = snapshot_at(prev_commit, lg)
            prv = ex.renumber({cid: v.get("rank", 10 ** 9) for cid, v in pranks.items()}, clears)

        def row(cid, rank, prev):
            v = ranks.get(cid) or {}
            t = tsv.get(cid) or {}
            return [
                (t.get("ライバー名") or v.get("name") or "").strip(),
                (t.get("バックステージリンク") or "").strip(),
                (t.get("Liny URL") or _liny.get(cid) or "").strip(),
                period,
                cid,                                   # 19桁なので文字列のまま（RAW書き込み）
                (t.get("クリエイターのユーザー名") or "").strip(),
                firstbc.get(cid, ""),
                f"DCL{n}",
                rank or "",                            # 昇格者は順位なし
                int(prev) if prev else "",
                ex.move_text(prev, rank) if rank else "",
                int(v.get("pt") or 0),
            ]

        grads = sorted((cid for cid in clears if cid in ranks),
                       key=lambda c: (clears[c]["on"], -int((ranks[c] or {}).get("pt") or 0)))
        rows += [row(cid, 0, None) for cid in grads]
        rows += [row(cid, r, prv.get(cid)) for cid, r in sorted(cur.items(), key=lambda kv: kv[1])]
        stat.append(f"DCL{n} {len(cur)}名" + (f"＋昇格{len(grads)}" if grads else ""))
    return rows, (f"{commit[:7] if commit else '作業ツリー'} / {tsv_name} / 前日 "
                  + (prev_commit[:7] if prev_commit else "なし")), " ・ ".join(stat)


def write_tab(gc, title, rows, dry=False):
    stamp = datetime.now(ex.JST).strftime("%Y-%m-%d %H:%M")
    body = [[f"最終更新: {stamp} (JST)"] + [""] * (len(HEADER) - 1), HEADER] + rows
    if dry:
        print(f"  [dry-run] タブ「{title}」に {len(rows)}行（見出し2行を除く）")
        for r in rows[:3]:
            print("     ", " | ".join(str(c) for c in (r[0], r[7], r[8], r[9], r[10], r[11])))
        return None
    sh = gc.open_by_key(ARCHIVE_ID)
    ws = next((w for w in sh.worksheets() if w.title == title), None)
    if ws is None:
        ws = sh.add_worksheet(title=title, rows=max(len(body) + 10, 100),
                              cols=len(HEADER), index=0)       # 新しい日付を左端に
    else:
        if ws.col_count < len(HEADER):
            ws.add_cols(len(HEADER) - ws.col_count)
        if ws.row_count < len(body):
            ws.add_rows(len(body) - ws.row_count)
        ws.clear()
    last = ex.col_a1(len(HEADER))
    ws.update(range_name=f"A1:{last}{len(body)}", values=body, value_input_option="RAW")
    ws.freeze(rows=2)
    for nm in LINK_COLS:                 # RAWだとリンクが文字列のままなので入れ直す
        i = HEADER.index(nm)
        letter = ex.col_a1(i + 1)
        vals = [[r[i]] for r in rows]
        if vals:
            ws.update(range_name=f"{letter}3:{letter}{len(body)}", values=vals,
                      value_input_option="USER_ENTERED")
    return ws.id


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="", help="データ期間末（例 2026-12-05）。既定は最新日")
    ap.add_argument("--from", dest="dfrom", default="", help="この日から")
    ap.add_argument("--to", dest="dto", default="", help="この日まで")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    commits = daily_commits()
    if not commits:
        raise SystemExit("❌ DCLの日次コミットが git履歴に見つからない")
    days = sorted(commits)
    if a.dfrom or a.dto:
        lo, hi = a.dfrom or days[0], a.dto or days[-1]
        targets = [d for d in days if lo <= d <= hi]
    else:
        targets = [a.date or days[-1]]
    print(f"📚 保存先: {ARCHIVE_ID}（遡れる範囲 {days[0]} 〜 {days[-1]}）")
    print(f"🗓  対象: {', '.join(targets)}")

    gc = None if a.dry_run else gspread.authorize(
        Credentials.from_service_account_file(ex.CREDS, scopes=ex.SCOPES))
    firstbc = ex.load_first_broadcast(gc, ex.CHECK_GID_DCL)
    print(f"📅 初配信日: {len(firstbc)}名" + ("（dry-runなので空欄）" if gc is None else ""))

    try:
        state = json.load(io.open(STATE, encoding="utf-8"))
    except Exception:
        state = {}
    days = state.setdefault("days", {})

    for d in targets:
        rows, src, stat = rows_for_date(d, commits, firstbc)
        title = datetime.strptime(d, "%Y-%m-%d").strftime(TAB_FMT)
        gid = write_tab(gc, title, rows, dry=a.dry_run)
        print(f"✅ {title}: {len(rows)}名（{stat}）  ← {src}")
        if not a.dry_run:
            days[d] = {"tab": title, "gid": gid, "total": len(rows), "stat": stat,
                       "url": ARCHIVE_URL.format(gid=gid),
                       "saved_at": datetime.now(ex.JST).strftime("%Y-%m-%d %H:%M")}
    if not a.dry_run:
        for old in sorted(days)[:-KEEP_DAYS]:          # 記録は直近ぶんだけ残す
            days.pop(old, None)
        state["updated"] = datetime.now(ex.JST).strftime("%Y-%m-%d %H:%M")
        json.dump(state, io.open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())

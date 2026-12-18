#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""掲載NGリストをスプレッドシートから取り込んで data/excluded_livers.json を作り直す。

  ~/Claude/pococha/.venv/bin/python tools/sync_excluded.py [--dry-run] [--allow-empty]

★正本は スプレッドシート「TikTokLIVEハイタッチ確認」の
  「DeLEAGUE配信NGリスト」タブ（gid=56686708・人が手で足す）。
  このスクリプトが毎朝そこを読んで JSON（＝excluded.py が読むキャッシュ）に落とす。
  JSONを手で直す必要はない＝増減はシートでやる（sukeaki指示 2026-12-18）。

列は見出し名で引く（位置が変わっても動く）。必要なのは
  ライバー名 / クリエイターID / クリエイターのユーザー名 の3つだけ。

fail-closed：
  ・シートが読めない／見出しが見つからない → JSONはそのまま（＝NGの人を誤って再掲載しない）
  ・見出しはあるのにデータ0件 → 既存JSONに人が居るうちは消さない（--allow-empty で明示的に空に）
対象は DCL LEAGUE（DCL1〜4）だけ。過去のRISE/ビギナーのページには従来どおり載る。
"""
import argparse
import io
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import gspread
from google.oauth2.service_account import Credentials

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(REPO, "data")
PATH = os.path.join(DATA, "excluded_livers.json")
CREDS = "/Users/sukeaki.ito/Claude/pococha/service_account.json"
SPREADSHEET_ID = "1A-WSX4mteR-E5kY8V82dTUqoTcD0GDLA0Uq0qiDTzh4"
NG_GID = 56686708               # 「DeLEAGUE配信NGリスト」
SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
JST = timezone(timedelta(hours=9))
SHEET_URL = ("https://docs.google.com/spreadsheets/d/%s/edit?gid=%d#gid=%d"
             % (SPREADSHEET_ID, NG_GID, NG_GID))
COMMENT = ("掲載NG。★このファイルは tools/sync_excluded.py が毎朝シートから作り直す自動生成物＝"
           "手で直さない。正本は「TikTokLIVEハイタッチ確認」の「DeLEAGUE配信NGリスト」タブ("
           + SHEET_URL + ")。★対象は DCL LEAGUE（DCL1〜DCL4）だけ＝過去のRISE/ビギナー等の"
           "ページには従来どおり載る（sukeaki指示 2026-12-09）。DCLのサイト・スプレッドシート"
           "（DCL1〜4タブ／日付タブ）・Slack通知から外す。クリエイターIDがキー"
           "（ユーザー名は変わり得るので照合はIDが主、userは保険）。")


def load_current():
    try:
        return json.load(io.open(PATH, encoding="utf-8")).get("livers") or {}
    except Exception:
        return {}


def fetch_rows():
    """シートから (name, cid, user) を返す。見出しが無ければ None（＝読めなかった扱い）。"""
    gc = gspread.authorize(Credentials.from_service_account_file(CREDS, scopes=SCOPES))
    ws = gc.open_by_key(SPREADSHEET_ID).get_worksheet_by_id(NG_GID)
    values = ws.get_all_values()
    head = None
    for i, row in enumerate(values):
        cells = [str(c).strip() for c in row]
        if "クリエイターID" in cells or "クリエイターのユーザー名" in cells:
            head, start = cells, i + 1
            break
    if head is None:
        return None
    def col(*names):
        for n in names:
            if n in head:
                return head.index(n)
        return None
    c_name, c_cid, c_user = col("ライバー名"), col("クリエイターID"), col("クリエイターのユーザー名")
    out = []
    for row in values[start:]:
        g = lambda i: (str(row[i]).strip() if i is not None and i < len(row) else "")
        cid, user, name = g(c_cid), g(c_user).lstrip("@"), g(c_name)
        if not cid and not user:
            continue
        out.append((name, cid, user))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-empty", action="store_true",
                    help="シートが0件なら本当に空にする（既定は既存を残す）")
    a = ap.parse_args()

    cur = load_current()
    try:
        rows = fetch_rows()
    except Exception as e:
        print("⚠️ NGリストの取得に失敗（JSONはそのまま）: %s" % e)
        return 1
    if rows is None:
        print("⚠️ NGリストの見出しが見つからない（JSONはそのまま）")
        return 1
    if not rows and cur and not a.allow_empty:
        print("⚠️ シートが0件。既存%d名を残す（空にするなら --allow-empty）" % len(cur))
        return 1

    today = datetime.now(JST).strftime("%Y-%m-%d")
    livers, no_id = {}, []
    for name, cid, user in rows:
        if not cid.isdigit():
            no_id.append(name or user)
            continue
        old = cur.get(cid) or {}
        livers[cid] = {
            "name": name or old.get("name", ""),
            "user": user or old.get("user", ""),
            "since": old.get("since") or today,
            "reason": old.get("reason") or ("掲載NG（NGリストに追加 %s）" % today),
        }
    added = [v["name"] or v["user"] for k, v in livers.items() if k not in cur]
    gone = [(cur[k].get("name") or cur[k].get("user") or k) for k in cur if k not in livers]

    if a.dry_run:
        print(json.dumps({"livers": livers}, ensure_ascii=False, indent=1))
    else:
        with io.open(PATH, "w", encoding="utf-8") as f:
            f.write(json.dumps({"_comment": COMMENT, "livers": livers},
                               ensure_ascii=False, indent=1) + "\n")
    print("掲載NG %d名（%s）%s%s" % (
        len(livers), " / ".join(v["name"] or v["user"] for v in livers.values()) or "なし",
        "／追加: " + ",".join(added) if added else "",
        "／解除: " + ",".join(gone) if gone else ""))
    if no_id:
        print("⚠️ クリエイターIDが空で読めない行: " + ", ".join(x or "(名前なし)" for x in no_id))
    return 0


if __name__ == "__main__":
    sys.exit(main())

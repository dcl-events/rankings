#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""掲載NGのライバー（data/excluded_livers.json）を読む。**ここが唯一の読み口**。

★JSONは自動生成物＝手で直さない。正本はスプレッドシート「TikTokLIVEハイタッチ確認」の
  「DeLEAGUE配信NGリスト」タブ（gid=56686708）で、毎朝 tools/sync_excluded.py が
  ランキング生成の前に取り込む（増減はシート側でやる・sukeaki指示 2026-12-18）。

★対象は DCL LEAGUE（DCL1〜DCL4）だけ。過去のRISE／ビギナー等のページには従来どおり載せる
  （sukeaki指示 2026-12-09）。build.py は is_dcl_league() が真のイベントにだけ適用する。
使うのは build.py・daily_dcl.py・export_rank_sheets.py・archive_dcl_daily.py の4つ。

  from excluded import ids, users, label
  if cid in ids():            # クリエイターIDで判定（主）
  if user in users():         # ユーザー名で判定（CSVにIDが無いとき用の保険）

止めるのは「掲載」だけ。pt計算やデータ取得そのものは今までどおり動く。
"""
import io
import json
import os

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
PATH = os.path.join(DATA, "excluded_livers.json")
_cache = None


def _load():
    global _cache
    if _cache is None:
        try:
            _cache = (json.load(io.open(PATH, encoding="utf-8")).get("livers") or {})
        except Exception:
            _cache = {}
    return _cache


def ids():
    """掲載NGのクリエイターID（set）。"""
    return set(_load())


def users():
    """掲載NGのTikTokユーザー名（set・小文字・@なし）。"""
    return {str(v.get("user", "")).strip().lstrip("@").lower()
            for v in _load().values() if v.get("user")}


def is_excluded(cid=None, user=None):
    if cid and str(cid).strip() in _load():
        return True
    if user and str(user).strip().lstrip("@").lower() in users():
        return True
    return False


def label():
    """ログ用の一言（例「掲載NG 1名（いぶ…）」）。"""
    v = _load()
    if not v:
        return "掲載NG 0名"
    return f"掲載NG {len(v)}名（" + " / ".join(
        str(x.get("name") or x.get("user") or "?") for x in v.values()) + "）"

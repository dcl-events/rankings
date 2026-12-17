#!/usr/bin/env python3
"""事務所イベントのランキングページを生成する静的サイトジェネレータ。

データ源は2系統:
  - source=pococha_report : ../pococha/data/event_report.csv を event_identifier で抽出
                            (Pococha Organizer API → collect.py → report.py で自動生成)
  - source=csv            : data/<data_file> を読む (TikTok LIVE などの貼り付け用)

events.json で「公開するイベント」「ランキングのスコア列」「表示モード」を制御する。
出力先 docs/ をそのまま GitHub Pages で公開できる。
"""
import csv
import re
import json
import html
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "tools"))
from avatars import av_relpath   # アイコン画像のファイル名ルール（tools/fetch_avatars.py と共通）
import excluded                  # 掲載NG（data/excluded_livers.json）
DATA = ROOT / "data"
DOCS = ROOT / "docs"
POCOCHA_REPORT = ROOT.parent / "pococha" / "data" / "event_report.csv"
# スタンプラリー獲得pt（stamp-rally/gen.py が書き出す _manifest.json。id→pts{beginner,rise}）
STAMP_MANIFEST = ROOT.parent / "stamp-rally" / "docs" / "data" / "_manifest.json"
JST = timezone(timedelta(hours=9))
TOP_N = 20  # ランキング表示の既定上限（events.json の top_n で個別上書き可）

# プラットフォーム別テーマ。accent=順位番号/チップ/カード左バー上, accent2=グラデ相方, hero=ヒーロー背景
PF_THEME = {
    # Pococha は青白（ブルー×ホワイト）イメージ
    "Pococha":     {"accent": "#1668c9", "accent2": "#7fc4f0", "label": "Pococha",
                    "hero": "linear-gradient(120deg,#0d5bbf 0%,#2b8fe6 52%,#8fd0f5 100%)"},
    # TikTok LIVE は DCL ブランドの暖色（オレンジ→イエロー）
    "TikTok LIVE": {"accent": "#eb5000", "accent2": "#facd00", "label": "TikTok LIVE",
                    "hero": "linear-gradient(115deg,#eb5000 0%,#ff7a1a 46%,#facd00 100%)"},
}
# 一覧トップ（DeNA Creator Links ブランド）= ロゴの全色を使ったお祭り感マルチカラー
DEFAULT_THEME = {"accent": "#eb5000", "accent2": "#facd00", "label": "イベント",
                 "hero": "linear-gradient(120deg,#7c3aed 0%,#f062b0 30%,#f2600f 66%,#ffc400 100%)"}


# ---------- データ読み込み ----------
def load_pococha_report():
    """event_report.csv を event_identifier ごとにまとめて返す。"""
    by_event = {}
    if not POCOCHA_REPORT.exists():
        return by_event
    with open(POCOCHA_REPORT, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ev = by_event.setdefault(r["event_identifier"], {
                "name": r["event_name"],
                "start": r["event_start"],
                "end": r["event_end"],
                "rows": [],
            })
            ev["rows"].append(r)
    return by_event


def rows_from_pococha(ev_cfg, report):
    src = report.get(ev_cfg["event_identifier"])
    if not src:
        raise SystemExit(f"  ✗ event_identifier が見つかりません: {ev_cfg['event_identifier']}")
    field = ev_cfg.get("score_field", "cheer_point_total")
    rows = [{"name": r["liver_name"], "score": int(r[field] or 0)} for r in src["rows"]]
    meta = {
        "title": ev_cfg.get("title") or src["name"],
        "period_start": src["start"],
        "period_end": src["end"],
    }
    return rows, meta


def is_dcl_league(ev_cfg):
    """DCL LEAGUE（2026-12〜のDCL1〜DCL4）のイベントか。掲載NGの適用範囲の判定に使う。"""
    return (ev_cfg.get("skin") == "dcl"
            or bool(re.match(r"^tiktok-\d{6}-dcl[1-4]$", str(ev_cfg.get("id", "")))))


def rows_from_csv(ev_cfg):
    """data/<file> を読み、score_field 列でランキング行を作る。
    数値化できない/0以下の行は除外（非アクティブ・#DIV/0! を落とす）。"""
    path = DATA / ev_cfg["data_file"]
    field = ev_cfg.get("score_field", "score")
    time_field = ev_cfg.get("time_field")  # 任意: 配信時間などの補助列
    days_field = ev_cfg.get("days_field")  # 任意: 有効LIVE日数（配信時間の横に出す）
    fans_field = ev_cfg.get("fans_field")  # 任意: ファンクラブのアクティブなファン
    bonus_field = ev_cfg.get("bonus_field")  # 任意: 継続ボーナス(pt)。>0 の人にだけバッジを出す
    fanpct_field = ev_cfg.get("fanpct_field")      # 任意: ファンクラブボーナス率(%)
    fanbonus_field = ev_cfg.get("fanbonus_field")  # 任意: ファンクラブボーナス(pt)
    # DCL LEAGUE（12月〜）で足した指標。既存イベントは未指定＝これまでどおり出ない。
    matches_field = ev_cfg.get("matches_field")    # 任意: LIVE Match数（回）
    battle_field = ev_cfg.get("battle_field")      # 任意: バトル回数ボーナス(pt)
    heartbonus_field = ev_cfg.get("heartbonus_field")  # 任意: 新規ハートミーボーナス(pt)
    # ※ 既存RISE3設定の heart_field は使わない（有効化すると本番の表示が変わるため）
    with open(path, encoding="utf-8") as f:
        raw = [r for r in csv.DictReader(f)]
    # 掲載NG（data/excluded_livers.json）。★DCL LEAGUEのページだけ＝過去のRISE/ビギナー等は従来どおり載せる
    ng = excluded.users() if is_dcl_league(ev_cfg) else set()
    if ng:
        before = len(raw)
        raw = [r for r in raw
               if str(r.get("user", "")).strip().lstrip("@").lower() not in ng]
        if len(raw) != before:
            print(f"  掲載NGで除外: {before - len(raw)}名（{ev_cfg['data_file']}）")
    rows = []
    for r in raw:
        try:
            v = float(r[field])
        except (ValueError, KeyError, TypeError):
            continue
        if v <= 0 and not ev_cfg.get("list_all_members"):
            continue      # 通常は0点（非アクティブ・#DIV/0!）を除外。在籍＝掲載のイベントは残す
        row = {"name": r["name"].strip(), "score": v}
        if time_field:
            row["time"] = (r.get(time_field) or "").strip()
        if days_field:
            row["days"] = (r.get(days_field) or "").strip()
        if fans_field:
            row["fans"] = (r.get(fans_field) or "").strip()
        if bonus_field:
            try: row["bonus"] = int(float(r.get(bonus_field) or 0))
            except ValueError: row["bonus"] = 0
        for key, fld in (("fanpct", fanpct_field), ("fanbonus", fanbonus_field),
                         ("matches", matches_field), ("battle", battle_field),
                         ("heartbonus", heartbonus_field)):
            if fld:
                try: row[key] = int(float(r.get(fld) or 0))
                except ValueError: row[key] = 0
        u = (r.get("user") or "").strip().lstrip("@")   # TikTokユーザー名（任意・プロフィールリンク用）
        if u: row["user"] = u
        rows.append(row)
    meta = {
        "title": ev_cfg.get("title", ev_cfg["id"]),
        "period_start": ev_cfg.get("period_start", ""),
        "period_end": ev_cfg.get("period_end", ""),
    }
    return rows, meta


def medal(rank):
    return {1: "🥇", 2: "🥈", 3: "🥉"}.get(rank, "")


def fmt_score(score, ev_cfg):
    """display用に整形した (本体, 単位ラベル) を返す。"""
    f = ev_cfg.get("format", "int")
    label = ev_cfg.get("score_label", "")
    if f == "percent":
        return f"{score * 100:.1f}", label  # ratio(0.56) -> 56.0
    if f == "duration_sec":
        sec = int(score)
        h, m = sec // 3600, sec % 3600 // 60
        return (f"{h}時間{m:02d}分" if h else f"{m}分"), ""
    return f"{int(score):,}", label  # int


# ---------- HTML ----------
DARK_CSS = """
/* ダークテーマ（events.json の theme.dark:true で有効） */
body{background:
    radial-gradient(1100px 420px at 10% -10%, #24242a 0%, rgba(36,36,42,0) 62%),
    radial-gradient(900px 380px at 100% 2%, #2a1a22 0%, rgba(42,26,34,0) 58%),
    #0b0b0d;color:var(--ink)}
.brandbar img{filter:none}   /* ロゴは無加工。ダーク時は公式のダークモード用ロゴを使う */
header.hero{box-shadow:0 16px 34px rgba(0,0,0,.55);
  border:1px solid rgba(255,255,255,.10)}
header.hero::after{background:rgba(255,255,255,.06)}
details.rules{background:#141418;border-color:#26262d;box-shadow:0 6px 18px rgba(0,0,0,.35)}
.rsec li{color:#d8d8de}
ul.rank li{background:#141418;border-color:#26262d;box-shadow:0 6px 18px rgba(0,0,0,.35)}
li.g1{background:linear-gradient(100deg,#2b230f,#141418)}
li.g2{background:linear-gradient(100deg,#232327,#141418)}
li.g3{background:linear-gradient(100deg,#2a1d13,#141418)}
li.top{border-color:rgba(255,255,255,.14)}
li .sc{color:#fff}
.linkbox a{background:#141418;border-color:#26262d;box-shadow:0 6px 18px rgba(0,0,0,.35)}
li .gap{color:var(--accent)}
ul.rank li .ttcorner,ul.rank li .ttinline,.gradbox li .ttcorner{background:rgba(255,255,255,.08);border-color:rgba(255,255,255,.16)}
ul.rank li .ttcorner:hover,.gradbox li .ttcorner:hover{background:rgba(255,255,255,.15)}
.gradbox .gpast>summary{background:rgba(255,255,255,.04);border-color:rgba(255,255,255,.14)}
.gradbox .gpast>summary:hover{color:#fff}
footer{color:#6f6f78}
"""


def page_shell(title, body, theme):
    accent = theme["accent"]
    accent2 = theme.get("accent2", accent)
    hero = theme.get("hero", DEFAULT_THEME["hero"])
    favicon = theme.get("favicon", "assets/dcl_mark.png")
    dark = theme.get("dark")
    ink, muted, line = ("#f1f1f4", "#9a9aa4", "#26262d") if dark else ("#333", "#9a8f86", "#f0e7dd")
    cardbg = "#141418" if dark else "#fff"
    dark_css = DARK_CSS if dark else ""
    # 個別ダークパレット（events.json の theme.darkbg / surface / line2）。
    # 無指定なら共通 DARK_CSS のチャコールのまま＝既存イベントは不変。
    if dark:
        db = theme.get("darkbg"); sf = theme.get("surface"); l2 = theme.get("line2")
        ov = ""
        if db:
            ov += f"body{{background:{db};color:var(--ink)}}\n"
        if sf:
            ov += f"details.rules,ul.rank li,.linkbox a,.note{{background:{sf}}}\n"
            ov += (f"li.g1{{background:linear-gradient(100deg,#3a2a12,{sf})}}"
                   f"li.g2{{background:linear-gradient(100deg,#2c2026,{sf})}}"
                   f"li.g3{{background:linear-gradient(100deg,#34211a,{sf})}}\n")
        if l2:
            ov += f"details.rules,ul.rank li,.linkbox a,.note{{border-color:{l2}}}\n"
        if ov:
            dark_css += "\n/* per-event dark palette */\n" + ov
    # 白基調ページ用の上書き（DCL LEAGUE）。theme に無ければ従来の見た目のまま。
    #   pagebg  … 本文の背景（既定はクリーム＋暖色グロー）
    #   heroink … ヒーローの文字色（既定は白文字。白／シルバー／ゴールド地では濃色にする）
    light_css = ""
    if theme.get("pagebg"):
        light_css += f"body{{background:{theme['pagebg']}}}\n"
    if theme.get("heroink"):
        hl = theme.get("heroline", "rgba(20,25,40,.10)")
        light_css += (
            f"header.hero{{color:{theme['heroink']};border:1px solid {hl};"
            f"box-shadow:0 8px 22px rgba(20,25,40,.08)}}\n"
            # 右上の○（ダーク用のあしらい）は白基調だと浮くので消す。
            # ロゴのdrop-shadowも暗く見える原因なので外す。
            f"header.hero{{box-shadow:none}}\n"
            f"header.hero::after{{display:none}}\n"
            f"header.hero .herologo{{filter:none}}\n"
            # 上下リーグのボタンにもヒーローと同じ素材感（金/銀/青白/白）を乗せる
            f".lgnav a{{background:{hero};border-color:{hl};"
            f"box-shadow:inset 0 1px 0 rgba(255,255,255,.75),0 2px 9px rgba(20,25,40,.10)}}\n"
            f".lgnav a:hover{{filter:brightness(1.04);border-color:{theme['heroink']}}}\n"
            f".chip{{background:rgba(20,25,40,.06);color:{theme['heroink']}}}\n")
    if theme.get("top1edge"):
        # 1位カードの縁だけリーグ固有の色にする（DCL1＝ダイヤ色）。
        # 背景の金色とメダルはデザイン仕様どおり残し、縁と外側の光だけ差し替える。
        e = theme["top1edge"]
        light_css += (f"ul.rank.dcl li.g1{{border-color:{e};"
                      f"box-shadow:0 0 0 1px {theme.get('top1glow', 'rgba(110,200,235,.30)')},"
                      f"0 4px 16px {theme.get('top1glow2', 'rgba(80,170,215,.22)')}}}\n")
    if theme.get("logoheight"):
        # ロゴ素材はリーグごとに横幅が違う（De1は星3つぶん広い）。幅を揃えると
        # エンブレムの大きさが変わってしまうので、高さを揃える。
        light_css += (f"header.hero .herologo{{height:{theme['logoheight']};"
                      f"width:auto;max-width:100%}}\n")
    if light_css:
        dark_css += "\n/* light palette（DCL LEAGUE など白基調） */\n" + light_css
    brandlogo = theme.get("brandlogo") or ("assets/dcl_logo_dark.png" if dark else "assets/dcl_logo.png")
    return f"""<!doctype html>
<html lang="ja"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>{html.escape(title)}</title>
<link rel="icon" href="{favicon}">
<link rel="apple-touch-icon" href="{favicon}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Jost:wght@500;600;700;800&family=Noto+Sans+JP:wght@400;500;700;800&display=swap" rel="stylesheet">
<style>
:root {{
  --accent:{accent}; --accent2:{accent2}; --hero:{hero};
  --brand-orange:#eb5000; --brand-yellow:#facd00; --brand-pink:#f177c4;
  --ink:{ink}; --muted:{muted}; --cream:#fff9ef; --line:{line}; --cardbg:{cardbg};
  --gold:#f6b400; --silver:#b9b3ac; --bronze:#d08a4e;
}}
*{{box-sizing:border-box}}
body{{margin:0;
  font-family:'Noto Sans JP','Hiragino Kaku Gothic ProN',sans-serif;
  background:
    radial-gradient(1200px 380px at 12% -8%, #ffe9c9 0%, rgba(255,233,201,0) 60%),
    radial-gradient(1000px 360px at 100% 4%, #ffe0ed 0%, rgba(255,224,237,0) 55%),
    #fffdf8;
  color:var(--ink);line-height:1.5;-webkit-font-smoothing:antialiased}}
.wrap{{max-width:680px;margin:0 auto;padding:22px 16px 72px}}

/* ブランドヘッダー（ロゴ） */
.brandbar{{display:flex;justify-content:center;margin:8px 0 20px}}
.brandbar img{{height:34px;width:auto}}

/* ヒーロー */
header.hero{{position:relative;overflow:hidden;color:#fff;border-radius:22px;
  padding:26px 24px;margin-bottom:22px;
  background:var(--hero);
  box-shadow:0 14px 30px rgba(0,0,0,.20)}}
header.hero::after{{content:"";position:absolute;right:-40px;top:-60px;width:200px;height:200px;
  border-radius:50%;background:rgba(255,255,255,.16)}}
/* トップ専用：紙吹雪風のお祭りあしらい */
.index-hero::before{{content:"";position:absolute;inset:0;pointer-events:none;opacity:.9;
  background:
    radial-gradient(circle at 70% 18%, #fff 0 5px, transparent 6px),
    radial-gradient(circle at 88% 34%, #ffe45e 0 6px, transparent 7px),
    radial-gradient(circle at 78% 58%, rgba(255,255,255,.85) 0 4px, transparent 5px),
    radial-gradient(circle at 94% 72%, #fff 0 4px, transparent 5px),
    radial-gradient(circle at 66% 82%, #ffd0ec 0 5px, transparent 6px),
    radial-gradient(circle at 86% 88%, rgba(255,255,255,.8) 0 3px, transparent 4px),
    radial-gradient(circle at 96% 50%, rgba(255,255,255,.7) 0 3px, transparent 4px)}}
.index-hero h1{{text-shadow:0 2px 10px rgba(0,0,0,.16)}}
header.hero .pf{{position:relative;font-family:'Jost',sans-serif;font-size:12px;font-weight:700;
  letter-spacing:.12em;text-transform:uppercase;opacity:.95}}
header.hero h1{{position:relative;margin:8px 0 10px;font-size:26px;line-height:1.28;
  font-weight:800;letter-spacing:.01em}}
header.hero .meta{{position:relative;font-size:13px;opacity:.95;font-weight:500}}
header.hero .herologo{{position:relative;display:block;width:min(100%,340px);height:auto;
  margin:12px 0 8px;filter:drop-shadow(0 4px 14px rgba(0,0,0,.45))}}
header.hero .herosub{{position:relative;font-size:19px;font-weight:800;margin:0 0 8px}}
.chip{{display:inline-block;background:rgba(255,255,255,.22);border-radius:999px;
  padding:3px 12px;font-size:12px;font-weight:700;margin-bottom:4px}}

.updated{{font-size:12px;color:var(--muted);text-align:right;margin:-6px 2px 16px}}

/* 折りたたみルール */
details.rules{{background:#fff;border:1px solid var(--line);border-radius:16px;
  margin-bottom:16px;overflow:hidden;box-shadow:0 4px 14px rgba(120,80,20,.05)}}
details.rules>summary{{list-style:none;cursor:pointer;padding:14px 16px;
  font-weight:800;font-size:14px;color:var(--accent);user-select:none}}
details.rules>summary::-webkit-details-marker{{display:none}}
details.rules>summary::after{{content:"▼";float:right;font-size:10px;opacity:.6;
  transition:transform .2s}}
details.rules[open]>summary::after{{transform:rotate(180deg)}}
.rbody{{padding:0 16px 12px}}
.rsec{{margin-top:12px}}
.rsec .rh{{font-weight:800;font-size:13px;margin-bottom:5px;
  padding-left:9px;border-left:3px solid var(--accent)}}
.rsec ul{{margin:0;padding-left:1.15em}}
.rsec li{{font-size:13px;line-height:1.75;color:var(--ink);word-break:break-word}}

/* ランキング */
ul.rank{{list-style:none;margin:0;padding:0}}
ul.rank li{{position:relative;display:flex;align-items:center;gap:14px;background:#fff;border-radius:16px;
  padding:26px 16px 16px;min-height:111px;margin-bottom:10px;border:1px solid var(--line);
  box-shadow:0 4px 14px rgba(120,80,20,.05)}}
li .num{{font-family:'Jost',sans-serif;font-size:20px;font-weight:700;min-width:46px;
  text-align:center;color:var(--accent);line-height:1.05}}
li .num .m{{font-size:20px}}
li.top{{border-color:transparent}}
li.g1{{background:linear-gradient(100deg,#fff6d8,#fff)}}
li.g2{{background:linear-gradient(100deg,#f3f1ee,#fff)}}
li.g3{{background:linear-gradient(100deg,#fbe8d6,#fff)}}
li.g1 .num{{color:var(--gold)}} li.g2 .num{{color:var(--silver)}} li.g3 .num{{color:var(--bronze)}}
li.top .num{{font-size:22px}}
li .body{{flex:1;min-width:0}}
li .nm{{font-weight:700;font-size:16px;word-break:break-word}}
li .gap{{margin-top:4px;font-size:12px;font-weight:600;color:var(--brand-orange);
  font-family:'Noto Sans JP',sans-serif}}
li .tm{{margin-top:3px;font-size:12px;font-weight:500;color:var(--muted);
  font-family:'Noto Sans JP',sans-serif;
  display:flex;flex-wrap:wrap;gap:1px 10px}}
li .tm span{{white-space:nowrap}}
li .tm .bns,li .bnsrow .bns{{color:var(--brand-orange);font-weight:700}}
li .tm .stmp{{color:#e0338c;font-weight:700}}
li .tm .bbat,li .bnsrow .bbat{{color:#2a5590;font-weight:700}}
li .tm .bheart,li .bnsrow .bheart{{color:#b23466;font-weight:700}}
/* DCL LEAGUE（skin:"dcl"）だけバッジを淡色のピルにする＝デザイン仕様書 §4 */
ul.rank.dcl li .bnsrow b{{padding:1.5px 8px;border-radius:999px;font-size:11px;line-height:2;
  white-space:nowrap}}
ul.rank.dcl li .bnsrow .bns{{background:#fff1e2;color:#9a5a16}}
ul.rank.dcl li .bnsrow .bbat{{background:#e8f1ff;color:#2a5590}}
ul.rank.dcl li .bnsrow .bheart{{background:#ffeaf2;color:#b23466}}
/* 白基調ではTikTokロゴ（白レイヤー入り）が飛ぶので、黒い角丸ボタンに乗せる */
ul.rank.dcl li .ttcorner{{background:#15161a;border-color:#15161a}}
/* バトルDM可：アクセント色の文字だと白基調で読めないので、TikTokボタンと同じ黒地＋白文字に */
ul.rank.dcl li .bdm{{background:#15161a;border-color:#15161a;color:#fff}}
ul.rank.dcl li .ttcorner:hover{{background:#2d3038}}
/* 昇格枠（🎓）の中のTikTokボタンも同じ黒地にする。白基調だと淡い枠のままでは
   ロゴの白レイヤーが飛んで“白っぽい四角”に見えてしまうため */
.gradbox.dcl li .ttcorner{{background:#15161a;border-color:#15161a}}
.gradbox.dcl li .ttcorner:hover{{background:#2d3038}}
.gradbox.dcl li .bdm{{background:#15161a;border-color:#15161a;color:#fff}}
/* 長い名前が右上のTikTokボタンに潜らないように＋1行で止めて高さを揃える */
ul.rank.dcl li .nm{{padding-right:36px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
/* 1〜3位：白基調だと淡い背景では効かないので、金/銀/銅の縁・数字・メダルで見せる */
ul.rank.dcl li.top{{border-width:2px;box-shadow:0 3px 12px rgba(20,25,40,.07)}}
ul.rank.dcl li.g1{{background:linear-gradient(100deg,#fff3cd 0%,#fffdf6 52%,#fff 100%);border-color:#e0b64f}}
ul.rank.dcl li.g2{{background:linear-gradient(100deg,#eceff4 0%,#fafbfd 52%,#fff 100%);border-color:#b2bbc6}}
ul.rank.dcl li.g3{{background:linear-gradient(100deg,#fbe3cc 0%,#fef7f0 52%,#fff 100%);border-color:#d59a63}}
ul.rank.dcl li.g1 .num{{color:#b8891f}}
ul.rank.dcl li.g2 .num{{color:#78828e}}
ul.rank.dcl li.g3 .num{{color:#a86530}}
ul.rank.dcl li.top .num{{font-size:26px}}
ul.rank.dcl li.top .num .m{{font-size:25px}}
/* 実績は2列×2段で固定、バッジはその下の段。段の高さを決めてカードの縦幅を揃える */
ul.rank.dcl li .tm.stats{{display:grid;grid-template-columns:1fr 1fr;gap:1px 10px;min-height:37px}}
ul.rank.dcl li .tm.stats span{{line-height:18px}}
ul.rank.dcl li .bnsrow{{font-family:'Noto Sans JP',sans-serif;
  display:grid;grid-template-columns:repeat(2,minmax(0,1fr));
  gap:4px 6px;margin-top:6px;min-height:54px;align-content:start;justify-items:start}}
/* 上下リーグへのリンク（左＝上位／右＝下位） */
.lgnav{{display:flex;justify-content:space-between;align-items:center;gap:10px;margin:-8px 0 12px}}
.lgnav a{{display:inline-flex;align-items:center;justify-content:center;gap:9px;padding:7px 14px;
  min-width:148px;border-radius:999px;
  background:var(--cardbg);border:1px solid var(--line);text-decoration:none;color:var(--ink);
  font-size:13px;font-weight:700;box-shadow:0 1px 3px rgba(20,25,40,.06);
  transition:transform .12s ease}}
.lgnav a:hover{{transform:translateY(-1px)}}
.lgnav a .ic{{height:26px;width:26px;object-fit:contain;flex:none;display:block}}
.lgnav a .wm{{flex:none;width:70px;display:flex;align-items:center}}
.lgnav a .wm img{{height:18px;width:auto;display:block}}
.lgnav a b{{font-family:'Jost',sans-serif;font-size:15px;letter-spacing:.02em}}
.lgnav a .ar{{font-family:'Jost',sans-serif;font-size:16px;font-weight:700;line-height:1;
  color:var(--accent)}}
.lgnav a:hover{{border-color:var(--accent)}}
.lgnav .lgspacer{{flex:0 0 1px}}
@media (max-width:560px){{
  .lgnav a{{font-size:12px;padding:8px 12px;gap:5px;min-width:128px}}
  .lgnav a .ic{{height:22px;width:22px}}
  .lgnav a .wm{{width:60px}}
  .lgnav a .wm img{{height:15px}}
}}
.topnote{{margin:-6px 0 14px;padding:10px 13px;border-radius:10px;font-size:12.5px;
  line-height:1.8;background:#fff6e0;border:1px solid #f0d9a8;color:#7a5a16}}
li .gradcorner{{position:absolute;top:14px;right:16px;color:#fff;
  background:linear-gradient(90deg,var(--accent),var(--accent2));border-radius:999px;
  padding:2px 10px;font-size:11px;font-weight:800;white-space:nowrap;
  box-shadow:0 2px 6px rgba(0,0,0,.30)}}
li .bar{{height:7px;border-radius:4px;margin-top:7px;
  background:linear-gradient(90deg,var(--brand-orange),var(--brand-yellow))}}
li .sc{{font-family:'Jost',sans-serif;font-variant-numeric:tabular-nums;font-weight:700;
  font-size:18px;white-space:nowrap;color:var(--ink)}}
li .unit{{font-family:'Noto Sans JP',sans-serif;font-size:11px;color:var(--muted);
  margin-left:3px;font-weight:500}}
/* 右上角のまとまり（バトルDMバッジ ＋ 🎓達成/昇格バッジ ＋ TikTokリンク） */
li .cnr{{position:absolute;top:11px;right:12px;display:flex;align-items:center;gap:6px;z-index:3}}
li .cnr .ttcorner,li .cnr .gradcorner{{position:static;top:auto;right:auto}}
li .cnr{{flex-wrap:wrap;justify-content:flex-end;max-width:74%}}
/* 広い画面：バッジは右上角（TikTokロゴの左）。名前は最上段で1行目だけ回り込む */
li .nm .nmspace{{float:right;height:1px}}
li.cnr1 .nm .nmspace{{width:108px}}
li.cnr2 .nm .nmspace{{width:196px}}
li .scwrap{{display:flex;flex-direction:column;align-items:flex-end;gap:7px}}
li .bdm.narrow-only,li .gradcorner.narrow-only{{display:none}}
@media (max-width:560px){{
  /* スマホ：名前は全幅（変な位置で改行しない）。バッジはTikTokロゴの下＝ポイントの上に置く */
  li .nm .nmspace{{display:none}}
  li .bdm.wide-only,li .gradcorner.wide-only{{display:none}}
  li .bdm.narrow-only{{display:inline-flex;font-size:12px;height:28px;padding:0 10px}}
  li .gradcorner.narrow-only{{display:inline-flex;position:static;font-size:11px;padding:5px 8px}}
  li .scwrap{{margin-right:-4px}}   /* バッジの右端をTikTokロゴの右端に合わせる */
  .gradbox li .scwrap{{padding-top:30px}}   /* 昇格枠：バッジがTikTokロゴの下に来るように */
  ul.rank li{{padding:14px 16px;min-height:0}}   /* スマホはバッジがptの上に積まれるので余白は元のまま */
}}
li .bdm{{display:inline-flex;align-items:center;justify-content:center;
  height:28px;padding:0 11px;box-sizing:border-box;
  font-size:12.5px;font-weight:800;line-height:1;white-space:nowrap;
  border-radius:9px;color:var(--accent);
  background:#1b1b20;border:1px solid var(--accent)}}

/* TikTokプロフィールリンク（右上角／名前の右インライン） */
li .ttcorner{{position:absolute;top:11px;right:12px;display:inline-flex;align-items:center;
  justify-content:center;width:28px;height:28px;border-radius:9px;background:rgba(0,0,0,.05);
  border:1px solid rgba(0,0,0,.10);text-decoration:none;z-index:3;transition:transform .12s ease}}
li .ttcorner:hover{{transform:translateY(-1px)}}
li .ttcorner svg{{width:16px;height:16px;display:block}}
li .ttinline{{display:inline-flex;vertical-align:-4px;align-items:center;justify-content:center;
  width:23px;height:23px;border-radius:7px;margin-left:7px;background:rgba(0,0,0,.05);
  border:1px solid rgba(0,0,0,.10);text-decoration:none}}
li .ttinline svg{{width:14px;height:14px;display:block}}

/* ライバーのアイコン（events.json の icons:true のイベントだけ。画像は docs/assets/avatars/<ユーザー名>.webp） */
li .av{{width:52px;height:52px;border-radius:50%;object-fit:cover;flex:none;
  border:2px solid var(--line);margin-left:-6px;background:rgba(127,127,140,.14)}}
li .avph{{display:flex;align-items:center;justify-content:center;font-family:'Jost',sans-serif;
  font-weight:700;font-size:20px;color:var(--muted);text-transform:uppercase}}
li.g1 .av{{border-color:var(--gold)}}
li.g2 .av{{border-color:var(--silver)}}
li.g3 .av{{border-color:var(--bronze)}}
.gradbox li .av{{width:46px;height:46px;margin-left:0}}
@media (max-width:560px){{
  li .av{{width:34px;height:34px;margin-left:-11px}}
  li .avph{{font-size:14px}}
  .gradbox li .av{{width:34px;height:34px;margin-left:0}}
  ul.rank.icons li{{gap:8px}}
  ul.rank.icons li .num{{min-width:29px}}
  /* DCL LEAGUE：バッジが増えたぶん横が足りなくなるので、スマホではポイントを次の行に送る */
  ul.rank.dcl li{{flex-wrap:wrap}}
  ul.rank.dcl li .scwrap,ul.rank.dcl li .sc{{width:100%;text-align:right}}
  ul.rank.dcl li .sc{{margin-top:3px}}
  ul.rank.dcl li .scwrap{{display:flex;flex-direction:row;align-items:center;
    justify-content:flex-end;gap:8px}}
  ul.rank.dcl li .scwrap .sc{{width:auto;margin-top:0}}
  ul.rank.dcl li .bnsrow b{{font-size:10.5px}}
  ul.rank.dcl li .nm{{padding-right:34px}}
  ul.rank.dcl li .tm.stats{{grid-template-columns:1fr;min-height:75px}}
  /* DCL LEAGUEはポイントを下段に送って横に余裕があるので、アイコンを大きくする
     （デザイン仕様書のスマホ目安 約60px。RISEは34pxだった） */
  ul.rank.dcl li .av{{width:64px;height:64px;margin-left:-2px}}
  ul.rank.dcl li .avph{{font-size:25px}}
  ul.rank.dcl li{{gap:10px}}
  /* スマホはバッジ名を省いてアイコン＋ptだけにし、2列に収めて高さを揃える */
  ul.rank.dcl li .bnsrow b .bl{{display:none}}
  ul.rank.dcl li .bnsrow{{gap:3px 5px;min-height:54px}}
}}

/* 🎓 クリア枠（graduate_showcase:true のとき）＝用語は「クリア」に統一 */
.gradbox{{margin:0 0 16px;border-radius:20px;padding:2px;
  background:linear-gradient(120deg,var(--accent),var(--accent2) 52%,var(--accent));
  box-shadow:0 10px 26px rgba(0,0,0,.28)}}
.gradbox .inner{{background:var(--cardbg);border-radius:18px;padding:14px 16px 12px}}
.gradbox .ghead{{display:flex;align-items:baseline;gap:9px;flex-wrap:wrap;
  font-weight:800;font-size:15px;margin-bottom:10px}}
.gradbox .ghead .gsub{{font-size:11.5px;font-weight:700;color:#fff;
  background:linear-gradient(90deg,var(--accent),var(--accent2));border-radius:999px;padding:2px 10px}}
.gradbox ul{{list-style:none;margin:0;padding:0}}
.gradbox li{{position:relative;display:flex;align-items:center;gap:12px;
  min-height:116px;padding:18px 2px 16px;border-top:1px dashed var(--line)}}
/* TikTokは行の右上角（ランキングのカードと同じ位置）。ptはその下に来る */
.gradbox li .cnr{{top:10px;right:2px}}
.gradbox li:first-child{{border-top:none}}
.gradbox .gmedal{{font-size:20px;min-width:30px;text-align:center}}
.gradbox .gbody{{flex:1;min-width:0}}
.gradbox .gnm{{font-weight:700;font-size:15px;word-break:break-word}}
.gradbox .gmeta{{margin-top:2px;font-size:11.5px;color:var(--muted);
  display:flex;flex-wrap:wrap;gap:1px 10px}}
.gradbox .gmeta span{{white-space:nowrap}}
.gradbox .gmeta .gday{{color:var(--accent);font-weight:700}}
.gradbox .gsc{{font-family:'Jost',sans-serif;font-variant-numeric:tabular-nums;
  font-weight:700;font-size:16px;white-space:nowrap}}
.gradbox .gnote{{margin-top:9px;font-size:11.5px;color:var(--muted);line-height:1.6}}
/* 昇格者が増えても縦に伸びないように、2日を過ぎた人はここに畳む */
.gradbox .gpast{{margin-top:2px}}
.gradbox .gpast>summary{{list-style:none;cursor:pointer;display:flex;align-items:center;
  justify-content:space-between;gap:10px;padding:11px 14px;border-radius:999px;
  border:1px solid var(--line);background:var(--pagebg,#fafafa);
  font-size:12.5px;font-weight:700;color:var(--muted);user-select:none;
  transition:border-color .15s,color .15s}}
.gradbox .gpast>summary::-webkit-details-marker{{display:none}}
.gradbox .gpast>summary:hover{{border-color:var(--accent);color:var(--ink,#22242a)}}
.gradbox .gpast .gpc{{display:inline-flex;align-items:center;gap:5px;color:var(--accent);
  font-weight:800;white-space:nowrap}}
.gradbox .gpast .gpc::after{{content:"▾";font-size:11px;line-height:1}}
.gradbox .gpast[open]>summary{{margin-bottom:2px}}
.gradbox .gpast[open] .gpc::after{{content:"▴"}}
.gradbox .gpast[open] .gpc{{font-size:0}}
.gradbox .gpast[open] .gpc::before{{content:"閉じる";font-size:12.5px}}
.gradbox .gpast ul li:first-child{{border-top:1px dashed var(--line)}}
.ranklead{{font-size:12px;font-weight:700;color:var(--muted);margin:0 2px 8px}}

/* ランキング下部のリンク */
.linkbox{{margin:18px 0 4px}}
.linkbox a{{display:flex;align-items:center;justify-content:space-between;gap:10px;
  background:#fff;border:1px solid var(--line);border-radius:16px;padding:15px 18px;
  text-decoration:none;color:var(--ink);font-weight:700;font-size:14px;
  box-shadow:0 4px 14px rgba(120,80,20,.05);transition:transform .15s ease,box-shadow .15s ease}}
.linkbox a:hover{{transform:translateY(-2px);box-shadow:0 10px 22px rgba(0,0,0,.14)}}
.linkbox a::after{{content:"›";color:var(--accent);font-size:20px;line-height:1}}

/* イベント一覧カード */
.card-list a{{text-decoration:none;color:inherit}}
.card{{position:relative;display:block;background:#fff;border-radius:18px;padding:18px 20px 18px 22px;
  margin-bottom:14px;border:1px solid var(--line);box-shadow:0 6px 18px rgba(120,80,20,.06);
  transition:transform .15s ease, box-shadow .15s ease;overflow:hidden}}
.card::before{{content:"";position:absolute;left:0;top:0;bottom:0;width:6px;
  background:linear-gradient(180deg,var(--c),var(--c2))}}
.card:hover{{transform:translateY(-2px);box-shadow:0 12px 26px rgba(0,0,0,.14)}}
.card .pf{{display:inline-block;font-family:'Jost',sans-serif;font-size:11px;font-weight:700;
  letter-spacing:.06em;color:#fff;background:var(--c);border-radius:999px;padding:3px 11px}}
.card h2{{margin:9px 0 5px;font-size:19px;font-weight:800}}
.card .meta{{font-size:13px;color:var(--muted);font-weight:500}}
.card .arrow{{position:absolute;right:18px;top:50%;transform:translateY(-50%);
  color:var(--c);font-size:20px}}

footer{{text-align:center;font-size:12px;color:var(--muted);margin-top:44px;
  font-family:'Jost',sans-serif;letter-spacing:.04em}}
{dark_css}

/* 320〜360pxの狭い端末：バッジ2列が収まらないので一回り小さくする（DCL LEAGUEのみ・375pxは56pxのまま） */
@media (max-width:365px){{
  ul.rank.dcl li .av{{width:54px;height:54px}}
  ul.rank.dcl li .bnsrow b{{font-size:9.5px;padding:1.5px 6px}}
  ul.rank.dcl li .bnsrow{{gap:3px 4px}}
}}
</style></head><body><div class="wrap">
{TT_SYMBOL}
<div class="brandbar"><img src="{brandlogo}" alt="DeNA Creator Links"></div>
{body}
<footer>DeNA Creator Links — Event Rankings</footer>
</div></body></html>"""


# TikTok ロゴ（2トーン）。ページに1回だけ埋め込み、各カードから <use> で参照する。
TT_SYMBOL = (
    '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><symbol id="tt" viewBox="0 0 48 48">'
    '<path fill="#25F4EE" transform="translate(-1.6,1.4)" d="M30 6h5c.4 4.9 3.4 8.8 8 9.6v5c-3-.1-5.8-1-8.2-2.6V30a11.5 11.5 0 1 1-11.5-11.5c.6 0 1.2 0 1.7.1v5.2a6.4 6.4 0 1 0 4.5 6.2V6z"/>'
    '<path fill="#FE2C55" d="M30 6h5c.4 4.9 3.4 8.8 8 9.6v5c-3-.1-5.8-1-8.2-2.6V30a11.5 11.5 0 1 1-11.5-11.5c.6 0 1.2 0 1.7.1v5.2a6.4 6.4 0 1 0 4.5 6.2V6z"/>'
    '<path fill="#fff" opacity=".9" d="M30 6h5c.4 4.9 3.4 8.8 8 9.6v5c-3-.1-5.8-1-8.2-2.6V30a11.5 11.5 0 1 1-11.5-11.5c.6 0 1.2 0 1.7.1v5.2a6.4 6.4 0 1 0 4.5 6.2V6z"/>'
    '</symbol></svg>'
)


_BDM = None
def battle_dm_set():
    """data/battle_dm.json（課題申告シート N列「バトルDM可」の写し）。無ければ空。"""
    global _BDM
    if _BDM is None:
        f = DATA / "battle_dm.json"
        try:
            d = json.load(open(f, encoding="utf-8")) if f.exists() else {}
        except Exception:
            d = {}
        _BDM = {str(k).lstrip("@").lower() for k in (d.get("users") or {})}
    return _BDM


def bdm_on(user):
    u = str(user or "").lstrip("@").lower()
    return bool(u and u in battle_dm_set())


def bdm_badge(user, cls=""):
    """「バトルDM」バッジ。TikTokリンクの左（右上角）に置く。"""
    if not bdm_on(user):
        return ""
    c = f"bdm {cls}".strip()
    return f'<span class="{c}">バトルDM</span>' 


def tt_link(user, cls):
    """TikTokプロフィールへのリンク（ロゴアイコン）。userが無ければ空。"""
    if not user:
        return ""
    u = html.escape(str(user).lstrip("@"))
    return (f'<a class="{cls}" href="https://www.tiktok.com/@{u}" target="_blank" '
            f'rel="noopener nofollow" aria-label="{u} のTikTok"><svg><use href="#tt"/></svg></a>')


def avatar_html(r, cls="av"):
    """ライバーの丸アイコン。画像が無ければ表示名の頭文字で代替する。
    画像は tools/fetch_avatars.py が docs/assets/avatars/<ユーザー名>.webp に落とす。"""
    rel = av_relpath(r.get("user")) if r.get("user") else ""
    if rel and (DOCS / rel).exists():
        return f'<img class="{cls}" src="{rel}" alt="" loading="lazy" decoding="async">'
    ch = next((c for c in str(r.get("name") or "") if c.strip()), "")
    return f'<span class="{cls} avph" aria-hidden="true">{html.escape(ch)}</span>'


def render_item(rank, r, ev_cfg, maxscore, gap_text=""):
    display = ev_cfg.get("display", "value")
    top = f"top g{rank}" if rank <= 3 else ""
    num = f'<span class="m">{medal(rank)}</span><br>{rank}' if rank <= 3 else str(rank)
    name = html.escape(r["name"])
    user = r.get("user")
    gap = f'<div class="gap">{html.escape(gap_text)}</div>' if gap_text else ""
    tm = r.get("time")
    dy = r.get("days")
    fn = r.get("fans")
    parts = []
    if tm: parts.append(f"⏱ 配信 {html.escape(tm)}")
    if dy and dy.strip() not in ("0", ""): parts.append(f"📅 有効LIVE {html.escape(dy)}日")
    if fn and fn.strip() not in ("0", ""):
        flabel = ev_cfg.get("fans_label", "💛 アクティブファン")
        parts.append(f"{html.escape(flabel)} {html.escape(fn)}人")
    mt = r.get("matches") or 0
    if mt: parts.append(f"⚔️ LIVE Match {mt:,}回")
    # バッジは「獲得したものだけ」を出す。表示順はデザイン仕様書 §4 のとおり。
    # DCL LEAGUEは4種並ぶので「ボーナス」を省いて短くし、実績とは別の段に置く
    #（同じ段に流すとバッジの数でカードの高さが変わるため）。
    dcl = ev_cfg.get("skin") == "dcl"
    badges = []
    def bl(word):   # DCL LEAGUEはスマホで名前を隠して2列に収めるので span で包む
        return f'<span class="bl">{word} </span>' if dcl else f"{word} "
    bn = r.get("bonus") or 0
    if bn: badges.append(f'<b class="bns">🔥 {bl("継続ボーナス")}+{bn:,}pt</b>')
    bt = r.get("battle") or 0
    if bt: badges.append(f'<b class="bbat">⚔️ {bl("バトル回数" + ("" if dcl else "ボーナス"))}+{bt:,}pt</b>')
    ht = r.get("heartbonus") or 0
    if ht: badges.append(f'<b class="bheart">💖 {bl("新規ハートミー" + ("" if dcl else "ボーナス"))}+{ht:,}pt</b>')
    fp = r.get("fanpct") or 0
    if fp and ev_cfg.get("show_fanpct"):
        badges.append(f'<b class="bheart">💖 {bl("継続ハートミー" + ("" if dcl else "ボーナス"))}+{fp}%</b>')
    if not dcl:
        parts += badges          # 既存イベントはこれまでどおり実績と同じ段に並べる
        badges = []
    st = r.get("stamp") or 0
    if st: parts.append(f'<b class="stmp">🎯 スタンプ +{st:,}pt</b>')
    gd = r.get("grad")
    gtag = f'<span class="gradtag">🎓 {html.escape(gd)}</span>' if gd else ""
    tline = ('<div class="tm">' + "".join(f"<span>{x}</span>" for x in parts) + "</div>") if parts else ""
    if dcl:
        # 実績＝2列×2段で固定、バッジ＝その下の段（高さを揃えるため空でも段を置く）
        tline = ('<div class="tm stats">' + "".join(f"<span>{x}</span>" for x in parts) + "</div>"
                 + '<div class="bnsrow">' + "".join(badges) + "</div>")
    sub = gap + tline
    # 右上角の並び：[バトルDM] [🎓達成/昇格] [TikTok]。TikTokロゴは常にいちばん右で固定。
    tt_inline = ""
    tt_corner = tt_link(user, "ttcorner") if user else ""
    # バトルDM可のチップは運用で使わなくなったので DCL LEAGUE では出さない（2026-11-30 ユーザー指示）
    bdm = "" if dcl else bdm_badge(user, "wide-only")
    gcorner = f'<span class="gradcorner wide-only">{html.escape(gd)}</span>' if gd else ""
    nbadge = (1 if bdm else 0) + (1 if gcorner else 0)
    if tt_corner or bdm or gcorner:
        tt_corner = f'<div class="cnr">{bdm}{gcorner}{tt_corner}</div>' 
    spacer = '<i class="nmspace"></i>' if nbadge else ""
    nm = f'<div class="nm">{spacer}{name}{tt_inline}</div>'
    if display == "rank":
        body = f'{nm}{sub}'
        sc = ""
    elif display == "bar":
        pct = int(r["score"] / maxscore * 100) if maxscore else 0
        body = f'{nm}<div class="bar" style="width:{pct}%"></div>{sub}'
        sc = ""
    else:  # value
        val, unit = fmt_score(r["score"], ev_cfg)
        body = f'{nm}{sub}'
        sc = f'<div class="sc">{val}<span class="unit">{html.escape(unit)}</span></div>'
        # スマホ：TikTokロゴの下（ポイントの上）にバッジを置く
        stack = (f'<span class="gradcorner narrow-only">{html.escape(gd)}</span>' if gd else "") \
                + ("" if dcl else bdm_badge(user, "narrow-only"))
        if stack:
            sc = f'<div class="scwrap">{stack}{sc}</div>'
    av = avatar_html(r) if ev_cfg.get("icons") else ""
    return (f'<li class="{top} cnr{nbadge}">{tt_corner}<div class="num">{num}</div>{av}'
            f'<div class="body">{body}</div>{sc}</li>')


def rules_html(ev_cfg):
    """events.json の rules(セクション配列) を折りたたみ(details)で描画。無ければ空。"""
    rules = ev_cfg.get("rules")
    if not rules:
        return ""
    secs = []
    for s in rules:
        items = "".join(f"<li>{html.escape(str(it))}</li>" for it in s.get("items", []))
        secs.append(f'<div class="rsec"><div class="rh">{html.escape(s.get("h",""))}</div>'
                    f'<ul>{items}</ul></div>')
    return ('<details class="rules"><summary>📖 ランキングのルール</summary>'
            f'<div class="rbody">{"".join(secs)}</div></details>')


def leaguenav_html(ev_cfg):
    """上下のリーグへ飛ぶリンク（events.json の leaguenav）。
    左＝上位リーグ、右＝下位リーグ。片側だけの指定（最上位/最下位）もできる。
      "leaguenav": {"up": {"label": "DCL1", "url": "tiktok-202612-dcl1.html"},
                    "down": {"label": "DCL3", "url": "tiktok-202612-dcl3.html"}}
    """
    nav = ev_cfg.get("leaguenav") or {}
    up, down = nav.get("up"), nav.get("down")
    if not up and not down:
        return ""
    def btn(x, side):
        if not x:
            return '<span class="lgspacer"></span>'
        # icon（共通エンブレム）と img（ワードマーク）は別々に置く。
        # ワードマークは幅を固定した枠に左寄せで入れるので、リーグが変わっても
        # エンブレムの位置と文字の開始位置が揃う。
        icon = f'<img class="ic" src="{x["icon"]}" alt="">' if x.get("icon") else ""
        body = icon + (f'<span class="wm"><img src="{x["img"]}" alt="{html.escape(x["label"])}"></span>'
                       if x.get("img") else f'<b>{html.escape(x["label"])}</b>')
        arrow = '<span class="ar">←</span>' if side == "up" else '<span class="ar">→</span>'
        # bg/line があれば「行き先のリーグの色」をそのボタンに着せる
        st = (f' style="background:{x["bg"]};border-color:{x.get("line", "")}"'
              if x.get("bg") else "")
        return (f'<a class="{side}" href="{html.escape(x["url"])}"{st}>'
                + (arrow + body if side == "up" else body + arrow) + '</a>')
    return f'<div class="lgnav">{btn(up, "up")}{btn(down, "down")}</div>'


def note_html(ev_cfg):
    """ヒーロー直下に出す注記（events.json の topnote）。未指定なら何も出さない。"""
    t = ev_cfg.get("topnote")
    return f'<div class="topnote">{html.escape(t)}</div>' if t else ""


def links_html(ev_cfg):
    """events.json の links([{label,url}])をランキング下部にボタンで並べる。無ければ空。"""
    links = ev_cfg.get("links")
    if not links:
        return ""
    items = "".join(
        f'<a href="{html.escape(l["url"])}" target="_blank" rel="noopener">'
        f'<span>{html.escape(l["label"])}</span></a>' for l in links)
    return f'<div class="linkbox">{items}</div>'


def _load_stamp_pts(ev_cfg, tier):
    """スタンプラリー獲得pt(id→pt)を返す。無ければ None。
    優先: repo内 data/stamp_points.json（{"pts":{id:{beginner,rise}}}）＝GitHub Actionsのランナーでも読める。
    フォールバック: 隣の stamp-rally リポジトリの _manifest.json（ローカル実行時のみ存在）。
    """
    p = DATA / ev_cfg.get("stamp_points", "stamp_points.json")
    if p.exists():
        d = json.load(open(p, encoding="utf-8"))
        return {cid: int((v or {}).get(tier, 0) or 0) for cid, v in (d.get("pts") or {}).items()}
    if STAMP_MANIFEST.exists():
        m = json.load(open(STAMP_MANIFEST, encoding="utf-8"))
        return {x["id"]: int((x.get("pts") or {}).get(tier, 0) or 0) for x in m.get("livers", [])}
    return None


def apply_stamp(rows, ev_cfg):
    """スタンプラリー獲得ptを各行の score に合算する（再ランキングは後段の score ソートで自動）。
    ev_cfg に stamp_tier があるときだけ動く＝未設定イベントは無挙動（元表示のまま）。
      ・ティア別：ビギナーランキング=beginner / RISEランキング=rise（卒業者はビギナー分を引き継がない）
      ・突合：公開CSVにIDは無いので、非公開の data/<stamp_snapshot>（id↔name↔基礎pt）で
              (name, 基礎pt) → クリエイターID を引き、_manifest.json の pts[tier] を足す。
    """
    tier = ev_cfg.get("stamp_tier")
    snap_name = ev_cfg.get("stamp_snapshot")
    if not (tier and snap_name):
        return
    if ev_cfg.get("stamp_add") is False:   # 2026-11〜：スタンプptはランキングに反映しない（スタンプラリー自体は継続）
        print("  - stamp: このイベントは合算しない設定（stamp_add:false）")
        return
    snap_path = DATA / snap_name
    pts_by_id = _load_stamp_pts(ev_cfg, tier)   # id→pt（repo内 data/stamp_points.json 優先／無ければstamp-rally直読み）
    if not (snap_path.exists() and pts_by_id is not None):
        print(f"  ! stamp: データ未検出（{snap_path.name} / stamp_points）→ 合算スキップ")
        return
    snap = json.load(open(snap_path, encoding="utf-8"))
    ranks = snap.get("ranks", snap) if isinstance(snap, dict) else {}
    id_by = {(str(v.get("name", "")).strip(), int(v.get("pt", 0))): cid
             for cid, v in ranks.items()}
    # 名前フォールバック（同一snapshot内で一意な名前のみ。pt整形がずれても拾えるように）
    name_ids = {}
    for cid, v in ranks.items():
        name_ids.setdefault(str(v.get("name", "")).strip(), []).append(cid)
    id_by_name = {nm: ids[0] for nm, ids in name_ids.items() if len(ids) == 1}
    # フラグ用の記録を読む：ビギナー=卒業記録(🎓)、RISE=300万pt達成記録(🏆)
    grad = {}
    if tier == "beginner":
        gf = DATA / "beginner_graduated.json"
        if gf.exists():
            try: grad = (json.load(open(gf, encoding="utf-8")) or {}).get("livers", {}) or {}
            except Exception: grad = {}
    mstone = {}
    if tier == "rise":
        mf = DATA / "rise_milestone.json"
        if mf.exists():
            try: mstone = (json.load(open(mf, encoding="utf-8")) or {}).get("livers", {}) or {}
            except Exception: mstone = {}
    hit = 0
    for r in rows:
        cid = id_by.get((r["name"], int(r["score"]))) or id_by_name.get(r["name"])
        stamp = pts_by_id.get(cid, 0) if cid else 0
        if stamp > 0:
            r["stamp"] = stamp
            r["score"] += stamp
            hit += 1
        # ビギナー：🎓 卒業フラグ（M/D ◯位 卒業）
        gv = grad.get(cid) if (cid and tier == "beginner") else None
        if gv:
            md = gv.get("grad_md")
            if not md and gv.get("graduated_on"):
                go = gv["graduated_on"]; md = f"{int(go[5:7])}/{int(go[8:10])}"
            gr = gv.get("grad_rank")
            if md:
                r["grad"] = f"🎓 {md} {gr}位 昇格" if gr else f"🎓 {md} 昇格"
                r["grad_on"] = gv.get("graduated_on") or ""
        # RISE：🏆 達成フラグ（M/D ◯万pt達成！）※達成ラインは月別 events.json の milestone_pt
        mv = mstone.get(cid) if (cid and tier == "rise") else None
        if mv:
            md = mv.get("achieved_md")
            if not md and mv.get("achieved_on"):
                ao = mv["achieved_on"]; md = f"{int(ao[5:7])}/{int(ao[8:10])}"
            if md:
                man = int(ev_cfg.get("milestone_pt", 3000000)) // 10000
                r["grad"] = f"🏆 {md} {man}万pt達成！"
                r["grad_on"] = mv.get("achieved_on") or ""
    print(f"  ✓ stamp合算({tier}): {hit}名に加点")


def grad_sort_key(r, ev_cfg):
    """達成日の並べ替えキー。achieved_on(YYYY-MM-DD)優先、無ければ表示の M/D から組む。"""
    iso = r.get("grad_on") or ""
    if len(iso) >= 10:
        return iso
    md = re.search(r"(\d+)/(\d+)", r.get("grad") or "")
    if md:
        year = (ev_cfg.get("period_start") or "2026-01-01")[:4]
        return f"{year}-{int(md.group(1)):02d}-{int(md.group(2)):02d}"
    return "9999-99-99"


GRAD_FRESH_DAYS = 2      # 昇格したては開いたまま見せる日数（達成日を1日目と数える）


def grad_is_fresh(r, ev_cfg):
    """達成日が「データ期間末から数えて GRAD_FRESH_DAYS 日以内」か。
    サイトの“今日”は実日付ではなくデータ期間末（Backstageの2日遅れを吸収した日）なので、
    達成日 == 期間末 が1日目、その翌日ぶんのデータで2日目、そこから先は畳んだ中に入る。"""
    on = (r.get("grad_on") or "")[:10]
    asof = str(ev_cfg.get("period_end") or "")[:10]
    if len(on) < 10 or len(asof) < 10:
        return True                     # 日付が分からないときは開いておく（消えるより安全）
    try:
        d = (datetime.strptime(asof, "%Y-%m-%d") - datetime.strptime(on, "%Y-%m-%d")).days
    except ValueError:
        return True
    return 0 <= d < GRAD_FRESH_DAYS


def graduates_html(grads, ev_cfg):
    """達成/卒業した人をランキングから外し、上部のショーケースに並べる。
    人数が増えても縦に伸び続けないよう、昇格して GRAD_FRESH_DAYS 日を過ぎた人は
    <details> に畳む（既定は閉じた状態。タップで開く）。"""
    if not grads:
        return ""
    label = ev_cfg.get("graduate_label") or "🎓 クリア"
    mp = ev_cfg.get("milestone_pt")
    sub = f'<span class="gsub">{int(mp)//10000:,}万pt</span>' if mp else ""   # 見出しが「◯◯クリア」なので重複させない
    unit = html.escape(ev_cfg.get("score_label", ""))
    dcl = is_dcl_league(ev_cfg)
    lis = []
    for i, r in enumerate(grads):
        val, _ = fmt_score(r["score"], ev_cfg)
        meta = []
        gd = r.get("grad") or ""
        md = re.search(r"(\d+/\d+)", gd)
        if md: meta.append(f'<span class="gday">{md.group(1)} クリア</span>')
        if r.get("time"): meta.append(f'<span>⏱ 配信 {html.escape(r["time"])}</span>')
        if r.get("days"): meta.append(f'<span>📅 有効LIVE {html.escape(r["days"])}日</span>')
        if r.get("fans"):
            flabel = ev_cfg.get("fans_label", "💛 ファン")
            meta.append(f'<span>{html.escape(flabel)} {html.escape(r["fans"])}人</span>')
        # バトルDM可のチップは運用で使わなくなったのでDCL LEAGUEでは出さない（2026-11-30 ユーザー指示）。
        # ★render_item では同日に外したが、この昇格枠だけ消し漏れていた（2026-12-17 修正）。
        nb = "" if dcl else bdm_badge(r.get("user"), "narrow-only")   # スマホ用（ロゴの下＝ptの上）
        _wb = "" if dcl else bdm_badge(r.get("user"), "wide-only")
        tt = f'<div class="cnr">{_wb}{tt_link(r.get("user"), "ttcorner")}</div>'  # ランキングと同じ右上角
        av = avatar_html(r) if ev_cfg.get("icons") else ""
        lis.append(f'<li>{tt}<div class="gmedal">{"👑" if i == 0 else "🏆"}</div>{av}'
                   f'<div class="gbody"><div class="gnm">{html.escape(r["name"])}</div>'
                   f'<div class="gmeta">{"".join(meta)}</div></div>'
                   f'<div class="scwrap">{nb}<div class="gsc">{val}'
                   f'<span class="unit">{unit}</span></div></div></li>')
    note = ev_cfg.get("graduate_note") or "クリアした方はランキングから外れます（以降の順位は繰り上がります）"
    # 畳むのは DCL LEAGUE のページだけ（過去のRISE等は従来どおり全員ぶん並べる）
    fold = dcl
    fresh = [li for li, r in zip(lis, grads) if not fold or grad_is_fresh(r, ev_cfg)]
    past = [li for li, r in zip(lis, grads) if fold and not grad_is_fresh(r, ev_cfg)]
    body = f'<ul>{"".join(fresh)}</ul>' if fresh else ""
    if past:
        n = len(past)
        body += (f'<details class="gpast"><summary>'
                 f'<span class="gpt">これまでの昇格者 {n}名</span>'
                 f'<span class="gpc">開く</span></summary>'
                 f'<ul>{"".join(past)}</ul></details>')
    skin = " dcl" if dcl else ""
    return (f'<div class="gradbox{skin}"><div class="inner">'
            f'<div class="ghead">{html.escape(label)}{sub}</div>'
            f'{body}'
            f'<div class="gnote">{html.escape(note)}</div></div></div>')


def apply_clear_badges(rows, ev_cfg):
    """クリア記録JSONを読み、達成日バッジ（例「🎓 11/4 クリア」）を付ける。
    RISE1/RISE2は apply_stamp 内（stamp_tier別）で付けているが、スタンプ加点を使わない
    RISE3はそこを通らないため、この関数で同じ見た目のバッジを付ける。
    events.json 例: "clear_badge": {"file": "rise3_cleared.json", "label": "🎓 {md} クリア"}"""
    src = ev_cfg.get("clear_badge")
    if not src:
        return
    f = DATA / src.get("file", "")
    if not f.exists():
        return
    try:
        doc = json.load(open(f, encoding="utf-8")) or {}
    except Exception:
        return
    m = re.search(r"tiktok-(\d{4})(\d{2})-", ev_cfg.get("id", ""))
    if m and doc.get("month") and doc["month"] != f"{m.group(1)}-{m.group(2)}":
        return                      # 別の月の記録は使わない（月替わりで持ち越さない）
    #   突合はユーザー名(@xxx)を優先する。表示名は改名されると記録と一致しなくなり、
    #   クリア済みなのにランキング本体に居座る事故が起きるため（例: こざる→生肉女）。
    by_name, by_user = {}, {}
    for v in (doc.get("livers") or {}).values():
        nm = str(v.get("name", "")).strip()
        us = str(v.get("user", "")).strip()
        md = v.get("clear_md") or v.get("achieved_md") or v.get("grad_md") or ""
        co = v.get("cleared_on") or v.get("graduated_on") or v.get("achieved_on") or ""
        if not md and co:
            md = f"{int(co[5:7])}/{int(co[8:10])}"
        if not md:
            continue
        if nm:
            by_name.setdefault(nm, []).append((md, co))
        if us:
            by_user.setdefault(us, []).append((md, co))
    label = src.get("label", "🎓 {md} クリア")
    hit = 0
    for r in rows:
        mds = by_user.get(str(r.get("user", "")).strip()) if r.get("user") else None
        if not mds:
            mds = by_name.get(r["name"])
        if mds and len(mds) == 1:   # 同名が複数いる場合は付けない（誤表示を防ぐ）
            md, co = mds[0]
            r["grad"] = label.format(md=md)
            if co:
                r["grad_on"] = co       # YYYY-MM-DD（「昇格して2日間だけ開いて見せる」判定に使う）
            hit += 1
    if hit:
        print(f"  ✓ クリアバッジ: {hit}名")


def build_event(ev_cfg, report):
    # プラットフォーム既定テーマに、events.json の theme(accent/accent2/hero/dark/favicon/logo)を上書き
    theme = dict(PF_THEME.get(ev_cfg["platform"], DEFAULT_THEME))
    theme.update(ev_cfg.get("theme", {}))
    if ev_cfg["source"] == "pococha_report":
        rows, meta = rows_from_pococha(ev_cfg, report)
    else:
        rows, meta = rows_from_csv(ev_cfg)
    apply_stamp(rows, ev_cfg)   # スタンプラリー獲得ptを合算（stamp_tier設定時のみ）→ 直後のソートで再ランキング
    apply_clear_badges(rows, ev_cfg)   # RISE3のクリア達成日バッジ
    rows.sort(key=lambda r: r["score"], reverse=True)
    # graduate_showcase:true なら達成/卒業フラグの付いた人をランキングから外し、上部の別枠へ
    grads = []
    if ev_cfg.get("graduate_showcase"):
        grads = [r for r in rows if r.get("grad")]
        grads.sort(key=lambda r: (grad_sort_key(r, ev_cfg), -r["score"]))
        if grads:
            rows = [r for r in rows if not r.get("grad")]
    maxscore = rows[0]["score"] if rows else 0
    total = len(rows)
    top_n = ev_cfg.get("top_n", TOP_N)
    shown = rows[:top_n]
    now = datetime.now(JST).strftime("%Y-%m-%d %H:%M")
    # 次の1人までの距離（show_gap:true のとき各行に表示）
    gap_unit = ev_cfg.get("score_label", "")
    def gap_for(i, r):
        if not ev_cfg.get("show_gap"):
            return ""
        if not r.get("score"):
            return ""              # まだ0ptの在籍者には距離を出さない
        if i == 1:
            return "首位"
        need = int(round(shown[i - 2]["score"] - r["score"])) + 1
        return f"あと {need:,}{gap_unit} で1人抜き"
    items = "".join(render_item(i, r, ev_cfg, maxscore, gap_for(i, r))
                    for i, r in enumerate(shown, 1))
    period = f"{meta['period_start']} 〜 {meta['period_end']}" if meta["period_start"] else ""
    # show_count:false で参加人数の表記を消せる（上位N位のみ表示中はその旨だけ出す）
    if ev_cfg.get("show_count", True):
        cap = f"（上位{top_n}位 / 参加 {total} 名）" if total > top_n else f"／ 参加 {total} 名"
        if grads:
            cap += f"／ クリア {len(grads)} 名"
    else:
        cap = f"（上位{top_n}位）" if total > top_n else ""
    # theme.logo があればタイトル1行目をロゴ画像に差し替え、2行目以降をサブタイトルにする
    tlines = meta["title"].split("\n")
    if theme.get("logo"):
        # hero_sub を指定すると、ロゴの下に出す見出しをタイトルと別にできる
        #（未指定なら従来どおりタイトルの2行目以降）
        sub = (html.escape(ev_cfg["hero_sub"]) if ev_cfg.get("hero_sub")
               else "<br>".join(html.escape(x) for x in tlines[1:]))
        head = (f'<img class="herologo" src="{theme["logo"]}" alt="{html.escape(tlines[0])}">'
                + (f'<div class="herosub">{sub}</div>' if sub else ""))
    else:
        head = f"<h1>{html.escape(meta['title']).replace(chr(10), '<br>')}</h1>"
    body = f"""<header class="hero">
  <div class="chip">{html.escape(theme['label'])}</div>
  {head}
  <div class="meta">{period}　{cap}</div>
</header>
{leaguenav_html(ev_cfg)}
<div class="updated">最終更新: {now} JST</div>
{note_html(ev_cfg)}
{rules_html(ev_cfg)}
{graduates_html(grads, ev_cfg)}
{'<div class="ranklead">▼ 現在のランキング</div>' if grads else ''}
<ul class="rank{' icons' if ev_cfg.get('icons') else ''}{' dcl' if ev_cfg.get('skin') == 'dcl' else ''}">{items}</ul>
{links_html(ev_cfg)}"""
    (DOCS / f"{ev_cfg['id']}.html").write_text(
        page_shell(meta["title"], body, theme), encoding="utf-8")
    return meta


def build_index(cards_meta):
    now = datetime.now(JST).strftime("%Y-%m-%d %H:%M")
    # 開催日が新しい順（開始日→終了日の降順）に並べる。日付は YYYY-MM-DD なので文字列比較でOK
    # 開催日が新しい順。同じ期間なら events.json の order 昇順（RISE1→RISE2→RISE3）
    cards_meta = sorted(
        cards_meta,
        key=lambda cm: (cm[1].get("period_start", ""), cm[1].get("period_end", ""),
                        -int(cm[0].get("order", 50))),
        reverse=True)
    cards = []
    for ev_cfg, meta in cards_meta:
        theme = dict(PF_THEME.get(ev_cfg["platform"], DEFAULT_THEME))
        theme.update(ev_cfg.get("theme", {}))   # 個別テーマ（RISEの黒×オレンジ等）を一覧カードにも反映
        period = f"{meta['period_start']} 〜 {meta['period_end']}" if meta["period_start"] else ""
        # card_url があれば外部ページへ直接リンク（別タブ）。無ければ通常どおり <id>.html へ
        href = html.escape(ev_cfg["card_url"]) if ev_cfg.get("card_url") else f'{ev_cfg["id"]}.html'
        target = ' target="_blank" rel="noopener"' if ev_cfg.get("card_url") else ''
        cards.append(
            f'<a href="{href}"{target}><div class="card" style="--c:{theme["accent"]};--c2:{theme.get("accent2", theme["accent"])}">'
            f'<span class="arrow">›</span>'
            f'<div class="pf">{html.escape(theme["label"])}</div>'
            f'<h2>{html.escape(ev_cfg.get("card_title") or meta["title"])}</h2>'
            f'<div class="meta">{period}</div></div></a>')
    body = f"""<header class="hero index-hero">
  <div class="chip">DeNA Creator Links</div>
  <h1>事務所イベント</h1>
  <div class="meta">Pococha ／ TikTok LIVE</div>
</header>
<div class="updated">最終更新: {now} JST</div>
<div class="card-list">{''.join(cards)}</div>"""
    (DOCS / "index.html").write_text(
        page_shell("事務所イベント", body, DEFAULT_THEME), encoding="utf-8")


def main():
    # 既定は従来どおり（docs/ に data/events.json の全イベント）。
    # --events/--out/--only は「公開せずローカルで試作を見る」ためのもの。
    global DOCS
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", default=str(DATA / "events.json"), help="設定ファイル（既定 data/events.json）")
    ap.add_argument("--out", default=str(DOCS), help="出力先（既定 docs/）")
    ap.add_argument("--only", default="", help="idにこの文字列を含むイベントだけ生成する")
    a = ap.parse_args()
    DOCS = Path(a.out)
    DOCS.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(Path(a.events).read_text(encoding="utf-8"))
    if a.only:
        cfg["events"] = [e for e in cfg["events"] if a.only in e.get("id", "")]
        if not cfg["events"]:
            raise SystemExit(f"❌ --only {a.only} に合うイベントが無い")
    report = load_pococha_report()
    cards_meta = []
    for ev_cfg in cfg["events"]:
        if ev_cfg.get("static"):
            # 手作りの静的ページ（docs/<id>.html を直接置く）。ページは生成せず一覧カードだけ出す
            meta = {"title": ev_cfg["title"],
                    "period_start": ev_cfg.get("period_start", ""),
                    "period_end": ev_cfg.get("period_end", "")}
            cards_meta.append((ev_cfg, meta))
            print(f"  静的: {ev_cfg['id']}.html  [{ev_cfg['platform']}] {meta['title']}（一覧カードのみ）")
            continue
        meta = build_event(ev_cfg, report)
        cards_meta.append((ev_cfg, meta))
        print(f"  生成: {ev_cfg['id']}.html  [{ev_cfg['platform']}] {meta['title']} ({ev_cfg.get('display','value')})")
    build_index(cards_meta)
    print(f"  生成: index.html  (イベント {len(cards_meta)} 件)")
    print(f"完了 → {DOCS}")


if __name__ == "__main__":
    main()

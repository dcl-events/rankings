# DCL LEAGUE（12月〜・旧RISE）デザイン試作

**公開していません。** ここは「12月からの見た目」を手元で見るための場所で、
本番の `docs/`・`data/events.json`・毎朝のルーティンには一切触りません。

```bash
python3 design/make_draft.py          # 下書きCSV＋設定を作って design/preview/ に生成
# 見るとき: Claude Code の preview "de-design"（http://localhost:4175）、または
python3 -m http.server 4175 --directory design/preview
```

生成されるのは `tiktok-202612-dcl1.html` 〜 `-dcl4.html` と `index.html`。

## 方針（2026-11-30 ユーザー指示）

- **ページの作りは今のRISEのまま**。`build.py` で生成する（別実装は作らない）。
- 変えたのは **名称（DCL1〜DCL4）・ロゴ・配色（白基調）** と、
  **デザイン仕様書で「足りない」とされた指標の追加**だけ。
- 池さんのデザイン仕様書はRISEをもとに書かれているので、それに合わせて指標を足す。

## 本番 `build.py` に入れた追加（既存イベントは未指定＝従来どおり）

| 追加した設定 | 中身 |
| --- | --- |
| `matches_field` | ⚔️ LIVE Match 数（回）を実績に出す |
| `battle_field` | ⚔️ バトル回数ボーナス（pt）のバッジ |
| `heartbonus_field` | 💖 新規ハートミーボーナス（pt）のバッジ |
| `show_fanpct` | 💖 継続ハートミーボーナス（%）のバッジ |
| `skin: "dcl"` | バッジを淡色のピルに／TikTokボタンを黒／スマホはポイントを次行へ |
| `theme.pagebg` / `theme.heroink` / `theme.heroline` | 白基調ページ用（ヒーローを濃色文字に） |
| `build.py --events / --out / --only` | 公開せずローカルに生成するため |

⚠️ 既存のRISE3設定には使われていない `heart_field` が残っているため、
新規ハートミーのキーは **`heartbonus_field`** にしてある（`heart_field` を有効化すると
本番のRISE3に勝手にバッジが出る）。

## 試作データについて

12月のデータはまだ無いので、**最新の creator_data TSV で12月式を試算**している。

- ポイント＝仕様書の12月式（バトル回数 `min(回数,50)×4,000`／新規ファン `min(人数,50)×4,000`／
  継続ボーナス50,000／アクティブファン10人ごと+1%・上限+20%）
- リーグ分けは **当月pt**（本番は前月pt）。境界は 20万／80万／300万pt
- 参加条件は4リーグ共通で当月1ダイヤ以上
- アイコンは `docs/assets/avatars/` ＋ 旧RISE卒業組（＝新DCL1層）を `design/_src/avatars/` に補完

`design/draft/`・`design/preview/`・`design/_src/` は `.gitignore` 済み（素材 `design/assets/` だけ追跡）。

## 正本

- ポイント・リーグ：Notion「12月からのDeリーグ仕様書（旧RISE）」`423ba32c1d9c81ac975afe8a3ca9b193`
- デザイン：Notion「Deリーグ サイトデザイン仕様書（12月〜）」`425ba32c1d9c8151bd2afda67c7542a0`

## まだ決まっていないこと（仕様書に「未決」と書かれているもの）

- 同点時の並び順、昇格者0人のときの表示
- DCL1の除外リスト（指定された人をどのランキングにも載せない）の基準と運用シート
- バッジに人数を併記するか（例「⚔️ バトル回数ボーナス 12回 +48,000pt」）

## 上下リーグへのリンク（2026-12-01 いったん外した／復活できる）

ページ上部に「← DCL1 ／ DCL3 →」を出す機能。**ユーザー指示で一旦なし**にしたが、
仕組み（`build.py` の `leaguenav_html()` とCSS `.lgnav`）はそのまま残してある。

戻し方は2つだけ:

1. 本番 → `data/events.json` の各DCLイベントに `leaguenav` を戻す。
   退避してある **`design/leaguenav-backup.json`** の中身をそのまま貼れば元通り。
2. 試作 → `design/make_draft.py` の **`LEAGUE_NAV = True`**。

設定の形（DCL2の例・左＝上位／右＝下位）:

```json
"leaguenav": {
  "up":   {"label": "DCL1", "url": "tiktok-202612-dcl1.html",
           "icon": "assets/dcl_league_favicon.png", "img": "assets/dcl1_wordmark.png",
           "bg": "<DCL1のhero>", "line": "<DCL1のline>"},
  "down": {"label": "DCL3", "url": "tiktok-202612-dcl3.html",
           "icon": "assets/dcl_league_favicon.png", "img": "assets/dcl3_wordmark.png",
           "bg": "<DCL3のhero>", "line": "<DCL3のline>"}
}
```

見た目の決定事項（手戻り防止のため記録）:

- 「上位／下位」の文字は**出さない**（ロゴで分かるため・ユーザー指示）
- アイコン（共通エンブレム26px）と**ワードマークは別画像**にする。ワードマークは幅70pxの枠に
  左寄せ＝リーグが変わってもエンブレムの位置と文字の開始位置が揃う
- ボタン幅は `min-width:148px`＋中央寄せで全リーグ統一（ロゴ画像の横幅差を吸収）
- ボタンの地色は**行き先リーグの素材**（DCL2ページなら上がダイヤ、下がシルバー）
- 矢印は外側（上位は左、下位は右）、色はそのページのアクセント色
- スマホはアイコン22px・ワードマーク枠60px・`min-width:128px` で1行に収まる

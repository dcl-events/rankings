#!/bin/bash
# TikTok LIVE ランキング 日次更新（ビギナー＋⚡️DCL RISE⚡️を1本のSlack投稿にまとめる）
#   通常は tiktok-creator-data-daily の完了直後に、その手順5から呼ばれる（取りこぼし時のみ 15:00 の tiktok-beginner-rise-ranking-daily）。
#   最新TSV(=tiktok-creator-data-daily の成果物)を読む → 両ランキングのCSV生成＋順位差分
#   → build 1回 → git push 1回 → 最後に「まとめSlack投稿本文」だけを標準出力に出す。
#   実際の投稿はタスク側が MCP(conversations_add_message) で ito_sukeaki名義で行う。
#   診断ログは tools/daily-rankings.log と標準エラーへ。標準出力はSlack本文のみ。
set -uo pipefail
REPO="$HOME/Claude/event-rankings"
cd "$REPO" || { echo "❌ event-rankings が見つかりません"; exit 1; }
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$HOME/.local/node/bin:$PATH"

LOG="$REPO/tools/daily-rankings.log"
say(){ echo "[$(date '+%F %T')] $*" >> "$LOG"; }
fail(){ say "❌ $1"; echo "<@U0A6WU3P3LL>"; echo "⚠️ TikTok LIVEランキング 自動更新に失敗（$1）。サイトは更新していません。"; exit 1; }

LOCK="$REPO/tools/.rankings.lock"
if ! mkdir "$LOCK" 2>/dev/null; then say "既に実行中のため中止"; echo "（既に実行中のためスキップ）"; exit 0; fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT

# 0. 当日分TSVの到着を待つ
#    tiktok-creator-data-daily(通常10:06)が遅れると前日TSVを読んでしまい、期間ラベルが
#    1日古いランキングを公開してしまう（2026-09-12に発生：取得が11:56完了で10:30の更新に間に合わず）。
#    当日DL分が出るまで最大 WAIT_MAX_MIN 分だけ待ち、それでも来なければ警告を添えて前日分で続行する。
WAIT_MAX_MIN="${RANKINGS_WAIT_MAX_MIN:-20}"
WAIT_INTERVAL=120
TSV_DIR="$HOME/Claude/tiktok-automation/out"
latest_tsv_date(){ ls "$TSV_DIR"/creator_data_*.tsv 2>/dev/null | sort | tail -1 \
  | sed -n 's/.*creator_data_\([0-9-]\{10\}\)_.*/\1/p'; }
TODAY="$(date '+%Y-%m-%d')"
STALE_NOTE=""
waited=0
while [ "$(latest_tsv_date)" != "$TODAY" ] && [ "$waited" -lt $((WAIT_MAX_MIN * 60)) ]; do
  say "当日分TSV待ち（最新=$(latest_tsv_date) / 経過 $((waited / 60))分）"
  sleep "$WAIT_INTERVAL"
  waited=$((waited + WAIT_INTERVAL))
done
if [ "$(latest_tsv_date)" = "$TODAY" ]; then
  [ "$waited" -gt 0 ] && say "当日分TSVを検知（$((waited / 60))分待機）"
else
  STALE_NOTE="⚠️ 本日のクリエイターデータ取得が${WAIT_MAX_MIN}分待っても届かなかったため、前日DL分（$(latest_tsv_date)）で更新しています。"
  say "$STALE_NOTE"
fi

# データ期間末 = 実際に読むTSVのDL日 - 2日（Backstageの反映遅れ。tools/data_asof.py 参照）
DATE="$(python3 tools/data_asof.py --fmt md 2>>"$LOG")"
[ -n "$DATE" ] || fail "データ期間末の判定に失敗（TSVが見つからない等）"
# 対象月 = そのデータ期間末が属する月。9/1・9/2は8月を締め続け、9/3から9月へ自動で切り替わる。
# 前月のイベント/CSVはそのまま残る（＝最終状態で凍結アーカイブ）。
MONTH="$(python3 tools/data_asof.py --fmt month 2>>"$LOG")"
[ -n "$MONTH" ] || fail "対象月の判定に失敗（TSVが見つからない等）"
# クリア/昇格の記録日は「実行日」ではなく「データ期間末」にする（★2026-12-03 ユーザー指摘で修正）。
# 実行日だと、12/2の実行で11/30ぶんのデータを読んだときに「12/2クリア」と記録され、
# 12月に動いていないRISEに12月の日付が付いてしまう。
ASOF="$(python3 tools/data_asof.py 2>>"$LOG")"
[ -n "$ASOF" ] || fail "データ期間末(YYYY-MM-DD)の判定に失敗"
YM="${MONTH/-/}"
# 対象月のイベントがevents.jsonに無ければ前月から複製して用意する
python3 tools/ensure_month_events.py --month "$MONTH" 2>>"$LOG" || fail "対象月イベントの用意に失敗"
# サイト側の表示期間(period_end)も同じ日付に揃える
# RISE2のidは2026-11から rise2（それ以前は newcomer）。両方渡して存在する方だけ更新させる。
python3 tools/data_asof.py --set-events "tiktok-${YM}-newcomer,tiktok-${YM}-rise2,tiktok-${YM}-rise,tiktok-${YM}-rise3,tiktok-${YM}-dcl1,tiktok-${YM}-dcl2,tiktok-${YM}-dcl3,tiktok-${YM}-dcl4" \
  >/dev/null 2>>"$LOG" || fail "period_end の更新に失敗"
say "===== 開始 (month=$MONTH date=$DATE) ====="

# 0-2. RISEチェックシート「バトルDM可」列を取り込む（TikTokリンク左の⚔バッジ用。列名で読むため位置非依存）。
#      人が入力する列を読むだけ。失敗しても非致命（前回値のまま続行）。
"$HOME/Claude/pococha/.venv/bin/python" tools/battle_dm.py >>"$LOG" 2>&1 \
  && say "battle_dm.json 更新OK" || say "⚠️ バトルDM可の取り込みに失敗（前回値のまま続行）"

# 0-3. 掲載NGリストを取り込む（「DeLEAGUE配信NGリスト」タブ gid=56686708 が正本）。
#      ★ランキング生成の前に読む＝その日のCSV/snapshot/シートから最初から外すため。
#      失敗しても非致命（前回値のまま続行＝NGの人を誤って再掲載しない fail-closed）。
"$HOME/Claude/pococha/.venv/bin/python" tools/sync_excluded.py >>"$LOG" 2>&1 \
  && say "掲載NGリスト 取り込みOK" || say "⚠️ 掲載NGリストの取り込みに失敗（前回値のまま続行）"

# 1. ランキング生成。2026-12からは DCL LEAGUE（DCL1〜DCL4）、それ以前は従来のRISE。
#    DCLは下のリーグから走らせる＝昇格記録(data/dcl<N>_cleared.json)を上のリーグが拾えるようにするため。
DCL=0; R3=""; BEG=""; RISE=""; D1=""; D2=""; D3=""; D4=""
if [[ "$MONTH" > "2026-11" ]]; then
  DCL=1
  for L in 4 3 2 1; do
    OUT="$(python3 tools/daily_dcl.py --league "$L" --month "$MONTH" --date "$DATE" --asof "$ASOF" --bare 2>>"$LOG")"
    [ -n "$OUT" ] || fail "DCL${L} 生成失敗（前月ptの凍結漏れ／TSV無し等）"
    eval "D${L}=\$OUT"
  done
  say "DCL LEAGUE 生成OK（DCL1〜DCL4）"
else
  # 1-0. ⚡️DCL RISE3⚡️（最下位リーグ／ハートミー加点）。RISE2より先に走らせる＝
  #      当月クリア者(data/rise3_cleared.json)をRISE2が「即エントリー」として拾えるようにするため。
  R3="$(python3 tools/daily_rise3.py --month "$MONTH" --date "$DATE" --asof "$ASOF" --bare 2>>"$LOG")"
  [ -n "$R3" ] || say "⚠️ RISE3生成失敗（前回値のまま続行）"

  # 1. ビギナー（当月10万pt到達で卒業→7日猶予後に自動で掲載終了）※最新stampで合算順を計算
  BEG="$(python3 tools/daily_beginner.py --month "$MONTH" --floor 1000 --date "$DATE" --asof "$ASOF" --bare 2>>"$LOG")"
  [ -n "$BEG" ] || fail "ビギナー生成失敗（データTSVが見つからない等）"

  # 2. ⚡️DCL RISE⚡️（中間層＋当月10万pt超えは即時ピック）※最新stampで合算順を計算
  RISE="$(python3 tools/daily_rise.py --month "$MONTH" --floor 1 --date "$DATE" --asof "$ASOF" --bare 2>>"$LOG")"
  [ -n "$RISE" ] || fail "RISE生成失敗（データTSVが見つからない等）"
fi

# 2-5. RISEチェックシート更新（★daily_rise3/beginner/rise の後＝今朝のsnapshotを読むため）。
#      当月ダイヤ等を最新化し、ランキング列=前月ptでRISE卒業/1/2/3を振り分け、
#      当月RISEランキングに載った新規ユーザーを名簿へ取り込む（昇格は前月ptで自動反映）。
#      スタンプラリーは2026-11廃止（合算・課題レポートは停止済）。失敗しても非致命（ランキング公開は止めない）。
if ! "$HOME/Claude/stamp-rally/tools/run-daily.sh" >>"$LOG" 2>&1; then
  say "⚠️ RISEチェックシート更新に失敗（続行）"
else
  say "RISEチェックシート更新OK"
fi

# 2-6. RISE1/2/3の当日ランキングをスプレッドシートの RISE1/RISE2/RISE3 タブへ書き出す
#      （★daily_rise3/beginner/rise の後＝今朝のsnapshotを読む。前日順位は前回書き出し分と比較）。
#      クリア（卒業）した人も順位に含めたまま載せる＝サイトとは違う（シートだけの仕様）。
#      失敗しても非致命（ランキング公開は止めない）。
if ! "$HOME/Claude/pococha/.venv/bin/python" tools/export_rank_sheets.py >>"$LOG" 2>&1; then
  say "⚠️ RISE1/2/3タブへの書き出しに失敗（続行）"
else
  say "RISE1/2/3タブ 書き出しOK"
fi

# 2-7. その日のDCLランキングを保存用スプレッドシートの「日付タブ」に積む（2026-12〜）。
#      DCL1〜4タブは毎朝洗い替えで前日が残らないので、1日1タブで履歴を残す。
#      失敗しても非致命（ランキング公開は止めない）。
if [[ "$MONTH" > "2026-11" ]]; then
  if ! "$HOME/Claude/pococha/.venv/bin/python" tools/archive_dcl_daily.py >>"$LOG" 2>&1; then
    say "⚠️ DCL日付タブへの保存に失敗（続行）"
  else
    say "DCL日付タブ 保存OK（$ASOF）"
  fi
fi

# 2-8. ライバーのアイコン画像を docs/assets/avatars/ に落とす（events.json の icons:true のイベント分だけ＝
#      2026-11はRISE1のみ先行）。URLを回収するのは run-daily.sh（tiktok-automation）の 2-c で、
#      署名付きURLは時間が経つと403になるので同じ朝のうちにここで画像化する。
#      装飾なので失敗しても非致命（前回落とした画像のまま続行）。
python3 tools/fetch_avatars.py --quiet >>"$LOG" 2>&1 \
  && say "アイコン画像 取得OK" || say "⚠️ アイコン画像の取得に失敗（前回分のまま続行）"

# 3. サイト再生成（両ランキングまとめて1回）
python3 build.py >>"$LOG" 2>&1 || fail "build失敗"

# 4. 変更があれば push（1回）
#    daily_*.py は実行した時点で snapshot（前回順位）を今回の順位で上書きする。
#    push に失敗して再実行すると「同じデータ同士の比較」になり、変動が0件と出てしまう
#    （2026-10-27に発生：朝の push 失敗→昼の再実行で「上位を抜いた人はいませんでした」と誤投稿）。
#    そこで push 失敗時は、今回の変動本文（BEG/RISE）を .git の中に保存しておき、
#    同じデータ期間末で再実行されたときは計算し直した本文ではなく保存分を使う。
#    .git の中なので git add -A で公開されることはない。
PENDING_DIR="$REPO/.git/pending-rankings"
PENDING="$PENDING_DIR/${MONTH}_${DATE//\//-}"
if [ "$DCL" = 1 ]; then
  if [ -f "$PENDING.d1" ] && [ -f "$PENDING.d4" ]; then
    D1="$(cat "$PENDING.d1")"; D2="$(cat "$PENDING.d2")"
    D3="$(cat "$PENDING.d3")"; D4="$(cat "$PENDING.d4")"
    say "前回 push 失敗時に保存した変動本文を使用（$PENDING）"
  fi
elif [ -f "$PENDING.beg" ] && [ -f "$PENDING.rise" ]; then
  BEG="$(cat "$PENDING.beg")"; RISE="$(cat "$PENDING.rise")"
  [ -f "$PENDING.r3" ] && R3="$(cat "$PENDING.r3")"
  say "前回 push 失敗時に保存した変動本文を使用（$PENDING）"
fi
save_pending(){
  mkdir -p "$PENDING_DIR" || { say "⚠️ 変動本文の保存に失敗"; return; }
  if [ "$DCL" = 1 ]; then
    printf '%s\n' "$D1" > "$PENDING.d1"; printf '%s\n' "$D2" > "$PENDING.d2"
    printf '%s\n' "$D3" > "$PENDING.d3"; printf '%s\n' "$D4" > "$PENDING.d4"
  else
    printf '%s\n' "$R3" > "$PENDING.r3"
    printf '%s\n' "$BEG" > "$PENDING.beg"; printf '%s\n' "$RISE" > "$PENDING.rise"
  fi
  say "変動本文を保存（$PENDING）"
}
if ! git diff --quiet || ! git diff --cached --quiet || [ -n "$(git status --porcelain)" ]; then
  git add -A && git commit -q -m "daily: ビギナー＋RISE ランキング更新 ($MONTH / $DATE)" \
    || { save_pending; fail "git commit失敗（ローカルは更新済み）"; }
else
  say "変更なし（commitスキップ）"
fi
# 前回 push に失敗して残ったコミットもここで送る（未送信が無ければ何もしない）
if [ -n "$(git log --oneline '@{u}..HEAD' 2>/dev/null)" ]; then
  if git push -q >>"$LOG" 2>&1; then
    say "push完了"
  else
    save_pending
    fail "git push失敗（ローカルは更新済み）"
  fi
else
  say "未送信コミットなし（pushスキップ）"
fi
# 送信できたので保存分は不要（古い期間末のものもまとめて片付ける）
rm -f "$REPO/.git/pending-rankings/"*.beg "$REPO/.git/pending-rankings/"*.rise \
      "$REPO/.git/pending-rankings/"*.r3 "$REPO/.git/pending-rankings/"*.d[1-4] 2>/dev/null
rmdir "$REPO/.git/pending-rankings" 2>/dev/null

say "===== 完了 ====="
# 5. Slack本文を「親」と「スレッド返信」の2つに分けて出力する。
#    区切りは ===THREAD=== の1行。タスク側は
#      親  = マーカーより前  → conversations_add_message（thread_ts なし）
#      詳細 = マーカーより後 → 同ツールに親の ts を thread_ts で指定
#    で2回投稿する。--bare 出力は「1行目=見出し / 2行目=URL / 3行目=空 / 4行目以降=詳細」。
#
#    ★2026-11-16 池さんの指示でスレッドの中身を変更：
#      細かい順位アップ（◯人抜きの一覧）はSlackに出さずスプレッドシートで見てもらう。
#      スレッドは tools/slack_notice.py が組み立てる（RISE昇格・RISE1卒業・RISE3新規参加・スプシ3枚）。
#      各日次スクリプトの詳細本文（順位変動つき）はログにだけ残す。
if [ "$DCL" = 1 ]; then
  {
    echo "----- 日次スクリプトの詳細本文（Slackには出さない） -----"
    printf '%s\n\n' "$D1"; printf '%s\n\n' "$D2"; printf '%s\n\n' "$D3"; printf '%s\n' "$D4"
  } >>"$LOG"
else
  beg_head="$(printf '%s\n' "$BEG" | head -2)"   # 🌱見出し＋URL
  rise_head="$(printf '%s\n' "$RISE" | head -2)"  # ⚡️見出し＋URL
  r3_head="$(printf '%s\n' "$R3" | head -2)"      # ⚡️RISE3見出し＋URL
  {
    echo "----- 日次スクリプトの詳細本文（Slackには出さない） -----"
    printf '%s\n\n' "$RISE"; printf '%s\n\n' "$BEG"; printf '%s\n' "$R3"
  } >>"$LOG"
fi

# --- 親メッセージ（短く：見出し＋メンション＋各リーグのURLだけ） ---
printf '%s\n' "📊 TikTok LIVE ランキング更新（${DATE}時点）"
printf '%s\n' "<@U0A6WU3P3LL> <@U097QG2V1JQ> <@U0A973X8H6C>"
[ -n "$STALE_NOTE" ] && printf '%s\n' "$STALE_NOTE"
printf '\n'
if [ "$DCL" = 1 ]; then
  printf '%s\n\n' "$(printf '%s\n' "$D1" | head -2)"
  printf '%s\n\n' "$(printf '%s\n' "$D2" | head -2)"
  printf '%s\n\n' "$(printf '%s\n' "$D3" | head -2)"
  printf '%s\n' "$(printf '%s\n' "$D4" | head -2)"
else
  printf '%s\n\n' "$rise_head"
  printf '%s\n' "$beg_head"
  [ -n "$R3" ] && printf '\n%s\n' "$r3_head"
fi

printf '\n%s\n' "===THREAD==="

# --- スレッド返信（昇格・卒業／新規参加／スプシURL。メンションは付けない） ---
NOTICE="$(python3 tools/slack_notice.py --date "$ASOF" 2>>"$LOG")"
if [ -n "$NOTICE" ]; then
  printf '%s\n' "$NOTICE"
else
  say "⚠️ slack_notice.py が空（スレッドはスプシURLだけ出す）"
  printf '%s\n' "📄 順位の詳細（当日順位・前日順位・◯人抜き）はスプレッドシートで確認"
  SS="https://docs.google.com/spreadsheets/d/1A-WSX4mteR-E5kY8V82dTUqoTcD0GDLA0Uq0qiDTzh4/edit?gid="
  if [ "$DCL" = 1 ]; then
    printf '%s\n' "DCL1 ${SS}25787704#gid=25787704"
    printf '%s\n' "DCL2 ${SS}383354794#gid=383354794"
    printf '%s\n' "DCL3 ${SS}1477837097#gid=1477837097"
    printf '%s\n' "DCL4 ${SS}1968425276#gid=1968425276"
  else
    printf '%s\n' "RISE1 ${SS}985924559#gid=985924559"
    printf '%s\n' "RISE2 ${SS}1431297116#gid=1431297116"
    printf '%s\n' "RISE3 ${SS}154264078#gid=154264078"
  fi
fi

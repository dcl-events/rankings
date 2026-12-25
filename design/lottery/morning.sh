#!/bin/zsh
# 朝ルーティン用：Liny取得→シート→アイコン更新→ページ公開→Slack文面
cd ~/Claude/event-rankings && python3 tools/fetch_avatars.py --all --quiet >/dev/null 2>&1; git add docs/assets/avatars
~/Claude/liny-read/lottery-entries.sh || { echo "❌ 失敗: Liny/シート/公開 (exit $?)"; exit 1; }
python3 ~/Claude/event-rankings/design/lottery/slack_post.py

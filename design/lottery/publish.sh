#!/bin/zsh
# シート→data_embed.js→b.html→公開（引数は make_data.py にそのまま渡す：--filled N --asof 12/29）
set -e
P=~/Claude/pococha/.venv/bin/python
cd ~/Claude/event-rankings/design/lottery
$P make_data.py "$@" 2>/dev/null
$P build.py >/dev/null 2>&1
cd ~/Claude/event-rankings
$P - <<'PY'
import re
s=open('design/lottery/b.html',encoding='utf-8').read()
s=re.sub(r'<title>.*?</title>','<title>ゆく年くる年キャンペーン｜抽選券</title><meta name="robots" content="noindex,nofollow">',s,1,flags=re.S)
open('docs/lottery-9c2100c99fbb3d8d/index.html','w',encoding='utf-8').write(s)
PY
git add docs/lottery-9c2100c99fbb3d8d
git diff --cached --quiet && { echo "no change"; exit 0; }
git commit -qm "lottery: 掲載データ更新

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push -q && echo pushed

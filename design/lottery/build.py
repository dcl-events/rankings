import re
"""試作3案を _src/*.html + data_embed.js から a/b/c.html に組み立てる（公開しない試作用）。"""
from pathlib import Path

D = Path(__file__).parent
data = (D / "data_embed.js").read_text()

AV = ".avimg{display:inline-grid;place-items:center;border-radius:50%;object-fit:cover;flex:none;background:#f6dbe5;color:#fff;font-weight:800}.avfb{background:linear-gradient(135deg,#f49ab4,#c9a7f0)}\n"
SNOW = "radial-gradient(rgba(255,255,255,.95) 1.6px,transparent 2.2px),radial-gradient(rgba(255,255,255,.7) 1px,transparent 1.6px)"
SNOW_SZ = "background-size:46px 46px,27px 27px;background-position:0 0,13px 19px"
WAVE = lambda c: f"radial-gradient(circle at 50% 100%,transparent 7px,{c} 8px,{c} 9px,transparent 10px,transparent 13px,{c} 14px,{c} 15px,transparent 16px)"

CSS = {
"a": AV + f"""
.row{{grid-template-columns:auto minmax(0,1fr) auto}}
.row .avimg{{width:44px;height:44px;grid-row:span 2;border:2px solid #fde3ea}}
.nm{{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}}
.nm small{{display:block;margin:0}}
.sub{{min-width:0;flex-wrap:wrap;gap:4px 8px}}
.deco{{font-size:20px;letter-spacing:8px;margin-bottom:4px}}
body.t-xmas{{background:#fff4f5}}
body.t-xmas .hero{{background:{SNOW},linear-gradient(140deg,#d8475f,#ef8aa1 60%,#7fbf9c);{SNOW_SZ}}}
body.t-xmas{{--acc:#d8475f}}
body.t-ny{{background:#fffaf2}}
body.t-ny .hero{{background:{WAVE('rgba(255,255,255,.35)')},linear-gradient(140deg,#e9798f,#f4b6a6 55%,#e8c27a);background-size:32px 16px,auto}}
body.t-ny{{--acc:#c9506a}}
""",
"b": AV + f"""
.grid{{grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:10px}}
.tk .l{{width:34px;font-size:13px}}
.tk .r{{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;min-width:0;padding:10px 12px}}
.tk .hd{{display:flex;align-items:center;min-width:0;flex:1}}
.tk .hd>div{{min-width:0}}
.tk .n{{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.tk .avimg{{width:40px;height:40px;border:2px solid #f3d3da;margin-right:10px}}
.tk .c{{margin:0;flex:none;flex-direction:column;align-items:flex-end;gap:2px}}
.tk .c b{{font-size:30px}}
.tk .br{{display:block;font-size:10px;white-space:nowrap}}.tk .raw{{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.tk .br br{{display:none}}
body.t-xmas{{--paper:#fff5f3;--beni:#c73a4f;--plum:#7fb89a;--gold:#3f8a68;background-color:var(--paper);background-image:radial-gradient(#e9c9c9 1.4px,transparent 2px),radial-gradient(#cfe3d6 1px,transparent 1.6px);background-size:46px 46px,27px 27px;background-position:0 0,13px 19px}}
body.t-xmas .ume::before{{content:"❄ ✦ ❄"}}
body.t-ny .ume::before{{content:"✿ ❀ ✿"}}
.ume{{font-size:0}}.ume::before{{font-size:26px}}
body.t-ny{{background-color:#fbf4ec;background-image:{WAVE('#f1dcc6')};background-size:32px 16px}}
""",
"c": AV + f"""
.card .avimg{{width:44px;height:44px;border:3px solid #fff;box-shadow:0 0 0 2px var(--pink)}}
.top{{gap:8px}}
.nm{{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}}
.cnt{{flex:none}}
body.t-xmas{{background:{SNOW},linear-gradient(180deg,#ffd9e3,#ffeef2 35%,#e4f5ec);{SNOW_SZ},auto;background-attachment:fixed}}
body.t-xmas{{--pink:#f0607f;--lav:#5fc39a}}
body.t-xmas .logo::after{{content:"  🎄❄"}}
body.t-ny{{background:{WAVE('rgba(232,170,120,.18)')},linear-gradient(180deg,#ffe3ea,#fff3e3 45%,#fff8ef);background-size:32px 16px,auto;background-attachment:fixed}}
body.t-ny{{--pink:#ec6a8c;--lav:#e3ad4f}}
body.t-ny .logo::after{{content:"  🎍🌸"}}
""",
}

BG = D / "_src" / "bg"
def bgsvg(n):
    t = (BG / f"{n}.dc.html").read_text()
    t = t[t.index("<svg"):]
    return t[:t.rindex("</svg>") + 6].split('<div style="position:relative')[0]
import base64
def uri(n):
    v = re.sub(r'<svg[^>]*>', '<svg xmlns="http://www.w3.org/2000/svg" width="390" height="844" viewBox="0 0 390 844">', bgsvg(n), count=1)
    return "data:image/svg+xml;base64," + base64.b64encode(v.encode()).decode()
BGL = '<div id="bgx" class="bgl" aria-hidden="true"></div><div id="bgn" class="bgl" aria-hidden="true"></div>'
import sys; sys.path.insert(0, str(D)); import bgparts
BGIMG = bgparts.css()
BGCSS = """.ume{letter-spacing:0!important;text-indent:0}.ume::before{letter-spacing:10px;padding-left:10px}
body .hero{background:none!important;color:#4a2a33!important;padding-top:14px!important}body .hero h1{color:#c23b55}body.t-ny .hero h1{color:#b8324e}
.bgl{position:fixed;inset:0;z-index:0;pointer-events:none;overflow:hidden;display:none}
body.t-xmas #bgx,body.t-ny #bgn{display:block}
body.t-xmas{background:#fbf1ee!important}body.t-ny{background:#fffaf2!important}
body>*:not(.bgl){position:relative;z-index:1}
.brand{text-align:center;font-weight:800;letter-spacing:.18em;font-size:11px;color:#8b6b72;padding:46px 0 0}
.brand .logo-img{display:block;height:34px;width:auto;margin:0 auto 6px}
.brand b{display:inline-block;letter-spacing:.1em;font-size:21px;color:#fff;background:linear-gradient(90deg,#c23b55,#e0627a);padding:6px 20px;border-radius:999px;box-shadow:0 3px 10px rgba(194,59,85,.28);margin-top:2px}
"""
LOGO = 'data:image/png;base64,' + base64.b64encode((D / '_src' / 'bg' / 'dcl_logo.png').read_bytes()).decode()
BRAND = '<div class="brand"><img src="' + LOGO + '" alt="DeNA Creator Links" class="logo-img"><b>ゆく年くる年キャンペーン</b></div>'
PRIZE = """<section class="prize"><h3>景品一覧</h3><p class="pz-sub">当選20名さま・1人1賞まで</p>
<div class="pgp lv"><p class="pg"><span>ライバー限定</span></p>
<div class="pz"><b>選べる豪華景品</b><small>3万円相当</small><p>激盛れライト／マイク／ギフトカード<br>上記からいずれかひとつ</p><i>1名</i></div>
<div class="pz"><b>機材景品</b><small>5,000円相当</small><p>リングライト</p><i>3名</i></div>
<div class="pz"><b>TikTok公式グッズ</b><p>ハートミークッション×2・ブランケット・ネックピロー・foldable bag・キーホルダー・うさぎクッション<br>上記からランダムでいずれかひとつ</p><i>7名</i></div>
</div><div class="pgp"><p class="pg"><span>ライバー・リスナー</span></p>
<div class="pz"><b>Apple / Google Play ギフトカード</b><small>2,000円分</small><i>5名</i></div>
<div class="pz" style="min-height:54px;box-sizing:border-box"><b>DCLオリジナルクッション</b><i>その他当選者様</i></div></div>
</section>"""
HOWTO = """<details class="rule" id="howto"><summary>キャンペーン参加方法</summary>
<div class="ri"><b>1</b><div><strong>エントリー（12/26（土）23:59まで）</strong>　公式LINEのキャンペーン参加ボタンを押し、DCL公式TikTokをメンションしたキャンペーンのストーリーを1回投稿して、そのスクショを公式LINEで送る（3つすべて）</div></div>
<div class="ri"><b>2</b><div><strong>配信する（12/27〜1/6）</strong>　抽選券が1枚以上たまると、このページに名前がのります</div></div>
<div class="ri"><b>3</b><div><strong>申告する（1/9〜1/11・任意）</strong>　メンバーレベルが上がったリスナーの人数を公式LINEのアンケートで申告。1/8（金）に確定した自分の券から、「どのリスナーに何枚」回すかも申告できます</div></div>
<p class="rn">抽選・発表 1/12（火）　公式TikTokのストーリーにて発表します</p></details>"""
RULE = """<details class="rule" id="rule"><summary>抽選券のもらい方</summary>
<div class="ri"><b>①</b><div><strong>配信日</strong>　1時間以上配信した日ごとに <em>1枚</em></div></div>
<div class="ri"><b>②</b><div><strong>新規ハートミー</strong>　新規ファンからの新規ハートミー <em>10個ごとに1枚</em>（上限なし）</div></div>
<div class="ri"><b>③</b><div><strong>メンバーレベル</strong>　期間中にリスナーが到達したレベルごとに加算（1人あたり）
<table><tr><th>Lv20</th><th>Lv25</th><th>Lv30</th><th>Lv35</th><th>Lv40</th><th>Lv45</th><th>Lv50</th></tr><tr><td>5枚</td><td>8枚</td><td>10枚</td><td>13枚</td><td>15枚</td><td>30枚</td><td>50枚</td></tr></table>
<small style="display:block">続けて上がった場合は、到達したレベルごとの枚数をすべて足します（例：Lv18→20→25で5枚＋8枚＝13枚）。開始時点ですでにLv50の人は50枚×人数</small><small style="display:block;margin-top:4px">③は1/9〜1/11の申告後に加算します（このページの枚数には未反映）</small></div></div>
<p class="rn">期間 12/27〜1/6　／　データは2日遅れで毎日更新されます</p></details>"""
TERMS = """<details class="rule" id="terms"><summary>キャンペーン参加規約</summary>
<p class="tm-lead">キャンペーンへの参加にあたっては、必ず参加規約をご確認ください。</p>
<div class="tm-box">""" + open(__import__("os").path.join(__import__("os").path.dirname(__file__),"terms.html"),encoding="utf-8").read() + """</div></details>"""
RCSS = """#terms{margin-top:12px}.tm-lead{font-size:12px;color:#4a2a33;margin:4px 0 8px}
.tm-box h4{margin:0 0 8px;font-size:13px;text-align:center}.tm-box h5{margin:12px 0 4px;font-size:12px;color:#b8324e}.tm-box ul,.tm-box ol{margin:0;padding-left:1.4em}.tm-box p{margin:4px 0}.tm-box a{color:#b8324e;word-break:break-all}
.tm-box{max-height:240px;overflow-y:auto;-webkit-overflow-scrolling:touch;padding:12px 14px;background:#fff;border:1px solid #ecd3c0;border-radius:12px;font-size:12px;line-height:1.8;color:#4a2a33;text-align:left}
.terms{margin:30px 0 0;padding:16px 14px;background:#fff;border:2px solid #c23b55;border-radius:16px;text-align:center;box-shadow:0 4px 16px rgba(194,59,85,.15)}
.terms p{font-size:12px;color:#4a2a33;line-height:1.7;margin:0 0 10px}
.terms a{display:inline-block;background:#c23b55;color:#fff;font-weight:800;font-size:15px;letter-spacing:.06em;text-decoration:none;padding:11px 26px;border-radius:999px;box-shadow:0 3px 10px rgba(194,59,85,.3)}
#howto{margin-top:12px}
.prize{margin:18px 0 10px;padding:16px 14px 12px;background:linear-gradient(160deg,#fff,#fff6ea);border:2px solid #e3c27e;border-radius:20px;box-shadow:0 6px 22px rgba(184,140,60,.18);text-align:center}
.prize h3{font-family:"Shippori Mincho B1",serif;font-size:22px;letter-spacing:.2em;color:#b8324e;margin:0}.prize h3::before,.prize h3::after{content:"✦";color:#d4a64a;margin:0 8px;font-size:14px}
.pgp{margin:12px 0 0;padding:4px 4px 2px;border-radius:14px;background:rgba(255,255,255,.7);border:1px solid #f0dfcf}.pgp.lv{background:linear-gradient(160deg,#fff8ea,#fff);border-color:#e3c27e}
.pg{display:flex;align-items:center;gap:10px;margin:6px 10px 2px;font-family:"Shippori Mincho B1",serif;font-size:13px;font-weight:800;letter-spacing:.18em;color:#b8324e}.pg::before,.pg::after{content:"";flex:1;height:1px;background:linear-gradient(90deg,transparent,#d4a64a,transparent)}.pgp.lv .pg{color:#a37a2c}
.pg+.pz{border-top:0}
.pz-sub{font-size:11px;color:#8b6b72;margin:2px 0 10px}
.pz{position:relative;display:grid;grid-template-columns:1fr auto;align-items:center;gap:0 10px;text-align:left;padding:9px 12px;border-top:1px dashed #ecd3c0}
.pz b{font-size:14px;color:#4a2a33}.pz small{font-size:11px;color:#a37a2c;font-weight:700;margin-left:6px}.pz p{grid-column:1;font-size:11px;color:#8b6b72;margin:2px 0 0}
.pz i{grid-column:2;grid-row:1/span 3;font-style:normal;font-weight:800;color:#b8324e;font-size:14px;white-space:nowrap}
.pz .pt{grid-column:1;justify-self:start;display:inline-block;font-size:10px;color:#fff;background:#c23b55;border-radius:999px;padding:1px 8px;margin-right:6px;vertical-align:2px}
.pz.top{background:linear-gradient(90deg,#fff3d6,#fffaf0);border:1px solid #e3c27e;border-radius:14px;margin-bottom:4px}.pz.top b{font-size:17px}.pz.top i{font-size:18px}
.rule{box-sizing:border-box;max-width:none;width:auto;margin:12px 0 4px;padding:10px 16px;background:rgba(255,255,255,.94);border-radius:18px;box-shadow:0 4px 18px rgba(120,60,70,.1);font-size:13px;color:#4a2a33;line-height:1.6}
.rlk{display:inline-block;margin-top:8px;font-size:12px;letter-spacing:.04em;color:#fff;background:#c23b55;border-radius:999px;padding:4px 14px;text-decoration:none}html{scroll-behavior:smooth}
.rule summary{cursor:pointer;list-style:none;text-align:center;font-weight:800;font-size:14px;color:#c23b55}.rule summary::-webkit-details-marker{display:none}.rule summary::after{content:" ▼";font-size:10px}.rule[open] summary::after{content:" ▲"}.rule[open] summary{margin-bottom:8px}
.ri{display:flex;gap:10px;padding:8px 0;border-top:1px dashed #ecd3d6}.ri>b{color:#c23b55;font-size:16px}
.ri em{font-style:normal;font-weight:800;color:#c23b55}
.rule table{width:100%;border-collapse:collapse;margin:6px 0 2px;font-size:11px;text-align:center}
.rule th{background:#fbe6ea;font-weight:700;padding:3px 0}.rule td{padding:3px 0;border-bottom:1px solid #f3dfe2}
.rule small{color:#8b6b72;font-size:11px}.rn{margin:8px 0 0;font-size:11px;color:#8b6b72;text-align:center}
"""
for k in "abc":
    s = (D / "_src" / f"{k}.html").read_text()
    s = s.replace("</style>", CSS[k] + "</style>")
    # 季節テーマ：描画のたびに body のクラスを回に合わせる
    s = s.replace("function render(){", "function render(){document.body.className='t-'+R.key;")
    if k == "a":
        s = s.replace('<div class="nm">${x.name}<small>', '${AV(x)}<div class="nm">${esc(x.name)}<small>')
        s = s.replace('<small>DCL 抽選会 2026→2027</small>', '<div class="deco" id="deco"></div><small>DCL 抽選会 2026→2027</small>')
        s = s.replace("document.body.className='t-'+R.key;", "document.body.className='t-'+R.key;document.getElementById('deco').textContent=R.key==='xmas'?'❄ 🎄 ❄':'🎍 🌸 🎍';")
    if k == "b":
        s = s.replace('<div class="r"><div class="n">${x.name}</div><div class="h">${x.handle}</div>',
                      '<div class="r"><div class="hd">${AV(x)}<div><div class="n">${esc(x.name)}</div><div class="h">${x.handle}</div></div></div>')
    if k == "c":
        s = s.replace('<div class="av" style="background:${cols[i%5]}">${x.name[0]}</div>', '${AV(x)}')
        s = s.replace('<div class="nm">${x.name}</div>', '<div class="nm">${esc(x.name)}</div>')
    s = s.replace("</style>", BGCSS + RCSS + BGIMG + "</style>", 1)
    s = re.sub(r"<body([^>]*)>", lambda m: m.group(0) + BGL + BRAND, s, count=1)
    s = re.sub(r'(<p class="foot">[^<]*</p>)', lambda m: m.group(1) + '<p class="copy" style="text-align:center;font-size:11px;color:#8a6a72;margin:4px 0 0;padding:0">&copy; DeNA Co., Ltd. All Rights Reserved.</p>', s, count=1)
    s = s.replace("DCL 抽選会 2026→2027", "2026→2027 抽選会")
    if k == "a": s = s.replace("</style>", ".rule{margin-left:14px!important;margin-right:14px!important}</style>", 1)
    if '<!--RULE-->' in s:
        s = s.replace('<!--PRIZE-->', PRIZE).replace('<!--HOWTO-->', TERMS + HOWTO).replace('<!--RULE-->', RULE)
    elif '<div class="legend">' in s:
        s = s.replace('<div class="legend">', RULE + '<div class="legend">', 1)
    else:
        i = s.index('placeholder="お名前で探す"'); i = s.rindex("<", 0, i)
        s = s[:i] + RULE + s[i:]
    s = s.replace("<!--DATA-->", "<script>\n" + data + "</script>")
    (D / f"{k}.html").write_text(s)
    print(k, s.count("AV(x)"), len(s) // 1024, "KB")

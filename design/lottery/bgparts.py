"""季節背景を「横幅に依存しない部品」で組む。
並べたときに継ぎ目が出ないよう、各部品は自分の繰り返し周期で閉じている。"""
import base64, math, random

def U(w, h, inner):
    v = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{inner}</svg>'
    return "url(data:image/svg+xml;base64," + base64.b64encode(v.encode()).decode() + ")"

def spark(x, y, r, c, o=1):
    return (f'<path d="M{x:.0f} {y-r:.0f} Q{x:.0f} {y:.0f} {x+r:.0f} {y:.0f} Q{x:.0f} {y:.0f} {x:.0f} {y+r:.0f} '
            f'Q{x:.0f} {y:.0f} {x-r:.0f} {y:.0f} Q{x:.0f} {y:.0f} {x:.0f} {y-r:.0f}Z" fill="{c}" opacity="{o:.2f}"/>')
def star5(x, y, r, c, o=1):
    p = [f"{x+(r if i%2==0 else r*.45)*math.sin(i*math.pi/5):.1f},{y-(r if i%2==0 else r*.45)*math.cos(i*math.pi/5):.1f}" for i in range(10)]
    return f'<polygon points="{" ".join(p)}" fill="{c}" opacity="{o:.2f}"/>'
def flake(x, y, r, c, o=1):
    g = ''.join(f'<line x1="{x:.0f}" y1="{y:.0f}" x2="{x+r*math.cos(a):.1f}" y2="{y+r*math.sin(a):.1f}"/>' for a in [i*math.pi/3 for i in range(6)])
    return f'<g stroke="{c}" stroke-width="1.6" stroke-linecap="round" opacity="{o}">{g}</g>'
def tree(x, y, s, c, top='#e8c25a'):
    return (f'<polygon points="{x},{y-s} {x-s*.45},{y-s*.35} {x+s*.45},{y-s*.35}" fill="{c}"/>'
            f'<polygon points="{x},{y-s*.7} {x-s*.6},{y} {x+s*.6},{y}" fill="{c}"/>' + star5(x, y-s-4, s*.14, top))
def ume(x, y, r, c='#e06b84', core='#d4a63f'):
    return ''.join(f'<circle cx="{x+r*.62*math.sin(a):.1f}" cy="{y-r*.62*math.cos(a):.1f}" r="{r*.48:.1f}" fill="{c}"/>' for a in [i*2*math.pi/5 for i in range(5)]) + f'<circle cx="{x}" cy="{y}" r="{r*.28:.1f}" fill="{core}"/>'
def fan(x, y, r, rot, c1, c2):
    return (f'<g transform="rotate({rot} {x} {y})"><path d="M{x} {y} L{x-r*.87:.1f} {y-r*.5:.1f} A{r} {r} 0 0 1 {x+r*.87:.1f} {y-r*.5:.1f} Z" fill="{c1}"/>'
            f'<path d="M{x} {y} L{x-r*.5:.1f} {y-r*.29:.1f} A{r*.58:.1f} {r*.58:.1f} 0 0 1 {x+r*.5:.1f} {y-r*.29:.1f} Z" fill="{c2}"/>'
            f'<circle cx="{x}" cy="{y-r*.7:.1f}" r="{r*.12:.1f}" fill="#d8455a"/></g>')

def scatter(w, h, items, seed):
    """周期 w×h のタイルに散らす。端にかかるものは反対側にも描いて継ぎ目を消す。"""
    random.seed(seed); out = ''
    for fn, n in items:
        for _ in range(n):
            x, y = random.uniform(0, w), random.uniform(0, h)
            for dx in (-w, 0, w):
                for dy in (-h, 0, h):
                    out += fn(x+dx, y+dy)
    return out

# ---------- クリスマス ----------
def xmas():
    P = 340  # ガーランド1周期
    f = lambda x: 6 + 22*math.sin(x/P*math.pi)**2
    wire = 'M' + ' L'.join(f'{x},{f(x):.1f}' for x in range(0, P+1, 5))
    cols = ['#d6455f', '#e8b84a', '#5f9a76', '#f3a2b4']
    bulbs = ''.join(f'<circle cx="{x}" cy="{f(x)+8:.1f}" r="13" fill="{cols[i%4]}" opacity=".18"/><ellipse cx="{x}" cy="{f(x)+8:.1f}" rx="5" ry="7" fill="{cols[i%4]}"/>'
                    for i, x in enumerate(range(17, P, 34)))
    garland = U(P, 48, f'<path d="{wire}" stroke="#7a5a3a" stroke-width="1.4" fill="none"/>{bulbs}')
    # 同じ乱数で9回描くと形がずれるので、タイルは「位置だけ乱数・形は固定」にし直す
    random.seed(3); sc = ''
    for kind, n in (('f', 4), ('s', 6), ('g', 22)):
        for _ in range(n):
            x, y = random.uniform(0, 320), random.uniform(0, 320)
            r = random.uniform(6, 11) if kind == 'f' else random.uniform(4, 10) if kind == 's' else random.uniform(.9, 2.2)
            c = random.choice(['#e0b545', '#f0cf6a', '#ffffff'] if kind == 's' else ['#e0b545', '#ffffff', '#f2a7b6'])
            o = random.uniform(.7, 1)
            for dx in (-320, 0, 320):
                for dy in (-320, 0, 320):
                    X, Y = x+dx, y+dy
                    sc += flake(X, Y, r, '#ffffff', .95) if kind == 'f' else spark(X, Y, r, c, o) if kind == 's' else f'<circle cx="{X:.0f}" cy="{Y:.0f}" r="{r:.1f}" fill="{c}"/>'
    scat = U(320, 320, sc)
    trees = U(420, 200, tree(50, 200, 150, '#9cbc9f') + tree(130, 200, 105, '#7fa783') + tree(220, 200, 80, '#b6ceb6')
              + tree(300, 200, 135, '#9cbc9f') + tree(380, 200, 95, '#7fa783'))
    blobL = U(500, 500, '<circle cx="250" cy="250" r="250" fill="#f6d3d8"/>')
    blobR = U(440, 440, '<circle cx="220" cy="220" r="220" fill="#e3ecdf"/>')
    return {
        'ground': '#fbf1ee',
        'layers': [
            (garland, 'left top', f'{P}px 48px', 'repeat-x'),
            (scat, '0 60px', '320px 320px', 'repeat'),
            (trees, 'center bottom', '420px 200px', 'repeat-x'),
            (blobL, '-180px -160px', '500px 500px', 'no-repeat'),
            (blobR, 'right -160px top 38%', '440px 440px', 'no-repeat'),
        ],
    }

# ---------- 年末年始 ----------
def ny():
    band = U(10, 30, '<rect width="10" height="18" fill="#c8324e"/><rect y="18" width="10" height="6" fill="#ffffff"/><rect y="24" width="10" height="3" fill="#d4a63f"/>')
    sei = U(48, 24, '<g fill="none" stroke="#e7c7a3" stroke-width="1.2"><circle cx="24" cy="24" r="22"/><circle cx="24" cy="24" r="15"/><circle cx="24" cy="24" r="8"/>'
               '<circle cx="0" cy="12" r="22"/><circle cx="48" cy="12" r="22"/><circle cx="0" cy="12" r="15"/><circle cx="48" cy="12" r="15"/><circle cx="0" cy="12" r="8"/><circle cx="48" cy="12" r="8"/></g>')
    GOLD = ['#d4a63f', '#e9c46a', '#f3dc9a']
    random.seed(11); sc = ''
    for kind, n in (('l', 16), ('u', 3), ('p', 2)):
        for _ in range(n):
            x, y = random.uniform(0, 340), random.uniform(0, 340)
            a, b, c2, d = random.uniform(4, 12), random.uniform(-3, 5), random.uniform(2, 9), random.uniform(5, 12)
            col = random.choice(GOLD); o = random.uniform(.6, 1); r = random.uniform(9, 15)
            for dx in (-340, 0, 340):
                for dy in (-340, 0, 340):
                    X, Y = x+dx, y+dy
                    if kind == 'l':
                        sc += f'<polygon points="{X:.0f},{Y:.0f} {X+a:.0f},{Y+b:.0f} {X+c2:.0f},{Y+d:.0f}" fill="{col}" opacity="{o:.2f}"/>'
                    else:
                        sc += ume(X, Y, r, '#e06b84' if kind == 'u' else '#f2a7b6')
    scat = U(340, 340, sc)
    fanR = U(220, 160, fan(120, 150, 100, -15, '#e9c46a', '#f6e2b0'))
    fanL = U(260, 170, fan(130, 165, 120, 10, '#d8455a', '#f2b9b4') )
    return {
        'ground': '#fffaf2',
        'layers': [
            (band, 'left top', '10px 30px', 'repeat-x'),
            (fanR, 'right -70px top 40px', '220px 160px', 'no-repeat'),
            (scat, '0 40px', '340px 340px', 'repeat'),
        ],
        'bottom': sei, 'fanL': fanL,
    }

def css():
    out = []
    for key, t in (('xmas', xmas()), ('ny', ny())):
        L = t['layers']
        out.append(f"#bg{'x' if key=='xmas' else 'n'}{{background-color:{t['ground']};"
                   f"background-image:{','.join(l[0] for l in L)};"
                   f"background-position:{','.join(l[1] for l in L)};"
                   f"background-size:{','.join(l[2] for l in L)};"
                   f"background-repeat:{','.join(l[3] for l in L)}}}")
        if 'bottom' in t:
            out.append(f"#bgn::after{{content:'';position:absolute;left:0;right:0;bottom:0;height:8vh;max-height:70px;background:{t['bottom']} center bottom/48px 24px repeat;z-index:-1}}")
            out.append(f"#bgn::before{{content:'';position:absolute;left:-20px;bottom:0;width:260px;height:170px;background:{t['fanL']} 0 0/260px 170px no-repeat}}")
    return ''.join(out)

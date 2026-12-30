"""Backstage の毎朝スナップショット（月累計）から、ライバー別・日別の配信分数と新規ファン数を出す。
DL日のファイルは「DL日−2日」までの月累計。日Xの値 = snap(X+2) − snap(X+1)（同じ月の期間のときだけ引く）。"""
import csv, glob, os, re, datetime as dt
OUT = os.path.expanduser("~/Claude/tiktok-automation/out")

def _min(s):
    m = re.match(r"(?:(\d+)時間)?\s*(?:(\d+)分)?\s*(?:(\d+)秒)?", str(s).strip()); h, mi, se = (int(x or 0) for x in m.groups())
    return h * 60 + mi + se / 60

def _snap(day):
    fs = sorted(glob.glob(os.path.join(OUT, f"creator_data_{day:%Y-%m-%d}_*.tsv")))
    if not fs: return None
    res = {}
    for r in csv.DictReader(open(fs[-1], encoding="utf-8"), delimiter="\t"):
        u = r["クリエイターのユーザー名"].strip().lower(); per = r["データ期間"][:7]
        o = res.get(u, (per, 0, 0)); res[u] = (per, max(o[1], _min(r["LIVE時間"])), max(o[2], int(float(r["新規ファン"] or 0))))
    return res

def build(dates):
    """dates: datetime.date のリスト。戻り値 (daily{user:[(min,hm)...]}, filled)"""
    out, filled = {}, 0
    for i, d in enumerate(dates):
        a, b = _snap(d + dt.timedelta(2)), _snap(d + dt.timedelta(1))
        if a is None: break
        mon = f"{d:%Y-%m}"
        for u, (per, m, f) in a.items():
            if per != mon: continue
            pm, pf = (b[u][1], b[u][2]) if b and u in b and b[u][0] == mon and d.day > 1 else (0, 0)
            out.setdefault(u, [(0, 0)] * len(dates))[i] = (round(max(m - pm, 0)), max(f - pf, 0))
        filled = i + 1
    return out, filled

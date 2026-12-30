"""本番データ：シート(ハイタッチ確認 gid=679627492)のエントリー=参加 のライバーだけを対象に data_embed.js を作る。
  ~/Claude/pococha/.venv/bin/python make_data.py [--filled N --asof 12/29]
日別データ(daily)は今は空＝リセット状態。期間開始後に日次で埋める。"""
import json, os, sys, gspread, datetime as dt
import daily as DLY
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../tools")); from avatars import av_filename
D = os.path.dirname(os.path.abspath(__file__))
args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
gc = gspread.service_account(os.path.expanduser("~/Claude/pococha/service_account.json"))
v = gc.open_by_key("1A-WSX4mteR-E5kY8V82dTUqoTcD0GDLA0Uq0qiDTzh4").get_worksheet_by_id(679627492).get_all_values()
h = v[0]; ix = {k: h.index(k) for k in ("エントリー", "ストーリー", "ライバー名", "クリエイターのユーザー名")}
AVD = os.path.join(D, "../../docs/assets/avatars")
def AVP(u):
    f = av_filename(u); return "../assets/avatars/" + f if f and os.path.exists(os.path.join(AVD, f)) else ""
ds = ["12/27", "12/28", "12/29", "12/30", "12/31", "1/1", "1/2", "1/3", "1/4", "1/5", "1/6"]
DATES = [dt.date(2026, 12, 27) + dt.timedelta(i) for i in range(len(ds))]
DD, AUTO_F = DLY.build(DATES)
def dly(u):
    x = DD.get(u.strip().lower(), [(0, 0)] * len(ds)); return [{"min": m, "hm": f, "d": d} for (m, f), d in zip(x, ds)]
liv = [{"id": r[ix["クリエイターのユーザー名"]], "name": r[ix["ライバー名"]], "handle": "@" + r[ix["クリエイターのユーザー名"]],
        "av": AVP(r[ix["クリエイターのユーザー名"]]), "e": r[ix["エントリー"]] == "参加", "s": r[ix["ストーリー"]] == "TRUE",
        "daily": dly(r[ix["クリエイターのユーザー名"]])}
       for r in v[1:] if r[ix["エントリー"]] != "不参加" and r[ix["ライバー名"]]]
SP = os.path.join(D, "state.json"); st = json.load(open(SP)) if os.path.exists(SP) else {}
st["filled"] = int(args.get("--filled", AUTO_F)); st["asof"] = args.get("--asof", ds[st["filled"] - 1] if st["filled"] else "")
json.dump(st, open(SP, "w"))
R = {"key": "ny", "label": "DCL抽選会", "period": "12/27〜1/6", "announce": "1/12",
     "asof": st["asof"], "dates": ds, "filled": st["filled"], "livers": liv}
CALC = """calc(l,filled){const ds=l.daily.slice(0,filled);const dayT=ds.filter(x=>x.min>=60).length;const hm=ds.reduce((a,x)=>a+x.hm,0);const hmT=Math.floor(hm/10);
return{dayT,hm,hmT,total:dayT+hmT,nextHm:10-(hm%10),perDay:ds.map(x=>({d:x.d,t:x.min>=60?1:0,min:x.min,hm:x.hm}))}}"""
HELP = open(os.path.join(D, "_src", "helpers.js"), encoding="utf-8").read()
open(os.path.join(D, "data_embed.js"), "w", encoding="utf-8").write("// 本番：エントリー=参加のライバーのみ\nwindow.LOTTERY={rounds:[" + json.dumps(R, ensure_ascii=False) + "],\n" + CALC + "};\n" + HELP)
print("filled", st["filled"], st["asof"], "livers", len(liv), "entry", sum(x["e"] for x in liv), "story", sum(x["e"] and x["s"] for x in liv))

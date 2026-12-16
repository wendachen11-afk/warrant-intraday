# 把「報價異常」拆開：沒賣單(買不到) / 沒買單(賣不掉) / 價差>10%；09:10~13:25，分全部標的與 0050
# 另看標的當下較昨收漲跌超過 3% 時的情況（大漲大跌）
import os, gzip, csv, json, collections, sys
import numpy as np
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
HALF = {"2026-10-12", "2026-10-28", "2026-10-29", "2026-10-30"}
f = lambda s: [float(v) for v in s.split("_") if v not in ("", "-")]
T = {k: collections.defaultdict(collections.Counter) for k in ("全部", "0050", "大跌>3%(認購)", "大漲>3%(認購)")}
evd = collections.defaultdict(set)
for d in sorted(os.listdir(os.path.join(ROOT, "data"))):
    p = os.path.join(ROOT, "data", d)
    if d in HALF or not os.path.exists(os.path.join(p, "done.txt")):
        continue
    W = {w["code"]: w for w in json.load(open(os.path.join(p, "selection.json"), encoding="utf-8"))["main"]}
    und = {w["und"] for w in W.values()}; q = list(csv.reader(gzip.open(os.path.join(p, "quotes.csv.gz"), "rt", encoding="utf-8")))[1:]
    mv = {}
    for r in q:
        if r[1] in und:
            b, a = f(r[5]), f(r[7])
            if b and a and b[0] and a[0] and r[4] not in ("", "-"):
                mv[r[0], r[1]] = ((b[0] + a[0]) / 2 / float(r[4]) - 1) * 100
    for r in q:
        w = W.get(r[1])
        if not w or not "09:10" <= r[0] <= "13:25":
            continue
        b, a, g = f(r[5]), f(r[7]), f(r[6])
        b0, a0 = b[0] if b else 0, a[0] if a else 0
        ks = ["全部"] + (["0050"] if w["und"] == "0050" else [])
        m = mv.get((r[0], w["und"]))
        if m is not None and not w["put"]:
            if m < -3: ks.append("大跌>3%(認購)"); evd["跌"].add((d, w["und"]))
            if m > 3: ks.append("大漲>3%(認購)"); evd["漲"].add((d, w["und"]))
        for k in ks:
            c = T[k][w["issuer"]]; c["n"] += 1
            if not b0: c["nobid"] += 1
            elif g and g[0] < 100: c["thin"] += 1
            if not a0: c["noask"] += 1
            if b0 and a0 and (a0 - b0) / a0 > .1: c["wide"] += 1
print("標的日:", {k: len(v) for k, v in evd.items()}, "日數", {k: len({x[0] for x in v}) for k, v in evd.items()})
for k, t in T.items():
    print(f"\n{k}  發行商 樣本 沒買單(賣不掉)% 沒賣單(買不到)% 價差>10%% 最佳買單<100張%")
    for i in sorted(t, key=lambda i: t[i]["nobid"] / t[i]["n"]):
        c = t[i]; n = c["n"]; print(i, n, *(round(c[x] / n * 100, 1) for x in ("nobid", "noask", "wide", "thin")))

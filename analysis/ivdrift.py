# 偷偷降波：同一檔權證每天 13:05 的委買 IV，跟同標的、同認購/認售的「其他發行商」權證比，
# 相對變動多少。相對下降 ≥2pt = 一次降波事件；再看事件發生時有沒有人持有（流通在外 > 0）
import csv, gzip, json, os, sys, collections, math
from datetime import date
import numpy as np

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
DATA = os.path.join(ROOT, "data")
DAYS = sorted(d for d in os.listdir(DATA) if os.path.exists(os.path.join(DATA, d, "done.txt")))
SNAP = "13:05"


def lv(s):
    x = [v for v in s.split("_") if v not in ("", "-")]
    return float(x[0]) if x else None


def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, v, t, put):
    d1 = (math.log(S / K) + 0.5 * v * v * t) / (v * math.sqrt(t)); d2 = d1 - v * math.sqrt(t)
    c = S * ncdf(d1) - K * ncdf(d2)
    return c - S + K if put else c


def iv(p, S, K, t, put):
    if p <= max((K - S) if put else (S - K), 0) + 1e-9:
        return None
    lo, hi = 0.01, 3.0
    for _ in range(50):
        mid = (lo + hi) / 2
        if bs(S, K, mid, t, put) > p:
            hi = mid
        else:
            lo = mid
    v = (lo + hi) / 2
    return v if 0.03 < v < 2.9 else None


IV = collections.defaultdict(dict)      # code -> {day: iv}
META, OUTS = {}, collections.defaultdict(dict)
for d in DAYS:
    p = os.path.join(DATA, d)
    sel = json.load(open(os.path.join(p, "selection.json"), encoding="utf-8"))
    W = {w["code"]: w for w in sel["main"]}
    q = {}
    for r in list(csv.reader(gzip.open(os.path.join(p, "quotes.csv.gz"), "rt", encoding="utf-8")))[1:]:
        if r[0] == SNAP:
            q[r[1]] = (lv(r[5]), lv(r[7]))
    if not q:
        continue
    ov = json.load(open(os.path.join(p, "outstanding.json"), encoding="utf-8")) if os.path.exists(os.path.join(p, "outstanding.json")) else {}
    today = date.fromisoformat(d)
    for c, w in W.items():
        META[c] = w
        u, x = q.get(w["und"]), q.get(c)
        if not (u and x and u[0] and u[1] and x[0]):
            continue
        days = (date.fromisoformat(w["exp"]) - today).days
        if days < 20:
            continue
        S = (u[0] + u[1]) / 2
        v = iv(x[0] / w["ratio"], S, w["K"], days / 365, w["put"])
        if v:
            IV[c][d] = v * 100
        o = ov.get(c)
        if o and o[1] not in (None, ""):
            OUTS[c][d] = float(str(o[1]).replace(",", ""))   # 統計到前一交易日

# 每天、每檔的 IV 變化
chg = collections.defaultdict(list)     # (day, und, put) -> [(code, issuer, dIV)]
for c, ser in IV.items():
    ds = sorted(ser)
    for d0, d1 in zip(ds, ds[1:]):
        if DAYS.index(d1) - DAYS.index(d0) != 1:       # 只比連續兩個紀錄日
            continue
        w = META[c]
        chg[(d1, w["und"], w["put"])].append((c, w["issuer"], ser[d1] - ser[d0], d0))

ev = collections.defaultdict(lambda: collections.Counter())
rel_all = collections.defaultdict(list)
cum = collections.defaultdict(lambda: collections.defaultdict(float))
for (d1, und, put), lst in chg.items():
    for c, iss, dv, d0 in lst:
        others = [x for c2, i2, x, _ in lst if i2 != iss]
        if len(others) < 3:
            continue
        rel = dv - float(np.median(others))
        rel_all[iss].append(rel); cum[iss][c] += rel
        held = OUTS[c].get(d1, OUTS[c].get(d0))
        ev[iss]["n"] += 1
        if rel <= -2:
            ev[iss]["drop"] += 1
            if held is not None:
                ev[iss]["drop_known"] += 1
                ev[iss]["drop_held"] += held > 0
        if rel >= 2:
            ev[iss]["rise"] += 1
        if held is not None:
            ev[iss]["held_known"] += 1; ev[iss]["held"] += held > 0

print("天數", len(DAYS), DAYS[0], "~", DAYS[-1])
print(f"{'發行商':<4}{'檔日':>7}{'降波%':>7}{'升波%':>7}{'淨降':>6}{'降波時有人持有%':>12}{'平常有人持有%':>12}{'每檔累積相對IV中位':>14}{'累積降>5pt檔數%':>14}")
for iss in sorted(ev, key=lambda k: -ev[k]["n"]):
    e = ev[iss]; n = e["n"]
    cums = list(cum[iss].values())
    print(f"{iss:<4}{n:>7}{e['drop']/n*100:>7.1f}{e['rise']/n*100:>7.1f}{(e['drop']-e['rise'])/n*100:>6.1f}"
          f"{(e['drop_held']/e['drop_known']*100 if e['drop_known'] else float('nan')):>12.0f}"
          f"{(e['held']/e['held_known']*100 if e['held_known'] else float('nan')):>12.0f}"
          f"{np.median(cums):>14.2f}{np.mean(np.array(cums) < -5)*100:>14.1f}")

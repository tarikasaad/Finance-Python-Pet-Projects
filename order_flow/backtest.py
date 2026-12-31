"""Absorption bot on every SPY day in data/ (S&P points = SPY x 10, aggressor inferred with the tick rule).
Decision on one second, fill at the NEXT traded second. Cost per round trip in MES: --cost dollars (default 2.50, 1 point = $5).
Placebo: same number of trades, same stop/target/time exits, at random times and random side."""
import sys, json, random
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
from flow_core import Absorption, Params
D = Path(__file__).resolve().parent / "data"; NY = ZoneInfo("America/New_York"); COST = 2.5; MES = 5.0; BLOCKS_OUT = "--with-blocks" not in sys.argv   # a single huge print is one negotiated trade, it says nothing about pressure
def load(f):
    r = pd.read_pickle(f); d = datetime.strptime(f.stem[4:], "%Y-%m-%d"); half = r.n[r.index > datetime(d.year, d.month, d.day, 13, 15, tzinfo=NY).timestamp()].sum() < .1 * r.n.sum()
    end = int(datetime(d.year, d.month, d.day, 12 if half else 15, 55, tzinfo=NY).timestamp()); r = r[r.index <= end + 60].copy(); big = (r.buy + r.sell) > 60000; r.loc[big, ["buy", "sell"]] = 0 if BLOCKS_OUT else r.loc[big, ["buy", "sell"]]
    return end, r.index.values.astype(int), r.c.values * 10, r.buy.values, r.sell.values
def run(a):
    f, kw = a; end, T, P, B, S = load(f); s = Absorption(Params(**kw), end); tr = []; setups = 0; n = len(T); pend = None
    for i in range(n):
        if pend:                                                    # fill one traded second after the decision
            kind, e = pend; pend = None
            if kind == "enter" and s.pos: slip = (P[i] - s.pos["entry"]) * s.pos["side"]; s.pos["entry"] = P[i]
            if kind == "exit": e["pts"] = (P[i] - e["entry"]) * e["side"]; e["exit"] = P[i]; tr.append(e)
        for k, e in s.step(int(T[i]), float(P[i]), float(B[i]), float(S[i])):
            setups += k == "setup"
            if k in ("enter", "exit"): pend = (k, e)
    if pend and pend[0] == "exit": tr.append(pend[1])
    rng = random.Random(f.stem); pl = []
    for _ in range(len(tr) * 40):                                   # placebo
        i = rng.randrange(1800, max(1801, n - 1500)); k = rng.choice((-1, 1)); r = rng.choice(tr)["risk"]; e = P[i]
        for j in range(i + 1, n):
            m = (P[j] - e) * k
            if m <= -r or m >= Params().rr * r or T[j] >= T[i] + 1200 or T[j] >= end: pl.append(m); break
    return f.stem[4:], setups, tr, pl
def summary(name, R):
    x = np.array([t["pts"] for _, _, tr, _ in R for t in tr])
    if len(x) < 5: print(name, "only", len(x), "trades"); return {}
    net = x * MES - COST; day = np.array([sum(t["pts"] * MES - COST for t in tr) for _, _, tr, _ in R if tr]); q = np.array([p for *_, pl in R for p in pl])
    why = pd.Series([t["why"] for _, _, tr, _ in R for t in tr]).value_counts().to_dict()
    o = dict(days=len(R), setups=sum(r[1] for r in R), trades=len(x), win=float((x > 0).mean()), avg_pts=float(x.mean()), gross=float(x.sum() * MES), net=float(net.sum()), avg_risk=float(np.mean([t["risk"] for _, _, tr, _ in R for t in tr])),
             t_net_by_day=float(day.mean() / (day.std(ddof=1) / np.sqrt(len(day)))), t_gross=float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))), placebo_pts=float(q.mean()) if len(q) else None, exits=why)
    print(name, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in o.items()}); return o
if __name__ == "__main__":
    F = sorted(D.glob("spy_2026-*.pkl")); out = {}
    with ProcessPoolExecutor(4) as ex:
        base = list(ex.map(run, [(f, {}) for f in F])); out["bot"] = summary("BOT, rules as taught     ", base)
        c = len(base) * 2 // 3; out["older"] = summary("  older two thirds       ", base[:c]); out["recent"] = summary("  recent third           ", base[c:])
        for n, kw in (("no confirmation", dict(confirm=False)), ("wider stop 2.5", dict(buffer=2.5)), ("target 1.5x", dict(rr=1.5)), ("not at the low/high", dict(near_pts=1e9))): out[n] = summary(f"  variant: {n:16s}", list(ex.map(run, [(f, kw) for f in F])))
    (D.parent / "out").mkdir(exist_ok=True); json.dump(dict(out=out, trades=[dict(t, day=d) for d, _, tr, _ in base for t in tr]), open(D.parent / "out" / "bot_backtest.json", "w"), indent=1, default=float)

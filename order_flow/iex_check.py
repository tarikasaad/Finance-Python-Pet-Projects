"""The live bot reads IEX trades (free, real time), the backtest read the whole tape. Do the same rules see the same thing?
Downloads IEX only days next to the SIP days, compares 1 minute delta, and runs the unchanged bot on both. python iex_check.py"""
import sys, json; from pathlib import Path; from datetime import datetime, timedelta; from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd
import spy_trades as st
D = Path(__file__).resolve().parent / "data"
def iex(day):
    f = D / f"iex_{day}.pkl"
    if f.exists(): return pd.read_pickle(f)
    y, m, d = map(int, day.split("-")); a = datetime(y, m, d, 9, 30, tzinfo=st.NY); L, tok = [], None
    while True:
        p = dict(start=a.isoformat(), end=(a + timedelta(hours=6.5)).isoformat(), limit=10000, feed="iex")
        if tok: p["page_token"] = tok
        j = st.get(p); L += [(x["t"], x["p"], x["s"]) for x in j.get("trades") or []]; tok = j.get("next_page_token")
        if not tok: break
    x = pd.DataFrame(L, columns=["t", "p", "q"]); x["t"] = pd.to_datetime(x.t, format="ISO8601", utc=True)
    s = np.sign(x.p.diff()).replace(0, np.nan).ffill().fillna(0); sec = (x.t - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(seconds=1)
    r = x.assign(buy=np.where(s > 0, x.q, 0.0), sell=np.where(s < 0, x.q, 0.0)).groupby(sec.values).agg(o=("p", "first"), c=("p", "last"), buy=("buy", "sum"), sell=("sell", "sum"), n=("q", "size"))
    r.to_pickle(f); return r
if __name__ == "__main__":
    import backtest as bt
    days = sorted(p.stem[4:] for p in D.glob("spy_2026-*.pkl"))
    with ThreadPoolExecutor(8) as ex: X = dict(zip(days, ex.map(iex, days)))
    cc, sh = [], []
    for d in days:
        a, b = X[d], pd.read_pickle(D / f"spy_{d}.pkl"); g = lambda r: (r.buy - r.sell).groupby(r.index // 60).sum()
        cc.append(pd.concat([g(a), g(b)], axis=1).dropna().corr().iloc[0, 1]); sh.append((a.buy + a.sell).sum() / (b.buy + b.sell).sum())
    print(f"IEX share of volume {np.mean(sh):.1%}, 1 min delta correlation with the full tape {np.mean(cc):.2f}")
    R = {k: [bt.run((D / f"{k}_{d}.pkl", {})) for d in days] for k in ("iex", "spy")}
    o = {k: bt.summary(k, v) for k, v in R.items()}
    st_ = {k: {(d, int(t["t"]) // 300, t["side"]) for d, _, tr, _ in v for t in tr} for k, v in R.items()}
    print("same trade within the 5 min block:", len(st_["iex"] & st_["spy"]))
    json.dump(dict(share=float(np.mean(sh)), corr=float(np.mean(cc)), **o), open(D.parent / "out" / "iex_check.json", "w"), indent=1, default=float)

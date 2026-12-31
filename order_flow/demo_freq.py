"""How often do looser settings of the same rule trade on the live (IEX) feed? Picked by FREQUENCY, about 4 to 8 a day; P&L is only reported."""
import backtest as bt, numpy as np, json
from concurrent.futures import ProcessPoolExecutor
F = sorted(bt.D.glob("iex_2026-*.pkl"))
V = {"as tested": {}, "z1.5 near15 still.5": dict(z=1.5, near_min=15, still=.5, near_pts=2.0), "z1 near15 still.5": dict(z=1.0, near_min=15, still=.5, near_pts=2.0), "z1 near10 still1": dict(z=1.0, near_min=10, still=1.0, near_pts=2.0), "z1 near5 still.5": dict(z=1.0, near_min=5, still=.5, near_pts=2.0)}
if __name__ == "__main__":
    out = {}
    with ProcessPoolExecutor(6) as ex:
        J = {n: list(ex.map(bt.run, [(f, kw) for f in F])) for n, kw in V.items()}
    for n, R in J.items():
        out[n] = bt.summary(f"{n:22s}", R); c = [len(tr) for _, _, tr, _ in R]; print("    per day median", np.median(c), "days with none", sum(x == 0 for x in c)); out[n]["params"] = V[n]
    json.dump(out, open(bt.D.parent / "out" / "demo_freq.json", "w"), indent=1, default=float)

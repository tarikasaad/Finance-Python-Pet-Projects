"""SPY consolidated tape (SIP, regular hours) from Alpaca's free historical feed, signed with the tick rule, saved as 1 second bars.
The tape does not say who was the aggressor, so the side is inferred: uptick = buy, downtick = sell, same price = last side.
Read only, market data endpoint only. python spy_trades.py <n_days> [--end YYYY-MM-DD]"""
import sys, time, threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd, requests
from keys import headers
H = headers()
NY = ZoneInfo("America/New_York"); D = Path(__file__).resolve().parent / "data"; D.mkdir(exist_ok=True); S = requests.Session(); S.headers.update(H)
lock = threading.Lock(); last = [0.0]
def get(p):
    for k in range(6):
        with lock:
            w = last[0] + 0.34 - time.time()      # under the free plan's 200 requests a minute
            if w > 0: time.sleep(w)
            last[0] = time.time()
        r = S.get("https://data.alpaca.markets/v2/stocks/SPY/trades", params=p, timeout=60)
        if r.status_code == 429: time.sleep(5 * (k + 1)); continue
        r.raise_for_status(); return r.json()
    raise RuntimeError("rate limited")
def part(a, b):
    out, tok = [], None
    while True:
        p = dict(start=a.isoformat(), end=b.isoformat(), limit=10000, feed="sip")
        if tok: p["page_token"] = tok
        j = get(p); out += [(x["t"], x["p"], x["s"]) for x in j.get("trades") or []]; tok = j.get("next_page_token")
        if not tok: return out
def day(d):
    f = D / f"spy_{d}.pkl"
    if f.exists(): return pd.read_pickle(f)
    a = datetime(d.year, d.month, d.day, 9, 30, tzinfo=NY); cuts = [a + timedelta(minutes=30 * i) for i in range(14)]
    with ThreadPoolExecutor(6) as ex: L = [x for r in ex.map(lambda i: part(cuts[i], cuts[i + 1] - timedelta(microseconds=1)), range(13)) for x in r]
    if len(L) < 50000: return None
    x = pd.DataFrame(L, columns=["t", "p", "q"]); x["t"] = pd.to_datetime(x.t, format="ISO8601", utc=True); x = x.sort_values("t", kind="stable")
    med = x.p.rolling(51, center=True, min_periods=1).median(); x = x[(x.p / med - 1).abs() < 5e-4]        # late and off price prints
    s = np.sign(x.p.diff()).replace(0, np.nan).ffill().fillna(0); sec = x.t.astype("int64") // (10 ** 9 if str(x.t.dtype).startswith("datetime64[ns") else 10 ** 6)
    r = x.assign(buy=np.where(s > 0, x.q, 0.0), sell=np.where(s < 0, x.q, 0.0)).groupby(sec.values).agg(o=("p", "first"), c=("p", "last"), buy=("buy", "sum"), sell=("sell", "sum"), n=("q", "size"))
    r.to_pickle(f); return r
if __name__ == "__main__":
    n = int(sys.argv[1]); d = datetime.strptime(sys.argv[sys.argv.index("--end") + 1], "%Y-%m-%d").date() if "--end" in sys.argv else datetime.now(NY).date() - timedelta(days=1); got = 0; t = time.time()
    while got < n:
        if d.weekday() < 5:
            try: r = day(d)
            except Exception as e: print(d, type(e).__name__, getattr(getattr(e, "response", None), "status_code", ""), getattr(getattr(e, "response", None), "text", "")[:120]); break
            if r is not None: got += 1; print(d, f"{int(r.n.sum()):,} trades {len(r)} s, {time.time() - t:.0f} s elapsed", flush=True)
        d -= timedelta(days=1)

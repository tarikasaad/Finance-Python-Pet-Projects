"""Replay one downloaded day through the bot's rules, minute by minute, with the reason a push was ignored.
    python spy_trades.py 1 --end 2026-12-09      download the day first
    python replay.py 2026-12-09 15:15 15:35"""
import sys
from datetime import datetime
import backtest as bt
from flow_core import Absorption, Params

class Loud(Absorption):
    def _close_bar(s, t):
        b = s.bar; past = list(s.bars); ev = super()._close_bar(t); h = clock(b["m"] * 60)
        if len(past) >= 30 and A <= h[:5] <= B:
            sell = s.z < 0; near = past[-s.p.near_min:]; edge = min(x["l"] for x in near) if sell else max(x["h"] for x in near)
            gap = b["l"] - edge if sell else edge - b["h"]; still = (b["c"] - b["o"]) * (-1 if sell else 1) < s.p.still * s._sd([x["c"] - x["o"] for x in past])
            why = "" if abs(s.z) <= s.p.z else "heavy push, but price moved with it" if not still else f"heavy push and price held, but {gap:.1f} points from the 30 minute {'low' if sell else 'high'}" if gap > s.p.near_pts else "SETUP"
            print(f"{h[:5]}  {b['c']:9,.1f}  change {b['c'] - b['o']:+6.1f}  delta {b['d']:+10,.0f}  {why}")
        return ev

clock = lambda t: datetime.fromtimestamp(t, bt.NY).strftime("%H:%M:%S")
if __name__ == "__main__":
    day, A, B = (sys.argv[1:4] + ["09:30", "16:00"])[:3] if len(sys.argv) == 2 else sys.argv[1:4]
    end, T, P, Bu, Se = bt.load(bt.D / f"spy_{day}.pkl"); s = Loud(Params(), end); n = 0
    for t, p, b, q in zip(T, P, Bu, Se):
        for k, e in s.step(int(t), float(p), float(b), float(q)): n += 1; print(f"  {clock(t)}  {k.upper()} at {p:,.1f}")
    print("bot events in the whole day:", n)

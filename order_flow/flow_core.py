"""Absorption strategy, no broker. The SAME class runs the backtest, the replay and the live bot.
Prices in S&P 500 index points. Feed one second at a time: step(sec, price, buy_volume, sell_volume) -> list of events.

1 PRESSURE      a 1 minute bar with delta beyond 2 std of the last 60 bars, that hardly moved price (< 0.25 std of returns),
                at the 30 minute low (heavy selling) or high (heavy buying)
2 CONFIRMATION  within 3 minutes, price passes the other side of that bar AND the last minute's delta has turned
3 TRADE         1 contract, stop 1.25 points past the absorbed price, target 2.67 x the risk, out after 20 minutes or at 15:55
Fixed before the first backtest (28 Dec 2026), from the example David liked. Nothing was tuned after seeing results."""
from collections import deque
from dataclasses import dataclass, field
import math

@dataclass
class Params:
    z: float = 2.0; still: float = 0.25; look: int = 60; near_min: int = 30; near_pts: float = 1.0; wait_s: int = 180
    buffer: float = 1.25; rr: float = 2.67; hold_s: int = 1200; min_risk: float = 1.5; max_risk: float = 8.0; confirm: bool = True

@dataclass
class Absorption:
    p: Params = field(default_factory=Params)
    end: int = 10 ** 12                                   # epoch second to be flat by
    def __post_init__(s):
        s.bars = deque(maxlen=s.p.look); s.bar = None; s.setup = None; s.pos = None; s.last60 = deque(); s.z = 0.0; s.expected = 0.0
    @staticmethod
    def _sd(v):
        m = sum(v) / len(v); return math.sqrt(sum((x - m) ** 2 for x in v) / max(len(v) - 1, 1)) or 1e-9
    def step(s, t, px, buy, sell):
        ev = []; s.last60.append((t, buy - sell))
        while s.last60 and s.last60[0][0] <= t - 60: s.last60.popleft()
        if s.pos: ev += s._manage(t, px)
        m = t // 60
        if s.bar and s.bar["m"] != m:
            ev += s._close_bar(t); s.bar = None
        if not s.bar: s.bar = dict(m=m, o=px, h=px, l=px, c=px, d=0.0, v=0.0)
        b = s.bar; b["h"] = max(b["h"], px); b["l"] = min(b["l"], px); b["c"] = px; b["d"] += buy - sell; b["v"] += buy + sell
        if s.setup and not s.pos: ev += s._confirm(t, px)
        return ev
    def _close_bar(s, t):
        b = s.bar; out = []
        if len(s.bars) >= 30:
            sd = s._sd([x["d"] for x in s.bars]); rs = [x["c"] - x["o"] for x in s.bars]; vol = s._sd(rs)
            ds = [x["d"] for x in s.bars]; q = sum(d * d for d in ds) or 1e-9; s.expected = b["d"] * sum(d * r for d, r in zip(ds, rs)) / q
            s.z = b["d"] / sd; g = 1 if s.z > 0 else -1; mv = (b["c"] - b["o"]) * g; near = list(s.bars)[-s.p.near_min:]
            edge = b["l"] <= min(x["l"] for x in near) + s.p.near_pts if g < 0 else b["h"] >= max(x["h"] for x in near) - s.p.near_pts
            if abs(s.z) > s.p.z and mv < s.p.still * vol and edge and not s.pos and t < s.end - 900:
                s.setup = dict(side=-g, lvl=b["l"] if g < 0 else b["h"], trig=b["h"] if g < 0 else b["l"], t=t, z=s.z, d=b["d"], exp=s.expected, act=b["c"] - b["o"])
                out.append(("setup", dict(s.setup)))
        s.bars.append(b); return out
    def _confirm(s, t, px):
        u = s.setup; k = u["side"]
        if t > u["t"] + s.p.wait_s or (px - u["lvl"]) * k < -s.p.buffer: s.setup = None; return [("cancel", dict(t=t, px=px, side=k))]
        if s.p.confirm and not ((px - u["trig"]) * k > 0 and sum(d for _, d in s.last60) * k > 0): return []
        stop = u["lvl"] - k * s.p.buffer; risk = (px - stop) * k; s.setup = None
        if not s.p.min_risk <= risk <= s.p.max_risk: return [("skip", dict(t=t, px=px, side=k, risk=risk))]
        s.pos = dict(side=k, entry=px, stop=stop, target=px + k * s.p.rr * risk, risk=risk, t=t, z=u["z"]); return [("enter", dict(s.pos))]
    def _manage(s, t, px):
        p = s.pos; k = p["side"]
        why = "stop" if (px - p["stop"]) * k <= 0 else "target" if (px - p["target"]) * k >= 0 else "time" if t >= p["t"] + s.p.hold_s else "close" if t >= s.end else None
        if not why: return []
        s.pos = None; return [("exit", dict(p, exit=px, t_out=t, why=why, pts=(px - p["entry"]) * k))]

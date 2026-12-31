"""Order flow panel: exactly what live_bot.py reads (SPY trades on IEX, S&P points = SPY x 10), in real time.
Price with VWAP and the bot's levels, cumulative delta, a footprint of the last minutes, the largest trades.
Read only: it draws the feed and the bot's journal, it sends nothing.   python flow_panel.py <x> <y> <w> <h>   (closes itself at 16:05 New York, unless it was opened later)"""
import sys, json, time, threading, queue; from collections import defaultdict, deque; from datetime import datetime
if sys.platform == "win32":                                                                    # sharp text on scaled screens
    import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(2)
import tkinter as tk
import live_bot as lb
X, Y, W, H = map(int, sys.argv[1:5]) if len(sys.argv) > 4 else (60, 40, 1100, 1500); BG, INK, DIM, GRID, BUY, SELL, GOLD = "#0D0F12", "#E8EAED", "#8B9098", "#23272E", "#6FA8DC", "#E06C66", "#E5B93C"
q = queue.Queue(); Z = lb.ET; problem = dict(text="")
lb.headers()                                                                                   # stop here with a clear message if the Alpaca keys are missing
class Ticks(lb.Feed):
    def poll(s):
        tok, new = None, []
        while True:
            p = dict(feed="iex", start=s.since.isoformat(), limit=10000, sort="asc")
            if tok: p["page_token"] = tok
            r = s.S.get("https://data.alpaca.markets/v2/stocks/SPY/trades", params=p, headers=s.H, timeout=10); r.raise_for_status(); j = r.json()
            for x in j.get("trades") or []:
                if x["i"] in s.seen: continue
                s.seen.add(x["i"]); px = x["p"]
                if s.last is not None and px != s.last: s.side = 1 if px > s.last else -1
                s.last = px; t = datetime.fromisoformat(x["t"][:19] + "+00:00"); s.since = max(s.since, t); new.append((t.timestamp(), px * 10, x["s"], s.side))
            tok = j.get("next_page_token")
            if not tok: return new
def work():
    f = Ticks(datetime.now(Z).replace(hour=9, minute=30, second=0, microsecond=0)); f.S = lb.requests.Session()
    while True:
        try:
            n = f.poll(); q.put(n); problem["text"] = ""
        except lb.requests.HTTPError as ex: problem["text"] = f"Alpaca refused the request (HTTP {ex.response.status_code})" + (", check your keys in .env" if ex.response.status_code in (401, 403) else "")
        except Exception as ex: problem["text"] = f"Data feed not answering ({type(ex).__name__})"
        time.sleep(1)
threading.Thread(target=work, daemon=True).start()
M = {}; foot = defaultdict(lambda: defaultdict(lambda: [0, 0])); big = deque(maxlen=400); st = dict(cvd=0.0, pv=0.0, v=0.0, last=None)
def add(rows):
    for t, px, s, d in rows:
        m = int(t // 60); st["cvd"] += s * d; st["pv"] += px * s; st["v"] += s; st["last"] = px
        b = M.setdefault(m, dict(o=px, h=px, l=px, c=px, d=0.0, b=0, s=0)); b["h"] = max(b["h"], px); b["l"] = min(b["l"], px); b["c"] = px; b["d"] += s * d; b["b" if d > 0 else "s"] += s; b["cvd"] = st["cvd"]; b["vw"] = st["pv"] / st["v"]
        foot[m][round(px * 2) / 2][0 if d < 0 else 1] += s
        if s >= 100: big.append((t, px, s, d))
def journal():
    ev = dict(marks=[], setup=None, pos=None, n=0, net=0.0)
    if not lb.JOURNAL.exists(): return ev
    for l in lb.JOURNAL.read_text(encoding="utf-8").splitlines():
        try: e = json.loads(l)
        except ValueError: continue
        k = e["kind"]
        if k == "start": ev.update(marks=[], setup=None, pos=None, n=0, net=0.0)
        if k == "result" and e["mode"] == "signal": ev["n"] += 1; ev["net"] += e["net"]; ev["pos"] = None; ev["marks"].append((datetime.fromisoformat(e["at"]).timestamp(), None, 0, e["points"]))
        if not e.get("live"): continue
        if k == "setup": ev["setup"] = e
        elif k in ("cancel", "skip"): ev["setup"] = None
        elif k == "enter": ev["setup"] = None; ev["pos"] = e; ev["marks"].append((e["t"], e["entry"], e["side"], None))
    return ev
r = tk.Tk(); r.title("Order flow panel"); VH = min(H, r.winfo_screenheight() - Y - 90)            # visible height: fits the screen, scroll for the rest
r.geometry(f"{W + 16}x{VH}+{X}+{Y}"); r.attributes("-topmost", True)
c = tk.Canvas(r, width=W, height=VH, bg=BG, highlightthickness=0, scrollregion=(0, 0, W, H)); bar = tk.Scrollbar(r, command=c.yview); c.configure(yscrollcommand=bar.set); bar.pack(side="right", fill="y"); c.pack(side="left", fill="both", expand=True)
r.bind("<MouseWheel>", lambda e: c.yview_scroll(-1 if e.delta > 0 else 1, "units")); r.bind("<Escape>", lambda e: r.destroy())
def waiting():
    """What to show while there is nothing to draw."""
    n = datetime.now(Z)
    if problem["text"]: return problem["text"]
    if n.weekday() > 4: return "The US market is closed today"
    if (n.hour, n.minute) < (9, 30): return "The US market opens at 09:30 New York (usually 15:30 Berlin)"
    return "Loading today's trades. Stays empty on US market holidays"
F = lambda s, b=False: ("Segoe UI", -s, "bold" if b else "normal"); T = lambda x, y, s, col=INK, sz=21, a="w", b=False: c.create_text(x, y, text=s, fill=col, font=F(sz, b), anchor=a)
hm = lambda t: datetime.fromtimestamp(t, Z).strftime("%H:%M")
def draw():
    while not q.empty(): add(q.get())
    c.delete("all"); c.create_rectangle(1, 1, W - 2, H - 2, outline="#3A3F47")
    T(18, 26, "ORDER FLOW", GOLD, 24, b=True); T(190, 26, "what the bot reads: SPY trades on IEX, S&P points", DIM, 19); T(W - 18, 26, datetime.now(Z).strftime("%H:%M:%S"), DIM, 20, "e")
    if len(M) < 3: T(18, 62, waiting(), GOLD, 22); r.after(500, draw); return
    ev = journal(); ks = sorted(M)[-60:]; k0, k1 = ks[0], ks[-1]; L, R = 18, W - 92; fx = lambda m: L + (m - k0 + .5) / max(k1 - k0 + 1, 1) * (R - L)
    # status
    s, col = "Waiting for pressure", DIM
    if ev["pos"]:
        p = ev["pos"]; g = (st["last"] - p["entry"]) * p["side"]; s, col = f"IN A TRADE  {'LONG' if p['side'] > 0 else 'SHORT'}  {g:+.1f} points on the feed", BUY if g >= 0 else SELL
    elif ev["setup"]: s, col = f"PRESSURE  {'sellers' if ev['setup']['side'] > 0 else 'buyers'} pushed, price held. Waiting for the turn", GOLD
    T(18, 62, s, col, 25, b=True); T(W - 18, 62, f"{ev['n']} trades  {ev['net']:+,.2f} $", INK, 21, "e")
    # price, y 90..470
    a, b = 95, 470; lo = min(M[k]["l"] for k in ks); hi = max(M[k]["h"] for k in ks)
    if ev["pos"]: lo, hi = min(lo, ev["pos"]["stop"], ev["pos"]["target"]), max(hi, ev["pos"]["stop"], ev["pos"]["target"])
    pad = (hi - lo) * .06 + .5; lo -= pad; hi += pad; y = lambda p: b - (p - lo) / (hi - lo) * (b - a); step = next(z for z in (1, 2, 5, 10, 20, 50) if (hi - lo) / z <= 7); g = int(lo // step + 1) * step
    while g < hi: c.create_line(L, y(g), R, y(g), fill=GRID); T(R + 8, y(g), f"{g:,}", DIM, 18); g += step
    w = max(2, (R - L) / len(ks) * .32)
    for k in ks:
        if k not in M: continue
        m = M[k]; x = fx(k); u = m["c"] >= m["o"]; cc = "#C9CDD3" if u else "#6B717A"; c.create_line(x, y(m["h"]), x, y(m["l"]), fill=cc); c.create_rectangle(x - w, y(max(m["o"], m["c"])), x + w, y(min(m["o"], m["c"])) + 1, fill=cc, outline="")
    vv = [(fx(k), M[k]["vw"]) for k in ks]
    for (x0, v0), (x1, v1) in zip(vv, vv[1:]):
        if lo < v0 < hi and lo < v1 < hi: c.create_line(x0, y(v0), x1, y(v1), fill=GOLD, width=2)
    v = vv[-1][1]; T(R - 4, y(v) - 14 if lo < v < hi else a + 6 if v >= hi else b - 8, f"VWAP {v:,.0f}" + ("" if lo < v < hi else " above" if v >= hi else " below"), GOLD, 18, "e")
    if ev["pos"]:
        p = ev["pos"]
        for n, col in (("entry", INK), ("stop", SELL), ("target", BUY)): c.create_line(L, y(p[n]), R, y(p[n]), fill=col, dash=(7, 5), width=2); T(L + 4, y(p[n]) - 13, f"{n} {p[n]:,.1f}", col, 18, b=True)
    for t, px, sd, pts in ev["marks"]:
        k = int(t // 60)
        if k < k0 or k not in M: continue
        x = fx(k)
        if px: yy = y(px); d = 13 * sd; c.create_polygon(x, yy, x - 11, yy + d * 1.7, x + 11, yy + d * 1.7, fill=BUY if sd > 0 else SELL, outline=BG); T(x, yy + d * 2.8, "BUY" if sd > 0 else "SELL", BUY if sd > 0 else SELL, 17, "center", True)
        else: T(x, y(M[k]["c"]) - 26, f"out {pts:+.1f}", INK, 17, "center", True)
    # CVD, y 500..640
    a2, b2 = 520, 650; T(L, 502, "CUMULATIVE DELTA", DIM, 18, b=True); cv = [M[k]["cvd"] for k in ks]; l2, h2 = min(cv), max(cv); y2 = lambda v: b2 - (v - l2) / max(h2 - l2, 1) * (b2 - a2); up = cv[-1] >= cv[0]
    c.create_line(*[z for k, v in zip(ks, cv) for z in (fx(k), y2(v))], fill=BUY if up else SELL, width=3); T(R + 8, y2(cv[-1]), f"{cv[-1]:+,.0f}", BUY if up else SELL, 18); T(L, b2 + 18, hm(k0 * 60), DIM, 17); T(R, b2 + 18, hm(k1 * 60), DIM, 17, "e")
    # footprint, last 5 minutes
    a3 = 705; T(L, a3, "FOOTPRINT", DIM, 18, b=True); T(L + 125, a3, "aggressive sells", SELL, 18); T(L + 270, a3, "aggressive buys", BUY, 18); T(W - 18, a3, "side estimated from price", DIM, 17, "e"); n = 5; kk = [k for k in ks[-n:]]; pp = [p for k in kk for p in foot[k]]; mid = round(st["last"] * 2) / 2; rows = 13
    span = (max(pp + [mid]) + min(pp + [mid])) / 2; top = round((span if max(pp + [mid]) - min(pp + [mid]) <= 6 else mid) * 2) / 2 + 3; cw = (R - L + 14) / n; rh = 34; mx = max([v for k in kk for z in foot[k].values() for v in z] + [1])
    for i, k in enumerate(kk):
        x = L + i * cw; T(x + cw / 2 + 24, a3 + 32, hm(k * 60), INK if k == k1 else DIM, 18, "center", k == k1)
        for j in range(rows):
            p = top - j / 2; yy = a3 + 65 + j * rh
            if i == 0: T(W - 14, yy, f"{p:,.1f}", INK if p == mid else DIM, 18, "e", p == mid)
            z = foot[k].get(p)
            if not z: continue
            cx = x + cw / 2 + 24; hw = cw / 2 - 12
            for v, sg, col in ((z[0], -1, SELL), (z[1], 1, BUY)):
                if v: c.create_rectangle(cx, yy - rh / 2 + 2, cx + sg * hw * (v / mx) ** .6, yy + rh / 2 - 2, fill="#4A2A2C" if sg < 0 else "#24405A", outline=""); T(cx + sg * 6, yy, f"{v:,}", col, 18, "e" if sg < 0 else "w")
            c.create_line(cx, yy - rh / 2, cx, yy + rh / 2, fill="#3A3F47")
        d = M[k]["d"]; T(x + cw / 2 + 24, a3 + 65 + rows * rh + 6, f"{d:+,.0f}", BUY if d >= 0 else SELL, 21, "center", True)
    # largest recent trades
    a4 = a3 + 65 + rows * rh + 50; T(L, a4, "LARGEST TRADES, LAST 10 MINUTES", DIM, 18, b=True); now = time.time(); B = sorted([z for z in big if z[0] > now - 600], key=lambda z: -z[2])[:max(1, int((H - a4 - 20) // 32)) * 2]
    for i, (t, px, sz, d) in enumerate(B):
        x = L + (i % 2) * (W // 2 - 10); yy = a4 + 34 + (i // 2) * 32; T(x, yy, datetime.fromtimestamp(t, Z).strftime("%H:%M:%S"), DIM, 19); T(x + 105, yy, "BUY" if d > 0 else "SELL", BUY if d > 0 else SELL, 19, b=True); T(x + 265, yy, f"{sz:,}", INK, 19, "e", True); T(x + 290, yy, f"at {px:,.1f}", DIM, 19)
    r.after(700, draw)
end = datetime.now(Z).replace(hour=16, minute=5, second=0); left = int((end - datetime.now(Z)).total_seconds() * 1000)
if left > 0: r.after(left, r.destroy)                                                          # opened after the close: stay open and show the day
r.after(300, draw); r.mainloop()

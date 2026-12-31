"""Absorption bot, live on the IBKR PAPER account. Same rules as the backtest (flow_core.Absorption, untouched).

    python live_bot.py                      watch only, no orders
    python live_bot.py --paper              orders on the paper account, 1 MES, flat by 15:55 New York
    python live_bot.py --paper --demo       looser settings of the same rule, so there is something to watch
    python live_bot.py --paper --order-test 3    first send one 1 MES order, hold 3 minutes, close. Tests the wiring, is not a signal

Data: live CME data is a paid subscription, so the flow is read from SPY trades on the IEX exchange (Alpaca, real time, free),
about 4% of SPY volume. Its 1 minute delta has only a 0.23 correlation with the full tape (iex_check.py),
so a live run tests the machine, it does NOT repeat or confirm the backtest. Side of each trade = tick rule, S&P points = SPY x 10, as in the backtest. Orders and fills are IBKR's.
Every entry carries a stop and a target that sit at IBKR, so the position stays protected if this program dies.
"""
from __future__ import annotations
import argparse, csv, json, sys, time
from datetime import datetime, timedelta
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT)]
import requests                                                                    # noqa: E402
from ib_async import LimitOrder, MarketOrder, StopOrder                            # noqa: E402
from rich.panel import Panel; from rich.text import Text                           # noqa: E402
from keys import headers                                                           # noqa: E402
from flow_core import Absorption, Params                                                   # noqa: E402
from ib_helpers import BLUE, DIM, ET, GOLD, RED, account_info, con, connect, event, mask, mes_position, money, now_et, pick_contract, place, row, say, section  # noqa: E402

OUT = HERE / "out"; OUT.mkdir(exist_ok=True); LOG = OUT / "live_trades.csv"; DAY = datetime.now(ET).strftime("%Y-%m-%d"); JOURNAL = OUT / f"live_{DAY}.jsonl"
DEMO = dict(z=1.0, still=1.0, near_min=10, near_pts=2.0)      # looser settings of the same rule, picked only for how often they trade (demo_freq.py: about 6 a day, no edge shown)
MULT = 5.0; TAG = "ABSORB"; tick = lambda x: round(x * 4) / 4
S = requests.Session()

def journal(kind, **k):
    with JOURNAL.open("a", encoding="utf-8") as f: f.write(json.dumps(dict(at=now_et().isoformat(timespec="seconds"), kind=kind, **k), default=float) + "\n")

class Feed:
    """SPY trades on IEX, polled every second, turned into one second (price, buy, sell) with the tick rule."""
    def __init__(s, start):
        s.H = headers()
        s.since = start; s.seen = set(); s.last = None; s.side = 0; s.secs = {}; s.done = 0; s.ok = time.time()
    def poll(s):
        tok = None
        while True:
            p = dict(feed="iex", start=s.since.isoformat(), limit=10000, sort="asc")
            if tok: p["page_token"] = tok
            r = S.get("https://data.alpaca.markets/v2/stocks/SPY/trades", params=p, headers=s.H, timeout=10); r.raise_for_status(); j = r.json()
            for x in j.get("trades") or []:
                if x["i"] in s.seen: continue
                s.seen.add(x["i"]); px, q = x["p"], x["s"]
                if s.last is not None and px != s.last: s.side = 1 if px > s.last else -1
                s.last = px; t = datetime.fromisoformat(x["t"][:19] + "+00:00"); k = int(t.timestamp())
                b = s.secs.setdefault(k, [px, 0.0, 0.0]); b[0] = px; b[1] += q * (s.side > 0); b[2] += q * (s.side < 0); s.since = max(s.since, t)
            tok = j.get("next_page_token")
            if not tok: break
        s.ok = time.time()
    def ready(s, upto):
        """Finished seconds, oldest first."""
        ks = sorted(k for k in s.secs if k <= upto); rows = [(k, *s.secs.pop(k)) for k in ks if k > s.done or s.secs.pop(k) is None]; s.done = max([s.done, *ks]); return rows   # a trade reported late is dropped, never fed backwards

class Broker:
    """1 MES with a stop and a target resting at IBKR."""
    def __init__(s, ib, c): s.ib, s.c, s.kids, s.entry, s.side, s.comm = ib, c, [], None, 0, 0.0
    def enter(s, side, stop_pts, target_pts):
        act, back = ("BUY", "SELL") if side > 0 else ("SELL", "BUY")
        s.entry, s.comm = place(s.ib, s.c, act, 1); s.side = side
        if not s.entry == s.entry:                                                 # no fill: never leave the order working
            for t in s.ib.openTrades():
                if t.contract.conId == s.c.conId and t.order.clientId == s.ib.client.clientId: s.ib.cancelOrder(t.order)
            s.ib.sleep(2); s.side = 0
            if mes_position(s.ib): s.flat("late fill")
            return None
        g = f"{TAG}{int(time.time())}"; st, tg = tick(s.entry - side * stop_pts), tick(s.entry + side * target_pts)
        for o in (StopOrder(back, 1, st), LimitOrder(back, 1, tg)):
            o.ocaGroup, o.ocaType, o.tif, o.orderRef = g, 1, "GTC", TAG; s.kids.append(s.ib.placeOrder(s.c, o))
        s.ib.sleep(1.5); event(f"stop {st:,.2f} and target {tg:,.2f} resting at IBKR", GOLD)
        if any(t.orderStatus.status in ("Cancelled", "Inactive", "ApiCancelled") for t in s.kids):
            event("a protective order was refused, closing now", RED); return s.flat("no protection")
        return s.entry
    def broker_exit(s):
        """Fill of the stop or the target, if one happened."""
        for t in s.kids:
            if sum(f.execution.shares for f in t.fills) >= 1:
                s.ib.sleep(1.5); f = t.fills[0]; s.comm += f.commissionReport.commission or 0.0; s.side = 0; s.kids = []
                return f.execution.price, "stop" if t.order.orderType == "STP" else "target"
        return None
    def flat(s, why):
        for t in s.kids:
            if not t.isDone(): s.ib.cancelOrder(t.order)
        s.ib.sleep(1.5); x = s.broker_exit()
        if x: return x
        n = mes_position(s.ib); s.kids = []; s.side = 0
        if not n: return None
        px, c = place(s.ib, s.c, "SELL" if n > 0 else "BUY", int(abs(n))); s.comm += c; return px, why

def result(mode, side, entry, ex, why, comm, t0):
    pts = (ex - entry) * side; net = pts * MULT - comm
    row("Result", f"{pts:+.2f} points", BLUE if pts > 0 else RED, f"{entry:,.2f} to {ex:,.2f}, out by {why}"); row("After commission", money(net), BLUE if net > 0 else RED)
    r = dict(date=DAY, mode=mode, side="long" if side > 0 else "short", entered=t0.strftime("%H:%M:%S"), exited=now_et().strftime("%H:%M:%S"), entry=entry, exit=ex, why=why, points=round(pts, 2), commission=round(comm, 2), net=round(net, 2))
    new = not LOG.exists()
    with LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(r)); new and w.writeheader(); w.writerow(r)
    journal("result", **r); return net

def bar_line(t, b, z):
    """One minute as a line: time, price, delta bar (sellers left, buyers right)."""
    n = min(8, int(round(abs(z) * 3))); L = ("█" * n).rjust(8) if z < 0 else " " * 8; R = ("█" * n).ljust(8) if z >= 0 else " " * 8
    x = Text("    "); x.append(datetime.fromtimestamp(t, ET).strftime("%H:%M  "), style=DIM); x.append(f"{b['c']:>8,.1f} ", style="bold")
    x.append(f"{b['c'] - b['o']:+5.1f}  ", style=DIM); x.append(L, style=RED); x.append("│", style=DIM); x.append(R, style=BLUE); x.append(f" {b['d']:+7,.0f}", style=RED if b["d"] < 0 else BLUE); con.print(x)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--paper", action="store_true"); ap.add_argument("--demo", action="store_true", help="looser settings, about 6 trades a day"); ap.add_argument("--order-test", type=float, default=0, metavar="MIN")
    ap.add_argument("--until", default="15:55"); ap.add_argument("--client-id", type=int, default=41); ap.add_argument("--start-delay", type=float, default=0); a = ap.parse_args(); time.sleep(a.start_delay)
    n = now_et(); hh, mm = map(int, a.until.split(":")); end = n.replace(hour=hh, minute=mm, second=0, microsecond=0)
    h = Text("ORDER FLOW  ABSORPTION BOT", style="bold"); h.append(f"      {'PAPER ORDERS' if a.paper else 'WATCH ONLY'}", style=RED if a.paper else DIM); h.append(f"\n{n:%a %d %b %Y   %H:%M:%S} New York", style=DIM); con.print(Panel(h, border_style=GOLD, padding=(0, 2)))
    if n >= end: raise SystemExit("past the flat time, nothing to do")
    section(1, "The rule")
    say("1  Pressure: heavy one sided orders, price does not move"); say("2  Confirmation: price turns the other way"); say("3  Trade: 1 contract, stop past the level, target 2.67 x the risk"); say("Out after 20 minutes at most.", DIM); say("Demo settings: looser than the tested ones, about 6 trades a day." if a.demo else "These settings lost money in the 60 day test.", DIM)
    section(2, "Account"); ib = connect(a.client_id)
    if not all(x.startswith("DU") for x in ib.managedAccounts()): ib.disconnect(); raise SystemExit("not a paper account, refusing")
    acct, nlv = account_info(ib); c, exp = pick_contract(ib); held = mes_position(ib)
    row("Paper account", mask(acct), "", f"${nlv:,.0f}"); row("Contract", c.localSymbol, "", f"Micro S&P 500, ${MULT:.0f} a point, expires {exp:%d %b %Y}"); row("Order flow", "SPY trades on IEX", "", "real time, about 4% of SPY volume"); row("MES position now", f"{held:+.0f}" if held else "flat")
    if held: ib.disconnect(); raise SystemExit("there is already an MES position, refusing to trade on top of it")
    bk = Broker(ib, c); nets = []; tr = None; journal("start", paper=a.paper, demo=a.demo, contract=c.localSymbol)
    try:
        if a.paper and a.order_test:
            section(3, "Order test", "checks the orders, not a signal"); t0 = now_et(); e = bk.enter(1, 6.0, 16.0)
            if isinstance(e, float):
                stop_at = time.time() + a.order_test * 60; x = None
                with con.status("", spinner="dots") as st:
                    while time.time() < stop_at and not x: st.update(Text(f"  holding 1 MES, closing in {max(0, int(stop_at - time.time()))} s", style=DIM)); ib.sleep(1); x = bk.broker_exit()
                x = x or bk.flat("time"); nets.append(result("order test", 1, e, x[0], x[1], bk.comm, t0)) if x else event("no exit fill, check TWS", RED)
            elif e: event("the test position was closed at once", GOLD)
        section(4, "Watching", "price, change, sellers | buyers")
        core = Absorption(Params(**(DEMO if a.demo else {})), int(end.timestamp())); day0 = n.replace(hour=9, minute=30, second=0, microsecond=0); fd = Feed(day0); live = False; tr = None; shown = 0; fails = 0
        with con.status("", spinner="dots") as st:
            while now_et() < end:
                try: fd.poll(); fails = 0
                except Exception as ex:                                            # noqa: BLE001
                    fails += 1; journal("feed_error", n=fails, err=type(ex).__name__); fails in (5, 60) and event("data feed not answering, no new trades until it does", RED)
                upto = int(time.time()) - 2
                for t, px, b, s in fd.ready(upto):
                    fresh = live and time.time() - t < 15; nb = len(core.bars); before = core.bar
                    evs = core.step(t, px * 10, b, s)
                    if before is not None and core.bar["m"] != before["m"]:
                        if live or t > time.time() - 20 * 60: bar_line(before["m"] * 60, before, core.z if len(core.bars) > 30 else 0.0)
                        if live: journal("bar", minute=before["m"] * 60, c=before["c"], d=before["d"], z=core.z)
                    for k, e in evs:
                        journal(k, live=fresh, **e); w = "buyers" if e.get("side", 1) < 0 else "sellers"
                        if not fresh:                                              # morning so far, replayed to warm up: shown, never traded
                            if k in ("enter", "exit") : say(f"{datetime.fromtimestamp(t, ET):%H:%M}  earlier today, not traded: {k} {'long' if e['side'] > 0 else 'short'}" + (f" {e['pts']:+.1f} points" if k == 'exit' else ""), DIM)
                            continue
                        if k == "setup": event(f"PRESSURE  {w} push {abs(e['d']):,.0f} shares, price moves {e['act']:+.1f}", GOLD)
                        elif k == "cancel": event("cancelled, no confirmation", DIM)
                        elif k == "skip": event(f"skipped, risk {e['risk']:.1f} points is outside 1.5 to 8", DIM)
                        elif k == "enter":
                            event(f"CONFIRMED  {'BUY' if e['side'] > 0 else 'SELL'} 1 MES, risk {e['risk']:.2f} points", BLUE if e["side"] > 0 else RED)
                            if a.paper and not tr:
                                t0 = now_et(); bk.comm = 0.0; r = bk.enter(e["side"], e["risk"], e["risk"] * core.p.rr)
                                if isinstance(r, float): tr = dict(side=e["side"], entry=r, t0=t0)
                        elif k == "exit":
                            event(f"signal exit by {e['why']}, {e['pts']:+.2f} S&P points on the feed", DIM)
                            if tr and e["why"] in ("time", "close"):               # stop and target belong to IBKR's own orders
                                x = bk.flat(e["why"])
                                if x: nets.append(result("signal", tr["side"], tr["entry"], x[0], x[1], bk.comm, tr["t0"]))
                                tr = None
                if tr:
                    x = bk.broker_exit()
                    if not x and now_et() > tr["t0"] + timedelta(seconds=core.p.hold_s): x = bk.flat("time")
                    if x: nets.append(result("signal", tr["side"], tr["entry"], x[0], x[1], bk.comm, tr["t0"])); tr = None
                if not live and not fails: live = True; core.pos = core.setup = None; event("live now", GOLD); journal("live")
                m = core.bar or dict(d=0, c=0); st.update(Text(f"  S&P {m['c']:,.1f}   this minute {m['d']:+,.0f}   " + ("in a trade" if tr else "setup, waiting for the turn" if core.setup else "waiting for pressure") + f"   {now_et():%H:%M:%S}", style=DIM)); ib.sleep(1)
    except KeyboardInterrupt: event("stopped by hand", GOLD)
    finally:
        if a.paper and ib.isConnected() and (bk.side or mes_position(ib)):
            x = bk.flat("close"); x and event(f"closed at {x[0]:,.2f}", GOLD)
            if x and tr: nets.append(result("signal", tr["side"], tr["entry"], x[0], x[1], bk.comm, tr["t0"]))
    section(5, "End of session"); row("Trades", str(len(nets))); row("Total after commission", money(sum(nets))); left = mes_position(ib); row("MES position", f"{left:+.0f}, CHECK TWS" if left else "flat", RED if left else ""); journal("end", trades=len(nets), net=sum(nets), position=left); ib.disconnect()

if __name__ == "__main__": main()

"""Interactive Brokers helpers for live_bot.py.

Copied unchanged from ib_engine.py of the original repo (see SOURCE.md), only the parts live_bot.py uses.
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import logging
from ib_async import IB, Future, MarketOrder
from rich.console import Console
from rich.padding import Padding
from rich.text import Text

HERE = Path(__file__).resolve().parent
ET = ZoneInfo("America/New_York")
ENV = HERE / ".env"
PAPER_PORTS = {7497, 4002}
QUIET = {2104, 2106, 2107, 2108, 2119, 2158, 10349}   # 10349: "TIF set to DAY based on preset", a notice, not an error
ROLL_DAYS = 7
con = Console(highlight=False)                             # follows the terminal's own width
LABEL = 26
BLUE, RED, GOLD, DIM = "#6FA8DC", "#E06C66", "#E5B93C", "grey62"


def now_et() -> datetime:
    return datetime.now(ET)


def stamp() -> str:
    return now_et().strftime("%H:%M:%S")


def section(n: int, title: str, right: str = "") -> None:
    t = Text()
    t.append(f"\n {n}  ", style=GOLD)
    t.append(title.upper(), style="bold")
    if right:
        t.append("  " + right, style=DIM)
    con.print(t)


def row(label: str, value, style: str = "", note: str = "") -> None:
    """Label, value, and a note that drops to its own line when the terminal is narrow."""
    width = con.width
    t = Text()
    t.append(f"{label:<{LABEL}}", style=DIM)
    t.append(str(value), style=style or "bold")
    fits = 4 + LABEL + len(str(value)) + 3 + len(note) <= width
    if note and fits:
        t.append("   " + note, style=DIM)
    con.print(Padding(t, (0, 0, 0, 4)))
    if note and not fits:
        con.print(Padding(Text(note, style=DIM), (0, 0, 0, 4 + LABEL)))


def say(text: str, style: str = "") -> None:
    con.print(Padding(Text(text, style=style), (0, 0, 0, 4)))


def event(text: str, style: str = "") -> None:
    t = Text("    ")
    t.append(stamp() + "  ", style=DIM)
    t.append(text, style=style)
    con.print(t)


def mask(account: str) -> str:
    return account[:3] + "•••" + account[-3:] if len(account) > 6 else account


def money(v: float, d: int = 2) -> str:
    return ("−" if v < 0 else "+") + "$" + f"{abs(v):,.{d}f}"


def load_env() -> dict[str, str]:
    out: dict[str, str] = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                out[k.strip()] = v.strip()
    return out


def connect(client_id: int) -> IB:
    logging.getLogger("ib_async").setLevel(logging.CRITICAL)   # the desk prints its own lines; no library dumps on screen
    cfg = load_env()
    host, port = cfg.get("IB_HOST", "127.0.0.1"), int(cfg.get("IB_PORT", "7497"))
    if port not in PAPER_PORTS:
        raise SystemExit(f"port {port} is not a paper port, refusing")
    ib = IB()
    errors: list[int] = []
    ib.errorEvent += lambda rid, code, msg, c: errors.append(code) or (
        event(f"TWS {code}  {msg[:70]}", DIM) if code not in QUIET else None)
    try:
        ib.connect(host, port, clientId=int(cfg.get("IB_CLIENT_ID", client_id)), timeout=20)
    except Exception as e:                                          # noqa: BLE001
        if 10141 in errors:
            raise SystemExit("TWS is waiting for the paper trading disclaimer: accept it in TWS, then run again")
        raise SystemExit(f"cannot reach TWS on {host}:{port}: {e}\n"
                         "open TWS, log into the paper account, enable API socket clients")
    return ib


def pick_contract(ib: IB):
    """Nearest MES expiry with more than ROLL_DAYS left."""
    details = ib.reqContractDetails(Future("MES", exchange="CME", currency="USD"))
    if not details:
        raise SystemExit("IB returned no MES contracts")
    today = now_et().date()
    cands = []
    for d in details:
        s = d.contract.lastTradeDateOrContractMonth[:8]
        exp = date(int(s[:4]), int(s[4:6]), int(s[6:8]))
        if (exp - today).days > ROLL_DAYS:
            cands.append((exp, d.contract))
    if not cands:
        raise SystemExit("no MES expiry more than a week out")
    cands.sort(key=lambda t: t[0])
    exp, c = cands[0]
    ib.qualifyContracts(c)
    return c, exp


def account_info(ib: IB) -> tuple[str, float]:
    s = {r.tag: r for r in ib.accountSummary()}
    acct = next((r.account for r in ib.accountSummary()), "")
    return acct, float(s["NetLiquidation"].value)


def mes_position(ib: IB) -> float:
    return sum(p.position for p in ib.positions() if p.contract.symbol == "MES")


def place(ib: IB, contract, action: str, qty: int) -> tuple[float, float]:
    """Market order, wait on filled quantity, return (average fill, commission)."""
    order = MarketOrder(action, qty)
    order.tif = "DAY"                    # explicit, so TWS does not send notice 10349 (ib_async would log it as a cancel)
    trade = ib.placeOrder(contract, order)
    event(f"{action} {qty} {contract.localSymbol}  market order sent  (id {trade.order.orderId})",
          BLUE if action == "BUY" else RED)
    for _ in range(120):
        if sum(f.execution.shares for f in trade.fills) >= qty:
            break
        ib.waitOnUpdate(timeout=1)
    ib.sleep(1.5)
    shares = sum(f.execution.shares for f in trade.fills)
    cash = sum(f.execution.shares * f.execution.price for f in trade.fills)
    comm = sum((f.commissionReport.commission or 0.0) for f in trade.fills if f.commissionReport)
    avg = cash / shares if shares else float("nan")
    if shares < qty:
        event(f"only {shares:.0f} of {qty} filled, check TWS", RED)
    event(f"filled {shares:.0f} @ {avg:,.2f}   commission ${comm:,.2f}", "bold")
    return avg, comm

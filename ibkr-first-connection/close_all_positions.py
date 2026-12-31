"""Close every position in an Interactive Brokers PAPER account.

Without --go it only lists what it would do. With --go it sends the orders.
It stops if the account is a real one.
"""

import logging
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from ib_async import IB, MarketOrder

# ---------- Settings ----------
HOST = "127.0.0.1"  # this computer
PORT = 7497         # the usual TWS port for paper
CLIENT_ID = 12      # any number, but each running script needs its own

SEND_ORDERS = "--go" in sys.argv

# Hide the library's technical messages. We print our own instead.
logging.getLogger("ib_async").setLevel(logging.CRITICAL)


def next_session(details):
    """The current or next regular session, in the exchange's own time."""
    zone = ZoneInfo(details.timeZoneId)
    for session in details.liquidHours.split(";"):
        if "-" not in session:  # closed days look like '20270101:CLOSED'
            continue
        start, end = [datetime.strptime(x, "%Y%m%d:%H%M").replace(tzinfo=zone)
                      for x in session.split("-")]
        if end > datetime.now(zone):
            return f"{start:%a %d %b %H:%M} to {end:%a %d %b %H:%M} {details.timeZoneId}"
    return "unknown"


# ---------- 1. Connect ----------
ib = IB()
ib.RequestTimeout = 20  # give up if TWS does not answer a question
try:
    ib.connect(HOST, PORT, clientId=CLIENT_ID, readonly=not SEND_ORDERS, timeout=10)
except (OSError, TimeoutError):
    ib.disconnect()
    raise SystemExit(f"Could not connect to TWS on port {PORT}. Is it open?")

try:
    # ---------- 2. Paper accounts only ----------
    accounts = ib.managedAccounts()
    if not accounts or not all(a.startswith("DU") for a in accounts):
        raise SystemExit("This is not a paper account. Stopping.")
    print("Paper account confirmed.\n")

    # ---------- 3. Plan the orders ----------
    # Contracts that already have an open order are skipped, so running
    # this twice cannot sell the same position twice.
    already_open = {t.contract.conId for t in ib.reqAllOpenOrders()}

    plan = []
    for p in ib.positions():
        name = p.contract.localSymbol or p.contract.symbol
        if p.position == 0:
            continue
        if p.contract.conId in already_open:
            print(f"{name:<10} skipped, it already has an open order")
            continue

        # SMART lets Interactive Brokers choose the exchange. Some markets,
        # such as Hong Kong, need their own exchange instead.
        p.contract.exchange = "SMART"
        details = ib.reqContractDetails(p.contract)
        if not details:
            p.contract.exchange = p.contract.primaryExchange
            details = ib.reqContractDetails(p.contract)
        if not details:
            print(f"{name:<10} skipped, contract details not found")
            continue

        # To close: sell what we own, buy back what we are short
        action = "SELL" if p.position > 0 else "BUY"
        order = MarketOrder(action, abs(p.position))
        order.tif = "GTC"  # stay active until filled or cancelled
        order.account = p.account
        plan.append((name, details[0].contract, order))
        print(f"{name:<10} {action:<4} {order.totalQuantity:>10,.10g}"
              f"   session: {next_session(details[0])}")

    if not SEND_ORDERS:
        print(f"\nOnly a list: {len(plan)} orders planned, nothing sent. Add --go to send.")
        raise SystemExit

    # ---------- 4. Send the orders ----------
    trades = [(name, ib.placeOrder(contract, order)) for name, contract, order in plan]
    ib.sleep(10)  # give TWS time to answer

    print("\nResult (PreSubmitted or Submitted = waiting to fill):")
    for name, trade in trades:
        print(f"{name:<10} {trade.orderStatus.status}")
        for entry in trade.log:
            if entry.message:
                print(f"           {entry.message}")
except TimeoutError:
    print("TWS did not answer in time. Check TWS before you run this again.")
finally:
    # ---------- 5. Always disconnect ----------
    ib.disconnect()

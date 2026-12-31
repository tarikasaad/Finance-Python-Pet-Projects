"""Connect to an Interactive Brokers PAPER account (TWS) and show an overview.

It stops if the account is a real one. This script only READS data. It contains no code that can send orders.
"""

import logging

from ib_async import IB

# ---------- Settings ----------
HOST = "127.0.0.1"  # this computer
PORT = 7497         # must match TWS: 7497 is the usual port for paper
CLIENT_ID = 11      # any number, but each running script needs its own

# Hide the library's technical messages. We print our own instead.
logging.getLogger("ib_async").setLevel(logging.CRITICAL)

# ---------- 1. Connect ----------
ib = IB()
try:
    # readonly=True: do not ask TWS for any order information
    ib.connect(HOST, PORT, clientId=CLIENT_ID, readonly=True, timeout=10)
except (OSError, TimeoutError):
    ib.disconnect()
    raise SystemExit(
        f"Could not connect to TWS on port {PORT}. Please check:\n"
        "  1. Is TWS open and are you logged in?\n"
        "  2. In Global Configuration > API > Settings, is\n"
        "     'Enable ActiveX and Socket Clients' ticked?\n"
        f"  3. Is 'Socket port' on that page also {PORT}?\n"
        "  4. Is TWS showing a pop-up that asks to accept the connection?"
    )

# "finally" at the bottom always runs, so we disconnect even after an error
try:
    # ---------- 2. Which account is this? ----------
    # Paper account numbers start with "DU". Stop here if any does not.
    accounts = ib.managedAccounts()
    if not accounts or not all(a.startswith("DU") for a in accounts):
        raise SystemExit("This is not a paper account. Stopping.")

    account = accounts[0]
    print("Account type:     PAPER")
    print(f"Account number:   ...{account[-3:]}")  # only the last 3 characters

    # ---------- 3. Balance ----------
    # The summary is a list of items. We pick the two we need by their name.
    for item in ib.accountSummary(account):
        if item.tag == "NetLiquidation":
            print(f"Net liquidation:  {float(item.value):,.2f} {item.currency}")
        elif item.tag == "TotalCashValue":
            print(f"Cash:             {float(item.value):,.2f} {item.currency}")

    # ---------- 4. Positions ----------
    positions = ib.positions(account)
    print(f"\nPositions: {len(positions)}")
    if positions:
        print(f"{'Symbol':<22}{'Quantity':>12}{'Average cost':>16}")
    for p in positions:
        name = p.contract.localSymbol or p.contract.symbol
        print(f"{name:<22}{p.position:>12,.10g}{p.avgCost:>12,.2f} {p.contract.currency}")
finally:
    # ---------- 5. Always disconnect ----------
    ib.disconnect()

# First connection to Interactive Brokers

Two small scripts for a **paper** account in Trader Workstation (TWS). Both stop if the account is a real one.

- `account_overview.py` shows the balance and positions. It only reads data and cannot send orders.
- `close_all_positions.py` lists the orders that would close every position. It sends them only if you add `--go`.

## TWS settings

Global Configuration > API > Settings:

- Tick **Enable ActiveX and Socket Clients**
- Keep **Read-Only API** ticked (untick it only while you run `close_all_positions.py --go`)
- **Socket port** must match `PORT` in the script (7497, the usual port for paper)

## Run it

With TWS open and logged in to Paper Trading, from the main repo folder (Mac):

```bash
.venv/bin/python -m pip install -r ibkr-first-connection/requirements.txt
.venv/bin/python ibkr-first-connection/account_overview.py
.venv/bin/python ibkr-first-connection/close_all_positions.py
```

This repo is public, so don't commit the output or screenshots of it. For options and futures, average cost includes the contract multiplier.

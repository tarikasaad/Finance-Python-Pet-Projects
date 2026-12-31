# Source

- Original: https://github.com/davidalmeida90/GEX-scalping-tradingbot (only its `order_flow` folder)
- Author: davidalmeida90 (David Arias in the LICENSE file)
- Commit: 2a1129aab19dba9be5c1001b23a34aa4fef826fc
- MIT license, not written by me. See `LICENSE`.

Changes from the original:

- `ib_helpers.py` is new. It holds the parts of the original `ib_engine.py` that `live_bot.py` uses, copied unchanged.
- `live_bot.py` imports from `ib_helpers` instead of `ib_engine`.
- `keys.py` reads `.env` from this folder.
- `flow_panel.py` has a normal window that fits the screen and scrolls, stays open after the market closes, and shows a message when keys or data are missing.
- `requirements.txt` lists only what is needed, with `ib_async` 2.2.0. The bot crashes with version 3.1.
- `README.md`: updated setup and commands, removed a picture that is not included.

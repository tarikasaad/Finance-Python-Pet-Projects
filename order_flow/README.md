# Order flow absorption bot for Interactive Brokers

Reads who is trading in a hurry, buyers or sellers, and looks for absorption: one side pushes hard and the price refuses to move. When the price turns, it trades 1 Micro E-mini S&P 500 future (MES) against that push. Paper accounts only.

> [!WARNING]
> **These rules lost money in the 60 day test below.** The code is here so you can see how order flow works and check the test yourself. It has only run on an Interactive Brokers paper account, where fills are simulated. Research and education only, not investment advice. Futures can lose more than the money in the account.

## The idea

A limit order waits at a price. A market order takes whatever is there now. Price moves when market orders use up the limit orders at a level.

| Word | Meaning |
|---|---|
| Footprint | contracts sold and bought with market orders, at each price inside a candle |
| Delta | aggressive buys minus aggressive sells |
| Cumulative delta | delta added up through the day |
| Absorption | delta keeps pushing one way and price stops following it |

## The rules

| Step | What the bot needs |
|---|---|
| 1. Pressure | a 1 minute delta beyond 2 standard deviations of the last 60 minutes, with price almost still, at the 30 minute low (heavy selling) or high (heavy buying) |
| 2. Confirmation | within 3 minutes, price passes the other side of that minute and the last 60 seconds of delta have turned |
| 3. Trade | 1 MES, stop 1.25 points past the level, target 2.67 times the risk, out after 20 minutes or at 15:55 New York |

Every entry has its stop and target resting at Interactive Brokers, so the position stays protected if the program stops.

## The test: 60 days of SPY trades, up to 24 December 2026

Rules were fixed before the first run. S&P points are SPY times 10, results are for 1 MES at $5 a point, costs are $2.50 a trade.

| Version | Trades | Won | Before costs | After costs |
|---|---|---|---|---|
| **Rules above** | 48 | 37.5% | ($157) | **($277)** |
| No confirmation | 104 | 27.9% | ($186) | ($446) |
| Wider stop, 2.5 points | 36 | 38.9% | ($154) | ($244) |
| Closer target, 1.5 times the risk | 48 | 39.6% | ($133) | ($253) |
| Any level, not only the low or high | 195 | 36.9% | ($368) | ($855) |

Random entries with the same stops and targets came out around zero, so the signal added nothing here.

**Read it with care:**
- 48 trades is a small sample.
- The tape does not say who was the aggressor. The side is estimated from the price change (tick rule).
- The test uses every US exchange. The live bot reads only IEX, about 4% of SPY volume, and its 1 minute delta has a correlation of just 0.23 with the full tape. A live run tests the machine, it does not confirm the backtest.

## The run in the video (29 December 2026, paper account)

It used `--demo`, looser settings chosen only because they trade more often.

| Trade | Entry | Exit | After commission |
|---|---|---|---|
| Long | 7,458.50 | 7,455.00, stop | ($18.72) |
| Long | 7,453.00 | 7,449.50, stop | ($18.72) |
| Short | 7,453.75 | 7,448.75, target | $23.78 |
| Short | 7,445.50 | 7,448.00, stop | ($13.72) |
| Short | 7,456.25 | 7,451.75, end of day | $21.28 |
| **Total** | | | **($6.10)** |

## Files

| File | What it does |
|---|---|
| `flow_core.py` | the rules, no broker. The same class runs the test, the replay and the live bot |
| `live_bot.py` | the live bot and its terminal |
| `flow_panel.py` | the order flow dashboard: price, cumulative delta, footprint, largest trades |
| `spy_trades.py` | downloads SPY trades from Alpaca and saves them as 1 second bars |
| `backtest.py` | the 60 day test, its variations and the random entries |
| `replay.py` | one day minute by minute, with the reason each push was ignored |
| `iex_check.py`, `demo_freq.py` | how the live feed compares with the full tape, how often looser settings trade |
| `test_offline.py` | made up sessions with a known answer |

`ib_helpers.py` holds the connection to Interactive Brokers. No market data is included, `spy_trades.py` downloads it with your own keys.

## Run

Needs TWS on a **paper** account with the API enabled, port 7497. Run everything from inside this folder:

```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Then copy `.env.example` to `.env` in this folder and add the keys of a free Alpaca account, used only to read SPY trades.

```
.venv/bin/python test_offline.py                          # the rules on made up sessions, no keys, no TWS
.venv/bin/python spy_trades.py 60 --end 2026-12-24        # download the 60 days of the test
.venv/bin/python backtest.py                              # the table above
.venv/bin/python replay.py 2026-12-09 15:15 15:35         # the Fed day, and why the bot did not trade it
.venv/bin/python live_bot.py                              # watch only, no orders
.venv/bin/python live_bot.py --paper                      # orders on the paper account
.venv/bin/python live_bot.py --paper --demo               # looser settings, about 6 trades a day
.venv/bin/python flow_panel.py                            # the dashboard, next to the bot
```

## License

MIT

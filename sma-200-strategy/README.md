# 200-day moving average strategy

**Rule:** use a 200-day moving average with a 10% band above and below it. Enter
long after two consecutive closes between the average and 10% above it. Enter
short after two consecutive closes between 10% below the average and the average.
Exit to cash when the price reaches the opposite band. Each day's signal is used
for the next day's return.

Both the strategy and buy-and-hold comparison start with a $100,000 balance.
The program reports each portfolio's ending balance, P&L, annualized volatility,
and maximum drawdown, and saves a chart comparing their balances over time.

## Run it

From the main repo folder (Mac):

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r sma-200-strategy/requirements.txt
.venv/bin/python sma-200-strategy/strategy.py
```

It prints the results and saves `chart.png`. The settings are at the top of `strategy.py`.

## Limits

- Tests only one ticker, on past data.
- Cash earns 0%.
- Assumes trades execute at the next day's close-to-close return after a signal.
- Ignores taxes. Trading cost is a flat 0.05% per buy or sell.
- Short positions are modeled as the inverse of the ticker's daily return;
  borrowing costs, margin requirements, and short-sale constraints are not modeled.
- A learning project, not investment advice.

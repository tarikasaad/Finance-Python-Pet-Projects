"200 day moving average strategy"


import pandas as pd
import numpy as np 
import yfinance as yf
import matplotlib.pyplot as plt

##### importing the data
END = '2023-01-01'
START = '2020-01-01'
TICKR = "AAPL"
df = yf.download(TICKR, start=START, end=END, multi_level_index=False)

#### calculating the Simple Moving Average (SMA)
time_frame_SMA = 200
df['SMA'] = df['Close'].rolling(window=time_frame_SMA).mean()

plot = df[['Close', 'SMA']].plot(figsize=(12, 8), title=TICKR + " Closing Price and " + str(time_frame_SMA) + " day SMA", fontsize=14)

#now i want to create the benchmark portfolio that would invest from the
#first day of the moving averagea

first_SMA_entry = df["SMA"].first_valid_index() #first day with an SMA value (the 200th trading day)
df["Benchmark_pct_change"] = df.loc[first_SMA_entry:, "Close"].pct_change().fillna(0) #0 on the entry day
df["Benchmark_returns"] = (1 + df["Benchmark_pct_change"]).cumprod() - 1 #compounded returns

plt.figure(figsize=(12, 8)) #new figure, otherwise this Series is drawn onto the price chart
plot = df.loc[first_SMA_entry:, "Benchmark_returns"].plot(title=TICKR + " Benchmark Portfolio Returns", fontsize=14)
plt.show()

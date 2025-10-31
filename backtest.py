import yfinance as yf
import pandas as pd
import matplotlib.pyplot as plt



# --- Sprint 1: The Core Backtester ---

# 1. DATA ACQUISITION
# Fetch historical data for Reliance Industries for the last 2 years
ticker = 'RELIANCE.NS'
data = yf.download(ticker, start='2023-10-01', end='2025-10-01', interval='1d')

# 2. STRATEGY LOGIC
# Define short and long moving average windows
short_window = 50
long_window = 200

# Calculate SMAs
data['SMA50'] = data['Close'].rolling(window=short_window, min_periods=1).mean()
data['SMA200'] = data['Close'].rolling(window=long_window, min_periods=1).mean()

# 3. SIGNAL GENERATION
# Create a 'Signal' column: 1 for Buy, -1 for Sell
data['Signal'] = 0
# The signal is triggered on the day AFTER the crossover
data.loc[data['SMA50'] > data['SMA200'], 'Signal'] = 1
data.loc[data['SMA50'] < data['SMA200'], 'Signal'] = -1

# Generate trading orders based on signal changes
data['Position'] = data['Signal'].diff()
# Position = 2 means buy (from -1 to 1)
# Position = -2 means sell (from 1 to -1)

# 4. PERFORMANCE CALCULATION
initial_capital = 100000.0
# Create a portfolio dataframe
portfolio = pd.DataFrame(index=data.index).fillna(0.0)
portfolio['holdings'] = (data['Position'].abs() * data['Close']).cumsum()
portfolio['cash'] = initial_capital - (data['Position'] * data['Close']).cumsum()
portfolio['total'] = portfolio['cash'] + portfolio['holdings']
portfolio['returns'] = portfolio['total'].pct_change()

# 5. REPORTING & VISUALIZATION
print(f"--- Backtest Results for {ticker} ---")
print(f"Initial Portfolio Value: ₹{initial_capital:,.2f}")
print(f"Final Portfolio Value:   ₹{portfolio['total'][-1]:,.2f}")

# Plotting the results
fig = plt.figure(figsize=(12, 8))
ax1 = fig.add_subplot(111, ylabel='Price in ₹')

# Plot close price and SMAs
data['Close'].plot(ax=ax1, color='black', lw=1.5, label='Close Price')
data['SMA50'].plot(ax=ax1, color='orange', lw=1.5, label='50-Day SMA')
data['SMA200'].plot(ax=ax1, color='blue', lw=1.5, label='200-Day SMA')

# Plot buy signals
ax1.plot(data.loc[data.Position == 2.0].index,
         data.SMA50[data.Position == 2.0],
         '^', markersize=10, color='g', label='Buy Signal')

# Plot sell signals
ax1.plot(data.loc[data.Position == -2.0].index,
         data.SMA50[data.Position == -2.0],
         'v', markersize=10, color='r', label='Sell Signal')

plt.title(f'SMA Crossover Strategy - {ticker}')
plt.legend()
plt.show()
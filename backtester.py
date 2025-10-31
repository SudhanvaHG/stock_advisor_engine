# backend/backtester.py
import pandas as pd
import yfinance as yf

def run_sma_crossover_backtest(ticker, start_date, end_date, short_window, long_window):
    # Fetch data
    data = yf.download(ticker, start=start_date, end=end_date)
    if data.empty:
        return {"error": "No data found for the given symbol and date range."}

    # Strategy Logic
    data['SMA_short'] = data['Close'].rolling(window=short_window).mean()
    data['SMA_long'] = data['Close'].rolling(window=long_window).mean()
    data['signal'] = 0
    data.loc[data['SMA_short'] > data['SMA_long'], 'signal'] = 1
    data.loc[data['SMA_short'] < data['SMA_long'], 'signal'] = -1
    data['position'] = data['signal'].diff()

    # Performance Calculation
    initial_capital = 100000.0
    positions = pd.DataFrame(index=data.index).fillna(0.0)
    portfolio = pd.DataFrame(index=data.index).fillna(0.0)

    # This is a simplified backtest loop for demonstration
    # A real one would be more complex
    portfolio['holdings'] = (data['position'].abs() * data['Close']).cumsum()
    portfolio['cash'] = initial_capital - (data['position'] * data['Close']).cumsum()
    portfolio['total'] = portfolio['cash'] + portfolio['holdings']
    portfolio['returns'] = portfolio['total'].pct_change()

    # Prepare results
    final_value = portfolio['total'].iloc[-1]
    pnl = final_value - initial_capital

    # Extract trades for the ledger
    trades = data[data['position'] != 0].copy()
    trades = trades[['position', 'Close']]

    return {
        "initial_capital": initial_capital,
        "final_value": final_value,
        "pnl": pnl,
        "equity_curve": portfolio[['total']].reset_index().to_dict('records'),
        "trades": trades.reset_index().to_dict('records')
    }
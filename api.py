from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import pandas as pd
import json
import yfinance as yf
from pydantic import BaseModel
from backtester import run_sma_crossover_backtest
import traceback

# --- FastAPI App Initialization ---
app = FastAPI()

# --- CORS Middleware ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Pre-load and Clean Instrument Data ---
try:
    instrument_df = pd.read_json("instruments.json")
    nse_stocks = instrument_df[
        (instrument_df['exch_seg'] == 'NSE') &
        (instrument_df['symbol'].str.endswith('-EQ', na=False))
    ]
except FileNotFoundError:
    print("FATAL ERROR: instruments.json not found.")
    nse_stocks = pd.DataFrame()

# --- API Endpoints ---

@app.get("/")
def read_root():
    return {"message": "Welcome to the Trading Bot API"}

@app.get("/api/instruments")
def get_instrument_list():
    if nse_stocks.empty:
        return []
    symbols = nse_stocks[['name', 'symbol']].rename(columns={'name': 'label'})
    return symbols.to_dict('records')

@app.get("/api/historical-data/{ticker}")
def get_historical_data(ticker: str, period: str = "1y", interval: str = "1d"):
    """
    Fetches historical data with conditional timezone conversion to IST.
    """
    try:
        yf_ticker = f"{ticker.replace('-EQ', '')}.NS"
        print(f"Fetching data for {yf_ticker} with period={period} and interval={interval}")

        data = yf.download(yf_ticker, period=period, interval=interval, progress=False)

        if not isinstance(data, pd.DataFrame) or data.empty:
            print(f"Warning: No valid data returned for {yf_ticker}.")
            return []

        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)
            
        data.reset_index(inplace=True)
        
        timestamp_col_name = 'Datetime' if 'Datetime' in data.columns else 'Date'
        data.rename(columns={timestamp_col_name: 'timestamp'}, inplace=True)

        required_cols = ['timestamp', 'Open', 'High', 'Low', 'Close']
        if not all(col in data.columns for col in required_cols):
             print(f"Error: Missing required columns for {yf_ticker}.")
             return []
        
        clean_data = data[required_cols].copy()
        clean_data['timestamp'] = pd.to_datetime(clean_data['timestamp'])

        # Conditionally apply timezone conversion only if the data is timezone-aware (intraday)
        if clean_data['timestamp'].dt.tz is not None:
            clean_data['timestamp'] = clean_data['timestamp'].dt.tz_convert('Asia/Kolkata')
        
        # Format the timestamp string based on the interval
        if interval in ["1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h"]:
             clean_data['time'] = clean_data['timestamp'].dt.strftime('%Y-%m-%d %H:%M:%S')
        else: # Daily data
             clean_data['time'] = clean_data['timestamp'].dt.strftime('%Y-%m-%d')
        
        clean_data.rename(columns={'Open': 'open', 'High': 'high', 'Low': 'low', 'Close': 'close'}, inplace=True)
        clean_data = clean_data[['time', 'open', 'high', 'low', 'close']]
        
        return clean_data.to_dict('records')

    except Exception as e:
        print(f"CRITICAL ERROR in get_historical_data for {ticker}: {e}")
        traceback.print_exc()
        return []
    
@app.get("/api/stock-details/{ticker}")
def get_stock_details(ticker: str):
    try:
        yf_ticker_str = f"{ticker.replace('-EQ', '')}.NS"
        stock = yf.Ticker(yf_ticker_str)
        info = stock.info
        if not info or 'regularMarketPrice' not in info or info['regularMarketPrice'] is None:
             return {"error": f"Could not fetch valid details for {ticker}."}
        details = {
            "longName": info.get('longName', 'N/A'), "symbol": info.get('symbol', 'N/A'),
            "currentPrice": info.get('currentPrice', info.get('regularMarketPrice', 'N/A')),
            "previousClose": info.get('previousClose', 'N/A'), "open": info.get('open', 'N/A'),
            "dayHigh": info.get('dayHigh', 'N/A'), "dayLow": info.get('dayLow', 'N/A'),
            "fiftyTwoWeekHigh": info.get('fiftyTwoWeekHigh', 'N/A'), "fiftyTwoWeekLow": info.get('fiftyTwoWeekLow', 'N/A'),
            "volume": info.get('volume', 'N/A'), "marketCap": info.get('marketCap', 'N/A'),
        }
        return details
    except Exception as e:
        print(f"CRITICAL ERROR in get_stock_details for {ticker}: {e}")
        return {"error": f"An unexpected error occurred while fetching details for {ticker}."}

@app.get("/api/fundamentals/{ticker}")
def get_fundamentals(ticker: str):
    """
    Fetches and calculates key financial ratios with improved robustness and error handling.
    """
    try:
        yf_ticker_str = f"{ticker.replace('-EQ', '')}.NS"
        stock = yf.Ticker(yf_ticker_str)
        
        info = stock.info
        financials = stock.quarterly_financials
        balance_sheet = stock.quarterly_balance_sheet
        
        if financials.empty or balance_sheet.empty:
            return {"error": "Financial statements not available for this stock."}

        latest_financials = financials.iloc[:, 0]
        latest_balance_sheet = balance_sheet.iloc[:, 0]

        pe_ratio = info.get('trailingPE')
        pb_ratio = info.get('priceToBook')

        market_cap = info.get('marketCap')
        total_debt = latest_balance_sheet.get('Total Debt')
        cash = latest_balance_sheet.get('Cash And Cash Equivalents')
        
        ev = None
        if all(isinstance(v, (int, float)) for v in [market_cap, total_debt, cash]):
            ev = market_cap + total_debt - cash

        ebit = latest_financials.get('EBIT')
        ebitda = None
        depreciation = latest_financials.get('Depreciation And Amortization')
        if all(isinstance(v, (int, float)) for v in [ebit, depreciation]):
            ebitda = ebit + depreciation

        sales = latest_financials.get('Total Revenue')
        net_income = latest_financials.get('Net Income')
        shareholders_equity = latest_balance_sheet.get("Total Stockholders' Equity")

        total_assets = latest_balance_sheet.get('Total Assets')
        current_liabilities = latest_balance_sheet.get('Current Liabilities')
        
        capital_employed = None
        if all(isinstance(v, (int, float)) for v in [total_assets, current_liabilities]):
            capital_employed = total_assets - current_liabilities

        def format_ratio(value, is_percent=False):
            if isinstance(value, (int, float)):
                return f"{value:.2%}" if is_percent else f"{value:.2f}"
            return "N/A"

        return {
            "peRatio": format_ratio(pe_ratio), "pbRatio": format_ratio(pb_ratio),
            "evToEbit": format_ratio(ev / ebit if ev and ebit and ebit != 0 else None),
            "evToEbitda": format_ratio(ev / ebitda if ev and ebitda and ebitda != 0 else None),
            "evToSales": format_ratio(ev / sales if ev and sales and sales != 0 else None),
            "evToCapitalEmployed": format_ratio(ev / capital_employed if ev and capital_employed and capital_employed != 0 else None),
            "roce": format_ratio(ebit / capital_employed if ebit and capital_employed and capital_employed != 0 else None, is_percent=True),
            "roe": format_ratio(net_income / shareholders_equity if net_income and shareholders_equity and shareholders_equity != 0 else None, is_percent=True),
        }
    except Exception as e:
        print(f"CRITICAL ERROR in get_fundamentals for {ticker}: {e}")
        traceback.print_exc()
        return {"error": f"Could not fetch fundamental data for {ticker}."}

@app.get("/api/shareholding/{ticker}")
def get_shareholding(ticker: str):
    """MOCK ENDPOINT: Returns static shareholding data."""
    mock_data = {
        "Jun 2025": {"Promoters": 45.1, "FII": 15.2, "DII": 12.5, "Public": 27.2},
        "Mar 2025": {"Promoters": 45.5, "FII": 14.8, "DII": 12.1, "Public": 27.6},
        "Dec 2024": {"Promoters": 46.0, "FII": 13.1, "DII": 11.5, "Public": 29.4},
        "Sep 2024": {"Promoters": 46.2, "FII": 12.5, "DII": 11.1, "Public": 30.2},
    }
    return mock_data

@app.get("/api/status")
def get_status():
    try:
        with open("state.json", 'r') as f: return json.load(f)
    except FileNotFoundError: return {"in_position": False, "error": "State file not found."}

@app.get("/api/trades")
def get_trades():
    try:
        df = pd.read_csv("trades.csv"); return df.to_dict('records')
    except FileNotFoundError: return []

@app.get("/api/logs")
def get_logs():
    try:
        with open("trading.log", "r") as f: lines = f.readlines()
        return {"logs": lines[-50:]}
    except FileNotFoundError: return {"logs": ["Log file not found."]}

class BacktestRequest(BaseModel):
    ticker: str; start_date: str; end_date: str; short_window: int; long_window: int

@app.post("/api/backtest")
def run_backtest(request: BacktestRequest):
    return run_sma_crossover_backtest(
        request.ticker, request.start_date, request.end_date,
        request.short_window, long_window
    )

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
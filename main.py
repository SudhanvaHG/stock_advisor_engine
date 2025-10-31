# main.py
import yfinance as yf
import pandas as pd
import json
import time
import logging
import configparser
from datetime import datetime

import angel_one_broker as broker

# --- Setup ---
logging.basicConfig(
    filename='trading.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
config = configparser.ConfigParser()
config.read('config.ini')

# --- CONFIG PARAMETERS ---
TICKER_YF = config['STRATEGY']['ticker_yf']
TICKER_ANGEL = config['STRATEGY']['ticker_angel']
SHORT_WINDOW = int(config['STRATEGY']['short_window'])
LONG_WINDOW = int(config['STRATEGY']['long_window'])
CAPITAL = float(config['RISK']['capital_allocation'])
RISK_PER_TRADE = float(config['RISK']['risk_per_trade_percent']) / 100
SL_PERCENT = float(config['RISK']['stop_loss_percent']) / 100
TP_PERCENT = float(config['RISK']['take_profit_percent']) / 100
INSTRUMENT_FILE = config['APP']['instrument_file']
STATE_FILE = config['APP']['state_file']
LEDGER_FILE = config['APP']['trade_ledger_file']

# --- State Management ---
def load_state():
    """Loads the bot's current state from a file."""
    try:
        with open(STATE_FILE, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        # Default state if file doesn't exist or is empty
        return {"in_position": False, "entry_price": 0, "stop_loss": 0, "take_profit": 0, "quantity": 0, "trade_id": None}

def save_state(state):
    """Saves the bot's current state to a file."""
    with open(STATE_FILE, 'w') as f:
        json.dump(state, f, indent=4)

# --- Trade Ledger ---
def record_trade(state, exit_price, exit_reason):
    """Records the details of a completed trade to the ledger."""
    try:
        entry_price = state['entry_price']
        quantity = state['quantity']
        pnl = (exit_price - entry_price) * quantity
        # Simple charge estimation (customize as needed)
        charges = 0.001 * (entry_price + exit_price) * quantity
        net_pnl = pnl - charges
        
        with open(LEDGER_FILE, 'a') as f:
            if f.tell() == 0: # Write header if file is new
                f.write("EntryTime,ExitTime,Symbol,EntryPrice,ExitPrice,Quantity,ExitReason,NetPNL\n")
            f.write(
                f"{state['entry_time']},{datetime.now().isoformat()},{TICKER_ANGEL},"
                f"{entry_price:.2f},{exit_price:.2f},{quantity},{exit_reason},{net_pnl:.2f}\n"
            )
        logging.info(f"TRADE RECORDED: Exited at {exit_price:.2f}. Reason: {exit_reason}. Net P&L: {net_pnl:.2f}")
    except Exception as e:
        logging.error(f"Failed to record trade: {e}")

# --- Core Functions ---
# main.py

def get_instrument_details(stock_name):
    """Finds the token and trading symbol for a stock with detailed logging."""
    logging.info(f"Searching for '{stock_name}' in '{INSTRUMENT_FILE}'...")
    try:
        with open(INSTRUMENT_FILE, 'r') as f:
            instruments = json.load(f)
        
        if not instruments:
            logging.error(f"Instrument file '{INSTRUMENT_FILE}' is empty or invalid.")
            return None, None
            
        for instrument in instruments:
            if instrument.get('name') == stock_name and instrument.get('exch_seg') == 'NSE':
                # --- THIS IS THE CORRECTED LINE ---
                token = instrument.get('token') # Changed from 'symboltoken' to 'token'
                symbol = instrument.get('symbol')
                logging.info(f"SUCCESS: Found instrument. Token: {token}, Symbol: {symbol}")
                return token, symbol
                
        logging.error(f"FAILURE: Instrument '{stock_name}' with exchange 'NSE' not found in the file.")
        return None, None
        
    except FileNotFoundError:
        logging.error(f"CRITICAL FAILURE: Instrument file not found at '{INSTRUMENT_FILE}'")
        return None, None
    except Exception as e:
        logging.error(f"CRITICAL FAILURE: An error occurred while reading instrument file: {e}")
        return None, None
    


def check_strategy_and_trade():
    """The main trading logic loop."""
    logging.info("--- Starting new strategy check ---")
    state = load_state()
    token, symbol = get_instrument_details(TICKER_ANGEL)
    if not token:
        return

    # --- 1. RISK MANAGEMENT: Check existing position first ---
    if state["in_position"]:
        ltp = broker.get_ltp(symbol, token)
        if not ltp:
            logging.warning("Could not get LTP for risk check. Skipping.")
            return

        logging.info(f"In position. LTP: {ltp:.2f}, SL: {state['stop_loss']:.2f}, TP: {state['take_profit']:.2f}")

        # Check for Stop-Loss or Take-Profit
        exit_reason = None
        if ltp <= state['stop_loss']:
            exit_reason = "STOP_LOSS"
        elif ltp >= state['take_profit']:
            exit_reason = "TAKE_PROFIT"
        
        if exit_reason:
            logging.info(f"Exit signal! Reason: {exit_reason}. Placing SELL order.")
            # UNCOMMENT FOR LIVE TRADING
            # broker.place_order(symbol, token, state['quantity'], "SELL")
            record_trade(state, ltp, exit_reason)
            save_state({"in_position": False}) # Reset state
            return # End this cycle

    # --- 2. STRATEGY SIGNAL: Look for new entry ---
    data = yf.download(TICKER_YF, period='1y', interval='1d')
    if data.empty:
        logging.error("Could not fetch market data.")
        return

    data['SMA50'] = data['Close'].rolling(window=SHORT_WINDOW).mean()
    data['SMA200'] = data['Close'].rolling(window=LONG_WINDOW).mean()
    
    sma50 = data['SMA50'].iloc[-2]
    sma200 = data['SMA200'].iloc[-2]

    # Buy Signal: SMA50 crosses above SMA200 and we are not in a position
    if sma50 > sma200 and not state["in_position"]:
        entry_price = broker.get_ltp(symbol, token)
        if not entry_price:
            logging.error("BUY signal, but could not get LTP for entry.")
            return

        # Calculate position size and risk
        sl_price = entry_price * (1 - SL_PERCENT)
        tp_price = entry_price * (1 + TP_PERCENT)
        risk_per_share = entry_price - sl_price
        quantity = (CAPITAL * RISK_PER_TRADE) / risk_per_share
        
        logging.info(f"BUY SIGNAL. Entry: {entry_price:.2f}, SL: {sl_price:.2f}, Qty: {int(quantity)}")
        
        # UNCOMMENT FOR LIVE TRADING
        # order_id = broker.place_order(symbol, token, int(quantity), "BUY")
        order_id = f"mock_{int(time.time())}" # Mock order ID for testing

        if order_id:
            new_state = {
                "in_position": True,
                "entry_price": entry_price,
                "stop_loss": sl_price,
                "take_profit": tp_price,
                "quantity": int(quantity),
                "trade_id": order_id,
                "entry_time": datetime.now().isoformat()
            }
            save_state(new_state)

    # Sell Signal (to exit position, not for shorting in this version)
    elif sma50 < sma200 and state["in_position"]:
        exit_price = broker.get_ltp(symbol, token)
        if not exit_price:
            logging.error("SELL signal, but could not get LTP for exit.")
            return
        
        logging.info(f"STRATEGY SELL SIGNAL. Exiting position at {exit_price:.2f}")
        # UNCOMMENT FOR LIVE TRADING
        # broker.place_order(symbol, token, state['quantity'], "SELL")
        record_trade(state, exit_price, "STRATEGY_SIGNAL")
        save_state({"in_position": False})
    
    else:
        logging.info(f"No new signal. Holding current state (In Position: {state['in_position']}).")

# --- Main Execution Loop ---
if __name__ == '__main__':
    logging.info("==============================================")
    logging.info("           Starting Trading Bot               ")
    logging.info("==============================================")
    
    if broker.connect_to_broker():
        while True:
            # You can schedule this part based on market hours
            check_strategy_and_trade()
            logging.info("Cycle complete. Sleeping for 24 hours.")
            time.sleep(24 * 60 * 60) # Run once a day
    else:
        logging.critical("Could not connect to broker. Bot will not start.")
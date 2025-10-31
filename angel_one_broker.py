# angel_one_broker.py
from SmartApi import SmartConnect
import pyotp
import logging
import configparser

# --- Load Config ---
config = configparser.ConfigParser()
config.read('config.ini')

API_KEY = config['ANGEL_ONE']['api_key']
CLIENT_ID = config['ANGEL_ONE']['client_id']
PASSWORD = config['ANGEL_ONE']['password']
TOTP_SECRET = config['ANGEL_ONE']['totp_secret']

obj = None

def connect_to_broker():
    """Establishes connection with Angel One and returns the connection object."""
    global obj
    try:
        obj = SmartConnect(api_key=API_KEY)
        totp = pyotp.TOTP(TOTP_SECRET).now()
        data = obj.generateSession(CLIENT_ID, PASSWORD, totp)

        if data['status'] and data['data']['jwtToken']:
            logging.info("Broker session generated successfully!")
            return obj
        else:
            logging.error(f"Broker session generation failed: {data['message']}")
            return None
    except Exception as e:
        logging.error(f"Broker authentication failed: {e}")
        return None

def get_ltp(trading_symbol, token):
    """Fetches the Last Traded Price for a given instrument."""
    if not obj:
        logging.warning("Not connected to broker. Cannot fetch LTP.")
        return None
    try:
        ltp_data = obj.ltpData("NSE", trading_symbol, token)
        if ltp_data['status']:
            return ltp_data['data']['ltp']
        else:
            logging.error(f"Could not fetch LTP: {ltp_data.get('message', 'Unknown error')}")
            return None
    except Exception as e:
        logging.error(f"Error fetching LTP: {e}")
        return None

def place_order(symbol, token, quantity, direction):
    """Places a market order."""
    if not obj:
        logging.error("Cannot place order, not connected to broker.")
        return None
    try:
        order_params = {
            "variety": "NORMAL",
            "tradingsymbol": symbol,
            "symboltoken": token,
            "transactiontype": direction, # "BUY" or "SELL"
            "ordertype": "MARKET",
            "producttype": "DELIVERY",
            "duration": "DAY",
            "exchange": "NSE",
            "quantity": int(quantity)
        }
        order_id = obj.placeOrder(order_params)
        logging.info(f"Order placed successfully. Details: {order_params}. Order ID: {order_id}")
        return order_id
    except Exception as e:
        logging.error(f"Order placement failed for {symbol}: {e}")
        return None
# debug_symbol.py
import json

# --- CONFIGURATION ---
SEARCH_TERM = "RELIANCE"  # The term we are looking for
INSTRUMENT_FILE = 'instruments.json'

def find_instrument_details():
    """
    Searches the instrument file for a given term and prints matching entries.
    """
    found_instruments = []
    try:
        with open(INSTRUMENT_FILE, 'r') as f:
            instruments = json.load(f)
        
        # Loop through every instrument in the file
        for instrument in instruments:
            # Check if the search term is in the name or symbol (case-insensitive)
            name = instrument.get('name', '').upper()
            tradingsymbol = instrument.get('tradingsymbol', '').upper()
            
            if SEARCH_TERM in name or SEARCH_TERM in tradingsymbol:
                found_instruments.append(instrument)

    except FileNotFoundError:
        print(f"Error: The file '{INSTRUMENT_FILE}' was not found.")
        return
    except json.JSONDecodeError:
        print(f"Error: The file '{INSTRUMENT_FILE}' is not a valid JSON file.")
        return
    
    if not found_instruments:
        print(f"No instruments found containing the term '{SEARCH_TERM}'.")
    else:
        print(f"--- Found {len(found_instruments)} instruments matching '{SEARCH_TERM}' ---")
        for item in found_instruments:
            print(
                f"  Name: {item.get('name')}, "
                f"Trading Symbol: '{item.get('tradingsymbol')}', "
                f"Exchange: '{item.get('exch_seg')}', "
                f"Token: {item.get('token')}"
            )
        print("\nLook for the entry where Exchange is 'NSE' and it's not a future/option.")

if __name__ == '__main__':
    find_instrument_details()
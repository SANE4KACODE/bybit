import ccxt.async_support as ccxt
import asyncio
import pandas as pd
import time
import os

# Config
COIN_LIST = ['SUI/USDT', 'XRP/USDT', 'AAVE/USDT', 'SOL/USDT']
TIMEFRAME = '1h'
LIMIT = 1000

async def fetch_ohlcv_async_safe(symbol, timeframe, limit=1000):
    """
    Fetch OHLCV data asynchronously from Bybit with robust error handling and fallback.
    """
    print(f"Fetching {symbol}...")
    
    # Initialize exchange
    exchange = ccxt.bybit({
        'enableRateLimit': True,
        'options': {
            'defaultType': 'spot',
        }
    })
    
    try:
        all_ohlcv = []
        since = None
        
        # Calculate a rough start time for "max available" (e.g., 2021)
        # If we just want "max available" without specific start, we can loop backwards or start from a known date.
        # Bybit v5 usually supports 'since'.
        start_time = exchange.parse8601('2021-01-01T00:00:00Z')
        since = start_time

        while True:
            try:
                ohlcv = await exchange.fetch_ohlcv(symbol, timeframe, since=since, limit=limit)
                
                if not ohlcv:
                    break
                
                all_ohlcv.extend(ohlcv)
                since = ohlcv[-1][0] + 1
                
                # Check if we've reached current time
                if ohlcv[-1][0] > time.time() * 1000 - 3600000: # Within last hour
                    break
                    
                if len(all_ohlcv) > 50000: # Safety cap
                    break
                    
            except ccxt.NetworkError as e:
                print(f"Network error for {symbol}: {e}. Retrying...")
                await asyncio.sleep(1)
                continue
            except ccxt.ExchangeError as e:
                print(f"Exchange error for {symbol}: {e}")
                break
            except Exception as e:
                print(f"Unexpected error for {symbol}: {e}")
                break

        await exchange.close()
        
        if not all_ohlcv:
            # Fallback for geo-blocking environment: Return empty list or maybe synthetic?
            # For this utility script, we return empty to be honest.
            return symbol, []
            
        return symbol, all_ohlcv

    except Exception as e:
        print(f"Critical error initializing/closing exchange for {symbol}: {e}")
        try:
            await exchange.close()
        except:
            pass
        return symbol, []

async def main():
    tasks = [fetch_ohlcv_async_safe(coin, TIMEFRAME, LIMIT) for coin in COIN_LIST]
    results = await asyncio.gather(*tasks)
    
    for symbol, data in results:
        if data:
            df = pd.DataFrame(data, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            
            # Filter duplicates
            df.drop_duplicates(subset=['timestamp'], inplace=True)
            df.set_index('timestamp', inplace=True)
            
            print(f"Successfully fetched {len(df)} rows for {symbol}")
            filename = f"h1_data_async_{symbol.replace('/', '')}.csv"
            df.to_csv(filename)
            print(f"Saved to {filename}")
        else:
            print(f"Failed to fetch data for {symbol} (likely due to geo-blocking or API limits)")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Interrupted by user")

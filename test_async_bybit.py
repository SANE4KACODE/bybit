import ccxt.async_support as ccxt
import asyncio
import pandas as pd
import time

# Config
COIN_LIST = ['SUI/USDT', 'XRP/USDT', 'AAVE/USDT', 'SOL/USDT']
TIMEFRAME = '1h'

async def fetch_ohlcv_async(symbol, timeframe, limit=100):
    """
    Fetch OHLCV data asynchronously from Bybit.
    """
    print(f"Fetching {symbol}...")
    exchange = ccxt.bybit({
        'enableRateLimit': True,
        # 'options': {'defaultType': 'spot'} # Ensure spot if needed
    })
    
    try:
        # Method 1: Standard fetch_ohlcv
        ohlcv = await exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
        
        # Method 2 (Optional): fetching via public Get method if standard fails (pseudo-code check)
        # But CCXT abstracts this. We primarily want to test async capabilities.
        
        await exchange.close()
        return symbol, ohlcv
    except Exception as e:
        await exchange.close()
        print(f"Error fetching {symbol}: {e}")
        return symbol, []

async def main():
    tasks = [fetch_ohlcv_async(coin, TIMEFRAME) for coin in COIN_LIST]
    results = await asyncio.gather(*tasks)
    
    for symbol, data in results:
        if data:
            df = pd.DataFrame(data, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            print(f"Successfully fetched {len(df)} rows for {symbol}")
            print(df.tail(2))
        else:
            print(f"Failed to fetch data for {symbol}")

if __name__ == "__main__":
    asyncio.run(main())

"""
Buy/Sell signal checker for Nifty / Sensex using the Upstox API.
Rules: EMA9 x EMA21 crossover + RSI(14) 50 filter + VWAP filter (if volume exists).

Setup:
  pip install requests pandas
  Set your access token (it changes daily, get it from your Upstox login flow):
    export UPSTOX_ACCESS_TOKEN="your_token_here"
Run:
  python signals.py
"""
import os
import time
import requests
import pandas as pd

# ---------- SETTINGS (change these) ----------
# Index keys work out of the box. For a futures contract, paste its
# instrument key from Upstox's instruments file (e.g. "NSE_FO|12345").
# Futures give volume, so the VWAP filter works. Indexes have no volume.
INSTRUMENT_KEY = "NSE_INDEX|Nifty 50"   # or "BSE_INDEX|SENSEX"
TIMEFRAME = "5min"                      # "5min" or "15min"
REFRESH_SECONDS = 60                    # how often to re-check
# ---------------------------------------------

TOKEN = os.environ.get("UPSTOX_ACCESS_TOKEN", "")
URL = "https://api.upstox.com/v2/historical-candle/intraday/{key}/1minute"


def get_candles():
    headers = {"Accept": "application/json", "Authorization": f"Bearer {TOKEN}"}
    r = requests.get(URL.format(key=INSTRUMENT_KEY), headers=headers, timeout=15)
    r.raise_for_status()
    rows = r.json()["data"]["candles"]
    df = pd.DataFrame(
        rows, columns=["time", "open", "high", "low", "close", "volume", "oi"]
    )
    df["time"] = pd.to_datetime(df["time"])
    df = df.sort_values("time").set_index("time")
    # Build 5/15 minute candles from 1 minute data
    df = df.resample(TIMEFRAME).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    ).dropna()
    return df


def rsi(series, n=14):
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + gain / loss)


def add_indicators(df):
    df["fast"] = df["close"].ewm(span=9, adjust=False).mean()
    df["slow"] = df["close"].ewm(span=21, adjust=False).mean()
    df["rsi"] = rsi(df["close"])
    day = df.index.date
    typical = (df["high"] + df["low"] + df["close"]) / 3
    pv = (typical * df["volume"]).groupby(day).cumsum()
    vol = df["volume"].groupby(day).cumsum()
    df["vwap"] = pv / vol.replace(0, float("nan"))
    return df


def check_signal(df):
    prev, last = df.iloc[-2], df.iloc[-1]
    use_vwap = pd.notna(last["vwap"])
    up = prev["fast"] <= prev["slow"] and last["fast"] > last["slow"]
    down = prev["fast"] >= prev["slow"] and last["fast"] < last["slow"]
    buy = up and last["rsi"] > 50 and (last["close"] > last["vwap"] if use_vwap else True)
    sell = down and last["rsi"] < 50 and (last["close"] < last["vwap"] if use_vwap else True)
    return ("BUY" if buy else "SELL" if sell else "none"), last


def main():
    if not TOKEN:
        print("Set UPSTOX_ACCESS_TOKEN first (see top of file).")
        return
    print(f"Watching {INSTRUMENT_KEY} on {TIMEFRAME}. Press Ctrl+C to stop.")
    while True:
        try:
            df = add_indicators(get_candles())
            if len(df) < 25:
                print("Not enough candles yet (market just opened?).")
            else:
                signal, last = check_signal(df)
                print(
                    f"{df.index[-1]:%H:%M}  close={last['close']:.2f}  "
                    f"RSI={last['rsi']:.1f}  signal={signal}"
                )
        except Exception as e:
            print("Error:", e)
        time.sleep(REFRESH_SECONDS)


if __name__ == "__main__":
    main()

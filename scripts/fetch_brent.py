"""Download the last few days of Brent futures prices from Yahoo Finance and print them.

Usage:
    uv run python scripts/fetch_brent.py
    uv run python scripts/fetch_brent.py --days 10
"""

import argparse

import yfinance as yf

# BZ=F: front month NYMEX Brent last day financial future, settled on ICE Brent.
BRENT_TICKER = "BZ=F"


def fetch_brent(days: int):
    """Return a DataFrame of daily Brent prices (USD per barrel) over the last `days` calendar days."""
    prices = yf.download(BRENT_TICKER, period=f"{days}d", interval="1d", progress=False, auto_adjust=False)
    if prices.empty:
        raise RuntimeError(f"No data returned for {BRENT_TICKER}: check your internet connection or the ticker.")
    # yfinance returns two column levels (field, ticker) even for a single ticker: keep only the field.
    prices.columns = prices.columns.get_level_values(0)
    return prices[["Open", "High", "Low", "Close", "Volume"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=7, help="calendar days to download (default: 7)")
    args = parser.parse_args()

    prices = fetch_brent(args.days)
    prices["Change %"] = prices["Close"].pct_change() * 100

    print(f"Brent ({BRENT_TICKER}), USD per barrel, last {args.days} calendar days")
    print(prices.round(2).to_string())


if __name__ == "__main__":
    main()

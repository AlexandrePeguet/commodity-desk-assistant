"""Daily prices from Yahoo Finance through the unofficial `yfinance` library."""

import logging
from datetime import date

import pandas as pd
import yfinance as yf

from commodity_desk.contracts import contract_ticker
from commodity_desk.db import FUTURES_COLUMNS, PRICE_COLUMNS
from commodity_desk.instruments import Instrument


def fetch_daily(instrument: Instrument, start: date) -> pd.DataFrame:
    """Download daily OHLCV prices for one instrument from `start` to today, in the database format."""
    raw = yf.download(instrument.yahoo_ticker, start=start, interval="1d", progress=False, auto_adjust=False)
    if raw.empty:
        return pd.DataFrame(columns=PRICE_COLUMNS)

    # yfinance returns two column levels (field, ticker) even for a single ticker: keep only the field.
    raw.columns = raw.columns.get_level_values(0)
    prices = raw[["Open", "High", "Low", "Close", "Volume"]].rename(columns=str.lower)
    prices = prices.dropna(subset=["close"])

    prices.index.name = "date"
    prices = prices.reset_index()
    prices["date"] = pd.to_datetime(prices["date"]).dt.date
    prices["instrument"] = instrument.id
    prices["source"] = f"yahoo:{instrument.yahoo_ticker}"
    prices["ingested_at"] = pd.Timestamp.now(tz="UTC").tz_localize(None)
    return prices[PRICE_COLUMNS]


def fetch_contracts(instrument: Instrument, contract_months: list[date], start: date) -> pd.DataFrame:
    """Download daily prices of several contract months of one instrument, in the futures_prices format.

    Months that Yahoo does not list (expired, or too far out) are silently absent from the result.
    """
    tickers = {
        contract_ticker(instrument.contract_root, instrument.contract_exchange, month): month
        for month in contract_months
    }
    # Unknown tickers make yfinance log one error each: expected here, so keep the output readable.
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)
    raw = yf.download(list(tickers), start=start, interval="1d", progress=False, auto_adjust=False)
    if raw.empty:
        return pd.DataFrame(columns=FUTURES_COLUMNS)

    # Columns are (field, ticker): move the ticker level into the rows to get one row per (date, ticker).
    long = raw[["Open", "High", "Low", "Close", "Volume"]].stack(level=1, future_stack=True)
    long = long.rename(columns=str.lower).dropna(subset=["close"])
    long.index.names = ["date", "ticker"]
    long = long.reset_index()

    long["date"] = pd.to_datetime(long["date"]).dt.date
    long["contract_month"] = long["ticker"].map(tickers)
    long["instrument"] = instrument.id
    long["source"] = "yahoo:" + long["ticker"]
    long["ingested_at"] = pd.Timestamp.now(tz="UTC").tz_localize(None)
    return long[FUTURES_COLUMNS]

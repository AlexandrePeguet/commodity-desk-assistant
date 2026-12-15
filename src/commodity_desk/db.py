"""DuckDB storage for daily market prices.

Tables: `prices` (continuous front month series, one row per instrument and date), `futures_prices`
(every contract month), `eia_prices` (EIA spot and contract 1 to 4 series), `eia_stocks` (weekly
inventories), `rates` (FRED and ECB interest rates), `cot_positions` (CFTC positions). Writes are idempotent:
loading the same day twice replaces the row instead of duplicating it, so the daily jobs can safely
re-download the last few days.
"""

from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from commodity_desk.instruments import INSTRUMENTS
from commodity_desk.sources.cftc import COT_COLUMNS
from commodity_desk.sources.eia import EIA_SERIES
from commodity_desk.sources.rates import RATE_SERIES

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "market.duckdb"

PRICE_COLUMNS = ["instrument", "date", "open", "high", "low", "close", "volume", "source", "ingested_at"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS instruments (
    id           VARCHAR PRIMARY KEY,
    name         VARCHAR NOT NULL,
    yahoo_ticker VARCHAR,
    unit         VARCHAR NOT NULL,
    category     VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS prices (
    instrument  VARCHAR   NOT NULL,
    date        DATE      NOT NULL,
    open        DOUBLE,
    high        DOUBLE,
    low         DOUBLE,
    close       DOUBLE,
    volume      DOUBLE,
    source      VARCHAR   NOT NULL,
    ingested_at TIMESTAMP NOT NULL,
    PRIMARY KEY (instrument, date)
);

-- Every listed contract month, every day: one row per (instrument, contract_month, date).
-- The forward curve of a given day is all rows of that date, ordered by contract_month.
CREATE TABLE IF NOT EXISTS futures_prices (
    instrument     VARCHAR   NOT NULL,
    contract_month DATE      NOT NULL,  -- first day of the delivery month: BZG27 -> 2027-02-01
    date           DATE      NOT NULL,
    open           DOUBLE,
    high           DOUBLE,
    low            DOUBLE,
    close          DOUBLE,
    volume         DOUBLE,
    source         VARCHAR   NOT NULL,
    ingested_at    TIMESTAMP NOT NULL,
    PRIMARY KEY (instrument, contract_month, date)
);

-- EIA series: what each source key is (spot, contract N, or weekly stock), then its values.
CREATE TABLE IF NOT EXISTS eia_series (
    id       VARCHAR PRIMARY KEY,
    market   VARCHAR NOT NULL,
    kind     VARCHAR NOT NULL,  -- 'spot', 'future' or 'stock'
    contract INTEGER,           -- 1 = nearest delivery month, up to 4; NULL otherwise
    unit     VARCHAR NOT NULL,
    name     VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS eia_prices (  -- spot and futures prices, daily
    series_id   VARCHAR   NOT NULL,
    date        DATE      NOT NULL,
    value       DOUBLE    NOT NULL,
    ingested_at TIMESTAMP NOT NULL,
    PRIMARY KEY (series_id, date)
);

CREATE TABLE IF NOT EXISTS eia_stocks (  -- inventories, weekly (date = end of the week)
    series_id   VARCHAR   NOT NULL,
    date        DATE      NOT NULL,
    value       DOUBLE    NOT NULL,
    ingested_at TIMESTAMP NOT NULL,
    PRIMARY KEY (series_id, date)
);

-- Interest rates (FRED, ECB), in percent per year as published.
CREATE TABLE IF NOT EXISTS rate_series (
    id       VARCHAR PRIMARY KEY,
    source   VARCHAR NOT NULL,  -- 'fred' or 'ecb'
    currency VARCHAR NOT NULL,
    tenor    VARCHAR NOT NULL,  -- 'overnight', '3M', '1Y', '10Y' or 'policy'
    name     VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS rates (
    series_id   VARCHAR   NOT NULL,
    date        DATE      NOT NULL,
    value       DOUBLE    NOT NULL,
    ingested_at TIMESTAMP NOT NULL,
    PRIMARY KEY (series_id, date)
);

-- CFTC Commitments of Traders, disaggregated futures only: positions on Tuesday, in contracts.
CREATE TABLE IF NOT EXISTS cot_positions (
    market               VARCHAR NOT NULL,
    report_date          DATE    NOT NULL,
    open_interest        DOUBLE,
    producer_long        DOUBLE,
    producer_short       DOUBLE,
    swap_long            DOUBLE,
    swap_short           DOUBLE,
    swap_spread          DOUBLE,
    managed_money_long   DOUBLE,
    managed_money_short  DOUBLE,
    managed_money_spread DOUBLE,
    other_long           DOUBLE,
    other_short          DOUBLE,
    other_spread         DOUBLE,
    nonreportable_long   DOUBLE,
    nonreportable_short  DOUBLE,
    ingested_at          TIMESTAMP NOT NULL,
    PRIMARY KEY (market, report_date)
);
"""

FUTURES_COLUMNS = [
    "instrument", "contract_month", "date", "open", "high", "low", "close", "volume", "source", "ingested_at",
]


def connect(path: Path | str = DEFAULT_DB_PATH) -> duckdb.DuckDBPyConnection:
    """Open (or create) the database and make sure the tables exist."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    con.execute(SCHEMA)
    return con


def sync_instruments(con: duckdb.DuckDBPyConnection) -> None:
    """Copy the instrument list from the code into the database, so SQL queries can join on units."""
    rows = [(i.id, i.name, i.yahoo_ticker, i.unit, i.category) for i in INSTRUMENTS]
    con.executemany("INSERT OR REPLACE INTO instruments VALUES (?, ?, ?, ?, ?)", rows)


def upsert_prices(con: duckdb.DuckDBPyConnection, prices: pd.DataFrame) -> int:
    """Insert price rows, replacing any existing row with the same (instrument, date). Returns the row count."""
    if prices.empty:
        return 0
    new_prices = prices[PRICE_COLUMNS]
    con.register("new_prices", new_prices)
    try:
        con.execute(f"INSERT OR REPLACE INTO prices SELECT {', '.join(PRICE_COLUMNS)} FROM new_prices")
    finally:
        con.unregister("new_prices")
    return len(new_prices)


def upsert_futures(con: duckdb.DuckDBPyConnection, futures: pd.DataFrame) -> int:
    """Same as upsert_prices for individual contracts, keyed on (instrument, contract_month, date)."""
    if futures.empty:
        return 0
    new_futures = futures[FUTURES_COLUMNS]
    con.register("new_futures", new_futures)
    try:
        con.execute(f"INSERT OR REPLACE INTO futures_prices SELECT {', '.join(FUTURES_COLUMNS)} FROM new_futures")
    finally:
        con.unregister("new_futures")
    return len(new_futures)


def sync_eia_series(con: duckdb.DuckDBPyConnection) -> None:
    """Copy the EIA series catalog from the code into the database."""
    rows = [(s.id, s.market, s.kind, s.contract, s.unit, s.name) for s in EIA_SERIES]
    con.executemany("INSERT OR REPLACE INTO eia_series VALUES (?, ?, ?, ?, ?, ?)", rows)


def sync_rate_series(con: duckdb.DuckDBPyConnection) -> None:
    """Copy the interest rate series catalog from the code into the database."""
    rows = [(s.id, s.source, s.currency, s.tenor, s.name) for s in RATE_SERIES]
    con.executemany("INSERT OR REPLACE INTO rate_series VALUES (?, ?, ?, ?, ?)", rows)


def _upsert_values(con: duckdb.DuckDBPyConnection, table: str, values: pd.DataFrame) -> int:
    """Insert (series_id, date, value) rows into `table`, replacing rows with the same key."""
    if values.empty:
        return 0
    new_values = values[["series_id", "date", "value"]].assign(
        ingested_at=pd.Timestamp.now(tz="UTC").tz_localize(None)
    )
    con.register("new_values", new_values)
    try:
        con.execute(f"INSERT OR REPLACE INTO {table} SELECT series_id, date, value, ingested_at FROM new_values")
    finally:
        con.unregister("new_values")
    return len(new_values)


def upsert_eia(con: duckdb.DuckDBPyConnection, values: pd.DataFrame) -> int:
    """Insert EIA values, replacing any existing row with the same (series_id, date). Returns the row count."""
    return _upsert_values(con, "eia_prices", values)


def upsert_rates(con: duckdb.DuckDBPyConnection, values: pd.DataFrame) -> int:
    """Insert interest rate values, replacing any existing row with the same (series_id, date)."""
    return _upsert_values(con, "rates", values)


def upsert_eia_stocks(con: duckdb.DuckDBPyConnection, values: pd.DataFrame) -> int:
    """Insert weekly EIA inventories, replacing any existing row with the same (series_id, date)."""
    return _upsert_values(con, "eia_stocks", values)


def upsert_cot(con: duckdb.DuckDBPyConnection, positions: pd.DataFrame) -> int:
    """Insert COT rows, replacing any existing row with the same (market, report_date)."""
    if positions.empty:
        return 0
    new_positions = positions[COT_COLUMNS].assign(ingested_at=pd.Timestamp.now(tz="UTC").tz_localize(None))
    con.register("new_positions", new_positions)
    try:
        columns = ", ".join([*COT_COLUMNS, "ingested_at"])
        con.execute(f"INSERT OR REPLACE INTO cot_positions SELECT {columns} FROM new_positions")
    finally:
        con.unregister("new_positions")
    return len(new_positions)


def last_date(con: duckdb.DuckDBPyConnection, instrument_id: str, table: str = "prices"):
    """Most recent date stored for an instrument in `prices` or `futures_prices`, or None if there is none."""
    if table not in ("prices", "futures_prices"):
        raise ValueError(f"unknown table {table!r}")
    return con.execute(f"SELECT max(date) FROM {table} WHERE instrument = ?", [instrument_id]).fetchall()[0][0]


def forward_curve(con: duckdb.DuckDBPyConnection, instrument_id: str, on: date | None = None) -> pd.DataFrame:
    """Forward curve of one instrument on a given day (default: the latest stored day)."""
    if on is None:
        on = last_date(con, instrument_id, table="futures_prices")
    return con.execute(
        """
        SELECT contract_month, close, volume FROM futures_prices
        WHERE instrument = ? AND date = ? ORDER BY contract_month
        """,
        [instrument_id, on],
    ).df()

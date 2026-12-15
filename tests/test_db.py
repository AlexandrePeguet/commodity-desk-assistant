"""Storage tests: no network, a temporary database for each test."""

from datetime import date, datetime

import pandas as pd

from commodity_desk.db import connect, last_date, upsert_prices


def make_prices(close_on_day_2: float) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "instrument": ["brent", "brent"],
            "date": [date(2026, 12, 10), date(2026, 12, 11)],
            "open": [90.10, 89.44],
            "high": [90.85, 89.53],
            "low": [88.93, 83.74],
            "close": [90.18, close_on_day_2],
            "volume": [25055, 25055],
            "source": ["test", "test"],
            "ingested_at": [datetime(2026, 12, 11, 22, 0)] * 2,
        }
    )


def test_loading_twice_does_not_duplicate(tmp_path):
    con = connect(tmp_path / "test.duckdb")
    upsert_prices(con, make_prices(84.77))
    upsert_prices(con, make_prices(84.77))
    assert con.execute("SELECT count(*) FROM prices").fetchall()[0][0] == 2


def test_new_value_replaces_partial_row(tmp_path):
    con = connect(tmp_path / "test.duckdb")
    upsert_prices(con, make_prices(85.50))  # intraday value seen during the session
    upsert_prices(con, make_prices(84.77))  # final settlement downloaded the next day
    close = con.execute("SELECT close FROM prices WHERE date = '2026-12-11'").fetchall()[0][0]
    assert close == 84.77
    assert last_date(con, "brent") == date(2026, 12, 11)

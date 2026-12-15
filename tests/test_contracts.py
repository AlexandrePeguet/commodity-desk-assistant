"""Contract month codes and forward curve storage: no network, a temporary database for each test."""

from datetime import date, datetime

import pandas as pd
import pytest

from commodity_desk.contracts import contract_ticker, parse_ticker, upcoming_months
from commodity_desk.db import connect, forward_curve, last_date, upsert_futures


def test_ticker_uses_month_letter_and_two_digit_year():
    assert contract_ticker("BZ", "NYM", date(2027, 2, 1)) == "BZG27.NYM"
    assert contract_ticker("GC", "CMX", date(2028, 12, 1)) == "GCZ28.CMX"
    assert contract_ticker("ALI", "CMX", date(2030, 1, 1)) == "ALIF30.CMX"


def test_parse_is_the_inverse_of_ticker():
    for month in upcoming_months(date(2026, 12, 15), 36):
        assert parse_ticker(contract_ticker("NG", "NYM", month), "NG") == month


def test_parse_rejects_another_root():
    with pytest.raises(ValueError):
        parse_ticker("CLG27.NYM", "BZ")


def test_upcoming_months_cross_the_year():
    assert upcoming_months(date(2026, 12, 15), 3) == [date(2026, 12, 1), date(2027, 1, 1), date(2027, 2, 1)]


def make_curve(day: date, closes: dict[date, float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "instrument": "brent",
            "contract_month": list(closes),
            "date": day,
            "open": None,
            "high": None,
            "low": None,
            "close": list(closes.values()),
            "volume": 0.0,
            "source": "test",
            "ingested_at": datetime(2026, 12, 15, 22, 0),
        }
    )


def test_curve_is_read_back_in_maturity_order(tmp_path):
    con = connect(tmp_path / "test.duckdb")
    # Real Brent settlements of 14 Dec 2026, inserted out of order on purpose.
    upsert_futures(con, make_curve(date(2026, 12, 14), {date(2027, 4, 1): 82.00, date(2027, 2, 1): 84.78,
                                                         date(2027, 3, 1): 83.30}))
    curve = forward_curve(con, "brent")
    assert curve["close"].tolist() == [84.78, 83.30, 82.00]  # backwardation: later months cheaper


def test_reloading_a_day_replaces_it(tmp_path):
    con = connect(tmp_path / "test.duckdb")
    feb = date(2027, 2, 1)
    upsert_futures(con, make_curve(date(2026, 12, 15), {feb: 83.90}))  # intraday value
    upsert_futures(con, make_curve(date(2026, 12, 15), {feb: 83.37}))  # final settlement
    assert con.execute("SELECT count(*) FROM futures_prices").fetchall()[0][0] == 1
    assert forward_curve(con, "brent", on=date(2026, 12, 15))["close"].tolist() == [83.37]
    assert last_date(con, "brent", table="futures_prices") == date(2026, 12, 15)

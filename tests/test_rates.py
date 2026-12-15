"""Interest rate parsing and storage: real file layouts as text, no network."""

from datetime import date

from commodity_desk.db import connect, sync_rate_series, upsert_rates
from commodity_desk.sources.rates import RATE_SERIES, parse_ecb_csv, parse_fred_csv

FRED_TEXT = """observation_date,DGS10
2026-12-11,4.88
2026-12-12,
2026-12-14,4.86
"""

# The ECB csvdata format has many columns; only TIME_PERIOD and OBS_VALUE matter.
ECB_TEXT = """KEY,FREQ,TIME_PERIOD,OBS_VALUE,OBS_STATUS,TITLE
EST.B.EU000A2X2A25.WT,B,2026-12-11,2.444,A,Euro short-term rate
EST.B.EU000A2X2A25.WT,B,2026-12-14,2.443,A,Euro short-term rate
"""


def test_fred_skips_missing_days():
    frame = parse_fred_csv(FRED_TEXT, "DGS10")
    assert frame["date"].tolist() == [date(2026, 12, 11), date(2026, 12, 14)]
    assert frame["value"].tolist() == [4.88, 4.86]


def test_fred_dot_means_missing():
    frame = parse_fred_csv("observation_date,SOFR\n2026-12-11,.\n2026-12-14,4.14\n", "SOFR")
    assert frame["value"].tolist() == [4.14]


def test_ecb_keeps_date_and_value():
    frame = parse_ecb_csv(ECB_TEXT, "EST/B.EU000A2X2A25.WT")
    assert frame["series_id"].unique().tolist() == ["EST/B.EU000A2X2A25.WT"]
    assert frame["value"].tolist() == [2.444, 2.443]


def test_catalog_ids_are_unique_and_sources_known():
    ids = [s.id for s in RATE_SERIES]
    assert len(ids) == len(set(ids))
    assert {s.source for s in RATE_SERIES} == {"fred", "ecb"}


def test_reloading_replaces_a_revised_value(tmp_path):
    con = connect(tmp_path / "test.duckdb")
    sync_rate_series(con)
    upsert_rates(con, parse_fred_csv(FRED_TEXT, "DGS10"))
    upsert_rates(con, parse_fred_csv(FRED_TEXT.replace("4.86", "4.87"), "DGS10"))
    rows = con.execute("SELECT date, value FROM rates ORDER BY date").fetchall()
    assert rows == [(date(2026, 12, 11), 4.88), (date(2026, 12, 14), 4.87)]

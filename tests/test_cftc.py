"""CFTC Commitments of Traders: parsing of API records and storage, no network."""

from datetime import date

import pytest

from commodity_desk.db import connect, upsert_cot
from commodity_desk.sources.cftc import FIELDS, parse_records

# Real WTI figures of Tuesday 8 December 2026, as the API returns them (numbers as text).
WTI_2026_12_08 = {
    "cftc_contract_market_code": "067651",
    "report_date_as_yyyy_mm_dd": "2026-12-08T00:00:00.000",
    "open_interest_all": "1859819",
    "prod_merc_positions_long": "667215",
    "prod_merc_positions_short": "281766",
    "swap_positions_long_all": "138538",
    "swap__positions_short_all": "582566",
    "swap__positions_spread_all": "126937",
    "m_money_positions_long_all": "140388",
    "m_money_positions_short_all": "146308",
    "m_money_positions_spread": "283193",
    "other_rept_positions_long": "147399",
    "other_rept_positions_short": "99569",
    "other_rept_positions_spread": "285072",
    "nonrept_positions_long_all": "71077",
    "nonrept_positions_short_all": "54408",
}


def test_record_becomes_one_row_with_numbers():
    frame = parse_records([WTI_2026_12_08])
    row = frame.iloc[0]
    assert row["market"] == "wti"
    assert row["report_date"] == date(2026, 12, 8)
    assert row["managed_money_long"] - row["managed_money_short"] == -5920  # funds slightly net short


def test_every_long_position_adds_up_to_open_interest():
    # Each open contract has one buyer: summing the long side of every group (spreads count once on
    # each side) gives the open interest. A good check that no field is mapped to the wrong column.
    row = parse_records([WTI_2026_12_08]).iloc[0]
    longs = ["producer_long", "swap_long", "swap_spread", "managed_money_long", "managed_money_spread",
             "other_long", "other_spread", "nonreportable_long"]
    shorts = ["producer_short", "swap_short", "swap_spread", "managed_money_short", "managed_money_spread",
              "other_short", "other_spread", "nonreportable_short"]
    assert sum(row[c] for c in longs) == row["open_interest"]
    assert sum(row[c] for c in shorts) == row["open_interest"]


def test_unknown_market_is_dropped():
    other = dict(WTI_2026_12_08, cftc_contract_market_code="999999")
    assert parse_records([other]).empty


def test_renamed_field_fails_loudly():
    broken = {k: v for k, v in WTI_2026_12_08.items() if k != FIELDS["managed_money_long"]}
    with pytest.raises(KeyError):
        parse_records([broken])


def test_reloading_replaces_a_corrected_week(tmp_path):
    con = connect(tmp_path / "test.duckdb")
    upsert_cot(con, parse_records([WTI_2026_12_08]))
    corrected = dict(WTI_2026_12_08, m_money_positions_long_all="140400")
    upsert_cot(con, parse_records([corrected]))
    assert con.execute("SELECT count(*), max(managed_money_long) FROM cot_positions").fetchall() == [(1, 140400.0)]

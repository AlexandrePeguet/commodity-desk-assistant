"""EIA parsing and storage: synthetic sheets with the real EIA layout, no network."""

from datetime import date, datetime

import pandas as pd

from commodity_desk.db import connect, sync_eia_series, upsert_eia
from commodity_desk.sources.eia import EIA_SERIES, sheets_to_long


def eia_sheet(keys: list[str], rows: list[list]) -> pd.DataFrame:
    """A sheet laid out like the EIA files: title row, Sourcekey row, description row, then data."""
    header = [
        ["Back to Contents", "Data 1: Crude Oil"] + [None] * (len(keys) - 1),
        ["Sourcekey", *keys],
        ["Date", *[f"description of {k}" for k in keys]],
    ]
    return pd.DataFrame(header + rows)


def test_extracts_wanted_series_in_long_format():
    sheets = {
        "Contents": pd.DataFrame([["Workbook Contents"]]),
        "Data 1": eia_sheet(
            ["RCLC1", "RCLC2"],
            [[datetime(2024, 4, 4), 86.59, 85.81], [datetime(2024, 4, 5), 86.91, 86.10]],
        ),
    }
    long = sheets_to_long(sheets, {"RCLC1"})
    assert long["series_id"].unique().tolist() == ["RCLC1"]
    assert long["date"].tolist() == [date(2024, 4, 4), date(2024, 4, 5)]
    assert long["value"].tolist() == [86.59, 86.91]


def test_blank_cells_are_dropped():
    # Before 1983 contract 4 did not exist yet, and holidays can leave empty cells.
    sheets = {"Data 1": eia_sheet(["RCLC4"], [[datetime(1983, 3, 30), None], [datetime(1983, 3, 31), 29.4]])}
    assert len(sheets_to_long(sheets, {"RCLC4"})) == 1


def test_series_are_found_in_any_sheet():
    sheets = {
        "Data 1": eia_sheet(["RNGWHHD"], [[datetime(2026, 12, 8), 3.09]]),
        "Data 2": eia_sheet(["RNGC1"], [[datetime(2024, 4, 5), 1.785]]),
    }
    long = sheets_to_long(sheets, {"RNGWHHD", "RNGC1"})
    assert set(long["series_id"]) == {"RNGWHHD", "RNGC1"}


def test_catalog_ids_are_unique_and_futures_have_a_contract_number():
    ids = [s.id for s in EIA_SERIES]
    assert len(ids) == len(set(ids))
    for series in EIA_SERIES:
        assert (series.kind == "future") == (series.contract in (1, 2, 3, 4))


def test_reloading_replaces_a_revised_value(tmp_path):
    con = connect(tmp_path / "test.duckdb")
    sync_eia_series(con)
    first = pd.DataFrame({"series_id": ["RBRTE"], "date": [date(2026, 12, 8)], "value": [84.0]})
    upsert_eia(con, first)
    upsert_eia(con, first.assign(value=84.5))  # the EIA revised the value in its next release
    assert con.execute("SELECT value FROM eia_prices").fetchall() == [(84.5,)]

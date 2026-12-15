"""Daily CSV snapshots: merging, round trip and import, in a temporary folder, no network."""

from datetime import date, datetime

import pandas as pd

from commodity_desk.db import connect, forward_curve, upsert_futures
from commodity_desk.snapshots import read_snapshots, snapshot_path, write_snapshots

DAY = date(2026, 12, 14)
FEB, MAR = date(2027, 2, 1), date(2027, 3, 1)


def download(closes: dict[date, float], day: date = DAY) -> pd.DataFrame:
    """What fetch_contracts returns for Brent on one day."""
    return pd.DataFrame(
        {
            "instrument": "brent",
            "contract_month": list(closes),
            "date": day,
            "open": 1.0,
            "high": 2.0,
            "low": 0.5,
            "close": list(closes.values()),
            "volume": 100.0,
            "source": "yahoo:test",
            "ingested_at": datetime(2026, 12, 15, 23, 30),
        }
    )


def test_one_file_per_day_in_a_year_folder(tmp_path):
    frames = pd.concat([download({FEB: 84.78}), download({FEB: 83.37}, day=date(2026, 12, 15))])
    written = write_snapshots(frames, tmp_path)
    assert sorted(p.relative_to(tmp_path).as_posix() for p in written) == ["2026/2026-12-14.csv", "2026/2026-12-15.csv"]


def test_round_trip_keeps_values_and_types(tmp_path):
    write_snapshots(download({FEB: 84.78, MAR: 83.30}), tmp_path)
    back = read_snapshots(tmp_path)
    assert back["close"].tolist() == [84.78, 83.30]
    assert back["contract_month"].tolist() == [FEB, MAR]
    assert back["date"].tolist() == [DAY, DAY]


def test_expired_contract_is_not_erased_by_a_later_download(tmp_path):
    write_snapshots(download({FEB: 84.78, MAR: 83.30}), tmp_path)
    # A week later February has expired: Yahoo no longer returns it for that same day.
    write_snapshots(download({MAR: 83.31}), tmp_path)
    back = read_snapshots(tmp_path)
    assert dict(zip(back["contract_month"], back["close"])) == {FEB: 84.78, MAR: 83.31}


def test_rewriting_unchanged_data_leaves_the_file_identical(tmp_path):
    write_snapshots(download({FEB: 84.78}), tmp_path)
    before = snapshot_path(tmp_path, DAY).read_bytes()
    write_snapshots(download({FEB: 84.78}), tmp_path)  # next run, same values: git sees no change
    assert snapshot_path(tmp_path, DAY).read_bytes() == before


def test_import_into_the_database(tmp_path):
    write_snapshots(download({MAR: 83.30, FEB: 84.78}), tmp_path / "curves")
    con = connect(tmp_path / "test.duckdb")
    upsert_futures(con, read_snapshots(tmp_path / "curves"))
    upsert_futures(con, read_snapshots(tmp_path / "curves"))  # importing twice changes nothing
    assert forward_curve(con, "brent")["close"].tolist() == [84.78, 83.30]

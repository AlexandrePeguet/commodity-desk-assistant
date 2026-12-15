"""Daily forward curve snapshots as CSV files, one file per trading day.

The scheduled job (GitHub Actions, in a separate private repository) writes these files, and
scripts/import_snapshots.py loads them into the local DuckDB database. CSV keeps the files small,
readable and diff-friendly in git.

Rewriting a day never deletes rows: Yahoo drops a contract once it expires, so a later download of
the same day may lack it. New rows replace old ones with the same key; old rows absent from the new
download are kept.
"""

from pathlib import Path

import pandas as pd

from commodity_desk.db import FUTURES_COLUMNS

# Stored columns: no ingestion timestamp, so that re-downloading an unchanged day changes nothing in git.
SNAPSHOT_COLUMNS = [c for c in FUTURES_COLUMNS if c != "ingested_at"]
KEY = ["instrument", "contract_month"]


def snapshot_path(folder: Path, day) -> Path:
    """curves/2026/2026-12-15.csv"""
    day = pd.Timestamp(day)
    return folder / f"{day.year}" / f"{day:%Y-%m-%d}.csv"


def merge_day(existing: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Rows of one day: new values win, rows only present in `existing` are kept."""
    merged = pd.concat([f for f in (existing, new) if not f.empty], ignore_index=True)
    merged = merged.drop_duplicates(subset=KEY, keep="last")
    return merged.sort_values(KEY).reset_index(drop=True)[SNAPSHOT_COLUMNS]


def read_day(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, parse_dates=["contract_month", "date"])
    frame["contract_month"] = frame["contract_month"].dt.date
    frame["date"] = frame["date"].dt.date
    return frame[SNAPSHOT_COLUMNS]


def write_snapshots(futures: pd.DataFrame, folder: Path) -> list[Path]:
    """Merge downloaded contract prices into one CSV per date. Returns the files written."""
    written = []
    for day, rows in futures[SNAPSHOT_COLUMNS].groupby("date"):
        path = snapshot_path(folder, day)
        existing = read_day(path) if path.exists() else pd.DataFrame(columns=SNAPSHOT_COLUMNS)
        path.parent.mkdir(parents=True, exist_ok=True)
        merge_day(existing, rows).to_csv(path, index=False, lineterminator="\n")
        written.append(path)
    return written


def read_snapshots(folder: Path) -> pd.DataFrame:
    """All snapshot files under `folder`, in the futures_prices format (ingested_at set to now)."""
    files = sorted(folder.glob("*/*.csv"))
    if not files:
        return pd.DataFrame(columns=FUTURES_COLUMNS)
    frame = pd.concat([read_day(f) for f in files], ignore_index=True)
    frame["ingested_at"] = pd.Timestamp.now(tz="UTC").tz_localize(None)
    return frame[FUTURES_COLUMNS]

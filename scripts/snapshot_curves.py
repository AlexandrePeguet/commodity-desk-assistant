"""Download the last days of every listed contract month and save them as daily CSV snapshots.

Needs no database: this is what the scheduled GitHub Actions job runs. The CSV files are then
loaded into the local database with scripts/import_snapshots.py.

Usage:
    uv run python scripts/snapshot_curves.py --out path/to/curves
"""

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from commodity_desk.contracts import upcoming_months
from commodity_desk.instruments import CURVE_INSTRUMENTS
from commodity_desk.snapshots import write_snapshots
from commodity_desk.sources.yahoo import fetch_contracts

MONTHS_AHEAD = 48


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="folder of the daily CSV files")
    parser.add_argument("--days", type=int, default=7, help="calendar days to re-download (default 7)")
    args = parser.parse_args()

    today = date.today()
    months = upcoming_months(today, MONTHS_AHEAD)
    start = today - timedelta(days=args.days)

    frames, failures = [], []
    for instrument in CURVE_INSTRUMENTS:
        try:
            futures = fetch_contracts(instrument, months, start)
            if futures.empty:
                raise RuntimeError("no contract returned")
            frames.append(futures)
            print(f"{instrument.id:12} {len(futures):5} rows, {futures['contract_month'].nunique():2} contracts")
        except Exception as error:  # one failing market must not stop the others
            failures.append(instrument.id)
            print(f"{instrument.id:12} FAILED: {error}", file=sys.stderr)

    if frames:
        written = write_snapshots(pd.concat(frames, ignore_index=True), args.out)
        print(f"\n{len(written)} daily files written in {args.out}")

    # A non-zero exit code shows the scheduled run as failed in GitHub, which sends an email.
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

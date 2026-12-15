"""Load the daily curve snapshots (CSV files from the private data repository) into the local database.

Run it after pulling the data repository. Loading is idempotent: importing the same files twice
changes nothing.

Usage:
    uv run python scripts/import_snapshots.py --folder ../commodity-desk-data/curves
"""

import argparse
import sys
from pathlib import Path

from commodity_desk.db import connect, upsert_futures
from commodity_desk.snapshots import read_snapshots


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--folder", type=Path, required=True, help="the curves folder of the data repository")
    args = parser.parse_args()

    snapshots = read_snapshots(args.folder)
    if snapshots.empty:
        print(f"no snapshot found in {args.folder}", file=sys.stderr)
        return 1

    con = connect()
    n = upsert_futures(con, snapshots)
    print(f"{n} rows imported, {snapshots['date'].nunique()} days, from {snapshots['date'].min()} to {snapshots['date'].max()}")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

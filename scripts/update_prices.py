"""Download daily prices for every tracked instrument and store them in DuckDB.

First run: full history since FIRST_DATE. Later runs: only the last few days, re-downloaded so that a
partial intraday row from a previous run is replaced by the final settlement.

Usage:
    uv run python scripts/update_prices.py
    uv run python scripts/update_prices.py --full
"""

import argparse
import sys
from datetime import date, timedelta

from commodity_desk.db import connect, last_date, sync_instruments, upsert_prices
from commodity_desk.instruments import INSTRUMENTS
from commodity_desk.sources.yahoo import fetch_daily

FIRST_DATE = date(2015, 1, 1)
OVERLAP_DAYS = 7


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--full", action="store_true", help=f"re-download everything since {FIRST_DATE}")
    args = parser.parse_args()

    con = connect()
    sync_instruments(con)

    failures = []
    for instrument in INSTRUMENTS:
        last = last_date(con, instrument.id)
        start = FIRST_DATE if (args.full or last is None) else last - timedelta(days=OVERLAP_DAYS)
        try:
            prices = fetch_daily(instrument, start)
            n = upsert_prices(con, prices)
            print(f"{instrument.id:12} {n:5} rows from {start}")
        except Exception as error:  # one failing source must not stop the others
            failures.append(instrument.id)
            print(f"{instrument.id:12} FAILED: {error}", file=sys.stderr)

    summary = con.execute(
        """
        SELECT p.instrument, i.unit, count(*) AS rows, min(p.date) AS first, max(p.date) AS last,
               arg_max(p.close, p.date) AS last_close
        FROM prices p JOIN instruments i ON i.id = p.instrument
        GROUP BY p.instrument, i.unit ORDER BY p.instrument
        """
    ).df()
    print()
    print(summary.to_string(index=False))
    con.close()

    # A non-zero exit code makes the scheduled GitHub Actions job show up as failed.
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

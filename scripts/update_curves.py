"""Download daily prices of every listed contract month and store them in DuckDB (forward curves).

Yahoo removes a contract once it expires, so a curve that is not stored on the day is lost. Run this
every trading day, after update_prices.py.

First run: each contract still listed today, with its full history since FIRST_DATE. That history is
incomplete for past dates: the contracts that have expired since are missing, so old curves lack their
front months. Complete curves start on the first day this script ran.

Usage:
    uv run python scripts/update_curves.py
    uv run python scripts/update_curves.py --full
"""

import argparse
import sys
from datetime import date, timedelta

from commodity_desk.contracts import upcoming_months
from commodity_desk.db import connect, last_date, sync_instruments, upsert_futures
from commodity_desk.instruments import CURVE_INSTRUMENTS
from commodity_desk.sources.yahoo import fetch_contracts

FIRST_DATE = date(2015, 1, 1)
OVERLAP_DAYS = 7
# Contract months requested from the current month on. Months Yahoo does not list are simply absent.
MONTHS_AHEAD = 48


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--full", action="store_true", help=f"re-download everything since {FIRST_DATE}")
    args = parser.parse_args()

    con = connect()
    sync_instruments(con)
    months = upcoming_months(date.today(), MONTHS_AHEAD)

    failures = []
    for instrument in CURVE_INSTRUMENTS:
        last = last_date(con, instrument.id, table="futures_prices")
        start = FIRST_DATE if (args.full or last is None) else last - timedelta(days=OVERLAP_DAYS)
        try:
            futures = fetch_contracts(instrument, months, start)
            if futures.empty:
                raise RuntimeError("no contract returned")
            n = upsert_futures(con, futures)
            print(f"{instrument.id:12} {n:7} rows, {futures['contract_month'].nunique():2} contracts, from {start}")
        except Exception as error:  # one failing source must not stop the others
            failures.append(instrument.id)
            print(f"{instrument.id:12} FAILED: {error}", file=sys.stderr)

    # Latest curve of each instrument: number of contracts, nearest and farthest month and price.
    summary = con.execute(
        """
        WITH latest AS (
            SELECT f.* FROM futures_prices f
            WHERE f.date = (SELECT max(date) FROM futures_prices g WHERE g.instrument = f.instrument)
        )
        SELECT instrument, max(date) AS date, count(*) AS contracts,
               strftime(min(contract_month), '%Y-%m') AS first_month, arg_min(close, contract_month) AS first_close,
               strftime(max(contract_month), '%Y-%m') AS last_month, arg_max(close, contract_month) AS last_close
        FROM latest GROUP BY instrument ORDER BY instrument
        """
    ).df()
    print()
    print(summary.to_string(index=False))
    con.close()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

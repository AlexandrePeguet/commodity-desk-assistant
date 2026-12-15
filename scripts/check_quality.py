"""Run the data quality checks on the price database and print what they flag.

Usage:
    uv run python scripts/check_quality.py
    uv run python scripts/check_quality.py --since 2026-01-01
"""

import argparse

import pandas as pd

from commodity_desk.db import connect
from commodity_desk.quality import run_all_checks


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", help="only list flagged rows from this date (YYYY-MM-DD)")
    args = parser.parse_args()

    con = connect()
    prices = con.execute("SELECT * FROM prices").df()
    con.close()

    # Checks always run on the full history: the volatility estimate needs the past.
    issues = run_all_checks(prices)
    if issues.empty:
        print("No issue found.")
        return

    print("Flagged rows per check and year:")
    years = pd.to_datetime(issues["date"]).dt.year
    print(pd.crosstab(issues["check"], years).to_string())
    print()

    shown = issues
    if args.since:
        shown = issues[pd.to_datetime(issues["date"]) >= pd.Timestamp(args.since)]
    print(f"Flagged rows{' since ' + args.since if args.since else ''}:")
    print(shown.to_string(index=False))


if __name__ == "__main__":
    main()

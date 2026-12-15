"""Download the CFTC Commitments of Traders (disaggregated, futures only) and store them in DuckDB.

Positions are those of Tuesday, published the following Friday. Every run reloads the full history
(about 6,000 rows): small, and a correction published by the CFTC replaces the old value.

Usage:
    uv run python scripts/update_cot.py
"""

import sys

from commodity_desk.db import connect, upsert_cot
from commodity_desk.sources.cftc import fetch_cot


def main() -> int:
    try:
        positions = fetch_cot()
        if positions.empty:
            raise RuntimeError("no row returned")
    except Exception as error:
        print(f"CFTC download FAILED: {error}", file=sys.stderr)
        return 1

    con = connect()
    print(f"{upsert_cot(con, positions)} rows")
    # Latest week: net position of each group (long minus short), the usual way to read the report.
    summary = con.execute(
        """
        SELECT market, report_date, open_interest,
               managed_money_long - managed_money_short AS managed_money_net,
               producer_long - producer_short AS producer_net,
               swap_long - swap_short AS swap_net
        FROM cot_positions
        WHERE report_date = (SELECT max(report_date) FROM cot_positions)
        ORDER BY market
        """
    ).df()
    print()
    print(summary.to_string(index=False))
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

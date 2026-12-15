"""Download interest rates from FRED and the ECB and store them in DuckDB.

Every run reloads the full history of each series (small files): a value revised by the publisher
replaces the old one.

Usage:
    uv run python scripts/update_rates.py
"""

import sys

from commodity_desk.db import connect, sync_rate_series, upsert_rates
from commodity_desk.sources.rates import RATE_SERIES, fetch_series


def main() -> int:
    con = connect()
    sync_rate_series(con)

    failures = []
    for series in RATE_SERIES:
        try:
            values = fetch_series(series)
            if values.empty:
                raise RuntimeError("no value returned")
            print(f"{series.currency} {series.tenor:9} {upsert_rates(con, values):6} rows  {series.id}")
        except Exception as error:  # one failing series must not stop the others
            failures.append(series.id)
            print(f"{series.id} FAILED: {error}", file=sys.stderr)

    summary = con.execute(
        """
        SELECT s.currency, s.tenor, min(r.date) AS first, max(r.date) AS last,
               arg_max(r.value, r.date) AS last_value_pct, s.name
        FROM rates r JOIN rate_series s ON s.id = r.series_id
        GROUP BY ALL ORDER BY s.currency DESC, s.tenor
        """
    ).df()
    print()
    print(summary.to_string(index=False))
    con.close()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

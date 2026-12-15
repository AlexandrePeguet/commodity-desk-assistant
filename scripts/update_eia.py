"""Download the EIA price and inventory files and store the selected series in DuckDB.

The files are small (1 to 4 MB) and always contain the full history, so every run reloads everything:
simple, and a revision published by the EIA replaces the old value. Spot prices and inventories are
updated weekly; the futures contract 1 to 4 archive stopped on 5 April 2024.

Usage:
    uv run python scripts/update_eia.py
"""

import sys

from commodity_desk.db import DEFAULT_DB_PATH, connect, sync_eia_series, upsert_eia, upsert_eia_stocks
from commodity_desk.sources.eia import EIA_SERIES, download, read_workbook, sheets_to_long

RAW_FOLDER = DEFAULT_DB_PATH.parent / "raw" / "eia"
STOCK_IDS = {s.id for s in EIA_SERIES if s.kind == "stock"}


def main() -> int:
    con = connect()
    sync_eia_series(con)

    failures = []
    for file in sorted({s.file for s in EIA_SERIES}):
        wanted = {s.id for s in EIA_SERIES if s.file == file}
        try:
            path = download(file, RAW_FOLDER)
            values = sheets_to_long(read_workbook(path), wanted)
            missing = wanted - set(values["series_id"])
            if missing:  # the EIA renamed or removed a series: say so instead of loading less silently
                raise RuntimeError(f"series not found in the file: {sorted(missing)}")
            is_stock = values["series_id"].isin(STOCK_IDS)
            n = upsert_eia(con, values[~is_stock]) + upsert_eia_stocks(con, values[is_stock])
            print(f"{path.name:36} {n:7} rows, {len(wanted)} series")
        except Exception as error:  # one failing file must not stop the others
            failures.append(file)
            print(f"{file} FAILED: {error}", file=sys.stderr)

    summary = con.execute(
        """
        SELECT s.market, s.kind, s.contract, s.unit, count(*) AS rows, min(v.date) AS first,
               max(v.date) AS last, arg_max(v.value, v.date) AS last_value
        FROM (SELECT * FROM eia_prices UNION ALL SELECT * FROM eia_stocks) v
        JOIN eia_series s ON s.id = v.series_id
        GROUP BY ALL ORDER BY s.kind DESC, s.market, s.contract
        """
    ).df()
    print()
    print(summary.to_string(index=False))
    con.close()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

"""Download the EIA spot and futures files and store the selected series in DuckDB.

The files are small (1 to 4 MB) and always contain the full history, so every run reloads everything:
simple, and a revision published by the EIA replaces the old value. Spot prices are updated weekly;
the futures contract 1 to 4 archive stopped on 5 April 2024.

Usage:
    uv run python scripts/update_eia.py
"""

import sys

from commodity_desk.db import DEFAULT_DB_PATH, connect, sync_eia_series, upsert_eia
from commodity_desk.sources.eia import EIA_SERIES, download, read_workbook, sheets_to_long

RAW_FOLDER = DEFAULT_DB_PATH.parent / "raw" / "eia"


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
            print(f"{path.name:22} {upsert_eia(con, values):7} rows, {len(wanted)} series")
        except Exception as error:  # one failing file must not stop the others
            failures.append(file)
            print(f"{file} FAILED: {error}", file=sys.stderr)

    summary = con.execute(
        """
        SELECT s.market, s.kind, s.contract, s.unit, count(*) AS rows, min(p.date) AS first,
               max(p.date) AS last, arg_max(p.value, p.date) AS last_value
        FROM eia_prices p JOIN eia_series s ON s.id = p.series_id
        GROUP BY ALL ORDER BY s.kind DESC, s.market, s.contract
        """
    ).df()
    print()
    print(summary.to_string(index=False))
    con.close()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

"""Futures contract months and their Yahoo tickers.

Exchanges name each contract by a root, a month letter and a year: BZG27 is the Brent contract for
delivery in February 2027. Yahoo adds the exchange as a suffix: BZG27.NYM (NYMEX), GCZ28.CMX (COMEX).
"""

from datetime import date

# Standard futures month letters, January to December.
MONTH_CODES = "FGHJKMNQUVXZ"


def contract_ticker(root: str, exchange: str, contract_month: date) -> str:
    """Yahoo ticker of one contract, for example ('BZ', 'NYM', 2027-02-01) -> 'BZG27.NYM'."""
    code = MONTH_CODES[contract_month.month - 1]
    return f"{root}{code}{contract_month.year % 100:02d}.{exchange}"


def parse_ticker(ticker: str, root: str) -> date:
    """Contract month of a Yahoo ticker, for example 'BZG27.NYM' -> 2027-02-01."""
    symbol = ticker.split(".")[0]
    if not symbol.startswith(root) or len(symbol) != len(root) + 3:
        raise ValueError(f"{ticker!r} is not a {root} contract ticker")
    month = MONTH_CODES.index(symbol[len(root)]) + 1
    return date(2000 + int(symbol[-2:]), month, 1)


def upcoming_months(today: date, count: int) -> list[date]:
    """First day of the current month and of the `count - 1` following months."""
    months = []
    for i in range(count):
        index = today.month - 1 + i
        months.append(date(today.year + index // 12, index % 12 + 1, 1))
    return months

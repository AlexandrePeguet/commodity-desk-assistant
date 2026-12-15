"""Commitments of Traders (COT) from the U.S. Commodity Futures Trading Commission (CFTC).

Every Friday the CFTC publishes the futures positions held the previous Tuesday, split by type of
trader. We use the "disaggregated, futures only" report, through the CFTC public reporting API
(Socrata), which needs no key. History starts in June 2006.

Trader categories, all in number of contracts:
- producer / merchant / processor / user: firms with a physical business, mostly hedgers;
- swap dealers: banks that sell swaps to clients and hedge them with futures;
- managed money: hedge funds and commodity trading advisers, the "speculators" of the press;
- other reportables: other large traders; non reportables: small traders below the reporting threshold.
"Spread" positions are long and short in the same market on different maturities.
"""

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass

import pandas as pd

URL = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
USER_AGENT = "commodity-desk-assistant/0.1"


@dataclass(frozen=True)
class CotMarket:
    code: str  # CFTC contract market code
    market: str  # our instrument id
    name: str


COT_MARKETS = [
    CotMarket("067651", "wti", "WTI-PHYSICAL - NEW YORK MERCANTILE EXCHANGE"),
    CotMarket("06765T", "brent", "BRENT LAST DAY - NEW YORK MERCANTILE EXCHANGE"),
    CotMarket("022651", "heating_oil", "NY HARBOR ULSD - NEW YORK MERCANTILE EXCHANGE"),
    CotMarket("023651", "henry_hub", "NAT GAS NYME - NEW YORK MERCANTILE EXCHANGE"),
    CotMarket("088691", "gold", "GOLD - COMMODITY EXCHANGE INC."),
    CotMarket("085692", "copper", "COPPER- #1 - COMMODITY EXCHANGE INC."),
]

# Our column name -> field name in the CFTC dataset (its names are irregular, hence the explicit map).
FIELDS = {
    "open_interest": "open_interest_all",
    "producer_long": "prod_merc_positions_long",
    "producer_short": "prod_merc_positions_short",
    "swap_long": "swap_positions_long_all",
    "swap_short": "swap__positions_short_all",
    "swap_spread": "swap__positions_spread_all",
    "managed_money_long": "m_money_positions_long_all",
    "managed_money_short": "m_money_positions_short_all",
    "managed_money_spread": "m_money_positions_spread",
    "other_long": "other_rept_positions_long",
    "other_short": "other_rept_positions_short",
    "other_spread": "other_rept_positions_spread",
    "nonreportable_long": "nonrept_positions_long_all",
    "nonreportable_short": "nonrept_positions_short_all",
}
COT_COLUMNS = ["market", "report_date", *FIELDS]


def parse_records(records: list[dict]) -> pd.DataFrame:
    """API records -> one row per (market, report_date), positions as numbers of contracts."""
    if not records:
        return pd.DataFrame(columns=COT_COLUMNS)
    by_code = {m.code: m.market for m in COT_MARKETS}
    raw = pd.DataFrame(records)
    missing = [f for f in FIELDS.values() if f not in raw.columns]
    if missing:  # the CFTC renamed a field: fail loudly rather than load zeros
        raise KeyError(f"fields missing from the CFTC data: {missing}")
    frame = pd.DataFrame({"market": raw["cftc_contract_market_code"].map(by_code)})
    frame["report_date"] = pd.to_datetime(raw["report_date_as_yyyy_mm_dd"]).dt.date
    for column, field in FIELDS.items():
        frame[column] = pd.to_numeric(raw[field])
    return frame.dropna(subset=["market"])[COT_COLUMNS].sort_values(["market", "report_date"]).reset_index(drop=True)


def fetch_cot(markets: list[CotMarket] = COT_MARKETS) -> pd.DataFrame:
    """Full history of the disaggregated futures-only report for the given markets."""
    codes = ",".join(f"'{m.code}'" for m in markets)
    query = urllib.parse.urlencode(
        {
            "$select": ",".join(["cftc_contract_market_code", "report_date_as_yyyy_mm_dd", *FIELDS.values()]),
            "$where": f"cftc_contract_market_code in({codes})",
            "$order": "report_date_as_yyyy_mm_dd",
            "$limit": 50000,
        }
    )
    request = urllib.request.Request(f"{URL}?{query}", headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=120) as response:
        records = json.loads(response.read())
    if len(records) >= 50000:
        raise RuntimeError("CFTC response truncated at the row limit")
    return parse_records(records)

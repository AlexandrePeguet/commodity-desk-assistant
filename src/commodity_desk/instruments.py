"""The markets the pipeline tracks.

Each instrument has our own stable id: if a data source changes its ticker, only this file changes,
not the database or the analysis code.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Instrument:
    id: str
    name: str
    yahoo_ticker: str
    unit: str
    category: str
    # Root and Yahoo exchange suffix of the individual contracts (BZ + G27 + .NYM), when Yahoo has them.
    contract_root: str | None = None
    contract_exchange: str | None = None


INSTRUMENTS = [
    Instrument("brent", "Brent crude oil, front month future", "BZ=F", "USD/bbl", "energy", "BZ", "NYM"),
    Instrument("wti", "WTI crude oil, front month future", "CL=F", "USD/bbl", "energy", "CL", "NYM"),
    Instrument(
        "heating_oil", "NY Harbor ULSD (heating oil), front month future", "HO=F", "USD/gal", "energy", "HO", "NYM"
    ),
    Instrument("henry_hub", "Henry Hub natural gas, front month future", "NG=F", "USD/MMBtu", "energy", "NG", "NYM"),
    # Yahoo has no individual TTF contracts: front month only.
    Instrument("ttf", "Dutch TTF natural gas, front month future", "TTF=F", "EUR/MWh", "energy"),
    Instrument("aluminium", "COMEX aluminium, front month future", "ALI=F", "USD/t", "metals", "ALI", "CMX"),
    Instrument("copper", "COMEX copper, front month future", "HG=F", "USD/lb", "metals", "HG", "CMX"),
    Instrument("gold", "COMEX gold, front month future", "GC=F", "USD/ozt", "metals", "GC", "CMX"),
    Instrument("eurusd", "EUR/USD exchange rate", "EURUSD=X", "USD per EUR", "fx"),
]

CURVE_INSTRUMENTS = [i for i in INSTRUMENTS if i.contract_root is not None]

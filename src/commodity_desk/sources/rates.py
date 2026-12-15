"""Interest rates from FRED (St. Louis Fed, dollar) and the ECB Data Portal (euro), no API key needed.

All values are kept as published: percent per year (4.14 means 4.14 %).
"""

import io
import urllib.request
from dataclasses import dataclass

import pandas as pd

USER_AGENT = "commodity-desk-assistant/0.1"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={id}"
ECB_URL = "https://data-api.ecb.europa.eu/service/data/{id}?format=csvdata"

RATE_COLUMNS = ["series_id", "date", "value"]


@dataclass(frozen=True)
class RateSeries:
    id: str  # FRED series id, or ECB "dataset/key"
    source: str  # "fred" or "ecb"
    currency: str
    tenor: str  # "overnight", "3M", "1Y", "10Y", or "policy"
    name: str


RATE_SERIES = [
    RateSeries("SOFR", "fred", "USD", "overnight", "Secured Overnight Financing Rate"),
    RateSeries("DFEDTARU", "fred", "USD", "policy", "Federal funds target range, upper limit"),
    RateSeries("DGS3MO", "fred", "USD", "3M", "US Treasury constant maturity, 3 months"),
    RateSeries("DGS1", "fred", "USD", "1Y", "US Treasury constant maturity, 1 year"),
    RateSeries("DGS10", "fred", "USD", "10Y", "US Treasury constant maturity, 10 years"),
    RateSeries("EST/B.EU000A2X2A25.WT", "ecb", "EUR", "overnight", "Euro short-term rate (euro STR)"),
    RateSeries("FM/D.U2.EUR.4F.KR.DFR.LEV", "ecb", "EUR", "policy", "ECB deposit facility rate"),
    RateSeries("YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_3M", "ecb", "EUR", "3M", "Euro area AAA government yield curve, 3 months"),
    RateSeries("YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_1Y", "ecb", "EUR", "1Y", "Euro area AAA government yield curve, 1 year"),
    RateSeries("YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y", "ecb", "EUR", "10Y", "Euro area AAA government yield curve, 10 years"),
]


def download_text(url: str) -> str:
    # FRED leaves requests without an Accept header unanswered (seen in December 2026): always send one.
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read().decode("utf-8")


def parse_fred_csv(text: str, series_id: str) -> pd.DataFrame:
    """FRED download: columns observation_date and the series id; missing days are empty or '.'."""
    raw = pd.read_csv(io.StringIO(text), na_values=["", "."])
    frame = pd.DataFrame(
        {"series_id": series_id, "date": pd.to_datetime(raw["observation_date"]).dt.date, "value": raw[series_id]}
    )
    return frame.dropna(subset=["value"])[RATE_COLUMNS].reset_index(drop=True)


def parse_ecb_csv(text: str, series_id: str) -> pd.DataFrame:
    """ECB Data Portal 'csvdata' format: one row per observation, in TIME_PERIOD and OBS_VALUE."""
    raw = pd.read_csv(io.StringIO(text), usecols=["TIME_PERIOD", "OBS_VALUE"])
    frame = pd.DataFrame(
        {"series_id": series_id, "date": pd.to_datetime(raw["TIME_PERIOD"]).dt.date, "value": raw["OBS_VALUE"]}
    )
    return frame.dropna(subset=["value"])[RATE_COLUMNS].reset_index(drop=True)


def fetch_series(series: RateSeries) -> pd.DataFrame:
    """Full history of one rate series."""
    if series.source == "fred":
        return parse_fred_csv(download_text(FRED_URL.format(id=series.id)), series.id)
    if series.source == "ecb":
        return parse_ecb_csv(download_text(ECB_URL.format(id=series.id)), series.id)
    raise ValueError(f"unknown source {series.source!r}")

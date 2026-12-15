"""Series published by the U.S. Energy Information Administration (EIA), from its Excel files.

Three kinds of series:
- daily spot prices (WTI, Brent, heating oil, jet fuel, Henry Hub), still updated every week;
- daily NYMEX futures "contract 1 to 4" (1 = nearest delivery month), an archive that stops on 5 April 2024;
- weekly U.S. inventories (crude oil, Cushing, strategic reserve, gasoline, distillates, jet fuel,
  natural gas in underground storage), published every Wednesday (Thursday for natural gas).

The contract 1 to 4 series follow a published rule (contract 1 is the earliest delivery month still
trading), so unlike a Yahoo continuous series they have no unknown roll date and no survivorship bias.
No API key is needed: the files are public downloads.
"""

import urllib.request
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

BASE_URL = "https://www.eia.gov/dnav/"
USER_AGENT = "commodity-desk-assistant/0.1"


@dataclass(frozen=True)
class EiaSeries:
    id: str  # EIA source key, as written in the file
    file: str  # path of the Excel file under BASE_URL
    market: str  # our instrument id
    kind: str  # "spot", "future" or "stock"
    contract: int | None  # 1 to 4 for futures, None otherwise
    unit: str
    name: str


PETROLEUM_SPOT = "pet/xls/PET_PRI_SPT_S1_D.xls"
PETROLEUM_FUTURES = "pet/xls/PET_PRI_FUT_S1_D.xls"
NATURAL_GAS = "ng/xls/NG_PRI_FUT_S1_D.xls"
PETROLEUM_STOCKS = "pet/xls/PET_STOC_WSTK_DCU_NUS_W.xls"
CRUDE_STOCKS_BY_AREA = "pet/xls/PET_STOC_WSTK_A_EPC0_SAX_MBBL_W.xls"
GAS_STORAGE = "ng/xls/NG_STOR_WKLY_S1_W.xls"

EIA_SERIES = [
    EiaSeries("RWTC", PETROLEUM_SPOT, "wti", "spot", None, "USD/bbl", "WTI spot, Cushing, Oklahoma"),
    EiaSeries("RBRTE", PETROLEUM_SPOT, "brent", "spot", None, "USD/bbl", "Brent spot, Europe"),
    EiaSeries("EER_EPD2F_PF4_Y35NY_DPG", PETROLEUM_SPOT, "heating_oil", "spot", None, "USD/gal",
              "No. 2 heating oil spot, New York Harbor"),
    EiaSeries("EER_EPJK_PF4_RGC_DPG", PETROLEUM_SPOT, "jet_fuel", "spot", None, "USD/gal",
              "Kerosene-type jet fuel spot, U.S. Gulf Coast"),
    EiaSeries("RNGWHHD", NATURAL_GAS, "henry_hub", "spot", None, "USD/MMBtu", "Henry Hub natural gas spot"),
    *[
        EiaSeries(f"RCLC{n}", PETROLEUM_FUTURES, "wti", "future", n, "USD/bbl", f"WTI future, contract {n}")
        for n in range(1, 5)
    ],
    *[
        EiaSeries(f"EER_EPD2F_PE{n}_Y35NY_DPG", PETROLEUM_FUTURES, "heating_oil", "future", n, "USD/gal",
                  f"NY Harbor heating oil future, contract {n}")
        for n in range(1, 5)
    ],
    *[
        EiaSeries(f"RNGC{n}", NATURAL_GAS, "henry_hub", "future", n, "USD/MMBtu",
                  f"Henry Hub natural gas future, contract {n}")
        for n in range(1, 5)
    ],
    # Weekly inventories, end of the week (Friday), in the units the EIA publishes.
    EiaSeries("WCESTUS1", PETROLEUM_STOCKS, "crude_oil", "stock", None, "thousand bbl",
              "U.S. commercial crude oil stocks (excluding the strategic reserve)"),
    EiaSeries("WCSSTUS1", PETROLEUM_STOCKS, "crude_oil_spr", "stock", None, "thousand bbl",
              "U.S. Strategic Petroleum Reserve"),
    EiaSeries("W_EPC0_SAX_YCUOK_MBBL", CRUDE_STOCKS_BY_AREA, "crude_oil_cushing", "stock", None, "thousand bbl",
              "Crude oil stocks at Cushing, Oklahoma (WTI delivery point)"),
    EiaSeries("WGTSTUS1", PETROLEUM_STOCKS, "gasoline", "stock", None, "thousand bbl", "U.S. total gasoline stocks"),
    EiaSeries("WDISTUS1", PETROLEUM_STOCKS, "distillates", "stock", None, "thousand bbl",
              "U.S. distillate fuel oil stocks (diesel, heating oil)"),
    EiaSeries("WKJSTUS1", PETROLEUM_STOCKS, "jet_fuel", "stock", None, "thousand bbl",
              "U.S. kerosene-type jet fuel stocks"),
    EiaSeries("NW2_EPG0_SWO_R48_BCF", GAS_STORAGE, "henry_hub", "stock", None, "Bcf",
              "Natural gas in underground storage, lower 48 states"),
]

EIA_COLUMNS = ["series_id", "date", "value"]


def download(file: str, folder: Path) -> Path:
    """Download one EIA Excel file into `folder` (kept as the raw copy of what was loaded)."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / Path(file).name
    request = urllib.request.Request(BASE_URL + file, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=120) as response:
        target.write_bytes(response.read())
    return target


def read_workbook(path: Path) -> dict[str, pd.DataFrame]:
    """All sheets of an EIA workbook, without interpreting any row as a header."""
    return pd.read_excel(path, sheet_name=None, header=None, engine="calamine")


def sheets_to_long(sheets: dict[str, pd.DataFrame], series_ids: set[str]) -> pd.DataFrame:
    """Extract the wanted series from EIA data sheets into one row per (series_id, date).

    Layout of every "Data N" sheet: row 1 holds the source keys (column 0 says "Sourcekey"),
    row 2 the descriptions, then one row per date with the date in column 0.
    Series are found by their source key, so a reordering of sheets or columns does not break parsing.
    """
    frames = []
    for name, sheet in sheets.items():
        if not name.startswith("Data") or len(sheet) < 4 or sheet.iat[1, 0] != "Sourcekey":
            continue
        keys = sheet.iloc[1]
        dates = pd.to_datetime(sheet.iloc[3:, 0], errors="coerce").dt.date
        for column, key in keys.items():
            if key not in series_ids:
                continue
            values = pd.to_numeric(sheet.iloc[3:, column], errors="coerce")
            frame = pd.DataFrame({"series_id": key, "date": dates, "value": values})
            frames.append(frame.dropna(subset=["date", "value"]))
    if not frames:
        return pd.DataFrame(columns=EIA_COLUMNS)
    return pd.concat(frames, ignore_index=True)[EIA_COLUMNS]

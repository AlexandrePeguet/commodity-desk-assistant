# Commodity desk assistant

Work in progress. A small, personal project that reproduces part of the daily work of a commodity desk assistant: tracking markets, writing a market note with an LLM, and proposing a hedge to a corporate client. Only public data and documents are used.

## Planned modules

| # | Module | Content | Status |
|---|--------|---------|--------|
| 0 | Setup | Python environment, repository structure, first Brent price download | Done |
| 1 | Data pipeline | Daily collection of energy, metals, FX and rates prices from free public sources (yfinance, EIA, ENTSO-E, CFTC COT, ECB, FRED), SQL storage, data quality checks, scheduling with GitHub Actions | Done, except ENTSO-E power prices |
| 2 | Market analytics | Forward curve (contango, backwardation), historical and implied volatility, gas and power seasonality, correlations, speculative positioning | Planned |
| 3 | Corporate hedging simulator | Airline (jet fuel), brewer (aluminium), industrial (gas). Compares no hedge, forward, swap, call and collar. Black 76 pricing, Monte Carlo of the hedged result, VaR, pytest checks against reference values | Planned |
| 4 | AI automation | LLM agent with tool calls that writes a one page weekly market note in PDF, RAG with citations, evaluation that checks every quoted figure against the database | Planned |

Modules 0 and 1 work (see below); European power prices from ENTSO-E are still missing from module 1. This README describes each part once it works, together with its limits.

## Setup

Requires [uv](https://docs.astral.sh/uv/) (it also installs the Python version pinned in `.python-version`).

```powershell
uv sync
uv run pytest
uv run python scripts/fetch_brent.py

uv run python scripts/update_prices.py   # front month prices since 2015, then the last few days
uv run python scripts/update_curves.py   # every listed contract month (forward curves)
uv run python scripts/update_eia.py      # EIA spot prices, the contract 1 to 4 archive, weekly inventories
uv run python scripts/update_cot.py      # CFTC Commitments of Traders (weekly positions)
uv run python scripts/update_rates.py    # dollar and euro interest rates (FRED, ECB)
uv run python scripts/check_quality.py   # flags suspicious rows, never deletes them

uv run python scripts/snapshot_curves.py --out <folder>     # daily curve files, used by the scheduled job
uv run python scripts/import_snapshots.py --folder <folder> # load those files into the local database
```

The database is a local DuckDB file, `data/market.duckdb`, created on the first run and not committed.

## Module 1: data pipeline

What works:

- **Front month prices** (`prices` table): daily OHLCV since 2015 for Brent, WTI, heating oil, Henry Hub, TTF, aluminium, copper, gold and EUR/USD, from Yahoo Finance. Reloading is idempotent and each run re-downloads the last 7 days so that intraday values are replaced by final ones.
- **Forward curves** (`futures_prices` table): every contract month Yahoo lists for Brent, WTI, heating oil, Henry Hub, aluminium, copper and gold, one row per contract and day.
- **EIA series** (`eia_prices` table): spot prices for WTI, Brent, heating oil, U.S. Gulf Coast jet fuel and Henry Hub (still published weekly), and the NYMEX contract 1 to 4 archive for WTI, heating oil and Henry Hub (1980s to 5 April 2024).
- **EIA weekly inventories** (`eia_stocks` table): U.S. commercial crude oil, the Strategic Petroleum Reserve, Cushing (the WTI delivery point), gasoline, distillates and jet fuel since 1982 (gasoline since 1990, Cushing since 2004), and natural gas in underground storage (lower 48 states) since 2010. On 1990 to April 2024, weeks with crude stocks in the lowest fifth relative to their 5-year seasonal average had a WTI curve in contango 9% of the time, against 94% for the highest fifth.
- **CFTC positions** (`cot_positions` table): the disaggregated futures-only Commitments of Traders report since June 2006 (October 2011 for the NYMEX Brent contract) for WTI, Brent, NY Harbor ULSD, Henry Hub, gold and copper: open interest and long, short and spread positions of producers and merchants, swap dealers, managed money, other reportables and non reportables.
- **Interest rates** (`rates` table): SOFR, the Fed funds target, US Treasury yields (3 months, 1 and 10 years) from FRED; the euro short-term rate (euro STR), the ECB deposit facility rate and the euro area AAA government yield curve (3 months, 1 and 10 years) from the ECB. Values in percent per year, as published.
- **Quality checks**: OHLC consistency, non-positive prices, and abnormal moves measured as returns divided by the previous day's EWMA volatility (RiskMetrics, lambda 0.94, robust cap), with a next-day reversal hint.
- **Scheduled collection**: forward curves are lost once a contract expires, so they must be saved every day. A GitHub Actions workflow in a separate private repository runs `snapshot_curves.py` every weekday evening and commits one CSV file per trading day; `import_snapshots.py` loads those files into the local database. The data repository is private because market data from Yahoo must not be redistributed.
- Tests with pytest, no network needed, run by GitHub Actions on every push (`.github/workflows/tests.yml`).

Limits, stated plainly:

- Yahoo drops expired contracts. Curve history loaded before the first daily run only contains contracts still listed today (survivorship bias): complete curves start on the first collection day, and only exist for days the script actually ran.
- Yahoo's continuous series switch contracts on dates Yahoo chooses, which creates artificial jumps. On 2015 to April 2024 the WTI, heating oil and Henry Hub series match the EIA contract 1 every day, so for those markets the roll happens at expiry; Brent was seen switching before expiry.
- Yahoo lists no individual TTF contracts, so there is no TTF curve.
- Cloud servers are sometimes rate limited by Yahoo; a failed scheduled run is reported by GitHub, and the next run re-downloads the last 7 days.
- The CFTC report covers U.S. exchanges only. The main Brent market is ICE Futures Europe, which publishes its own report (not loaded: its website terms exclude automated collection); the CFTC Brent series is the smaller NYMEX contract. Positions are those of Tuesday, published on Friday.
- European power prices (ENTSO-E) are not loaded yet.
- A summary of the approach, results and limits is in `docs/interview-notes.md`.

To add API keys later, copy `.env.example` to `.env` and fill it in. `.env` is ignored by git.

## Repository layout

```
data/raw/         downloaded files (not committed)
data/processed/   cleaned data (not committed)
docs/             notes on design choices and limits
scripts/          small entry point scripts
src/commodity_desk/  the Python package
tests/            pytest tests
```

## Data sources

- **Yahoo Finance**, through the unofficial `yfinance` library: front month series (for example `BZ=F`, the NYMEX Brent last day financial future, which settles on the ICE Brent price) and individual contracts (for example `BZG27.NYM`). Suitable for learning, not for production use.
- **U.S. Energy Information Administration (EIA)**: public Excel files of spot and futures prices and weekly inventories, no API key needed.
- **U.S. Commodity Futures Trading Commission (CFTC)**: Commitments of Traders, from its public reporting API, no API key needed.
- **FRED** (Federal Reserve Bank of St. Louis) and the **ECB Data Portal**: interest rates, public CSV downloads, no API key needed.

Downloaded data stays on the local machine: the repository contains code only, no market data.

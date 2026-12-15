# Commodity desk assistant

Work in progress. A small, personal project that reproduces part of the daily work of a commodity desk assistant: tracking markets, writing a market note with an LLM, and proposing a hedge to a corporate client. Only public data and documents are used.

## Planned modules

| # | Module | Content | Status |
|---|--------|---------|--------|
| 0 | Setup | Python environment, repository structure, first Brent price download | Done |
| 1 | Data pipeline | Daily collection of energy, metals, FX and rates prices from free public sources (yfinance, EIA, ENTSO-E, CFTC COT, ECB, FRED), SQL storage, data quality checks, scheduling with GitHub Actions | Planned |
| 2 | Market analytics | Forward curve (contango, backwardation), historical and implied volatility, gas and power seasonality, correlations, speculative positioning | Planned |
| 3 | Corporate hedging simulator | Airline (jet fuel), brewer (aluminium), industrial (gas). Compares no hedge, forward, swap, call and collar. Black 76 pricing, Monte Carlo of the hedged result, VaR, pytest checks against reference values | Planned |
| 4 | AI automation | LLM agent with tool calls that writes a one page weekly market note in PDF, RAG with citations, evaluation that checks every quoted figure against the database | Planned |

Only module 0 works today. This README will describe each module as it is finished, together with its limits.

## Setup

Requires [uv](https://docs.astral.sh/uv/) (it also installs the Python version pinned in `.python-version`).

```powershell
uv sync
uv run pytest
uv run python scripts/fetch_brent.py
```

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

Brent prices come from Yahoo Finance through the `yfinance` library (ticker `BZ=F`, the front month NYMEX Brent last day financial future, which settles on the ICE Brent price). This is an unofficial source suitable for learning, not for production use.

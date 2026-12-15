# Interview notes

One section per module: problem, approach, result, limits, and likely interview questions with short answers.

## Module 0: setup

**Problem.** Start a Python project on a fresh Windows machine in a way that another person (or a CI runner) can rebuild exactly, without leaking secrets into a public repository.

**Approach.**
- `uv` manages both the Python version (pinned in `.python-version`) and the dependencies (declared in `pyproject.toml`, exact versions locked in `uv.lock`).
- `src/` layout: the package lives in `src/commodity_desk/`, so tests import the installed package and not a file that happens to sit in the current folder.
- `.gitignore` written before the first commit: `.env`, `.venv/` and data files are never tracked. `.env.example` documents which keys exist, with empty values.
- A first script downloads a week of Brent futures prices with `yfinance`.

**Result.** `uv sync` rebuilds the environment, `uv run pytest` passes, `uv run python scripts/fetch_brent.py` prints recent Brent prices.

**Limits.**
- Yahoo Finance is an unofficial source with no guarantee on history or availability. The last row can be an intraday, partial session.
- `BZ=F` is a continuous front month series: when the contract rolls, the series jumps from one maturity to the next, which creates artificial returns. Module 1 will have to handle this.
- No tests on the script yet: it depends on the network.

**Likely questions.**
1. *Why uv rather than pip and venv?* One tool installs Python, creates the environment and writes a lock file, so the CI and another machine get exactly the same versions. It is also much faster.
2. *What is the difference between `pyproject.toml` and `uv.lock`?* The first states the ranges I accept (`pandas>=2.2`), the second records the exact versions that were resolved. The first is the intent, the second makes builds reproducible.
3. *How do you keep API keys out of a public repository?* Keys live in `.env`, loaded at runtime with `python-dotenv`; `.env` is in `.gitignore` from the first commit; `.env.example` lists the variable names with no values. If a key ever leaks, revoke it: removing it from git history is not enough.
4. *Why not commit the data?* Raw data can be rebuilt by the pipeline, can be large, and some sources restrict redistribution.
5. *What does `BZ=F` actually represent?* The nearest Brent futures contract, in USD per barrel. It is a futures price, not a physical spot price, and the series rolls from one contract to the next.

## Module 1: data pipeline

**Problem.** Build a market database that a desk assistant could rely on every morning: prices, forward curves, fundamentals (inventories), positioning and interest rates, from free public sources only, reloadable without duplicates, with checks that catch bad rows, and with the one dataset that cannot be rebuilt later (daily forward curves) saved automatically.

**Approach.**
- One local DuckDB file, long tables keyed by series and date (`prices`, `futures_prices`, `eia_prices`, `eia_stocks`, `rates`, `cot_positions`). Every load is an upsert (`INSERT OR REPLACE`), so running a script twice changes nothing.
- Sources: Yahoo Finance through `yfinance` (front month series and every listed contract month), EIA Excel files (spot prices, the NYMEX contract 1 to 4 archive, weekly inventories), the CFTC public reporting API (disaggregated Commitments of Traders), FRED and the ECB Data Portal (SOFR, Fed funds target, Treasury yields, euro STR, ECB deposit rate, euro AAA curve). None needs a key.
- Small sources (EIA, CFTC, rates) are fully reloaded each run: simple, and a revision by the source replaces the old value. Yahoo prices re-download the last 7 days so that an intraday value is replaced by the final one.
- Quality checks flag rows and never delete them: OHLC consistency, non-positive prices, and abnormal moves defined as a log return above 3 times the previous day's EWMA volatility (RiskMetrics, lambda 0.94), with the return capped at 5 sigma when it enters the volatility update so that one outlier does not hide the next ones, and a hint when the next day reverses the move.
- Yahoo deletes expired contracts, so a curve that is not saved on the day is lost. A GitHub Actions workflow in a separate private repository saves every listed contract each weekday evening as one CSV per day; another script imports those files. The data repository is private because Yahoo data must not be redistributed.
- Tests with pytest run offline on fixed samples (including real records copied from the sources) and run on GitHub Actions at every push.

**Result.**
- About 560,000 rows: 26,000 front month prices, 290,000 contract prices (193 contracts), 145,000 EIA prices, 13,000 weekly inventories, 82,000 interest rate values, 6,100 weekly COT reports. 39 tests pass.
- Cross-check between sources: on 2015 to April 2024, the Yahoo front month matches the EIA contract 1 within 0.1% on every one of 2,317 days for WTI, heating oil and Henry Hub.
- The data reproduces textbook results. WTI was in contango on 48% of days since 1985. On 1990 to April 2024, weeks with crude stocks in the lowest fifth relative to their 5-year seasonal average had a WTI curve in contango 9% of the time, against 94% for the highest fifth (theory of storage). Covered interest parity holds: the EUR/USD futures imply a rate gap of 1.68% against 1.70% for SOFR minus euro STR.
- Quality checks: 375 abnormal moves out of about 26,400 rows (1.4%, against 0.27% expected if returns were normal, a sign of fat tails), 28 of them reversed the next day; one non-positive price (WTI, 20 April 2020, which was real).

**Limits.**
- Survivorship bias: curve history loaded before the daily collection only contains contracts still listed. Complete curves exist only from the first collection day.
- Yahoo is unofficial and its continuous series roll on dates it chooses (Brent switched before expiry). No individual TTF contracts, so no TTF curve.
- The EIA contract 1 to 4 archive stopped in April 2024.
- The CFTC covers U.S. exchanges only; the main Brent market is ICE Futures Europe, whose site terms exclude automated collection.
- European power prices (ENTSO-E) are not loaded yet.
- A correlation between stocks and the curve does not show causality, and consecutive weeks are far from independent observations.

**Likely questions.**
1. *Why save forward curves every day when you can download prices later?* Yahoo, like most free sources, deletes a contract once it expires. If I do not save today's curve today, I can never rebuild it, and a backtest on the contracts still listed would suffer from survivorship bias.
2. *How do you know your data is right?* Cross-checks between independent sources (Yahoo against the EIA, every day within 0.1%), offline tests on real samples, idempotent loads, and quality checks that flag suspicious rows without deleting them, because a big move can be real (negative WTI in April 2020).
3. *Why scale returns by an EWMA volatility instead of a fixed threshold?* A 5% move is huge for gold in a calm month and ordinary for gas in a crisis. Dividing by the previous day's volatility asks whether the move is unusual given the current regime. I cap returns at 5 sigma in the update so that one outlier does not inflate the volatility and hide the next one.
4. *How are inventories and the shape of the curve related?* When stocks are high, the curve has to rise enough to pay financing and storage, so it is in contango, capped by the full cost of carry. When stocks are scarce, a barrel available now has a convenience yield and the curve is in backwardation, with no floor because nobody can borrow oil that does not exist. The data shows the asymmetry: contango flattens around 2 to 4% over three months, while backwardation keeps deepening as stocks fall.
5. *What does the COT report tell you, and what are its limits?* Who holds the futures: producers and merchants, swap dealers, managed money. The net position of funds relative to open interest, compared with its history, shows crowded bets. Limits: a weekly snapshot of Tuesday published on Friday, self-declared categories, U.S. exchanges only.

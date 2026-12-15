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

"""Data quality checks on the prices table.

Each check returns the suspicious rows with the columns instrument, date, check, detail.
Checks only flag rows: they never delete or change data.
"""

import numpy as np
import pandas as pd

ISSUE_COLUMNS = ["instrument", "date", "check", "detail"]

# Abnormal move detection (see docs/interview-notes.md, module 1).
EWMA_LAMBDA = 0.94  # RiskMetrics (J.P. Morgan, 1996) decay factor for daily data
ABNORMAL_Z = 3.0  # flag a day when |return| > 3 x the volatility estimated the day before
ROBUST_CAP = 5.0  # a return enters the volatility update capped at 5 sigma, to limit masking
WARMUP_DAYS = 20  # returns used to seed the first volatility estimate
REVERSAL_SHARE = 0.5  # a move "reverts" if the next day cancels at least half of it


def _issues(flagged: pd.DataFrame, check: str, details: list[str]) -> pd.DataFrame:
    issues = flagged[["instrument", "date"]].copy()
    issues["check"] = check
    issues["detail"] = details
    return issues[ISSUE_COLUMNS]


def check_ohlc_consistency(prices: pd.DataFrame) -> pd.DataFrame:
    """Flag days where high < low, or where the open or the close lies outside the [low, high] range."""
    # Small margin so that rounding differences (0.01 %) are not flagged. Based on the absolute
    # value of the prices, so that it also works for negative prices (WTI, April 2020).
    margin = 1e-4 * prices[["high", "low"]].abs().max(axis=1)
    above_high = (prices["open"] > prices["high"] + margin) | (prices["close"] > prices["high"] + margin)
    below_low = (prices["open"] < prices["low"] - margin) | (prices["close"] < prices["low"] - margin)
    inverted = prices["high"] < prices["low"] - margin

    flagged = prices[above_high | below_low | inverted]
    details = [
        f"open={r.open:.4f} high={r.high:.4f} low={r.low:.4f} close={r.close:.4f}" for r in flagged.itertuples()
    ]
    return _issues(flagged, "ohlc_consistency", details)


def check_non_positive_price(prices: pd.DataFrame) -> pd.DataFrame:
    """Flag zero or negative closes. They can be genuine (WTI, 20 April 2020) but break log returns."""
    flagged = prices[prices["close"] <= 0]
    return _issues(flagged, "non_positive_price", [f"close={c:.4f}" for c in flagged["close"]])


def ewma_volatility(returns: pd.Series, lam: float = EWMA_LAMBDA, cap: float = ROBUST_CAP) -> pd.Series:
    """Daily volatility forecast for each day, using only the returns up to the day before.

    sigma2[t] = lam * sigma2[t-1] + (1 - lam) * r[t-1]^2, where r[t-1] is capped at `cap` sigmas so that
    one extreme day cannot inflate the volatility for weeks (masking). Missing returns are skipped.
    """
    r = returns.to_numpy(dtype=float)
    sigma = np.full(len(r), np.nan)
    seed = r[~np.isnan(r)][:WARMUP_DAYS]
    if len(seed) < WARMUP_DAYS:
        return pd.Series(sigma, index=returns.index)

    variance = seed.var()
    seen = 0
    for t, x in enumerate(r):
        if np.isnan(x):
            continue
        seen += 1
        if seen <= WARMUP_DAYS:  # the seed days get no forecast of their own
            continue
        sigma[t] = np.sqrt(variance)
        capped = np.clip(x, -cap * sigma[t], cap * sigma[t])
        variance = lam * variance + (1 - lam) * capped**2
    return pd.Series(sigma, index=returns.index)


def standardized_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """Add log return, EWMA volatility forecast and z-score (return / volatility) for each instrument."""
    out = prices.sort_values(["instrument", "date"]).copy()
    positive_close = out["close"].where(out["close"] > 0)
    out["log_return"] = np.log(positive_close).groupby(out["instrument"]).diff()
    out["volatility"] = out.groupby("instrument")["log_return"].transform(ewma_volatility)
    out["z"] = out["log_return"] / out["volatility"]
    out["next_return"] = out.groupby("instrument")["log_return"].shift(-1)
    return out


def check_abnormal_move(prices: pd.DataFrame, threshold: float = ABNORMAL_Z) -> pd.DataFrame:
    """Flag days whose log return exceeds `threshold` times the volatility estimated the day before.

    The detail says whether the move reverted the next day: an isolated spike that comes back is more
    likely a data error, a move that persists is more likely a genuine market event.
    """
    returns = standardized_returns(prices)
    flagged = returns[returns["z"].abs() > threshold]
    reverted = (-flagged["next_return"] / flagged["log_return"]) >= REVERSAL_SHARE
    details = [
        f"z={r.z:+.1f} log_return={100 * r.log_return:+.1f}% volatility={100 * r.volatility:.1f}%/day "
        f"reverted_next_day={'yes' if rev else 'no'}"
        for r, rev in zip(flagged.itertuples(), reverted)
    ]
    return _issues(flagged, "abnormal_move", details)


def run_all_checks(prices: pd.DataFrame) -> pd.DataFrame:
    """Run every check and return all flagged rows, sorted by instrument and date."""
    checks = [check_ohlc_consistency, check_non_positive_price, check_abnormal_move]
    issues = pd.concat([check(prices) for check in checks], ignore_index=True)
    return issues.sort_values(["instrument", "date"], ignore_index=True)

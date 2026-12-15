"""Quality check tests on small hand-made tables."""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from commodity_desk.quality import (
    WARMUP_DAYS,
    check_abnormal_move,
    check_non_positive_price,
    check_ohlc_consistency,
    ewma_volatility,
)


def make_day(open_, high, low, close):
    return {"instrument": "x", "date": date(2026, 12, 11), "open": open_, "high": high, "low": low, "close": close}


def make_series(log_returns):
    """A price series starting at 100 that follows the given daily log returns."""
    closes = 100 * np.exp(np.concatenate([[0.0], np.cumsum(log_returns)]))
    dates = [date(2026, 1, 1) + timedelta(days=i) for i in range(len(closes))]
    return pd.DataFrame({"instrument": "x", "date": dates, "close": closes})


def calm_returns(n):
    return np.tile([0.01, -0.01], n // 2)  # +1 %, -1 %, ...: a volatility of exactly 1 % per day


# Day consistency

def test_consistent_day_is_not_flagged():
    prices = pd.DataFrame([make_day(89.44, 89.53, 83.74, 84.77)])  # Brent, 11 Dec 2026
    assert check_ohlc_consistency(prices).empty


def test_close_above_high_is_flagged():
    prices = pd.DataFrame([make_day(1.07, 1.08, 1.06, 1.09)])
    assert len(check_ohlc_consistency(prices)) == 1


def test_negative_prices_are_consistent_but_flagged_as_non_positive():
    prices = pd.DataFrame([make_day(17.73, 17.85, -40.32, -37.63)])  # WTI, 20 Apr 2020
    assert check_ohlc_consistency(prices).empty
    assert len(check_non_positive_price(prices)) == 1


# EWMA volatility

def test_ewma_of_calm_market_is_one_percent():
    sigma = ewma_volatility(pd.Series(calm_returns(100)))
    assert abs(sigma.iloc[-1] - 0.01) < 1e-9


def test_ewma_uses_only_the_past():
    returns = pd.Series(calm_returns(60))
    shocked = returns.copy()
    shocked.iloc[40] = 0.50  # a huge move on day 40 must not change the forecast made for day 40
    assert ewma_volatility(returns).iloc[40] == ewma_volatility(shocked).iloc[40]


def test_robust_cap_limits_masking():
    base = calm_returns(60)
    five_sigma, fifty_sigma = base.copy(), base.copy()
    five_sigma[40], fifty_sigma[40] = 0.05, 0.50
    sigma_5 = ewma_volatility(pd.Series(five_sigma)).iloc[41]
    sigma_50 = ewma_volatility(pd.Series(fifty_sigma)).iloc[41]
    assert sigma_5 == sigma_50  # beyond 5 sigma, a shock does not inflate the volatility any further


# Abnormal moves

def test_calm_market_has_no_alert():
    assert check_abnormal_move(make_series(calm_returns(60))).empty


def test_jump_that_persists_is_flagged_as_not_reverted():
    returns = calm_returns(60)
    returns[40] = 0.08  # +8 % when the market usually moves 1 %
    issues = check_abnormal_move(make_series(returns))
    assert len(issues) == 1
    assert "reverted_next_day=no" in issues["detail"].iloc[0]


def test_spike_that_comes_back_is_flagged_as_reverted():
    returns = calm_returns(60)
    returns[40], returns[41] = 0.08, -0.08  # a typical bad print: up one day, back the next
    issues = check_abnormal_move(make_series(returns))
    assert "reverted_next_day=yes" in issues["detail"].iloc[0]


def test_no_forecast_during_warmup():
    sigma = ewma_volatility(pd.Series(calm_returns(40)))
    assert sigma.iloc[:WARMUP_DAYS].isna().all()

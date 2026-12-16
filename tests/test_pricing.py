"""Option pricing, checked three independent ways: textbook values, put-call parity, Monte Carlo."""

from math import exp, sqrt

import numpy as np
import pytest

from commodity_desk.pricing import black76_price, black_scholes_price


def test_textbook_value():
    # Hull, Options, Futures, and Other Derivatives: put on a crude oil future,
    # F = K = 20, four months, r = 9 %, sigma = 25 %. The book gives 1.12 (1.1166 unrounded).
    assert black76_price(20, 20, 4 / 12, 0.09, 0.25, "put") == pytest.approx(1.1166, abs=1e-4)


def test_brent_example_of_the_notes():
    # Brent June 2027 at the money, 15 December 2026: both call and put are worth 6.21 $.
    for kind in ("call", "put"):
        assert black76_price(78.60, 78.60, 0.373, 0.0414, 0.33, kind) == pytest.approx(6.21, abs=0.01)


@pytest.mark.parametrize("K", [60, 78.6, 90, 120])
def test_put_call_parity(K):
    # A bought call and a sold put pay F_T - K at expiry, so C - P = e^{-rT} (F - K) for any strike.
    F, T, r, sigma = 78.6, 0.373, 0.0414, 0.33
    call = black76_price(F, K, T, r, sigma, "call")
    put = black76_price(F, K, T, r, sigma, "put")
    assert call - put == pytest.approx(exp(-r * T) * (F - K), abs=1e-10)


def test_monte_carlo_agrees():
    # Simulate the future at expiry under the lognormal model and average the discounted payoff.
    F, K, T, r, sigma = 78.6, 90, 0.373, 0.0414, 0.33
    z = np.random.default_rng(seed=0).standard_normal(1_000_000)
    F_T = F * np.exp(-0.5 * sigma**2 * T + sigma * sqrt(T) * z)
    payoffs = np.maximum(F_T - K, 0)
    mc_price = exp(-r * T) * payoffs.mean()
    std_error = exp(-r * T) * payoffs.std() / sqrt(len(payoffs))
    assert abs(black76_price(F, K, T, r, sigma) - mc_price) < 3 * std_error


def test_black_scholes_is_a_special_case():
    # Exercise 7 of the notes: a stock at 100 has forward price 100 e^{rT}; Black-Scholes gives 13.75.
    assert black76_price(100 * exp(0.04), 100, 1, 0.04, 0.30) == pytest.approx(13.7533, abs=1e-4)
    assert black_scholes_price(100, 100, 1, 0.04, 0.30) == pytest.approx(13.7533, abs=1e-4)
    assert black_scholes_price(100, 100, 1, 0.04, 0.30, kind="put") == pytest.approx(9.8322, abs=1e-4)


def test_dividend_lowers_the_call_and_raises_the_put():
    # Exercise 13 of the notes: the same stock paying a 3 % dividend yield.
    assert black_scholes_price(100, 100, 1, 0.04, 0.30, q=0.03) == pytest.approx(12.0027, abs=1e-4)
    assert black_scholes_price(100, 100, 1, 0.04, 0.30, q=0.03, kind="put") == pytest.approx(11.0371, abs=1e-4)


def test_textbook_index_option():
    # Hull: two-month call on an index at 930, strike 900, r = 8 %, dividend yield 3 %, sigma = 20 %: 51.83.
    assert black_scholes_price(930, 900, 2 / 12, 0.08, 0.20, q=0.03) == pytest.approx(51.83, abs=0.01)


@pytest.mark.parametrize("q", [0.0, 0.03, 0.11])
def test_spot_put_call_parity(q):
    # C - P = S e^{-qT} - K e^{-rT}; with q a foreign rate this is the currency case (Garman-Kohlhagen).
    S, K, T, r, sigma = 1.60, 1.55, 4 / 12, 0.08, 0.15
    call = black_scholes_price(S, K, T, r, sigma, q)
    put = black_scholes_price(S, K, T, r, sigma, q, "put")
    assert call - put == pytest.approx(S * exp(-q * T) - K * exp(-r * T), abs=1e-12)


def test_expiry_day_gives_the_intrinsic_value():
    assert black76_price(85, 80, 0, 0.04, 0.3, "call") == 5
    assert black76_price(85, 80, 0, 0.04, 0.3, "put") == 0


@pytest.mark.parametrize(
    "args, message",
    [
        ((78.6, 80, 0.5, 0.04, 0.3, "cal"), "kind"),
        ((-37.63, 20, 0.5, 0.04, 0.3, "call"), "Bachelier"),
        ((78.6, 80, -0.1, 0.04, 0.3, "call"), "expired"),
        ((78.6, 80, 0.5, 0.04, 0.0, "call"), "missing data"),
    ],
)
def test_suspicious_inputs_are_refused(args, message):
    with pytest.raises(ValueError, match=message):
        black76_price(*args)

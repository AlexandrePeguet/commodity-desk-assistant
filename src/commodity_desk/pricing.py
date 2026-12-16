"""Option pricing on futures with the Black (1976) model."""

from math import exp, log, sqrt
from statistics import NormalDist

N = NormalDist().cdf  # cumulative distribution function of the standard normal law


def black76_price(F: float, K: float, T: float, r: float, sigma: float, kind: str = "call") -> float:
    """Price of a European call or put on a futures contract.

    F: futures price today, K: strike, T: time to expiry in years,
    r: risk-free rate (continuously compounded), sigma: annual volatility of F.
    """
    if kind not in ("call", "put"):
        raise ValueError(f"kind must be 'call' or 'put', not {kind!r}")
    if F <= 0 or K <= 0:
        raise ValueError("Black 76 needs positive prices (for negative prices, use the Bachelier model)")
    if T < 0:
        raise ValueError("T is negative: the option has already expired")
    if sigma <= 0:
        raise ValueError("sigma must be positive: a zero volatility is most likely missing data")

    if T == 0:  # expiry day: the option is worth what exercising it pays
        return max(F - K, 0) if kind == "call" else max(K - F, 0)

    discount = exp(-r * T)
    d1 = (log(F / K) + 0.5 * sigma**2 * T) / (sigma * sqrt(T))
    d2 = d1 - sigma * sqrt(T)

    if kind == "call":
        return discount * (F * N(d1) - K * N(d2))
    return discount * (K * N(-d2) - F * N(-d1))


def black_scholes_price(
    S: float, K: float, T: float, r: float, sigma: float, q: float = 0.0, kind: str = "call"
) -> float:
    """Price of a European option on a spot underlying that pays a continuous yield q.

    q = 0: stock without dividend (Black-Scholes); q = dividend yield: stock or index (Merton);
    q = foreign interest rate: currency (Garman-Kohlhagen). A commodity spot does not fit here,
    because its convenience yield is not observable: price the option on its future instead.
    """
    F = S * exp((r - q) * T)  # forward price: carry at r, minus what holding the asset pays
    return black76_price(F, K, T, r, sigma, kind)

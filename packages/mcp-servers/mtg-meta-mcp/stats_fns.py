"""Statistical helpers ported from mtg-meta-analyzer.

Source: https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/algorithms/statistics.ts
License: MIT. This file is a Python rewrite of that TypeScript module.
"""

from __future__ import annotations

import math

from constants import (
    BETA_CF_EPS,
    BETA_CF_FPMIN,
    BETA_CF_MAX_ITER,
    BETA_QUANTILE_MAX_ITER,
    BETA_QUANTILE_TOLERANCE,
    CREDIBLE_ALPHA,
    FACTORIAL_CACHE_LIMIT,
    FISHER_EXTREME_EPS,
    LANCZOS_G,
    PDF_LOG_FLOOR,
    SIGNIFICANCE_LOOSE,
    SIGNIFICANCE_MEDIUM,
    SIGNIFICANCE_STRICT,
    SIMPSON_STEPS,
)

LANCZOS_COEFFS = (
    0.99999999999980993,
    676.5203681218851,
    -1259.1392167224028,
    771.32342877765313,
    -176.61502916214059,
    12.507343278686905,
    -0.13857109526572012,
    9.9843695780195716e-6,
    1.5056327351493116e-7,
)
_LN_FACTORIAL_CACHE: dict[int, float] = {}


def ln_gamma(z: float) -> float:
    if z < 0.5:
        return math.log(math.pi / math.sin(math.pi * z)) - ln_gamma(1 - z)
    z -= 1
    total = LANCZOS_COEFFS[0]
    for i in range(1, LANCZOS_G + 2):
        total += LANCZOS_COEFFS[i] / (z + i)
    t = z + LANCZOS_G + 0.5
    return 0.5 * math.log(2 * math.pi) + (z + 0.5) * math.log(t) - t + math.log(total)


def ln_factorial(n: int) -> float:
    if n < 0:
        return math.nan
    if n <= 1:
        return 0.0
    cached = _LN_FACTORIAL_CACHE.get(n)
    if cached is not None:
        return cached
    value = ln_gamma(n + 1)
    if n < FACTORIAL_CACHE_LIMIT:
        _LN_FACTORIAL_CACHE[n] = value
    return value


def _ln_beta(a: float, b: float) -> float:
    return ln_gamma(a) + ln_gamma(b) - ln_gamma(a + b)


def _betacf(a: float, b: float, x: float) -> float:
    qab = a + b
    qap = a + 1
    qam = a - 1
    c = 1.0
    d = 1 - (qab * x) / qap
    if abs(d) < BETA_CF_FPMIN:
        d = BETA_CF_FPMIN
    d = 1 / d
    h = d
    for m in range(1, BETA_CF_MAX_ITER + 1):
        m2 = 2 * m
        aa = (m * (b - m) * x) / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        if abs(d) < BETA_CF_FPMIN:
            d = BETA_CF_FPMIN
        c = 1 + aa / c
        if abs(c) < BETA_CF_FPMIN:
            c = BETA_CF_FPMIN
        d = 1 / d
        h *= d * c
        aa = -((a + m) * (qab + m) * x) / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        if abs(d) < BETA_CF_FPMIN:
            d = BETA_CF_FPMIN
        c = 1 + aa / c
        if abs(c) < BETA_CF_FPMIN:
            c = BETA_CF_FPMIN
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < BETA_CF_EPS:
            break
    return h


def beta_regularized(x: float, a: float, b: float) -> float:
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    if x > (a + 1) / (a + b + 2):
        return 1 - beta_regularized(1 - x, b, a)
    ln_prefactor = a * math.log(x) + b * math.log(1 - x) - _ln_beta(a, b)
    return (math.exp(ln_prefactor) * _betacf(a, b, x)) / a


def beta_cdf(x: float, a: float, b: float) -> float:
    return beta_regularized(x, a, b)


def beta_quantile(p: float, a: float, b: float) -> float:
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    lo = 0.0
    hi = 1.0
    for _ in range(BETA_QUANTILE_MAX_ITER):
        mid = (lo + hi) / 2
        if beta_cdf(mid, a, b) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo < BETA_QUANTILE_TOLERANCE:
            break
    return (lo + hi) / 2


def credible_interval(wins: int, losses: int, alpha: float = CREDIBLE_ALPHA) -> dict[str, float]:
    a = 1 + wins
    b = 1 + losses
    return {
        "mean": a / (a + b),
        "lower": beta_quantile(alpha / 2, a, b),
        "upper": beta_quantile(1 - alpha / 2, a, b),
    }


def _hypergeometric_ln_pmf(k: int, successes: int, draws: int, population: int) -> float:
    return (
        ln_factorial(successes)
        - ln_factorial(k)
        - ln_factorial(successes - k)
        + ln_factorial(population - successes)
        - ln_factorial(draws - k)
        - ln_factorial(population - successes - draws + k)
        - ln_factorial(population)
        + ln_factorial(draws)
        + ln_factorial(population - draws)
    )


def fisher_exact_test(
    group_wins: int, group_losses: int, base_wins: int, base_losses: int
) -> float:
    population = group_wins + group_losses + base_wins + base_losses
    successes = group_wins + base_wins
    draws = group_wins + group_losses
    observed = _hypergeometric_ln_pmf(group_wins, successes, draws, population)
    p_value = 0.0
    k_min = max(0, draws - (population - successes))
    k_max = min(draws, successes)
    for k in range(k_min, k_max + 1):
        ln_p = _hypergeometric_ln_pmf(k, successes, draws, population)
        if ln_p <= observed + FISHER_EXTREME_EPS:
            p_value += math.exp(ln_p)
    return min(p_value, 1.0)


def benjamini_hochberg(p_values: list[float]) -> list[float]:
    n = len(p_values)
    if n == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda item: item[1])
    adjusted = [0.0] * n
    cum_min = 1.0
    for rank in range(n, 0, -1):
        original_index, raw = indexed[rank - 1]
        adj = min((raw * n) / rank, cum_min)
        adjusted[original_index] = min(adj, 1.0)
        cum_min = min(cum_min, adjusted[original_index])
    return adjusted


def significance_level(p_value: float) -> int:
    if p_value < SIGNIFICANCE_STRICT:
        return 3
    if p_value < SIGNIFICANCE_MEDIUM:
        return 2
    if p_value < SIGNIFICANCE_LOOSE:
        return 1
    return 0


def prob_a_greater_than_b(wins_a: int, losses_a: int, wins_b: int, losses_b: int) -> float:
    a_a = 1 + wins_a
    b_a = 1 + losses_a
    a_b = 1 + wins_b
    b_b = 1 + losses_b
    step = 1 / SIMPSON_STEPS
    total = 0.0
    for i in range(SIMPSON_STEPS + 1):
        x = i * step
        ln_pdf = (
            (a_a - 1) * math.log(x + PDF_LOG_FLOOR)
            + (b_a - 1) * math.log(1 - x + PDF_LOG_FLOOR)
            - _ln_beta(a_a, b_a)
        )
        pdf_a = math.exp(ln_pdf)
        cdf_b = beta_cdf(x, a_b, b_b)
        if i == 0 or i == SIMPSON_STEPS:
            weight = 1
        elif i % 2 == 0:
            weight = 2
        else:
            weight = 4
        total += weight * cdf_b * pdf_a
    return (step / 3) * total

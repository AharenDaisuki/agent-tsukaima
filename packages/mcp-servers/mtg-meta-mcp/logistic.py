"""Bayesian logistic regression via IRLS and Laplace approximation.

Source: https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/algorithms/logistic-regression.ts
License: MIT. This file is a Python rewrite of that TypeScript module.
"""

from __future__ import annotations

import math

from constants import (
    CI_Z_SCORE,
    INTERCEPT_PRIOR_VARIANCE,
    IRLS_MAX_ITER,
    IRLS_TOLERANCE,
    LOG_FLOOR,
    PERCENT_SCALE,
    PRIOR_VARIANCE,
    UNDERPOWERED_OBS_PER_FEATURE,
    WEIGHT_FLOOR,
)
from linalg import (
    Matrix,
    cholesky_inverse,
    cholesky_solve,
    diag_mat,
    get,
    mat_add,
    xtv,
    xtwx,
    zeros,
)


def sigmoid(value: float) -> float:
    if value >= 0:
        exp_neg = math.exp(-value)
        return 1 / (1 + exp_neg)
    exp_pos = math.exp(value)
    return exp_pos / (1 + exp_pos)


def fit_logistic_regression(
    matrix: Matrix,
    outcomes: list[float],
    feature_names: list[str],
    *,
    prior_variance: float = PRIOR_VARIANCE,
    intercept_prior_variance: float = INTERCEPT_PRIOR_VARIANCE,
    max_iter: int = IRLS_MAX_ITER,
    tolerance: float = IRLS_TOLERANCE,
) -> dict:
    n = matrix.rows
    p = matrix.cols
    warnings: list[str] = []
    if n < p * UNDERPOWERED_OBS_PER_FEATURE:
        warnings.append("Underpowered: fewer than 2 observations per feature")

    lambda_vec = [1 / (intercept_prior_variance if j == 0 else prior_variance) for j in range(p)]
    penalty = diag_mat(lambda_vec)
    beta = [0.0] * p
    converged = False
    iterations = 0

    for iteration in range(max_iter):
        iterations = iteration + 1
        mu, weights = _mean_and_weights(matrix, beta)
        residuals = [outcomes[i] - mu[i] for i in range(n)]
        gradient = xtv(matrix, residuals)
        for j in range(p):
            gradient[j] -= lambda_vec[j] * beta[j]
        hessian = mat_add(xtwx(matrix, weights), penalty)
        try:
            delta = cholesky_solve(hessian, gradient)
        except ValueError:
            warnings.append("Hessian not positive definite; stopping early")
            break
        max_change = 0.0
        for j in range(p):
            beta[j] += delta[j]
            max_change = max(max_change, abs(delta[j]))
        if max_change < tolerance:
            converged = True
            break

    mu_final, weights_final = _mean_and_weights(matrix, beta)
    hessian_final = mat_add(xtwx(matrix, weights_final), penalty)
    try:
        covariance = cholesky_inverse(hessian_final)
    except ValueError:
        warnings.append("Could not compute posterior covariance")
        covariance = zeros(p, p)

    y_mean = sum(outcomes) / n
    ll_null = 0.0
    ll_model = 0.0
    for i in range(n):
        ll_null += outcomes[i] * math.log(y_mean + LOG_FLOOR) + (1 - outcomes[i]) * math.log(
            1 - y_mean + LOG_FLOOR
        )
        ll_model += outcomes[i] * math.log(mu_final[i] + LOG_FLOOR) + (1 - outcomes[i]) * math.log(
            1 - mu_final[i] + LOG_FLOOR
        )
    pseudo_r2 = 1 - ll_model / ll_null if ll_null != 0 else 0.0

    coefficients = []
    for j in range(1, p):
        se = math.sqrt(max(0.0, get(covariance, j, j)))
        coef = beta[j]
        coefficients.append(
            {
                "name": feature_names[j],
                "coefficient": coef,
                "se": se,
                "lower": coef - CI_Z_SCORE * se,
                "upper": coef + CI_Z_SCORE * se,
                "impact_score": round(math.tanh(coef / 2) * PERCENT_SCALE),
            }
        )
    return {
        "coefficients": coefficients,
        "intercept": beta[0],
        "baseline_win_prob": sigmoid(beta[0]),
        "pseudo_r2": pseudo_r2,
        "n_observations": n,
        "n_features": p - 1,
        "converged": converged,
        "iterations": iterations,
        "warnings": warnings,
    }


def _mean_and_weights(matrix: Matrix, beta: list[float]) -> tuple[list[float], list[float]]:
    mu = [0.0] * matrix.rows
    weights = [0.0] * matrix.rows
    for i in range(matrix.rows):
        eta = 0.0
        for j in range(matrix.cols):
            eta += matrix.data[i * matrix.cols + j] * beta[j]
        mu[i] = sigmoid(eta)
        weights[i] = mu[i] * (1 - mu[i])
        if weights[i] < WEIGHT_FLOOR:
            weights[i] = WEIGHT_FLOOR
    return mu, weights

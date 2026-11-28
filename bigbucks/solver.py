"""Unconstrained two-fund mean-variance (Merton 1972).

Solves min w'Σw subject to 1'w = 1 and μ'w = r* via the KKT linear system.
Short sales are allowed; callers must label that on the chart.
"""

from __future__ import annotations

import numpy as np


class FrontierError(Exception):
    pass


def _validated_covariance(cov: np.ndarray, n: int) -> np.ndarray:
    cov = np.asarray(cov, dtype=float)
    if cov.shape != (n, n):
        raise FrontierError("Covariance shape does not match expected returns.")
    if not np.all(np.isfinite(cov)):
        raise FrontierError("Covariance contains non-finite values.")
    condition = float(np.linalg.cond(cov))
    if not np.isfinite(condition) or condition > 1e10:
        raise FrontierError("Covariance is singular or too ill-conditioned for a stable frontier.")
    return cov


def global_min_variance(cov: np.ndarray) -> tuple[np.ndarray, float]:
    """Return (weights, sigma) for the global minimum-variance portfolio."""
    cov0 = np.asarray(cov, dtype=float)
    n = cov0.shape[0]
    cov = _validated_covariance(cov0, n)
    ones = np.ones(n, dtype=float)
    try:
        raw = np.linalg.solve(cov, ones)
    except np.linalg.LinAlgError as exc:
        raise FrontierError("Covariance is singular at the global minimum.") from exc
    denom = float(ones @ raw)
    if abs(denom) < 1e-15:
        raise FrontierError("Global minimum-variance denominator is numerically zero.")
    weights = raw / denom
    variance = float(weights @ cov @ weights)
    if variance < 0 and variance > -1e-12:
        variance = 0.0
    if variance < 0:
        raise FrontierError("Numerical variance was negative.")
    return weights, float(np.sqrt(variance))


def min_variance_weights(
    cov: np.ndarray, mu: np.ndarray, target_return: float
) -> tuple[np.ndarray, float]:
    """Return (weights, sigma) at the unconstrained min-variance mix for r*."""
    mu = np.asarray(mu, dtype=float).reshape(-1)
    n = mu.shape[0]
    if not np.all(np.isfinite(mu)):
        raise FrontierError("Expected returns contain non-finite values.")
    cov = _validated_covariance(cov, n)
    kkt = np.zeros((n + 2, n + 2), dtype=float)
    kkt[:n, :n] = cov
    kkt[:n, n] = 1.0
    kkt[:n, n + 1] = mu
    kkt[n, :n] = 1.0
    kkt[n + 1, :n] = mu
    rhs = np.zeros(n + 2, dtype=float)
    rhs[n] = 1.0
    rhs[n + 1] = float(target_return)
    try:
        sol = np.linalg.solve(kkt, rhs)
    except np.linalg.LinAlgError as exc:
        raise FrontierError("Mean-variance system is singular at this target.") from exc
    weights = sol[:n]
    variance = float(weights @ cov @ weights)
    if variance < 0 and variance > -1e-12:
        variance = 0.0
    if variance < 0:
        raise FrontierError("Numerical variance was negative.")
    return weights, float(np.sqrt(variance))


def frontier_curve(cov: np.ndarray, mu: np.ndarray, points: int = 25) -> list[tuple[float, float]]:
    """Grid target returns between min(μ) and max(μ). Drops singular points."""
    mu = np.asarray(mu, dtype=float).reshape(-1)
    lo, hi = float(np.min(mu)), float(np.max(mu))
    if not np.isfinite(lo) or hi - lo < 1e-12:
        return []
    targets = np.linspace(lo, hi, points)
    curve = []
    for target in targets:
        try:
            _, sigma = min_variance_weights(cov, mu, float(target))
        except FrontierError:
            continue
        if np.isfinite(sigma):
            curve.append((float(sigma), float(target)))
    return curve

"""Unconstrained two-fund mean-variance analytics (Merton 1972).

The covariance system is solved once and reused for every target return.
Short sales are allowed; callers must label that on charts.
"""

from __future__ import annotations

lazy import numpy as np


class FrontierError(Exception):
    pass


def _validated_covariance(cov: np.ndarray, n: int) -> np.ndarray:
    cov = np.asarray(cov, dtype=float)
    if cov.shape != (n, n):
        raise FrontierError("Covariance shape does not match expected returns.")
    if not np.all(np.isfinite(cov)):
        raise FrontierError("Covariance contains non-finite values.")
    if not np.allclose(cov, cov.T, rtol=1e-10, atol=1e-12):
        raise FrontierError("Covariance matrix is not symmetric.")
    scale = max(1.0, float(np.max(np.abs(np.diag(cov)))))
    try:
        eig_min = float(np.linalg.eigvalsh(cov)[0])
    except np.linalg.LinAlgError as exc:
        raise FrontierError("Could not factor covariance matrix.") from exc
    if eig_min < -1e-10 * scale:
        raise FrontierError("Covariance matrix is not positive semidefinite.")
    condition = float(np.linalg.cond(cov))
    if not np.isfinite(condition) or condition > 1e10:
        raise FrontierError("Covariance is singular or too ill-conditioned for a stable frontier.")
    return cov


def _inputs(cov: np.ndarray, mu: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mu = np.asarray(mu, dtype=float).reshape(-1)
    if mu.ndim != 1 or mu.size < 1 or not np.all(np.isfinite(mu)):
        raise FrontierError("Expected returns must be finite one-dimensional values.")
    return _validated_covariance(cov, mu.size), mu


def _frontier_system(
    cov: np.ndarray, mu: np.ndarray
) -> tuple[np.ndarray, np.ndarray, float, float, float, float]:
    """Solve Σx=1 and Σy=μ once; return x, y, A, B, C, D."""
    cov, mu = _inputs(cov, mu)
    ones = np.ones(mu.size, dtype=float)
    rhs = np.column_stack((ones, mu))
    try:
        x, y = np.linalg.solve(cov, rhs).T
    except np.linalg.LinAlgError as exc:
        raise FrontierError("Covariance is singular at the frontier minimum.") from exc
    a = float(ones @ x)
    b = float(ones @ y)
    c = float(mu @ y)
    d = a * c - b * b
    if a <= 0 or not np.isfinite(a):
        raise FrontierError("Covariance does not produce a positive minimum variance.")
    if d <= 1e-15 or not np.isfinite(d):
        raise FrontierError("Expected returns are too degenerate for a stable frontier.")
    return x, y, a, b, c, d


def global_min_variance(cov: np.ndarray) -> tuple[np.ndarray, float]:
    """Return (weights, sigma) for the global minimum-variance portfolio."""
    cov0 = np.asarray(cov, dtype=float)
    cov = _validated_covariance(cov0, cov0.shape[0] if cov0.ndim == 2 else -1)
    ones = np.ones(cov.shape[0], dtype=float)
    try:
        x = np.linalg.solve(cov, ones)
    except np.linalg.LinAlgError as exc:
        raise FrontierError("Covariance is singular at the global minimum.") from exc
    denom = float(ones @ x)
    if denom <= 0 or not np.isfinite(denom):
        raise FrontierError("Covariance does not produce a positive minimum variance.")
    weights = x / denom
    variance = max(0.0, float(weights @ cov @ weights))
    return weights, float(np.sqrt(variance))


def min_variance_weights(
    cov: np.ndarray, mu: np.ndarray, target_return: float
) -> tuple[np.ndarray, float]:
    """Return (weights, sigma) at the unconstrained min-variance mix for r*."""
    x, y, a, b, c, d = _frontier_system(cov, mu)
    r = float(target_return)
    if not np.isfinite(r):
        raise FrontierError("Target return must be finite.")
    weights = x * ((c - b * r) / d) + y * ((a * r - b) / d)
    variance = max(0.0, float(weights @ cov @ weights))
    return weights, float(np.sqrt(variance))


def frontier_curve(cov: np.ndarray, mu: np.ndarray, points: int = 41) -> list[tuple[float, float]]:
    """Frontier around the global minimum, with one covariance factorization."""
    mu = np.asarray(mu, dtype=float).reshape(-1)
    if mu.size < 2 or not np.all(np.isfinite(mu)):
        return []
    try:
        _x, _y, a, b, c, d = _frontier_system(cov, mu)
    except FrontierError:
        return []
    gmv_return = b / a
    span = max(float(np.max(np.abs(mu - gmv_return))), 1e-4)
    lo = min(float(np.min(mu)), gmv_return - span)
    hi = max(float(np.max(mu)), gmv_return + span)
    curve = []
    for r in np.linspace(lo, hi, points):
        # Two-fund closed form: sigma^2(r) = (Ar^2 - 2Br + C) / D.
        variance = max(0.0, float((a * r * r - 2.0 * b * r + c) / d))
        sigma = float(np.sqrt(variance))
        if np.isfinite(sigma):
            curve.append((sigma, float(r)))
    return curve

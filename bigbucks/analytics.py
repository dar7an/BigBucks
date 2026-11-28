"""Single portfolio-analytics engine used by user and admin views.

Formulas (equity book only; cash is excluded from weights):

Daily simple return
    r_{i,t} = P_{i,t} / P_{i,t-1} − 1
    P is adjusted close, sorted by date ascending, inner-joined across tickers.

Mark-to-market weight
    w_i = q_i P_i / Σ_j q_j P_j
    P_i is the last available adj close for i. Solver weights are never
    substituted for these unless a caller explicitly supplies weights.

Portfolio daily return (constant current weights)
    r_{p,t} = Σ_i w_i r_{i,t}

Back-cast return (current weights, rebalanced daily)
    R_p = Π_t (1 + r_{p,t}) − 1

Mean historical return (annualized)
    μ_p = mean(r_{p,t}) × 252

Holdings volatility (annualized)
    Σ = Cov(r_d) × 252          # pandas sample covariance, ddof=1
    σ_p = √(w′ Σ w)

Sharpe ratio (annualized, CFA daily convention)
    sharpe = (mean(r_d) − r_f/252) / std(r_d, ddof=1) × √252

Cumulative return series (charts)
    C_t = P_t / P_0 − 1

Minimum-variance frontier
    Unconstrained two-fund mean-variance (Merton 1972). Shorts allowed.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

lazy import numpy as np
lazy import pandas as pd

from .solver import FrontierError, frontier_curve, global_min_variance

TRADING_DAYS = 252
MIN_OVERLAPPING_RETURNS = 60


def _as_float_series(values: Mapping[str, float] | pd.Series) -> pd.Series:
    if isinstance(values, pd.Series):
        return values.astype(float)
    return pd.Series(values, dtype=float)


def daily_returns(prices: Sequence[float] | np.ndarray | pd.Series) -> np.ndarray:
    """Simple returns on a chronological price series, skipping invalid pairs."""
    p = np.asarray(prices, dtype=float)
    if p.size < 2:
        return np.array([], dtype=float)
    valid = np.isfinite(p) & (p > 0)
    pairs = valid[:-1] & valid[1:]
    if not np.any(pairs):
        return np.array([], dtype=float)
    previous = p[:-1][pairs]
    current = p[1:][pairs]
    return (current / previous - 1.0).astype(float, copy=False)


def cumulative_from_t0(prices: Sequence[float] | np.ndarray) -> np.ndarray:
    """C_t = P_t / P_0 − 1. First observation is 0."""
    p = np.asarray(prices, dtype=float)
    if p.size == 0 or not np.all(np.isfinite(p)) or np.any(p <= 0):
        return np.array([], dtype=float)
    return p / p[0] - 1.0


def mark_to_market_weights(
    quantities: Mapping[str, float], last_prices: Mapping[str, float]
) -> pd.Series:
    """w_i = q_i P_i / Σ q_j P_j. Drops names with missing or non-positive value."""
    q = _as_float_series(quantities)
    p = _as_float_series(last_prices)
    aligned = pd.concat([q.rename("q"), p.rename("p")], axis=1).dropna()
    value = aligned["q"] * aligned["p"]
    value = value[np.isfinite(value) & (value > 0)]
    total = float(value.sum())
    if total <= 0:
        return pd.Series(dtype=float)
    return value / total


def annualized_sharpe(
    daily: Sequence[float] | np.ndarray, rf_annual: float, periods: int = TRADING_DAYS
) -> float | None:
    r = np.asarray(daily, dtype=float)
    r = r[np.isfinite(r)]
    if r.size < 2:
        return None
    std = float(r.std(ddof=1))
    if not np.isfinite(std) or std < 1e-12:
        return None
    return (float(r.mean()) - rf_annual / periods) / std * np.sqrt(periods)


def holding_period_return(daily: Sequence[float] | np.ndarray) -> float | None:
    r = np.asarray(daily, dtype=float)
    r = r[np.isfinite(r)]
    if r.size == 0:
        return None
    if np.any(r <= -1.0):
        return float(np.prod(1.0 + r) - 1.0)
    # log1p/expm1 avoids losing precision for many small daily returns.
    return float(np.expm1(np.sum(np.log1p(r), dtype=np.float64)))


def _iso_day(value) -> str:
    """Normalize a date-like index value to YYYY-MM-DD without pandas.to_datetime."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value)[:10]
    return date.fromisoformat(text).isoformat()


def price_frame(
    series_by_ticker: Mapping[str, pd.Series],
    lookback_days: int = 365,
    end: date | None = None,
) -> pd.DataFrame:
    """Inner-join adj-close series, chronological, ending at the data end by default."""
    frames = []
    for ticker, series in series_by_ticker.items():
        s = series.copy()
        s.index = [_iso_day(i) for i in s.index]
        s = s[~s.index.duplicated(keep="last")].sort_index()
        s = pd.to_numeric(s, errors="coerce")
        s = s[np.isfinite(s) & (s > 0)]
        s.name = ticker
        frames.append(s)
    if not frames:
        return pd.DataFrame()
    df = pd.concat(frames, axis=1, join="inner").dropna(how="any")
    if df.empty:
        return df
    end_iso = end.isoformat() if end is not None else str(df.index.max())
    cutoff = (date.fromisoformat(end_iso) - timedelta(days=lookback_days)).isoformat()
    df = df[(df.index <= end_iso) & (df.index >= cutoff)]
    return df.sort_index()


def returns_frame(prices: pd.DataFrame) -> pd.DataFrame:
    return prices.pct_change(fill_method=None).dropna(how="any")


@dataclass
class MetricsReport:
    tickers: list[str]
    weights: list[float]
    last_prices: list[float]
    quantities: list[float]
    market_values: list[float]
    correlation: list[list[float]]
    covariance_annual: list[list[float]]
    expected_returns: list[float]
    portfolio_return_annual: float | None
    portfolio_vol_annual: float | None
    holding_period_return: float | None
    sharpe: float | None
    rf_annual: float
    n_obs: int
    lookback_days: int
    window_start: str
    window_end: str
    excluded_tickers: list[str]
    frontier: list[tuple[float, float]] = field(default_factory=list)
    gmv_point: tuple[float, float] | None = None
    notes: str = ""

    def to_template(self) -> dict:
        return {
            "tickers": self.tickers,
            "weight_vector": self.weights,
            "last_prices": self.last_prices,
            "quantities": self.quantities,
            "market_values": self.market_values,
            "correlation_matrix": self.correlation,
            "covariance_matrix": self.covariance_annual,
            "expected_returns": self.expected_returns,
            "portfolio_return": self.portfolio_return_annual,
            "portfolio_volatility": self.portfolio_vol_annual,
            "holding_period_return": self.holding_period_return,
            "sharpe_ratio": self.sharpe,
            "rf_annual": self.rf_annual,
            "n_obs": self.n_obs,
            "lookback_days": self.lookback_days,
            "window_start": self.window_start,
            "window_end": self.window_end,
            "excluded_tickers": self.excluded_tickers,
            "returns_volatilities": self.frontier,
            "gmv_point": self.gmv_point,
            "notes": self.notes,
        }


def compute_metrics(
    quantities: Mapping[str, float],
    series_by_ticker: Mapping[str, pd.Series],
    last_prices: Mapping[str, float],
    rf_annual: float,
    lookback_days: int = 365,
    *,
    explicit_weights: Mapping[str, float] | None = None,
) -> MetricsReport:
    """Build the full report for a set of holdings. Requires ≥2 names with prices."""
    if explicit_weights is None:
        weights = mark_to_market_weights(quantities, last_prices)
    else:
        weights = _as_float_series(explicit_weights)
        weights = weights[np.isfinite(weights) & (weights > 0)]
    tickers = [t for t in weights.index if t in series_by_ticker]
    excluded = sorted(t for t in quantities if t not in tickers)
    if len(tickers) < 2:
        raise ValueError("Need at least two holdings with prices to compute metrics.")
    weights = weights.loc[tickers]
    weights = weights / weights.sum()
    prices = price_frame({t: series_by_ticker[t] for t in tickers}, lookback_days=lookback_days)
    if prices.shape[0] < MIN_OVERLAPPING_RETURNS + 1:
        raise ValueError(
            f"Need at least {MIN_OVERLAPPING_RETURNS} overlapping return observations. Add holdings or seed prices."
        )
    rets = returns_frame(prices)
    w = weights.reindex(rets.columns).to_numpy(dtype=float)
    returns_np = rets.to_numpy(dtype=float, copy=True)
    rp = returns_np @ w
    # The inner join has no missing values, so NumPy can use one contiguous pass
    # for mean/covariance instead of pandas' column-wise missing-value machinery.
    if not np.all(np.isfinite(returns_np)):
        raise ValueError("Need finite returns in every holding to compute stable metrics.")
    if np.any(np.var(returns_np, axis=0, ddof=1) <= 0.0):
        raise ValueError("Need return variation in every holding to compute stable metrics.")
    mu_daily_np = returns_np.mean(axis=0)
    cov_daily_np = np.cov(returns_np, rowvar=False, ddof=1)
    corr_np = np.corrcoef(returns_np, rowvar=False)
    cov_np = cov_daily_np * TRADING_DAYS
    mu_np = mu_daily_np * TRADING_DAYS
    sigma_p = float(np.sqrt(w @ cov_np @ w))
    mu_p = float(w @ mu_np)
    frontier = frontier_curve(cov_np, mu_np)
    try:
        gmv_weights, gmv_sigma = global_min_variance(cov_np)
        gmv_point = (gmv_sigma, float(gmv_weights @ mu_np))
    except FrontierError:
        gmv_point = None
    qty = [float(quantities[t]) for t in tickers]
    last = [float(last_prices[t]) for t in tickers]
    values = [q * p for q, p in zip(qty, last, strict=False)]
    window_start = str(prices.index.min())
    window_end = str(prices.index.max())
    notes = (
        "Sharpe is annualized from daily simple returns "
        f"(mean − r_f/{TRADING_DAYS}) / σ × √{TRADING_DAYS}. "
        "Back-cast return uses current weights rebalanced daily; it is not realized account performance. "
        "The minimum-variance frontier is unconstrained and short sales are allowed. "
        "Your book uses mark-to-market holdings weights, not the optimizer."
    )
    if not frontier:
        notes += " No stable frontier could be drawn because the covariance matrix is singular or ill-conditioned."
    return MetricsReport(
        tickers=tickers,
        weights=[float(weights[t]) for t in tickers],
        last_prices=last,
        quantities=qty,
        market_values=values,
        correlation=np.asarray(corr_np).tolist(),
        covariance_annual=np.asarray(cov_np).tolist(),
        expected_returns=[float(x) for x in mu_np],
        portfolio_return_annual=mu_p,
        portfolio_vol_annual=sigma_p if np.isfinite(sigma_p) else None,
        holding_period_return=holding_period_return(rp),
        sharpe=annualized_sharpe(rp, rf_annual),
        rf_annual=rf_annual,
        n_obs=int(rets.shape[0]),
        lookback_days=lookback_days,
        window_start=window_start,
        window_end=window_end,
        excluded_tickers=excluded,
        frontier=frontier,
        gmv_point=gmv_point,
        notes=notes,
    )


def series_from_rows(rows: Iterable[Mapping]) -> pd.Series:
    """Build a chronological adj-close series from historic_prices rows."""
    dates = []
    prices = []
    for row in rows:
        dates.append(_iso_day(row["closing_date"]))
        prices.append(float(row["adj_close_price"]))
    s = pd.Series(prices, index=dates, dtype=float)
    return s[~s.index.duplicated(keep="last")].sort_index()


def aligned_pair(
    a_dates: Sequence[str],
    a_prices: Sequence[float],
    b_dates: Sequence[str],
    b_prices: Sequence[float],
) -> dict:
    """Inner-join two series and return t0 cumulative plus daily returns."""
    a_map = {_iso_day(d): float(p) for d, p in zip(a_dates, a_prices, strict=False)}
    b_map = {_iso_day(d): float(p) for d, p in zip(b_dates, b_prices, strict=False)}
    dates = sorted(set(a_map) & set(b_map))
    if not dates:
        return {
            "dates": [],
            "a_cum": [],
            "b_cum": [],
            "a_daily": [],
            "b_daily": [],
            "daily_dates": [],
        }
    a_p = np.array([a_map[d] for d in dates], dtype=float)
    b_p = np.array([b_map[d] for d in dates], dtype=float)
    a_d = daily_returns(a_p)
    b_d = daily_returns(b_p)
    return {
        "dates": dates,
        "a_cum": np.round(cumulative_from_t0(a_p), 6).tolist(),
        "b_cum": np.round(cumulative_from_t0(b_p), 6).tolist(),
        "a_daily": np.round(a_d, 6).tolist(),
        "b_daily": np.round(b_d, 6).tolist(),
        "daily_dates": dates[1:],
    }

# Portfolio math

This document defines the calculations shown by user and administrator metrics.
The implementation lives in `bigbucks/analytics.py` and `bigbucks/solver.py`.

## Input data

For each ticker, BigBucks uses adjusted-close prices sorted by date. Dates are
inner-joined across tickers so every asset in a calculation has a price on the
same dates. The default window ends at the latest stored price date, not at the
wall-clock date, and looks back 365 calendar days.

Prices must be positive and finite. Metrics require at least two holdings and
at least 60 overlapping return observations.

## Returns

Daily simple return:

```text
r(i,t) = P(i,t) / P(i,t-1) - 1
```

Metrics use consecutive rows in the inner-joined common-date matrix. BigBucks
never forward-fills or fabricates missing prices. If a source series omits a
date, the next return can span more than one calendar day. The standalone
`daily_returns` helper skips explicit invalid adjacent pairs instead of crossing
an invalid value.

Portfolio daily return uses fixed current weights:

```text
r(p,t) = sum_i w(i) r(i,t)
```

## Weights

Current mark-to-market weight:

```text
w(i) = shares(i) x last_price(i) / sum_j shares(j) x last_price(j)
```

Cash is excluded from this vector. These are the user's actual current holdings
weights; optimizer weights are never silently substituted.

The administrator system-analysis view uses equal weights across unique tickers
held by users. It is not a market portfolio.

## Compounded return

The displayed back-cast return is:

```text
product_t(1 + r(p,t)) - 1
```

It assumes today's weights were rebalanced every day in the past. It is not the
realized performance of the account.

The implementation uses `log1p` and `expm1` when possible. This preserves
precision when compounding many very small daily returns.

## Annualization

BigBucks uses 252 trading days per year:

```text
annual mean return = mean(daily return) x 252
annual covariance  = sample covariance(daily returns, ddof=1) x 252
```

Portfolio volatility is:

```text
sigma(p) = sqrt(w' Sigma w)
```

Returns, means, covariance, and correlation are computed with vectorized NumPy
operations after the inner join. Because the joined matrix has no missing
values, the calculation avoids pandas' column-wise missing-value machinery.

## Sharpe ratio

```text
sharpe = (mean_daily_return - risk_free_rate / 252)
         / sample_daily_volatility
         x sqrt(252)
```

The risk-free rate is configured as an annual decimal. Sharpe is not shown when
there are too few returns or volatility is numerically zero.

## Mean-variance frontier

The frontier is the unconstrained two-fund mean-variance solution. It solves
linear systems derived from:

```text
minimize   w' Sigma w
subject to 1'w = 1
           mu'w = target_return
```

Short sales are allowed. The chart states this assumption.

The solver validates that covariance input is finite, symmetric, positive
semidefinite, and sufficiently well conditioned. It solves the covariance system
once, reuses the resulting coefficients across frontier points, and evaluates
frontier variance with the closed-form two-fund equation. Degenerate expected
returns and unstable covariance matrices produce an explanatory empty frontier
rather than a misleading chart.

## Limitations

These calculations are appropriate for teaching, not for production investment
decisions:

- Historical mean and covariance are noisy estimates, not forecasts.
- The frontier allows unlimited shorting and leverage.
- There are no transaction costs, taxes, constraints, or borrowing costs.
- Adjusted-close quality depends on the market-data source.
- The back-cast return is a fixed-weight teaching construction.
- The administrator system view is an equal-weight teaching aggregate.

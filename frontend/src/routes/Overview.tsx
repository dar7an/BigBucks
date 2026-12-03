import {useCallback, useMemo, useState} from 'react';
import {Link} from 'react-router';
import {api} from '../api';
import {usePortfolio} from '../portfolio';
import {LineChart} from '../components/LineChart';
import {Segmented} from '../components/Segmented';
import {TableScroll} from '../components/TableScroll';
import {EmptyBlock, ErrorBlock, OverviewContentSkeleton, PageHeader, PendingNote, StaleNote, StatusError, StatusLane} from '../components/States';
import {cents, dateTime, percent, quantity, signedCents, signedPercent, tone} from '../lib/format';
import {useApiData} from '../lib/use-api-data';

type HistoryRange = '1m' | '3m' | '1y' | 'all';

function insightLines(portfolio: NonNullable<ReturnType<typeof usePortfolio>['data']>): string[] {
  if (!portfolio.positions.length) {
    return ['No holdings. Search markets to place a practice order.', `All ${cents(portfolio.cash_cents)} is currently held as cash.`];
  }
  const lines: string[] = [];
  const largest = [...portfolio.positions].sort((a, b) => (b.weight_pct ?? 0) - (a.weight_pct ?? 0))[0];
  if (largest) lines.push(`${largest.ticker} is the largest holding at ${percent(largest.weight_pct)} of invested value.`);
  const cashPct = portfolio.equity_cents ? (portfolio.cash_cents / portfolio.equity_cents) * 100 : 0;
  lines.push(`${percent(cashPct)} of the portfolio is cash.`);
  const movers = portfolio.positions.filter(position => position.day_pnl_cents !== 0).sort((a, b) => Math.abs(b.day_pnl_cents) - Math.abs(a.day_pnl_cents));
  if (movers[0]) lines.push(`${movers[0].ticker} is today's largest position move at ${signedCents(movers[0].day_pnl_cents)}.`);
  const stale = portfolio.positions.filter(position => position.stale).length;
  if (stale) lines.push(`${stale} position${stale === 1 ? ' uses' : 's use'} stale market data.`);
  return lines.slice(0, 4);
}

export function OverviewPage() {
  const portfolioQuery = usePortfolio();
  const [range, setRange] = useState<HistoryRange>('3m');
  const historyLoader = useCallback(() => api.portfolioHistory(range), [range]);
  const historyQuery = useApiData(historyLoader);
  const portfolio = portfolioQuery.data;

  const latestPriceTime = useMemo(() => {
    const times = portfolio?.positions.map(position => position.price_as_of).filter((value): value is string => Boolean(value)) ?? [];
    return times.sort().at(-1) ?? null;
  }, [portfolio]);

  const chartPoints = useMemo(
    () =>
      historyQuery.data?.points.map(point => ({
        date: point.date,
        values: [point.equity_cents, point.benchmark_cents],
      })) ?? [],
    [historyQuery.data],
  );

  return (
    <>
      <PageHeader
        eyebrow="OVERVIEW"
        title="Portfolio"
        meta={latestPriceTime ? `Prices as of ${dateTime(latestPriceTime)}` : 'Practice portfolio'}
      />

      {portfolioQuery.loading && <OverviewContentSkeleton />}
      {portfolioQuery.error && !portfolio && <ErrorBlock error={portfolioQuery.error} onRetry={portfolioQuery.reload} />}
      {portfolio && (
        <>
          <section className="kpi-strip" aria-label="Portfolio summary">
            <div className="kpi">
              <span>Portfolio value</span>
              <strong>{cents(portfolio.equity_cents)}</strong>
            </div>
            <div className="kpi">
              <span>Cash</span>
              <strong>{cents(portfolio.cash_cents)}</strong>
            </div>
            <div className="kpi">
              <span>Day P&amp;L</span>
              <strong className={tone(portfolio.day_pnl_cents)}>{signedCents(portfolio.day_pnl_cents)}</strong>
            </div>
            <div className="kpi">
              <span>Total P&amp;L</span>
              <strong className={`${tone(portfolio.total_pnl_cents)} kpi-total-value`}>
                {signedCents(portfolio.total_pnl_cents)} <small>{signedPercent(portfolio.total_pnl_pct)}</small>
              </strong>
            </div>
          </section>
          <StatusLane>
            {portfolioQuery.error
              ? <StatusError error={portfolioQuery.error} onRetry={portfolioQuery.reload} />
              : portfolio.stale && <StaleNote>Some prices are stale.</StaleNote>}
          </StatusLane>

          <div className="overview-grid">
            <section className="panel chart-panel" aria-labelledby="performance-title">
              <div className="section-heading-row">
                <div>
                  <h2 id="performance-title">Performance</h2>
                  <p className="section-subtitle" aria-hidden={!historyQuery.data || undefined}>
                    {historyQuery.data
                      ? `${signedPercent(historyQuery.data.return_pct)} portfolio · ${signedPercent(historyQuery.data.benchmark_return_pct)} SPY`
                      : '\u00a0'}
                  </p>
                </div>
                <Segmented
                  label="Portfolio history range"
                  value={range}
                  onValueChange={setRange}
                  options={[{value: '1m', label: '1M'}, {value: '3m', label: '3M'}, {value: '1y', label: '1Y'}, {value: 'all', label: 'All'}]}
                />
              </div>
              <StatusLane>
                {historyQuery.error && historyQuery.data
                  ? <StatusError error={historyQuery.error} onRetry={historyQuery.reload} />
                  : historyQuery.refreshing
                    ? <PendingNote>Updating chart…</PendingNote>
                    : historyQuery.data?.stale && <StaleNote>Some historical prices are stale.</StaleNote>}
              </StatusLane>
              <div className="chart-stage">
                {historyQuery.loading && <div className="chart-skeleton" role="status"><span className="sr-only">Loading chart.</span></div>}
                {historyQuery.error && !historyQuery.data && <ErrorBlock error={historyQuery.error} onRetry={historyQuery.reload} />}
                {!historyQuery.loading && historyQuery.data && (
                  <LineChart points={chartPoints} seriesNames={['Portfolio', 'SPY']} dashedSeries={[1]} ariaLabel="Portfolio value compared with the SPY benchmark" />
                )}
              </div>
            </section>

            <aside className="panel insight-panel" aria-labelledby="insights-title">
              <h2 id="insights-title">Insights</h2>
              <ul className="insight-list">
                {insightLines(portfolio).map(line => <li key={line}>{line}</li>)}
              </ul>
              {portfolio.positions.length > 0 && (
                <div className="allocation-block">
                  <h3>Allocation</h3>
                  {portfolio.positions.slice(0, 6).map(position => (
                    <div className="allocation-row" key={position.ticker}>
                      <span>{position.ticker}</span>
                      <span className="allocation-bar" aria-hidden="true"><span style={{width: `${Math.min(100, position.weight_pct ?? 0)}%`}} /></span>
                      <strong>{percent(position.weight_pct)}</strong>
                    </div>
                  ))}
                </div>
              )}
            </aside>
          </div>

          <section className="panel table-panel" aria-labelledby="positions-title">
            <div className="section-heading-row">
              <h2 id="positions-title">Positions</h2>
              <span className="section-subtitle">{portfolio.positions.length} holding{portfolio.positions.length === 1 ? '' : 's'}</span>
            </div>
            {portfolio.positions.length === 0 ? (
              <EmptyBlock action={<Link className="text-action" to="/markets">Search markets</Link>}>
                No holdings. All cash is uninvested.
              </EmptyBlock>
            ) : (
              <TableScroll label="Positions table">
                <table className="responsive-table">
                  <thead>
                    <tr>
                      <th scope="col">Ticker</th>
                      <th scope="col">Name</th>
                      <th scope="col" className="numeric">Shares</th>
                      <th scope="col" className="numeric">Price</th>
                      <th scope="col" className="numeric">Market value</th>
                      <th scope="col" className="numeric">Avg cost</th>
                      <th scope="col" className="numeric">Unrealized</th>
                      <th scope="col" className="numeric">Day P&amp;L</th>
                      <th scope="col" className="numeric">Weight</th>
                    </tr>
                  </thead>
                  <tbody>
                    {portfolio.positions.map(position => (
                      <tr key={position.ticker}>
                        <th scope="row"><Link className="ticker-link" to={`/markets/${encodeURIComponent(position.ticker)}`}>{position.ticker}</Link>{position.corporate_action_frozen ? <span className="stale-marker">corporate-action freeze</span> : position.stale && <span className="stale-marker">stale</span>}</th>
                        <td data-label="Name" className="muted-cell">{position.name || '—'}</td>
                        <td data-label="Shares" className="numeric">{quantity(position.quantity)}</td>
                        <td data-label="Price" className="numeric">{cents(position.price_cents)}</td>
                        <td data-label="Market value" className="numeric strong-cell">{cents(position.market_value_cents)}</td>
                        <td data-label="Avg cost" className="numeric">{cents(position.avg_cost_cents)}</td>
                        <td data-label="Unrealized" className={`numeric ${tone(position.unrealized_pnl_cents)}`}>{signedCents(position.unrealized_pnl_cents)}</td>
                        <td data-label="Day P&L" className={`numeric ${tone(position.day_pnl_cents)}`}>{signedCents(position.day_pnl_cents)}</td>
                        <td data-label="Weight" className="numeric">{percent(position.weight_pct)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableScroll>
            )}
          </section>
        </>
      )}
    </>
  );
}

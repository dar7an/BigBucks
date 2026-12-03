import {useCallback, useEffect, useMemo, useRef, useState} from 'react';
import {Link, useParams} from 'react-router';
import {api} from '../api';
import {usePortfolio} from '../portfolio';
import {LineChart} from '../components/LineChart';
import {OrderTicket} from '../components/OrderTicket';
import {Segmented} from '../components/Segmented';
import {ErrorBlock, PendingNote, StaleNote, StatusError, StatusLane} from '../components/States';
import {cents, dateTime, quantity, signedCents, signedPercent, tone} from '../lib/format';
import {useApiData} from '../lib/use-api-data';

type MarketRange = '1m' | '3m' | '1y' | '5y';

export function MarketDetailPage() {
  const params = useParams();
  const ticker = (params.ticker || '').toUpperCase();
  const [range, setRange] = useState<MarketRange>('1y');
  const portfolioQuery = usePortfolio();
  const loader = useCallback(() => api.market(ticker, range), [ticker, range]);
  const marketQuery = useApiData(loader, ticker);
  const market = marketQuery.data;
  const marketRailRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const rail = marketRailRef.current;
    if (!rail || !market) return;
    const observer = new MutationObserver(mutations => {
      const insertedStep = mutations.some(mutation =>
        Array.from(mutation.addedNodes).some(node =>
          node instanceof HTMLElement && Boolean(node.matches('.review-box, .form-message-success') || node.querySelector('.review-box, .form-message-success')),
        ),
      );
      if (!insertedStep) return;
      const target = rail.querySelector('.review-box h3, .form-message-success');
      if (target instanceof HTMLElement) {
        target.tabIndex = -1;
        target.focus();
      }
    });
    observer.observe(rail, {childList: true, subtree: true});
    return () => observer.disconnect();
  }, [market]);

  const chartPoints = useMemo(
    () => market?.series.points.map(point => ({date: point.date, values: [point.close_cents]})) ?? [],
    [market],
  );

  if (!ticker) {
    return <ErrorBlock error={new Error('No ticker was supplied.')} />;
  }

  return (
    <>
      {marketQuery.loading && (
        <div className="market-skeleton" role="status">
          <span className="sr-only">Loading market details.</span>
          <div className="skeleton-heading" />
          <div className="market-skeleton-grid"><div className="chart-skeleton" /><div className="rail-skeleton" /></div>
        </div>
      )}
      {marketQuery.error && !market && (
        <div className="narrow-page">
          <p className="eyebrow">MARKETS</p>
          <ErrorBlock error={marketQuery.error} onRetry={marketQuery.reload} />
          <Link className="text-action" to="/markets">Back to market search</Link>
        </div>
      )}
      {market && (
        <>
          <header className="quote-header">
            <div className="quote-title-block">
              <div className="quote-title-line">
                <span className="mono-chip">{market.instrument.ticker}</span>
                <h1>{market.instrument.name || market.instrument.ticker}</h1>
              </div>
              <p className="quote-meta">
                {market.quote.latency.replace('_', ' ')} · {market.quote.time_basis.replace('_', ' ')} · {market.quote.source} · {dateTime(market.quote.as_of)}
              </p>
            </div>
            <div className="quote-price-block">
              <strong>{cents(market.quote.price_cents)}</strong>
              <span className={tone(market.quote.change_cents)}>
                {signedCents(market.quote.change_cents)} {signedPercent(market.quote.change_pct)}
              </span>
            </div>
          </header>
          <StatusLane>
            {market.quote.stale && <StaleNote>Quote is stale; order entry unavailable.</StaleNote>}
          </StatusLane>

          <div className="market-grid">
            <div className="market-main">
              <section className="panel chart-panel" aria-labelledby="market-chart-title">
                <div className="section-heading-row">
                  <div>
                    <h2 id="market-chart-title">Price</h2>
                    <p className="section-subtitle">End-of-day closes</p>
                  </div>
                  <Segmented
                    label="Price chart range"
                    value={range}
                    onValueChange={setRange}
                    options={[{value: '1m', label: '1M'}, {value: '3m', label: '3M'}, {value: '1y', label: '1Y'}, {value: '5y', label: '5Y'}]}
                  />
                </div>
                <StatusLane>
                  {marketQuery.error
                    ? <StatusError error={marketQuery.error} onRetry={marketQuery.reload} />
                    : marketQuery.refreshing
                      ? <PendingNote>Updating chart…</PendingNote>
                      : market.series.stale && <StaleNote>Some historical prices are stale.</StaleNote>}
                </StatusLane>
                <LineChart points={chartPoints} seriesNames={[market.instrument.ticker]} ariaLabel={`${market.instrument.ticker} closing price history`} />
              </section>

              <section className="panel info-panel" aria-labelledby="market-info-title">
                <h2 id="market-info-title">Key information</h2>
                <dl className="info-grid">
                  <div><dt>Exchange</dt><dd>{market.instrument.exchange || '—'}</dd></div>
                  <div><dt>Type</dt><dd>{market.instrument.type || '—'}</dd></div>
                  <div><dt>Currency</dt><dd>{market.quote.currency}</dd></div>
                  <div><dt>Previous close</dt><dd>{cents(market.quote.previous_close_cents)}</dd></div>
                  <div><dt>Market state</dt><dd>{market.quote.market_state}</dd></div>
                  <div><dt>Sector</dt><dd>{market.instrument.sector || '—'}</dd></div>
                  <div><dt>Industry</dt><dd>{market.instrument.industry || '—'}</dd></div>
                  <div><dt>Quote fetched</dt><dd>{dateTime(market.quote.fetched_at)}</dd></div>
                </dl>
              </section>
            </div>

            <aside className="market-rail" ref={marketRailRef}>
              <section className="panel position-summary" aria-labelledby="your-position-title">
                <h2 id="your-position-title">Your position</h2>
                {market.position ? (
                  <>
                    {market.position.corporate_action_frozen && (
                      <p className="stale-note" role="status">Corporate-action freeze: valuation and trading are paused because this position quantity may be unreliable.</p>
                    )}
                    <dl className="estimate-list">
                    <div><dt>Shares</dt><dd>{quantity(market.position.quantity)}</dd></div>
                    <div><dt>Market value</dt><dd>{cents(market.position.market_value_cents)}</dd></div>
                    <div><dt>Average cost</dt><dd>{cents(market.position.avg_cost_cents)}</dd></div>
                    <div><dt>Unrealized</dt><dd className={tone(market.position.unrealized_pnl_cents)}>{signedCents(market.position.unrealized_pnl_cents)}</dd></div>
                    <div><dt>Day P&amp;L</dt><dd className={tone(market.position.day_pnl_cents)}>{signedCents(market.position.day_pnl_cents)}</dd></div>
                    </dl>
                  </>
                ) : (
                  <p className="plain-state">No position in {market.instrument.ticker}.</p>
                )}
              </section>
              <OrderTicket
                key={market.instrument.ticker}
                ticker={market.instrument.ticker}
                quote={market.quote}
                position={market.position}
                cashCents={market.cash_cents}
                onFilled={() => {
                  marketQuery.reload();
                  portfolioQuery.reload();
                }}
              />
            </aside>
          </div>
        </>
      )}
    </>
  );
}

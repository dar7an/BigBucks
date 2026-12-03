import {useCallback, useMemo} from 'react';
import {Link, useSearchParams} from 'react-router';
import {api, isActivityFilter, type ActivityFilter} from '../api';
import {Button} from '../components/Button';
import {Segmented} from '../components/Segmented';
import {TableScroll} from '../components/TableScroll';
import {EmptyBlock, ErrorBlock, PageHeader, PendingNote, StatusError, StatusLane} from '../components/States';
import {cents, dateTime, quantity, signedCents, tone} from '../lib/format';
import {useApiData} from '../lib/use-api-data';

const filterOptions = [
  {value: 'all', label: 'All'},
  {value: 'buy', label: 'Buys'},
  {value: 'sell', label: 'Sells'},
  {value: 'deposit', label: 'Cash'},
] satisfies {value: ActivityFilter; label: string}[];

export function ActivityPage() {
  const [params, setParams] = useSearchParams();
  const page = Math.max(1, Number(params.get('page') || '1') || 1);
  const requestedFilter = params.get('type') || 'all';
  const filter = isActivityFilter(requestedFilter) ? requestedFilter : 'all';
  const loader = useCallback(() => api.activity(page, filter), [page, filter]);
  const activityQuery = useApiData(loader);
  const entries = useMemo(() => activityQuery.data?.entries ?? [], [activityQuery.data]);

  function updateParams(next: {page?: number; type?: ActivityFilter}) {
    const nextParams = new URLSearchParams(params);
    nextParams.set('page', String(next.page ?? 1));
    nextParams.set('type', next.type ?? filter);
    if ((next.type ?? filter) === 'all') nextParams.delete('type');
    setParams(nextParams, {replace: true});
  }

  return (
    <>
      <PageHeader
        eyebrow="LEDGER"
        title="Ledger"
        meta="Append-only fills and cash movements"
        actions={<a className="button button-secondary export-link" href="/api/v2/activity/export.csv" download>Export CSV</a>}
      />
      <section className="panel table-panel" aria-labelledby="activity-table-title">
        <div className="section-heading-row activity-controls">
          <div>
            <h2 id="activity-table-title">Ledger entries</h2>
            <p className="section-subtitle">Server-filtered ledger entries, paged 50 rows at a time.</p>
          </div>
          <Segmented label="Ledger entry type" value={filterOptions.some(option => option.value === filter) ? filter : 'all'} onValueChange={value => updateParams({type: value, page: 1})} options={filterOptions} />
        </div>
        {activityQuery.loading && <div className="table-skeleton" role="status"><span className="sr-only">Loading ledger entries.</span></div>}
        <StatusLane>
          {activityQuery.error && activityQuery.data
            ? <StatusError error={activityQuery.error} onRetry={activityQuery.reload} />
            : activityQuery.refreshing && <PendingNote>Updating ledger…</PendingNote>}
        </StatusLane>
        {activityQuery.error && !activityQuery.data && <ErrorBlock error={activityQuery.error} onRetry={activityQuery.reload} />}
        {!activityQuery.loading && activityQuery.data && (
          <>
            {entries.length === 0 ? (
              <EmptyBlock>No ledger entries match this view.</EmptyBlock>
            ) : (
              <TableScroll label="Ledger entries table">
                <table className="responsive-table">
                  <thead>
                    <tr>
                      <th scope="col">Time</th>
                      <th scope="col">Type</th>
                      <th scope="col">Ticker</th>
                      <th scope="col" className="numeric">Quantity</th>
                      <th scope="col" className="numeric">Price</th>
                      <th scope="col" className="numeric">Cash movement</th>
                      <th scope="col" className="numeric">Cash after</th>
                      <th scope="col" className="numeric">Realized P&amp;L</th>
                      <th scope="col">Source</th>
                    </tr>
                  </thead>
                  <tbody>
                    {entries.map(entry => (
                      <tr key={entry.id}>
                        <th scope="row" className="muted-cell nowrap">{dateTime(entry.created_at)}</th>
                        <td data-label="Type"><span className={`ledger-kind ledger-${entry.kind}`}>{entry.kind}</span></td>
                        <td data-label="Ticker">{entry.ticker ? <Link className="ticker-link" to={`/markets/${encodeURIComponent(entry.ticker)}`}>{entry.ticker}</Link> : '—'}</td>
                        <td data-label="Quantity" className="numeric">{quantity(entry.quantity)}</td>
                        <td data-label="Price" className="numeric">{cents(entry.price_cents)}</td>
                        <td data-label="Cash movement" className={`numeric ${tone(entry.cash_delta_cents)}`}>{signedCents(entry.cash_delta_cents)}</td>
                        <td data-label="Cash after" className="numeric strong-cell">{cents(entry.cash_after_cents)}</td>
                        <td data-label="Realized P&L" className={`numeric ${tone(entry.realized_pnl_cents)}`}>{entry.realized_pnl_cents === null ? '—' : signedCents(entry.realized_pnl_cents)}</td>
                        <td data-label="Source" className="muted-cell">{entry.quote_source || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableScroll>
            )}
            <div className="pagination-row">
              <span className="section-subtitle">Page {activityQuery.data.page} · {activityQuery.data.total} total entries</span>
              <div className="button-row">
                <Button variant="secondary" disabled={!activityQuery.data.has_previous} onClick={() => updateParams({page: page - 1})}>Previous</Button>
                <Button variant="secondary" disabled={!activityQuery.data.has_next} onClick={() => updateParams({page: page + 1})}>Next</Button>
              </div>
            </div>
          </>
        )}
      </section>
    </>
  );
}

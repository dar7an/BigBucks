import {useCallback, useState} from 'react';
import {Link, useNavigate} from 'react-router';
import {
  Combobox,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxInput,
  ComboboxItem,
  ComboboxLabel,
  ComboboxList,
  ComboboxStatus,
} from '@ui-sdk/react/combobox';
import {api} from '../api';
import {TableScroll} from '../components/TableScroll';
import {EmptyBlock, ErrorBlock, PageHeader, PendingNote, StatusError, StatusLane} from '../components/States';
import {useApiData, useDebouncedValue} from '../lib/use-api-data';

export function MarketsPage() {
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const debouncedQuery = useDebouncedValue(query.trim(), 250);
  const loader = useCallback(
    () => (debouncedQuery ? api.search(debouncedQuery) : Promise.resolve({query: '', results: []})),
    [debouncedQuery],
  );
  const search = useApiData(loader);
  const results = search.data?.results ?? [];
  const loading = Boolean(debouncedQuery) && search.loading;
  const pending = Boolean(debouncedQuery) && (search.loading || search.refreshing);
  const attempted = Boolean(debouncedQuery) && !pending;
  const hasRetainedSearchState = Boolean(search.data?.query);

  return (
    <>
      <PageHeader eyebrow="MARKETS" title="Search markets" meta="Search supported US equities and ETFs." />
      <section className="panel search-panel" aria-labelledby="market-search-label">
        <Combobox
          query={query}
          onQueryChange={next => setQuery(next)}
          open={searchOpen}
          onOpenChange={setSearchOpen}
          filter={false}
          status={pending ? 'loading' : search.error ? 'error' : 'idle'}
          autoHighlight="always"
          presentation="auto"
          onValueChange={value => {
            if (typeof value === 'string' && value) navigate(`/markets/${encodeURIComponent(value)}`);
          }}
        >
          <ComboboxLabel id="market-search-label">Ticker or company</ComboboxLabel>
          <ComboboxInput placeholder="Search markets" autoComplete="off" spellCheck={false} />
          <ComboboxContent>
            <button type="button" className="sheet-close-button" onPointerDown={event => event.preventDefault()} onClick={() => setSearchOpen(false)}>Close search</button>
            <ComboboxStatus className="sr-only">
              {state =>
                state.status === 'error'
                  ? 'Search unavailable.'
                  : state.loading
                    ? 'Searching.'
                    : `${state.count} ${state.count === 1 ? 'result' : 'results'}`
              }
            </ComboboxStatus>
            <ComboboxEmpty>{pending ? 'Searching.' : search.error ? 'Search unavailable.' : query.trim() ? 'No symbols found.' : 'Type to search.'}</ComboboxEmpty>
            <ComboboxList>
              {results.map(result => (
                <ComboboxItem
                  key={result.symbol}
                  value={result.symbol}
                  label={`${result.symbol} ${result.name || ''}`.trim()}
                  keywords={[result.name || '', result.exchange || '']}
                >
                  <span className="result-symbol">{result.symbol}</span>
                  <span className="result-name">{result.name || 'Unnamed security'}</span>
                  <span className="result-meta">{result.exchange || result.type || '—'}</span>
                </ComboboxItem>
              ))}
            </ComboboxList>
          </ComboboxContent>
        </Combobox>
      </section>

      <section className="panel table-panel" aria-labelledby="results-title">
        <div className="section-heading-row">
          <h2 id="results-title">Results</h2>
          <span className="section-subtitle" role="status">{pending ? 'Searching' : `${results.length} shown`}</span>
        </div>
        {loading && !results.length && <div className="table-skeleton" role="status"><span className="sr-only">Searching.</span></div>}
        <StatusLane>
          {!loading && search.error && hasRetainedSearchState
            ? <StatusError error={search.error} />
            : pending && <PendingNote>Updating results…</PendingNote>}
        </StatusLane>
        {!loading && search.error && !hasRetainedSearchState && <ErrorBlock error={search.error} />}
        {!debouncedQuery && !search.error && <EmptyBlock>Type a ticker or company name to search supported symbols.</EmptyBlock>}
        {!loading && (!search.error || hasRetainedSearchState) && attempted && results.length === 0 && <EmptyBlock>No symbols match “{debouncedQuery}”.</EmptyBlock>}
        {!loading && results.length > 0 && (
          <TableScroll label="Market search results table">
            <table className="responsive-table">
              <thead>
                <tr>
                  <th scope="col">Symbol</th>
                  <th scope="col">Name</th>
                  <th scope="col">Exchange</th>
                  <th scope="col">Type</th>
                  <th scope="col">Currency</th>
                </tr>
              </thead>
              <tbody>
                {results.map(result => (
                  <tr key={result.symbol}>
                    <th scope="row"><Link className="ticker-link" to={`/markets/${encodeURIComponent(result.symbol)}`}>{result.symbol}</Link></th>
                    <td data-label="Name">{result.name || '—'}</td>
                    <td data-label="Exchange" className="muted-cell">{result.exchange || '—'}</td>
                    <td data-label="Type" className="muted-cell">{result.type || '—'}</td>
                    <td data-label="Currency" className="muted-cell">{result.currency || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        )}
      </section>
    </>
  );
}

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
import {EmptyBlock, ErrorBlock, LoadingBlock, PageHeader} from '../components/States';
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
  const attempted = Boolean(debouncedQuery) && !search.loading;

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
          status={loading ? 'loading' : search.error ? 'error' : 'idle'}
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
            <ComboboxEmpty>{loading ? 'Searching.' : query.trim() ? 'No symbols found.' : 'Type to search.'}</ComboboxEmpty>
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
          <span className="section-subtitle" role="status">{loading ? 'Searching' : `${results.length} shown`}</span>
        </div>
        {loading && <LoadingBlock lines={3} />}
        {!loading && search.error && <ErrorBlock error={search.error} />}
        {!loading && !search.error && !attempted && <EmptyBlock>Type a ticker or company name to search supported symbols.</EmptyBlock>}
        {!loading && !search.error && attempted && results.length === 0 && <EmptyBlock>No symbols match “{debouncedQuery}”.</EmptyBlock>}
        {!loading && !search.error && results.length > 0 && (
          <TableScroll label="Market search results table">
            <table>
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
                    <td><Link className="ticker-link" to={`/markets/${encodeURIComponent(result.symbol)}`}>{result.symbol}</Link></td>
                    <td>{result.name || '—'}</td>
                    <td className="muted-cell">{result.exchange || '—'}</td>
                    <td className="muted-cell">{result.type || '—'}</td>
                    <td className="muted-cell">{result.currency || '—'}</td>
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

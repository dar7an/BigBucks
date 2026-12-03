import {render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {MemoryRouter} from 'react-router';
import {beforeEach, describe, expect, test, vi} from 'vitest';
import {api} from '../../api';
import {PortfolioProvider} from '../../portfolio';
import {
  makeActivityPage,
  makeOrderEntry,
  makePortfolio,
  makePortfolioHistory,
  makeSearchResult,
} from '../../test/api-fixtures';
import {ActivityPage} from '../Activity';
import {MarketsPage} from '../Markets';
import {OverviewPage} from '../Overview';

function renderOverview() {
  return render(
    <MemoryRouter>
      <PortfolioProvider>
        <OverviewPage />
      </PortfolioProvider>
    </MemoryRouter>,
  );
}

function renderActivity(initialEntry = '/activity') {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <ActivityPage />
    </MemoryRouter>,
  );
}

describe('core route behavior', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  test('shows overview loading, error, and portfolio data states', async () => {
    const portfolio = vi.spyOn(api, 'portfolio');
    vi.spyOn(api, 'portfolioHistory').mockResolvedValue(makePortfolioHistory());

    let resolvePortfolio!: (value: ReturnType<typeof makePortfolio>) => void;
    portfolio.mockImplementationOnce(() => new Promise(resolve => { resolvePortfolio = resolve; }));
    renderOverview();
    expect(screen.getByRole('status', {name: 'Loading portfolio'})).toBeInTheDocument();

    portfolio.mockRejectedValueOnce(new Error('Portfolio service unavailable'));
    resolvePortfolio(makePortfolio());
    expect(await screen.findByRole('heading', {name: 'Portfolio'})).toBeInTheDocument();
    expect(screen.getAllByText('$100,000.00').length).toBeGreaterThan(0);
    expect(screen.getByRole('link', {name: 'AAPL'})).toBeInTheDocument();
  });

  test('shows an overview data error and retries it', async () => {
    const user = userEvent.setup();
    const portfolio = vi.spyOn(api, 'portfolio');
    vi.spyOn(api, 'portfolioHistory').mockResolvedValue(makePortfolioHistory());
    portfolio.mockRejectedValueOnce(new Error('Portfolio service unavailable'));
    portfolio.mockResolvedValueOnce(makePortfolio());
    renderOverview();

    expect(await screen.findByRole('alert')).toHaveTextContent('Portfolio service unavailable');
    await user.click(screen.getByRole('button', {name: 'Retry'}));
    expect(await screen.findByRole('link', {name: 'AAPL'})).toBeInTheDocument();
    expect(portfolio).toHaveBeenCalledTimes(2);
  });

  test('searches markets through the public search seam', async () => {
    const user = userEvent.setup();
    const search = vi.spyOn(api, 'search').mockResolvedValue({query: 'aa', results: [makeSearchResult()]});
    render(
      <MemoryRouter>
        <MarketsPage />
      </MemoryRouter>,
    );

    await user.type(screen.getByRole('combobox', {name: 'Ticker or company'}), 'aa');
    await waitFor(() => expect(search).toHaveBeenCalledWith('aa'), {timeout: 1000});
    expect(await screen.findByRole('link', {name: 'AAPL'})).toBeInTheDocument();
    expect(screen.getAllByText('NASDAQ').length).toBeGreaterThan(0);
  });

  test('honors valid activity URL filters and paginates through URL state', async () => {
    const user = userEvent.setup();
    const activity = vi.spyOn(api, 'activity').mockImplementation((page, filter = 'all') =>
      Promise.resolve(
        makeActivityPage({
          entries: [makeOrderEntry({id: page + 100, kind: filter === 'sell' ? 'sell' : 'buy'})],
          page,
          total: 100,
          has_next: page < 2,
          has_previous: page > 1,
        }),
      ),
    );
    renderActivity('/activity?type=buy&page=1');

    await waitFor(() => expect(activity).toHaveBeenCalledWith(1, 'buy'));
    expect(await screen.findByText('buy')).toBeInTheDocument();
    expect(screen.getByRole('radio', {name: 'Buys'})).toBeChecked();

    await user.click(screen.getByRole('button', {name: 'Next'}));
    await waitFor(() => expect(activity).toHaveBeenCalledWith(2, 'buy'));
    expect(await screen.findByText('Page 2 · 100 total entries')).toBeInTheDocument();
  });

  test('normalizes invalid activity URL filters instead of trusting the URL cast', async () => {
    const activity = vi.spyOn(api, 'activity').mockResolvedValue(makeActivityPage({entries: []}));
    renderActivity('/activity?type=not-a-filter');

    await waitFor(() => expect(activity).toHaveBeenCalledWith(1, 'all'));
    expect((await screen.findAllByText('No ledger entries match this view.')).length).toBeGreaterThan(0);
    expect(screen.getByRole('radio', {name: 'All'})).toBeChecked();
  });
});

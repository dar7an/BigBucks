import {render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {MemoryRouter, Route, Routes} from 'react-router';
import {beforeEach, describe, expect, test, vi} from 'vitest';
import {ApiError, api} from '../../api';
import {PortfolioProvider} from '../../portfolio';
import {makeMarketDetail, makeOrderResponse, makePortfolio, makePosition} from '../../test/api-fixtures';
import {MarketDetailPage} from '../MarketDetail';

function renderMarket(initialEntry = '/markets/AAPL') {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <PortfolioProvider>
        <Routes>
          <Route path="/markets/:ticker" element={<MarketDetailPage />} />
        </Routes>
      </PortfolioProvider>
    </MemoryRouter>,
  );
}

describe('market detail route', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, 'portfolio').mockResolvedValue(makePortfolio());
  });

  test('loads market detail and reviews then submits an order through the route', async () => {
    const user = userEvent.setup();
    vi.spyOn(api, 'market').mockResolvedValue(makeMarketDetail());
    const placeOrder = vi.spyOn(api, 'placeOrder').mockResolvedValue(makeOrderResponse());
    renderMarket();

    expect(await screen.findByRole('heading', {name: 'AAPL Inc.'})).toBeInTheDocument();
    expect(screen.getByText('Key information')).toBeInTheDocument();
    expect(screen.getByText('unknown · provider timestamp · fixture', {exact: false})).toBeInTheDocument();

    await user.type(screen.getByLabelText('Shares'), '1.5');
    await user.click(screen.getByRole('button', {name: 'Review order'}));
    expect(await screen.findByText('Review order')).toBeInTheDocument();
    expect(screen.getByText(/Paper execution model:/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', {name: /Submit buy/i}));
    await waitFor(() => expect(placeOrder).toHaveBeenCalledWith(expect.objectContaining({
      ticker: 'AAPL',
      quantity: '1.5',
      reviewed_price_cents: 15_000,
      reviewed_as_of: '2026-01-02T20:59:00+00:00',
    })));
    expect(await screen.findByText(/Order filled/)).toBeInTheDocument();
  });

  test('returns quote_changed submissions to the review step instead of silently retrying', async () => {
    const user = userEvent.setup();
    vi.spyOn(api, 'market').mockResolvedValue(makeMarketDetail());
    vi.spyOn(api, 'placeOrder').mockRejectedValueOnce(new ApiError('Quote changed.', 409, 'quote_changed'));
    renderMarket();

    await user.type(await screen.findByLabelText('Shares'), '1');
    await user.click(screen.getByRole('button', {name: 'Review order'}));
    await user.click(screen.getByRole('button', {name: /Submit buy/i}));

    expect(await screen.findByRole('alert')).toHaveTextContent('Review the current quote before submitting again.');
    expect(screen.getByText('Review order')).toBeInTheDocument();
  });

  test('exposes corporate-action freeze semantics in position and order UI', async () => {
    vi.spyOn(api, 'market').mockResolvedValue(
      makeMarketDetail({position: makePosition({corporate_action_frozen: true, price_cents: null, stale: true})}),
    );
    renderMarket();

    expect(await screen.findByText(/Corporate-action freeze: valuation and trading are paused/)).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('Trading is frozen because a possible corporate action makes this position quantity unreliable.');
    expect(screen.getByLabelText('Shares')).toBeDisabled();
  });
});

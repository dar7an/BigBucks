import {render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, test, vi} from 'vitest';
import {api, ApiError, type Position, type Quote} from '../../api';
import {OrderTicket} from '../OrderTicket';

function makeQuote(overrides: Partial<Quote> = {}): Quote {
  return {
    ticker: 'ABC',
    price_cents: 33_333,
    previous_close_cents: 33_000,
    change_cents: 333,
    change_pct: 1.01,
    currency: 'USD',
    market_state: 'REGULAR',
    source: 'fixture',
    as_of: '2026-01-02T15:00:00Z',
    fetched_at: '2026-01-02T15:00:01Z',
    stale: false,
    latency: 'unknown',
    time_basis: 'provider_timestamp',
    ...overrides,
  };
}

function makePosition(quantityMicros: number): Position {
  return {
    ticker: 'ABC',
    name: 'ABC Corp',
    quantity: '1',
    quantity_micros: quantityMicros,
    price_cents: 33_333,
    previous_close_cents: 33_000,
    market_value_cents: 33_333,
    cost_cents: 30_000,
    avg_cost_cents: 30_000,
    unrealized_pnl_cents: 3_333,
    day_pnl_cents: 333,
    price_as_of: '2026-01-02T15:00:00Z',
    price_source: 'fixture',
    stale: false,
    corporate_action_frozen: false,
  };
}

function renderTicket(props: Partial<Parameters<typeof OrderTicket>[0]> = {}) {
  return render(
    <OrderTicket
      ticker="ABC"
      quote={makeQuote()}
      position={null}
      cashCents={25_000}
      onFilled={vi.fn()}
      {...props}
    />,
  );
}

describe('OrderTicket estimation', () => {
  test('names the order controls and rounds a tiny buy up to the cent charged by the backend', async () => {
    const user = userEvent.setup();
    renderTicket({quote: makeQuote({price_cents: 400_000})});

    expect(screen.getByRole('radio', {name: 'Buy'})).toBeInTheDocument();
    expect(screen.getByRole('radio', {name: 'Shares'})).toBeInTheDocument();
    await user.type(screen.getByLabelText('Shares'), '0.000001');

    expect(screen.getByText('Estimated cost')).toBeInTheDocument();
    expect(screen.getByText('$0.01')).toBeInTheDocument();
    expect(screen.getByText('$249.99')).toBeInTheDocument();
  });

  test('derives a floored dollar-order quantity and rounds sell proceeds down', async () => {
    const user = userEvent.setup();
    renderTicket({position: makePosition(1_000_000)});

    await user.click(screen.getByRole('radio', {name: 'Sell'}));
    await user.click(screen.getByRole('radio', {name: 'Dollars'}));
    await user.type(screen.getByLabelText('Dollars'), '100.00');

    expect(screen.getByText('0.300003')).toBeInTheDocument();
    expect(screen.getByText('Estimated proceeds')).toBeInTheDocument();
    expect(screen.getByText('$99.99')).toBeInTheDocument();
    expect(screen.getByText('$349.99')).toBeInTheDocument();
  });

  test('keeps validation quiet while typing, then shows and focuses it after submit', async () => {
    const user = userEvent.setup();
    renderTicket({position: makePosition(1_000_000)});

    await user.click(screen.getByRole('radio', {name: 'Sell'}));
    await user.type(screen.getByLabelText('Shares'), '2');

    expect(screen.queryByText('You hold 1 shares.')).not.toBeInTheDocument();
    const review = screen.getByRole('button', {name: 'Review order'});
    expect(review).toBeEnabled();
    await user.click(review);

    expect(screen.getByText('You hold 1 shares.')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText('Shares')).toHaveFocus());
  });

  test('announces stale quotes and disables order entry controls', () => {
    renderTicket({quote: makeQuote({stale: true})});

    expect(screen.getByRole('alert')).toHaveTextContent('This quote is stale. Order entry is unavailable until fresh market data returns.');
    expect(screen.getByLabelText('Shares')).toBeDisabled();
    expect(screen.getByRole('button', {name: 'Review order'})).toBeDisabled();
  });

  test('announces a corporate-action freeze and disables order entry controls', () => {
    renderTicket({position: {...makePosition(1_000_000), corporate_action_frozen: true}});

    expect(screen.getByRole('alert')).toHaveTextContent('Trading is frozen because a possible corporate action makes this position quantity unreliable.');
    expect(screen.getByLabelText('Shares')).toBeDisabled();
    expect(screen.getByRole('button', {name: 'Review order'})).toBeDisabled();
  });

  test('discloses the exact paper execution model before submission', async () => {
    const user = userEvent.setup();
    renderTicket({cashCents: 100_000});
    await user.type(screen.getByLabelText('Shares'), '1');
    await user.click(screen.getByRole('button', {name: 'Review order'}));
    expect(screen.getByText(/Paper execution model:/)).toHaveTextContent(
      'fills immediately at this reference price and time',
    );
    expect(screen.getByText(/Paper execution model:/)).toHaveTextContent(
      'spread, liquidity, slippage, commissions, and taxes are not modeled',
    );
  });

  test('submits the reviewed quote identity and shows quote_changed review state', async () => {
    const user = userEvent.setup();
    const onFilled = vi.fn();
    renderTicket({onFilled, cashCents: 100_000});
    await user.type(screen.getByLabelText('Shares'), '1');
    await user.click(screen.getByRole('button', {name: 'Review order'}));
    const spy = vi.spyOn(api, 'placeOrder').mockRejectedValueOnce(
      new ApiError('changed', 409, 'quote_changed'),
    );
    await user.click(screen.getByRole('button', {name: /Submit buy/i}));
    await waitFor(() => expect(spy).toHaveBeenCalledWith(expect.objectContaining({
      reviewed_price_cents: 33_333,
      reviewed_as_of: '2026-01-02T15:00:00Z',
    })));
    expect(await screen.findByText(/Review the current quote before submitting again/)).toBeInTheDocument();
    expect(onFilled).toHaveBeenCalled();
    spy.mockRestore();
  });
});

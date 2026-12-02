import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {describe, expect, test, vi} from 'vitest';
import type {Position, Quote} from '../../api';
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
    delayed: false,
    stale: false,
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

  test('shows the held quantity when a sell exceeds the position', async () => {
    const user = userEvent.setup();
    renderTicket({position: makePosition(1_000_000)});

    await user.click(screen.getByRole('radio', {name: 'Sell'}));
    await user.type(screen.getByLabelText('Shares'), '2');

    expect(screen.getByText('You hold 1 shares.')).toBeInTheDocument();
  });

  test('announces stale quotes and disables order entry controls', () => {
    renderTicket({quote: makeQuote({stale: true})});

    expect(screen.getByRole('alert')).toHaveTextContent('This quote is stale. Order entry is unavailable until fresh market data returns.');
    expect(screen.getByLabelText('Shares')).toBeDisabled();
    expect(screen.getByRole('button', {name: 'Review order'})).toBeDisabled();
  });
});

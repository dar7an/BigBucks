import type {
  ActivityPage,
  Instrument,
  MarketDetail,
  OrderEntry,
  OrderResponse,
  Portfolio,
  PortfolioHistory,
  Position,
  Quote,
  SearchResult,
  User,
} from '../api';

export function makeUser(overrides: Partial<User> = {}): User {
  return {
    id: 1,
    email: 'ada@example.com',
    display_name: 'Ada',
    starting_cash_cents: 10_000_000,
    created_at: '2026-01-01T00:00:00+00:00',
    ...overrides,
  };
}

export function makeQuote(overrides: Partial<Quote> = {}): Quote {
  return {
    ticker: 'AAPL',
    price_cents: 15_000,
    previous_close_cents: 14_800,
    change_cents: 200,
    change_pct: 1.3514,
    currency: 'USD',
    market_state: 'open',
    source: 'fixture',
    as_of: '2026-01-02T20:59:00+00:00',
    fetched_at: '2026-01-02T20:59:05+00:00',
    stale: false,
    latency: 'unknown',
    time_basis: 'provider_timestamp',
    ...overrides,
  };
}

export function makePosition(overrides: Partial<Position> = {}): Position {
  return {
    ticker: 'AAPL',
    name: 'AAPL Inc.',
    quantity: '1.5',
    quantity_micros: 1_500_000,
    price_cents: 15_000,
    previous_close_cents: 14_800,
    market_value_cents: 22_500,
    cost_cents: 22_500,
    avg_cost_cents: 15_000,
    unrealized_pnl_cents: 0,
    day_pnl_cents: 300,
    weight_pct: 100,
    price_as_of: '2026-01-02T20:59:00+00:00',
    price_source: 'fixture',
    stale: false,
    corporate_action_frozen: false,
    ...overrides,
  };
}

export function makePortfolio(overrides: Partial<Portfolio> = {}): Portfolio {
  return {
    cash_cents: 9_977_500,
    invested_cents: 22_500,
    cost_basis_cents: 22_500,
    equity_cents: 10_000_000,
    starting_cash_cents: 10_000_000,
    total_pnl_cents: 0,
    total_pnl_pct: 0,
    unrealized_pnl_cents: 0,
    day_pnl_cents: 300,
    positions: [makePosition()],
    stale: false,
    ...overrides,
  };
}

export function makePortfolioHistory(overrides: Partial<PortfolioHistory> = {}): PortfolioHistory {
  return {
    range: '3m',
    benchmark: 'SPY',
    points: [
      {date: '2026-01-01', equity_cents: 10_000_000, benchmark_cents: 10_000_000},
      {date: '2026-01-02', equity_cents: 10_000_000, benchmark_cents: 10_010_000},
    ],
    start_equity_cents: 10_000_000,
    end_equity_cents: 10_000_000,
    return_pct: 0,
    benchmark_return_pct: 0.1,
    stale: false,
    method: 'ledger replay over end-of-day closes',
    ...overrides,
  };
}

export function makeSearchResult(overrides: Partial<SearchResult> = {}): SearchResult {
  return {
    symbol: 'AAPL',
    name: 'AAPL Inc.',
    exchange: 'NASDAQ',
    type: 'Common Stock',
    currency: 'USD',
    sector: 'Technology',
    industry: 'Consumer Electronics',
    ...overrides,
  };
}

export function makeInstrument(overrides: Partial<Instrument> = {}): Instrument {
  return {
    ticker: 'AAPL',
    name: 'AAPL Inc.',
    exchange: 'NASDAQ',
    type: 'Common Stock',
    currency: 'USD',
    sector: 'Technology',
    industry: 'Consumer Electronics',
    ...overrides,
  };
}

export function makeMarketDetail(overrides: Partial<MarketDetail> = {}): MarketDetail {
  return {
    instrument: makeInstrument(),
    quote: makeQuote(),
    series: {
      range: '1y',
      points: [
        {date: '2026-01-01', close_cents: 14_800},
        {date: '2026-01-02', close_cents: 15_000},
      ],
      stale: false,
    },
    position: null,
    cash_cents: 10_000_000,
    ...overrides,
  };
}

export function makeOrderEntry(overrides: Partial<OrderEntry> = {}): OrderEntry {
  return {
    id: 2,
    kind: 'buy',
    ticker: 'AAPL',
    name: 'AAPL Inc.',
    quantity: '1.5',
    quantity_micros: 1_500_000,
    price_cents: 15_000,
    amount_cents: 22_500,
    cash_delta_cents: -22_500,
    cash_after_cents: 9_977_500,
    realized_pnl_cents: null,
    order_mode: 'shares',
    requested_amount_cents: null,
    quote_source: 'fixture',
    quote_as_of: '2026-01-02T20:59:00+00:00',
    created_at: '2026-01-02T20:59:05+00:00',
    ...overrides,
  };
}

export function makeOrderResponse(overrides: Partial<OrderResponse> = {}): OrderResponse {
  return {
    order: makeOrderEntry(),
    replayed: false,
    fill_policy:
      'Immediate paper fill at the reviewed reference price and time when that quote remains authoritative; spread, liquidity, slippage, commissions, and taxes are not modeled.',
    ...overrides,
  };
}

export function makeActivityPage(overrides: Partial<ActivityPage> = {}): ActivityPage {
  return {
    entries: [makeOrderEntry()],
    page: 1,
    page_size: 50,
    total: 1,
    has_next: false,
    has_previous: false,
    ...overrides,
  };
}

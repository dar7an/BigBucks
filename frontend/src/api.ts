export type User = {
  id: number;
  email: string;
  display_name: string | null;
  starting_cash_cents: number;
  created_at: string;
};

export type AuthMe = {
  user: User | null;
  csrf_token: string;
  password_reset_available: boolean;
};

export type Position = {
  ticker: string;
  name: string | null;
  quantity: string;
  quantity_micros: number;
  price_cents: number | null;
  previous_close_cents: number | null;
  market_value_cents: number;
  cost_cents: number;
  avg_cost_cents: number;
  unrealized_pnl_cents: number | null;
  day_pnl_cents: number;
  weight_pct?: number;
  price_as_of: string | null;
  price_source: string | null;
  stale: boolean;
  corporate_action_frozen: boolean;
};

export type Portfolio = {
  cash_cents: number;
  invested_cents: number;
  cost_basis_cents: number;
  equity_cents: number;
  starting_cash_cents: number;
  total_pnl_cents: number;
  total_pnl_pct: number;
  unrealized_pnl_cents: number;
  day_pnl_cents: number;
  positions: Position[];
  stale: boolean;
};

export type PortfolioHistoryRange = '1m' | '3m' | '1y' | 'all';

export type PortfolioHistory = {
  range: PortfolioHistoryRange;
  benchmark: 'SPY';
  points: {date: string; equity_cents: number; benchmark_cents: number | null}[];
  start_equity_cents: number;
  end_equity_cents: number;
  return_pct: number;
  benchmark_return_pct: number | null;
  stale: boolean;
  method: string;
};

export type SearchResult = {
  symbol: string;
  name: string | null;
  exchange: string | null;
  type: string | null;
  currency: string | null;
  sector: string | null;
  industry: string | null;
};

export type Instrument = {
  ticker: string;
  name: string | null;
  exchange: string | null;
  type: string | null;
  currency: string | null;
  sector: string | null;
  industry: string | null;
};

export type Quote = {
  ticker: string;
  price_cents: number;
  previous_close_cents: number | null;
  change_cents: number | null;
  change_pct: number | null;
  currency: string;
  market_state: string;
  source: string;
  as_of: string;
  fetched_at: string;
  stale: boolean;
  latency: 'real_time' | 'delayed' | 'end_of_day' | 'synthetic' | 'unknown';
  time_basis: 'provider_timestamp' | 'session_close' | 'synthetic' | 'unknown';
};

export type MarketRange = '1m' | '3m' | '1y' | '5y';

export type MarketDetail = {
  instrument: Instrument;
  quote: Quote;
  series: {range: MarketRange; points: {date: string; close_cents: number}[]; stale: boolean};
  position: Position | null;
  cash_cents: number;
};

export const activityFilters = ['all', 'buy', 'sell', 'deposit'] as const;
export type ActivityFilter = (typeof activityFilters)[number];

export function isActivityFilter(value: string): value is ActivityFilter {
  return (activityFilters as readonly string[]).includes(value);
}

export type OrderEntry = {
  id: number;
  kind: 'buy' | 'sell' | 'deposit' | 'adjustment';
  ticker: string | null;
  name: string | null;
  quantity: string | null;
  quantity_micros: number | null;
  price_cents: number | null;
  amount_cents: number;
  cash_delta_cents: number;
  cash_after_cents: number;
  realized_pnl_cents: number | null;
  order_mode: 'shares' | 'dollars' | null;
  requested_amount_cents: number | null;
  quote_source: string | null;
  quote_as_of: string | null;
  created_at: string;
};

export type OrderResponse = {
  order: OrderEntry;
  replayed: boolean;
  fill_policy: string;
};

export type ActivityPage = {
  entries: OrderEntry[];
  page: number;
  page_size: number;
  total: number;
  has_next: boolean;
  has_previous: boolean;
};

export class ApiError extends Error {
  status: number;
  code: string;
  field?: string;

  constructor(message: string, status: number, code = 'request_failed', field?: string) {
    super(message);
    this.status = status;
    this.code = code;
    this.field = field;
  }
}

class ContractViolation extends Error {}

type Decoder<T> = (value: unknown, path: string) => T;
type Shape<T> = Record<Extract<keyof Required<T>, string>, Decoder<unknown>>;

function violate(path: string, expectation: string): never {
  throw new ContractViolation(`${path} must be ${expectation}`);
}

function decodeRecord(value: unknown, path: string): Record<string, unknown> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) {
    violate(path, 'an object');
  }
  return value as Record<string, unknown>;
}

function objectDecoder<T extends object>(shape: Shape<T>): Decoder<T> {
  const keys = Object.keys(shape);
  return (value, path) => {
    const record = decodeRecord(value, path);
    const unexpected = Object.keys(record).filter(key => !keys.includes(key));
    if (unexpected.length) violate(path, `not to include ${unexpected.join(', ')}`);
    const output: Record<string, unknown> = {};
    for (const key of keys) {
      output[key] = shape[key as keyof typeof shape](record[key], `${path}.${key}`);
    }
    return output as T;
  };
}

function stringDecoder(value: unknown, path: string): string {
  if (typeof value !== 'string') violate(path, 'a string');
  return value;
}

function numberDecoder(value: unknown, path: string): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) violate(path, 'a number');
  return value;
}

function integerDecoder(value: unknown, path: string): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value)) violate(path, 'an integer');
  return value;
}

function booleanDecoder(value: unknown, path: string): boolean {
  if (typeof value !== 'boolean') violate(path, 'a boolean');
  return value;
}

function nullable<T>(decoder: Decoder<T>): Decoder<T | null> {
  return (value, path) => (value === null ? null : decoder(value, path));
}

function optional<T>(decoder: Decoder<T>): Decoder<T | undefined> {
  return (value, path) => (value === undefined ? undefined : decoder(value, path));
}

function arrayOf<T>(decoder: Decoder<T>): Decoder<T[]> {
  return (value, path) => {
    if (!Array.isArray(value)) violate(path, 'an array');
    return value.map((item, index) => decoder(item, `${path}[${index}]`));
  };
}

function oneOf<T extends string>(values: readonly T[]): Decoder<T> {
  return (value, path) => {
    if (typeof value !== 'string' || !(values as readonly string[]).includes(value)) {
      violate(path, `one of ${values.join(', ')}`);
    }
    return value as T;
  };
}

function literal<T extends string>(expected: T): Decoder<T> {
  return (value, path) => {
    if (value !== expected) violate(path, JSON.stringify(expected));
    return expected;
  };
}

const latencyDecoder = oneOf(['real_time', 'delayed', 'end_of_day', 'synthetic', 'unknown'] as const);
const timeBasisDecoder = oneOf(['provider_timestamp', 'session_close', 'synthetic', 'unknown'] as const);
const portfolioRangeDecoder = oneOf(['1m', '3m', '1y', 'all'] as const);
const marketRangeDecoder = oneOf(['1m', '3m', '1y', '5y'] as const);
const orderKindDecoder = oneOf(['buy', 'sell', 'deposit', 'adjustment'] as const);
const orderModeDecoder = nullable(oneOf(['shares', 'dollars'] as const));

const decodeUser = objectDecoder<User>({
  id: integerDecoder,
  email: stringDecoder,
  display_name: nullable(stringDecoder),
  starting_cash_cents: integerDecoder,
  created_at: stringDecoder,
});

const decodeAuthMe = objectDecoder<AuthMe>({
  user: nullable(decodeUser),
  csrf_token: stringDecoder,
  password_reset_available: booleanDecoder,
});

const decodePosition = objectDecoder<Position>({
  ticker: stringDecoder,
  name: nullable(stringDecoder),
  quantity: stringDecoder,
  quantity_micros: integerDecoder,
  price_cents: nullable(integerDecoder),
  previous_close_cents: nullable(integerDecoder),
  market_value_cents: integerDecoder,
  cost_cents: integerDecoder,
  avg_cost_cents: integerDecoder,
  unrealized_pnl_cents: nullable(integerDecoder),
  day_pnl_cents: integerDecoder,
  weight_pct: optional(numberDecoder),
  price_as_of: nullable(stringDecoder),
  price_source: nullable(stringDecoder),
  stale: booleanDecoder,
  corporate_action_frozen: booleanDecoder,
});

const decodePortfolio = objectDecoder<Portfolio>({
  cash_cents: integerDecoder,
  invested_cents: integerDecoder,
  cost_basis_cents: integerDecoder,
  equity_cents: integerDecoder,
  starting_cash_cents: integerDecoder,
  total_pnl_cents: integerDecoder,
  total_pnl_pct: numberDecoder,
  unrealized_pnl_cents: integerDecoder,
  day_pnl_cents: integerDecoder,
  positions: arrayOf(decodePosition),
  stale: booleanDecoder,
});

const decodePortfolioHistory = objectDecoder<PortfolioHistory>({
  range: portfolioRangeDecoder,
  benchmark: literal('SPY'),
  points: arrayOf(objectDecoder<{date: string; equity_cents: number; benchmark_cents: number | null}>({
    date: stringDecoder,
    equity_cents: integerDecoder,
    benchmark_cents: nullable(integerDecoder),
  })),
  start_equity_cents: integerDecoder,
  end_equity_cents: integerDecoder,
  return_pct: numberDecoder,
  benchmark_return_pct: nullable(numberDecoder),
  stale: booleanDecoder,
  method: stringDecoder,
});

const decodeSearchResult = objectDecoder<SearchResult>({
  symbol: stringDecoder,
  name: nullable(stringDecoder),
  exchange: nullable(stringDecoder),
  type: nullable(stringDecoder),
  currency: nullable(stringDecoder),
  sector: nullable(stringDecoder),
  industry: nullable(stringDecoder),
});

const decodeInstrument = objectDecoder<Instrument>({
  ticker: stringDecoder,
  name: nullable(stringDecoder),
  exchange: nullable(stringDecoder),
  type: nullable(stringDecoder),
  currency: nullable(stringDecoder),
  sector: nullable(stringDecoder),
  industry: nullable(stringDecoder),
});

const decodeQuote = objectDecoder<Quote>({
  ticker: stringDecoder,
  price_cents: integerDecoder,
  previous_close_cents: nullable(integerDecoder),
  change_cents: nullable(integerDecoder),
  change_pct: nullable(numberDecoder),
  currency: stringDecoder,
  market_state: stringDecoder,
  source: stringDecoder,
  as_of: stringDecoder,
  fetched_at: stringDecoder,
  stale: booleanDecoder,
  latency: latencyDecoder,
  time_basis: timeBasisDecoder,
});

const decodeMarketDetail = objectDecoder<MarketDetail>({
  instrument: decodeInstrument,
  quote: decodeQuote,
  series: objectDecoder<MarketDetail['series']>({
    range: marketRangeDecoder,
    points: arrayOf(objectDecoder<{date: string; close_cents: number}>({
      date: stringDecoder,
      close_cents: integerDecoder,
    })),
    stale: booleanDecoder,
  }),
  position: nullable(decodePosition),
  cash_cents: integerDecoder,
});

const decodeOrderEntry = objectDecoder<OrderEntry>({
  id: integerDecoder,
  kind: orderKindDecoder,
  ticker: nullable(stringDecoder),
  name: nullable(stringDecoder),
  quantity: nullable(stringDecoder),
  quantity_micros: nullable(integerDecoder),
  price_cents: nullable(integerDecoder),
  amount_cents: integerDecoder,
  cash_delta_cents: integerDecoder,
  cash_after_cents: integerDecoder,
  realized_pnl_cents: nullable(integerDecoder),
  order_mode: orderModeDecoder,
  requested_amount_cents: nullable(integerDecoder),
  quote_source: nullable(stringDecoder),
  quote_as_of: nullable(stringDecoder),
  created_at: stringDecoder,
});

const decodeOrderResponse = objectDecoder<OrderResponse>({
  order: decodeOrderEntry,
  replayed: booleanDecoder,
  fill_policy: stringDecoder,
});

const decodeActivityPage = objectDecoder<ActivityPage>({
  entries: arrayOf(decodeOrderEntry),
  page: integerDecoder,
  page_size: integerDecoder,
  total: integerDecoder,
  has_next: booleanDecoder,
  has_previous: booleanDecoder,
});

const decodeUserResponse = objectDecoder<{user: User}>({user: decodeUser});
const decodeOkResponse = objectDecoder<{ok: boolean}>({ok: booleanDecoder});
const decodeRegisterResponse = objectDecoder<{user: User; csrf_token: string}>({
  user: decodeUser,
  csrf_token: stringDecoder,
});
const decodeLogoutResponse = objectDecoder<{ok: boolean; csrf_token: string}>({
  ok: booleanDecoder,
  csrf_token: stringDecoder,
});
const decodeSearchResponse = objectDecoder<{query: string; results: SearchResult[]}>({
  query: stringDecoder,
  results: arrayOf(decodeSearchResult),
});
const decodeResetPortfolioResponse = objectDecoder<{user: User; portfolio: Portfolio}>({
  user: decodeUser,
  portfolio: decodePortfolio,
});

let csrfToken = '';

export function setCsrfToken(token: string) {
  csrfToken = token;
}

type RequestOptions = {
  method?: string;
  body?: unknown;
};

async function parsePayload(response: Response): Promise<Record<string, unknown>> {
  const text = await response.text();
  if (!text) return {};
  try {
    const parsed: unknown = JSON.parse(text);
    return decodeRecord(parsed, '$');
  } catch {
    throw new ApiError('The server returned an unreadable response.', response.status, 'invalid_response');
  }
}

function decodePayload<T>(payload: unknown, decoder: Decoder<T>, status: number): T {
  try {
    return decoder(payload, '$');
  } catch (error) {
    if (error instanceof ContractViolation) {
      throw new ApiError('The server returned an unexpected response.', status, 'invalid_response');
    }
    throw error;
  }
}

async function request<T>(
  path: string,
  decoder: Decoder<T>,
  options: RequestOptions = {},
  retryCsrf = true,
): Promise<T> {
  const method = options.method ?? 'GET';
  const headers: Record<string, string> = {Accept: 'application/json'};
  const init: RequestInit = {method, credentials: 'same-origin', headers};
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(options.body);
  }
  if (method !== 'GET') headers['X-CSRFToken'] = csrfToken;

  const response = await fetch(`/api/v2${path}`, init);
  const payload = await parsePayload(response);
  if (typeof payload.csrf_token === 'string') setCsrfToken(payload.csrf_token);

  if (!response.ok) {
    const code = typeof payload.code === 'string' ? payload.code : 'request_failed';
    const message = typeof payload.error === 'string' ? payload.error : `Request failed (${response.status}).`;
    const field = typeof payload.field === 'string' ? payload.field : undefined;
    if (code === 'csrf_failed' && retryCsrf && method !== 'GET') {
      await request<AuthMe>('/auth/me', decodeAuthMe, {}, false);
      return request<T>(path, decoder, options, false);
    }
    throw new ApiError(message, response.status, code, field);
  }
  return decodePayload(payload, decoder, response.status);
}

export const api = {
  me: () => request<AuthMe>('/auth/me', decodeAuthMe),
  register: (body: {email: string; password: string; display_name?: string; starting_cash_cents: number}) =>
    request<{user: User; csrf_token: string}>('/auth/register', decodeRegisterResponse, {method: 'POST', body}),
  login: (body: {email: string; password: string}) =>
    request<{user: User; csrf_token: string}>('/auth/login', decodeRegisterResponse, {method: 'POST', body}),
  logout: () => request<{ok: boolean; csrf_token: string}>('/auth/logout', decodeLogoutResponse, {method: 'POST', body: {}}),
  requestPasswordReset: (email: string) =>
    request<{ok: boolean}>('/auth/password-reset', decodeOkResponse, {method: 'POST', body: {email}}),
  confirmPasswordReset: (token: string, password: string) =>
    request<{ok: boolean}>('/auth/password-reset/confirm', decodeOkResponse, {method: 'POST', body: {token, password}}),
  portfolio: () => request<Portfolio>('/portfolio', decodePortfolio),
  portfolioHistory: (range: PortfolioHistoryRange) =>
    request<PortfolioHistory>(`/portfolio/history?range=${range}`, decodePortfolioHistory),
  search: (query: string) =>
    request<{query: string; results: SearchResult[]}>(`/search?q=${encodeURIComponent(query)}`, decodeSearchResponse),
  market: (ticker: string, range: MarketRange) =>
    request<MarketDetail>(`/markets/${encodeURIComponent(ticker)}?range=${range}`, decodeMarketDetail),
  placeOrder: (body: {
    ticker: string;
    side: 'buy' | 'sell';
    mode: 'shares' | 'dollars';
    quantity?: string;
    amount_cents?: number;
    idempotency_key: string;
    reviewed_price_cents: number;
    reviewed_as_of: string;
  }) => request<OrderResponse>('/orders', decodeOrderResponse, {method: 'POST', body}),
  activity: (page: number, type: ActivityFilter = 'all') =>
    request<ActivityPage>(`/activity?page=${page}&type=${encodeURIComponent(type)}`, decodeActivityPage),
  updateProfile: (displayName: string) =>
    request<{user: User}>('/account', decodeUserResponse, {method: 'PATCH', body: {display_name: displayName}}),
  changeEmail: (currentPassword: string, email: string) =>
    request<{user: User}>('/account/email', decodeUserResponse, {method: 'POST', body: {current_password: currentPassword, email}}),
  changePassword: (currentPassword: string, newPassword: string) =>
    request<{ok: boolean}>('/account/password', decodeOkResponse, {
      method: 'POST',
      body: {current_password: currentPassword, new_password: newPassword},
    }),
  resetPortfolio: (startingCashCents?: number) =>
    request<{user: User; portfolio: Portfolio}>('/account/reset', decodeResetPortfolioResponse, {
      method: 'POST',
      body: {confirm: true, ...(startingCashCents ? {starting_cash_cents: startingCashCents} : {})},
    }),
  deleteAccount: (currentPassword: string) =>
    request<{ok: boolean}>('/account', decodeOkResponse, {method: 'DELETE', body: {current_password: currentPassword}}),
};

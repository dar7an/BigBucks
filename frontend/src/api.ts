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

export type PortfolioHistory = {
  range: string;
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
  delayed: boolean;
  stale: boolean;
  latency: 'real_time' | 'delayed' | 'end_of_day' | 'synthetic' | 'unknown';
  time_basis: 'provider_timestamp' | 'session_close' | 'synthetic' | 'unknown';
};

export type MarketDetail = {
  instrument: Instrument;
  quote: Quote;
  series: {range: string; points: {date: string; close_cents: number}[]; stale: boolean};
  position: Position | null;
  cash_cents: number;
};

export type OrderEntry = {
  id: number;
  kind: 'buy' | 'sell' | 'deposit' | string;
  ticker: string | null;
  name?: string | null;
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
  fill_policy?: string;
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

  constructor(message: string, status: number, code = 'request_failed') {
    super(message);
    this.status = status;
    this.code = code;
  }
}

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
    return JSON.parse(text) as Record<string, unknown>;
  } catch {
    throw new ApiError('The server returned an unreadable response.', response.status, 'invalid_response');
  }
}

async function request<T>(path: string, options: RequestOptions = {}, retryCsrf = true): Promise<T> {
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
    if (code === 'csrf_failed' && retryCsrf && method !== 'GET') {
      await request<AuthMe>('/auth/me', {}, false);
      return request<T>(path, options, false);
    }
    throw new ApiError(message, response.status, code);
  }
  return payload as T;
}

export const api = {
  me: () => request<AuthMe>('/auth/me'),
  register: (body: {email: string; password: string; display_name?: string; starting_cash_cents: number}) =>
    request<{user: User; csrf_token: string}>('/auth/register', {method: 'POST', body}),
  login: (body: {email: string; password: string}) =>
    request<{user: User; csrf_token: string}>('/auth/login', {method: 'POST', body}),
  logout: () => request<{ok: boolean; csrf_token: string}>('/auth/logout', {method: 'POST', body: {}}),
  requestPasswordReset: (email: string) =>
    request<{ok: boolean}>('/auth/password-reset', {method: 'POST', body: {email}}),
  confirmPasswordReset: (token: string, password: string) =>
    request<{ok: boolean}>('/auth/password-reset/confirm', {method: 'POST', body: {token, password}}),
  portfolio: () => request<Portfolio>('/portfolio'),
  portfolioHistory: (range: '1m' | '3m' | '1y' | 'all') =>
    request<PortfolioHistory>(`/portfolio/history?range=${range}`),
  search: (query: string) =>
    request<{query: string; results: SearchResult[]}>(`/search?q=${encodeURIComponent(query)}`),
  market: (ticker: string, range: '1m' | '3m' | '1y' | '5y') =>
    request<MarketDetail>(`/markets/${encodeURIComponent(ticker)}?range=${range}`),
  placeOrder: (body: {
    ticker: string;
    side: 'buy' | 'sell';
    mode: 'shares' | 'dollars';
    quantity?: string;
    amount_cents?: number;
    idempotency_key: string;
    reviewed_price_cents: number;
    reviewed_as_of: string;
  }) => request<OrderResponse>('/orders', {method: 'POST', body}),
  activity: (page: number, type = 'all') =>
    request<ActivityPage>(`/activity?page=${page}&type=${encodeURIComponent(type)}`),
  updateProfile: (displayName: string) =>
    request<{user: User}>('/account', {method: 'PATCH', body: {display_name: displayName}}),
  changeEmail: (currentPassword: string, email: string) =>
    request<{user: User}>('/account/email', {method: 'POST', body: {current_password: currentPassword, email}}),
  changePassword: (currentPassword: string, newPassword: string) =>
    request<{ok: boolean}>('/account/password', {
      method: 'POST',
      body: {current_password: currentPassword, new_password: newPassword},
    }),
  resetPortfolio: (startingCashCents?: number) =>
    request<{user: User; portfolio: Portfolio}>('/account/reset', {
      method: 'POST',
      body: {confirm: true, ...(startingCashCents ? {starting_cash_cents: startingCashCents} : {})},
    }),
  deleteAccount: (currentPassword: string) =>
    request<{ok: boolean}>('/account', {method: 'DELETE', body: {current_password: currentPassword}}),
};

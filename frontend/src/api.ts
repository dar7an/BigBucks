export type User = {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  role: string;
};

export type Position = {
  ticker: string;
  name: string;
  quantity: number;
  last: number | null;
  previous: number | null;
  market_value: number;
  avg_cost: number | null;
  cost: number | null;
  unrealized: number | null;
  day_pnl: number;
  as_of: string | null;
};

export type Portfolio = {
  cash: number;
  invested: number;
  equity: number;
  total_pnl: number;
  total_pnl_pct: number;
  day_pnl: number;
  positions: Position[];
  starting_cash: number;
};

export type Quote = {
  ticker: string;
  name: string;
  last: number;
  previous: number;
  open: number;
  high: number;
  low: number;
  volume: number;
  change: number;
  change_pct: number;
  as_of: string;
  overview: Record<string, string>;
};

export type Series = {ticker: string; dates: string[]; adj_close: number[]; cumulative: number[]};
export type Compare = {
  ticker: string;
  benchmark: string;
  dates: string[];
  a_cum: number[];
  b_cum: number[];
  a_daily: number[];
  b_daily: number[];
  daily_dates: string[];
};
export type Metrics = {
  tickers: string[];
  weight_vector: number[];
  correlation_matrix: number[][];
  covariance_matrix: number[][];
  expected_returns: number[];
  portfolio_return: number | null;
  portfolio_volatility: number | null;
  holding_period_return: number | null;
  sharpe_ratio: number | null;
  n_obs: number;
  window_start: string;
  window_end: string;
  returns_volatilities: [number, number][];
  gmv_point: [number, number] | null;
  notes: string;
};
export type TapeRow = {ticker: string; name: string; shares_bought: number; shares_sold: number};
export type SystemHolding = {ticker: string; name: string; shares: number; last: number | null; market_value: number};

export type Trade = {
  id: number;
  ticker: string;
  quantity: number;
  unit_price: number;
  total_price: number;
  side: string;
  created_at: string;
};

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

let csrfToken = '';
export function setCsrfToken(token: string) {
  csrfToken = token;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  };
  if (options.body) headers['Content-Type'] = 'application/json';
  if (options.method && options.method !== 'GET') headers['X-CSRFToken'] = csrfToken;
  const response = await fetch(`/api/v1${path}`, {
    credentials: 'same-origin',
    ...options,
    headers,
  });
  const payload = await response.json().catch(() => ({}));
  if (payload.csrf_token) setCsrfToken(payload.csrf_token);
  if (!response.ok) throw new ApiError(payload.error || `Request failed (${response.status})`, response.status);
  return payload as T;
}

export const api = {
  me: () => request<{user: User | null; csrf_token: string}>('/auth/me'),
  login: (username: string, password: string) =>
    request<{user: User; csrf_token: string}>('/auth/login', {method: 'POST', body: JSON.stringify({username, password})}),
  register: (body: Record<string, string>) =>
    request<{ok: boolean}>('/auth/register', {method: 'POST', body: JSON.stringify(body)}),
  logout: () => request<{ok: boolean; csrf_token: string}>('/auth/logout', {method: 'POST', body: '{}'}),
  portfolio: () => request<Portfolio>('/portfolio'),
  tickers: () => request<{tickers: string[]}>('/tickers'),
  quote: (ticker: string) => request<Quote>(`/quote/${encodeURIComponent(ticker)}`),
  series: (ticker: string) => request<Series>(`/series/${encodeURIComponent(ticker)}`),
  compare: (ticker: string) => request<Compare>(`/compare/${encodeURIComponent(ticker)}`),
  trade: (ticker: string, quantity: string, side: string) =>
    request<{trade: unknown; portfolio: Portfolio}>('/trade', {method: 'POST', body: JSON.stringify({ticker, quantity, side})}),
  metrics: () => request<Metrics>('/metrics'),
  history: (page = 1) => request<{trades: Trade[]; page: number; has_next: boolean; has_previous: boolean}>(`/history?page=${page}`),
  account: (body: Record<string, string>) => request<{ok: boolean}>('/account', {method: 'POST', body: JSON.stringify(body)}),
  adminSummary: () => request<{date: string; tape: TapeRow[]; users: User[]}>('/admin/summary'),
  adminHoldings: () => request<{holdings: SystemHolding[]}>('/admin/holdings'),
  adminAnalysis: () => request<Metrics>('/admin/analysis'),
  adminUserMetrics: (userId: number) => request<Metrics>(`/admin/users/${userId}/metrics`),
};

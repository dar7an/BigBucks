import {afterEach, beforeEach, describe, expect, test, vi} from 'vitest';
import {ApiError, api, setCsrfToken} from '../api';
import {makeOrderResponse, makePortfolio, makeUser} from '../test/api-fixtures';

const fetchMock = vi.fn<typeof fetch>();

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {'Content-Type': 'application/json'},
  });
}

function urlAt(index: number): string {
  return String(fetchMock.mock.calls[index][0]);
}

function initAt(index: number): RequestInit {
  return fetchMock.mock.calls[index][1] ?? {};
}

function headerAt(index: number, name: string): string | null {
  return new Headers(initAt(index).headers).get(name);
}

function jsonBodyAt(index: number): unknown {
  const body = initAt(index).body;
  return typeof body === 'string' ? JSON.parse(body) : null;
}

describe('api client', () => {
  beforeEach(() => {
    setCsrfToken('seed-token');
    fetchMock.mockReset();
    vi.stubGlobal('fetch', fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  test('requests v2 GET paths as same-origin JSON without a CSRF header', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(makePortfolio()));

    await api.portfolio();

    expect(urlAt(0)).toBe('/api/v2/portfolio');
    expect(initAt(0)).toMatchObject({method: 'GET', credentials: 'same-origin'});
    expect(headerAt(0, 'Accept')).toBe('application/json');
    expect(headerAt(0, 'Content-Type')).toBeNull();
    expect(headerAt(0, 'X-CSRFToken')).toBeNull();
  });

  test('encodes query parameters inside v2 paths', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({query: 'alpha beta&co', results: []}));

    await api.search('alpha beta&co');

    expect(urlAt(0)).toBe('/api/v2/search?q=alpha%20beta%26co');
  });

  test('posts JSON with the current CSRF token and adopts replacement tokens from auth payloads', async () => {
    fetchMock.mockImplementation(input => {
      if (String(input) === '/api/v2/auth/login') {
        return Promise.resolve(jsonResponse({user: makeUser(), csrf_token: 'rotated-token'}));
      }
      return Promise.resolve(jsonResponse(makeOrderResponse(), 201));
    });
    const credentials = {email: 'ada@example.com', password: 'correct horse battery staple'};
    const order = {
      ticker: 'ABC',
      side: 'buy' as const,
      mode: 'shares' as const,
      quantity: '1.5',
      idempotency_key: 'test-key-1',
      reviewed_price_cents: 33333,
      reviewed_as_of: '2026-01-02T15:00:00Z',
    };

    await api.login(credentials);
    await api.placeOrder(order);

    expect(urlAt(0)).toBe('/api/v2/auth/login');
    expect(urlAt(1)).toBe('/api/v2/orders');
    expect(initAt(0)).toMatchObject({method: 'POST', credentials: 'same-origin'});
    expect(headerAt(0, 'Content-Type')).toBe('application/json');
    expect(headerAt(0, 'X-CSRFToken')).toBe('seed-token');
    expect(headerAt(1, 'X-CSRFToken')).toBe('rotated-token');
    expect(jsonBodyAt(0)).toEqual(credentials);
    expect(jsonBodyAt(1)).toEqual(order);
  });

  test('throws ApiError with server-supplied JSON error details', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({error: 'Not enough cash for this order.', code: 'insufficient_cash'}, 422),
    );

    const error = await api.portfolio().catch((err: unknown) => err);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      message: 'Not enough cash for this order.',
      status: 422,
      code: 'insufficient_cash',
    });
  });

  test('throws invalid_response when the server does not return JSON', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response('not json', {status: 500, headers: {'Content-Type': 'application/json'}}),
    );

    const error = await api.portfolio().catch((err: unknown) => err);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      message: 'The server returned an unreadable response.',
      status: 500,
      code: 'invalid_response',
    });
  });

  test('refreshes a failed CSRF token through auth/me and retries the mutation once', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({error: 'Your session expired. Refresh and try again.', code: 'csrf_failed'}, 403))
      .mockResolvedValueOnce(jsonResponse({user: null, csrf_token: 'fresh-token', password_reset_available: false}))
      .mockResolvedValueOnce(jsonResponse(makeOrderResponse(), 201));
    const order = {
      ticker: 'ABC',
      side: 'buy' as const,
      mode: 'dollars' as const,
      amount_cents: 1000,
      idempotency_key: 'test-key-2',
      reviewed_price_cents: 33333,
      reviewed_as_of: '2026-01-02T15:00:00Z',
    };

    await api.placeOrder(order);

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(urlAt(0)).toBe('/api/v2/orders');
    expect(urlAt(1)).toBe('/api/v2/auth/me');
    expect(urlAt(2)).toBe('/api/v2/orders');
    expect(headerAt(0, 'X-CSRFToken')).toBe('seed-token');
    expect(headerAt(1, 'X-CSRFToken')).toBeNull();
    expect(headerAt(2, 'X-CSRFToken')).toBe('fresh-token');
    expect(jsonBodyAt(2)).toEqual(order);
  });

  test('does not retry a mutation more than once after repeated CSRF failures', async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({error: 'Your session expired. Refresh and try again.', code: 'csrf_failed'}, 403))
      .mockResolvedValueOnce(jsonResponse({user: null, csrf_token: 'fresh-token', password_reset_available: false}))
      .mockResolvedValueOnce(jsonResponse({error: 'Your session expired. Refresh and try again.', code: 'csrf_failed'}, 403));

    const error = await api
      .placeOrder({ticker: 'ABC', side: 'buy', mode: 'shares', quantity: '1', idempotency_key: 'test-key-3', reviewed_price_cents: 33333, reviewed_as_of: '2026-01-02T15:00:00Z'})
      .catch((err: unknown) => err);

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({status: 403, code: 'csrf_failed'});
  });
});

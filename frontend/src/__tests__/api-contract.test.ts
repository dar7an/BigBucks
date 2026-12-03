import {beforeEach, describe, expect, test, vi} from 'vitest';
import {ApiError, api} from '../api';
import {
  makeActivityPage,
  makeMarketDetail,
  makeOrderResponse,
  makePortfolio,
  makeUser,
} from '../test/api-fixtures';

const fetchMock = vi.fn<typeof fetch>();

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), {status, headers: {'Content-Type': 'application/json'}});
}

async function expectInvalidResponse(promise: Promise<unknown>) {
  const error = await promise.catch((err: unknown) => err);
  expect(error).toBeInstanceOf(ApiError);
  expect(error).toMatchObject({code: 'invalid_response'});
}

describe('API response contract decoders', () => {
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal('fetch', fetchMock);
  });

  test('accepts the documented auth, portfolio, market, order, and activity response shapes', async () => {
    const authMe = {user: makeUser(), csrf_token: 'token', password_reset_available: true};
    const responses = [
      authMe,
      makePortfolio(),
      makeMarketDetail(),
      makeOrderResponse(),
      makeActivityPage(),
    ];
    for (const payload of responses) fetchMock.mockResolvedValueOnce(jsonResponse(payload));

    await expect(api.me()).resolves.toEqual(authMe);
    await expect(api.portfolio()).resolves.toEqual(makePortfolio());
    await expect(api.market('AAPL', '1y')).resolves.toEqual(makeMarketDetail());
    await expect(
      api.placeOrder({
        ticker: 'AAPL',
        side: 'buy',
        mode: 'shares',
        quantity: '1.5',
        idempotency_key: 'contract-key',
        reviewed_price_cents: 15_000,
        reviewed_as_of: '2026-01-02T20:59:00+00:00',
      }),
    ).resolves.toEqual(makeOrderResponse());
    await expect(api.activity(1, 'all')).resolves.toEqual(makeActivityPage());
  });

  test('rejects the stale delayed quote field instead of silently accepting drift', async () => {
    const drifted = {...makeMarketDetail(), quote: {...makeMarketDetail().quote, delayed: false}};
    fetchMock.mockResolvedValueOnce(jsonResponse(drifted));

    await expectInvalidResponse(api.market('AAPL', '1y'));
  });

  test('rejects a position missing the corporate-action freeze semantics', async () => {
    const portfolio = makePortfolio();
    const [{corporate_action_frozen: _omitted, ...positionWithoutFreeze}] = portfolio.positions;
    fetchMock.mockResolvedValueOnce(jsonResponse({...portfolio, positions: [positionWithoutFreeze]}));

    await expectInvalidResponse(api.portfolio());
  });

  test('rejects missing and extra response keys at the HTTP seam', async () => {
    const portfolio = makePortfolio();
    const {positions: _missing, ...withoutPositions} = portfolio;
    fetchMock.mockResolvedValueOnce(jsonResponse(withoutPositions));
    await expectInvalidResponse(api.portfolio());

    fetchMock.mockResolvedValueOnce(jsonResponse({...makeActivityPage(), unexpected: true}));
    await expectInvalidResponse(api.activity(1));
  });

  test('rejects widened order kinds outside the documented union', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({...makeActivityPage(), entries: [{...makeActivityPage().entries[0], kind: 'short'}]}),
    );

    await expectInvalidResponse(api.activity(1));
  });
});

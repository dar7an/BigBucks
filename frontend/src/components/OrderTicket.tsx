import {useRef, useState, type FormEvent} from 'react';
import {api, ApiError, type OrderResponse, type Position, type Quote} from '../api';
import {
  buyNotionalCents,
  cents,
  dateTime,
  parseDollarsToCents,
  parseQuantityMicros,
  quantityForAmount,
  quantityFromMicros,
  sellNotionalCents,
} from '../lib/format';
import {focusNamedField} from '../lib/focus';
import {BusyButton, Button} from './Button';
import {FormMessage, TextField} from './Fields';
import {Segmented} from './Segmented';

type OrderTicketProps = {
  ticker: string;
  quote: Quote;
  position: Position | null;
  cashCents: number;
  onFilled: () => void;
};

type Side = 'buy' | 'sell';
type Mode = 'shares' | 'dollars';

function validateOrder(input: {
  side: Side;
  quantityMicros: bigint;
  estimatedCents: number;
  cashCents: number;
  position: Position | null;
}): string {
  if (input.estimatedCents <= 0) return 'The order value must be at least $0.01.';
  if (input.side === 'buy' && input.estimatedCents > input.cashCents) return 'Not enough cash for this order.';
  if (input.side === 'sell') {
    const held = BigInt(input.position?.quantity_micros ?? 0);
    if (input.quantityMicros > held) return `You hold ${quantityFromMicros(held)} shares.`;
  }
  return '';
}

export function OrderTicket({ticker, quote, position, cashCents, onFilled}: OrderTicketProps) {
  const [side, setSide] = useState<Side>('buy');
  const [mode, setMode] = useState<Mode>('shares');
  const [sharesInput, setSharesInput] = useState('');
  const [dollarsInput, setDollarsInput] = useState('');
  const [reviewing, setReviewing] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState<OrderResponse | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [validationVisible, setValidationVisible] = useState(false);
  const submissionRef = useRef<{fingerprint: string; key: string} | null>(null);

  const rawQuantityMicros = mode === 'shares' ? parseQuantityMicros(sharesInput) : null;
  const amountCents = mode === 'dollars' ? parseDollarsToCents(dollarsInput) : null;
  const quantityMicros =
    mode === 'shares'
      ? rawQuantityMicros
      : amountCents && amountCents > 0
        ? quantityForAmount(amountCents, quote.price_cents)
        : null;
  const estimatedCents = quantityMicros
    ? side === 'buy'
      ? buyNotionalCents(quantityMicros, quote.price_cents)
      : sellNotionalCents(quantityMicros, quote.price_cents)
    : 0;
  const quantityText = quantityMicros ? quantityFromMicros(quantityMicros) : '—';
  const resultingCash = side === 'buy' ? cashCents - estimatedCents : cashCents + estimatedCents;

  function inputInvalidReason(): string {
    if (mode === 'shares' && !rawQuantityMicros) return 'Enter a share quantity greater than zero, with at most 6 decimal places.';
    if (mode === 'dollars' && (!amountCents || amountCents <= 0)) return 'Enter a dollar amount greater than zero.';
    if (mode === 'dollars' && quantityMicros === 0n) return 'That amount is too small to buy any fraction of a share.';
    if (!quantityMicros) return 'Enter a valid order amount.';
    return validateOrder({side, quantityMicros, estimatedCents, cashCents, position});
  }

  function edit(next: () => void) {
    next();
    setReviewing(false);
    setError('');
    setSuccess(null);
  }

  function reviewOrder() {
    const message = inputInvalidReason();
    setValidationVisible(true);
    if (message) {
      setError(message);
      setReviewing(false);
      focusNamedField(mode === 'shares' ? 'order-shares' : 'order-dollars');
      return;
    }
    setError('');
    setReviewing(true);
  }

  async function submitOrder() {
    if (!quantityMicros) return;
    const base =
      mode === 'shares'
        ? {ticker, side, mode, quantity: quantityFromMicros(quantityMicros)}
        : {ticker, side, mode, amount_cents: amountCents ?? 0};
    const fingerprint = JSON.stringify({...base, p: quote.price_cents, at: quote.as_of});
    if (!submissionRef.current || submissionRef.current.fingerprint !== fingerprint) {
      submissionRef.current = {fingerprint, key: crypto.randomUUID()};
    }
    setSubmitting(true);
    setError('');
    setSuccess(null);
    try {
        const response = await api.placeOrder({
        ...base,
        idempotency_key: submissionRef.current.key,
        reviewed_price_cents: quote.price_cents,
        reviewed_as_of: quote.as_of,
      });
      submissionRef.current = null;
      setSuccess(response);
      setReviewing(false);
      setSharesInput('');
      setDollarsInput('');
      setValidationVisible(false);
      onFilled();
    } catch (err) {
      if (err instanceof ApiError && err.code === 'quote_changed') {
        setError('The price changed while you were reviewing. Review the current quote before submitting again.');
        setReviewing(false);
        onFilled();
      } else {
        setError(err instanceof Error ? err.message : 'The order could not be placed.');
      }
    } finally {
      setSubmitting(false);
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (reviewing) void submitOrder();
    else reviewOrder();
  }

  const validation = inputInvalidReason();
  const orderVerb = side === 'buy' ? 'Buy' : 'Sell';
  const corporateActionFrozen = Boolean(position?.corporate_action_frozen);
  const orderEntryDisabled = submitting || quote.stale || corporateActionFrozen;

  return (
    <section className="order-ticket" aria-labelledby="order-ticket-title">
      <div className="section-heading-row">
        <h2 id="order-ticket-title">Order</h2>
        <span className="mono-chip">{ticker}</span>
      </div>
      {quote.stale && (
        <FormMessage kind="error">This quote is stale. Order entry is unavailable until fresh market data returns.</FormMessage>
      )}
      {corporateActionFrozen && (
        <FormMessage kind="error">Trading is frozen because a possible corporate action makes this position quantity unreliable.</FormMessage>
      )}
      <form onSubmit={onSubmit} noValidate>
        <div className="field-stack">
          <div>
            <span className="control-label" id="order-side-label">Side</span>
            <Segmented
              label="Order side"
              value={side}
              onValueChange={value => edit(() => setSide(value))}
              options={[{value: 'buy', label: 'Buy'}, {value: 'sell', label: 'Sell'}]}
              disabled={submitting}
            />
          </div>
          <div>
            <span className="control-label" id="order-mode-label">Amount type</span>
            <Segmented
              label="Order amount type"
              value={mode}
              onValueChange={value => edit(() => setMode(value))}
              options={[{value: 'shares', label: 'Shares'}, {value: 'dollars', label: 'Dollars'}]}
              disabled={submitting}
            />
          </div>
          {mode === 'shares' ? (
            <TextField
              label="Shares"
              name="order-shares"
              value={sharesInput}
              onValueChange={value => edit(() => setSharesInput(value))}
              inputMode="decimal"
              placeholder="0.000001"
              required
              disabled={orderEntryDisabled}
              onBlur={() => setValidationVisible(true)}
            />
          ) : (
            <TextField
              label="Dollars"
              name="order-dollars"
              value={dollarsInput}
              onValueChange={value => edit(() => setDollarsInput(value))}
              inputMode="decimal"
              placeholder="100.00"
              required
              disabled={orderEntryDisabled}
              onBlur={() => setValidationVisible(true)}
            />
          )}
        </div>

        <dl className="estimate-list">
          <div><dt>Reference price</dt><dd>{cents(quote.price_cents)}</dd></div>
          <div><dt>Estimated quantity</dt><dd>{quantityText}</dd></div>
          <div><dt>{side === 'buy' ? 'Estimated cost' : 'Estimated proceeds'}</dt><dd>{quantityMicros ? cents(estimatedCents) : '—'}</dd></div>
          <div><dt>Resulting cash</dt><dd className={resultingCash < 0 ? 'loss' : ''}>{quantityMicros ? cents(resultingCash) : cents(cashCents)}</dd></div>
        </dl>
        <p className="quote-meta">
          {quote.latency.replace('_', ' ')} quote · {quote.time_basis.replace('_', ' ')} · {quote.source} · {dateTime(quote.as_of)}
        </p>
        <div className="order-feedback">
          {validationVisible && validation && !reviewing && !error ? <FormMessage kind="error">{validation}</FormMessage> : null}
          {error && <FormMessage kind="error">{error}</FormMessage>}
          {success && (
            <FormMessage kind="success">
              {success.replayed ? 'This order was already recorded.' : 'Order filled.'} {success.order.quantity} {ticker} at {cents(success.order.price_cents)}.
            </FormMessage>
          )}
        </div>

        {reviewing ? (
          <div className="review-box">
            <h3>Review order</h3>
            <dl>
              <div><dt>Action</dt><dd>{orderVerb} {quantityText} {ticker}</dd></div>
              <div><dt>Estimated value</dt><dd>{cents(estimatedCents)}</dd></div>
              <div><dt>Price time</dt><dd>{dateTime(quote.as_of)}</dd></div>
              <div><dt>Quote reference</dt><dd>{cents(quote.price_cents)} · {quote.latency.replace('_', ' ')} · {quote.time_basis.replace('_', ' ')}</dd></div>
            </dl>
            <p className="fine-print">
              Paper execution model: if this reviewed quote remains authoritative, the paper order fills immediately
              at this reference price and time. Real spread, liquidity, slippage, commissions, and taxes are not modeled.
            </p>
            <div className="button-row">
              <Button type="button" variant="secondary" onClick={() => setReviewing(false)} disabled={submitting}>
                Edit
              </Button>
              <BusyButton type="submit" busy={submitting} disabled={quote.stale || corporateActionFrozen} pendingLabel="Submitting…" pendingAnnouncement="Submitting order">
                Submit {side}
              </BusyButton>
            </div>
          </div>
        ) : (
          <Button type="submit" className="full-width" disabled={orderEntryDisabled}>
            Review order
          </Button>
        )}
      </form>
    </section>
  );
}

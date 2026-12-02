const moneyFormatter = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function cents(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || !Number.isFinite(amount)) return '—';
  return moneyFormatter.format(amount / 100);
}

export function signedCents(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || !Number.isFinite(amount)) return '—';
  const rendered = moneyFormatter.format(Math.abs(amount) / 100);
  return amount < 0 ? `−${rendered}` : `+${rendered}`;
}

export function percent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return `${value.toFixed(2)}%`;
}

export function signedPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  if (value === 0) return '0.00%';
  return `${value > 0 ? '+' : '−'}${Math.abs(value).toFixed(2)}%`;
}

export function quantity(value: string | null | undefined): string {
  if (!value) return '—';
  return value.includes('.') ? value.replace(/0+$/, '').replace(/\.$/, '') : value;
}

export function dateTime(value: string | null | undefined): string {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  }).format(date);
}

export function shortDate(value: string): string {
  const date = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat('en-US', {month: 'short', day: 'numeric', year: '2-digit', timeZone: 'UTC'}).format(date);
}

export function parseDollarsToCents(raw: string): number | null {
  const normalized = raw.trim();
  if (!/^\$?(?:\d+|\d{1,3}(?:,\d{3})+)(\.\d{1,2})?$/.test(normalized)) return null;
  const [whole, fraction = ''] = normalized.replace(/[$,]/g, '').split('.');
  const value = Number(whole) * 100 + Number(fraction.padEnd(2, '0') || 0);
  return Number.isSafeInteger(value) ? value : null;
}

export function formatDollarsInput(centsValue: number): string {
  return (centsValue / 100).toFixed(2);
}

export function parseQuantityMicros(raw: string): bigint | null {
  const text = raw.trim();
  if (!/^\d+(\.\d{1,6})?$/.test(text)) return null;
  const [whole, fraction = ''] = text.split('.');
  const micros = BigInt(whole) * 1_000_000n + BigInt((fraction + '000000').slice(0, 6));
  if (micros <= 0n || micros > 1_000_000n * 1_000_000n) return null;
  return micros;
}

export function quantityFromMicros(micros: bigint | number): string {
  const value = typeof micros === 'bigint' ? micros : BigInt(micros);
  const whole = value / 1_000_000n;
  const fraction = (value % 1_000_000n).toString().padStart(6, '0').replace(/0+$/, '');
  return fraction ? `${whole}.${fraction}` : whole.toString();
}

export function notionalCents(quantityMicros: bigint, priceCents: number): number {
  const numerator = quantityMicros * BigInt(priceCents);
  const denominator = 1_000_000n;
  return Number((2n * numerator + denominator) / (2n * denominator));
}

export function buyNotionalCents(quantityMicros: bigint, priceCents: number): number {
  const numerator = quantityMicros * BigInt(priceCents);
  const denominator = 1_000_000n;
  return Number((numerator + denominator - 1n) / denominator);
}

export function sellNotionalCents(quantityMicros: bigint, priceCents: number): number {
  const numerator = quantityMicros * BigInt(priceCents);
  return Number(numerator / 1_000_000n);
}

export function quantityForAmount(amountCents: number, priceCents: number): bigint {
  return (BigInt(amountCents) * 1_000_000n) / BigInt(priceCents);
}

export function tone(value: number | null | undefined): 'gain' | 'loss' | 'flat' {
  if (value === null || value === undefined || value === 0) return 'flat';
  return value > 0 ? 'gain' : 'loss';
}

import {describe, expect, test} from 'vitest';
import {
  buyNotionalCents,
  cents,
  formatDollarsInput,
  notionalCents,
  parseDollarsToCents,
  parseQuantityMicros,
  quantity,
  quantityForAmount,
  quantityFromMicros,
  sellNotionalCents,
  signedCents,
  signedPercent,
} from '../format';

describe('cents', () => {
  test('formats exact cent amounts in USD', () => {
    expect(cents(0)).toBe('$0.00');
    expect(cents(1)).toBe('$0.01');
    expect(cents(123456789)).toBe('$1,234,567.89');
    expect(cents(-123456)).toBe('-$1,234.56');
  });

  test('renders missing and non-finite amounts as unavailable', () => {
    expect(cents(null)).toBe('—');
    expect(cents(undefined)).toBe('—');
    expect(cents(Number.NaN)).toBe('—');
    expect(cents(Number.POSITIVE_INFINITY)).toBe('—');
  });
});

describe('signedCents', () => {
  test('uses explicit plus and Unicode minus signs', () => {
    expect(signedCents(1234)).toBe('+$12.34');
    expect(signedCents(-1234)).toBe('−$12.34');
    expect(signedCents(0)).toBe('+$0.00');
  });

  test('renders missing and non-finite amounts as unavailable', () => {
    expect(signedCents(null)).toBe('—');
    expect(signedCents(undefined)).toBe('—');
    expect(signedCents(Number.NaN)).toBe('—');
  });
});

describe('signedPercent', () => {
  test('preserves the sign of the underlying value even when it rounds to zero', () => {
    expect(signedPercent(-0.001)).toBe('−0.00%');
    expect(signedPercent(0.001)).toBe('+0.00%');
  });

  test('omits a sign only at exact zero', () => {
    expect(signedPercent(0)).toBe('0.00%');
    expect(signedPercent(null)).toBe('—');
  });
});

describe('parseDollarsToCents', () => {
  test.each([
    ['1', 100],
    ['1.2', 120],
    ['1.23', 123],
    ['$1,234.56', 123456],
    [' 1234.56 ', 123456],
    ['0001.20', 120],
  ])('parses %s exactly', (input, expected) => {
    expect(parseDollarsToCents(input)).toBe(expected);
  });

  test.each([
    '',
    'abc',
    '-1',
    '+1',
    '.12',
    '1.',
    '1.234',
    '1.2.3',
    '1,2',
    '1,23',
    '12,34.56',
    '1$2',
    '$$1.00',
    '$100,000,000,000,000.00',
  ])('rejects %s', input => {
    expect(parseDollarsToCents(input)).toBeNull();
  });

  test('does not rely on binary floating point arithmetic', () => {
    expect(parseDollarsToCents('19.99')).toBe(1999);
    expect(parseDollarsToCents('0.07')).toBe(7);
  });
});

describe('formatDollarsInput', () => {
  test('serializes cents to a fixed two-decimal dollar string', () => {
    expect(formatDollarsInput(0)).toBe('0.00');
    expect(formatDollarsInput(7)).toBe('0.07');
    expect(formatDollarsInput(123456)).toBe('1234.56');
  });
});

describe('quantity display', () => {
  test('trims trailing fractional zeros without changing significant digits', () => {
    expect(quantity('1.230000')).toBe('1.23');
    expect(quantity('1.000000')).toBe('1');
    expect(quantity('10')).toBe('10');
    expect(quantity('0.000001')).toBe('0.000001');
  });

  test('renders missing quantities as unavailable', () => {
    expect(quantity(null)).toBe('—');
    expect(quantity(undefined)).toBe('—');
    expect(quantity('')).toBe('—');
  });
});

describe('parseQuantityMicros', () => {
  test.each([
    ['1', 1_000_000n],
    ['0.000001', 1n],
    ['1.234567', 1_234_567n],
    [' 2.5 ', 2_500_000n],
    ['1000000', 1_000_000_000_000n],
  ])('parses %s into micro-shares', (input, expected) => {
    expect(parseQuantityMicros(input)).toBe(expected);
  });

  test.each([
    '',
    '0',
    '0.000000',
    '-1',
    '+1',
    '.5',
    '1.',
    '1.0000001',
    '1,000',
    '1000000.000001',
    'abc',
  ])('rejects %s', input => {
    expect(parseQuantityMicros(input)).toBeNull();
  });
});

describe('quantityFromMicros', () => {
  test('serializes micro-shares without trailing zeros', () => {
    expect(quantityFromMicros(1n)).toBe('0.000001');
    expect(quantityFromMicros(1_000_000n)).toBe('1');
    expect(quantityFromMicros(1_234_567n)).toBe('1.234567');
    expect(quantityFromMicros(2_500_000)).toBe('2.5');
  });

  test('round-trips supported decimal quantities exactly', () => {
    for (const input of ['0.000001', '1', '1.234567', '999999.999999']) {
      const micros = parseQuantityMicros(input);
      expect(micros).not.toBeNull();
      expect(quantityFromMicros(micros!)).toBe(input);
    }
  });
});

describe('notional rounding', () => {
  test('display notional rounds half up to the nearest cent', () => {
    expect(notionalCents(1n, 499_999)).toBe(0);
    expect(notionalCents(1n, 500_000)).toBe(1);
    expect(notionalCents(1_000_000n, 12_345)).toBe(12_345);
  });

  test('buy notional rounds up so a fill never undercharges', () => {
    expect(buyNotionalCents(1n, 400_000)).toBe(1);
    expect(buyNotionalCents(1n, 500_000)).toBe(1);
    expect(buyNotionalCents(1_000_000n, 12_345)).toBe(12_345);
  });

  test('sell notional rounds down so a fill never overpays', () => {
    expect(sellNotionalCents(1n, 500_000)).toBe(0);
    expect(sellNotionalCents(1n, 500_001)).toBe(0);
    expect(sellNotionalCents(2n, 500_000)).toBe(1);
    expect(sellNotionalCents(1_000_000n, 12_345)).toBe(12_345);
  });
});

describe('quantityForAmount', () => {
  test('returns the largest micro-share quantity affordable at the price', () => {
    expect(quantityForAmount(1_000, 300)).toBe(3_333_333n);
    expect(quantityForAmount(1_000, 250)).toBe(4_000_000n);
    expect(quantityForAmount(10_000, 33_333)).toBe(300_003n);
  });

  test('floors amounts that cannot buy one micro-share to zero', () => {
    expect(quantityForAmount(1, 2_000_001)).toBe(0n);
  });
});

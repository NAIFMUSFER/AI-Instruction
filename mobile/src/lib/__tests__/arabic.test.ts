import assert from 'node:assert/strict';
import { test } from 'node:test';

import { formatDate, formatNumber, formatPercent, toArabicDigits } from '../arabic';

test('toArabicDigits replaces every ASCII digit and nothing else', () => {
  assert.equal(toArabicDigits('0123456789'), '٠١٢٣٤٥٦٧٨٩');
  assert.equal(toArabicDigits(2026), '٢٠٢٦');
  assert.equal(toArabicDigits('20×25 م'), '٢٠×٢٥ م');
  assert.equal(toArabicDigits('بدون أرقام'), 'بدون أرقام');
});

test('formatNumber prints whole numbers with Arabic digits and grouping', () => {
  assert.equal(formatNumber(0), '٠');
  assert.equal(formatNumber(7), '٧');
  assert.equal(formatNumber(20), '٢٠');
  assert.equal(formatNumber(999), '٩٩٩');
  assert.equal(formatNumber(1000), '١٬٠٠٠');
  assert.equal(formatNumber(1234567), '١٬٢٣٤٬٥٦٧');
  assert.equal(formatNumber(1234567, { grouping: false }), '١٢٣٤٥٦٧');
});

test('formatNumber keeps exactly the requested fraction digits', () => {
  assert.equal(formatNumber(3, { fractionDigits: 2 }), '٣٫٠٠');
  assert.equal(formatNumber(0.5, { fractionDigits: 2 }), '٠٫٥٠');
  assert.equal(formatNumber(1234.5, { fractionDigits: 1 }), '١٬٢٣٤٫٥');
  assert.equal(formatNumber(12.3456, { fractionDigits: 2 }), '١٢٫٣٥');
  assert.equal(formatNumber(12.3449, { fractionDigits: 2 }), '١٢٫٣٤');
  assert.equal(formatNumber(1e-7, { fractionDigits: 3 }), '٠٫٠٠٠');
});

test('formatNumber rounds half away from zero on the decimal value', () => {
  // toFixed gives 1.00 and 8.57 here because of binary floating point.
  assert.equal(formatNumber(1.005, { fractionDigits: 2 }), '١٫٠١');
  assert.equal(formatNumber(8.575, { fractionDigits: 2 }), '٨٫٥٨');
  assert.equal(formatNumber(0.5), '١');
  assert.equal(formatNumber(1.5), '٢');
  assert.equal(formatNumber(2.5), '٣');
  assert.equal(formatNumber(999.5), '١٬٠٠٠');
  assert.equal(formatNumber(99.995, { fractionDigits: 2 }), '١٠٠٫٠٠');
});

test('formatNumber handles negatives, negative zero and non-numbers', () => {
  assert.equal(formatNumber(-3), '−٣');
  assert.equal(formatNumber(-1234.5, { fractionDigits: 1 }), '−١٬٢٣٤٫٥');
  assert.equal(formatNumber(-0.004, { fractionDigits: 2 }), '٠٫٠٠');
  assert.equal(formatNumber(-0), '٠');
  assert.equal(formatNumber(Number.NaN), '—');
  assert.equal(formatNumber(Number.POSITIVE_INFINITY), '—');
  assert.equal(formatNumber('12' as unknown as number), '—');
});

test('formatNumber prints very large and very small numbers without exponents', () => {
  assert.equal(formatNumber(1e21, { grouping: false }), '١' + '٠'.repeat(21));
  assert.equal(formatNumber(1.5e-7, { fractionDigits: 6 }), '٠٫٠٠٠٠٠٠');
  assert.equal(formatNumber(2.5e-6, { fractionDigits: 6 }), '٠٫٠٠٠٠٠٣');
});

test('formatNumber clamps the fraction digits to 0..6', () => {
  assert.equal(formatNumber(1.23456789, { fractionDigits: 20 }), '١٫٢٣٤٥٦٨');
  assert.equal(formatNumber(1.9, { fractionDigits: -2 }), '٢');
  assert.equal(formatNumber(1.9, { fractionDigits: Number.NaN }), '٢');
});

test('formatPercent matches the reference screen', () => {
  assert.equal(formatPercent(0), '٠٪');
  assert.equal(formatPercent(20), '٢٠٪');
  assert.equal(formatPercent(40), '٤٠٪');
  assert.equal(formatPercent(100), '١٠٠٪');
  assert.equal(formatPercent(Number.NaN), '—');
});

test('formatDate prints day, Arabic month name and year', () => {
  assert.equal(formatDate(new Date(2026, 11, 5, 12)), '٥ ديسمبر ٢٠٢٦');
  assert.equal(formatDate(new Date(2027, 0, 31, 9)), '٣١ يناير ٢٠٢٧');
  assert.equal(formatDate(new Date(2026, 7, 1, 9)), '١ أغسطس ٢٠٢٦');
});

test('formatDate accepts ISO text and returns empty text for a bad value', () => {
  const iso = new Date(2026, 10, 30, 15, 45).toISOString();
  assert.equal(formatDate(iso), '٣٠ نوفمبر ٢٠٢٦');
  assert.equal(formatDate('not a date'), '');
  assert.equal(formatDate(null), '');
  assert.equal(formatDate(undefined), '');
  assert.equal(formatDate(''), '');
});

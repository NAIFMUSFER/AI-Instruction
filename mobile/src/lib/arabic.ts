/**
 * Arabic number and date text.
 *
 * `toLocaleString('ar-SA')` is not used: its output differs between engines
 * (Hermes, JavaScriptCore, V8) in digits, separators and hidden marks. These
 * functions build the text themselves, so every device shows the same thing.
 */

const ARABIC_INDIC_DIGITS = '٠١٢٣٤٥٦٧٨٩';
/** U+066B ARABIC DECIMAL SEPARATOR. */
export const DECIMAL_SEPARATOR = '٫';
/** U+066C ARABIC THOUSANDS SEPARATOR. */
export const THOUSANDS_SEPARATOR = '٬';
/** U+066A ARABIC PERCENT SIGN. */
export const PERCENT_SIGN = '٪';
/** U+2212 MINUS SIGN. */
export const MINUS_SIGN = '−';
/** Shown for a value that is not a finite number. */
export const NO_VALUE = '—';

/** The largest number of fraction digits `formatNumber` accepts. */
const MAX_FRACTION_DIGITS = 6;

/** Replaces every ASCII digit with its Arabic-Indic digit; nothing else changes. */
export function toArabicDigits(text: string | number): string {
  return String(text).replace(/[0-9]/g, (digit) => ARABIC_INDIC_DIGITS[Number(digit)]);
}

export type FormatNumberOptions = {
  /** Exactly this many digits after the decimal separator. Default 0. */
  fractionDigits?: number;
  /** Group the integer part in threes. Default true. */
  grouping?: boolean;
};

/**
 * A number in Arabic-Indic digits with a fixed number of fraction digits,
 * rounded half away from zero on the decimal value (1.005 at two digits is
 * «١٫٠١», not the «١٫٠٠» binary floating point would give).
 */
export function formatNumber(value: number, options: FormatNumberOptions = {}): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return NO_VALUE;
  const requested = options.fractionDigits ?? 0;
  const fractionDigits = Number.isFinite(requested)
    ? Math.min(MAX_FRACTION_DIGITS, Math.max(0, Math.trunc(requested)))
    : 0;
  const grouping = options.grouping ?? true;

  const rounded = roundDecimal(Math.abs(value), fractionDigits);
  const [integerPart, fractionPart = ''] = rounded.split('.');
  const integerText = grouping ? groupThousands(integerPart) : integerPart;
  const isZero = /^0*$/.test(integerPart) && /^0*$/.test(fractionPart);
  const sign = value < 0 && !isZero ? MINUS_SIGN : '';
  const body = fractionDigits > 0 ? integerText + DECIMAL_SEPARATOR + fractionPart : integerText;
  return sign + toArabicDigits(body);
}

/** A whole-number percentage: `formatPercent(40)` is «٤٠٪». */
export function formatPercent(value: number, fractionDigits = 0): string {
  const text = formatNumber(value, { fractionDigits, grouping: false });
  return text === NO_VALUE ? text : text + PERCENT_SIGN;
}

const MONTHS = [
  'يناير',
  'فبراير',
  'مارس',
  'أبريل',
  'مايو',
  'يونيو',
  'يوليو',
  'أغسطس',
  'سبتمبر',
  'أكتوبر',
  'نوفمبر',
  'ديسمبر',
] as const;

/**
 * A calendar date in the device's time zone: «٥ ديسمبر ٢٠٢٦».
 * Returns an empty string when the value is not a date.
 */
export function formatDate(value: Date | string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return '';
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return toArabicDigits(`${date.getDate()} ${MONTHS[date.getMonth()]} ${date.getFullYear()}`);
}

/**
 * Rounds a non-negative number to `digits` decimals and returns plain ASCII
 * text such as "1234.50". Works on the shortest decimal text of the number
 * (what `String(n)` prints), so the result does not depend on how the engine
 * implements `toFixed`.
 */
function roundDecimal(value: number, digits: number): string {
  const plain = toPlainDecimal(value);
  const [integerPart, fractionPart = ''] = plain.split('.');
  if (fractionPart.length <= digits) {
    const padded = fractionPart.padEnd(digits, '0');
    return digits > 0 ? `${integerPart}.${padded}` : integerPart;
  }
  const kept = (integerPart + fractionPart.slice(0, digits)).split('').map(Number);
  const roundUp = Number(fractionPart[digits]) >= 5;
  if (roundUp) {
    let index = kept.length - 1;
    while (index >= 0) {
      if (kept[index] === 9) {
        kept[index] = 0;
        index -= 1;
      } else {
        kept[index] += 1;
        break;
      }
    }
    if (index < 0) kept.unshift(1);
  }
  const text = kept.join('');
  const split = text.length - digits;
  const whole = text.slice(0, split) || '0';
  return digits > 0 ? `${whole}.${text.slice(split)}` : whole;
}

/** `String(n)` without exponent notation, for a non-negative finite number. */
function toPlainDecimal(value: number): string {
  const text = String(value);
  const match = /^(\d+)(?:\.(\d+))?e([+-]\d+)$/.exec(text);
  if (!match) return text;
  const digits = match[1] + (match[2] ?? '');
  const pointAt = match[1].length + Number(match[3]);
  if (pointAt <= 0) return `0.${'0'.repeat(-pointAt)}${digits}`;
  if (pointAt >= digits.length) return digits + '0'.repeat(pointAt - digits.length);
  return `${digits.slice(0, pointAt)}.${digits.slice(pointAt)}`;
}

function groupThousands(integerPart: string): string {
  let out = '';
  for (let index = 0; index < integerPart.length; index += 1) {
    const remaining = integerPart.length - index;
    if (index > 0 && remaining % 3 === 0) out += THOUSANDS_SEPARATOR;
    out += integerPart[index];
  }
  return out;
}

import { describe, expect, it } from 'vitest'
import { formatBytes, formatChf, formatChfAmount, formatKwh, formatNumber, formatPercent, formatPercentFigure } from '../src/lib/numbers'

describe('formatNumber', () => {
  it('formats without thousands grouping', () => {
    expect(formatNumber(1234.5)).toBe('1234.5')
    expect(formatNumber(1000000)).toBe('1000000')
  })

  it('rounds large decimal strings without first reducing them to floating point', () => {
    expect(formatNumber('987654321012345678901.2345', { maxDecimals: 1 })).toBe('987654321012345678901.2')
  })

  it('rounds to maxDecimals', () => {
    expect(formatNumber(1.23456, { maxDecimals: 2 })).toBe('1.23')
    expect(formatNumber(1.235, { maxDecimals: 2 })).toBe('1.24')
  })

  it('pads to minDecimals', () => {
    expect(formatNumber(12.5, { maxDecimals: 2, minDecimals: 2 })).toBe('12.50')
  })

  it('clamps maximumFractionDigits so minDecimals alone never throws', () => {
    // minimumFractionDigits > maximumFractionDigits is a RangeError in
    // Intl.NumberFormat; the helper must keep the pair valid.
    expect(formatNumber(12.5, { minDecimals: 3 })).toBe('12.500')
    expect(formatNumber(12.5, { minDecimals: 3, maxDecimals: 1 })).toBe('12.500')
  })
})

describe('formatBytes', () => {
  it('keeps an empty file distinct from a missing or invalid size', () => {
    expect(formatBytes(0)).toBe('0 B')
    expect(formatBytes(null)).toBe('—')
    expect(formatBytes(-1)).toBe('—')
    expect(formatBytes(Infinity)).toBe('—')
  })

  it('scales the unit', () => {
    expect(formatBytes(512)).toBe('512 B')
    expect(formatBytes(2048)).toBe('2.0 KiB')
    expect(formatBytes(10 * 1024 * 1024)).toBe('10.0 MiB')
  })
})

describe('formatKwh', () => {
  it('caps at one decimal by default', () => {
    expect(formatKwh(1234.56)).toBe('1234.6')
    expect(formatKwh(0.25)).toBe('0.3')
  })

  it('honours an explicit maxDecimals', () => {
    expect(formatKwh(2.345, { maxDecimals: 2 })).toBe('2.35')
  })

  it('keeps zero and negative readings and omits the unit for missing values', () => {
    expect(formatKwh(0, { withUnit: true })).toBe('0 kWh')
    expect(formatKwh('0.0000')).toBe('0')
    expect(formatKwh('  ')).toBe('—')
    expect(formatKwh(-1.25, { maxDecimals: 2 })).toBe('-1.25')
    expect(formatKwh(undefined, { withUnit: true })).toBe('—')
    expect(formatKwh(NaN)).toBe('—')
    expect(formatKwh(Infinity)).toBe('—')
    expect(formatKwh(-Infinity)).toBe('—')
  })
})

describe('formatChf', () => {
  it('formats with two decimals', () => {
    expect(formatChf(1234.5)).toBe('CHF 1234.50')
  })

  it('uses the typographic minus sign for negative amounts', () => {
    expect(formatChf(-12.5)).toBe('CHF \u221212.50')
  })

  it('clamps values that round to zero to CHF 0.00, never a signed zero', () => {
    expect(formatChf(0)).toBe('CHF 0.00')
    expect(formatChf(-0.004)).toBe('CHF 0.00')
    expect(formatChf(0.0049)).toBe('CHF 0.00')
  })

  it('rounds at the 0.005 boundary', () => {
    expect(formatChf(0.005)).toBe('CHF 0.01')
    expect(formatChf(-0.005)).toBe('CHF \u22120.01')
  })

  it.each([
    null, undefined, '', '  \t', NaN, Infinity, -Infinity, 'NaN', 'Infinity', '1e999',
    '0x10', '1.2.3', '12 CHF', 'CHF 0.00', '—',
  ])('shows only an em dash for an unavailable amount (%# · %s)', value => {
    expect(formatChf(value)).toBe('—')
    expect(formatChfAmount(value)).toBe('—')
    expect(formatChf(value, { minDecimals: 3 })).toBe('—')
  })

  it('accepts decimal strings and keeps real zeros distinct from missing amounts', () => {
    expect(formatChf(' 0 ')).toBe('CHF 0.00')
    expect(formatChf('-0.00')).toBe('CHF 0.00')
    expect(formatChfAmount(0)).toBe('0.00')
    expect(formatChfAmount('0.00')).toBe('0.00')
    expect(formatChfAmount('  -12.5 ')).toBe('−12.50')
    expect(formatChf('12.5')).toBe('CHF 12.50')
    expect(formatChfAmount('1.25e2')).toBe('125.00')
  })

  it('formats ordinary amounts consistently regardless of input type', () => {
    expect(formatChf('-0.000')).toBe('CHF 0.00')
    expect(formatChf('0.295')).toBe(formatChf(0.295))
  })
})

describe('formatChfAmount', () => {
  it.each([[0, '1'], [1, '1.2']])('honors a maximum of %i decimals without a minimum', (maxDecimals, expected) => {
    expect(formatChfAmount(1.23456, { maxDecimals })).toBe(expected)
  })

  it('keeps the precision of a tariff rate and omits the currency', () => {
    const ratePrecision = { minDecimals: 3, maxDecimals: 5 }
    expect(formatChfAmount(0.28, ratePrecision)).toBe('0.280')
    expect(formatChfAmount('0', ratePrecision)).toBe('0.000')
    expect(formatChf('0.08450', ratePrecision)).toBe('CHF 0.0845')
    expect(formatChf(-0.00455, ratePrecision)).toBe('CHF −0.00455')
    expect(formatChfAmount(-0.000001, ratePrecision)).toBe('0.000')
  })
})

describe('formatPercent', () => {
  it('preserves source precision and never appends a percent sign to a missing figure', () => {
    expect(formatPercent('8.10')).toBe('8.10\u00a0%')
    expect(formatPercent('0.00')).toBe('0.00\u00a0%')
    expect(formatPercent(8.1, { minDecimals: 2 })).toBe('8.10\u00a0%')
    expect(formatPercent('99.5', { maxDecimals: 0 })).toBe('100\u00a0%')
    expect(formatPercent('.5')).toBe('0.5\u00a0%')
    expect(formatPercent('0x10')).toBe('—')
    expect(formatPercent('  ')).toBe('—')
    expect(formatPercent(null)).toBe('—')
    expect(formatPercent('')).toBe('—')
    expect(formatPercentFigure(NaN)).toBe('—')
  })

  it('renders a percentage with up to one decimal by default', () => {
    expect(formatPercent(45.25)).toBe('45.3\u00a0%')
    expect(formatPercent(100)).toBe('100\u00a0%')
  })

  it('honours an explicit maxDecimals', () => {
    expect(formatPercent(12.345, { maxDecimals: 0 })).toBe('12\u00a0%')
  })

  it('handles zero, negative, and non-finite values', () => {
    expect(formatPercent(0)).toBe('0\u00a0%')
    expect(formatPercent(-12.34)).toBe('-12.3\u00a0%')
    expect(formatPercent(NaN)).toBe('—')
    expect(formatPercent(Infinity)).toBe('—')
  })
})

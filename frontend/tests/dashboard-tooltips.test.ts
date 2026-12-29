import { describe, expect, it } from 'vitest'
import { formatEnergyMixTooltip } from '../src/lib/dashboardTooltips'

describe('formatEnergyMixTooltip', () => {
  it('distinguishes missing points from zero without changing the series name', () => {
    expect(formatEnergyMixTooltip(null, 'Share', true)).toEqual(['—', 'Share'])
    expect(formatEnergyMixTooltip(0, 'Share', true)).toEqual(['0\u00a0%', 'Share'])
    expect(formatEnergyMixTooltip(undefined, 'PV 50%', false)).toEqual(['—', 'PV 50%'])
  })

  it('formats the share as percent and keeps the translated series name', () => {
    expect(formatEnergyMixTooltip(45.25, 'Eigenverbrauch %', true)).toEqual(['45.3\u00a0%', 'Eigenverbrauch %'])
    expect(formatEnergyMixTooltip('33.33333', 'Share', true)).toEqual(['33.3\u00a0%', 'Share'])
  })

  it('formats kWh series and keeps the passed series name', () => {
    expect(formatEnergyMixTooltip(1234.56, 'Exportiert', false)).toEqual(['1234.56 kWh', 'Exportiert'])
  })

  it('formats small kWh buckets with two decimals', () => {
    expect(formatEnergyMixTooltip(0.25, 'From grid', false)).toEqual(['0.25 kWh', 'From grid'])
  })
})

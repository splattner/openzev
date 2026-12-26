import { describe, expect, it } from 'vitest'
import { changedZevFields, dirtyZevTabs, getDefaultZevForm, mapZevToForm } from '../src/lib/zevForm'
import type { Zev } from '../src/types/api'

function zev(overrides: Partial<Zev> = {}): Zev {
  return {
    id: 'z-1',
    name: 'Demo',
    start_date: '2026-01-01',
    zev_type: 'vzev',
    billing_interval: 'monthly',
    invoice_prefix: 'INV',
    invoice_language: 'de',
    payment_term_days: 30,
    ...overrides,
  } as Zev
}

describe('zev form mapping', () => {
  // The settings page rebuilds its form from whatever the list endpoint
  // returns. A field the mapper forgets is not a visibly missing input — it
  // silently falls back to its default, so a saved value looks like it
  // reverted. Keeping the two shapes in step is what stops that.
  it('produces every field the default form declares', () => {
    expect(Object.keys(mapZevToForm(zev())).sort()).toEqual(
      expect.arrayContaining(Object.keys(getDefaultZevForm()).sort()),
    )
  })

  it('carries the band-itemisation setting through', () => {
    expect(mapZevToForm(zev({ itemize_tariff_bands: true })).itemize_tariff_bands).toBe(true)
    expect(mapZevToForm(zev({ itemize_tariff_bands: false })).itemize_tariff_bands).toBe(false)
  })

  it('defaults band itemisation to off when the api omits it', () => {
    expect(mapZevToForm(zev()).itemize_tariff_bands).toBe(false)
    expect(getDefaultZevForm().itemize_tariff_bands).toBe(false)
  })

  it('carries the grid connection postal code through, defaulting to blank', () => {
    expect(mapZevToForm(zev({ postal_code: '3110' })).postal_code).toBe('3110')
    expect(mapZevToForm(zev()).postal_code).toBe('')
    expect(getDefaultZevForm().postal_code).toBe('')
  })

  it('carries the 5-Rappen rounding through, defaulting to none', () => {
    expect(mapZevToForm(zev({ invoice_rounding: 'five_rappen' })).invoice_rounding).toBe('five_rappen')
    expect(mapZevToForm(zev()).invoice_rounding).toBe('none')
    expect(getDefaultZevForm().invoice_rounding).toBe('none')
  })

  it('sends both parts of the operator selection, including a null id for free text', () => {
    const saved = mapZevToForm(zev({ grid_operator: 'Utility', grid_operator_elcom_id: null }))
    expect(changedZevFields({ ...saved, grid_operator: 'Local' }, saved))
      .toEqual({ grid_operator: 'Local', grid_operator_elcom_id: null })
    expect(changedZevFields({ ...saved, grid_operator_elcom_id: 42 }, saved))
      .toEqual({ grid_operator: 'Utility', grid_operator_elcom_id: 42 })
    expect(changedZevFields({ ...saved, name: 'Renamed' }, saved)).toEqual({ name: 'Renamed' })
  })

  it('names the tabs that hold unsaved edits, in tab order', () => {
    const saved = mapZevToForm(zev())
    expect(dirtyZevTabs(saved, saved)).toEqual([])
    expect(dirtyZevTabs({ ...saved, email_subject_template: 'x', name: 'New name' }, saved)).toEqual(['general', 'documents'])
    expect(dirtyZevTabs({ ...saved, bank_iban: 'CH93', notes: 'n' }, saved)).toEqual(['billing', 'documents'])
  })
})

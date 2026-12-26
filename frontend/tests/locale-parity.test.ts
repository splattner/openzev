import i18next from 'i18next'
import { describe, expect, it } from 'vitest'
import { formatPaybackYears } from '../src/features/feasibility/formatPaybackYears'
import { de } from '../src/i18n/locales/de'
import { en } from '../src/i18n/locales/en'
import { fr } from '../src/i18n/locales/fr'
import { it as itLocale } from '../src/i18n/locales/it'

function getLeafPaths(
  obj: Record<string, unknown>,
  prefix = '',
): { path: string; value: unknown }[] {
  return Object.entries(obj).flatMap(([key, val]) => {
    const fullPath = prefix ? `${prefix}.${key}` : key
    if (val !== null && typeof val === 'object' && !Array.isArray(val)) {
      return getLeafPaths(val as Record<string, unknown>, fullPath)
    }
    return [{ path: fullPath, value: val }]
  })
}

// Extract {{placeholder}} names from a string value.
// Matches bare {{name}}, space-padded {{ name }}, and formatted {{name, number}} / {{val, datetime}}.
function placeholders(val: string): string[] {
  const matches = val.matchAll(/\{\{\s*(\w+)[^}]*\}\}/g)
  return [...matches].map((m) => m[1]).sort()
}

describe('locale parity and integrity', () => {
  const enLeaves = getLeafPaths(en)
  const enMap = new Map(enLeaves.map((l) => [l.path, l.value]))

  it.each([
    ['de', de],
    ['fr', fr],
    ['it', itLocale],
  ])('%s matches en key structure exactly', (_name, locale) => {
    const localeKeys = getLeafPaths(locale)
      .map((l) => l.path)
      .sort()
    expect(localeKeys).toEqual([...enMap.keys()].sort())
  })

  it('every leaf is a non-empty string', () => {
    const allLocales = { en, de, fr, it: itLocale }
    for (const [name, dict] of Object.entries(allLocales)) {
      const bad = getLeafPaths(dict)
        .filter(
          (entry) =>
            typeof entry.value !== 'string' ||
            (entry.value as string).trim() === '',
        )
        .map((entry) => entry.path)
      expect(bad, `${name} has non-string or empty leaf values`).toEqual([])
    }
  })

  it('interpolation placeholders match across all locales', () => {
    const otherLocales = { de, fr, it: itLocale }
    for (const [name, dict] of Object.entries(otherLocales)) {
      const leaves = getLeafPaths(dict)
        .filter((e) => typeof e.value === 'string')
      for (const { path, value } of leaves) {
        const enValue = enMap.get(path)
        if (typeof enValue !== 'string') continue
        const enPh = placeholders(enValue)
        const otherPh = placeholders(value as string)
        expect(
          otherPh,
          `${name}.${path}: placeholder mismatch (en has ${enPh.join(',')}, got ${otherPh.join(',')})`,
        ).toEqual(enPh)
      }
    }
  })

  it.each([en, de, fr, itLocale])('keeps participant and metering point titles consistent with navigation (%#)', locale => {
    expect(locale.pages.participants.title).toBe(locale.nav.participants)
    expect(locale.pages.meteringPoints.title).toBe(locale.nav.meteringPoints)
  })

  it('uses the Swiss VAT abbreviation throughout German copy', () => {
    const inconsistent = getLeafPaths(de)
      .filter(({ value }) => typeof value === 'string' && /MwSt|MWST\./.test(value))
      .map(({ path }) => path)
    expect(inconsistent).toEqual([])
  })

  it('keeps displayed percentages attached with a nonbreaking space in every translation', () => {
    for (const [name, locale] of Object.entries({ en, de, fr, it: itLocale })) {
      const missingSpace = getLeafPaths(locale)
        .filter(({ path, value }) => !path.endsWith('Placeholder') && typeof value === 'string'
          && /(?:\d|\}\})[^\S\u00a0]*%/u.test(value))
        .map(({ path }) => path)
      expect(missingSpace, name).toEqual([])
    }
  })

  it('uses Swiss Italian community and metering terms consistently', () => {
    expect(itLocale.pages.backups.restore.sections.import_logs).toBe(itLocale.nav.meteringImportsTab)
    expect(itLocale.pages.feasibility.title).toContain('RCPv')
    expect(itLocale.pages.dashboard.cockpit.firstRunTitle).toContain('RCP')
    const { gross } = itLocale.supplementary
    expect(gross.selfSufficiency).toBe(itLocale.pages.feasibility.results.autarky)
    expect(gross.selfConsumptionRate).toBe(itLocale.pages.feasibility.chart.selfConsumptionAxis)
    const { periodTypes, priceHistory } = itLocale.pages.tariffs
    for (const band of ['flat', 'high', 'low'] as const) {
      expect(periodTypes[band]).toBe(priceHistory.bands[band])
    }
    expect(periodTypes.high).toBe('Tariffa alta (HT)')
    expect(periodTypes.low).toBe('Tariffa bassa (NT)')
  })

  it('uses Accounts (not Accounts & Participants) for the admin users page', () => {
    expect(en.nav.adminAccounts).toBe('Accounts')
    expect(de.nav.adminAccounts).toBe('Konten')
    expect(fr.nav.adminAccounts).toBe('Comptes')
    expect(itLocale.nav.adminAccounts).toBe('Account')
  })

  it.each([en, de, fr, itLocale])('uses consistent annual statement terms in navigation, the inbox and templates (%#)', locale => {
    expect(locale.pages.reports.annualStatement.title.toLowerCase()).toBe(locale.nav.annualStatement.toLowerCase())
    expect(locale.inbox.kind.annual_statement).toBe(locale.nav.annualStatement)
    expect(locale.admin.fields.annualStatementData).toBe(locale.pages.reports.annualStatement.title)
    expect(locale.admin.fields.annualFromZev).toContain(locale.admin.fields.zev)
    expect(locale.admin.fields.annualMonthFromZev).toContain(locale.admin.fields.zev)
  })

  it('names the manager performance page Energy balance in every locale', () => {
    expect(en.nav.energyBalance).toBe('Energy balance')
    expect(de.nav.energyBalance).toBe('Energiebilanz')
    expect(fr.nav.energyBalance).toBe('Bilan énergétique')
    expect(itLocale.nav.energyBalance).toBe('Bilancio energetico')
  })

  it('keeps the visible refund label in the accessible name before the credit number', () => {
    for (const locale of [en, de, fr, itLocale]) {
      const { refund, refundTitle } = locale.pages.invoiceDetail.credits
      expect(refund.startsWith(refundTitle)).toBe(true)
      expect(refund).toContain('{{number}}')
    }
  })

  it('distinguishes a French RCP from unsupported local electricity communities', () => {
    expect(fr.pages.dashboard.cockpit.firstRunTitle).toContain('RCP')
    expect(fr.pages.dashboard.hourlyProfile.description).toContain('RCP')
    expect(fr.live.localShareHint).toContain('RCP')
    expect(fr.pages.imports.issues.leg_excluded).toContain('communauté électrique locale (CEL')
    expect(fr.pages.imports.issues.leg_excluded).not.toContain('RCP')
  })

  it('explains the write access of a French API key when read-only is unchecked', () => {
    expect(fr.account.apiKeys.readOnlyHint).toMatch(/décochée.*modifications/)
  })

  it('uses the French plural form for the displayed payback period', async () => {
    const i18n = i18next.createInstance()
    await i18n.init({ lng: 'fr-CH', resources: { fr: { translation: fr } } })
    const t = i18n.getFixedT('fr-CH')
    expect(formatPaybackYears(t, 1)).toBe('1.0 an')
    expect(formatPaybackYears(t, 1.5)).toBe('1.5 an')
    expect(formatPaybackYears(t, 1.99)).toBe('2.0 ans')
    expect(t('pages.feasibility.chart.paybackLabel', { years: formatPaybackYears(t, 3) }))
      .toContain('3.0 ans')
  })

  it('uses the same French tariff band labels in tariff forms and price history', () => {
    const { periodTypes, priceHistory } = fr.pages.tariffs
    expect(periodTypes.flat).toBe('Tarif unique')
    expect(priceHistory.bands.flat).toBe(periodTypes.flat)
    expect(periodTypes.high).toBe('Heures pleines (HP)')
    expect(periodTypes.low).toBe('Heures creuses (HC)')
    expect(priceHistory.bands.high).toBe(periodTypes.high)
    expect(priceHistory.bands.low).toBe(periodTypes.low)
  })
})

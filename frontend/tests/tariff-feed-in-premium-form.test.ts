import { act, createElement, type ReactElement } from 'react'
import { de } from '../src/i18n/locales/de'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { TariffForm } from '../src/features/tariffs/TariffForm'
import { TariffVersionForm } from '../src/features/tariffs/TariffVersionForm'
import { createDynamicTariffSource, fetchDynamicTariffSources } from '../src/lib/api/tariffs'
import { queryKeys } from '../src/lib/api/queryKeys'
import { waitForCondition } from './helpers/waitForCondition'
import { renderWithProviders, setInputValue } from './helpers/render'
import type { DynamicTariffSource, TariffSeries, TariffVersion } from '../src/types/api'

const { settings } = vi.hoisted(() => ({
    settings: { date_format_short: 'dd.MM.yyyy', date_format_long: 'd MMMM yyyy', date_time_format: 'dd.MM.yyyy HH:mm', updated_at: '' } as const,
}))
vi.mock('react-i18next', () => ({ useTranslation: () => ({
    t: (key: string) => key.startsWith('pages.tariffs.apiErrors.')
        ? de.pages.tariffs.apiErrors[key.split('.').at(-1) as keyof typeof de.pages.tariffs.apiErrors]
        : key,
}) }))
vi.mock('../src/lib/api/tariffs', async (importOriginal) => ({
    ...await importOriginal<typeof import('../src/lib/api/tariffs')>(),
    fetchDynamicTariffSources: vi.fn(),
    createDynamicTariffSource: vi.fn(),
}))
vi.mock('../src/lib/appSettings', async (importOriginal) => ({
    ...await importOriginal<typeof import('../src/lib/appSettings')>(),
    useAppSettings: () => ({ settings }),
}))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))

const QUARTERLY = 'https://www.bfe-ogd.ch/ogd60_rmp_quartalspreise.csv'
const source = (id: string, overrides: Partial<DynamicTariffSource> = {}): DynamicTariffSource => ({
    id, label: id, url: 'https://prices.example.test/feed-in', api_version: 'v2_0_0', tariff_type: 'feed_in', tariff_name: 'solar',
    enabled: true, last_fetch_status: 'ok', last_fetch_at: null, last_success_at: null, last_fetch_error: '',
    covers_from: null, covers_to: null, point_count: 0, linked_tariff_count: 0, linked_zev_count: 0,
    supports_backfill: false, empty_on_not_found: false, aggregated_tariff_types: [], created_at: '', updated_at: '',
    ...overrides,
})
const operator = source('operator')
const market = source('market', { api_version: 'bfe_market_price', url: 'https://example.invalid/market', tariff_name: '' })
const disabledMarket = { ...market, enabled: false }
const pv = source('rmp-pv', { api_version: 'bfe_rmp', url: QUARTERLY, tariff_name: 'pv' })
const hydro = source('rmp-hydro', { api_version: 'bfe_rmp', url: QUARTERLY, tariff_name: 'wasserkraft' })
const wind = source('rmp-wind', { api_version: 'bfe_rmp', url: QUARTERLY, tariff_name: 'windenergie' })
const monthlyPv = source('rmp-pv-monthly', { api_version: 'bfe_rmp', url: 'https://www.bfe-ogd.ch/ogd60_rmp_monatspreise.csv', tariff_name: 'pv' })
const allSources = [operator, market, pv, hydro, wind, monthlyPv]

const version = (overrides: Partial<TariffVersion> = {}): TariffVersion => ({
    id: 'feed-in', zev: 'z', name: 'Feed-in', category: 'energy', billing_mode: 'energy', energy_type: 'feed_in',
    fixed_price_chf: null, split_key: 'equal', valid_from: '2027-01-01', valid_to: null, notes: '', periods: [],
    dynamic_source: 'operator', minimum_price_chf_per_kwh: null,
    feed_in_pricing_mode: 'floor', rmp_source: null, feed_in_role: 'base',
    ...overrides,
})

const premium = version({
    dynamic_source: market.id, feed_in_pricing_mode: 'statutory_premium', rmp_source: pv.id, minimum_price_chf_per_kwh: '0.06000',
})

const cleanups: (() => void)[] = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

function render(element: ReactElement, sources: DynamicTariffSource[] | undefined) {
    if (sources) vi.mocked(fetchDynamicTariffSources).mockResolvedValue(sources)
    return renderWithProviders(element, cleanups, client => {
        if (sources) client.setQueryData(queryKeys.tariffs.dynamicSources(), sources)
    })
}

/** The field whose label reads `key`, the translation key under the identity `t`. */
function field(container: HTMLElement, key: string) {
    return [...container.querySelectorAll('label')].find((label) =>
        [...label.querySelectorAll('span')].some((span) => span.textContent === key))
}
function control<T extends Element>(container: HTMLElement, key: string, selector: string): T {
    const element = field(container, key)?.querySelector<T>(selector)
    if (!element) throw new Error(`No ${selector} labelled ${key}`)
    return element
}
const options = (select: HTMLSelectElement) => [...select.options].map((option) => [option.value, option.textContent])

async function choose(select: HTMLSelectElement, value: string) {
    await act(async () => {
        select.value = value
        select.dispatchEvent(new Event('change', { bubbles: true }))
    })
}

async function selectPremiumSources(container: HTMLElement, reference: DynamicTariffSource) {
    await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'statutory_premium')
    await choose(control(container, 'pages.tariffs.form.marketPriceSource', 'select'), market.id)
    await choose(control(container, 'pages.tariffs.form.rmpSource', 'select'), reference.id)
}

async function confirmSettlement(container: HTMLElement) {
    const checkbox = control<HTMLInputElement>(container, 'pages.tariffs.form.settlementConfirmation', 'input')
    expect(checkbox.required).toBe(true)
    expect(checkbox.checked).toBe(false)
    await act(async () => { checkbox.click() })
}

async function submit(container: HTMLElement) {
    await act(async () => { container.querySelector('form')!.requestSubmit() })
}

function button(container: HTMLElement, text: string) {
    const found = [...container.querySelectorAll('button')].find((candidate) => candidate.textContent === text)
    if (!found) throw new Error(`No button ${text}`)
    return found
}

/** Creates `created` from the form, then lets the refreshed list render. */
async function createSource(container: HTMLElement, created: DynamicTariffSource, offline = false) {
    await act(async () => { button(container, 'pages.tariffs.form.addReference').click() })
    const section = container.querySelector<HTMLElement>('.tariff-pane-section')!
    expect(field(section, 'pages.dynamicSources.form.kind')).toBeUndefined()
    expect(field(section, 'pages.dynamicSources.form.bfeSeries')).toBeUndefined()
    const technology = control<HTMLSelectElement>(section, 'pages.dynamicSources.form.bfeTechnology', 'select')
    expect([...technology.options].map(option => option.value)).toEqual(['pv', 'wasserkraft'])
    await choose(technology, created.tariff_name)
    await act(async () => setInputValue(control(section, 'pages.dynamicSources.form.label', 'input'), created.label))

    vi.mocked(createDynamicTariffSource).mockResolvedValueOnce({ ...created, warnings: [] })
    let finish!: () => void
    vi.mocked(fetchDynamicTariffSources).mockImplementationOnce(() => new Promise((resolve, reject) => {
        finish = () => offline ? reject(new Error('offline')) : resolve([operator, market, created])
    }))
    await submit(section)
    await vi.waitFor(() => expect(finish).toBeDefined())
    expect(container.querySelector<HTMLButtonElement>('button[form][type="submit"]')!.disabled).toBe(true)
    await act(async () => finish())
    expect(createDynamicTariffSource).toHaveBeenLastCalledWith({
        label: created.label, api_version: 'bfe_rmp', url: QUARTERLY, tariff_type: 'feed_in', tariff_name: created.tariff_name,
    })
    await vi.waitFor(() => expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.rmpSource', 'select').value).toBe(created.id))
}

async function tariffForm(sources: DynamicTariffSource[] | undefined, tariff: TariffVersion | null = version()) {
    const onSubmit = vi.fn()
    const { container } = await render(createElement(TariffForm, {
        initialTariff: tariff ?? undefined, selectedZevId: 'z', onSubmit, onCancel: vi.fn(), onDirtyChange: vi.fn(),
    }), sources)
    return { container, onSubmit }
}

describe('TariffForm: unfinished price bands', () => {
    it.each([
        ['billingMode', 'monthly_fee', 'energy'],
        ['billingMode', 'percentage_of_energy', 'energy'],
        ['dynamicSource', operator.id, ''],
        ['feedInPricingMode', 'statutory_premium', 'floor'],
    ])('restores the open editor after switching %s to %s and back', async (key, away, back) => {
        const { container, onSubmit } = await tariffForm(allSources, null)
        await choose(control(container, 'pages.tariffs.form.energyType', 'select'), 'feed_in')
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.name', 'input'), 'Solar'))
        await act(async () => button(container, 'pages.tariffs.form.addBand').click())
        const price = () => container.querySelector<HTMLInputElement>('.tariff-draft-band-editor input[type="number"]')!
        await act(async () => setInputValue(price(), '0.25'))
        await submit(container)
        expect(container.textContent).toContain('pages.tariffs.form.finishBandFirst')
        await choose(control(container, `pages.tariffs.form.${key}`, 'select'), away)
        expect(price().closest('[hidden]')).not.toBeNull()
        expect(container.textContent).not.toContain('pages.tariffs.form.finishBandFirst')
        expect(container.textContent).toContain('pages.tariffs.form.excludedBands')
        await choose(control(container, `pages.tariffs.form.${key}`, 'select'), back)
        expect(price().closest('[hidden]')).toBeNull()
        expect(price().value).toBe('0.25')
        expect(container.textContent).not.toContain('pages.tariffs.form.finishBandFirst')
        await submit(container)
        expect(container.textContent).toContain('pages.tariffs.form.finishBandFirst')
        expect(onSubmit).not.toHaveBeenCalled()
        await act(async () => button(container, 'pages.tariffs.form.keepBand').click())
        await submit(container)
        expect(onSubmit).toHaveBeenCalledOnce()
        expect(onSubmit.mock.calls[0][0].initial_periods).toMatchObject([{ price_chf_per_kwh: '0.25' }])
    })

    it('guards a band-only change and submits a different pricing mode without hidden bands', async () => {
        const onDirtyChange = vi.fn()
        const onSubmit = vi.fn()
        const { container } = await render(createElement(TariffForm, {
            selectedZevId: 'z', onSubmit, onCancel: vi.fn(), onDirtyChange,
        }), allSources)
        await act(async () => button(container, 'pages.tariffs.form.addBand').click())
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.pricePerKwh', 'input'), '0.25'))
        expect(onDirtyChange).toHaveBeenLastCalledWith(true)
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.name', 'input'), 'Monthly'))
        await choose(control(container, 'pages.tariffs.form.billingMode', 'select'), 'monthly_fee')
        await act(async () => setInputValue(container.querySelector<HTMLInputElement>('input[name="fixed_price_chf"]')!, '4'))
        await submit(container)
        expect(onSubmit).toHaveBeenCalledOnce()
        expect(onSubmit.mock.calls[0][0]).not.toHaveProperty('initial_periods')
    })
})

describe('TariffForm: statutory premium', () => {
    it('allows add-ons independently of the premium release gate', async () => {
        const { container } = await tariffForm([operator, disabledMarket, pv, hydro])
        expect(options(control(container, 'pages.tariffs.form.dynamicSource', 'select')).map(([id]) => id)).not.toContain(market.id)
        expect(field(container, 'pages.tariffs.form.feedInPricingMode')).toBeUndefined()
        expect(field(container, 'pages.tariffs.form.feedInRole')).toBeDefined()
        expect(field(container, 'pages.tariffs.form.minimumPrice')).toBeDefined()
    })

    it('keeps the linked market and reference for a correction and warns about disabled refresh', async () => {
        const { container, onSubmit } = await tariffForm([disabledMarket, { ...pv, enabled: false }], premium)
        for (const key of ['marketPriceSource', 'rmpSource']) {
            expect(field(container, `pages.tariffs.form.${key}`)?.textContent).toContain('importDiagnostics.source_disabled')
        }
        await confirmSettlement(container)
        await submit(container)
        await vi.waitFor(() => expect(onSubmit).toHaveBeenCalledOnce())
        expect(onSubmit.mock.calls[0][0]).toMatchObject({ dynamic_source: market.id, rmp_source: pv.id })
    })

    it('clears incompatible pricing when a draft leaves feed-in', async () => {
        const { container } = await tariffForm(allSources, null)
        const energyType = control<HTMLSelectElement>(container, 'pages.tariffs.form.energyType', 'select')
        await choose(energyType, 'feed_in')
        await choose(control(container, 'pages.tariffs.form.feedInRole', 'select'), 'add_on')
        await selectPremiumSources(container, pv)
        await choose(energyType, 'grid')
        expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.dynamicSource', 'select').value).toBe('')
        await choose(energyType, 'feed_in')
        expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.feedInPricingMode', 'select').value).toBe('floor')
        expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.feedInRole', 'select').value).toBe('base')
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'statutory_premium')
        expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.rmpSource', 'select').value).toBe('')
    })

    it('puts the pricing model before the source picker and offers only BFE sources for the premium', async () => {
        const { container } = await tariffForm(allSources)
        const labels = [...container.querySelectorAll('label > span')].map((span) => span.textContent)
        expect(labels.indexOf('pages.tariffs.form.feedInPricingMode')).toBeLessThan(labels.indexOf('pages.tariffs.form.dynamicSource'))
        expect(field(container, 'pages.tariffs.form.feedInRole')).toBeDefined()

        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'statutory_premium')

        expect(field(container, 'pages.tariffs.form.feedInPricingMode')?.textContent).toContain('pages.tariffs.form.feedInAddOnHint')
        const marketPicker = control<HTMLSelectElement>(container, 'pages.tariffs.form.marketPriceSource', 'select')
        expect(options(marketPicker)).toEqual([['', 'pages.tariffs.form.sourcePlaceholder'], ['market', 'market']])
        // The operator series it was priced from cannot carry a premium.
        expect(marketPicker.value).toBe('')
        expect(options(control(container, 'pages.tariffs.form.rmpSource', 'select'))).toEqual([
            ['', 'pages.tariffs.form.sourcePlaceholder'],
            ['rmp-pv', 'pages.dynamicSources.bfeTechnologies.pv'],
            ['rmp-hydro', 'pages.dynamicSources.bfeTechnologies.wasserkraft'],
        ])
        expect(field(container, 'pages.tariffs.form.statutoryMinimum')).toBeDefined()
        expect(field(container, 'pages.tariffs.form.minimumPrice')).toBeUndefined()
        expect(field(container, 'pages.tariffs.form.feedInRole')).toBeUndefined()
    })

    it('sends the premium with both BFE sources and the statutory minimum', async () => {
        const { container, onSubmit } = await tariffForm(allSources)
        await selectPremiumSources(container, hydro)
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.hydroCapacity', 'input'), '12'))
        expect(control<HTMLInputElement>(container, 'pages.tariffs.form.statutoryMinimum', 'input').value).toBe('0.12000')
        await confirmSettlement(container)
        await submit(container)

        await vi.waitFor(() => expect(onSubmit).toHaveBeenCalledOnce())
        expect(onSubmit.mock.calls[0][0]).toMatchObject({
            dynamic_source: 'market', feed_in_pricing_mode: 'statutory_premium', rmp_source: 'rmp-hydro',
            minimum_price_chf_per_kwh: '0.12000', feed_in_role: 'base', feed_in_settlement_confirmed: true,
        })
    })

    it('does not save a premium without its reference price', async () => {
        const { container, onSubmit } = await tariffForm(allSources, { ...premium, rmp_source: null })
        expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.rmpSource', 'select').required).toBe(true)
        await confirmSettlement(container)
        await submit(container)
        expect(container.querySelector('[role="alert"]')?.textContent).toBe(de.pages.tariffs.apiErrors.premiumQuarterlySource)
        expect(onSubmit).not.toHaveBeenCalled()
    })

    it('fills the reference price with a quarterly source created from the form', async () => {
        const { container, onSubmit } = await tariffForm([operator, market], { ...premium, rmp_source: null })
        expect(field(container, 'pages.tariffs.form.rmpSource')?.textContent).toContain('pages.tariffs.form.rmpSourceMissing')
        await createSource(container, pv)
        await confirmSettlement(container)
        // The market price it is priced from stays.
        expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.marketPriceSource', 'select').value).toBe('market')
        await submit(container)

        await vi.waitFor(() => expect(onSubmit).toHaveBeenCalledOnce())
        expect(onSubmit.mock.calls[0][0]).toMatchObject({
            dynamic_source: 'market', feed_in_pricing_mode: 'statutory_premium', rmp_source: 'rmp-pv',
        })
    })

    it('clears the reference price when switching back to floor pricing', async () => {
        const { container, onSubmit } = await tariffForm(allSources, premium)
        expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.rmpSource', 'select').value).toBe('rmp-pv')
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'floor')
        expect(field(container, 'pages.tariffs.form.rmpSource')).toBeUndefined()
        expect(container.textContent).not.toContain('pages.tariffs.form.feedInAddOnHint')
        expect(field(container, 'pages.tariffs.form.settlementConfirmation')).toBeUndefined()
        expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.dynamicSource', 'select').value).toBe('market')
        await submit(container)

        await vi.waitFor(() => expect(onSubmit).toHaveBeenCalledOnce())
        expect(onSubmit.mock.calls[0][0]).toMatchObject({
            feed_in_settlement_confirmed: false, dynamic_source: 'market', feed_in_pricing_mode: 'floor', rmp_source: null, minimum_price_chf_per_kwh: '0.06000',
        })
    })

    it('marks a feed-in tariff as an add-on, such as HKN', async () => {
        const { container, onSubmit } = await tariffForm([operator, market])
        await choose(control(container, 'pages.tariffs.form.feedInRole', 'select'), 'add_on')
        await submit(container)

        await vi.waitFor(() => expect(onSubmit).toHaveBeenCalledOnce())
        expect(onSubmit.mock.calls[0][0]).toMatchObject({ feed_in_pricing_mode: 'floor', rmp_source: null, feed_in_role: 'add_on' })
    })

    it('keeps an add-on tariff’s role editable and offers no premium on a tariff with price bands', async () => {
        const banded = version({ dynamic_source: null, feed_in_role: 'add_on', periods: [{ id: 'p', tariff: 'feed-in', period_type: 'flat', price_chf_per_kwh: '0.06' }] })
        const { container } = await tariffForm([operator], banded)
        expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.feedInRole', 'select').value).toBe('add_on')
        expect(field(container, 'pages.tariffs.form.feedInPricingMode')).toBeUndefined()
    })
})

async function versionForm(sources: DynamicTariffSource[] | undefined, from: TariffVersion, kind: 'new-version' | 'duplicate' = 'new-version') {
    const onSubmitNewVersion = vi.fn()
    const onSubmitDuplicate = vi.fn()
    const series: TariffSeries = { zev: 'z', name: from.name, category: 'energy', billing_mode: from.billing_mode, energy_type: from.energy_type,
        version_count: 1, active_version_id: from.id, gaps: [], versions: [from] }
    const { container, client } = await render(createElement(TariffVersionForm, {
        dialog: { kind, series, source: from }, settings, isPending: false, onCancel: vi.fn(), onDirtyChange: vi.fn(),
        onSubmitNewVersion, onSubmitDuplicate, onSubmitRename: vi.fn(),
    }), sources)
    return { container, client, onSubmitNewVersion, onSubmitDuplicate }
}

describe('TariffVersionForm: statutory premium', () => {
    it('does not silently inherit a disabled market price on a new version', async () => {
        const { container, onSubmitNewVersion } = await versionForm([disabledMarket, pv], premium)
        expect(container.textContent).toContain('pages.tariffs.form.marketPriceUnavailable')
        expect(container.textContent).not.toContain('common.retry')
        const mode = control<HTMLSelectElement>(container, 'pages.tariffs.form.feedInPricingMode', 'select')
        expect(mode.matches(':disabled')).toBe(false)
        await confirmSettlement(container)
        await submit(container)
        expect(onSubmitNewVersion).not.toHaveBeenCalled()
        await choose(mode, 'floor')
        expect(container.textContent).toContain(de.pages.tariffs.apiErrors.marketSourceDisabled)
        await submit(container)
        expect(onSubmitNewVersion).not.toHaveBeenCalled()
    })

    it('requires an explicit active replacement when duplicating a disabled premium source', async () => {
        const replacement = { ...market, id: 'other', label: 'Other' }
        const { container, onSubmitDuplicate } = await versionForm([disabledMarket, replacement, pv], premium, 'duplicate')
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.name', 'input'), 'Copy'))
        const picker = control<HTMLSelectElement>(container, 'pages.tariffs.form.marketPriceSource', 'select')
        expect(options(picker).map(([id]) => id)).toEqual(['', replacement.id])
        expect(picker.value).toBe('')
        await confirmSettlement(container)
        await submit(container)
        expect(onSubmitDuplicate).not.toHaveBeenCalled()
        await choose(picker, replacement.id)
        await confirmSettlement(container)
        await submit(container)
        expect(onSubmitDuplicate.mock.calls[0][1]).toMatchObject({ dynamic_source: replacement.id, rmp_source: pv.id })
    })

    it('keeps a draft add-on visible after the last market source disappears', async () => {
        const { container, client, onSubmitNewVersion } = await versionForm(allSources, version())
        await choose(control(container, 'pages.tariffs.form.feedInRole', 'select'), 'add_on')
        await act(async () => { client.setQueryData(queryKeys.tariffs.dynamicSources(), [operator, pv]) })
        await waitForCondition(() => !field(container, 'pages.tariffs.form.feedInPricingMode'), 'source refresh')
        expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.feedInRole', 'select').value).toBe('add_on')
        await submit(container)
        expect(onSubmitNewVersion.mock.calls[0][1]).toMatchObject({ feed_in_role: 'add_on' })
    })

    it('schedules the premium on a tariff priced from BFE’s market price', async () => {
        const from = version({ id: 'spot', dynamic_source: 'market', minimum_price_chf_per_kwh: '0.06000' })
        const { container, onSubmitNewVersion } = await versionForm(allSources, from)
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'statutory_premium')
        expect(options(control(container, 'pages.tariffs.form.rmpSource', 'select')).map(([value]) => value)).toEqual(['', 'rmp-pv', 'rmp-hydro'])
        await choose(control(container, 'pages.tariffs.form.rmpSource', 'select'), 'rmp-pv')
        expect(control<HTMLInputElement>(container, 'pages.tariffs.form.statutoryMinimum', 'input').value).toBe('')
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.pvCapacity', 'input'), '24'))
        expect(field(container, 'pages.tariffs.form.feedInRole')).toBeUndefined()
        await confirmSettlement(container)
        await submit(container)

        expect(onSubmitNewVersion).toHaveBeenCalledOnce()
        expect(onSubmitNewVersion.mock.calls[0]).toEqual(['spot', expect.objectContaining({
            minimum_price_chf_per_kwh: '0.06000', feed_in_pricing_mode: 'statutory_premium', rmp_source: 'rmp-pv', feed_in_role: 'base',
        })])
    })

    it('creates the quarterly reference a premium needs when none exists yet', async () => {
        const from = version({ id: 'spot', dynamic_source: 'market', minimum_price_chf_per_kwh: '0.06000' })
        const { container, onSubmitNewVersion } = await versionForm([operator, market], from)
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'statutory_premium')
        expect(field(container, 'pages.tariffs.form.rmpSource')?.textContent).toContain('pages.tariffs.form.rmpSourceMissing')
        await createSource(container, hydro)
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.hydroCapacity', 'input'), '24'))
        await confirmSettlement(container)
        await submit(container)

        expect(onSubmitNewVersion).toHaveBeenCalledOnce()
        expect(onSubmitNewVersion.mock.calls[0]).toEqual(['spot', expect.objectContaining({
            dynamic_source: market.id, feed_in_pricing_mode: 'statutory_premium', rmp_source: 'rmp-hydro',
            minimum_price_chf_per_kwh: '0.12000',
        })])
    })

    it('clears the quarterly reference on a new floor version and keeps the minimum', async () => {
        const from = version({
            dynamic_source: 'market', minimum_price_chf_per_kwh: '0.06000',
            feed_in_pricing_mode: 'statutory_premium', rmp_source: 'rmp-pv',
        })
        const { container, onSubmitNewVersion } = await versionForm(allSources, from)
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'floor')
        expect(field(container, 'pages.tariffs.form.rmpSource')).toBeUndefined()
        await submit(container)

        expect(onSubmitNewVersion.mock.calls[0][1]).toMatchObject({
            minimum_price_chf_per_kwh: '0.06000', feed_in_pricing_mode: 'floor', rmp_source: null, feed_in_role: 'base',
        })
    })

    it.each(['new-version', 'duplicate'] as const)('switches a static or operator tariff to BFE on %s', async kind => {
        const from = kind === 'duplicate' ? version({ minimum_price_chf_per_kwh: '0.05000' }) : version({
            dynamic_source: null,
            periods: [{ id: 'band', tariff: 'feed-in', period_type: 'flat', price_chf_per_kwh: '0.05000' }],
        })
        const { container, onSubmitNewVersion, onSubmitDuplicate } = await versionForm(allSources, from, kind)
        const onSubmit = kind === 'duplicate' ? onSubmitDuplicate : onSubmitNewVersion
        if (kind === 'duplicate') await act(async () => setInputValue(control(container, 'pages.tariffs.form.name', 'input'), 'Solar'))
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'statutory_premium')
        const picker = control<HTMLSelectElement>(container, 'pages.tariffs.form.marketPriceSource', 'select')
        expect(options(picker).map(([id]) => id)).toEqual(['', market.id])
        expect(picker.value).toBe('')
        expect(container.querySelector('.tariff-version-price-list')).toBeNull()
        await choose(control(container, 'pages.tariffs.form.rmpSource', 'select'), pv.id)
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.pvCapacity', 'input'), '12'))
        await confirmSettlement(container)
        await submit(container)
        expect(onSubmit).not.toHaveBeenCalled()

        await choose(picker, market.id)
        await confirmSettlement(container)
        await submit(container)
        const payload = onSubmit.mock.calls[0][1]
        expect(payload).toMatchObject({
            dynamic_source: market.id, rmp_source: pv.id, minimum_price_chf_per_kwh: '0.06000',
            feed_in_pricing_mode: 'statutory_premium', feed_in_role: 'base', feed_in_settlement_confirmed: true,
        })
        expect(payload).not.toHaveProperty('periods')
    })

    it('restores the operator price and leaves its source untouched when switching back', async () => {
        const { container, onSubmitNewVersion } = await versionForm(allSources, version({ minimum_price_chf_per_kwh: '0.05000' }))
        await selectPremiumSources(container, hydro)
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.hydroCapacity', 'input'), '24'))
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'floor')
        await choose(control(container, 'pages.tariffs.form.feedInRole', 'select'), 'add_on')
        await submit(container)

        const payload = onSubmitNewVersion.mock.calls[0][1]
        expect(payload).toMatchObject({
            feed_in_role: 'add_on', feed_in_pricing_mode: 'floor', rmp_source: null,
            feed_in_settlement_confirmed: false, minimum_price_chf_per_kwh: '0.05000',
        })
        expect(payload).not.toHaveProperty('dynamic_source')
    })

    it('offers the role on ordinary feed-in versions', async () => {
        const { container, onSubmitNewVersion } = await versionForm([operator, pv], version())
        expect(field(container, 'pages.tariffs.form.feedInPricingMode')).toBeUndefined()
        expect(field(container, 'pages.tariffs.form.feedInRole')).toBeDefined()
        await submit(container)

        expect(onSubmitNewVersion).toHaveBeenCalledOnce()
        expect(Object.keys(onSubmitNewVersion.mock.calls[0][1]).sort()).toEqual(['feed_in_role', 'minimum_price_chf_per_kwh', 'valid_from'])
    })
})

describe.each(['edit', 'schedule'])('%s with a cold source cache', action => {
    const open = async (from: TariffVersion) => (action === 'edit'
        ? await tariffForm(undefined, from) : await versionForm(undefined, from)).container

    it('waits for the linked market source before offering a price change', async () => {
        let finish!: (sources: DynamicTariffSource[]) => void
        vi.mocked(fetchDynamicTariffSources).mockReturnValueOnce(new Promise(resolve => { finish = resolve }))
        const container = await open(version({ dynamic_source: 'market' }))
        const save = container.querySelector<HTMLButtonElement>('button[form][type="submit"]')!
        expect(save.disabled).toBe(true)
        expect(container.querySelector('[role="status"]')).toBeTruthy()
        await act(async () => finish([market]))
        await waitForCondition(() => !save.disabled, 'source list')
        expect(field(container, 'pages.tariffs.form.feedInPricingMode')).toBeDefined()
    })

    it('shows retry instead of encouraging duplicate setup on a failed fetch', async () => {
        vi.mocked(fetchDynamicTariffSources).mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce([market, pv])
        const container = await open(premium)
        await waitForCondition(() => container.textContent.includes('pages.dynamicSources.loadError'), 'source error')
        expect(container.textContent).not.toContain('pages.tariffs.form.rmpSourceMissing')
        await act(async () => button(container, 'common.retry').click())
        await waitForCondition(() => field(container, 'pages.tariffs.form.rmpSource')?.querySelector('select')?.value === pv.id, 'reference after retry')
    })
})

it('retains the saved reference with a warning when refreshing cached sources fails', async () => {
    const { container } = await tariffForm([market, pv], premium)
    await createSource(container, hydro, true)
    await vi.waitFor(() => expect(container.textContent).toContain('pages.dynamicSources.refreshError'))
    expect(container.textContent).not.toContain('pages.tariffs.form.rmpSourceMissing')
})

it('protects the draft and locks parent pricing until the user confirms discard', async () => {
    const { container, onSubmit } = await tariffForm(allSources, premium)
    await act(async () => button(container, 'pages.tariffs.form.addReference').click())
    const section = container.querySelector<HTMLElement>('.tariff-pane-section')!
    await act(async () => setInputValue(control(section, 'pages.dynamicSources.form.label', 'input'), 'Hydro'))
    expect(control(container, 'pages.tariffs.form.feedInPricingMode', 'select').matches(':disabled')).toBe(true)
    await submit(container)
    expect(onSubmit).not.toHaveBeenCalled()
    await act(async () => button(section, 'common.cancel').click())
    expect(document.body.textContent).toContain('common.unsavedChanges.title')
    await act(async () => button(document.body, 'common.unsavedChanges.discard').click())
    expect(container.contains(section)).toBe(false)
})

it('reveals pricing after energy type and restores the add-on role on a new tariff', async () => {
    const { container } = await tariffForm(allSources, null)
    await choose(control(container, 'pages.tariffs.form.energyType', 'select'), 'feed_in')
    const labels = [...container.querySelectorAll('label > span')].map(span => span.textContent)
    expect(labels.indexOf('pages.tariffs.form.energyType')).toBeLessThan(labels.indexOf('pages.tariffs.form.feedInPricingMode'))
    await choose(control(container, 'pages.tariffs.form.feedInRole', 'select'), 'add_on')
    const mode = control<HTMLSelectElement>(container, 'pages.tariffs.form.feedInPricingMode', 'select')
    await choose(mode, 'statutory_premium')
    await choose(mode, 'floor')
    expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.feedInRole', 'select').value).toBe('add_on')
})

it('lets a duplicate inherit pricing when no market source is configured', async () => {
    const { container, onSubmitDuplicate } = await versionForm([operator], version(), 'duplicate')
    await act(async () => setInputValue(control(container, 'pages.tariffs.form.name', 'input'), 'Copy'))
    await submit(container)
    expect(onSubmitDuplicate.mock.calls[0][1]).not.toHaveProperty('feed_in_pricing_mode')
})

const savedPremium = version({
    dynamic_source: market.id, rmp_source: pv.id, minimum_price_chf_per_kwh: '0.06000',
    feed_in_pricing_mode: 'statutory_premium', feed_in_settlement_confirmed: true,
})

describe('Feed-in settlement', () => {
    it('puts the energy type before the pricing model and calculates a new tariff with a manual override', async () => {
        const { container, onSubmit } = await tariffForm(allSources, null)
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.name', 'input'), 'Solar'))
        await choose(control(container, 'pages.tariffs.form.energyType', 'select'), 'feed_in')
        const labels = [...container.querySelectorAll('label > span')].map(span => span.textContent)
        expect(labels.indexOf('pages.tariffs.form.energyType')).toBeLessThan(labels.indexOf('pages.tariffs.form.feedInPricingMode'))
        await selectPremiumSources(container, pv)
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.pvCapacity', 'input'), '70'))
        await choose(control(container, 'pages.tariffs.form.selfConsumption', 'select'), 'yes')
        const minimum = control<HTMLInputElement>(container, 'pages.tariffs.form.statutoryMinimum', 'input')
        expect(minimum.value).toBe('0.02571')
        await submit(container)
        expect(onSubmit).not.toHaveBeenCalled()
        expect(container.querySelector('[role="alert"]')?.textContent).toBe(de.pages.tariffs.apiErrors.premiumSettlementRequired)
        await confirmSettlement(container)
        await act(async () => setInputValue(minimum, '0.02572'))
        await confirmSettlement(container)
        await submit(container)
        await vi.waitFor(() => expect(onSubmit).toHaveBeenCalledOnce())
        expect(onSubmit.mock.calls[0][0]).toMatchObject({
            minimum_price_chf_per_kwh: '0.02572', feed_in_settlement_confirmed: true, feed_in_role: 'base',
        })
    })

    it('keeps decimal capacity boundaries exact and rejects ineligible installations', async () => {
        const { container, onSubmit } = await tariffForm(allSources, savedPremium)
        const capacity = control<HTMLInputElement>(container, 'pages.tariffs.form.pvCapacity', 'input')
        const minimum = control<HTMLInputElement>(container, 'pages.tariffs.form.statutoryMinimum', 'input')
        await act(async () => setInputValue(capacity, '29.99999999999999999'))
        expect(minimum.value).toBe('0.06000')
        expect(field(container, 'pages.tariffs.form.selfConsumption')).toBeUndefined()
        await act(async () => setInputValue(capacity, '30'))
        await choose(control(container, 'pages.tariffs.form.selfConsumption', 'select'), 'no')
        expect(minimum.value).toBe('0.06200')
        await choose(control(container, 'pages.tariffs.form.selfConsumption', 'select'), 'yes')
        expect(minimum.value).toBe('0.06000')
        await act(async () => setInputValue(capacity, '150'))
        expect(capacity.validationMessage).toBe('pages.tariffs.form.capacityIneligible')
        expect(minimum.value).toBe('')
        await act(async () => setInputValue(minimum, '0.06'))
        await confirmSettlement(container)
        await submit(container)
        expect(onSubmit).not.toHaveBeenCalled()
    })

    it.each(['edit', 'new-version', 'duplicate'] as const)('requires fresh confirmation for %s', async kind => {
        const form = kind === 'edit' ? await tariffForm(allSources, savedPremium) : await versionForm(allSources, savedPremium, kind)
        const { container } = form
        const submitAction = 'onSubmit' in form ? form.onSubmit : kind === 'duplicate' ? form.onSubmitDuplicate : form.onSubmitNewVersion
        if (kind === 'duplicate') await act(async () => setInputValue(control(container, 'pages.tariffs.form.name', 'input'), 'Solar'))
        await submit(container)
        expect(submitAction).not.toHaveBeenCalled()
        expect(document.activeElement).toBe(control(container, 'pages.tariffs.form.settlementConfirmation', 'input'))
        expect(container.querySelector('[role="alert"]')?.textContent).toBe(de.pages.tariffs.apiErrors.premiumSettlementRequired)
        await confirmSettlement(container)
        expect(container.querySelector('[role="alert"]')).toBeNull()
        await submit(container)
        await vi.waitFor(() => expect(submitAction).toHaveBeenCalledOnce())
        expect(submitAction.mock.calls[0].at(-1)).toMatchObject({ feed_in_settlement_confirmed: true })
    })

    it('keeps the add-on role but asks again for confirmation when a version leaves premium mode', async () => {
        const { container, onSubmitNewVersion } = await versionForm(allSources, version({ dynamic_source: market.id, feed_in_role: 'add_on' }))
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'statutory_premium')
        await confirmSettlement(container)
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'floor')
        await submit(container)
        expect(onSubmitNewVersion.mock.calls[0][1]).toMatchObject({ feed_in_role: 'add_on', feed_in_settlement_confirmed: false })
    })

    it('prevents a prior PV minimum from carrying over to hydro via floor mode', async () => {
        const { container } = await tariffForm(allSources, savedPremium)
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'floor')
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'statutory_premium')
        await choose(control(container, 'pages.tariffs.form.rmpSource', 'select'), hydro.id)
        expect(control<HTMLInputElement>(container, 'pages.tariffs.form.statutoryMinimum', 'input').value).toBe('')
    })

})

describe('Local fixed share', () => {
    const local = version({
        billing_mode: 'fixed_share', energy_type: 'local', dynamic_source: null,
        producer_share_percent: '12.34', local_zero_floor: true, grid_price_cap_percent: '80.00',
    })

    it('drops the fixed share and price fields when switching to measured supply and demand', async () => {
        const { container, onSubmit } = await tariffForm([], null)
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.name', 'input'), 'Solar'))
        const modes = control<HTMLSelectElement>(container, 'pages.tariffs.form.billingMode', 'select')
        await choose(modes, 'fixed_share')
        expect(container.textContent).not.toContain('supply.suitability')
        expect(container.textContent).not.toContain('supply.howCalculated')
        await choose(modes, 'supply_demand')
        expect(field(container, 'pages.tariffs.form.producerShare')).toBeUndefined()
        expect(field(container, 'pages.tariffs.form.dynamicSource')).toBeUndefined()
        expect(container.textContent).toContain('supply.suitability')
        expect(container.textContent).toContain('supply.rule')
        expect(container.textContent).toContain('supply.howCalculated')
        expect(container.textContent).toContain('supply.priceFormula')
        expect(container.textContent).toContain('supply.coverage')
        expect(container.textContent).toContain('supply.risk')
        expect(container.textContent).toContain('supply.limits')
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.priceCap', 'input'), '80'))
        await submit(container)
        const submitted = onSubmit.mock.calls[0][0]
        expect(submitted).toMatchObject({
            billing_mode: 'supply_demand', energy_type: 'local', grid_price_cap_percent: '80',
            include_feed_in_add_ons: false, local_zero_floor: false, fixed_price_chf: null, dynamic_source: null,
        })
        expect(submitted).not.toHaveProperty('producer_share_percent')
    })

    it('shows the calculation inline when scheduling a supply and demand price', async () => {
        const { container } = await versionForm([], version({
            billing_mode: 'supply_demand', energy_type: 'local', dynamic_source: null,
        }))
        expect(container.textContent).toContain('supply.howCalculated')
        expect(container.textContent).toContain('supply.priceExample')
        expect(container.querySelector('.supply-calculation')?.closest('details')).toBeNull()
        expect(container.textContent).toContain('supply.limits')
    })

    it('starts at the midpoint and submits only local pricing inputs', async () => {
        const { container, onSubmit } = await tariffForm([], null)
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.name', 'input'), 'Solar'))
        await choose(control(container, 'pages.tariffs.form.billingMode', 'select'), 'fixed_share')
        const share = control<HTMLInputElement>(container, 'pages.tariffs.form.producerShare', 'input')
        expect(share.value).toBe('50')
        const addOns = control<HTMLInputElement>(container, 'pages.tariffs.form.includeAddOns', 'input')
        expect(addOns.checked).toBe(false)
        await act(async () => addOns.click())
        expect(field(container, 'pages.tariffs.form.initialPercentage')).toBeUndefined()
        expect(field(container, 'pages.tariffs.form.dynamicSource')).toBeUndefined()
        await act(async () => {
            setInputValue(share, '100.01')
            share.dispatchEvent(new Event('invalid', { cancelable: true }))
        })
        expect(container.textContent).toContain('pages.tariffs.form.shareError')
        await submit(container)
        expect(onSubmit).not.toHaveBeenCalled()
        await act(async () => setInputValue(share, '0'))
        await submit(container)
        expect(onSubmit.mock.calls[0][0]).toMatchObject({
            billing_mode: 'fixed_share', energy_type: 'local', producer_share_percent: '0',
            include_feed_in_add_ons: true, local_zero_floor: false, dynamic_source: null, fixed_price_chf: null,
            grid_price_cap_percent: null,
        })
        const cap = control<HTMLInputElement>(container, 'pages.tariffs.form.priceCap', 'input')
        expect(cap.value).toBe('')
        await act(async () => setInputValue(cap, '0'))
        await submit(container)
        expect(onSubmit).toHaveBeenCalledTimes(1)
        expect(container.textContent).toContain('pages.tariffs.form.capError')
        await act(async () => setInputValue(cap, '80'))
        await submit(container)
        expect(onSubmit.mock.calls[1][0]).toMatchObject({ grid_price_cap_percent: '80' })
    })

    it('corrects the saved floor without losing a fractional share', async () => {
        const { container, onSubmit } = await tariffForm([], local)
        const floor = control<HTMLInputElement>(container, 'pages.tariffs.form.localFloor', 'input')
        expect(floor.checked).toBe(true)
        await act(async () => floor.click())
        await submit(container)
        expect(onSubmit.mock.calls[0][0]).toMatchObject({ local_zero_floor: false })
        expect(onSubmit.mock.calls[0][0]).not.toHaveProperty('producer_share_percent')
        expect(onSubmit.mock.calls[0][0]).not.toHaveProperty('include_feed_in_add_ons')
        expect(onSubmit.mock.calls[0][0]).not.toHaveProperty('grid_price_cap_percent')
    })

    it('leaves a concurrent floor change alone when correcting the share', async () => {
        const { container, onSubmit } = await tariffForm([], local)
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.producerShare', 'input'), '25'))
        await submit(container)
        expect(onSubmit.mock.calls[0][0]).toMatchObject({ producer_share_percent: '25' })
        expect(onSubmit.mock.calls[0][0]).not.toHaveProperty('local_zero_floor')
    })

    it.each(['new-version', 'duplicate'] as const)('copies and edits the share for %s', async kind => {
        const { container, onSubmitNewVersion, onSubmitDuplicate } = await versionForm([], local, kind)
        if (kind === 'duplicate') await act(async () => setInputValue(control(container, 'pages.tariffs.form.name', 'input'), 'Copy'))
        await act(async () => control<HTMLInputElement>(container, 'pages.tariffs.form.includeAddOns', 'input').click())
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.producerShare', 'input'), '25'))
        await submit(container)
        const payload = (kind === 'duplicate' ? onSubmitDuplicate : onSubmitNewVersion).mock.calls[0][1]
        expect(payload).toMatchObject({ producer_share_percent: '25', include_feed_in_add_ons: true })
        expect(payload).not.toHaveProperty('local_zero_floor')
        expect(payload).not.toHaveProperty('grid_price_cap_percent')
        expect(payload).not.toHaveProperty('periods')
        expect(payload).not.toHaveProperty('fixed_price_chf')
    })

    it('checks and removes the cap of a scheduled version', async () => {
        const { container, onSubmitNewVersion } = await versionForm([], local)
        const cap = control<HTMLInputElement>(container, 'pages.tariffs.form.priceCap', 'input')
        expect(cap.value).toBe('80.00')
        await act(async () => setInputValue(cap, '100.5'))
        await submit(container)
        expect(onSubmitNewVersion).not.toHaveBeenCalled()
        expect(container.textContent).toContain('pages.tariffs.form.capError')
        await act(async () => setInputValue(cap, ''))
        expect(container.textContent).not.toContain('pages.tariffs.form.capError')
        // A browser reports unreadable input such as "80e" as empty and blocks the save.
        await act(async () => cap.dispatchEvent(new Event('invalid', { cancelable: true })))
        expect(container.textContent).toContain('pages.tariffs.form.capError')
        await submit(container)
        expect(onSubmitNewVersion.mock.calls[0][1]).toMatchObject({ grid_price_cap_percent: null })
    })
})

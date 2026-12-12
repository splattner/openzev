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
const market = source('market', { api_version: 'bfe_market_price', url: 'https://www.bfe.admin.ch/market-prices', tariff_name: '' })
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

async function render(element: ReactElement, sources: DynamicTariffSource[] | undefined) {
    if (sources) vi.mocked(fetchDynamicTariffSources).mockResolvedValue(sources)
    const { container } = await renderWithProviders(element, cleanups, client => {
        if (sources) client.setQueryData(queryKeys.tariffs.dynamicSources(), sources)
    })
    return container
}

/** The field whose label reads `key`, the translation key under the identity `t`. */
function field(container: HTMLElement, key: string) {
    return [...container.querySelectorAll('label')].find((label) => label.querySelector('span')?.textContent === key)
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
    const container = await render(createElement(TariffForm, {
        initialTariff: tariff ?? undefined, selectedZevId: 'z', onSubmit, onCancel: vi.fn(), onDirtyChange: vi.fn(),
    }), sources)
    return { container, onSubmit }
}

describe('TariffForm: statutory premium', () => {
    it('shows neither the pricing model nor the remuneration type before a BFE market-price source exists', async () => {
        const { container } = await tariffForm([operator, pv, hydro])
        expect(field(container, 'pages.tariffs.form.feedInPricingMode')).toBeUndefined()
        expect(field(container, 'pages.tariffs.form.feedInRole')).toBeUndefined()
        expect(field(container, 'pages.tariffs.form.minimumPrice')).toBeDefined()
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
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'statutory_premium')
        await choose(control(container, 'pages.tariffs.form.marketPriceSource', 'select'), 'market')
        await choose(control(container, 'pages.tariffs.form.rmpSource', 'select'), 'rmp-hydro')
        await act(async () => setInputValue(control(container, 'pages.tariffs.form.statutoryMinimum', 'input'), '0.06000'))
        await submit(container)

        await vi.waitFor(() => expect(onSubmit).toHaveBeenCalledOnce())
        expect(onSubmit.mock.calls[0][0]).toMatchObject({
            dynamic_source: 'market', feed_in_pricing_mode: 'statutory_premium', rmp_source: 'rmp-hydro',
            minimum_price_chf_per_kwh: '0.06000', feed_in_role: 'base',
        })
    })

    it('does not save a premium without its reference price', async () => {
        const { container, onSubmit } = await tariffForm(allSources, { ...premium, rmp_source: null })
        expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.rmpSource', 'select').required).toBe(true)
        await submit(container)
        expect(container.querySelector('[role="alert"]')?.textContent).toBe('Wählen Sie einen vierteljährlichen BFE-Referenzmarktpreis.')
        expect(onSubmit).not.toHaveBeenCalled()
    })

    it('fills the reference price with a quarterly source created from the form', async () => {
        const { container, onSubmit } = await tariffForm([operator, market], { ...premium, rmp_source: null })
        expect(field(container, 'pages.tariffs.form.rmpSource')?.textContent).toContain('pages.tariffs.form.rmpSourceMissing')
        await createSource(container, pv)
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
        expect(control<HTMLSelectElement>(container, 'pages.tariffs.form.dynamicSource', 'select').value).toBe('market')
        await submit(container)

        await vi.waitFor(() => expect(onSubmit).toHaveBeenCalledOnce())
        expect(onSubmit.mock.calls[0][0]).toMatchObject({
            dynamic_source: 'market', feed_in_pricing_mode: 'floor', rmp_source: null, minimum_price_chf_per_kwh: '0.06000',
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
    const series: TariffSeries = { zev: 'z', name: from.name, category: 'energy', billing_mode: 'energy', energy_type: 'feed_in',
        version_count: 1, active_version_id: from.id, gaps: [], versions: [from] }
    const container = await render(createElement(TariffVersionForm, {
        dialog: { kind, series, source: from }, settings, isPending: false, onCancel: vi.fn(), onDirtyChange: vi.fn(),
        onSubmitNewVersion, onSubmitDuplicate, onSubmitRename: vi.fn(),
    }), sources)
    return { container, onSubmitNewVersion, onSubmitDuplicate }
}

describe('TariffVersionForm: statutory premium', () => {
    it('schedules the premium on a tariff priced from BFE’s market price', async () => {
        const from = version({ id: 'spot', dynamic_source: 'market', minimum_price_chf_per_kwh: '0.06000' })
        const { container, onSubmitNewVersion } = await versionForm(allSources, from)
        await choose(control(container, 'pages.tariffs.form.feedInPricingMode', 'select'), 'statutory_premium')
        expect(options(control(container, 'pages.tariffs.form.rmpSource', 'select')).map(([value]) => value)).toEqual(['', 'rmp-pv', 'rmp-hydro'])
        await choose(control(container, 'pages.tariffs.form.rmpSource', 'select'), 'rmp-pv')
        expect(field(container, 'pages.tariffs.form.feedInRole')).toBeUndefined()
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
        await submit(container)

        expect(onSubmitNewVersion).toHaveBeenCalledOnce()
        expect(onSubmitNewVersion.mock.calls[0]).toEqual(['spot', expect.objectContaining({
            feed_in_pricing_mode: 'statutory_premium', rmp_source: 'rmp-hydro',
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

    it('offers no premium on an operator series, but the remuneration type once BFE’s market price exists', async () => {
        const { container, onSubmitNewVersion } = await versionForm([operator, market], version())
        expect(field(container, 'pages.tariffs.form.feedInPricingMode')).toBeUndefined()
        await choose(control(container, 'pages.tariffs.form.feedInRole', 'select'), 'add_on')
        await submit(container)

        expect(onSubmitNewVersion).toHaveBeenCalledOnce()
        const payload = onSubmitNewVersion.mock.calls[0][1]
        expect(payload.feed_in_role).toBe('add_on')
        // Omitted, so the copy keeps the source version's pricing model.
        expect(payload).not.toHaveProperty('feed_in_pricing_mode')
        expect(payload).not.toHaveProperty('rmp_source')
    })

    it('leaves the version form as it was before BFE’s market price exists', async () => {
        const { container, onSubmitNewVersion } = await versionForm([operator, pv], version())
        expect(field(container, 'pages.tariffs.form.feedInPricingMode')).toBeUndefined()
        expect(field(container, 'pages.tariffs.form.feedInRole')).toBeUndefined()
        await submit(container)

        expect(onSubmitNewVersion).toHaveBeenCalledOnce()
        expect(Object.keys(onSubmitNewVersion.mock.calls[0][1]).sort()).toEqual(['minimum_price_chf_per_kwh', 'valid_from'])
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

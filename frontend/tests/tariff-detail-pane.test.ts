import { createElement, type ReactElement } from 'react'
import { act } from 'react'
import { createPortal } from 'react-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { TariffDetailPane } from '../src/features/tariffs/TariffDetailPane'
import { renderWithProviders } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'
import { fetchDynamicTariffSources } from '../src/lib/api/tariffs'
import type { DynamicTariffSource, TariffSeries, TariffVersion } from '../src/types/api'

vi.mock('react-i18next', async (importOriginal) => ({ ...await importOriginal<typeof import('react-i18next')>(),
    useTranslation: () => ({ t: (key: string, values?: { name?: string; label?: string }) =>
    key.endsWith('Named') && values?.name ? `${key}: ${values.name}` : values?.label ? `${key}: ${values.label}` : key }) }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { id: 1, role: 'admin' } }) }))
vi.mock('../src/lib/api/tariffs', () => ({ fetchDynamicTariffSources: vi.fn().mockResolvedValue([]) }))
// The real section's chart needs AppSettingsProvider; the stub renders only the source name.
vi.mock('../src/features/tariffs/DynamicSourceSection', () => ({
    DynamicSourceSection: ({ source }: { source: DynamicTariffSource }) =>
        createElement('div', { className: 'tariff-source-summary' }, createElement('strong', null, source.label)),
}))

// The detail pane is in flow beside the list, not an overlay (SPEC-2026-10-tariff-split-view §5, §6).

const settings = { date_format_short: 'dd.MM.yyyy', date_format_long: 'd MMMM yyyy', date_time_format: 'dd.MM.yyyy HH:mm', updated_at: '' }
const version = (id: string, valid_from: string, valid_to: string | null): TariffVersion => ({
    id, zev: 'z', name: 'Grid', category: 'grid_fees', billing_mode: 'monthly_fee', energy_type: null,
    valid_from, valid_to, fixed_price_chf: '10.00', split_key: 'equal', notes: '', periods: [],
}) as unknown as TariffVersion
const past = version('past', '2000-01-01', '2000-12-31')
const current = version('current', '2001-01-01', null)
const next = version('next', '2999-01-01', null)
const series = { zev: 'z', name: 'Grid', category: 'grid_fees', billing_mode: 'monthly_fee', energy_type: null,
    version_count: 3, active_version_id: 'current', gaps: [], versions: [next, current, past] } as unknown as TariffSeries

const cleanups: (() => void)[] = []
afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => cleanup())
    vi.mocked(fetchDynamicTariffSources).mockResolvedValue([])
})

const noop = () => undefined
const handlers = {
    onShowVersion: noop, onClose: noop, onEditTariff: noop,
    onOpenCreatePeriod: noop, onEditPeriod: noop, onNewVersion: noop,
    onDuplicate: noop, onRenameSeries: noop, onDeleteVersion: noop, onDeletePeriod: noop,
}
async function pane(props: Record<string, unknown> = {}): Promise<HTMLElement> {
    const element = createElement(TariffDetailPane, { series, allSeries: [series], settings, shownVersionId: null, ...handlers, ...props } as never) as ReactElement
    const { container } = await renderWithProviders(element, cleanups)
    return container
}

describe('TariffDetailPane', () => {
    it.each([
        ['partial', '0.25', 'rateCard.incompleteBaseAverage'],
        ['unavailable', null, 'dynamicBaseUnavailableTooltip'],
        [null, null, 'gridPriceUnavailable'],
    ])('qualifies a %s grid reference only on the nonzero share', async (status, price, expected) => {
        const local = {
            ...current, billing_mode: 'percentage_of_energy', energy_type: 'local', fixed_price_chf: null,
            percentage_base_summary: { dynamic_status: status, price_chf_per_kwh: price, reference_date: '2026-01-02' },
            periods: [
                { id: 'day', period_type: 'high', time_from: '07:00', time_to: '21:00', percentage: '50.00' },
                { id: 'night', period_type: 'low', percentage: '0.00' },
            ],
        }
        const shares = { ...series, billing_mode: local.billing_mode, energy_type: 'local', versions: [local], version_count: 1 }
        const container = await pane({ series: shares, allSeries: [shares] })
        const prices = [...container.querySelectorAll('.tariff-period-price')].map(row => row.textContent)
        expect(prices.find(value => value?.includes('50.00'))).toContain(`pages.tariffs.${expected}`)
        expect(prices.find(value => value?.startsWith('0.00'))).toContain('pages.tariffs.pricePerKwh')
    })

    it('names the icon-only edit by its validity window and edits that version', async () => {
        const onEditTariff = vi.fn()
        const container = await pane({ onEditTariff })
        const edit = container.querySelector<HTMLButtonElement>('[data-action-key="edit-next"]')!
        expect(edit.getAttribute('aria-label')).toBe('common.editNamed: 01.01.2999 – pages.tariffs.openEnded')
        expect(edit.textContent).toBe('')
        act(() => edit.click())
        expect(onEditTariff).toHaveBeenCalledExactlyOnceWith(next, 'edit-next')
    })

    it('names a dynamic source in a folded card but not in the price line of an open one', async () => {
        vi.mocked(fetchDynamicTariffSources).mockResolvedValue([
            { id: 'src-1', label: 'Example source' }, { id: 'src-2', label: 'Other source' },
        ] as DynamicTariffSource[])
        const dynamic = (id: string, validFrom: string, source: string) => ({
            ...version(id, validFrom, null), billing_mode: 'energy', dynamic_source: source }) as unknown as TariffVersion
        // Versions of one series can use different sources (ADR 0018).
        const dynamicSeries = { ...series, billing_mode: 'energy', version_count: 2,
            versions: [dynamic('next', '2999-01-01', 'src-2'), dynamic('current', '2001-01-01', 'src-1')] } as unknown as TariffSeries
        const container = await pane({ series: dynamicSeries, allSeries: [dynamicSeries] })
        await vi.waitFor(() => expect(container.querySelector('.tariff-source-summary')?.textContent).toBe('Example source'))
        expect(container.querySelector('.tariff-version-card-price')?.textContent).not.toContain('Example source')
        expect(container.querySelector('.tariff-version-card-summary')?.textContent).toContain('Other source')
    })

    it('is a region named by its title and is not modal', async () => {
        const container = await pane()
        const region = container.querySelector('section.detail-pane')!
        expect(region.getAttribute('aria-modal')).toBeNull()
        expect(region.getAttribute('role')).toBeNull()
        expect(container.querySelector(`#${region.getAttribute('aria-labelledby')}`)?.textContent).toBe('Grid')
        expect(container.querySelector('h2')?.getAttribute('tabindex')).toBe('-1')
    })

    it('shows the current and the scheduled version in full, and folds the past into the history', async () => {
        const container = await pane()
        const cards = [...container.querySelectorAll('.tariff-version-card')]
        // Words, not pills: the standing is text in front of the window.
        expect(container.querySelector('.tariff-version-card .badge')).toBeNull()
        expect(cards.slice(0, 2).map((card) => card.querySelector('.tariff-version-card-state')?.textContent)).toEqual([
            'pages.tariffs.overview.current', 'pages.tariffs.overview.upcoming',
        ])
        const history = container.querySelector<HTMLDetailsElement>('.disclosure')!
        expect(history.querySelector('summary')?.textContent).toBe('pages.tariffs.versions.history')
        expect(history.open).toBe(false)
        expect(cards).toHaveLength(2)
        expect(cards[0].getAttribute('aria-label')).toContain('pages.tariffs.versions.selected · 01.01.2001')
        expect(cards[1].getAttribute('aria-label')).toBe('01.01.2999 – pages.tariffs.openEnded')
    })

    it('opens the history when a past version is shown, and says it is not the current one', async () => {
        const container = await pane({ shownVersionId: 'past', series: { ...series, versions: [current, past], version_count: 2 } })
        expect(container.querySelector<HTMLDetailsElement>('.disclosure')!.open).toBe(true)
        expect(container.querySelector('.tariff-version-row.is-shown.is-ended')).not.toBeNull()
        expect(container.querySelector('.tariff-version-select')?.getAttribute('aria-pressed')).toBe('true')
        // The history heading already says it ended, so the card does not repeat it.
        const card = container.querySelector('.disclosure .tariff-version-card')!
        const source = 'pages.tariffs.versions.selected · 01.01.2000 – 31.12.2000'
        expect(card.getAttribute('aria-label')).toBe(source)
        expect(container.querySelector('.disclosure summary')?.textContent).toContain(source)
        expect(card.querySelector('.badge, .tariff-version-card-state')).toBeNull()
        expect(card.querySelector('.tariff-version-card-window')?.textContent).toContain('\u2013')
    })

    it('says what the scheduled version changes against the one before it', async () => {
        const dearer = { ...next, fixed_price_chf: '12.00' } as TariffVersion
        const container = await pane({ series: { ...series, versions: [dearer, current, past] } })
        const cards = container.querySelectorAll('.tariff-version-card')
        expect(cards[0].querySelector('.tariff-change')).toBeNull()
        // Folded, the scheduled version says it in a line; opened, with the amount.
        expect(cards[1].querySelector('.tariff-change')?.textContent).toBe('(+20\u00a0%)')
        const toggle = cards[1].querySelector<HTMLButtonElement>('.tariff-version-toggle')!
        await act(async () => { toggle.click() })
        expect(cards[1].querySelector('.tariff-change')?.textContent).toContain('+2.00 (+20\u00a0%)')
    })

    it('opens the scheduled version on request without changing selection', async () => {
        const container = await pane()
        const [now, later] = [...container.querySelectorAll('.tariff-version-card')]
        expect(now.querySelector('.tariff-version-toggle')).toBeNull()
        const toggle = later.querySelector<HTMLButtonElement>('.tariff-version-toggle')!
        expect(toggle.getAttribute('aria-expanded')).toBe('false')
        expect(toggle.hasAttribute('aria-controls')).toBe(false)
        expect(later.querySelector('.tariff-version-card-body')).toBeNull()
        await act(async () => { toggle.click() })
        expect(toggle.getAttribute('aria-expanded')).toBe('true')
        expect(later.querySelector(`#${toggle.getAttribute('aria-controls')}`)).not.toBeNull()
        expect(container.querySelector('.tariff-version-card.is-shown')).toBe(now)
    })

    it('keeps the selected scheduled version as the source even after folding it', async () => {
        const onDuplicate = vi.fn()
        const onNewVersion = vi.fn()
        const container = await pane({ shownVersionId: 'next', onDuplicate, onNewVersion })
        const toggle = container.querySelector<HTMLButtonElement>('.tariff-version-toggle')!
        expect(toggle.getAttribute('aria-expanded')).toBe('true')
        await act(async () => { toggle.click() })
        expect(toggle.getAttribute('aria-expanded')).toBe('false')
        expect(toggle.hasAttribute('aria-controls')).toBe(false)
        const cards = [...container.querySelectorAll('.tariff-version-card')]
        expect(cards[1].getAttribute('aria-label')).toContain('pages.tariffs.versions.selected · 01.01.2999')
        act(() => container.querySelector<HTMLButtonElement>('[data-action-key="duplicate"]')!.click())
        act(() => container.querySelector<HTMLButtonElement>('[data-action-key="new-version"]')!.click())
        expect(onDuplicate).toHaveBeenCalledExactlyOnceWith(series, next)
        expect(onNewVersion).toHaveBeenCalledExactlyOnceWith(series, next)
    })

    it('uses a named trash icon on the version card to ask the page to confirm', async () => {
        const onDeleteVersion = vi.fn()
        const container = await pane({ onDeleteVersion })
        const button = container.querySelector<HTMLButtonElement>('.tariff-version-card .button-destructive')!
        expect(button.textContent).toBe('')
        expect(button.getAttribute('aria-label')).toBe('pages.tariffs.versions.deleteVersion: 01.01.2001 \u2013 pages.tariffs.openEnded')
        act(() => button.click())
        expect(onDeleteVersion).toHaveBeenCalledTimes(1)
        expect(onDeleteVersion.mock.calls[0][0].id).toBe('current')
        // The confirmation names which version goes, by its validity window.
        expect(onDeleteVersion.mock.calls[0][1]).toBe('01.01.2001 \u2013 pages.tariffs.openEnded')
    })

    it('puts a quiet delete icon beside the edit pen on each band', async () => {
        const band = (id: string) => ({ id, tariff: 'e1', period_type: 'band', label: id, price_chf_per_kwh: '0.2', percentage: null,
            time_from: '07:00:00', time_to: '12:00:00', weekdays: '', months: '' })
        const energy = { ...version('e1', '2001-01-01', null), billing_mode: 'energy', periods: [band('p1'), band('p2')] } as unknown as TariffVersion
        const energySeries = { ...series, billing_mode: 'energy', version_count: 1, active_version_id: 'e1', versions: [energy] } as unknown as TariffSeries
        const onDeletePeriod = vi.fn()
        const container = await pane({ series: energySeries, allSeries: [energySeries], onDeletePeriod })
        expect(container.querySelector('.tariff-version-card.is-shown')).toBeNull()
        expect(container.querySelector('[data-action-key="duplicate"]')?.textContent).toBe('pages.tariffs.versions.duplicate')
        const rows = [...container.querySelectorAll('.tariff-period-row')]
        expect(rows).toHaveLength(2)
        const trash = rows[1].querySelector<HTMLButtonElement>('.tariff-period-actions .button-danger')!
        expect(rows[0].querySelector('[data-action-key="edit-period-p1"]')?.getAttribute('aria-label')).toBe('common.editNamed: p1')
        expect(trash.getAttribute('aria-label')).toBe('common.deleteNamed: p2')
        act(() => trash.click())
        expect(onDeletePeriod.mock.calls[0][0].id).toBe('p2')
    })

    it('offers writers a band for the uncovered hours outside the warning\u2019s live region, and names each add for focus', async () => {
        const high = { id: 'h', tariff: 'e1', period_type: 'high', label: '', price_chf_per_kwh: '0.3', percentage: null,
            time_from: '07:00:00', time_to: '21:00:00', weekdays: '0,1,2,3,4', months: '' }
        const energy = { ...version('e1', '2001-01-01', null), billing_mode: 'energy', periods: [high] } as unknown as TariffVersion
        const energySeries = { ...series, billing_mode: 'energy', version_count: 1, active_version_id: 'e1', versions: [energy] } as unknown as TariffSeries
        const offer = (container: HTMLElement) => [...container.querySelectorAll('button')].find((button) => button.textContent === 'pages.tariffs.coverage.addBand')
        const onOpenCreatePeriod = vi.fn()
        const container = await pane({ series: energySeries, allSeries: [energySeries], onOpenCreatePeriod })
        const button = offer(container)!
        expect(button.closest('[role="status"]')).toBeNull()
        expect(button.dataset.actionKey).toBe('add-gap-band-e1')
        act(() => button.click())
        expect(onOpenCreatePeriod).toHaveBeenLastCalledWith('e1', 'add-gap-band-e1', { period_type: 'low', weekdays: '', months: '' })
        act(() => container.querySelector<HTMLButtonElement>('[data-action-key="add-period-e1"]')!.click())
        expect(onOpenCreatePeriod).toHaveBeenLastCalledWith('e1', 'add-period-e1')
        expect(offer(await pane({ series: energySeries, allSeries: [energySeries], readOnly: true }))).toBeUndefined()
    })

    it('shows a version\u2019s notes only where the overview row does not already say them', async () => {
        const noted = (id: string, base: TariffVersion, notes: string) => ({ ...base, id, notes }) as TariffVersion
        const container = await pane({ shownVersionId: 'next', series: { ...series, versions: [
            noted('next', next, 'Price rise'), noted('current', current, 'Standard'), past,
        ] } })
        const notes = [...container.querySelectorAll('.tariff-version-card-notes')].map((node) => node.textContent)
        expect(notes).toEqual(['Price rise'])
    })

    it('carries no status pill or version count in its heading', async () => {
        const container = await pane()
        expect(container.querySelector('.detail-pane-header .badge')).toBeNull()
        expect(container.querySelector('.detail-pane-meta')?.textContent).not.toMatch(/\d/)
    })

    it.each(['edit', 'delete'])('names the version %s once and lets the first Escape close the pane', async (action) => {
        const onClose = vi.fn()
        const container = await pane({ onClose })
        const actions = container.querySelector('.tariff-version-card-actions')!
        const name = action === 'edit' ? 'common.editNamed' : 'pages.tariffs.versions.deleteVersion'
        const button = actions.querySelector<HTMLButtonElement>(`button[aria-label^="${name}:"]`)!
        act(() => button.focus())
        const tooltip = () => document.querySelector('[role="tooltip"]')
        await waitForCondition(() => !!tooltip(), 'version action tooltip')
        expect(tooltip()?.textContent).toBe(button.getAttribute('aria-label'))
        expect(tooltip()?.getAttribute('aria-hidden')).toBe('true')
        expect(button.hasAttribute('aria-describedby')).toBe(false)

        await act(async () => { button.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true })) })
        expect(onClose).toHaveBeenCalledOnce()
        expect(tooltip()).toBeNull()
    })

    it('leaves Escape inside a portalled calendar to the calendar', async () => {
        const onClose = vi.fn()
        const dismiss = vi.fn()
        const content = createPortal(createElement('button', { onKeyDown: dismiss }, 'Day'), document.body)
        await pane({ onClose, editor: { label: 'Edit', content } })
        const day = document.querySelector('body > button')!
        day.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
        expect(dismiss).toHaveBeenCalledOnce()
        expect(onClose).not.toHaveBeenCalled()
    })

    it('closes on Escape unless something inside already took it', async () => {
        const onClose = vi.fn()
        const container = await pane({ onClose })
        const title = container.querySelector('h2')!
        await act(async () => { title.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true })) })
        expect(onClose).toHaveBeenCalledOnce()
        const handled = new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true })
        title.addEventListener('keydown', (event) => event.preventDefault(), { once: true })
        await act(async () => { title.dispatchEvent(handled) })
        expect(onClose).toHaveBeenCalledOnce()
    })

    it('dates each gap for everyone and lets writers edit the version preceding that gap', async () => {
        const first = { ...past, valid_to: '2000-12-30' }
        const second = { ...current, valid_to: '2998-12-28' }
        const withGap = {
            ...series, versions: [next, second, first],
            gaps: [{ start: '2000-12-31', end: '2000-12-31' }, { start: '2998-12-29', end: '2998-12-31' }],
        }
        const viewer = await pane({ series: withGap, readOnly: true })
        expect(viewer.textContent).toContain('pages.tariffs.versions.gapWarningBody')
        expect(viewer.textContent).not.toContain('pages.tariffs.versions.gapRemedy')
        expect(viewer.querySelector('.tariff-gap-warning button')).toBeNull()
        expect([...viewer.querySelectorAll('.tariff-gap-warning li')].map(item => item.textContent))
            .toEqual(['31.12.2000', '29.12.2998 – 31.12.2998'])
        const onEditTariff = vi.fn()
        const writer = await pane({ series: withGap, onEditTariff })
        expect(writer.textContent).toContain('pages.tariffs.versions.gapRemedy')
        const edits = writer.querySelectorAll<HTMLButtonElement>('.tariff-gap-warning button')
        act(() => edits.forEach(button => button.click()))
        expect(onEditTariff.mock.calls).toEqual([
            [first, 'edit-before-gap-2000-12-31'], [second, 'edit-before-gap-2998-12-29'],
        ])
    })

    it('offers a viewer the same facts and warnings with no write controls', async () => {
        const container = await pane({ readOnly: true, shownVersionId: 'past' })
        expect(container.querySelector('.tariff-pane-actions')).toBeNull()
        expect(container.querySelector('.tariff-version-card .button')).toBeNull()
        expect(container.querySelector('.tariff-version-card [aria-haspopup="menu"]')).toBeNull()
        expect(container.querySelector('.tariff-version-row .button')).toBeNull()
        expect(container.querySelector('.tariff-version-select')).not.toBeNull()
    })

    it('replaces the body with the form being edited, names the task and keeps the tariff named', async () => {
        const container = await pane({ editor: { label: 'editing label', content: createElement('form', { className: 'the-form' }), version: current } })
        expect(container.querySelector('h2')?.textContent).toBe('editing label')
        expect(container.querySelector('.detail-pane-meta')?.textContent).toBe('Grid \u00b7 01.01.2001 \u2013 pages.tariffs.openEnded')
        expect(container.querySelector('.the-form')).not.toBeNull()
        expect(container.querySelector('.tariff-version-card')).toBeNull()
    })

    it('has the brand header, both viewing a tariff and editing one', async () => {
        const viewing = await pane()
        expect(viewing.querySelector('.detail-pane-header')?.classList.contains('detail-pane-header--brand')).toBe(true)
        const editing = await pane({ editor: { label: 'editing label', content: createElement('form') } })
        expect(editing.querySelector('.detail-pane-header')?.classList.contains('detail-pane-header--brand')).toBe(true)
    })
})

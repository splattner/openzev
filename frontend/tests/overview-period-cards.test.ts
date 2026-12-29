import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { BillingPeriodCard } from '../src/components/BillingPeriodCard'
import { groupPeriodCards, primaryPeriodStep } from '../src/features/overview/periodCards'
import type { AttentionItem, ReadinessPeriod, ReadinessStep } from '../src/types/api'

vi.mock('react-i18next', () => ({ useTranslation: () => ({
    t: (key: string, values?: { count?: number }) => `${key}${values?.count === undefined ? '' : `:${values.count}`}`,
}) }))
vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }), formatShortDate: (value: string) => value,
}))

function period(start = '2026-06-01', end = '2026-06-30'): ReadinessPeriod {
    return { period: { start, end, interval: 'monthly', source: 'calendar', ended: true }, steps: [], next_action: 'none' }
}
function alert(type: AttentionItem['type'], id = type): AttentionItem {
    return { id, type, invoice_id: 'invoice-1', invoice_number: 'INV-1', label: 'DO NOT RENDER',
        period: { start: '2026-06-01', end: '2026-06-30' },
        link: '/billing/invoices?period_start=2026-06-01&period_end=2026-06-30' }
}
const cleanup: (() => void)[] = []
let savedLang = ''
beforeEach(() => {
    savedLang = document.documentElement.lang
    document.documentElement.lang = 'de-CH'
})
afterEach(() => {
    cleanup.splice(0).forEach((fn) => fn())
    document.documentElement.lang = savedLang
})
function render(entry: Parameters<typeof BillingPeriodCard>[0]['entry'], readOnly = false) {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    act(() => root.render(createElement(MemoryRouter, null, createElement(BillingPeriodCard, { entry, readOnly }))))
    cleanup.push(() => { act(() => root.unmount()); container.remove() })
    return container
}

describe('Overview period cards', () => {
    it('keeps the period link for viewers without offering to generate invoices', () => {
        const readiness = period()
        const link = '/billing/invoices?period_start=2026-06-01&period_end=2026-06-30'
        readiness.next_action = 'generate'
        readiness.steps = [{ key: 'generated', status: 'todo', count: 0, total: 2, link }]
        const card = render({ period: readiness.period, readiness, alerts: [] }, true)
        expect(card.querySelector('a.button')?.getAttribute('href')).toBe(link)
        expect(card.querySelector('a.button')?.textContent).toBe('pages.billingPeriods.openInvoices')
        expect(card.textContent).not.toContain('nextActionLabels.generate')
    })

    it('leads to an invoice whose email may have arrived', () => {
        const card = render({ period: period().period, alerts: [alert('email_unconfirmed')] })
        expect(card.querySelector('.overview-period-caution')?.textContent).toBe('pages.overview.cards.unconfirmed:1')
        expect(card.textContent).toContain('pages.dashboard.attention.text.emailUnconfirmed')
        expect(card.textContent).not.toContain('DO NOT RENDER')
        expect(card.textContent).toContain('pages.overview.cards.reviewDelivery')
    })

    it.each([
        { role: 'viewer', readOnly: true, pendingAction: 'pages.billingPeriods.openInvoices' },
        { role: 'writer', readOnly: false, pendingAction: 'pages.dashboard.cockpit.nextActionLabels.send' },
    ])('offers delivery review to a $role when no other invoice awaits sending', ({ readOnly, pendingAction }) => {
        const readiness = period()
        readiness.next_action = 'send'
        const delivery = alert('email_unconfirmed')
        readiness.steps = [{ key: 'sent', status: 'todo', count: 0, total: 1, unconfirmed: 1, link: delivery.link }]
        const entry = { period: readiness.period, readiness, alerts: [delivery] }
        const card = render(entry, readOnly)
        expect(card.querySelector('a.button')?.textContent).toBe('pages.overview.cards.reviewDelivery')
        expect(card.querySelector('a.button')?.getAttribute('href')).toBe(delivery.link)
        expect(card.textContent).toContain('pages.overview.cards.unconfirmed:1')
        expect(card.textContent).not.toContain('nextActionLabels.send')

        // Only writers get a send prompt when another invoice awaits sending.
        readiness.steps[0].count = 1
        readiness.steps[0].total = 2
        expect(render(entry, readOnly).querySelector('a.button')?.textContent).toBe(pendingAction)
    })

    it('links to imports first and keeps the missing reference visible', () => {
        const readiness = period()
        readiness.steps = [{
            key: 'tariffs', status: 'warn', count: 1, total: 30, link: '/metering/imports',
            detail_data: { price_issues: ['premium_reading_resolution', 'quarterly_rmp_missing'], missing_feed_in_bands: 'Export',
                ranges: [{ from: '2026-06-18', to: '2026-06-18' }] },
        }]
        readiness.next_action = 'fix_tariffs'
        const card = render({ period: readiness.period, readiness, alerts: [] })
        expect(card.querySelector('a[href="/metering/imports"]')?.textContent).toContain('pages.invoices.messages.importReadings')
        expect(card.textContent).toContain('priceIssues.premium_reading_resolution')
        expect(card.textContent).toContain('priceIssues.quarterly_rmp_missing')
        expect(card.textContent).toContain('missingFeedInBands')
        const details = card.querySelector('details')!
        expect(details.querySelector('strong')?.textContent).toBe('pages.dashboard.cockpit.stepLabels.tariffs')
        expect(details.textContent).toContain('2026-06-18')
    })

    it.each<[NonNullable<ReadinessStep['detail_data']>, string]>([
        [{ price_issues: ['quarterly_rmp_missing'] }, 'pages.dashboard.cockpit.stepDetails.priceIssues.quarterly_rmp_missing'],
        [{ premium_overlap: { tariff_name: 'Premium', other_name: 'Export', overlap_from: '2026-06-01' } },
            'pages.dashboard.cockpit.stepDetails.premiumBaseOverlap'],
        [{ missing_feed_in_bands: 'Export' }, 'pages.dashboard.cockpit.stepDetails.missingFeedInBands'],
    ])('keeps the specific tariff reason without a total or ranges for %o', (detail_data, message) => {
        const readiness = period()
        readiness.next_action = 'fix_tariffs'
        readiness.steps = [{ key: 'tariffs', status: 'warn', count: 1, detail_data, link: '/tariffs' }]
        const card = render({ period: readiness.period, readiness, alerts: [] })
        expect(card.querySelector('.overview-period-lead')?.textContent).toBe(message)
        expect(card.querySelector('a[href="/tariffs"]')).not.toBeNull()
    })

    it.each(['primary', 'secondary'])('describes a %s tariff overlap to viewers without asking for edits', (position) => {
        const readiness = period()
        readiness.next_action = position === 'primary' ? 'fix_tariffs' : 'fix_metering'
        readiness.steps = [{
            key: 'tariffs', status: 'warn', count: 1, link: '/tariffs',
            detail_data: { premium_overlap: { tariff_name: 'Premium', other_name: 'Export', overlap_from: '2026-06-01' } },
        }]
        if (position === 'secondary') readiness.steps.unshift({ key: 'metering', status: 'warn', count: 1, link: '/metering/quality' })
        const card = render({ period: readiness.period, readiness, alerts: [] }, true)
        expect(card.textContent).toContain('pages.dashboard.cockpit.stepDetails.premiumBaseOverlap')
        expect(card.textContent).not.toContain('pages.invoices.messages.premiumBaseOverlap')
        expect(card.querySelector('a[href="/tariffs"]')).not.toBeNull()
    })

    it('keeps summary actions above their details and links the remaining step once', () => {
        const readiness = period()
        const quality = '/metering/quality?period_start=2026-06-01&period_end=2026-06-30'
        const invoices = '/billing/invoices?period_start=2026-06-01&period_end=2026-06-30'
        readiness.next_action = 'fix_metering'
        readiness.steps = [
            { key: 'metering', status: 'warn', count: 1, link: quality, detail: 'DO NOT RENDER', detail_data: {
                missing_days: 2, partial_days: 1,
                meters: [{ meter_id: 'CH-1', missing_days: 2, partial_days: 1, from: '2026-06-02', to: '2026-06-28' }],
            } },
            { key: 'tariffs', status: 'warn', count: 3, total: 30, link: '/tariffs',
                detail_data: { ranges: [{ from: '2026-06-04', to: '2026-06-06' }] } },
            { key: 'generated', status: 'todo', count: 2, total: 3, link: invoices,
                detail_data: { missing: 1, missing_participants: ['Robin Meier'] } },
        ]
        const card = render(groupPeriodCards([readiness], []).open[0])
        const details = card.querySelector('details')!
        expect(details.open).toBe(false)
        expect(card.querySelector('.overview-period-work')?.textContent).not.toMatch(/CH-1|2026-06-04|Robin|DO NOT RENDER/)
        expect(card.querySelector('.overview-period-card > a')?.getAttribute('href')).toBe(quality)
        expect(card.querySelector('.overview-period-warning a')?.getAttribute('href')).toBe('/tariffs')
        act(() => details.querySelector('summary')!.click())
        const rows = [...details.querySelectorAll('.overview-step-breakdown li')].map(row => row.textContent)
        expect(rows).toEqual([expect.stringContaining('CH-1'), '2026-06-04 – 2026-06-06', 'Robin Meier'])
        expect(rows[0]).toContain('meteringDataQuality.missingDays:2, meteringDataQuality.partialDays:1')
        expect([...details.querySelectorAll('a')].map(link => link.getAttribute('href'))).toEqual([invoices])
        expect(details.querySelector('a')?.getAttribute('aria-describedby')).toBe(card.querySelector('.overview-period-range')?.id)
    })

    it('shows a single missing day once and keeps the overflow for each list', () => {
        const readiness = period()
        readiness.next_action = 'fix_metering'
        readiness.steps = [
            { key: 'metering', status: 'warn', count: 3, detail_data: { missing_days: 7, more_meters: 2,
                meters: [{ meter_id: 'CH-2', missing_days: 1, partial_days: 0, from: '2026-06-17', to: '2026-06-17' }] } },
            { key: 'tariffs', status: 'warn', count: 2, total: 30, detail_data: { price_issues: ['dynamic_price_gap'],
                ranges: [{ from: '2026-06-20', to: '2026-06-20' }], more_ranges: 1 } },
            { key: 'generated', status: 'todo', count: 0, total: 5, detail_data: {
                missing: 5, missing_participants: ['Robin Meier', 'Robin Meier'], more_missing: 3,
            } },
        ]
        const card = render(groupPeriodCards([readiness], []).open[0])
        const [meters, tariffs, generated] = card.querySelectorAll('.overview-period-pending > li')
        expect(meters.textContent).toContain('missingDays:1')
        expect(meters.textContent?.match(/2026-06-17/g)).toHaveLength(1)
        expect(meters.textContent).toContain('moreMeters:2')
        expect(tariffs.querySelector('li')?.textContent).toBe('2026-06-20')
        expect(tariffs.textContent).toContain('moreRanges:1')
        expect([...generated.querySelectorAll('li')].map(row => row.textContent)).toEqual(['Robin Meier', 'Robin Meier'])
        expect(generated.textContent).toContain('moreParticipants:3')
    })

    it('shows names for the primary action and omits empty or resolved details', () => {
        const readiness = period()
        readiness.next_action = 'generate'
        readiness.steps = [
            { key: 'generated', status: 'todo', count: 0, link: '/billing/invoices',
                detail_data: { missing_participants: ['Mia Meier'] } },
            { key: 'tariffs', status: 'ok', count: 0, detail_data: { ranges: [{ from: '2026-06-10', to: '2026-06-12' }] } },
        ]
        const entry = groupPeriodCards([readiness], []).open[0]
        const card = render(entry)
        expect(card.querySelector('.overview-period-lead')?.textContent).toBe('pages.overview.cards.missingInvoices')
        expect(card.querySelector('.overview-period-pending')?.textContent).toContain('Mia Meier')
        expect(card.querySelectorAll('a')).toHaveLength(1)
        expect(card.textContent).not.toContain('2026-06-10')
        readiness.steps[0].detail_data = { missing_participants: ['  '], more_missing: 0 }
        expect(render(entry).querySelector('.overview-period-pending')).toBeNull()
    })

    it('keeps supplied overflow without inventing totals or empty lists', () => {
        const readiness = period()
        readiness.next_action = 'fix_metering'
        readiness.steps = [
            { key: 'metering', status: 'warn', count: 2, detail_data: { more_meters: 2 } },
            { key: 'tariffs', status: 'warn', count: 1, detail_data: { ranges: [], more_ranges: 0 } },
        ]
        const card = render(groupPeriodCards([readiness], []).open[0])
        expect(card.querySelector('.overview-period-lead')?.textContent).toBe('pages.dashboard.cockpit.stepDetails.meteringWarn:2')
        expect(card.querySelector('.overview-period-warning')?.textContent).toBe('pages.dashboard.cockpit.stepLabels.tariffs')
        expect(card.querySelector('.overview-period-pending')?.textContent).toContain('moreMeters:2')
        expect(card.querySelector('.overview-step-breakdown')).toBeNull()
        expect(card.textContent).not.toContain('moreRanges')
    })

    it.each<[ReadinessStep['key'], ReadinessStep['status'], string, ReadinessPeriod['next_action']]>([
        ['data_corrections', 'warn', 'caution', 'review_data_corrections'],
        ['metering', 'warn', 'caution', 'fix_metering'],
        ['charges', 'todo', 'caution', 'generate'],
        ['charges', 'warn', 'caution', 'generate'],
        ['assignments', 'warn', 'issue', 'fix_assignments'],
        ['tariffs', 'warn', 'issue', 'fix_tariffs'],
        ['tariffs', 'todo', 'issue', 'fix_tariffs'],
        ['generation_conflicts', 'warn', 'issue', 'review_generation_conflicts'],
    ])('applies severity to primary and non-primary %s steps (%s)', (key, status, tone, action) => {
        const readiness = period()
        const step: ReadinessStep = { key, status, count: 2, link: '/fix' }
        if (key === 'charges' && status === 'warn') step.detail_data = { unbilled_charges: ['Porto'] }
        readiness.steps = [step]
        readiness.next_action = action
        const primary = render({ period: readiness.period, readiness, alerts: [] })
        expect(primary.querySelector(`.overview-period-lead.overview-period-${tone}`)).not.toBeNull()
        expect(primary.querySelector('.overview-period-card > a')?.classList.contains(
            status === 'warn' ? 'button-secondary' : 'button-primary',
        )).toBe(true)
        readiness.next_action = 'none'
        const secondary = render({ period: readiness.period, readiness, alerts: [] })
        expect(secondary.querySelector(status === 'warn'
            ? `.overview-period-warning.overview-period-${tone} a[href="/fix"]`
            : `.overview-period-pending .overview-period-${tone}`)).not.toBeNull()
    })

    it.each<[ReadinessStep['key'], ReadinessPeriod['next_action']]>([
        ['generated', 'generate'],
        ['approved', 'approve'],
        ['sent', 'send'],
        ['paid', 'track_payments'],
    ])('leaves the routine %s step neutral as the primary action', (key, action) => {
        const readiness = period()
        readiness.steps = [{ key, status: 'todo', count: 1, total: 2, link: '/billing/invoices' }]
        readiness.next_action = action
        const container = render({ period: readiness.period, readiness, alerts: [] })
        expect(container.querySelector('.overview-period-lead')).not.toBeNull()
        expect(container.querySelector('.overview-period-issue, .overview-period-caution')).toBeNull()
        expect(container.querySelector('.overview-period-card > a')?.classList.contains('button-primary')).toBe(true)
    })

    it.each<[ReadinessStep['key'], ReadinessStep['status']]>([
        ['generated', 'todo'],
        ['approved', 'todo'],
        ['sent', 'todo'],
        ['paid', 'todo'],
        ['approved', 'done'],
        ['metering', 'ok'],
        ['tariffs', 'ok'],
        ['charges', 'done'],
    ])('leaves the routine or resolved %s step (%s) neutral in the disclosure', (key, status) => {
        const readiness = period()
        readiness.steps = [{ key, status, count: 1, total: 2 }]
        readiness.next_action = 'none'
        const container = render({ period: readiness.period, readiness, alerts: [] })
        expect(container.textContent).toContain(`pages.dashboard.cockpit.stepLabels.${key}`)
        expect(container.querySelector('.overview-period-issue, .overview-period-caution')).toBeNull()
    })

    it('merges alerts by both dates and restores historical periods absent from readiness', () => {
        const quarter = period('2026-06-01', '2026-08-31')
        const result = groupPeriodCards([quarter], [alert('invoice_overdue')])
        expect(result.open).toHaveLength(1)
        expect(result.open[0].period.end).toBe('2026-06-30')
        expect(result.completed[0].period.end).toBe('2026-08-31')
    })

    it('promotes an otherwise completed period when it has an alert', () => {
        const result = groupPeriodCards([period()], [alert('email_failed')])
        expect(result.open).toHaveLength(1)
        expect(result.completed).toHaveLength(0)
    })

    it('sorts open work oldest first without mutating query data', () => {
        const older = period(), newer = period('2026-08-01', '2026-08-31')
        older.steps = newer.steps = [{ key: 'approved', status: 'todo', count: 12 }]
        const input = [newer, older]
        expect(groupPeriodCards(input, []).open.map((entry) => entry.period.start)).toEqual(['2026-06-01', '2026-08-01'])
        expect(input[0]).toBe(newer)
    })

    it('does not turn running-period readiness warnings into work', () => {
        const current = period()
        current.period.ended = false
        current.steps = [{ key: 'metering', status: 'warn', count: 2, link: '/metering/quality' }]
        current.next_action = 'fix_metering'
        const result = groupPeriodCards([current], [])
        expect(result.open).toHaveLength(0)
        expect(result.current).toHaveLength(1)
        expect(primaryPeriodStep(result.current[0])).toBeUndefined()
    })

    it('takes the stale-charges step as the primary one when generation itself is done', () => {
        const stale = period()
        stale.steps = [
            { key: 'generated', status: 'done', count: 3, total: 3 },
            { key: 'charges', status: 'todo', count: 1, detail_data: { stale_drafts: 1 } },
        ]
        stale.next_action = 'generate'
        expect(primaryPeriodStep(groupPeriodCards([stale], []).open[0])?.key).toBe('charges')
    })

    it('keeps real invoice alerts visible on a running period without exposing readiness actions', () => {
        const current = period()
        current.period.ended = false
        current.steps = [
            { key: 'metering', status: 'warn', count: 2, link: '/metering/quality', detail_data: { more_meters: 2 } },
            { key: 'generated', status: 'todo', count: 0, total: 1, detail_data: { missing_participants: ['Mia Meier'] } },
        ]
        current.next_action = 'fix_metering'
        const result = groupPeriodCards([current], [alert('email_failed')])
        const container = render(result.open[0])
        expect(result.current).toHaveLength(0)
        expect(container.querySelector('a[href="/metering/quality"]')).toBeNull()
        expect(container.textContent).not.toMatch(/moreMeters|Mia Meier/)
        expect(container.textContent).toContain('pages.overview.cards.failed:1')
    })

    it('retains periodless and participant notices independently of readiness', () => {
        const participant = alert('participant_validity')
        const periodless = { ...alert('invoice_overdue'), period: null }
        const result = groupPeriodCards([], [participant, periodless, alert('email_failed')])
        expect(result.community).toEqual([participant, periodless])
        expect(result.open).toHaveLength(1)
    })

    it('renders one invoice detail row for two issues, with both summaries visible and no English API fallback', () => {
        const entry = groupPeriodCards([period()], [alert('invoice_overdue'), alert('email_failed')]).open[0]
        const container = render(entry)
        expect(container.querySelectorAll('details li')).toHaveLength(1)
        expect(container.querySelector('.overview-period-work')?.textContent).toContain('pages.overview.cards.overdue:1')
        expect(container.querySelector('.overview-period-work')?.textContent).toContain('pages.overview.cards.failed:1')
        expect(container.querySelector('.overview-period-caution')?.textContent).toContain('pages.overview.cards.overdue:1')
        expect(container.querySelector('.overview-period-issue')?.textContent).toContain('pages.overview.cards.failed:1')
        expect(container.querySelectorAll('.overview-period-pending .muted')).toHaveLength(2)
        expect(container.querySelector('.overview-period-card > a')?.classList.contains('button-secondary')).toBe(true)
        expect(container.textContent).not.toContain('DO NOT RENDER')
        expect(container.textContent).toContain('Juni')
        expect(container.textContent).not.toContain('→')
        expect(container.querySelector('details')?.open).toBe(false)
    })

    it.each([1, 6])('pluralizes the missing-invoice prompt by the billable population (%i)', (total) => {
        const readiness = period()
        readiness.next_action = 'generate'
        readiness.steps = [{ key: 'generated', status: 'todo', count: total - 1, total, link: '/billing/invoices' }]
        const container = render({ period: readiness.period, readiness, alerts: [] })
        expect(container.textContent).toContain(`stepDetails.generatedTodo:${total}`)
    })

    it('distinguishes missing and partial days when metering is the next action', () => {
        const readiness = period()
        readiness.next_action = 'fix_metering'
        readiness.steps = [{
            key: 'metering', status: 'warn', count: 1, link: '/metering/quality',
            detail_data: { missing_days: 2, partial_days: 3 },
        }]
        const card = render({ period: readiness.period, readiness, alerts: [] })
        expect(card.querySelector('.overview-period-lead')?.textContent).toContain(
            'stepDetails.meteringWarn:1 · meteringDataQuality.missingDays:2, meteringDataQuality.partialDays:3',
        )
        expect(card.querySelector('a[href="/metering/quality"]')).not.toBeNull()
    })

    it('uses the backend-selected next action, not a different open step, and keeps other warnings visible', () => {
        const readiness = period()
        readiness.next_action = 'review_generation_conflicts'
        readiness.steps = [
            { key: 'metering', status: 'warn', count: 2, link: '/metering/quality' },
            { key: 'generation_conflicts', status: 'warn', count: 1, link: '/billing/invoices?period_start=2026-06-01&period_end=2026-06-30' },
            { key: 'approved', status: 'done', count: 0, link: '/unavailable' },
        ]
        const container = render(groupPeriodCards([readiness], []).open[0])
        expect(container.querySelector('.overview-period-card > a')?.textContent).toBe('pages.dashboard.cockpit.nextActionLabels.review_generation_conflicts')
        expect(container.querySelector('.overview-period-warning a')?.getAttribute('href')).toBe('/metering/quality')
        expect(container.querySelector('.overview-period-lead.overview-period-issue')?.textContent).toContain('stepDetails.conflictsWarn')
        const warning = container.querySelector('a[href="/metering/quality"]')!
        expect(warning.textContent).toContain('stepDetails.meteringWarn')
        expect(warning.closest('p')?.classList.contains('overview-period-caution')).toBe(true)
        expect(container.querySelector('a[href="/unavailable"]')).toBeNull()
    })

    it('keeps pending links and completed checks in independent disclosures', () => {
        const readiness = period()
        readiness.next_action = 'generate'
        const invoicesLink = '/billing/invoices?period_start=2026-06-01&period_end=2026-06-30'
        readiness.steps = [
            { key: 'generated', status: 'todo', count: 0, total: 1, link: invoicesLink },
            { key: 'sent', status: 'todo', count: 1, link: invoicesLink },
            { key: 'paid', status: 'todo', count: 3, total: 3, link: invoicesLink },
            { key: 'tariffs', status: 'ok', count: 0 },
            { key: 'assignments', status: 'done', count: 0 },
        ]
        const container = render(groupPeriodCards([readiness], []).open[0])
        const linkedSteps = [...container.querySelectorAll<HTMLAnchorElement>('.overview-period-pending a')]
        expect(linkedSteps.map((link) => link.textContent)).toEqual([
            'pages.dashboard.cockpit.stepLabels.sent',
            'pages.dashboard.cockpit.stepLabels.paid',
        ])
        expect(linkedSteps.every((link) => link.getAttribute('href') === invoicesLink)).toBe(true)
        const rangeId = container.querySelector('.overview-period-range')!.id
        expect(linkedSteps.every((link) => link.getAttribute('aria-describedby') === rangeId)).toBe(true)
        expect(container.querySelectorAll('.overview-period-verified li')).toHaveLength(2)
        const pending = container.querySelector<HTMLDetailsElement>('details:not(.overview-period-verified)')!
        const verified = container.querySelector<HTMLDetailsElement>('.overview-period-verified')!
        expect(pending.querySelector('summary')?.textContent).toBe('pages.overview.cards.details')
        expect(verified.querySelector('summary')?.textContent).toBe('pages.overview.cards.verified')
        expect(pending.parentElement).toBe(verified.parentElement)
        expect(pending.textContent).not.toContain('pages.dashboard.cockpit.stepLabels.tariffs')
        expect(verified.textContent).not.toContain('pages.dashboard.cockpit.stepLabels.sent')
        expect(pending.open).toBe(false)
        expect(verified.open).toBe(false)
        act(() => verified.querySelector('summary')!.click())
        expect(verified.open).toBe(true)
        expect(pending.open).toBe(false)
        act(() => pending.querySelector('summary')!.click())
        expect(pending.open).toBe(true)
        expect(verified.open).toBe(true)
    })

    it('does not double-count delivery failures reported by readiness and attention', () => {
        const readiness = period()
        readiness.next_action = 'send'
        readiness.steps = [{ key: 'sent', status: 'todo', count: 0, failed: 1, link: '/billing/invoices' }]
        const container = render(groupPeriodCards([readiness], [alert('email_failed')]).open[0])
        expect(container.querySelector('.overview-period-work')?.textContent).toBe('pages.overview.cards.failed:1')
        expect(container.querySelector('.overview-period-card > a')?.textContent).toBe('pages.dashboard.cockpit.nextActionLabels.send')
    })

    it('keeps the unsent count alongside a separate delivery failure count', () => {
        const readiness = period()
        readiness.next_action = 'send'
        readiness.steps = [{ key: 'sent', status: 'todo', count: 3, failed: 1, link: '/billing/invoices' }]
        const container = render(groupPeriodCards([readiness], []).open[0])
        expect([...container.querySelectorAll('.overview-period-lead')].map((p) => p.textContent)).toEqual([
            'pages.dashboard.cockpit.stepDetails.sentTodo:3',
            'pages.overview.cards.failed:1',
        ])
    })

    it('shows collapsed completed checks without pending details and omits zero-count charges', () => {
        const readiness = period()
        readiness.next_action = 'generate'
        readiness.steps = [
            { key: 'generated', status: 'todo', count: 1, link: '/billing/invoices' },
            { key: 'metering', status: 'ok', count: 1 },
            { key: 'charges', status: 'ok', count: 0 },
        ]
        const container = render(groupPeriodCards([readiness], []).open[0])
        const verified = container.querySelector<HTMLDetailsElement>('.overview-period-verified')
        expect(verified?.querySelectorAll('li')).toHaveLength(1)
        expect(verified?.open).toBe(false)
        expect(verified?.querySelector('summary')?.textContent).toBe('pages.overview.cards.verified')
        expect(container.querySelectorAll('details')).toHaveLength(1)
        act(() => verified?.querySelector('summary')?.click())
        expect(verified?.open).toBe(true)
        expect(verified?.textContent).toContain('pages.dashboard.cockpit.stepLabels.metering')
    })

    it('retains every completed check when no primary or pending work remains', () => {
        const readiness = period()
        readiness.steps = [
            { key: 'generated', status: 'done', count: 1, total: 1 },
            { key: 'charges', status: 'done', count: 2 },
        ]
        const entry = groupPeriodCards([readiness], []).completed[0]
        expect(primaryPeriodStep(entry)).toBeUndefined()
        const container = render(entry)
        const verified = container.querySelector<HTMLDetailsElement>('.overview-period-verified')!
        expect(verified.open).toBe(false)
        expect(container.querySelectorAll('details')).toHaveLength(1)
        expect([...verified.querySelectorAll('li > span:last-child')].map((item) => item.textContent)).toEqual([
            'pages.dashboard.cockpit.stepLabels.generated',
            'pages.dashboard.cockpit.stepLabels.charges',
        ])
    })

    it('keeps a zero-count charge actionable when a draft needs regeneration', () => {
        const readiness = period()
        readiness.next_action = 'generate'
        readiness.steps = [{ key: 'charges', status: 'todo', count: 0,
            detail_data: { stale_drafts: 1 }, link: '/billing/invoices' }]
        const entry = groupPeriodCards([readiness], []).open[0]
        expect(primaryPeriodStep(entry)?.key).toBe('charges')
        const container = render(entry)
        expect(container.querySelector('.overview-period-card > a')?.getAttribute('href')).toBe('/billing/invoices')
        expect(container.querySelector('.overview-period-card > a')?.textContent).toBe('pages.overview.cards.reviewInvoices')
        expect(container.querySelector('.overview-period-work')?.textContent).toContain('stepDetails.chargesTodo:1')
        expect(container.querySelector('.overview-period-verified')).toBeNull()
    })
})

import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import MockAdapter from 'axios-mock-adapter'
import { QueryClient } from '@tanstack/react-query'
import { afterEach, beforeAll, beforeEach, expect, it } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { GridBalanceLink } from '../src/components/BillingPeriodCard'
import { checkStatement } from '../src/lib/gridBalance'
import type { GridReconciliation } from '../src/types/api'
import { TransferSectionPicker } from '../src/features/zev/TransferSectionPicker'
import { DEFAULT_SECTIONS } from '../src/features/zev/transferSections'
import i18n, { i18nReady } from '../src/i18n'
import { fetchReconciliation, uploadBoundaryReadings } from '../src/lib/api/boundary'
import { api } from '../src/lib/api/client'
import { requestFailureMessage } from '../src/lib/api/errors'
import { invalidateReadingQueries } from '../src/lib/api/invalidateReadingQueries'
import { queryKeys } from '../src/lib/api/queryKeys'

let mock: MockAdapter

beforeAll(async () => { await i18nReady })
beforeEach(() => { mock = new MockAdapter(api) })
afterEach(async () => {
    mock.restore()
    await i18n.changeLanguage('en')
})

it('requests the exact period without recomputing invoice readiness', async () => {
    mock.onGet('/metering/zevs/42/grid-balance/').reply(200, { days: [] })
    await expect(fetchReconciliation('42', '2026-03-01', '2026-03-31')).resolves.toEqual({ days: [] })
    expect(mock.history.get[0].params).toEqual({
        period_start: '2026-03-01', period_end: '2026-03-31',
    })
})

it('isolates diagnostics by community and both dates and refreshes them on reading changes', () => {
    const client = new QueryClient()
    const key = queryKeys.metering.reconciliation
    const march = key('42', '2026-03-01', '2026-03-31')
    const inventory = queryKeys.metering.boundary('42')
    client.setQueryData(march, {})
    client.setQueryData(inventory, {})
    expect(client.getQueryData(key('43', '2026-03-01', '2026-03-31'))).toBeUndefined()
    expect(client.getQueryData(key('42', '2026-03-02', '2026-03-31'))).toBeUndefined()
    expect(client.getQueryData(key('42', '2026-03-01', '2026-03-30'))).toBeUndefined()
    expect(client.getQueryData(queryKeys.metering.boundary('43'))).toBeUndefined()
    invalidateReadingQueries(client)
    expect(client.getQueryState(march)?.isInvalidated).toBe(true)
    expect(client.getQueryState(inventory)?.isInvalidated).toBe(true)
    client.clear()
})

it('refreshes every report and inventory page for the edited community only', async () => {
    const client = new QueryClient()
    const { boundary, reconciliation, gridBalance } = queryKeys.metering
    const edited = [boundary('42'), boundary('42', 2), reconciliation('42', '2026-01-01', '2026-01-31'),
        reconciliation('42', '2026-02-01', '2026-02-28')]
    const unchanged = [boundary('43'), reconciliation('43', '2026-01-01', '2026-01-31'),
        queryKeys.metering.importLogs(), queryKeys.invoices.readinessList('42')]
    for (const key of [...edited, ...unchanged]) client.setQueryData(key, {})
    await client.invalidateQueries({ queryKey: gridBalance('42') })
    for (const key of edited) expect(client.getQueryState(key)?.isInvalidated).toBe(true)
    for (const key of unchanged) expect(client.getQueryState(key)?.isInvalidated).toBe(false)
    client.clear()
})

it('links to periods the check can compare in one request', () => {
    const link = (end: string) => renderToStaticMarkup(createElement(MemoryRouter, null, createElement(GridBalanceLink, {
        period: { start: '2024-01-01', end }, rangeId: 'period',
    })))
    expect(link('2024-12-31')).toContain('/dashboard?tab=grid-balance&amp;period_start=2024-01-01&amp;period_end=2024-12-31')
    expect(link('2025-01-01')).toBe('')
})

it('checks statement totals against the same limits and needs complete internal readings', () => {
    const report = {
        threshold_pct: '2', minimum_kwh: '1', internal: { consumption_kwh: '98.0000', production_kwh: '0.0000' },
    } as GridReconciliation
    for (const invalid of ['', ' ', '-1', '1e2', '3.45678']) expect(checkStatement(report, '1', invalid)).toBeNull()
    expect(checkStatement({ ...report, internal: null }, '10', '0')).toBeNull()
    expect(checkStatement(report, '98', '0')).toMatchObject({ residual_kwh: '0.0000', deviation_pct: '0', warning: false })
    expect(checkStatement(report, '100', '0')).toMatchObject({ residual_kwh: '2.0000', deviation_pct: '2', warning: false })
    expect(checkStatement(report, '100,0001', '0')?.warning).toBe(true)
    const small = { ...report, internal: { consumption_kwh: '9', production_kwh: '0' } }
    expect(checkStatement(small, '10', '0')).toMatchObject({ deviation_pct: '10', warning: false })
    expect(checkStatement(small, '10.0001', '0')?.warning).toBe(true)
    expect(checkStatement(small, '0', '0')).toMatchObject({ deviation_pct: null, warning: true, residual_kwh: '-9.0000' })
})

it('shows grid readings even when there are no ordinary readings', async () => {
    await i18n.changeLanguage('en')
    const picker = (counts: Record<string, number>) => renderToStaticMarkup(createElement(TransferSectionPicker, {
        sections: DEFAULT_SECTIONS.filter(section => section.name === 'readings'),
        selected: ['participants', 'metering_points', 'readings'], onChange: () => {}, counts,
    }))
    const html = picker({ readings: 0, boundary_meters: 2, boundary_readings: 3, boundary_profiles: 1 })
    expect(html).toContain('Internal readings 0 · Grid readings 3')
    expect(html).not.toContain('(0)')
    expect(picker({ readings: 17 })).toContain('(17)')
})

it('sends the preview token only with the confirmed file', async () => {
    mock.onPost('/metering/zevs/42/boundary/').reply(200, { preview_token: 'confirmed' })
    const file = new File(['meter_id'], 'readings.csv')
    const preview = await uploadBoundaryReadings('42', file)
    await uploadBoundaryReadings('42', file, preview.preview_token)
    const [initial, confirmed] = mock.history.post.map(request => request.data as FormData)
    expect(initial.get('file')).toBe(file)
    expect(initial.has('preview_token')).toBe(false)
    expect(confirmed.get('file')).toBe(file)
    expect(confirmed.get('preview_token')).toBe('confirmed')
})

it('directs header errors to the CSV example', async () => {
    await i18n.changeLanguage('en')
    const data = { code: 'boundary_format', params: { row: 1 }, detail: 'Expected five columns.' }
    const error = { isAxiosError: true, response: { data } }
    expect(requestFailureMessage(error, i18n.t)).toBe('The CSV does not match the format shown.')
})

it.each([['de', 'Zeile 17'], ['en', 'row 17'], ['fr', 'ligne 17'], ['it', 'riga 17']])(
    'shows the offending CSV row in %s', async (language, row) => {
        await i18n.changeLanguage(language)
        const data = { code: 'boundary_format', params: { row: 17 }, detail: 'Invalid grid CSV.' }
        const error = { isAxiosError: true, response: { data } }
        expect(requestFailureMessage(error, i18n.t)).toContain(row)
    },
)

it.each(['en', 'de', 'fr', 'it'])('translates grid errors and distinguishes one withdrawal in %s', async language => {
    await i18n.changeLanguage(language)
    const codes = {
        boundary_reset_profile: 'resetProfile', boundary_history: 'historyError',
        boundary_limit: 'limit', boundary_conflict: 'conflict',
        boundary_profile: 'profileError', boundary_stale: 'stale',
        boundary_withdrawal: 'withdrawError', boundary_period: 'periodError',
    }
    for (const [code, key] of Object.entries(codes)) {
        const error = { isAxiosError: true, response: { data: { code, detail: 'Fallback' } } }
        const message = i18n.getResource(language, 'translation', `pages.gridBalance.${key}`)
        expect(message).toBeTruthy()
        expect(requestFailureMessage(error, i18n.t)).toBe(message)
    }
    const label = (count: number) => i18n.t('pages.gridBalance.withdrawMessage', { count, file: 'a.csv', meter: 'GRID' })
    expect(label(1)).not.toBe(label(2).replace('2', '1'))
})

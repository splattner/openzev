import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import i18n from '../src/i18n'
import { BillingPeriodCard } from '../src/components/BillingPeriodCard'
import type { PeriodCardEntry } from '../src/features/overview/periodCards'

vi.mock('../src/lib/appSettings', async importOriginal => ({
    ...await importOriginal<typeof import('../src/lib/appSettings')>(),
    useAppSettings: () => ({ settings: { date_format_short: 'dd/MM/yyyy' } }),
}))

const period = { start: '2026-06-01', end: '2026-06-30', interval: 'monthly', source: 'calendar', ended: true } as const
const entry: PeriodCardEntry = {
    period,
    readiness: {
        period, next_action: 'fix_metering',
        steps: [
            { key: 'metering', status: 'warn', count: 1, detail_data: { missing_days: 2, meters: [
                { meter_id: 'CH-1', missing_days: 2, partial_days: 0, from: '2026-06-02', to: '2026-06-28' },
            ] } },
            { key: 'tariffs', status: 'warn', count: 3, total: 30,
                detail_data: { ranges: [{ from: '2026-06-04', to: '2026-06-06' }] } },
        ],
    },
    alerts: [],
}

const savedLanguage = i18n.language
afterEach(async () => {
    await act(() => i18n.changeLanguage(savedLanguage))
    localStorage.removeItem('openzev.language')
})

describe('date labels on a language switch', () => {
    it('re-label a mounted component without remounting it', async () => {
        await act(() => i18n.changeLanguage('de'))
        const container = document.createElement('div')
        document.body.append(container)
        const root = createRoot(container)
        act(() => root.render(createElement(MemoryRouter, null, createElement(BillingPeriodCard, { entry }))))
        const heading = container.querySelector('h3')
        expect(heading?.textContent).toBe('Juni 2026')
        const details = container.querySelector('details')!
        act(() => details.querySelector('summary')!.click())
        expect(container.querySelector('.overview-period-lead')?.textContent).toBe('1 Messpunkt mit Lücken · 2 fehlende Tage')
        const meter = () => [...details.querySelectorAll('.overview-meter > span')].map(field => field.textContent)
        expect(meter()).toEqual(['CH-1', '2 fehlende Tage', 'Erster Tag mit Lücken 02/06/2026', 'Letzter Tag mit Lücken 28/06/2026'])
        expect(details.textContent).toContain('04/06/2026 – 06/06/2026')

        await act(() => i18n.changeLanguage('fr'))
        expect(container.querySelector('h3')).toBe(heading)
        expect(heading?.textContent).toBe('Juin 2026')
        expect(details.open).toBe(true)
        expect(meter()).toEqual(['CH-1', '2 jours manquants', 'Premier jour avec des lacunes : 02/06/2026', 'Dernier jour avec des lacunes : 28/06/2026'])

        act(() => root.unmount())
        container.remove()
    })
})

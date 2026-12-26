import { act, createElement } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AdminInvoicesContent } from '../src/pages/AdminInvoicesPage'
import { queryKeys } from '../src/lib/api/queryKeys'
import type { Invoice } from '../src/types/api'
import { renderWithProviders, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (key: string) => key }),
}))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/appSettings', async (importOriginal) => ({
    ...await importOriginal<typeof import('../src/lib/appSettings')>(),
    useAppSettings: () => ({ settings: {}, isLoading: false }),
    formatShortDate: (value: string) => value,
}))
const api = vi.hoisted(() => ({ fetchInvoices: vi.fn(), deleteInvoice: vi.fn() }))
vi.mock('../src/lib/api/invoices', async (importOriginal) => ({
    ...await importOriginal<typeof import('../src/lib/api/invoices')>(),
    ...api,
}))

const invoice = {
    id: '1', zev: '42', zev_name: 'Demo', invoice_number: 'INV-1', participant_name: 'Anna',
    period_start: '2026-09-01', period_end: '2026-09-30', status: 'sent', total_chf: '10.00',
} as Invoice

const cleanups: Array<() => void> = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))
beforeEach(() => vi.clearAllMocks())

describe('Admin invoices', () => {
    it('says the invoices could not be loaded, and lists them after a retry', async () => {
        api.fetchInvoices.mockRejectedValueOnce(new Error('offline')).mockResolvedValue([invoice])
        const { container } = await renderWithProviders(createElement(AdminInvoicesContent), cleanups)
        await waitForCondition(() => container.querySelector('[role="alert"]') !== null, 'the load error')

        const alert = container.querySelector<HTMLElement>('[role="alert"]')!
        expect(alert.textContent).toContain('adminInvoices.loadError')
        expect(container.textContent).not.toContain('adminInvoices.empty')

        await act(async () => alert.querySelector('button')!.click())
        await waitForCondition(() => container.textContent!.includes('INV-1'), 'the invoice after retry')
        expect(container.querySelector('[role="alert"]')).toBeNull()
    })

    it('finds invoices by every term, across columns and without accents', async () => {
        api.fetchInvoices.mockResolvedValue([invoice, { ...invoice, id: '2', invoice_number: 'INV-2', participant_name: 'René Zürcher' }])
        const { container } = await renderWithProviders(createElement(AdminInvoicesContent), cleanups)
        await waitForCondition(() => container.textContent!.includes('INV-2'), 'the invoices')

        await act(async () => setInputValue(container.querySelector('input')!, 'zurcher demo'))
        expect(container.textContent).toContain('INV-2')
        expect(container.textContent).not.toContain('INV-1')
    })

    it('keeps the listed invoices when a refresh fails, and says so', async () => {
        api.fetchInvoices.mockResolvedValueOnce([invoice]).mockRejectedValue(new Error('offline'))
        const { container, client } = await renderWithProviders(createElement(AdminInvoicesContent), cleanups)
        await waitForCondition(() => container.textContent!.includes('INV-1'), 'the invoice')

        await act(async () => { await client.refetchQueries({ queryKey: queryKeys.invoices.list() }) })
        await waitForCondition(() => container.textContent!.includes('common.refreshError'), 'the refresh warning')
        expect(container.textContent).toContain('INV-1')
        expect(container.querySelector('[role="alert"]')).toBeNull()
    })
})

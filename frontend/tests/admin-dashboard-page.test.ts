import { act, createElement } from 'react'
import { afterEach, expect, it, vi } from 'vitest'
import { fetchDashboardStats } from '../src/lib/api/invoices'
import { AdminDashboardPage } from '../src/pages/AdminDashboardPage'
import type { DashboardStats } from '../src/types/api'
import { renderWithProviders } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/api/invoices', () => ({ fetchDashboardStats: vi.fn() }))

const stats: DashboardStats = {
    zevs: { total: 2 },
    participants: { total: 10 },
    invoices: { draft: 1, approved: 0, sent: 0, paid: 2, cancelled: 1, total_revenue: 100 },
    emails: { total: 3, sent: 2, pending: 0, failed: 1, unknown: 0 },
    recent_invoices: [],
}

const cleanups: Array<() => void> = []
afterEach(() => {
    cleanups.splice(0).forEach(cleanup => cleanup())
    vi.useRealTimers()
    vi.resetAllMocks()
})

async function mount(data = stats) {
    vi.mocked(fetchDashboardStats).mockResolvedValueOnce(data)
    const { container } = await renderWithProviders(createElement(AdminDashboardPage, { embedded: true }), cleanups)
    await waitForCondition(() => container.querySelector('dl') !== null, 'invoice breakdown')
    return container
}

function widths(container: HTMLElement) {
    return Array.from(container.querySelectorAll<HTMLElement>('dd [aria-hidden="true"] > span'), bar => bar.style.width)
}

it('includes cancelled invoices in the shares and links to both platform views', async () => {
    const page = await mount()
    expect(Array.from(page.querySelectorAll('dt'), term => term.textContent)).toEqual([
        'invoice.status.draft', 'invoice.status.approved', 'invoice.status.sent', 'invoice.status.paid', 'invoice.status.cancelled',
    ])
    expect(Array.from(page.querySelectorAll('dd'), count => count.textContent)).toEqual(['1', '0', '0', '2', '1'])
    expect(widths(page)).toEqual(['25%', '0%', '0%', '50%', '25%'])
    expect(page.querySelector('a[href="/admin/invoices"]')?.textContent).toBe('nav.adminInvoices')
    expect(page.querySelector('a[href="/admin/health"]')?.textContent).toBe('pages.adminOverview.tabs.health')
    expect(page.textContent).not.toContain('pages.invoices.emailLogs.status.unknown')
})

it('counts unknown deliveries separately from pending and failed emails', async () => {
    const page = await mount({ ...stats, emails: { ...stats.emails, total: 7, unknown: 4 } })
    const card = page.querySelector('.admin-email-counts .stat-card--warning')
    expect(card?.querySelector('.stat-label')?.textContent).toBe('pages.invoices.emailLogs.status.unknown')
    expect(card?.querySelector('.stat-value')?.textContent).toBe('4')
})

it('shows five empty bars when there are no invoices', async () => {
    const page = await mount({
        ...stats,
        invoices: { draft: 0, approved: 0, sent: 0, paid: 0, cancelled: 0, total_revenue: 0 },
    })
    expect(widths(page)).toEqual(['0%', '0%', '0%', '0%', '0%'])
})

it('keeps the last counts and offers retry when the 30-second poll fails', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    const page = await mount()
    vi.mocked(fetchDashboardStats).mockRejectedValueOnce(new Error('offline'))
    await act(async () => { await vi.advanceTimersByTimeAsync(30_000) })
    await waitForCondition(() => page.querySelector('[role="alert"]') !== null, 'refresh failure')
    expect(page.querySelector('[role="alert"] button')?.textContent).toBe('common.retry')
    expect(page.querySelector('dd')?.textContent).toBe('1')
})

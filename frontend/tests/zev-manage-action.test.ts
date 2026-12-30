import { afterEach, describe, it, expect, vi } from 'vitest'
import { createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { act } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { MantineProvider } from '@mantine/core'
import { ToastProvider } from '../src/lib/toast'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ZevListPage } from '../src/pages/ZevListPage'
import { setInputValue } from './helpers/render'
import { disableZev, enableZev, fetchZevs, purgeZev, updateZev } from '../src/lib/api/zev'
import type { Zev } from '../src/types/api'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (k: string) => k,
        i18n: { language: 'en', changeLanguage: vi.fn() },
    }),
}))

vi.mock('../src/lib/auth', () => ({
    useAuth: () => ({
        user: { id: 1, username: 'admin', email: 'a@x.ch', first_name: '', last_name: '', role: 'admin' },
    }),
}))

const mockSetSelectedZevId = vi.fn()
vi.mock('../src/lib/managedZev', () => {
    const context = {
        useManagedZev: () => ({ selectedZevId: '', setSelectedZevId: mockSetSelectedZevId }),
    }
    return { ...context, useOptionalManagedZev: context.useManagedZev }
})

const mockNavigate = vi.fn()
vi.mock('react-router-dom', async (importOriginal) => ({
    ...(await importOriginal<typeof import('react-router-dom')>()),
    useNavigate: () => mockNavigate,
}))

const ZEV = {
    id: 'z1',
    name: 'Muster ZEV',
    start_date: '2026-01-01',
    owner: 9,
    zev_type: 'zev',
    grid_operator: '',
    billing_interval: 'monthly',
    bank_iban: 'CH4431999123000889012',
} as Zev

vi.mock('../src/lib/api/zev', () => ({
    fetchZevs: vi.fn(() => Promise.resolve([ZEV])),
    fetchParticipants: () => Promise.resolve([]),
    fetchGridOperators: () => Promise.resolve({ operators: [], source: '', cube: '', licence: '', period: '', fetched_on: '' }),
    createZevWithOwner: vi.fn(),
    updateZev: vi.fn(),
    disableZev: vi.fn(),
    enableZev: vi.fn(),
    purgeZev: vi.fn(),
}))

vi.mock('../src/lib/api/auth', () => ({
    fetchUsers: () => Promise.resolve([]),
}))

vi.mock('../src/lib/api/invoices', () => ({
    fetchEmailTemplate: async () => ({ subject: '', body: '' }),
}))

vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }),
    formatShortDate: (d: string) => d,
    toDayJsDateFormat: () => 'DD.MM.YYYY',
}))

const cleanups: Array<() => void> = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

async function mount() {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    cleanups.push(() => { act(() => root.unmount()); container.remove() })
    await act(async () => {
        root.render(createElement(MemoryRouter, null, createElement(MantineProvider, null, createElement(ToastProvider, null,
            createElement(QueryClientProvider, { client }, createElement(ZevListPage))))))
    })
    const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)) })
    await vi.waitFor(async () => {
        await flush()
        expect(container.querySelector('tbody tr')).not.toBeNull()
    })
    return { container, client, flush }
}

describe('ZevListPage Manage action', () => {
    it('enters ZEV scope (select + go to /) from platform scope', async () => {
        const { container } = await mount()
        const button = Array.from(container.querySelectorAll('button')).find((b) =>
            b.textContent?.includes('pages.zevs.manage'),
        )
        expect(button).not.toBe(undefined)
        await act(async () => {
            ;(button as HTMLButtonElement).click()
        })
        expect(mockSetSelectedZevId).toHaveBeenCalledWith('z1')
        expect(mockNavigate).toHaveBeenCalledWith('/')
    })

    it('focuses the bank prefix and shows the inline validation error before submitting', async () => {
        vi.mocked(updateZev).mockClear()
        const { container } = await mount()
        await act(async () => { container.querySelector<HTMLButtonElement>('button[aria-label="common.editNamed"]')!.click() })
        const dialog = document.querySelector<HTMLElement>('[role="dialog"]')!
        const prefix = dialog.querySelector<HTMLInputElement>('input[name="qr_creditor_number"]')!
        await act(async () => {
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(prefix, '12345')
            prefix.dispatchEvent(new Event('input', { bubbles: true }))
        })
        await act(async () => { dialog.querySelector<HTMLButtonElement>('button[type="submit"]')!.click() })
        expect(updateZev).not.toHaveBeenCalled()
        expect(document.activeElement).toBe(prefix)
        expect(prefix.getAttribute('aria-invalid')).toBe('true')
        expect(document.getElementById(prefix.getAttribute('aria-describedby')!)?.textContent)
            .toBe('pages.zevSettings.validation.qrCreditorNumber')
    })

    it('shows a rejected bank prefix only beside its field', async () => {
        vi.mocked(updateZev).mockRejectedValueOnce({
            isAxiosError: true, response: { data: { qr_creditor_number: ['Invalid prefix'] } },
        })
        const { container, flush } = await mount()
        await act(async () => { container.querySelector<HTMLButtonElement>('button[aria-label="common.editNamed"]')!.click() })
        const dialog = document.querySelector<HTMLElement>('[role="dialog"]')!
        await act(async () => { dialog.querySelector<HTMLButtonElement>('button[type="submit"]')!.click() })
        await vi.waitFor(async () => {
            await flush()
            expect(dialog.querySelector('[data-zev-field="qr_creditor_number"] .field-error')?.textContent).toBe('Invalid prefix')
        })
        expect(dialog.textContent?.match(/Invalid prefix/g)).toHaveLength(1)
    })

    it('keeps the editor open and prevents dismissal during a save', async () => {
        let finish!: (zev: Zev) => void
        vi.mocked(updateZev).mockReturnValueOnce(new Promise<Zev>(resolve => { finish = resolve }))
        const { container, flush } = await mount()
        await act(async () => { container.querySelector<HTMLButtonElement>('button[aria-label="common.editNamed"]')!.click() })
        const dialog = document.querySelector<HTMLElement>('[role="dialog"]')!
        const save = dialog.querySelector<HTMLButtonElement>('button[type="submit"]')!
        await act(async () => { save.click() })
        await flush()
        expect(save.textContent).toContain('common.saving')
        expect(save.disabled).toBe(true)
        expect(dialog.querySelector<HTMLButtonElement>('[aria-label="common.close"]')?.disabled).toBe(true)
        await act(async () => { finish(ZEV) })
        await flush()
        expect(dialog.isConnected).toBe(false)
    })

    it('keeps the saved IBAN when a refresh fails and the next edit only renames the community', async () => {
        const { container, flush } = await mount()
        const edit = () => container.querySelector<HTMLButtonElement>('button[aria-label="common.editNamed"]')!.click()
        const input = (name: string) => document.querySelector<HTMLInputElement>(`[role="dialog"] input[name="${name}"]`)!
        const save = () => document.querySelector<HTMLButtonElement>('[role="dialog"] button[type="submit"]')!.click()
        const saved = { ...ZEV, bank_iban: 'CH9300762011623852957' }
        vi.mocked(fetchZevs).mockRejectedValueOnce(new Error('refresh failed'))
        vi.mocked(updateZev).mockResolvedValueOnce(saved).mockResolvedValueOnce({ ...saved, name: 'Renamed' })
        await act(async () => edit())
        act(() => setInputValue(input('bank_iban'), saved.bank_iban))
        await act(async () => save())
        await vi.waitFor(async () => {
            await flush()
            expect(container.textContent).toContain('common.refreshError')
        })
        await act(async () => edit())
        expect(input('bank_iban').value).toBe(saved.bank_iban)
        act(() => setInputValue(input('name'), 'Renamed'))
        await act(async () => save())
        expect(updateZev).toHaveBeenLastCalledWith('z1', { name: 'Renamed' })
    })

    it.each(['enable', 'disable', 'purge'] as const)('keeps the result of %s when the list refresh fails', async action => {
        const disabled = { ...ZEV, disabled_at: '2026-01-02T00:00:00Z' }
        vi.mocked(fetchZevs).mockResolvedValueOnce([action === 'disable' ? ZEV : disabled])
            .mockRejectedValueOnce(new Error('refresh failed'))
        vi.mocked(enableZev).mockResolvedValue(ZEV)
        vi.mocked(disableZev).mockResolvedValue(disabled)
        vi.mocked(purgeZev).mockResolvedValue({ detail: 'Removed', deleted_counts: {}, media_files_deleted: 0 })
        const { container, flush } = await mount()
        const getAction = (name: string) => Array.from(container.querySelectorAll('tbody button'))
            .find(button => button.textContent === `pages.zevs.${name}`)
        await act(async () => getAction(action)!.click())
        const dialog = container.querySelector<HTMLElement>('[role="dialog"]')!
        if (action === 'purge') act(() => setInputValue(dialog.querySelector('input')!, ZEV.name))
        await act(async () => dialog.querySelector<HTMLButtonElement>('.button-primary, .button-danger')!.click())
        await vi.waitFor(async () => {
            await flush()
            expect(container.textContent).toContain('common.refreshError')
        })
        if (action === 'purge') {
            expect(purgeZev).toHaveBeenCalledWith(ZEV.id, ZEV.name)
            expect(container.querySelector('tbody tr')).toBeNull()
        } else {
            expect(getAction(action)).toBeUndefined()
            expect(getAction(action === 'enable' ? 'disable' : 'enable')).toBeDefined()
            expect(!!getAction('purge')).toBe(action === 'disable')
        }
    })

    it('invalidates billing readiness for the edited community', async () => {
        vi.mocked(updateZev).mockResolvedValue(ZEV)
        const { container, client, flush } = await mount()
        const invalidate = vi.spyOn(client, 'invalidateQueries')
        await act(async () => { container.querySelector<HTMLButtonElement>('button[aria-label="common.editNamed"]')!.click() })
        const dialog = Array.from(document.querySelectorAll<HTMLElement>('[role="dialog"]'))
            .find((d) => d.textContent?.includes('pages.zevs.editModalTitle'))!
        const save = Array.from(dialog.querySelectorAll<HTMLButtonElement>('button[type="submit"]'))
            .find((b) => b.textContent?.includes('pages.zevs.saveZev'))!
        await act(async () => { save.click() })
        expect(updateZev).toHaveBeenCalledWith('z1', expect.any(Object))
        const keys = () => invalidate.mock.calls.map(([filters]) => JSON.stringify(filters?.queryKey))
        await vi.waitFor(async () => {
            await flush()
            for (const expected of [['zev', 'list'], ['invoices', 'readiness', 'z1'], ['invoices', 'readiness-list', 'z1']]) {
                expect(keys(), expected.join('/')).toContain(JSON.stringify(expected))
            }
        })
    })
})

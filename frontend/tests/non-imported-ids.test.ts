import { act, createElement } from 'react'
import { afterEach, expect, it, vi } from 'vitest'
import { NonImportedIdsPanel } from '../src/features/imports/NonImportedIdsPanel'
import { renderWithProviders, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

const api = vi.hoisted(() => ({
    fetchNonImportedMeterIds: vi.fn(), createNonImportedMeterId: vi.fn(), deleteNonImportedMeterId: vi.fn(),
}))
vi.mock('../src/lib/api/zev', () => api)
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (key: string, values?: Record<string, string>) => key + (values?.id ?? '') }),
}))

const entry = { id: 'e', zev: 'local', meter_id: 'CH9999901234500000000000000000091', created_at: 'now' }
const other = 'CH9999901234500000000000000000092'
const cleanups: Array<() => void> = []
afterEach(() => {
    cleanups.splice(0).forEach(cleanup => cleanup())
    vi.resetAllMocks()
})

async function mount(canWrite = true, shown = true) {
    const { container } = await renderWithProviders(createElement(NonImportedIdsPanel, { zevId: 'local', canWrite }), cleanups)
    if (shown) await waitForCondition(() => !!container.querySelector('details'), 'list of IDs')
    else await act(async () => { await new Promise(resolve => setTimeout(resolve, 20)) })
    return container
}

async function submit(page: HTMLElement, value: string) {
    act(() => setInputValue(page.querySelector('input')!, value))
    await act(async () => { page.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })) })
}

it('records a trimmed ID and stays closed without a warning while the list is empty', async () => {
    api.fetchNonImportedMeterIds.mockResolvedValue([])
    const page = await mount()
    expect(page.querySelector('details')!.open).toBe(false)
    expect(page.querySelector('[role=alert]')).toBeNull()
    await submit(page, ` ${other} `)
    expect(api.createNonImportedMeterId).toHaveBeenCalledExactlyOnceWith('local', other)
    expect(page.querySelector('input')!.value).toBe('')
})

it('stops an incomplete ID and explains a refused one', async () => {
    api.fetchNonImportedMeterIds.mockResolvedValue([])
    const page = await mount()
    await submit(page, other.slice(1))
    expect(api.createNonImportedMeterId).not.toHaveBeenCalled()
    expect(page.querySelector('[role=alert]')?.textContent).toContain('nonImported.length')
    api.createNonImportedMeterId.mockRejectedValue({
        isAxiosError: true, response: { status: 400, data: { meter_id: ['private'] } },
    })
    await submit(page, other)
    expect(page.querySelector('[role=alert]')?.textContent).toContain('nonImported.conflict')
    expect(page.querySelector('input')!.value).toBe(other)
})

it('removes an ID only after confirmation', async () => {
    api.fetchNonImportedMeterIds.mockResolvedValue([entry])
    const page = await mount()
    act(() => page.querySelector<HTMLButtonElement>('.button-destructive')!.click())
    expect(page.querySelector('[role=dialog]')!.textContent).toContain(entry.meter_id)
    expect(api.deleteNonImportedMeterId).not.toHaveBeenCalled()
    await act(async () => page.querySelector<HTMLButtonElement>('[role=dialog] .button-danger')!.click())
    expect(api.deleteNonImportedMeterId).toHaveBeenCalledExactlyOnceWith('e')
})

it('shows viewers the list without controls, and nothing when it is empty', async () => {
    api.fetchNonImportedMeterIds.mockResolvedValue([entry])
    const page = await mount(false)
    expect(page.textContent).toContain(entry.meter_id)
    expect(page.querySelector('button, input')).toBeNull()
    api.fetchNonImportedMeterIds.mockResolvedValue([])
    expect((await mount(false, false)).querySelector('details')).toBeNull()
    expect(api.fetchNonImportedMeterIds).toHaveBeenCalledTimes(2)
})

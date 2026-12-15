import { waitForCondition } from './helpers/waitForCondition'
import { act, createElement, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, useLocation, useNavigate } from 'react-router-dom'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { afterEach, beforeEach, vi } from 'vitest'

import type { useMeteringPointActions } from '../src/features/meteringPoints/useMeteringPointActions'

const state = vi.hoisted(() => ({
    zevId: '42', relation: 'manager', userId: 1, disabled: false, role: 'user', scopeFailed: false,
    quality: vi.fn(), assignments: vi.fn(), navigate: null as ReturnType<typeof useNavigate> | null, url: '',
    toast: vi.fn(), translate: vi.fn((key: string, options?: { meterId?: string }) =>
        key === 'pages.meteringPoints.bulk.select' ? key + ' ' + options?.meterId : key),
    points: vi.fn(), participants: vi.fn(), download: vi.fn(), settingsError: false, settingsLoading: false,
    write: vi.fn(), actions: null as ReturnType<typeof useMeteringPointActions> | null,
}))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { id: state.userId, role: state.role } }) }))
vi.mock('../src/lib/managedZev', () => {
    const context = { useManagedZev: () => ({
        selectedZevId: state.zevId, selectedZev: { id: state.zevId, name: state.zevId, disabled_at: state.disabled ? '2026-10-03T12:00:00Z' : null }, relation: state.relation, isError: state.scopeFailed, refetch: vi.fn(),
    }) }
    return { ...context, useOptionalManagedZev: context.useManagedZev }
})
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: state.toast }) }))
vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: state.download }))
vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {}, isError: state.settingsError, isLoading: state.settingsLoading }), formatShortDate: (value: string) => value,
    formatDateTime: (value: string) => value, toDayJsDateFormat: () => 'DD.MM.YYYY',
}))
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: state.translate, i18n: { language: 'en' } }) }))
vi.mock('../src/lib/api/zev', async importOriginal => ({
    ...await importOriginal(),
    createMeteringPoint: state.write, updateMeteringPoint: state.write, updateMeteringPointStatus: state.write, deleteMeteringPoint: state.write,
    createMeteringPointAssignment: state.write, updateMeteringPointAssignment: state.write,
    deleteMeteringPointAssignment: state.write, deleteMeteringPointReadings: state.write,
    fetchParticipants: state.participants, fetchMeteringPointAssignments: state.assignments,
    fetchMeteringPoints: state.points, fetchBuildings: async () => [], fetchPartyRoles: async () => [],
}))
vi.mock('../src/lib/api/metering', () => ({ fetchMeteringDataQualityStatus: state.quality }))

vi.mock('../src/features/meteringPoints/useMeteringPointActions', async importOriginal => {
    const original = await importOriginal<typeof import('../src/features/meteringPoints/useMeteringPointActions')>()
    return {
        ...original,
        useMeteringPointActions: (...args: Parameters<typeof original.useMeteringPointActions>) => {
            state.actions = original.useMeteringPointActions(...args)
            return state.actions
        },
    }
})

import { MeteringPointsPage } from '../src/pages/MeteringPointsPage'

let root: ReturnType<typeof createRoot>
let client: QueryClient
let container: HTMLDivElement

function NavigationProbe() {
    const navigate = useNavigate()
    const location = useLocation()
    useEffect(() => { state.navigate = navigate }, [navigate])
    useEffect(() => { state.url = location.pathname + location.search + location.hash }, [location])
    return null
}

async function renderRoute(initialEntries?: string[]) {
    await act(async () => root.render(createElement(MemoryRouter, { initialEntries },
        createElement(NavigationProbe),
        createElement(QueryClientProvider, { client },
            createElement(MantineProvider, null, createElement(MeteringPointsPage))),
    )))
}

async function render() {
    await renderRoute()
    await waitForCondition(() => !!container.querySelector('.metering-point-card'), 'meter rows')
}

beforeEach(async () => {
    state.zevId = '42'
    state.relation = 'manager'
    state.userId = 1
    state.disabled = false
    state.role = 'user'
    state.scopeFailed = false
    state.settingsError = false
    state.settingsLoading = false
    state.participants.mockResolvedValue([])
    vi.clearAllMocks()
    state.points.mockResolvedValue(['42', '43'].map(zev => ({
        id: `mp${zev}`, zev, meter_id: `MP-${zev}`, meter_type: 'consumption',
        is_active: true, reading_count: 0, has_behind_meter_generation: false,
    })))
    state.assignments.mockResolvedValue([])
    state.quality.mockResolvedValue({ metering_points: [] })
    state.write.mockResolvedValue({ deleted_count: 1 })
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
    client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    await render()
})

afterEach(() => {
    act(() => root.unmount())
    client.clear()
    onlineManager.setOnline(true)
    container.remove()
})

function resetRoot() {
    act(() => root.unmount())
    client.clear()
    root = createRoot(container)
}

export { state, root, client, container, NavigationProbe, render, renderRoute, resetRoot }

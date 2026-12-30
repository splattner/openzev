import { act, createElement, useState } from 'react'
import { FormModal } from '../src/components/FormModal'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MyMeteringPointsPage } from '../src/pages/MyMeteringPointsPage'
import type { EligibleMeteringPoint, MeteringPoint, SupplementarySource } from '../src/types/api'
import { queryKeys } from '../src/lib/api/queryKeys'
import { renderWithDataRouter } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/appSettings', async (importOriginal) => {
    const actual = await importOriginal<typeof import('../src/lib/appSettings')>()
    return { ...actual, useAppSettings: () => ({ settings: actual.DEFAULT_APP_SETTINGS, isLoading: false }) }
})

const access = vi.hoisted(() => ({ participantScope: true }))
vi.mock('../src/lib/managedZev', () => ({
    useManagedZev: () => ({ selectedZevId: 'zev-1', selectedZev: { id: 'zev-1', name: 'Sonnenhof' }, entries: [] }),
}))
vi.mock('../src/lib/communityAccess', () => ({
    useCommunityAccess: () => ({ isParticipantScope: access.participantScope }),
    useScopeNote: () => undefined,
}))
// The scope guard is its own concern; the page under test is the content behind it.
vi.mock('../src/components/ScopeGuard', () => ({ ScopeGuard: ({ children }: { children: unknown }) => children }))

const api = vi.hoisted(() => ({
    fetchMeteringPoints: vi.fn(),
    listSupplementarySources: vi.fn(),
    fetchEligibleOrNull: vi.fn(),
}))
vi.mock('../src/lib/api/zev', () => ({ fetchMeteringPoints: api.fetchMeteringPoints }))
vi.mock('../src/lib/api/supplementary', () => ({
    listSupplementarySources: api.listSupplementarySources,
    fetchEligibleOrNull: api.fetchEligibleOrNull,
}))
function CleanConnectDialog() {
    const [open, setOpen] = useState(false)
    return open
        ? createElement(FormModal, { isOpen: true, title: 'Connect', onClose: () => setOpen(false), children: 'Choose source' })
        : createElement('button', { type: 'button', 'data-testid': 'connect', onClick: () => setOpen(true) }, 'Connect')
}

// The card (rows, source dialog, connect flow) has its own tests.
vi.mock('../src/features/supplementary/MeteringPointDataCard', () => ({
    MeteringPointDataCard: ({ point, sources, sourcesUnavailable, onOpenSource, selectedSourceId }: {
        point: EligibleMeteringPoint; sources?: SupplementarySource[]; sourcesUnavailable?: string; onOpenSource: (source: SupplementarySource) => void
        selectedSourceId?: string | null
    }) =>
        createElement('article', { 'data-testid': 'energy-data', 'data-unavailable': sourcesUnavailable ?? '' },
            `energy:${point.meter_id}`,
            selectedSourceId && createElement(CleanConnectDialog),
            ...(sources ?? []).filter((source) => source.metering_point === point.metering_point).map((source) =>
                createElement('button', { key: source.id, type: 'button', 'data-source-open': source.id, onClick: () => onOpenSource(source) }, `open:${source.id}`)),
        ),
}))
// The source's body has its own tests; here only where it is shown and what the page does around it.
vi.mock('../src/features/supplementary/SourceDialog', () => ({
    SourcePane: ({ subject, source, onClose, onDirtyChange }: { subject: string; source: SupplementarySource; onClose: () => void; onDirtyChange: (dirty: boolean) => void }) =>
        createElement('section', { 'data-testid': 'pane' },
            `pane:${subject}:${source.id}`,
            createElement('button', { type: 'button', 'data-testid': 'pane-close', onClick: onClose }, 'close'),
            createElement('button', { type: 'button', 'data-testid': 'pane-dirty', onClick: () => onDirtyChange(true) }, 'dirty')),
}))

const point = (id: string, flagged: boolean): MeteringPoint => ({
    id, zev: 'zev-1', meter_id: `CH-${id}`, meter_type: 'bidirectional', is_active: true, building: 'b-1', building_name: 'Haus',
    has_behind_meter_generation: flagged, reading_count: 0, assignment_count: 1, first_reading_at: null, last_reading_at: null,
    supplementary_source_status: null,
})
const eligible = (id: string, zev = 'zev-1'): EligibleMeteringPoint => ({
    metering_point: id, meter_id: `CH-${id}`, zev, zev_name: 'Sonnenhof', participant: 'p-1', source: null,
})

const heldSource = (id: string, meter: string): SupplementarySource => ({
    id, zev: 'zev-1', target: 'metering_point', held_by: 'participant', metering_point: meter, metering_point_meter_id: `CH-${meter}`,
    participant: 'p-1', provides_history: true, provides_live: false, provides_forecast: false, provider: 'push', label: '', enabled: true, status: 'ok',
} as SupplementarySource)

const cleanups: Array<() => void> = []
beforeEach(() => {
    vi.clearAllMocks()
    access.participantScope = true
    api.fetchMeteringPoints.mockResolvedValue([point('1', true), point('2', false), point('3', true)])
    api.listSupplementarySources.mockResolvedValue([])
    api.fetchEligibleOrNull.mockResolvedValue([eligible('1')])
})
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

async function mount(entry = '/me/metering-points') {
    const view = await renderWithDataRouter(createElement(MyMeteringPointsPage), cleanups, [entry])
    await waitForCondition(() => /CH-|myMeteringPoints\.empty/.test(view.container.textContent ?? ''), 'the page content')
    return view
}

describe('MyMeteringPointsPage', () => {
    it('puts the energy data on the meter the participant holds, and lists the others plainly', async () => {
        const { container } = await mount()

        const energy = container.querySelectorAll('[data-testid="energy-data"]')
        expect(energy).toHaveLength(1)
        expect(energy[0].textContent).toBe('energy:CH-1')
        expect(container.querySelector('article[aria-label="CH-2"]')).not.toBeNull()
        expect(container.querySelector('article[aria-label="CH-3"]')).not.toBeNull()
    })

    it('links every plain meter to its metering data', async () => {
        const { container } = await mount()

        const href = (label: string) => container.querySelector(`article[aria-label="${label}"] a`)?.getAttribute('href')
        expect(href('CH-2')).toBe('/metering/chart?metering_point=2')
        expect(href('CH-3')).toBe('/metering/chart?metering_point=3')
    })

    it('explains why a flagged meter the participant does not hold personally has no energy data', async () => {
        const { container } = await mount()

        expect(container.querySelector('article[aria-label="CH-3"]')!.textContent).toContain('pages.myMeteringPoints.notHolder')
        expect(container.querySelector('article[aria-label="CH-2"]')!.textContent).not.toContain('pages.myMeteringPoints.notHolder')
    })

    it('tells the participant who to ask to flag a meter', async () => {
        // A meter that can only have live data and nothing connected: no own system behind it yet.
        api.fetchEligibleOrNull.mockResolvedValue([{ ...eligible('1'), eligible_capabilities: ['live'] }])
        const { container } = await mount()

        expect(container.textContent).toContain('pages.myMeteringPoints.flagHint')
        // The flag is for the history; the live connection offered above does not need it, and the hint says so.
        expect(container.textContent).toContain('pages.myMeteringPoints.flagHintLive')
    })

    it('does not point to a live connection above when the meter offers none', async () => {
        api.fetchEligibleOrNull.mockResolvedValue([{ ...eligible('1'), eligible_capabilities: ['forecast'] }])
        const { container } = await mount()

        expect(container.textContent).toContain('pages.myMeteringPoints.flagHint')
        expect(container.textContent).not.toContain('pages.myMeteringPoints.flagHintLive')
    })

    it('gives a meter without energy data the same meter-data band, and no own-data section', async () => {
        api.fetchEligibleOrNull.mockResolvedValue(null)
        const { container } = await mount()

        const article = container.querySelector('article[aria-label="CH-2"]')!
        expect(article.querySelector('.meter-data-band a')?.getAttribute('href')).toBe('/metering/chart?metering_point=2')
        expect(article.querySelector('.own-data')).toBeNull()
        expect(article.querySelector('.badge')).toBeNull()
    })

    it('stops telling the participant to ask for a flag once an own system is flagged or connected', async () => {
        api.fetchEligibleOrNull.mockResolvedValue([{ ...eligible('1'), eligible_capabilities: ['history', 'live'] }])
        const flagged = await mount()
        expect(flagged.container.textContent).not.toContain('pages.myMeteringPoints.flagHint')

        api.fetchEligibleOrNull.mockResolvedValue([{ ...eligible('1'), eligible_capabilities: ['live'] }])
        api.listSupplementarySources.mockResolvedValue([{
            id: 's1', zev: 'zev-1', target: 'metering_point', held_by: 'participant', metering_point: '1', metering_point_meter_id: 'CH-1',
            provides_history: false, provides_live: true, provides_forecast: false, provider: 'push', enabled: true, status: 'ok',
        } as SupplementarySource])
        const connected = await mount()
        // The hint is there until the source list has answered.
        await waitForCondition(() => !connected.container.textContent?.includes('pages.myMeteringPoints.flagHint'), 'the hint to go once a source is connected')
    })

    it('shows the connections overview from two connections on, and never with the feature off', async () => {
        api.fetchEligibleOrNull.mockResolvedValue([eligible('1'), eligible('3')])

        api.listSupplementarySources.mockResolvedValue([heldSource('s1', '1')])
        const single = await mount()
        expect(single.container.textContent).not.toContain('pages.myMeteringPoints.connections.title')

        api.listSupplementarySources.mockResolvedValue([heldSource('s1', '1'), heldSource('s3', '3')])
        const two = await mount()
        // The meters appear before the source list has answered, so the overview is waited for.
        await waitForCondition(() => two.container.textContent?.includes('pages.myMeteringPoints.connections.title') === true, 'the connections overview')

        api.fetchEligibleOrNull.mockResolvedValue(null)
        const off = await mount()
        expect(off.container.textContent).not.toContain('pages.myMeteringPoints.connections.title')
    })

    it('says nothing about energy data while the feature is off', async () => {
        api.fetchEligibleOrNull.mockResolvedValue(null)
        const { container } = await mount()

        expect(container.querySelectorAll('article')).toHaveLength(3)
        expect(container.querySelector('[data-testid="energy-data"]')).toBeNull()
        expect(container.textContent).not.toContain('pages.myMeteringPoints.flagHint')
        expect(container.textContent).not.toContain('pages.myMeteringPoints.notHolder')
        expect(container.textContent).not.toContain('supplementary.section.description')
        expect(api.listSupplementarySources).not.toHaveBeenCalled()
    })

    it('shows only the energy data of the selected community', async () => {
        api.fetchEligibleOrNull.mockResolvedValue([eligible('1'), eligible('9', 'zev-2')])
        const { container } = await mount()

        expect(container.querySelectorAll('[data-testid="energy-data"]')).toHaveLength(1)
        expect(container.textContent).not.toContain('CH-9')
    })

    it('shows a manager only the meters they hold themselves, not the community\'s list', async () => {
        access.participantScope = false
        const { container } = await mount()

        expect(api.fetchMeteringPoints).not.toHaveBeenCalled()
        expect(container.querySelectorAll('[data-testid="energy-data"]')).toHaveLength(1)
        expect(container.querySelector('article[aria-label="CH-2"]')).toBeNull()
        expect(container.textContent).not.toContain('pages.myMeteringPoints.flagHint')
    })

    it('ignores the community list the metering points page left in the cache, for a manager', async () => {
        access.participantScope = false
        const { container, client } = await mount()

        await act(async () => {
            client.setQueryData(queryKeys.metering.points('zev-1'), [point('1', true), point('2', false), point('3', true)])
            await new Promise((resolve) => setTimeout(resolve, 20))
        })

        expect(container.querySelectorAll('article')).toHaveLength(1)
        expect(container.querySelector('article[aria-label="CH-2"]')).toBeNull()
    })

    it('does not let the metering points page\'s failed list request replace a manager\'s own meters', async () => {
        access.participantScope = false
        const { container, client } = await mount()

        await act(async () => {
            await client.fetchQuery({ queryKey: queryKeys.metering.points('zev-1'), queryFn: () => Promise.reject(new Error('boom')), retry: false }).catch(() => undefined)
        })

        expect(container.querySelectorAll('[data-testid="energy-data"]')).toHaveLength(1)
        expect(container.textContent).not.toContain('pages.myMeteringPoints.loadFailed')
    })

    it('still reports a failed list request to a participant', async () => {
        api.fetchMeteringPoints.mockRejectedValue(new Error('boom'))
        const view = await renderWithDataRouter(createElement(MyMeteringPointsPage), cleanups)
        await waitForCondition(() => (view.container.textContent ?? '').includes('pages.myMeteringPoints.loadFailed'), 'the error')
    })

    it('reports a failed eligibility check instead of reading it as the feature being off, and can retry', async () => {
        api.fetchEligibleOrNull.mockRejectedValueOnce(new Error('boom'))
        const view = await renderWithDataRouter(createElement(MyMeteringPointsPage), cleanups)
        await waitForCondition(() => (view.container.textContent ?? '').includes('supplementary.section.eligibilityError'), 'the error')

        expect(view.container.textContent).not.toContain('pages.myMeteringPoints.empty')
        expect(view.container.querySelector('article')).toBeNull()

        await act(async () => { Array.from(view.container.querySelectorAll('button')).find((b) => b.textContent?.includes('common.retry'))?.click() })
        await waitForCondition(() => view.container.querySelector('[data-testid="energy-data"]') !== null, 'the page after the retry')
    })

    it.each([
        ['is still loading', () => new Promise(() => undefined), 'loading'],
        ['failed', () => Promise.reject(new Error('boom')), 'error'],
    ])('tells the card when the source list %s, so it cannot offer Connect for a meter that has a source', async (_label, pending, expected) => {
        api.fetchEligibleOrNull.mockResolvedValue([{ ...eligible('1'), source: 'src-1' }])
        api.listSupplementarySources.mockImplementation(pending)
        const { container } = await mount()
        await waitForCondition(() => container.querySelector('[data-testid="energy-data"]')?.getAttribute('data-unavailable') === expected, `the ${expected} state`)
    })

    it('drops a failed source list and its Retry once the feature is switched off', async () => {
        api.listSupplementarySources.mockRejectedValue(new Error('boom'))
        const { container, client } = await mount()
        await waitForCondition(() => (container.textContent ?? '').includes('supplementary.section.loadError'), 'the source list error')

        api.fetchEligibleOrNull.mockResolvedValue(null)
        await act(async () => { await client.refetchQueries({ queryKey: queryKeys.metering.supplementaryEligible() }) })
        await waitForCondition(() => !(container.textContent ?? '').includes('supplementary.section.loadError'), 'the error to go')
        expect(Array.from(container.querySelectorAll('button')).some((b) => b.textContent?.includes('common.retry'))).toBe(false)
        expect(api.listSupplementarySources).toHaveBeenCalledTimes(1)
    })

    it('has a sensible empty state for each audience', async () => {
        api.fetchMeteringPoints.mockResolvedValue([])
        api.fetchEligibleOrNull.mockResolvedValue([])
        const participant = await mount()
        expect(participant.container.textContent).toContain('pages.myMeteringPoints.empty.participant')

        access.participantScope = false
        const manager = await mount()
        expect(manager.container.textContent).toContain('pages.myMeteringPoints.empty.manager')
    })
})

describe('MyMeteringPointsPage with the live flag on', () => {
    const withCapabilities = (id: string, eligible_capabilities: EligibleMeteringPoint['eligible_capabilities']): EligibleMeteringPoint => ({
        ...eligible(id), eligible_capabilities,
    })

    it('renders exactly one card per held meter, for history, live or both', async () => {
        api.fetchEligibleOrNull.mockResolvedValue([withCapabilities('1', ['history', 'live']), withCapabilities('2', ['live'])])
        const { container } = await mount()

        const cards = Array.from(container.querySelectorAll('[data-testid="energy-data"]')).map((node) => node.textContent)
        expect(cards).toEqual(['energy:CH-1', 'energy:CH-2'])
    })

    it('lists a held meter without any capability plainly, with no card', async () => {
        api.fetchEligibleOrNull.mockResolvedValue([withCapabilities('1', ['live']), withCapabilities('2', [])])
        const { container } = await mount()

        expect(container.querySelectorAll('[data-testid="energy-data"]')).toHaveLength(1)
        expect(container.querySelector('article[aria-label="CH-2"]')).not.toBeNull()
    })

    it('shows only the history card while the live flag is off', async () => {
        api.fetchEligibleOrNull.mockResolvedValue([eligible('1')])
        const { container } = await mount()

        expect(container.querySelectorAll('[data-testid="energy-data"]')).toHaveLength(1)
    })
})

describe('the source pane', () => {
    beforeEach(() => {
        api.fetchEligibleOrNull.mockResolvedValue([eligible('1')])
        api.listSupplementarySources.mockResolvedValue([heldSource('s1', '1')])
    })
    const pane = () => document.querySelector('[data-testid="pane"]')
    const press = async (selector: string) => { await act(async () => { document.querySelector<HTMLElement>(selector)!.click() }) }
    const sourceButton = (view: { container: HTMLElement }) => waitForCondition(() => view.container.querySelector('[data-source-open="s1"]') !== null, 'the source button')

    it('opens a source beside the cards, with the choice in the URL, and X takes the step back', async () => {
        const view = await mount()
        await sourceButton(view)
        expect(pane()).toBeNull()

        await press('[data-source-open="s1"]')
        expect(view.router.state.location.search).toBe('?source=s1')
        expect(pane()!.textContent).toContain('pane:CH-1:s1')
        // The cards stay where they were: the pane sits beside them.
        expect(view.container.textContent).toContain('energy:CH-1')
        expect(view.container.querySelector('.detail-split')!.getAttribute('data-pane')).toBe('open')

        await press('[data-testid="pane-close"]')
        expect(view.router.state.location.search).toBe('')
        expect(pane()).toBeNull()
    })

    it('reopens from a link', async () => {
        await mount('/me/metering-points?source=s1')
        await waitForCondition(() => pane() !== null, 'the pane')
        expect(pane()!.textContent).toContain('pane:CH-1:s1')
    })

    it('ignores a link to a source that is not the participant\'s own', async () => {
        api.listSupplementarySources.mockResolvedValue([{ ...heldSource('s9', '1'), held_by: 'zev' } as SupplementarySource])
        const view = await mount('/me/metering-points?source=s9')
        // The list has answered by now: the page is up and nothing is open.
        await waitForCondition(() => view.container.querySelector('.detail-split') !== null, 'the page')
        expect(pane()).toBeNull()
    })

    it('keeps a dirty source protected on browser Back with a clean Connect dialog open', async () => {
        const view = await mount()
        await sourceButton(view)
        await press('[data-source-open="s1"]')
        await press('[data-testid="pane-dirty"]')
        await press('[data-testid="connect"]')
        expect(document.querySelector('[role="dialog"]')?.textContent).toContain('Choose source')
        await act(async () => { await view.router.navigate(-1) })
        await waitForCondition(() => !!document.body.textContent?.includes('common.unsavedChanges.message'), 'discard confirmation')
        expect(view.router.state.location.search).toBe('?source=s1')
        expect(pane()).not.toBeNull()
    })

    it('asks before it lets go of a source with a key typed in, and keeps it when the user stays', async () => {
        const view = await mount()
        await sourceButton(view)
        await press('[data-source-open="s1"]')
        await press('[data-testid="pane-dirty"]')

        await press('[data-testid="pane-close"]')
        expect(document.body.textContent).toContain('common.unsavedChanges.message')
        expect(pane()).not.toBeNull()
        const button = (label: string) => Array.from(document.querySelectorAll<HTMLButtonElement>('button')).find((b) => b.textContent === label)!
        await act(async () => { button('common.unsavedChanges.keepEditing').click() })
        expect(pane()).not.toBeNull()
        expect(view.router.state.location.search).toBe('?source=s1')

        await press('[data-testid="pane-close"]')
        await act(async () => { button('common.unsavedChanges.discard').click() })
        expect(pane()).toBeNull()
    })
})

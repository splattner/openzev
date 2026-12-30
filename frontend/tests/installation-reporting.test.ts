import { act, createElement } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { InstallationReportingPanel } from '../src/features/settings/InstallationReportingPanel'
import * as api from '../src/lib/api/auth'
import type { InstallationReportingStatus } from '../src/types/api'
import { renderWithProviders, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({ i18n: { language: 'en' }, t: (key: string) => key }),
}))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/appSettings', async (importOriginal) => {
    const actual = await importOriginal<typeof import('../src/lib/appSettings')>()
    return {
        ...actual,
        useAppSettings: () => ({ settings: { date_time_format: 'dd.MM.yyyy HH:mm' } }),
    }
})
vi.mock('../src/lib/api/auth', () => ({
    fetchInstallationReportingStatus: vi.fn(),
    enableInstallationReporting: vi.fn(),
    approveInstallationReporting: vi.fn(),
    disableInstallationReporting: vi.fn(),
    deleteInstallationReporting: vi.fn(),
}))

const KEY = 'adminSystemSettings.installationReporting'
const INVITATION = 'EXAMPLE-invitation-not-issued-00'
const ID = '7f1c2a9e-4b6d-4e21-9a53-0c8d1f2b3a44'

const OFF: InstallationReportingStatus = {
    state: 'off',
    stop_reason: '',
    blockers: [],
    disclosure: {
        policy_version: 1,
        destination: 'https://collector.example.test',
        operator_name: 'Example operator',
        hosting_region: 'Example region',
        privacy_contact: 'privacy@example.test',
    },
    installation_id: null,
    consented_policy_version: null,
    consented_destination: '',
    consented_at: null,
    next_attempt_at: null,
    last_success_at: null,
    last_sent_report: null,
    last_error: '',
    deletion_requested_at: null,
    authority_expires_at: null,
    last_outcome: '',
}
const ACTIVE: InstallationReportingStatus = {
    ...OFF,
    state: 'active',
    installation_id: ID,
    consented_policy_version: 1,
    consented_destination: OFF.disclosure.destination,
    consented_at: '2026-12-30T10:00:00Z',
    last_success_at: '2026-12-30T10:00:05Z',
    last_sent_report: {
        schema_version: 1,
        installation_id: ID,
        report_id: 'b3e0d6a1-92f4-4c7b-8e15-6a2f9d4c1b07',
        release_version: '1.34.0',
        zevs_total: 3,
        zevs_enabled: 2,
        participations_total: 47,
        participations_current: 39,
    },
}
const WITHDRAWN: InstallationReportingStatus = { ...ACTIVE, state: 'stopped', stop_reason: 'withdrawn' }
const CONFIRMATION = { policy_version: 1, destination: OFF.disclosure.destination }

const cleanups: (() => void)[] = []
beforeEach(() => vi.clearAllMocks())
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

async function render(status: InstallationReportingStatus) {
    vi.mocked(api.fetchInstallationReportingStatus).mockResolvedValue(status)
    const { container } = await renderWithProviders(createElement(InstallationReportingPanel), cleanups)
    await waitForCondition(() => container.querySelector('.form-section') !== null, 'status')
    return container
}

const button = (root: ParentNode, label: string) =>
    Array.from(root.querySelectorAll('button')).find((entry) => entry.textContent === `${KEY}.${label}`)
const click = async (element: Element) => act(async () => { (element as HTMLElement).click() })

describe('installation reporting panel', () => {
    it('requires the unchecked consent box and an invitation before enabling', async () => {
        const container = await render(OFF)
        const consent = container.querySelector<HTMLInputElement>('input[type="checkbox"]')!
        const invitation = container.querySelector<HTMLInputElement>('input:not([type="checkbox"])')!
        const form = container.querySelector('form')!
        expect(consent.checked).toBe(false)
        expect(consent.required && invitation.required).toBe(true)
        for (const fact of Object.values(OFF.disclosure).filter((value) => typeof value === 'string')) {
            expect(form.textContent).toContain(fact)
        }

        await act(async () => setInputValue(invitation, ` ${INVITATION} `))
        await act(async () => form.requestSubmit())
        expect(api.enableInstallationReporting).not.toHaveBeenCalled()

        vi.mocked(api.enableInstallationReporting).mockResolvedValue(ACTIVE)
        await click(consent)
        await act(async () => form.requestSubmit())
        await waitForCondition(() => container.textContent!.includes(`${KEY}.states.active`), 'enabled')
        expect(vi.mocked(api.enableInstallationReporting).mock.calls[0][0]).toEqual({ ...CONFIRMATION, invitation: INVITATION })
    })

    it('offers no form it cannot honour while blocked', async () => {
        const unavailable = await render({ ...OFF, blockers: ['hard_off', 'not_configured'] })
        expect(unavailable.querySelector('.form-section')!.textContent).toBe(`${KEY}.notAvailable`)
        expect(unavailable.querySelector('form, input, button')).toBeNull()

        const vetoed = await render({ ...OFF, blockers: ['hard_off', 'keys_unavailable'] })
        expect(vetoed.textContent).toContain(`${KEY}.blockers.hard_off`)
        expect(vetoed.textContent).toContain(`${KEY}.blockers.keys_unavailable`)
        expect(vetoed.querySelector('form, input, button')).toBeNull()

        // A withdrawal cannot be resumed while something else blocks. Deletion can still be asked for.
        const blocked = await render({ ...WITHDRAWN, blockers: ['destination_changed'] })
        expect(blocked.querySelector('form')).toBeNull()
        expect(button(blocked, 'delete')).toBeDefined()
    })

    it('shows the status and the last accepted report', async () => {
        const container = await render({ ...ACTIVE, last_error: 'timeout', next_attempt_at: '2026-12-31T10:00:00Z' })
        const text = container.textContent!
        expect(text).toContain(`${KEY}.states.active`)
        expect(text).toContain(ID)
        expect(text).toContain(`${KEY}.errors.timeout`)
        expect(container.querySelector('pre')!.textContent).toBe(JSON.stringify(ACTIVE.last_sent_report, null, 2))
        expect(container.querySelector('form')).toBeNull()

        const changed = await render({ ...ACTIVE, blockers: ['policy_changed'] })
        expect(button(changed, 'approve')).toBeDefined()
        expect(changed.querySelector<HTMLInputElement>('input[type="checkbox"]')!.checked).toBe(false)
    })

    it('stops directly and deletes only after confirmation', async () => {
        vi.mocked(api.disableInstallationReporting).mockResolvedValue(WITHDRAWN)
        vi.mocked(api.deleteInstallationReporting).mockResolvedValue({ ...ACTIVE, state: 'deleting' })
        const container = await render(ACTIVE)
        await click(button(container, 'disable')!)
        await waitForCondition(() => container.textContent!.includes(`${KEY}.stopped.withdrawn`), 'stopped')

        await click(button(container, 'delete')!)
        expect(api.deleteInstallationReporting).not.toHaveBeenCalled()
        const confirm = Array.from(document.querySelectorAll('[role="dialog"] button'))
            .find((entry) => entry.textContent === `${KEY}.delete`)!
        await click(confirm)
        await waitForCondition(() => container.textContent!.includes(`${KEY}.deletingHint`), 'pending deletion')
        expect(container.querySelector('.actions-row button.button-danger')).toBeNull()
    })

    it('resumes after a withdrawal with a fresh confirmation and no invitation', async () => {
        vi.mocked(api.approveInstallationReporting).mockResolvedValue(ACTIVE)
        const container = await render(WITHDRAWN)
        const form = container.querySelector('form')!
        expect(form.querySelectorAll('input')).toHaveLength(1)
        await act(async () => form.requestSubmit())
        expect(api.approveInstallationReporting).not.toHaveBeenCalled()
        await click(form.querySelector('input[type="checkbox"]')!)
        await act(async () => form.requestSubmit())
        await waitForCondition(() => container.textContent!.includes(`${KEY}.states.active`), 'resumed')
        expect(vi.mocked(api.approveInstallationReporting).mock.calls[0][0]).toEqual(CONFIRMATION)
    })
})

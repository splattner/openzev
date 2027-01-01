import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defaultScheduler, notifyManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { BackupRestoreSection } from '../src/features/backups/BackupRestoreSection'
import { queryKeys } from '../src/lib/api/queryKeys'
import type { BackupDestination, BackupJob, BackupStatus, RestoreConflict, RestoreJob, RestorePlan } from '../src/types/api'

// `t` returns the key, so assertions read as "this message is shown".
// A numeric count is shown, so a formatted string (which skips i18next's plural lookup) fails.
vi.mock('react-i18next', () => ({ useTranslation: () => ({
    t: (key: string, options?: { count?: unknown }) => (typeof options?.count === 'number' ? `${key}#${options.count}` : key),
}) }))

const pushToast = vi.fn()
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast }) }))
vi.mock('../src/lib/appSettings', async (importOriginal) => {
    const actual = await importOriginal<typeof import('../src/lib/appSettings')>()
    return {
        ...actual,
        useAppSettings: () => ({
            settings: { date_format_short: 'dd.MM.yyyy', date_format_long: 'd. MMMM yyyy', date_time_format: 'dd.MM.yyyy HH:mm' },
            isLoading: false,
        }),
    }
})

const api = vi.hoisted(() => ({
    fetchBackupJobs: vi.fn(),
    fetchBackupDestinations: vi.fn(),
    fetchRestoreJobs: vi.fn(),
    fetchRestoreJob: vi.fn(),
    createRestoreJob: vi.fn(),
}))
vi.mock('../src/lib/api/backups', () => api)

const disk: BackupDestination = {
    id: 'd-disk', name: 'nightly-disk', kind: 'local', enabled: true, path: '/var/backups/openzev', bucket: '', prefix: '',
    region: '', endpoint_url: '', access_key_id: '', server_side_encryption: 'AES256', retention_count: 0, credential_mode: 'instance_role',
    has_secret_access_key: false, created_at: '', updated_at: '',
}
const other: BackupDestination = { ...disk, id: 'd-other', name: 'offsite' }
const blockedStatus: BackupStatus = {
    encrypted: false, encryption_required: true, encryption_key_fingerprint: '', encryption_key_problem: '',
    environment_credentials: false, destinations_enabled: 2, last_successful: null, last_failed: null,
    age_hours: null, stale: false, schedule_enabled: false, schedule_interval_hours: null,
}

const zevEntry = (id: string, name: string) => ({ id, name, counts: {}, media: { files: 0, bytes: 0, missing: [], unsafe: [] } })
const backup = (overrides: Partial<BackupJob> = {}): BackupJob => ({
    id: 'b1', scope: 'instance', zev_id: null, zev_name: '', trigger: 'manual', destination_id: 'd-disk',
    destination_name: 'nightly-disk', status: 'completed', created_at: '2026-09-21T04:00:00Z', started_at: null,
    completed_at: '2026-09-21T04:01:00Z', archive_name: 'a.zip', archive_location: '/var/backups/a.zip', archive_bytes: 1,
    archive_sha256: '', encrypted: false, encryption_key_fingerprint: '', error_message: '',
    artifact_available: true, file_expires_at: null, artifact_deleted_at: null, artifact_deleted_reason: '', verifying: false, verified_at: null, verification_ok: null, verification_message: '',
    manifest_json: {
        kind: 'backup', scope: 'instance', zevs: [zevEntry('z1', 'Sonnenhof'), zevEntry('z2', 'Bergblick')], counts: {},
    } as unknown as BackupJob['manifest_json'],
    ...overrides,
})

const plan = (overrides: Partial<RestorePlan> = {}): RestorePlan => ({
    zev: { id: 'z1', name: 'Sonnenhof', exists_now: true, current_name: 'Sonnenhof' },
    backup: { created_at: '2026-09-21T04:00:00+02:00', scope: 'instance', instance_name: '', openzev_version: '1.0.0' },
    sections: {
        zev: { backup: 1, current: 1, kept: false },
        readings: { backup: 100, current: 40, kept: false },
        audit_events: { backup: 5, current: 9, kept: true },
    },
    accounts: { relink: 3, missing: [] },
    media: { files: 2, missing: 0 },
    conflicts: [],
    blocked: false,
    safety_backup_id: null,
    restored: null,
    ...overrides,
})

const job = (overrides: Partial<RestoreJob> = {}): RestoreJob => ({
    id: 'r1', target_zev_id: 'z1', target_zev_name: 'Sonnenhof', source_backup_id: 'b1', source_archive_name: 'a.zip',
    source_created_at: '2026-09-21T04:00:00+02:00', source_description: '', dry_run: true, force: false, status: 'completed',
    plan_json: plan(), safety_backup_id: null, created_at: '2026-09-21T05:00:00Z', started_at: null, completed_at: null,
    error_message: '', ...overrides,
})

const soft: RestoreConflict = { kind: 'sent_invoice_deleted', detail: 'INV-1 (paid)', overridable: true }
const hard: RestoreConflict = { kind: 'meter_id_owned_by_other_zev', detail: 'ALPHA-1 → Beta', overridable: false }

function setup({ backups = [backup()], destinations = [disk, other], history = [] as RestoreJob[] } = {}) {
    api.fetchBackupJobs.mockResolvedValue(backups)
    api.fetchBackupDestinations.mockResolvedValue(destinations)
    api.fetchRestoreJobs.mockResolvedValue(history)
}

const cleanups: (() => void)[] = []
afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => cleanup())
    notifyManager.setScheduler(defaultScheduler)
    vi.useRealTimers()
    vi.clearAllMocks()
})
beforeEach(() => {
    // Deliver TanStack notifications inside act without sleeping between interactions.
    notifyManager.setScheduler(queueMicrotask)
    Object.defineProperty(window, 'matchMedia', {
        writable: true, configurable: true,
        value: (query: string) => ({
            matches: false, media: query, onchange: null, addListener: () => undefined, removeListener: () => undefined,
            addEventListener: () => undefined, removeEventListener: () => undefined, dispatchEvent: () => false,
        }),
    })
})

async function render(
    status?: BackupStatus, client = new QueryClient({ defaultOptions: { queries: { retry: false } } }),
    onTrackingRestore?: (active: boolean) => void,
) {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    cleanups.push(() => { act(() => root.unmount()); client.clear(); container.remove() })
    await act(async () => root.render(
        createElement(QueryClientProvider, { client },
            createElement(MantineProvider, null, createElement(BackupRestoreSection, { status, onTrackingRestore }))),
    ))
    return container
}

function setValue(element: HTMLInputElement | HTMLSelectElement, value: string) {
    const prototype = element instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype
    Object.getOwnPropertyDescriptor(prototype, 'value')!.set!.call(element, value)
    element.dispatchEvent(new Event(element instanceof HTMLSelectElement ? 'change' : 'input', { bubbles: true }))
}

const button = (container: Element, text: string) =>
    Array.from(container.querySelectorAll<HTMLButtonElement>('button')).find((b) => b.textContent?.includes(text))

async function click(element: Element | undefined | null) {
    expect(element).toBeTruthy()
    await act(async () => { (element as HTMLElement).click() })
}

const selects = (container: Element) => Array.from(container.querySelectorAll('select'))
const confirmInput = (container: Element) => container.querySelector<HTMLInputElement>('input[autocomplete="off"]')

/** Preview a restore and resolve with the finished preview job. */
async function preview(container: Element, finished: RestoreJob = job()) {
    api.createRestoreJob.mockResolvedValue({ ...finished, status: 'queued', plan_json: {} })
    api.fetchRestoreJob.mockResolvedValue(finished)
    await click(button(container, 'pages.backups.restore.preview'))
}

async function delayPreview(container: Element) {
    const { promise, resolve } = Promise.withResolvers<RestoreJob>()
    api.createRestoreJob.mockReturnValueOnce(promise)
    await click(button(container, 'pages.backups.restore.preview'))
    return resolve
}

async function confirmedPreview(onTrackingRestore?: (active: boolean) => void) {
    setup()
    const container = await render(undefined, undefined, onTrackingRestore)
    await preview(container)
    await act(async () => setValue(confirmInput(container)!, 'Sonnenhof'))
    return container
}

describe('choosing what to restore', () => {
    it('says so when there is no finished backup, and offers no form', async () => {
        setup({ backups: [backup({ status: 'failed', artifact_available: false })] })
        const container = await render()
        expect(container.textContent).toContain('pages.backups.restore.noBackupsTitle')
        expect(button(container, 'pages.backups.restore.preview')).toBeUndefined()
    })

    it('lists the communities of the chosen backup, and follows it when the backup changes', async () => {
        const small = backup({
            id: 'b2', scope: 'zev',
            manifest_json: { kind: 'backup', scope: 'zev', zevs: [zevEntry('z9', 'Only One')], counts: {} } as unknown as BackupJob['manifest_json'],
        })
        setup({ backups: [backup(), small] })
        const container = await render()
        const [backupSelect, communitySelect] = selects(container)
        expect(Array.from(communitySelect.options).map((o) => o.textContent)).toEqual(['Sonnenhof', 'Bergblick'])
        await act(async () => setValue(backupSelect, 'b2'))
        expect(Array.from(selects(container)[1].options).map((o) => o.textContent)).toEqual(['Only One'])
    })

    it('never offers to restore the whole instance', async () => {
        setup()
        const container = await render()
        expect(container.textContent).toContain('pages.backups.restore.description')
        expect(container.textContent).not.toContain('instance restore')
    })
})

describe('previewing', () => {
    it('discards a delayed response even after switching away and back to the same community', async () => {
        setup()
        const container = await render()
        const finish = await delayPreview(container)
        await act(async () => setValue(selects(container)[1], 'z2'))
        await act(async () => setValue(selects(container)[1], 'z1'))
        const before = api.fetchRestoreJobs.mock.calls.length
        await act(async () => finish(job()))
        expect(api.fetchRestoreJobs.mock.calls.length).toBeGreaterThan(before)
        expect(api.fetchRestoreJob).not.toHaveBeenCalled()
        expect(confirmInput(container)).toBeNull()
        expect(button(container, 'pages.backups.restore.apply')).toBeUndefined()
    })

    it('keeps only the newest preview when the previous request returns after a backup and target change', async () => {
        setup({ backups: [backup(), backup({ id: 'b2' })] })
        const container = await render()
        const finish = await delayPreview(container)
        await act(async () => setValue(selects(container)[0], 'b2'))
        await act(async () => setValue(selects(container)[1], 'z2'))
        const second = job({
            id: 'r2', source_backup_id: 'b2', target_zev_id: 'z2', target_zev_name: 'Bergblick',
            plan_json: plan({ zev: { id: 'z2', name: 'Bergblick', exists_now: true, current_name: 'Bergblick' } }),
        })
        await preview(container, second)
        await act(async () => finish(job()))
        expect(api.fetchRestoreJob).not.toHaveBeenCalledWith('r1')
        await act(async () => setValue(confirmInput(container)!, 'Sonnenhof'))
        expect(button(container, 'pages.backups.restore.apply')?.disabled).toBe(true)
        await act(async () => setValue(confirmInput(container)!, 'Bergblick'))
        api.createRestoreJob.mockResolvedValue({ ...second, id: 'r3', dry_run: false })
        await click(button(container, 'pages.backups.restore.apply'))
        expect(api.createRestoreJob).toHaveBeenLastCalledWith({
            source_backup_id: 'b2', target_zev_id: 'z2', preview_id: 'r2', dry_run: false, force: false, safety_destination_id: disk.id,
        })
    })

    it('pins the preview through a prepend and forgets it permanently on automatic fallback', async () => {
        setup()
        const client = new QueryClient()
        const container = await render(undefined, client)
        await preview(container)
        await act(async () => setValue(confirmInput(container)!, 'Sonnenhof'))
        const newer = backup({ id: 'b2' })
        const refresh = async (rows: BackupJob[]) => {
            await act(async () => { client.setQueryData(queryKeys.backups.jobs(), rows) })
        }
        await refresh([newer, backup()])
        expect(selects(container)[0].value).toBe('b1')
        expect(confirmInput(container)?.value).toBe('Sonnenhof')
        await refresh([newer])
        expect(selects(container)[0].value).toBe('b2')
        expect(confirmInput(container)).toBeNull()
        await refresh([backup()])
        expect(button(container, 'pages.backups.restore.apply')).toBeUndefined()
    })

    it('refuses a created job that belongs to another backup', async () => {
        setup()
        const container = await render()
        await preview(container, job({ source_backup_id: 'b2' }))
        expect(api.fetchRestoreJob).not.toHaveBeenCalled()
        expect(container.textContent).toContain('pages.backups.restore.mismatch')
        expect(confirmInput(container)).toBeNull()
    })

    it('keeps polling a queued preview and retries only the failed read', async () => {
        setup()
        const container = await render()
        api.createRestoreJob.mockResolvedValue(job({ status: 'queued', plan_json: {} }))
        api.fetchRestoreJob.mockRejectedValueOnce(new Error('offline')).mockResolvedValue(job())
        await click(button(container, 'pages.backups.restore.preview'))
        expect(container.querySelector('.warning-banner')?.textContent).toContain('common.refreshError')
        expect(confirmInput(container)).toBeNull()
        await click(button(container, 'common.retry'))
        expect(api.fetchRestoreJob).toHaveBeenLastCalledWith('r1')
        expect(api.createRestoreJob).toHaveBeenCalledTimes(1)
        expect(confirmInput(container)).toBeTruthy()
    })

    it.each([
        job({ id: 'other' }), job({ source_backup_id: 'b2' }), job({ target_zev_id: 'z2' }), job({ dry_run: false }),
        job({ plan_json: plan({ zev: { ...plan().zev, id: 'z2' } }) }),
    ])('rejects a mismatched polled job or plan %#', async (result) => {
        setup()
        const container = await render()
        api.createRestoreJob.mockResolvedValue(job({ status: 'queued', plan_json: {} }))
        api.fetchRestoreJob.mockResolvedValue(result)
        await click(button(container, 'pages.backups.restore.preview'))
        expect(container.textContent).toContain('pages.backups.restore.mismatch')
        expect(button(container, 'pages.backups.restore.apply')).toBeUndefined()
        expect(confirmInput(container)).toBeNull()
    })

    it('asks the server for a dry run of the chosen community and shows the plan it returns', async () => {
        setup()
        const container = await render()
        await preview(container)
        expect(api.createRestoreJob).toHaveBeenCalledWith({ source_backup_id: 'b1', target_zev_id: 'z1', dry_run: true })
        expect(container.textContent).toContain('pages.backups.restore.sections.readings')
        expect(container.textContent).toContain('pages.backups.restore.plan.kept')
        expect(container.textContent).toContain('pages.backups.restore.managementWarning')
        expect(container.textContent).toContain('pages.backups.restore.linkWarning')
        expect(container.textContent).toContain('100')
    })

    it('names accounts that would be left unlinked', async () => {
        setup()
        const container = await render()
        await preview(container, job({ plan_json: plan({ accounts: { relink: 1, missing: ['gone@example.com'] } }) }))
        expect(container.querySelector('.warning-banner')?.textContent).toContain('pages.backups.restore.plan.missingAccountsTitle')
    })

    it('shows a preview error from the server as a toast', async () => {
        setup()
        api.createRestoreJob.mockRejectedValue(new Error('boom'))
        const container = await render()
        await click(button(container, 'pages.backups.restore.preview'))
        expect(pushToast).toHaveBeenCalledWith(expect.any(String), 'error')
    })

    it('reports a restore that was refused, with the reason and the conflicts', async () => {
        setup()
        const container = await render()
        await preview(container, job({
            status: 'failed', error_message: 'The restore was refused: 1 problem(s).', plan_json: plan({ conflicts: [hard], blocked: true }),
        }))
        expect(container.querySelector('.error-banner')?.textContent).toContain('The restore was refused')
        expect(container.textContent).toContain('pages.backups.restore.conflict.meter_id_owned_by_other_zev')
        expect(button(container, 'pages.backups.restore.apply')).toBeUndefined()
    })

    it('lists why a damaged archive was refused', async () => {
        setup()
        const container = await render()
        await preview(container, job({
            status: 'failed', error_message: 'The backup failed verification.', plan_json: { verification_failures: ['stowaway.txt: present but not in the manifest'] },
        }))
        expect(container.textContent).toContain('stowaway.txt')
    })
})

describe('applying', () => {
    it('clears the name, override and safety choice when previewing the same target again', async () => {
        setup()
        const container = await render()
        const conflicts = plan({ conflicts: [soft] })
        await preview(container, job({ plan_json: conflicts }))
        await act(async () => setValue(selects(container)[2], other.id))
        await act(async () => setValue(confirmInput(container)!, 'Sonnenhof'))
        await click(container.querySelector('input[type="checkbox"]'))
        expect(button(container, 'pages.backups.restore.apply')?.disabled).toBe(false)
        await preview(container, job({ id: 'r2', plan_json: conflicts }))
        expect(selects(container)[2].value).toBe(disk.id)
        expect(confirmInput(container)?.value).toBe('')
        expect(container.querySelector<HTMLInputElement>('input[type="checkbox"]')?.checked).toBe(false)
        expect(button(container, 'pages.backups.restore.apply')?.disabled).toBe(true)
    })

    it('reads from a disabled source and requires an enabled destination to apply', async () => {
        setup({ destinations: [{ ...disk, enabled: false }, other] })
        const client = new QueryClient()
        const container = await render(undefined, client)
        await preview(container)
        expect(api.createRestoreJob).toHaveBeenCalledWith({ source_backup_id: 'b1', target_zev_id: 'z1', dry_run: true })
        expect(selects(container)[2].value).toBe(other.id)
        await act(async () => setValue(confirmInput(container)!, 'Sonnenhof'))
        expect(button(container, 'pages.backups.restore.apply')?.disabled).toBe(false)
        await act(async () => { client.setQueryData(queryKeys.backups.destinations(), [{ ...disk, enabled: false }]) })
        expect(confirmInput(container)?.value).toBe('')
        await act(async () => setValue(confirmInput(container)!, 'Sonnenhof'))
        expect(button(container, 'pages.backups.restore.apply')?.disabled).toBe(true)
    })

    it('is not offered until the community\'s name has been typed', async () => {
        setup()
        const container = await render()
        await preview(container)
        const apply = () => button(container, 'pages.backups.restore.apply')!
        expect(apply().disabled).toBe(true)
        await act(async () => setValue(confirmInput(container)!, 'sonnenhof'))
        expect(apply().disabled).toBe(true) // case matters: it is the name being overwritten
        await act(async () => setValue(confirmInput(container)!, 'Sonnenhof'))
        expect(apply().disabled).toBe(false)
    })

    it('starts a real restore with the safety destination, and no force unless asked', async () => {
        const container = await confirmedPreview()
        api.createRestoreJob.mockResolvedValue(job({ id: 'r2', dry_run: false, status: 'queued', plan_json: {} }))
        await click(button(container, 'pages.backups.restore.apply'))
        expect(api.createRestoreJob).toHaveBeenLastCalledWith({
            source_backup_id: 'b1', target_zev_id: 'z1', preview_id: 'r1', dry_run: false, force: false, safety_destination_id: 'd-disk',
        })
    })

    it('keeps preview available but blocks a real restore when its safety backup is blocked', async () => {
        setup()
        const container = await render(blockedStatus)
        await preview(container)
        expect(container.textContent).toContain('pages.backups.restore.blockedByEncryption')
        await act(async () => setValue(confirmInput(container)!, 'Sonnenhof'))
        expect(button(container, 'pages.backups.restore.apply')?.disabled).toBe(true)
        expect(api.createRestoreJob).toHaveBeenCalledTimes(1)
    })

    it('allows a real restore without a safety backup when the community is gone', async () => {
        setup()
        const container = await render(blockedStatus)
        await preview(container, job({ plan_json: plan({ zev: { ...plan().zev, exists_now: false } }) }))
        await act(async () => setValue(confirmInput(container)!, 'Sonnenhof'))
        expect(container.textContent).not.toContain('pages.backups.restore.blockedByEncryption')
        expect(button(container, 'pages.backups.restore.apply')?.disabled).toBe(false)
    })

    it('lets the safety backup go somewhere else', async () => {
        const container = await confirmedPreview()
        const safety = selects(container).find((s) => Array.from(s.options).some((o) => o.textContent === 'offsite'))!
        await act(async () => setValue(safety, 'd-other'))
        expect(confirmInput(container)?.value).toBe('Sonnenhof')
        api.createRestoreJob.mockResolvedValue(job({ id: 'r2', dry_run: false, status: 'queued', plan_json: {} }))
        await click(button(container, 'pages.backups.restore.apply'))
        expect(api.createRestoreJob.mock.calls.at(-1)![0].safety_destination_id).toBe('d-other')
    })

    it('asks for no safety backup when the community no longer exists', async () => {
        setup()
        const container = await render()
        const gone = plan({ zev: { id: 'z1', name: 'Sonnenhof', exists_now: false, current_name: '' } })
        await preview(container, job({ plan_json: gone }))
        expect(container.textContent).not.toContain('pages.backups.restore.safetyDestination')
        expect(container.textContent).toContain('pages.backups.restore.warningNew')
        expect(container.textContent).toContain('pages.backups.restore.managementWarning')
        expect(container.textContent).toContain('pages.backups.restore.linkWarning')
        await act(async () => setValue(confirmInput(container)!, 'Sonnenhof'))
        api.createRestoreJob.mockResolvedValue(job({ id: 'r2', dry_run: false, status: 'queued', plan_json: {} }))
        await click(button(container, 'pages.backups.restore.apply'))
        expect(api.createRestoreJob.mock.calls.at(-1)![0]).not.toHaveProperty('safety_destination_id')
    })

    it('needs the force switch as well when issued invoices or contracts would be lost', async () => {
        setup()
        const container = await render()
        await preview(container, job({ plan_json: plan({ conflicts: [soft] }) }))
        await act(async () => setValue(confirmInput(container)!, 'Sonnenhof'))
        const apply = () => button(container, 'pages.backups.restore.apply')!
        expect(apply().disabled).toBe(true)
        await click(container.querySelector('input[type="checkbox"]'))
        expect(apply().disabled).toBe(false)
        api.createRestoreJob.mockResolvedValue(job({ id: 'r2', dry_run: false, force: true, status: 'queued', plan_json: {} }))
        await click(apply())
        expect(api.createRestoreJob.mock.calls.at(-1)![0].force).toBe(true)
    })

    it('offers no way forward at all past a problem that cannot be overridden', async () => {
        setup()
        const container = await render()
        await preview(container, job({ plan_json: plan({ conflicts: [hard], blocked: true }) }))
        expect(container.textContent).toContain('pages.backups.restore.blocked')
        expect(button(container, 'pages.backups.restore.apply')).toBeUndefined()
        expect(container.querySelector('input[type="checkbox"]')).toBeNull()
    })

    it('preserves a confirmed preview when the server confirms the job was never queued', async () => {
        const container = await confirmedPreview()
        api.createRestoreJob.mockRejectedValueOnce({
            isAxiosError: true, response: { status: 503, data: { code: 'backup_restore_enqueue_failed', detail: 'Rejected.' } },
        })
        await click(button(container, 'pages.backups.restore.apply'))
        expect(pushToast).toHaveBeenCalledWith(expect.any(String), 'error')
        expect(confirmInput(container)?.value).toBe('Sonnenhof')
        api.createRestoreJob.mockResolvedValue(job({ id: 'r2', dry_run: false }))
        api.fetchRestoreJob.mockResolvedValue(job({ id: 'r2', dry_run: false }))
        await click(button(container, 'pages.backups.restore.apply'))
        expect(api.createRestoreJob.mock.calls.map(([input]) => input.preview_id)).toEqual([undefined, 'r1', 'r1'])
    })

    it('checks history after a lost response and never offers to resubmit the same confirmation', async () => {
        const tracking = vi.fn()
        const container = await confirmedPreview(tracking)
        const { promise, reject } = Promise.withResolvers<RestoreJob>()
        api.createRestoreJob.mockReturnValueOnce(promise)
        await click(button(container, 'pages.backups.restore.apply'))
        expect(tracking).toHaveBeenLastCalledWith(true)
        api.fetchRestoreJobs.mockRejectedValueOnce(new Error('offline'))
        await act(async () => reject(new Error('lost response')))
        expect(container.textContent).toContain('pages.backups.restore.uncertain')
        expect(confirmInput(container)).toBeNull()
        expect(button(container, 'pages.backups.restore.preview')?.disabled).toBe(true)
        expect(tracking).toHaveBeenLastCalledWith(true)
        await click(button(container, 'common.retry'))
        expect(button(container, 'pages.backups.restore.preview')?.disabled).toBe(false)
        expect(api.createRestoreJob).toHaveBeenCalledTimes(2)
        await preview(container, job({ id: 'r3' }))
        expect(tracking).toHaveBeenLastCalledWith(false)
    })

    it('clears the confirmation if the server rejects the preview as stale', async () => {
        const container = await confirmedPreview()
        api.createRestoreJob.mockRejectedValueOnce({
            isAxiosError: true, response: { status: 409, data: { code: 'backup_restore_preview_stale', detail: 'Preview again.' } },
        })
        await click(button(container, 'pages.backups.restore.apply'))
        expect(confirmInput(container)).toBeNull()
        expect(button(container, 'pages.backups.restore.preview')?.disabled).toBe(false)
    })

    it.each(['Retry', 'poll'])('keeps an accepted restore locked after a failed status request until %s recovers it', async (via) => {
        if (via === 'poll') vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
        const tracking = vi.fn()
        const container = await confirmedPreview(tracking)
        const finished = job({
            id: 'r2', dry_run: false, plan_json: plan({ restored: { 'zev.Zev': 1, 'metering.MeterReading': 100 }, safety_backup_id: 's1' }),
        })
        api.createRestoreJob.mockResolvedValue({ ...finished, status: 'queued', plan_json: {} })
        api.fetchRestoreJob.mockRejectedValueOnce(new Error('offline')).mockResolvedValue(finished)
        const before = api.fetchBackupJobs.mock.calls.length
        // The safety copy pushes the source off the first page of recent jobs.
        api.fetchBackupJobs.mockResolvedValue([backup({ id: 's1' })])
        await click(button(container, 'pages.backups.restore.apply'))
        expect(tracking).toHaveBeenLastCalledWith(true)
        expect(container.textContent).toContain('pages.backups.restore.restoreRunning')
        expect(button(container, 'pages.backups.restore.preview')?.disabled).toBe(true)
        expect(selects(container).map(select => select.disabled)).toEqual([true, true])
        expect(container.querySelector('.warning-banner')?.textContent).toContain('common.refreshError')
        if (via === 'poll') {
            await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
        } else {
            await click(button(container, 'common.retry'))
        }
        expect(api.createRestoreJob).toHaveBeenCalledTimes(2)
        expect(tracking).toHaveBeenLastCalledWith(true)
        expect(api.fetchRestoreJob).toHaveBeenLastCalledWith('r2')
        expect(selects(container).every(select => !select.disabled)).toBe(true)
        expect(selects(container)[0].value).toBe('s1')
        expect(container.querySelector('.success-banner')?.textContent).toContain('pages.backups.restore.done#101')
        expect(container.querySelector('.success-banner')?.textContent).toContain('pages.backups.restore.safetyTaken')
        expect(api.fetchBackupJobs.mock.calls.length).toBeGreaterThan(before)
    })

    it('refreshes after a restore that finished before the create response even if status is unavailable', async () => {
        const container = await confirmedPreview()
        api.createRestoreJob.mockResolvedValue(job({
            id: 'r2', dry_run: false, plan_json: plan({ restored: { 'zev.Zev': 1 } }),
        }))
        api.fetchRestoreJob.mockRejectedValue(new Error('offline'))
        const before = api.fetchBackupJobs.mock.calls.length
        await click(button(container, 'pages.backups.restore.apply'))
        expect(api.fetchRestoreJob).toHaveBeenCalledWith('r2')
        expect(container.querySelector('.success-banner')?.textContent).toContain('pages.backups.restore.done#1')
        expect(api.fetchBackupJobs.mock.calls.length).toBeGreaterThan(before)
    })

    it('shows the refusal plan without claiming success if the real POST already failed and status is unavailable', async () => {
        const container = await confirmedPreview()
        const before = api.fetchBackupJobs.mock.calls.length
        api.createRestoreJob.mockResolvedValue(job({
            id: 'r2', dry_run: false, status: 'failed', error_message: 'Restore refused', safety_backup_id: 's1',
            plan_json: plan({ conflicts: [hard], blocked: true }),
        }))
        api.fetchRestoreJob.mockRejectedValue(new Error('offline'))
        await click(button(container, 'pages.backups.restore.apply'))
        expect(api.fetchBackupJobs.mock.calls.length).toBeGreaterThan(before)
        expect(container.textContent).toContain('pages.backups.restore.failed')
        expect(container.textContent).toContain('pages.backups.restore.conflict.meter_id_owned_by_other_zev')
        expect(container.textContent).not.toContain('pages.backups.restore.restoredTitle')
        expect(container.querySelector('.success-banner')).toBeNull()
        expect(confirmInput(container)).toBeNull()
    })

    it('goes back to the start when a different community is chosen', async () => {
        setup()
        const container = await render()
        await preview(container)
        expect(confirmInput(container)).toBeTruthy()
        await act(async () => setValue(selects(container)[1], 'z2'))
        expect(confirmInput(container)).toBeNull()
    })
})

describe('history', () => {
    it('sorts restore start times chronologically across the daylight-saving fallback', async () => {
        setup({ history: [
            job({ id: 'older', target_zev_name: 'older', started_at: '2026-10-25T02:30:00+02:00', created_at: '2026-10-25T03:30:00+01:00' }),
            job({ id: 'newer', target_zev_name: 'newer', started_at: null, created_at: '2026-10-25T02:10:00+01:00' }),
        ] })
        const container = await render()
        const communities = () => Array.from(container.querySelectorAll('tbody tr'), (row) => row.children[1].textContent)
        expect(communities()).toEqual(['newer', 'older'])
        await click(button(container, 'pages.backups.restore.columns.when'))
        expect(communities()).toEqual(['older', 'newer'])
    })

    it('sorts failed restores before completed restores on the first status click', async () => {
        setup({ history: (['completed', 'running', 'queued', 'failed'] as const).map((status) => job({ id: status, status })) })
        const container = await render()
        await click(button(container, 'pages.backups.jobs.columns.status'))
        expect(Array.from(container.querySelectorAll('tbody tr'), (row) => row.lastElementChild?.textContent))
            .toEqual(['failed', 'queued', 'running', 'completed'].map((status) => `pages.backups.jobs.status.${status}`))
    })

    it('sorts backups chronologically with undated sources last in either direction', async () => {
        setup({ history: [
            job({ id: 'undated', target_zev_name: 'undated', source_created_at: null, source_description: 'legacy archive' }),
            job({ id: 'old', target_zev_name: 'old', source_created_at: '2026-02-01T00:30:00+02:00' }),
            job({ id: 'new', target_zev_name: 'new', source_created_at: '2026-01-31T23:30:00Z' }),
        ] })
        const container = await render()
        const communities = () => Array.from(container.querySelectorAll('tbody tr'), (row) => row.children[1].textContent)
        await click(button(container, 'pages.backups.restore.columns.backup'))
        expect(communities()).toEqual(['new', 'old', 'undated'])
        await click(button(container, 'pages.backups.restore.columns.backup'))
        expect(communities()).toEqual(['old', 'new', 'undated'])
    })

    it('lists earlier restores with their kind, whether forced, and how they ended', async () => {
        setup({
            history: [
                job({ id: 'h1', dry_run: false, force: true, status: 'failed', error_message: 'The safety backup failed' }),
                job({ id: 'h2', dry_run: true }),
            ],
        })
        const container = await render()
        const rows = container.querySelectorAll('tbody tr')
        expect(rows).toHaveLength(2)
        expect(rows[0].textContent).toContain('pages.backups.restore.kindRestore')
        expect(rows[0].textContent).toContain('pages.backups.restore.forced')
        expect(rows[0].textContent).toContain('The safety backup failed')
        expect(rows[1].textContent).toContain('pages.backups.restore.kindPreview')
    })

    it('is absent when there is none', async () => {
        setup()
        const container = await render()
        expect(container.textContent).not.toContain('pages.backups.restore.history')
    })
})

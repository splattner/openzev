import { waitForCondition } from './helpers/waitForCondition'
import { act, createElement, type ReactNode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryRouter, Outlet, RouterProvider } from 'react-router-dom'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { AppRoutes } from '../src/components/AppRoutes'
import { disableZev, enableZev } from '../src/lib/api/zev'
import { exportZevArchive } from '../src/lib/api/zevTransfer'
import { hasUnsavedZevSettingsDraft } from '../src/lib/zevUnsavedGuard'
import type { Zev, ZevInput } from '../src/types/api'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

function fixtureZev(overrides: Partial<Zev> = {}): Zev {
    return {
        id: 'z1',
        updated_at: '2026-01-01T00:00:00Z',
        name: 'First community',
        start_date: '2025-01-01',
        owner: 7,
        zev_type: 'vzev',
        postal_code: '8000',
        grid_operator: 'EWZ',
        grid_operator_elcom_id: null,
        tariff_source_url: '',
        grid_connection_point: '',
        billing_interval: 'monthly',
        invoice_prefix: 'INV',
        invoice_language: 'de',
        payment_term_days: 30,
        bank_iban: '',
        bank_name: '',
        vat_mode: 'not_registered',
        vat_number: '',
        itemize_tariff_bands: false,
        participant_invoice_access: false,
        notes: '',
        email_subject_template: 'Saved subject',
        email_body_template: '',
        local_tariff_notes: '',
        additional_contract_notes: '',
        ...overrides,
    }
}

const GLOBAL_TEMPLATE = {
    subject: 'Global subject',
    body: 'Global body',
    fields: [{
        group_key: 'invoiceEmail',
        group_title_key: null,
        fields: [{
            variable: '{invoice_number}',
            description_key: 'admin.emailTemplates.fields.invoiceNumber',
            example: 'INV-1',
        }],
    }],
}

const state = vi.hoisted(() => ({
    // A non-admin account managing the selected ZEV, or an admin.
    role: 'user',
    zev: {} as Zev,
    emailError: false,
    updateImpl: null as null | ((id: string, payload: Partial<ZevInput>) => Promise<Zev>),
}))

const updateSpy = vi.hoisted(() => vi.fn())
const emailSpy = vi.hoisted(() => vi.fn())
const toastSpy = vi.hoisted(() => vi.fn())

// The enrolment gate has its own tests (mfa.test.ts); the shell under test
// here is not what is being asserted about.
vi.mock('../src/components/MfaEnrolmentGate', () => ({
    MfaEnrolmentGate: ({ children }: { children: unknown }) => children,
}))

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string, options?: { value?: number }) =>
    key.endsWith('.emailSubjectTooLong') ? key + ' ' + options?.value : key }) }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ isAuthenticated: true, isCurrentSession: () => true, user: { role: state.role, id: 7 } }) }))
vi.mock('../src/components/Layout', () => ({ Layout: () => createElement(Outlet) }))
vi.mock('../src/lib/managedZev', () => {
    const context = {
        ManagedZevProvider: ({ children }: { children: ReactNode }) => children,
        useManagedZev: () => ({
            selectedZevId: state.zev?.id ?? '', selectedZev: state.zev ?? null, isLoading: false,
            relation: state.role === 'admin' ? 'admin' : 'manager',
        }),
    }
    return { ...context, useOptionalManagedZev: context.useManagedZev }
})
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: toastSpy }) }))
vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: { date_format_short: 'dd.MM.yyyy' } }),
    toDayJsDateFormat: () => 'DD.MM.YYYY',
    formatShortDate: (d: string) => d,
    formatDateTime: (d: string) => d,
}))
// Whether the instance has the energy data feature on: the Energy data tab follows it.
const energy = vi.hoisted(() => ({ on: false }))
vi.mock('../src/lib/api/supplementary', () => ({
    fetchEligibleOrNull: async () => (energy.on ? [] : null),
    listSupplementarySources: async () => [],
    fetchZevEligibleSources: async () => ({ zev: 'z', metering_points: [], connection_point: { available: false, source: null } }),
}))
vi.mock('../src/lib/api/live', async (importOriginal) => ({ ...(await importOriginal<typeof import('../src/lib/api/live')>()), fetchLiveEnabled: async () => false }))
vi.mock('../src/lib/api/zev', () => ({
    fetchGridOperators: vi.fn().mockResolvedValue({ operators: [] }),
    fetchGridOperatorSuggestions: vi.fn().mockResolvedValue({ operators: [] }),
    updateZev: (...args: unknown[]) => updateSpy(...args),
    disableZev: vi.fn().mockResolvedValue({}),
    enableZev: vi.fn().mockResolvedValue({}),
}))
vi.mock('../src/lib/api/invoices', () => ({
    fetchEmailTemplate: (...args: unknown[]) => emailSpy(...args),
}))
vi.mock('../src/lib/api/zevTransfer', async () => {
    const { DEFAULT_SECTIONS } = await import('../src/features/zev/transferSections')
    return { fetchTransferSections: async () => DEFAULT_SECTIONS, exportZevArchive: vi.fn() }
})
const auditSpy = vi.hoisted(() => vi.fn())
const sampleEvent = {
    id: 'e1', created_at: '2026-01-01', summary: 'Did something', zev: 'z1', action_category: 'metering',
    action_type: 'metering_point.update', target_display: 'meter', target_type: 'zev.MeteringPoint',
    target_id: 'm1', actor_display: 'owner', status: 'success',
}
vi.mock('../src/lib/api/audit', () => ({
    fetchAuditEvents: (...args: unknown[]) => auditSpy(...args),
    fetchAuditEvent: () => Promise.resolve(sampleEvent),
    fetchAuditFilterOptions: () => Promise.resolve({ zevs: [], actors: [] }),
}))

const cleanups: (() => void)[] = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

beforeEach(() => {
    state.role = 'user'
    state.zev = fixtureZev()
    state.emailError = false
    state.updateImpl = async (id: string, payload: Partial<ZevInput>) => ({
        ...state.zev, ...payload, id, updated_at: '2026-01-02T00:00:00Z',
    }) as Zev
    updateSpy.mockImplementation((id: string, payload: Partial<ZevInput>) => state.updateImpl!(id, payload))
    emailSpy.mockImplementation(async (templateKey: string) => {
        if (state.emailError) {
            throw new Error('template down')
        }
        expect(templateKey).toBe('invoice_email')
        return GLOBAL_TEMPLATE
    })
    auditSpy.mockReset()
    auditSpy.mockResolvedValue({ results: [], count: 0, next: null, previous: null })
    toastSpy.mockClear()
    updateSpy.mockClear()
    emailSpy.mockClear()
})

const routers = new WeakMap<QueryClient, ReturnType<typeof createMemoryRouter>>()

function element(route: string, client: QueryClient) {
    let router = routers.get(client)
    if (!router) {
        router = createMemoryRouter([{ path: '*', element: createElement(AppRoutes) }], { initialEntries: [route] })
        routers.set(client, router)
    }
    return createElement(QueryClientProvider, { client },
        createElement(MantineProvider, null, createElement(RouterProvider, { router })))
}

async function renderAt(route: string, timeout = 5000) {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    cleanups.push(() => { act(() => root.unmount()); client.clear(); container.remove() })
    await act(async () => { root.render(element(route, client)) })
    const field = route.endsWith('/billing') ? 'bank_iban'
        : route.endsWith('/documents') ? 'email_subject_template'
            : route === '/zev-settings' || route.endsWith('/general') ? 'name' : null
    await waitForCondition(() => field
        ? container.querySelector(`[data-zev-field="${field}"] input`) !== null
        : container.querySelector('[role="tab"]') !== null, 'settings panel', timeout)
    await act(async () => {})
    return { container, root, client, router: routers.get(client)! }
}

async function rerender(root: Root, route: string, client: QueryClient) {
    await act(async () => { root.render(element(route, client)) })
    await act(async () => { await routers.get(client)!.navigate(route, { replace: true }) })
    await act(async () => {})
}

function findTab(container: ParentNode, key: string) {
    return Array.from(container.querySelectorAll<HTMLButtonElement>('[role="tab"]'))
        .find((button) => button.textContent?.startsWith(`pages.zevSettings.tabs.${key}`))!
}

async function clickTab(container: ParentNode, key: string) {
    await act(async () => { findTab(container, key).click() })
    await act(async () => {})
}

function setField(el: HTMLInputElement | HTMLTextAreaElement, value: string) {
    const prototype = el instanceof HTMLInputElement ? HTMLInputElement.prototype : HTMLTextAreaElement.prototype
    act(() => {
        Object.getOwnPropertyDescriptor(prototype, 'value')!.set!.call(el, value)
        el.dispatchEvent(new Event('input', { bubbles: true }))
    })
}

async function submitForm(container: ParentNode) {
    await act(async () => {
        container.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    })
    await act(async () => {})
}

async function waitForText(container: ParentNode, text: string) {
    await waitForCondition(() => container.textContent?.includes(text) ?? false, `text ${text}`)
}

async function waitForPendingSave(container: ParentNode) {
    await waitForCondition(() => saveButton(container)?.disabled === true, 'pending save')
}

function saveButton(container: ParentNode) {
    return Array.from(container.querySelectorAll<HTMLButtonElement>('button'))
        .find((button) => button.textContent === 'pages.zevSettings.saveChanges')
}

function saveBar(container: ParentNode) {
    return container.querySelector('.zev-settings-save-bar')
}

function discardButton(container: ParentNode) {
    return Array.from(container.querySelectorAll('button'))
        .find((button) => button.textContent === 'pages.zevSettings.discardChanges')
}

function generalInput(container: ParentNode) {
    return container.querySelector<HTMLInputElement>('[data-zev-field="name"] input')
}

function billingInput(container: ParentNode) {
    return container.querySelector<HTMLInputElement>('[data-zev-field="bank_iban"] input')
}

function subjectInput(container: ParentNode) {
    return container.querySelector<HTMLInputElement>('[data-zev-field="email_subject_template"] input')
}

describe('merged settings tab bookmarks', () => {
    it.each(['access', 'parties'])('preserves context through the %s alias', async (tab) => {
        const { router } = await renderAt(`/zev-settings/${tab}?focus=issuer&from=bookmark#people`, 10_000)
        expect(router.state.location.pathname).toBe('/zev-settings/people')
        expect(router.state.location.search).toBe('?focus=issuer&from=bookmark')
        expect(router.state.location.hash).toBe('#people')
    }, 15_000)
})

describe('the Energy data tab', () => {
    afterEach(() => { energy.on = false })

    it('retains the shared settings draft when cancelling navigation from Energy', async () => {
        energy.on = true
        const { container, router } = await renderAt('/zev-settings/general')
        await waitForCondition(() => !!findTab(container, 'energyData'), 'the energy data tab')
        setField(generalInput(container)!, 'Unsaved name')
        await clickTab(container, 'energyData')
        await waitForText(container, 'supplementary.zev.empty.title')
        const warn = vi.spyOn(console, 'warn')
        try {
            await act(async () => { void router.navigate('/participants') })
            expect(warn).not.toHaveBeenCalledWith(expect.stringContaining('one blocker'))
            expect(router.state.location.pathname).toBe('/zev-settings/energy')
            expect(container.querySelector('[role="dialog"]')?.textContent).toContain('pages.zevSettings.unsavedGuardLeaveMessage')
            await act(async () => {
                Array.from(container.querySelectorAll<HTMLButtonElement>('[role="dialog"] button'))
                    .find(button => button.textContent === 'common.unsavedChanges.keepEditing')!.click()
            })
            await clickTab(container, 'general')
            expect(generalInput(container)?.value).toBe('Unsaved name')
        } finally {
            warn.mockRestore()
        }
    })

    it('is there only while the energy data feature is on', async () => {
        const off = await renderAt('/zev-settings/general')
        expect(findTab(off.container, 'energyData')).toBeUndefined()
        cleanups.splice(0).forEach((cleanup) => cleanup())

        energy.on = true
        const on = await renderAt('/zev-settings/general')
        await waitForCondition(() => findTab(on.container, 'energyData') !== undefined, 'the energy data tab')
    })

    it('opens the community\'s sources, without a save bar', async () => {
        energy.on = true
        const { container, router } = await renderAt('/zev-settings/energy')
        await waitForText(container, 'supplementary.zev.empty.title')

        expect(router.state.location.pathname).toBe('/zev-settings/energy')
        expect(saveBar(container)).toBeNull()
    })
})

describe('ZEV settings routed form', () => {
    it('preserves edits from the root through tabs and saves the shared form', async () => {
        const { container } = await renderAt('/zev-settings')
        setField(generalInput(container)!, 'Unsaved name')
        await clickTab(container, 'billingPayment')
        setField(billingInput(container)!, 'CH9300762011623852957')
        await clickTab(container, 'documentsEmails')
        expect(subjectInput(container)!.value).toBe('Saved subject')
        await clickTab(container, 'auditLog')
        expect(container.textContent).toContain('audit')
        await clickTab(container, 'billingPayment')
        expect(billingInput(container)!.value).toBe('CH9300762011623852957')
        await submitForm(container)
        expect(updateSpy).toHaveBeenCalledTimes(1)
        expect(updateSpy).toHaveBeenCalledWith('z1', {
            name: 'Unsaved name',
            bank_iban: 'CH9300762011623852957',
        })
    })

    it('shows the save bar only while dirty and discards edits across tabs without a request', async () => {
        const { container } = await renderAt('/zev-settings/general')
        expect(saveBar(container)).toBeNull()
        expect(hasUnsavedZevSettingsDraft()).toBe(false)
        expect(saveButton(container)).toBeUndefined()
        setField(generalInput(container)!, 'Unsaved name')
        expect(saveBar(container)).not.toBeNull()
        // The bar names where the edits are, and the tab that holds them carries a marker.
        expect(saveBar(container)!.textContent).toContain('pages.zevSettings.unsavedIn')
        expect(findTab(container, 'general').querySelector('.app-tabs-dot')).not.toBeNull()
        expect(findTab(container, 'billingPayment').querySelector('.app-tabs-dot')).toBeNull()
        expect(hasUnsavedZevSettingsDraft()).toBe(true)
        expect(saveButton(container)).toBeDefined()
        // Typing the value back reads as clean again — no manual flag.
        setField(generalInput(container)!, 'First community')
        expect(saveBar(container)).toBeNull()
        expect(hasUnsavedZevSettingsDraft()).toBe(false)
        expect(saveButton(container)).toBeUndefined()
        // Stage edits on two tabs, including an email reset, then discard.
        setField(generalInput(container)!, 'Unsaved name')
        await clickTab(container, 'documentsEmails')
        const reset = container.querySelector('button[aria-label="pages.zevSettings.emailResetSubject"]')!
        await act(async () => { reset.click() })
        await act(async () => { discardButton(container)!.click() })
        expect(updateSpy).not.toHaveBeenCalled()
        // Discard restores the saved subject, back in customized mode.
        expect(subjectInput(container)!.value).toBe('Saved subject')
        await clickTab(container, 'general')
        expect(generalInput(container)!.value).toBe('First community')
        expect(saveBar(container)).toBeNull()
    })

    it('clears a failed-save message when the draft returns to its baseline', async () => {
        state.updateImpl = async () => { throw new Error('save failed') }
        const { container } = await renderAt('/zev-settings/general')
        setField(generalInput(container)!, 'Unsaved name')
        await submitForm(container)
        await waitForText(container, 'pages.zevSettings.updateFailed')
        setField(generalInput(container)!, 'First community')
        await waitForCondition(() => saveBar(container) === null, 'clean save bar')
    })

    it('describes a live IBAN error with the same id as the save-time error', async () => {
        const { container } = await renderAt('/zev-settings/billing')
        setField(billingInput(container)!, 'invalid')
        expect(billingInput(container)?.getAttribute('aria-describedby')).toBe('zev-settings-field-bank_iban-error')
        expect(container.querySelector('#zev-settings-field-bank_iban-error')?.textContent)
            .toContain('pages.zevSettings.validation.invalidIban')
    })

    it('keeps a dirty draft on same-ZEV refresh but accepts fresh values when clean', async () => {
        const { container, root, client } = await renderAt('/zev-settings/general')
        // Discard with no server change restores the baseline, no request.
        setField(generalInput(container)!, 'Unsaved name')
        await act(async () => { discardButton(container)!.click() })
        expect(generalInput(container)!.value).toBe('First community')
        expect(updateSpy).not.toHaveBeenCalled()
        // A dirty draft survives a same-ZEV refresh carrying newer values.
        setField(generalInput(container)!, 'Unsaved name')
        state.zev = fixtureZev({ name: 'Server rename' })
        await rerender(root, '/zev-settings/general', client)
        expect(generalInput(container)!.value).toBe('Unsaved name')
        expect(container.textContent).toContain('pages.zevSettings.unsavedChanges')
        expect(hasUnsavedZevSettingsDraft()).toBe(true)
        // Discarding cleans the form, so the newer server values are accepted.
        await act(async () => { discardButton(container)!.click() })
        expect(generalInput(container)!.value).toBe('Server rename')
        expect(saveBar(container)).toBeNull()
        // A clean refresh keeps accepting fresh server values.
        state.zev = fixtureZev({ name: 'Server rename 2' })
        await rerender(root, '/zev-settings/general', client)
        expect(generalInput(container)!.value).toBe('Server rename 2')
    })

    it('accepts normalized server values on success and keeps edits on failure', async () => {
        const { container } = await renderAt('/zev-settings/billing')
        state.updateImpl = async (id, payload) => ({
            ...state.zev,
            ...payload,
            id,
            bank_iban: 'CH9300762011623852957',
        }) as Zev
        setField(billingInput(container)!, 'ch93 0076 2011 6238 5295 7')
        await submitForm(container)
        await waitForCondition(() => saveBar(container) === null, 'clean save bar')
        expect(billingInput(container)!.value).toBe('CH9300762011623852957')
        expect(toastSpy).toHaveBeenCalledWith('pages.zevSettings.updateSuccess', 'success')

        state.updateImpl = async () => { throw new Error('nope') }
        setField(billingInput(container)!, 'CH4431999123000889012')
        await submitForm(container)
        await waitForText(container, 'pages.zevSettings.updateFailed')
        expect(billingInput(container)!.value).toBe('CH4431999123000889012')
        expect(saveBar(container)).not.toBeNull()
        // Retry with a working backend persists the kept draft.
        state.updateImpl = async (id, payload) => ({ ...state.zev, ...payload, id }) as Zev
        await submitForm(container)
        expect(updateSpy).toHaveBeenLastCalledWith('z1', expect.objectContaining({
            bank_iban: 'CH4431999123000889012',
        }))
        await waitForCondition(() => saveBar(container) === null, 'clean save bar after retry')
    })

    it('blocks duplicate submits while pending and ignores late responses after a ZEV switch', async () => {
        const { container, root, client } = await renderAt('/zev-settings/general')
        let resolveSave!: (zev: Zev) => void
        state.updateImpl = () => new Promise<Zev>((resolve) => { resolveSave = resolve })
        setField(generalInput(container)!, 'Unsaved name')
        await submitForm(container)
        expect(updateSpy).toHaveBeenCalledTimes(1)
        // Pending state propagates asynchronously; wait for it first.
        await waitForPendingSave(container)
        expect(generalInput(container)?.disabled).toBe(true)
        await submitForm(container)
        expect(updateSpy).toHaveBeenCalledTimes(1)
        await act(async () => { resolveSave({ ...state.zev, name: 'Unsaved name' }) })
        await waitForCondition(() => saveBar(container) === null, 'clean save bar')

        // Second save in flight, then switch communities.
        state.updateImpl = () => new Promise<Zev>((resolve) => { resolveSave = resolve })
        setField(generalInput(container)!, 'Second edit')
        await submitForm(container)
        await waitForPendingSave(container)
        expect(updateSpy).toHaveBeenCalledTimes(2)
        state.zev = fixtureZev({ id: 'z2', name: 'Second community' })
        await rerender(root, '/zev-settings/general', client)
        expect(generalInput(container)!.value).toBe('Second community')
        expect(generalInput(container)!.disabled).toBe(false)
        setField(generalInput(container)!, 'New community edit')
        await act(async () => { resolveSave({ ...fixtureZev(), name: 'Second edit' }) })
        expect(generalInput(container)!.value).toBe('New community edit')
        expect(saveBar(container)).not.toBeNull()
        expect(container.querySelector('.error-banner')).toBeNull()
    })

    it('rejects a stale refetch after save but accepts a newer server revision', async () => {
        const { container, root, client } = await renderAt('/zev-settings/general')
        setField(generalInput(container)!, 'Saved name')
        await submitForm(container)
        await waitForCondition(() => saveBar(container) === null, 'clean save bar')
        expect(generalInput(container)!.value).toBe('Saved name')

        state.zev = fixtureZev({ name: 'Stale name', updated_at: '2026-01-01T00:00:00Z' })
        await rerender(root, '/zev-settings/general', client)
        expect(generalInput(container)!.value).toBe('Saved name')

        state.zev = fixtureZev({ name: 'Later edit', updated_at: '2026-01-03T00:00:00Z' })
        await rerender(root, '/zev-settings/general', client)
        expect(generalInput(container)!.value).toBe('Later edit')
    })

    it('labels email sources independently and stages reset without a request', async () => {
        const { container } = await renderAt('/zev-settings/documents')
        // Subject customized, body on the platform default — independent badges.
        // The preview comes from the async template query; wait for it.
        await waitForCondition(
            () => container.textContent?.includes('Global body') ?? false,
            'body default preview',
        )
        const badges = Array.from(container.querySelectorAll('.badge')).map((badge) => badge.textContent)
        expect(badges).toContain('templates.source.zev')
        expect(badges).toContain('templates.source.platform')
        // Resetting the subject leaves the body alone and issues no request.
        await act(async () => {
            container.querySelector('button[aria-label="pages.zevSettings.emailResetSubject"]')!.click()
        })
        expect(container.querySelector('input')).toBeNull()
        expect(container.querySelector('[data-zev-field="email_subject_template"] .badge')?.textContent)
            .toBe('templates.source.zev')
        expect(container.querySelector('[data-zev-field="email_subject_template"] .template-source')?.textContent)
            .toContain('pages.zevSettings.emailInheritanceOnSave')
        expect(updateSpy).not.toHaveBeenCalled()
        await act(async () => { discardButton(container)!.click() })
        expect(subjectInput(container)!.value).toBe('Saved subject')
        expect(container.querySelector('[data-zev-field="email_subject_template"] .badge')?.textContent)
            .toBe('templates.source.zev')
        await act(async () => {
            container.querySelector('button[aria-label="pages.zevSettings.emailResetSubject"]')!.click()
        })
        // Customize seeds the editor with the platform text for real editing.
        await act(async () => {
            container.querySelector('button[aria-label="pages.zevSettings.emailCustomizeSubject"]')!.click()
        })
        expect(subjectInput(container)!.value).toBe('Global subject')
        expect(container.textContent).toContain('templates.source.zev')
        await act(async () => {
            container.querySelector('button[aria-label="pages.zevSettings.emailResetSubject"]')!.click()
        })
        await submitForm(container)
        expect(updateSpy).toHaveBeenCalledWith('z1', expect.objectContaining({ email_subject_template: '' }))
        await waitForCondition(() => saveBar(container) === null, 'saved email reset')
        expect(container.querySelector('[data-zev-field="email_subject_template"] .badge')?.textContent)
            .toBe('templates.source.platform')
    })

    it('returns to Documents for an oversized email subject and accepts 500 Unicode characters', async () => {
        const { container } = await renderAt('/zev-settings/documents')
        const subject = '📄'.repeat(500)
        setField(subjectInput(container)!, subject + 'x')
        await clickTab(container, 'general')
        await submitForm(container)
        await waitForText(container, 'pages.zevSettings.validation.emailSubjectTooLong 500')
        expect(updateSpy).not.toHaveBeenCalled()
        expect(subjectInput(container)!.getAttribute('aria-invalid')).toBe('true')
        expect(subjectInput(container)!.value).toBe(subject + 'x')
        await waitForCondition(() => document.activeElement === subjectInput(container), 'focus on the oversized subject')
        setField(subjectInput(container)!, ' ' + subject + ' ')
        await submitForm(container)
        expect(updateSpy).toHaveBeenCalledWith('z1', expect.objectContaining({ email_subject_template: ' ' + subject + ' ' }))
    })

    it('returns an inherited field to its preview after discarding customization', async () => {
        const { container } = await renderAt('/zev-settings/documents')
        await waitForCondition(() => container.textContent?.includes('Global body') ?? false, 'body default preview')
        await act(async () => {
            container.querySelector<HTMLButtonElement>('button[aria-label="pages.zevSettings.emailCustomizeBody"]')!.click()
        })
        const editor = container.querySelector<HTMLTextAreaElement>('[data-zev-field="email_body_template"] textarea')!
        setField(editor, 'Draft body')
        await act(async () => { discardButton(container)!.click() })
        expect(container.querySelector('[data-zev-field="email_body_template"] textarea')).toBeNull()
        expect(container.querySelector('[data-zev-field="email_body_template"] .zev-email-default-preview')?.textContent).toBe('Global body')
        expect(updateSpy).not.toHaveBeenCalled()
    })

    it('shows the platform default after saving an emptied custom editor', async () => {
        const { container } = await renderAt('/zev-settings/documents')
        setField(subjectInput(container)!, '')
        await submitForm(container)
        await waitForCondition(() => saveBar(container) === null, 'clean save bar')
        expect(subjectInput(container)).toBeNull()
        expect(container.querySelector('button[aria-label="pages.zevSettings.emailCustomizeSubject"]')).not.toBeNull()
    })

    it('groups the documents tab into invoice email, contract PDF and internal notes', async () => {
        const { container } = await renderAt('/zev-settings/documents')
        const captions = Array.from(container.querySelectorAll('.form-section-header')).map(node => node.textContent)
        expect(captions).toEqual([
            'pages.zevSettings.sections.invoiceEmail',
            'pages.zevSettings.sections.contractPdf',
            'pages.zevSettings.sections.notes',
        ])
        expect(container.querySelector('h3')).toBeNull()
        // The notes say where they show; the two contract fields are labelled, not captioned.
        expect(container.textContent).toContain('pages.zevSettings.fields.notesHint')
        expect(container.querySelector('[data-zev-field="local_tariff_notes"] > span')?.textContent)
            .toBe('pages.zevSettings.fields.localTariffNotes')
    })

    it('loads the platform fallback for owners and stays editable when it fails', async () => {
        const { container } = await renderAt('/zev-settings/documents')
        // The default is asked for in the community's invoice language.
        expect(emailSpy).toHaveBeenCalledWith('invoice_email', 'de')
        await waitForCondition(
            () => container.textContent?.includes('Global body') ?? false,
            'owner fallback preview',
        )

        state.emailError = true
        const { container: failed } = await renderAt('/zev-settings/documents')
        await waitForText(failed, 'pages.zevSettings.emailTemplateLoadError')
        await clickTab(failed, 'general')
        const input = generalInput(failed)!
        setField(input, 'Still editable')
        await submitForm(failed)
        expect(updateSpy).toHaveBeenCalledWith('z1', expect.objectContaining({ name: 'Still editable' }))
    })

    it('locks every control for disabled-ZEV owners but not for admins', async () => {
        state.zev = fixtureZev({ disabled_at: '2026-01-01T00:00:00Z' })
        const { container } = await renderAt('/zev-settings/general')
        // The notice is a shared `Notice`, not a banner with inline styles.
        const banner = container.querySelector('.warning-banner')!
        expect(banner.getAttribute('role')).toBe('status')
        expect(banner.hasAttribute('style')).toBe(false)
        expect(generalInput(container)?.disabled).toBe(true)
        expect(saveButton(container)).toBeUndefined()
        await clickTab(container, 'documentsEmails')
        const subject = subjectInput(container)!
        expect(subject.disabled).toBe(true)
        expect(container.querySelector('button[aria-label="pages.zevSettings.emailResetSubject"]')).toBeNull()

        state.role = 'admin'
        const { container: admin } = await renderAt('/zev-settings/general')
        expect(generalInput(admin)?.disabled).toBe(false)
    })

    it('blocks an invalid save on the same tab and focuses the field', async () => {
        const { container } = await renderAt('/zev-settings/billing')
        setField(billingInput(container)!, 'not-an-iban')
        await submitForm(container)
        expect(updateSpy).not.toHaveBeenCalled()
        expect(document.activeElement).toBe(billingInput(container))
        expect(container.textContent).toContain('pages.zevSettings.validation.invalidIban')
        expect(saveBar(container)).not.toBeNull()
        // Editing the field drops its stale message; a fixed value saves.
        setField(billingInput(container)!, 'CH9300762011623852957')
        expect(container.textContent).not.toContain('pages.zevSettings.validation.invalidIban')
        await submitForm(container)
        expect(updateSpy).toHaveBeenCalledTimes(1)
    })

    it('jumps to the invalid field on another tab when saving', async () => {
        const { container } = await renderAt('/zev-settings/general')
        setField(generalInput(container)!, '')
        await clickTab(container, 'billingPayment')
        await submitForm(container)
        expect(updateSpy).not.toHaveBeenCalled()
        // Back on General with the name focused and flagged.
        expect(generalInput(container)).not.toBeNull()
        expect(document.activeElement).toBe(generalInput(container))
        expect(container.textContent).toContain('pages.zevSettings.validation.requiredName')
    })

    it('routes server-side field errors to their tab and focuses the field', async () => {
        state.updateImpl = async () => {
            throw { isAxiosError: true, response: { data: { bank_iban: ['Enter a valid IBAN.'] } } }
        }
        const { container } = await renderAt('/zev-settings/general')
        setField(generalInput(container)!, 'Unsaved name')
        await submitForm(container)
        expect(updateSpy).toHaveBeenCalledTimes(1)
        // The billing field opens with its server message, focused.
        await waitForCondition(() => billingInput(container) !== null, 'billing tab after field error')
        expect(document.activeElement).toBe(billingInput(container))
        expect(container.textContent).toContain('Enter a valid IBAN.')
        expect(container.querySelector('.error-banner')).not.toBeNull()
    })

    it.each([
        ['documents', 'email_subject_template', 'input'],
        ['general', 'email_subject_template', 'input'],
        ['documents', 'email_body_template', 'textarea'],
        ['general', 'email_body_template', 'textarea'],
    ])('focuses the enabled %s → %s editor after a rejected save', async (tab, field, selector) => {
        state.zev = fixtureZev({ email_body_template: 'Saved body' })
        let rejectSave!: (reason: unknown) => void
        state.updateImpl = () => new Promise<Zev>((_resolve, reject) => { rejectSave = reject })
        const { container } = await renderAt(`/zev-settings/${tab}`)
        const edited = tab === 'general' ? generalInput(container)! : subjectInput(container)!
        setField(edited, 'Unsaved edit')
        await act(async () => { saveButton(container)!.click() })
        await waitForPendingSave(container)
        expect(edited.disabled).toBe(true)
        await act(async () => {
            rejectSave({ isAxiosError: true, response: { data: { [field]: ['Invalid email text.'] } } })
        })
        await waitForCondition(() => {
            const editor = container.querySelector(`[data-zev-field="${field}"] ${selector}`)
            return editor !== null && document.activeElement === editor
        }, 'focus on the invalid email editor')
        const editor = document.activeElement as HTMLInputElement | HTMLTextAreaElement
        expect(editor.disabled).toBe(false)
        expect(editor.getAttribute('aria-invalid')).toBe('true')
        expect(document.getElementById(editor.getAttribute('aria-describedby')!)?.textContent)
            .toBe('Invalid email text.')
        expect(subjectInput(container)!.value).toBe(tab === 'general' ? 'Saved subject' : 'Unsaved edit')
    })

    it.each([
        ['tariff_source_url', 'tariff_source_url', 'input'],
        ['grid_operator_elcom_id', 'grid_operator', 'input'],
        ['invoice_prefix', 'invoice_prefix', 'input'],
        ['itemize_tariff_bands', 'itemize_tariff_bands', 'input'],
        ['notes', 'notes', 'textarea'],
        ['start_date', 'start_date', 'button[data-dates-input]'],
    ])('shows and associates a server %s error with its editable control', async (field, anchor, selector) => {
        state.updateImpl = async () => {
            throw { isAxiosError: true, response: { data: { [field]: ['Correct this value.'] } } }
        }
        const { container } = await renderAt('/zev-settings/general')
        setField(generalInput(container)!, 'Unsaved name')
        await submitForm(container)
        await waitForCondition(() => {
            const control = container.querySelector(`[data-zev-field="${anchor}"] ${selector}`)
            return control !== null && document.activeElement === control
        }, 'focus on the field with a server error')
        const control = document.activeElement!
        expect(control.getAttribute('aria-invalid')).toBe('true')
        const describedBy = control.getAttribute('aria-describedby')!.split(' ')
        expect(describedBy.some((id) => document.getElementById(id)?.textContent === 'Correct this value.')).toBe(true)
        if (field === 'tariff_source_url') {
            setField(control as HTMLInputElement, 'https://example.com/tariffs.csv')
            expect(control.getAttribute('aria-invalid')).not.toBe('true')
            expect(container.querySelector('#zev-settings-field-tariff_source_url-error')).toBeNull()
        }
    })

    it('shows a server email error beside its default field', async () => {
        state.zev = fixtureZev({ email_subject_template: '' })
        state.updateImpl = async () => {
            throw { isAxiosError: true, response: { data: { email_subject_template: ['Invalid subject.'] } } }
        }
        const { container } = await renderAt('/zev-settings/general')
        setField(generalInput(container)!, 'Unsaved name')
        await submitForm(container)
        await waitForText(container, 'Invalid subject.')
        const customize = container.querySelector<HTMLButtonElement>(
            'button[aria-label="pages.zevSettings.emailCustomizeSubject"]',
        )!
        expect(customize.getAttribute('aria-describedby')).toBe('zev-settings-email-subject-error')
        expect(container.querySelector('#zev-settings-email-subject-error')?.textContent).toBe('Invalid subject.')
        expect(document.activeElement).toBe(customize)
    })

    it('keeps save actions on audit and export while a draft exists', async () => {
        const { container, router } = await renderAt('/zev-settings/general')
        await act(async () => { await router.navigate('/zev-settings/general?from=bookmark#draft', { replace: true }) })
        setField(generalInput(container)!, 'Unsaved name')
        await clickTab(container, 'exportTransfer')
        expect(saveBar(container)).not.toBeNull()
        expect(saveButton(container)).toBeDefined()
        const exportButton = Array.from(container.querySelectorAll('button')).find(button => button.textContent?.includes('zevTransfer.exportAction'))!
        expect(exportButton.classList.contains('button-secondary')).toBe(true)
        // No in-panel detour link: the tab strip is the way to Audit.
        expect(container.querySelector('a[href*="/zev-settings/audit"]')).toBeNull()
        await clickTab(container, 'auditLog')
        expect(router.state.location.search).toBe('?from=bookmark')
        expect(router.state.location.hash).toBe('#draft')
        expect(container.textContent).toContain('audit')
        expect(saveBar(container)).not.toBeNull()
        // No detour link: the bar saves the whole draft in place.
        expect(container.textContent).not.toContain('pages.zevSettings.unsavedNoticeLink')
        await act(async () => { saveButton(container)!.click() })
        expect(updateSpy).toHaveBeenCalledTimes(1)
        expect(updateSpy).toHaveBeenCalledWith('z1', expect.objectContaining({ name: 'Unsaved name' }))
        await waitForCondition(() => saveBar(container) === null, 'clean save bar after audit save')
    })

    describe.each([
        { role: 'user', action: 'disable', request: disableZev, disabled_at: null },
        { role: 'admin', action: 'enable', request: enableZev, disabled_at: '2026-01-01T00:00:00Z' },
    ])('$role confirming $action', ({ role, action, request, disabled_at }) => {
        const route = '/zev-settings/export'
        afterEach(() => onlineManager.setOnline(true))

        async function submit(offline = false) {
            state.role = role
            state.zev = fixtureZev({ disabled_at })
            vi.mocked(request).mockClear()
            const page = await renderAt(route)
            page.client.setQueryData(['zev', 'list'], [state.zev])
            if (offline) onlineManager.setOnline(false)
            const button = Array.from(page.container.querySelectorAll('button'))
                .find(item => item.textContent === `pages.zevSettings.lifecycle.${action}Action`)!
            await act(async () => { button.click() })
            if (action === 'disable') {
                await act(async () => { document.querySelector<HTMLButtonElement>('[role="dialog"] .button-danger')!.click() })
            }
            return page
        }

        it('refuses the paused request after switching communities', async () => {
            const { root, client } = await submit(true)
            const [mutation] = client.getMutationCache().getAll()
            expect(mutation.state.isPaused).toBe(true)
            state.zev = fixtureZev({ id: 'z2', name: 'Second community', disabled_at })
            await rerender(root, route, client)
            await act(async () => { onlineManager.setOnline(true); await client.resumePausedMutations() })
            expect(request).not.toHaveBeenCalled()
            expect(mutation.state.status).toBe('error')
            expect(client.getQueryState(['zev', 'list'])?.isInvalidated).toBe(false)
            expect(toastSpy).not.toHaveBeenCalled()
        })

        it('refreshes the list and reports success for the original community', async () => {
            const saved = fixtureZev({ disabled_at: disabled_at ? null : '2026-01-02T00:00:00Z' })
            vi.mocked(request).mockResolvedValueOnce(saved)
            const { root, client } = await submit()
            expect(request).toHaveBeenCalledWith('z1')
            expect(client.getQueryData(['zev', 'list'])).toEqual([saved])
            expect(client.getQueryState(['zev', 'list'])?.isInvalidated).toBe(true)
            state.zev = saved
            await rerender(root, route, client)
            expect(toastSpy).toHaveBeenCalledWith(`pages.zevSettings.lifecycle.${action}Success`, 'success')
        })
    })

    it('says once what deactivating does and who can undo it, on the card and in the confirmation', async () => {
        const { container } = await renderAt('/zev-settings/export')
        const card = Array.from(container.querySelectorAll('section.card'))
            .find((section) => section.textContent?.includes('pages.zevSettings.lifecycle.disableSectionTitle'))!
        // A manager cannot reactivate: the card says who can, not "at any time".
        expect(card.textContent).toContain('pages.zevSettings.lifecycle.disableEffects')
        expect(card.textContent).toContain('pages.zevSettings.lifecycle.reactivationNote')
        expect(card.textContent).not.toContain('pages.zevSettings.lifecycle.reactivationAdmin')
        // Quiet until confirmed: the solid red button is the confirmation's.
        const disable = card.querySelector('button')!
        expect(disable.classList.contains('button-destructive')).toBe(true)
        expect(disable.classList.contains('button-danger')).toBe(false)
        await act(async () => { disable.click() })
        const dialog = document.querySelector('[role="dialog"]')!
        expect(dialog.textContent).toContain('pages.zevSettings.lifecycle.reactivationNote')
        expect(dialog.textContent).toContain('pages.zevSettings.lifecycle.disableEffects')
    })

    it('tells an admin they can reactivate, and shows them the way to import', async () => {
        state.role = 'admin'
        const { container } = await renderAt('/zev-settings/export')
        expect(container.textContent).toContain('pages.zevSettings.lifecycle.reactivationAdmin')
        expect(container.textContent).not.toContain('pages.zevSettings.lifecycle.reactivationNote')
        expect(container.querySelector('a[href="/admin/zevs"]')?.textContent).toBe('zevTransfer.importLink')
    })

    it('does not repeat the export action as its heading, and offers no import link to a manager', async () => {
        const { container } = await renderAt('/zev-settings/export')
        const headings = Array.from(container.querySelectorAll('h3')).map((heading) => heading.textContent)
        expect(headings).toContain('zevTransfer.archiveTitle')
        expect(headings).not.toContain('zevTransfer.exportTitle')
        expect(container.textContent).toContain('zevTransfer.importNote')
        expect(container.querySelector('a[href="/admin/zevs"]')).toBeNull()
    })

    it('protects the settings draft with the export dialog open and aborts a discarded download', async () => {
        const { container, router } = await renderAt('/zev-settings/general')
        const click = async (label: string) => {
            const button = Array.from(container.querySelectorAll('button')).find(item => item.textContent === label)!
            await act(async () => { button.click() })
        }
        setField(generalInput(container)!, 'Unsaved name')
        await clickTab(container, 'exportTransfer')
        await click('zevTransfer.exportAction')
        await act(async () => { void router.navigate('/participants') })
        expect(container.textContent).toContain('pages.zevSettings.unsavedGuardLeaveMessage')
        await click('common.unsavedChanges.keepEditing')

        vi.mocked(exportZevArchive).mockReturnValueOnce(new Promise(() => {}))
        await click('zevTransfer.download')
        await waitForCondition(() => !!container.querySelector('[aria-busy="true"][role="dialog"]'), 'busy export')
        const signal = vi.mocked(exportZevArchive).mock.lastCall?.[2]
        await act(async () => { void router.navigate('/zev-settings/general') })
        expect(container.textContent).toContain('common.unsavedChanges.messageSaving')
        await click('common.unsavedChanges.discard')
        await waitForCondition(() => !!generalInput(container), 'returned to settings')
        expect(signal?.aborted).toBe(true)
        expect(container.querySelector('[role="dialog"]')).toBeNull()
        expect(generalInput(container)?.value).toBe('Unsaved name')
    })

    it('associates the save action with the active form', async () => {
        const { container } = await renderAt('/zev-settings/general')
        setField(generalInput(container)!, 'Unsaved name')
        expect(container.querySelector('form')?.noValidate).toBe(true)
        expect(saveButton(container)?.type).toBe('submit')
        expect(saveButton(container)?.form).toBe(container.querySelector('form'))
        await clickTab(container, 'auditLog')
        expect(saveButton(container)?.type).toBe('button')
    })

    it('cancels browser unloads only while dirty', async () => {
        const { container } = await renderAt('/zev-settings/general')
        const clean = new Event('beforeunload', { cancelable: true })
        window.dispatchEvent(clean)
        expect(clean.defaultPrevented).toBe(false)
        setField(generalInput(container)!, 'Unsaved name')
        const dirty = new Event('beforeunload', { cancelable: true })
        window.dispatchEvent(dirty)
        expect(dirty.defaultPrevented).toBe(true)
    })

    it('confirms before leaving settings with an unsaved draft', async () => {
        const { container, router } = await renderAt('/zev-settings/general')
        setField(generalInput(container)!, 'Unsaved name')
        await act(async () => { void router.navigate('/participants') })
        expect(router.state.location.pathname).toBe('/zev-settings/general')
        expect(container.querySelector('[role="dialog"]')?.textContent)
            .toContain('pages.zevSettings.unsavedGuardLeaveMessage')
        await act(async () => {
            Array.from(container.querySelectorAll<HTMLButtonElement>('[role="dialog"] button'))
                .find((button) => button.textContent === 'common.unsavedChanges.keepEditing')!.click()
        })
        expect(generalInput(container)?.value).toBe('Unsaved name')
        expect(router.state.location.pathname).toBe('/zev-settings/general')
        await act(async () => { void router.navigate('/participants') })
        await act(async () => {
            Array.from(container.querySelectorAll<HTMLButtonElement>('[role="dialog"] button'))
                .find((button) => button.textContent === 'common.unsavedChanges.discard')!.click()
        })
        await waitForCondition(() => router.state.location.pathname === '/participants', 'navigation after confirmation')
    })
})

it('switching the settings community from audit page three remounts its first page and closes details', async () => {
    auditSpy.mockResolvedValue({ results: [sampleEvent], count: 150, next: 'next', previous: 'previous' })
    const route = '/zev-settings/audit'
    const { container, root, client } = await renderAt(route)
    const next = () => Array.from(container.querySelectorAll('button')).find(b => b.textContent === 'pages.auditLogs.pagination.next')!
    await waitForCondition(() => !!next(), 'audit next')
    await act(async () => { next().click() })
    await waitForCondition(() => auditSpy.mock.calls.at(-1)?.[0].page === 2, 'page two')
    await waitForCondition(() => !!next(), 'next after page two')
    await act(async () => { next().click() })
    await waitForCondition(() => auditSpy.mock.calls.at(-1)?.[0].page === 3, 'page three')
    await waitForCondition(() => !!container.querySelector('tbody tr'), 'page three rows')
    await act(async () => { (container.querySelector('tbody tr') as HTMLElement).click() })
    await waitForCondition(() => !!document.querySelector('.detail-pane'), 'event pane')
    const input = container.querySelector('input')!
    input.dataset.auditMounted = 'yes'
    const before = auditSpy.mock.calls.length
    state.zev = fixtureZev({ id: 'z2', name: 'Second community' })
    await rerender(root, route, client)
    await waitForCondition(() => auditSpy.mock.calls.slice(before).some(([f]) => f.zev === 'z2'), 'new scope')
    await waitForCondition(() => !document.querySelector('.detail-pane'), 'closed scope pane')
    const calls = auditSpy.mock.calls.slice(before).map(([f]) => ({ zev: f.zev, page: f.page }))
    const remounted = !container.querySelector('[data-audit-mounted="yes"]')
    expect(calls).toEqual([{ zev: 'z2', page: 1 }])
    expect(remounted).toBe(true)
})

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { act } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { MantineProvider } from '@mantine/core'
import { ToastProvider } from '../src/lib/toast'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ZevListPage } from '../src/pages/ZevListPage'
import { setInputValue as changeInput } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'
import type { Zev } from '../src/types/api'

/** Admin ZEV creation wizard — bank fields. */
vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (k: string, options?: { number?: number; name?: string }) => options?.name ? `${k}: ${options.name}` : options?.number ? `${k}:${options.number}` : k,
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
} as Zev

const fetchZevsMock = vi.fn(() => Promise.resolve([ZEV]))
const createZevWithOwnerMock = vi.fn()
vi.mock('../src/lib/api/zev', async (importOriginal) => ({
    ...(await importOriginal<Record<string, unknown>>()),
    fetchZevs: () => fetchZevsMock(),
    fetchParticipants: () => Promise.resolve([]),
    fetchGridOperators: () => Promise.resolve({ operators: [], source: '', cube: '', licence: '', period: '', fetched_on: '' }),
    createZevWithOwner: (...args: unknown[]) => createZevWithOwnerMock(...args),
    updateZev: vi.fn(),
}))

const fetchUsersMock = vi.fn(() => Promise.resolve([] as unknown[]))
vi.mock('../src/lib/api/auth', () => ({
    fetchUsers: () => fetchUsersMock(),
}))

vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }),
    formatShortDate: (d: string) => d,
    toDayJsDateFormat: () => 'DD.MM.YYYY',
}))

vi.mock('../src/components/ConfirmDialog', () => ({
    ConfirmDialog: () => null,
    useConfirmDialog: () => ({
        dialog: null,
        confirm: vi.fn(),
        handleConfirm: vi.fn(),
        handleCancel: vi.fn(),
        isLoading: false,
    }),
}))

beforeEach(() => {
    fetchZevsMock.mockReset()
})

function setInputValue(input: HTMLInputElement, value: string) {
    act(() => changeInput(input, value))
}

async function flush() {
    await act(async () => {
        await new Promise((resolve) => setTimeout(resolve, 0))
    })
}

async function renderZevListPage() {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    await act(async () => {
        root.render(
            createElement(
                MemoryRouter,
                null,
                createElement(
                    MantineProvider,
                    null,
                    createElement(
                        ToastProvider,
                        null,
                        createElement(
                            QueryClientProvider,
                            { client: new QueryClient({ defaultOptions: { queries: { retry: false } } }) },
                            createElement(ZevListPage),
                        ),
                    ),
                ),
            ),
        )
    })
    await flush()
    return { container, root }
}

function clickButton(container: HTMLElement, label: string): HTMLButtonElement {
    const button = Array.from(container.querySelectorAll('button')).find((b) =>
        b.textContent?.includes(label),
    )
    if (!button) throw new Error(`button not found: ${label}`)
    return button as HTMLButtonElement
}

async function fillRequiredStepOneInputs(container: HTMLElement) {
    // start_date is prefilled with today; zev_type/billing_interval have defaults.
    const nameInput = container.querySelector<HTMLInputElement>('input[name="name"]')!
    setInputValue(nameInput, 'IBAN ZEV')
    await flush()
}

async function fillRequiredOwnerInputs(container: HTMLElement) {
    const firstName = container.querySelector<HTMLInputElement>('input[name="first_name"]')!
    const lastName = container.querySelector<HTMLInputElement>('input[name="last_name"]')!
    const email = container.querySelector<HTMLInputElement>('input[name="email"]')!
    setInputValue(firstName, 'Oscar')
    setInputValue(lastName, 'Owner')
    setInputValue(email, 'oscar@example.com')
    await flush()
}

async function fillMeterId(container: HTMLElement) {
    const meterIdInput = container.querySelector<HTMLInputElement>('input[name="meter_id"]')!
    setInputValue(meterIdInput, 'METER-1')
    await flush()
}

function meterIdInputs(container: HTMLElement): HTMLInputElement[] {
    return Array.from(container.querySelectorAll<HTMLInputElement>('[data-testid="wizard-metering-point-row"] input[name="meter_id"]'))
}

/** The last step has exactly one Done, and it closes the wizard. */
async function closeWithDone(container: HTMLElement) {
    const done = [...container.querySelectorAll('button')].filter((button) => button.textContent === 'common.done')
    expect(done).toHaveLength(1)
    await act(async () => { done[0].click() })
    await flush()
    expect(container.textContent).not.toContain('pages.zevs.wizard.titleDone')
}

async function walkToReview(container: HTMLElement) {
    await act(async () => {
        clickButton(container, 'pages.zevs.wizard.next').click()
    })
    await fillRequiredOwnerInputs(container)
    await act(async () => {
        clickButton(container, 'pages.zevs.wizard.next').click()
    })
    await fillMeterId(container)
    await act(async () => {
        clickButton(container, 'pages.zevs.wizard.next').click()
    })
}

describe('ZevListPage creation wizard — bank fields', () => {
    beforeEach(() => {
        createZevWithOwnerMock.mockClear()
    })

    it('puts Edit before Manage and keeps both actions attached to the community', async () => {
        const { container, root } = await renderZevListPage()
        try {
            const buttons = container.querySelectorAll<HTMLButtonElement>('tbody tr .actions-cell button')
            expect(buttons[0].getAttribute('aria-label')).toBe('common.editNamed: Muster ZEV')
            expect(buttons[1].textContent).toBe('pages.zevs.manage')
            await act(async () => buttons[1].click())
            expect(mockSetSelectedZevId).toHaveBeenCalledWith('z1')
            expect(mockNavigate).toHaveBeenCalledWith('/')
            await act(async () => buttons[0].click())
            expect(container.querySelector<HTMLInputElement>('[role="dialog"] input')!.value).toBe('Muster ZEV')
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })

    it('sends bank_iban and bank_name to createZevWithOwner', async () => {
        createZevWithOwnerMock.mockResolvedValue({
            zev: { id: 'z-new', name: 'IBAN ZEV' },
            owner: { id: 2, username: 'owa', temporary_password: 'pw' },
            owner_participant_id: 'p1',
            metering_points: [{ id: 'm1', meter_id: 'METER-1' }],
        })
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => {
                clickButton(container, 'pages.zevs.newZev').click()
            })
            await fillRequiredStepOneInputs(container)
            await act(async () => {
                clickButton(container, 'pages.zevs.wizard.next').click()
            })
            await fillRequiredOwnerInputs(container)
            setInputValue(container.querySelector<HTMLInputElement>('input[name="address_line1"]')!, 'Example 1')
            setInputValue(container.querySelector<HTMLInputElement>('input[name="postal_code"]')!, '8000')
            setInputValue(container.querySelector<HTMLInputElement>('input[name="city"]')!, 'Zurich')
            const ibanInput = container.querySelector<HTMLInputElement>('input[name="bank_iban"]')!
            const bankNameInput = container.querySelector<HTMLInputElement>('input[name="bank_name"]')!
            const address = container.querySelector<HTMLInputElement>('input[name="address_line1"]')!
            expect(ibanInput.compareDocumentPosition(address) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
            expect(address.required).toBe(false)
            setInputValue(ibanInput, 'CH93 0076 2011 6238 5295 7')
            setInputValue(bankNameInput, 'Demo Bank')
            await flush()
            expect(address.required).toBe(true)
            await act(async () => {
                clickButton(container, 'pages.zevs.wizard.next').click()
            })
            await fillMeterId(container)
            await act(async () => {
                clickButton(container, 'pages.zevs.wizard.next').click()
            })

            const review = Array.from(container.querySelectorAll('.card')).find((card) =>
                card.textContent?.includes('pages.zevs.wizard.reviewIban'),
            )
            if (!review) throw new Error('review card not found')
            expect(review.textContent).toContain('pages.zevs.wizard.reviewIban')
            expect(review.textContent).toContain('CH93 0076 2011 6238 5295 7')

            await act(async () => {
                clickButton(container, 'pages.zevs.wizard.createZev').click()
            })
            await flush()

            expect(createZevWithOwnerMock).toHaveBeenCalledTimes(1)
            const payload = createZevWithOwnerMock.mock.calls[0][0]
            expect(payload.bank_iban).toBe('CH9300762011623852957')
            expect(payload.bank_name).toBe('Demo Bank')
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })

    it('sends empty bank fields and shows the review dash when left blank', async () => {
        createZevWithOwnerMock.mockResolvedValue({
            zev: { id: 'z-new', name: 'Blank ZEV' },
            owner: { id: 3, username: 'owb', temporary_password: 'pw' },
            owner_participant_id: 'p2',
            metering_points: [{ id: 'm2', meter_id: 'METER-2' }],
        })
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => {
                clickButton(container, 'pages.zevs.newZev').click()
            })
            await fillRequiredStepOneInputs(container)

            await walkToReview(container)

            const review = Array.from(container.querySelectorAll('.card')).find((card) =>
                card.textContent?.includes('pages.zevs.wizard.reviewIban'),
            )
            if (!review) throw new Error('review card not found')
            expect(review.textContent).toContain('pages.zevs.wizard.reviewIban')
            expect(review.textContent).toContain('–')

            await act(async () => {
                clickButton(container, 'pages.zevs.wizard.createZev').click()
            })
            await flush()

            expect(createZevWithOwnerMock).toHaveBeenCalledTimes(1)
            const payload = createZevWithOwnerMock.mock.calls[0][0]
            expect(payload.bank_iban).toBe('')
            expect(payload.bank_name).toBe('')
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })

    it('reports identity and address errors together and clears only the IBAN requirements', async () => {
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => clickButton(container, 'pages.zevs.newZev').click())
            await fillRequiredStepOneInputs(container)
            const next = () => act(async () => clickButton(container, 'pages.zevs.wizard.next').click())
            await next()
            const field = (name: string) => container.querySelector<HTMLInputElement>(`input[name="${name}"]`)!
            setInputValue(field('email'), 'invalid')
            setInputValue(field('bank_iban'), 'CH9300762011623852957')
            await next()
            expect(document.activeElement).toBe(field('first_name'))
            expect(field('first_name').closest('label')?.textContent).toContain('common.required')
            expect(field('email').closest('label')?.textContent).toContain('account.emailChange.invalidEmail')
            expect(container.querySelectorAll('[aria-invalid="true"]')).toHaveLength(6)
            setInputValue(field('bank_iban'), '')
            expect(field('city').hasAttribute('aria-invalid')).toBe(false)
            expect(container.querySelectorAll('[aria-invalid="true"]')).toHaveLength(3)
            await fillRequiredOwnerInputs(container)
            expect(container.querySelector('[aria-invalid="true"]')).toBeNull()
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })

    it('rejects an invalid IBAN on the owner step and does not advance', async () => {
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => { clickButton(container, 'pages.zevs.newZev').click() })
            await fillRequiredStepOneInputs(container)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            await fillRequiredOwnerInputs(container)
            setInputValue(container.querySelector<HTMLInputElement>('input[name="address_line1"]')!, 'Example 1')
            setInputValue(container.querySelector<HTMLInputElement>('input[name="postal_code"]')!, '8000')
            setInputValue(container.querySelector<HTMLInputElement>('input[name="city"]')!, 'Zurich')
            setInputValue(container.querySelector<HTMLInputElement>('input[name="bank_iban"]')!, 'not-an-iban')
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            await flush()
            const iban = container.querySelector('input[name="bank_iban"]')
            expect(document.activeElement).toBe(iban)
            expect(iban?.closest('label')?.textContent).toContain('pages.zevs.validation.invalidIban')
            expect(createZevWithOwnerMock).not.toHaveBeenCalled()
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })

    it('rejects a bank IBAN without a payment recipient address and does not advance', async () => {
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => { clickButton(container, 'pages.zevs.newZev').click() })
            await fillRequiredStepOneInputs(container)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            await fillRequiredOwnerInputs(container)
            setInputValue(container.querySelector<HTMLInputElement>('input[name="bank_iban"]')!, 'CH9300762011623852957')
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            await flush()
            const address = container.querySelector<HTMLInputElement>('input[name="address_line1"]')!
            expect(document.activeElement).toBe(address)
            expect(address.closest('label')?.textContent).toContain('pages.zevs.validation.ownerAddressRequiredForIban')
            expect(container.querySelectorAll('[aria-invalid="true"]')).toHaveLength(3)
            setInputValue(address, 'Example 1')
            expect(address.hasAttribute('aria-invalid')).toBe(false)
            setInputValue(container.querySelector<HTMLInputElement>('input[name="bank_iban"]')!, '')
            expect(container.querySelector('[aria-invalid="true"]')).toBeNull()
            expect(createZevWithOwnerMock).not.toHaveBeenCalled()
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })

    it('retains typed meter text when Advancing (type then Weiter)', async () => {
        createZevWithOwnerMock.mockResolvedValue({
            zev: { id: 'z-x', name: 'Meter ZEV' },
            owner: { id: 9, username: 'met', temporary_password: 'pw' },
            owner_participant_id: 'p9',
            metering_points: [{ id: 'm9', meter_id: 'METER-NEW' }],
        })
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => { clickButton(container, 'pages.zevs.newZev').click() })
            await fillRequiredStepOneInputs(container)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            await fillRequiredOwnerInputs(container)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            // Step 3 starts with one empty row that is edited in place.
            const meterIdInput = container.querySelector<HTMLInputElement>('input[name="meter_id"]')!
            setInputValue(meterIdInput, 'METER-NEW')
            await flush()
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            const review = Array.from(container.querySelectorAll('.card')).find((card) =>
                card.textContent?.includes('pages.zevs.wizard.reviewMeteringPoints'),
            )
            if (!review) throw new Error('review card not found')
            expect(review.textContent).toContain('METER-NEW')
            expect(review.querySelector('ul')).toBeNull()
            expect(createZevWithOwnerMock).not.toHaveBeenCalled() // still review step (next created below)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.createZev').click() })
            await flush()
            expect(createZevWithOwnerMock).toHaveBeenCalledTimes(1)
            const payload = createZevWithOwnerMock.mock.calls[0][0]
            expect(payload.metering_points.map((p: { meter_id: string }) => p.meter_id)).toContain('METER-NEW')
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })

    it('edits the correct metering point and deletes without row-shift side effects', async () => {
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => { clickButton(container, 'pages.zevs.newZev').click() })
            await fillRequiredStepOneInputs(container)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            await fillRequiredOwnerInputs(container)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            setInputValue(meterIdInputs(container)[0], 'METER-A')
            await act(async () => { clickButton(container, 'pages.zevs.wizard.addMeteringPoint').click() })
            setInputValue(meterIdInputs(container)[1], 'METER-B')
            await flush()
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            const review = Array.from(container.querySelectorAll('.card')).find((card) =>
                card.textContent?.includes('pages.zevs.wizard.reviewMeteringPoints'),
            )
            expect(review?.querySelectorAll('li')).toHaveLength(2)
            expect(review?.textContent).toContain('METER-A')
            expect(review?.textContent).toContain('METER-B')
            await act(async () => { clickButton(container, 'pages.zevs.wizard.back').click() })
            await flush()
            expect(meterIdInputs(container).map((input) => input.value)).toEqual(['METER-A', 'METER-B'])
            const deleteButtons = Array.from(container.querySelectorAll<HTMLButtonElement>('[data-testid="wizard-metering-point-row"] button')).filter((b) =>
                b.getAttribute('aria-label')?.startsWith('pages.zevs.wizard.removeMeteringPoint:'),
            )
            expect(deleteButtons.map((button) => button.getAttribute('aria-label'))).toEqual([
                'pages.zevs.wizard.removeMeteringPoint:1',
                'pages.zevs.wizard.removeMeteringPoint:2',
            ])
            expect(deleteButtons.every((button) => button.textContent === '' && !button.disabled)).toBe(true)
            expect(deleteButtons.every((button) => button.classList.contains('button-danger') && !button.classList.contains('button-ghost'))).toBe(true)
            await act(async () => { deleteButtons[0].click() })
            await flush()
            expect(meterIdInputs(container).map((input) => input.value)).toEqual(['METER-B'])
            expect(container.querySelector('[aria-label^="pages.zevs.wizard.removeMeteringPoint"]')).toBeNull()
            expect(document.activeElement).toBe(meterIdInputs(container)[0])
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })

    it('keeps every row visible and flags only the row without a meter ID', async () => {
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => { clickButton(container, 'pages.zevs.newZev').click() })
            await fillRequiredStepOneInputs(container)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            await fillRequiredOwnerInputs(container)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            // The prefilled first row stays empty; the ID goes into an added row.
            await act(async () => { clickButton(container, 'pages.zevs.wizard.addMeteringPoint').click() })
            setInputValue(meterIdInputs(container)[1], 'METER-2')
            await flush()
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            await flush()

            expect(container.textContent).toContain('pages.zevs.validation.meterIdRequired')
            const inputs = meterIdInputs(container)
            expect(inputs.map((input) => input.value)).toEqual(['', 'METER-2'])
            expect(inputs[0].getAttribute('aria-invalid')).toBe('true')
            expect(inputs[1].getAttribute('aria-invalid')).toBe(null)

            setInputValue(inputs[0], 'METER-1')
            await flush()
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            const review = Array.from(container.querySelectorAll('.card')).find((card) =>
                card.textContent?.includes('pages.zevs.wizard.reviewMeteringPoints'),
            )
            expect(review?.textContent).toContain('METER-1')
            expect(review?.textContent).toContain('METER-2')
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })

    it('rejects the same meter ID twice', async () => {
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => { clickButton(container, 'pages.zevs.newZev').click() })
            await fillRequiredStepOneInputs(container)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            await fillRequiredOwnerInputs(container)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            setInputValue(meterIdInputs(container)[0], 'METER-1')
            await act(async () => { clickButton(container, 'pages.zevs.wizard.addMeteringPoint').click() })
            setInputValue(meterIdInputs(container)[1], ' METER-1 ')
            await flush()
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            await flush()

            expect(container.textContent).toContain('pages.zevs.validation.meterIdDuplicate')
            const inputs = meterIdInputs(container)
            expect(inputs[0].getAttribute('aria-invalid')).toBe(null)
            expect(inputs[1].getAttribute('aria-invalid')).toBe('true')
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })
})

describe('ZevListPage creation wizard — existing account as owner', () => {
    beforeEach(() => {
        createZevWithOwnerMock.mockClear()
        fetchUsersMock.mockReset()
        fetchUsersMock.mockResolvedValue([
            { id: 7, username: 'erika', email: 'erika@example.com', first_name: 'Erika', last_name: 'Muster', role: 'user' },
            { id: 1, username: 'boss', email: 'boss@example.com', first_name: 'Ad', last_name: 'Min', role: 'admin' },
        ])
    })

    it('explains an offline account lookup and resumes it after reconnecting', async () => {
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => clickButton(container, 'pages.zevs.newZev').click())
            await fillRequiredStepOneInputs(container)
            await act(async () => clickButton(container, 'pages.zevs.wizard.next').click())
            onlineManager.setOnline(false)
            await act(async () => container.querySelectorAll<HTMLInputElement>('input[name="owner_mode"]')[1].click())
            expect(container.textContent).toContain('common.offlineLoad')
            expect(fetchUsersMock).not.toHaveBeenCalled()
            await act(async () => onlineManager.setOnline(true))
            await waitForCondition(() => !!container.textContent?.includes('Erika Muster'), 'account options')
            expect(container.textContent).not.toContain('common.offlineLoad')
            expect(clickButton(container, 'pages.zevs.wizard.next').disabled).toBe(false)
        } finally {
            onlineManager.setOnline(true)
            act(() => root.unmount())
            container.remove()
        }
    })

    it('can retry a failed account lookup without leaving the owner step', async () => {
        fetchUsersMock.mockRejectedValueOnce(new Error('offline'))
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => clickButton(container, 'pages.zevs.newZev').click())
            await fillRequiredStepOneInputs(container)
            await act(async () => clickButton(container, 'pages.zevs.wizard.next').click())
            await act(async () => container.querySelectorAll<HTMLInputElement>('input[name="owner_mode"]')[1].click())
            await waitForCondition(() => !!container.textContent?.includes('pages.accounts.loadFailed'), 'account lookup error')
            expect(container.querySelector('[name="owner_account"]')).toBeNull()
            await act(async () => clickButton(container, 'common.retry').click())
            await waitForCondition(() => !!container.textContent?.includes('Erika Muster'), 'account options')
            expect(container.textContent).not.toContain('pages.accounts.loadFailed')
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })

    it('sends the chosen account without new-person identity and shows no temporary password', async () => {
        createZevWithOwnerMock.mockResolvedValue({
            zev: { id: 'z-new', name: 'Existing ZEV' },
            owner: { id: 7, username: 'erika', temporary_password: null, existing_account: true },
            owner_participant_id: 'p3',
            metering_points: [{ id: 'm3', meter_id: 'METER-1' }],
        })
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => { clickButton(container, 'pages.zevs.newZev').click() })
            await fillRequiredStepOneInputs(container)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })

            await act(async () => {
                container.querySelectorAll<HTMLInputElement>('input[name="owner_mode"]')[1].click()
            })
            await flush()
            expect(container.querySelector('input[name="first_name"]')).toBe(null)
            const select = container.querySelector<HTMLSelectElement>('select[name="owner_account"]')!
            const labels = Array.from(select.options).map((option) => option.textContent)
            expect(labels).toContain('Erika Muster (erika@example.com)')
            expect(labels.join()).not.toContain('boss@example.com')

            // An account must be chosen before moving on.
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            expect(document.activeElement).toBe(select)
            expect(select.closest('label')?.textContent).toContain('pages.zevs.validation.ownerAccountRequired')

            await act(async () => {
                Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')!.set!.call(select, '7')
                select.dispatchEvent(new Event('change', { bubbles: true }))
            })
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            await fillMeterId(container)
            await act(async () => { clickButton(container, 'pages.zevs.wizard.next').click() })
            expect(container.textContent).toContain('Erika Muster (erika@example.com)')

            await act(async () => { clickButton(container, 'pages.zevs.wizard.createZev').click() })
            await flush()

            expect(createZevWithOwnerMock).toHaveBeenCalledTimes(1)
            expect(createZevWithOwnerMock.mock.calls[0][0].owner.account).toBe(7)
            expect(container.textContent).toContain('pages.zevs.wizard.createdExistingAccount')
            expect(container.textContent).not.toContain('pages.zevs.wizard.passwordLabel')
            await closeWithDone(container)
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })

    it('keeps the review editable and queues no creation when submitted offline', async () => {
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => clickButton(container, 'pages.zevs.newZev').click())
            await fillRequiredStepOneInputs(container)
            await walkToReview(container)
            onlineManager.setOnline(false)
            await act(async () => clickButton(container, 'pages.zevs.wizard.createZev').click())
            expect(container.textContent).toContain('common.offlineSave')
            expect(clickButton(container, 'pages.zevs.wizard.back').disabled).toBe(false)
            expect(clickButton(container, 'common.cancel').disabled).toBe(false)
            await act(async () => onlineManager.setOnline(true))
            expect(createZevWithOwnerMock).not.toHaveBeenCalled()
        } finally {
            onlineManager.setOnline(true)
            act(() => root.unmount())
            container.remove()
        }
    })

    it('keeps review open during creation and lets a failed request retry with the same new person', async () => {
        let reject!: (error: Error) => void
        createZevWithOwnerMock.mockReturnValueOnce(new Promise((_, fail) => { reject = fail }))
        createZevWithOwnerMock.mockResolvedValue({
            zev: { id: 'z-new', name: 'New ZEV' },
            owner: { id: 8, username: 'oscar', temporary_password: 'pw', existing_account: false },
            owner_participant_id: 'p4',
            metering_points: [{ id: 'm4', meter_id: 'METER-1' }],
        })
        const { container, root } = await renderZevListPage()
        try {
            await act(async () => { clickButton(container, 'pages.zevs.newZev').click() })
            await fillRequiredStepOneInputs(container)
            await walkToReview(container)
            await act(async () => clickButton(container, 'pages.zevs.wizard.createZev').click())
            await waitForCondition(() => clickButton(container, 'pages.zevs.wizard.back').disabled, 'pending creation')
            expect(clickButton(container, 'common.cancel').disabled).toBe(true)
            expect(clickButton(container, 'pages.zevs.wizard.creating').disabled).toBe(true)
            await act(async () => reject(new Error('offline')))
            await waitForCondition(() => !!container.textContent?.includes('pages.zevs.wizard.createZev'), 'retry')
            fetchZevsMock.mockRejectedValueOnce(new Error('refresh failed'))
            await act(async () => clickButton(container, 'pages.zevs.wizard.createZev').click())
            await waitForCondition(() => !!container.querySelector('[data-testid="zev-owner-password"]'), 'temporary password')

            await waitForCondition(() => !!container.textContent?.includes('common.refreshError'), 'failed list refresh')
            expect(createZevWithOwnerMock).toHaveBeenCalledTimes(2)
            expect(createZevWithOwnerMock.mock.calls[0][0]).toEqual(createZevWithOwnerMock.mock.calls[1][0])
            expect(createZevWithOwnerMock.mock.calls[0][0].owner.account).toBeUndefined()
            expect(container.querySelector('[data-testid="zev-owner-password"]')!.textContent).toBe('pw')
            expect(container.textContent).toContain('oscar')
            // Username and password each have their own Copy; the wizard's footer Done is the one primary.
            const primaries = [...container.querySelectorAll('.form-modal button.button-primary')].map((button) => button.textContent)
            expect([...container.querySelectorAll('button')].filter((button) => button.textContent === 'common.copy')).toHaveLength(2)
            expect(primaries).toEqual(['common.done'])
            await closeWithDone(container)
        } finally {
            act(() => root.unmount())
            container.remove()
        }
    })
})

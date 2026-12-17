import { MantineProvider } from '@mantine/core'
import { act, createElement, type ComponentProps } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ParticipantCardsSection } from '../src/features/participants/ParticipantCardsSection'
import i18n from '../src/i18n'
import { waitForCondition } from './helpers/waitForCondition'

type Props = ComponentProps<typeof ParticipantCardsSection>
type Card = Props['participantCards'][number]

function card(overrides: Partial<Card['participant']> = {}): Card {
    return {
        participant: {
            id: 'anna', zev: 'zev-1', user: null, first_name: 'Anna', last_name: 'Example', email: '',
            valid_from: '2026-01-01', allocation_weight: '1', ...overrides,
        },
        validityState: 'current', displayName: 'Anna Example', address: '', issues: [], roles: [],
    }
}

let container: HTMLDivElement
let root: ReturnType<typeof createRoot>
beforeEach(async () => {
    await i18n.changeLanguage('en')
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
})
afterEach(() => { act(() => root.unmount()); container.remove() })

function render(entry: Card, overrides: Partial<Props> = {}) {
    const props: Props = {
        participantCards: [entry], filteredParticipants: [entry],
        settings: { date_format_short: 'yyyy-MM-dd', date_format_long: 'yyyy-MM-dd', date_time_format: 'yyyy-MM-dd HH:mm', updated_at: '' },
        onOpenCreateModal: vi.fn(), onClearFilters: vi.fn(), onStartEdit: vi.fn(), onDownloadContract: vi.fn(), onDeliverContract: vi.fn(),
        onExportData: vi.fn(),
        onSendOnboardingLink: vi.fn(), onCopyOnboardingLink: vi.fn(), onRevokeOnboardingLink: vi.fn(), onConfirmDelete: vi.fn(), onConfirmAnonymize: vi.fn(),
        onLinkAccount: vi.fn(), onUnlinkAccount: vi.fn(), canLinkAccount: false, canUnlinkAccount: false, accountActionPending: false,
        onboardingLinkPending: false, removalPending: false, readOnly: false,
        ...overrides,
    }
    act(() => root.render(createElement(MantineProvider, null, createElement(MemoryRouter, null, createElement(ParticipantCardsSection, props)))))
}

/** Opens the row menu and returns its items by their visible label. */
async function openMenu() {
    await act(async () => container.querySelector<HTMLButtonElement>(`button[aria-label="${i18n.t('pages.participants.moreActions')}"]`)!.click())
    await waitForCondition(() => document.querySelector('[role="menu"] [role="menuitem"]') !== null, 'the row menu')
    const menu = document.querySelector<HTMLElement>('[role="menu"]')!
    return (label: string) => {
        const item = Array.from(menu.querySelectorAll<HTMLButtonElement>('[role="menuitem"]'))
            .find((element) => (element.querySelector('.action-menu-item-label') ?? element).textContent === i18n.t(label))
        if (!item) throw new Error(`No menu item ${label}`)
        return item
    }
}
const unavailable = (item: HTMLElement) => item.getAttribute('aria-disabled') === 'true'

it('offers an ended membership export only with management access', async () => {
    const entry = card({ valid_to: '2026-01-31' })
    entry.validityState = 'ended'
    const onExportData = vi.fn()
    render(entry, { readOnly: true, onExportData })
    expect(container.querySelector(`button[aria-label="${i18n.t('pages.participants.moreActions')}"]`)).toBeNull()
    render(entry, { onExportData })
    const action = (await openMenu())('pages.participants.dataExport.action')
    await act(async () => action.click())
    expect(onExportData).toHaveBeenCalledWith(entry.participant)
})

it('says why the link cannot be sent while the email address is missing, and still offers copying', async () => {
    render(card())
    const item = await openMenu()
    const send = item('pages.participants.sendOnboardingLink')
    expect(unavailable(send)).toBe(true)
    expect(send.textContent).toContain(i18n.t('pages.participants.sendOnboardingLinkNeedsEmail'))
    const copy = item('pages.participants.copyOnboardingLink')
    expect(unavailable(copy)).toBe(false)
    expect(copy.disabled).toBe(false)
})

it('offers sending without a reason once there is an email address', async () => {
    render(card({ email: 'anna@example.test' }))
    const send = (await openMenu())('pages.participants.sendOnboardingLink')
    expect(unavailable(send)).toBe(false)
    expect(send.textContent).toBe(i18n.t('pages.participants.sendOnboardingLink'))
})

it('marks revoking the link as destructive and hands over the name for its confirmation', async () => {
    const onRevokeOnboardingLink = vi.fn()
    render(card({ onboarding_status: 'sent' }), { onRevokeOnboardingLink })
    const revoke = (await openMenu())('pages.participants.revokeOnboardingLink')
    expect(revoke.classList.contains('action-menu-item-danger')).toBe(true)
    await act(async () => revoke.click())
    expect(onRevokeOnboardingLink).toHaveBeenCalledWith('anna', 'Anna Example')
})

it.each(['open_invoices', 'open_credits', 'unbilled_periods', 'unbilled_charges', 'unverified_charges'] as const)('explains both refusals on a departed participant with %s', async blocker => {
    const onConfirmDelete = vi.fn()
    const onConfirmAnonymize = vi.fn()
    render({
        ...card({ deletion_blocker: 'accounting_history', anonymization_blocker: blocker }),
        validityState: 'ended',
    }, { onConfirmDelete, onConfirmAnonymize })
    const item = await openMenu()
    const remove = item('common.delete')
    const anonymize = item('pages.participants.anonymize.action')
    expect(unavailable(remove)).toBe(true)
    expect(remove.textContent).toContain(i18n.t('pages.participants.blockers.accounting_history'))
    expect(unavailable(anonymize)).toBe(true)
    expect(anonymize.textContent).toContain(i18n.t(`pages.participants.blockers.${blocker}`))
    await act(async () => { remove.click(); anonymize.click() })
    expect(onConfirmDelete).not.toHaveBeenCalled()
    expect(onConfirmAnonymize).not.toHaveBeenCalled()
})

it('offers anonymisation separately from protected deletion after settlement', async () => {
    const onConfirmAnonymize = vi.fn()
    const entry = card({ deletion_blocker: 'accounting_history', anonymization_blocker: null })
    render({ ...entry, validityState: 'ended' }, { onConfirmAnonymize })
    const item = await openMenu()
    expect(unavailable(item('common.delete'))).toBe(true)
    await act(async () => item('pages.participants.anonymize.action').click())
    expect(onConfirmAnonymize).toHaveBeenCalledWith(entry.participant)
})

it('allows deleting a current mistaken entry without offering anonymisation', async () => {
    const onConfirmDelete = vi.fn()
    const entry = card({ deletion_blocker: null })
    render(entry, { onConfirmDelete })
    const item = await openMenu()
    expect(document.querySelector('[role="menu"]')!.textContent).not.toContain(i18n.t('pages.participants.anonymize.action'))
    await act(async () => item('common.delete').click())
    expect(onConfirmDelete).toHaveBeenCalledWith(entry.participant, entry.displayName)
})

it('replaces editing and issuing actions with an anonymised status', () => {
    render({ ...card({ anonymized_at: '2026-10-01T10:00:00Z', has_issued_contract: false }), validityState: 'ended' })
    const row = container.querySelector('#participant-row-anna')!
    expect(row.textContent).toContain(i18n.t('pages.participants.anonymize.status'))
    expect(row.querySelector('button')).toBeNull()
})

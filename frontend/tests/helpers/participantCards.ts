import { createElement, type ComponentProps } from 'react'
import { vi } from 'vitest'
import { ParticipantCardsSection } from '../../src/features/participants/ParticipantCardsSection'

type Props = ComponentProps<typeof ParticipantCardsSection>
type Card = Props['participantCards'][number]

export function card(overrides: Partial<Card['participant']> = {}): Card {
    return {
        participant: {
            id: 'anna', zev: 'zev-1', user: null, first_name: 'Anna', last_name: 'Example', email: '',
            valid_from: '2026-01-01', allocation_weight: '1', ...overrides,
        },
        validityState: 'current', displayName: 'Anna Example', address: '', issues: [], roles: [],
    }
}

export function participantCards(entry: Card = card(), overrides: Partial<Props> = {}) {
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
    return createElement(ParticipantCardsSection, props)
}

import type { Participant } from '../types/api'

/** The name a participant is billed under: an organisation's name, or the person's (with title). */
export function formatParticipantName(participant: Participant, titleLabel?: string): string {
    if (participant.kind === 'organisation' && participant.organisation_name) return participant.organisation_name
    return [titleLabel, participant.first_name, participant.last_name].filter(Boolean).join(' ')
}

/** Identify parties with multiple participations before filtering the list. */
export function repeatedParties(partyIds: (string | undefined)[]): ReadonlySet<string> {
    const seen = new Set<string>()
    const repeated = new Set<string>()
    for (const party of partyIds) {
        if (!party) continue
        if (seen.has(party)) repeated.add(party)
        seen.add(party)
    }
    return repeated
}

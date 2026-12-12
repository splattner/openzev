import type { Membership, User } from '../types/api'

/**
 * A community grant or managing role takes precedence over participation. A participant counts
 * as former only after every linked participation ends.
 */
export type CommunityRelation = 'admin' | 'manager' | 'viewer' | 'participant' | 'former'

export function relationOf(membership: Membership): CommunityRelation {
    if (membership.access) return membership.access
    return membership.participants.some((row) => row.live) ? 'participant' : 'former'
}

/** Every participant row ID the account holds across communities, current or ended. */
export function ownParticipantIds(user: Pick<User, 'memberships'> | null | undefined): Set<string> {
    const ids = new Set<string>()
    for (const membership of user?.memberships ?? []) {
        for (const row of membership.participants ?? []) ids.add(row.id)
    }
    return ids
}

/** Label a cross-community page only when every result belongs to the same community. */
export function soleCommunityName(user: Pick<User, 'memberships'> | null | undefined): string | undefined {
    const memberships = user?.memberships ?? []
    return memberships.length === 1 ? memberships[0].zev_name : undefined
}

/** Selected community name, falling back to the switcher entry for participants. */
export function selectedCommunityName({ selectedZev, entries, selectedZevId }: {
    selectedZev?: { name: string } | null
    entries?: ReadonlyArray<{ id: string; name: string }>
    selectedZevId?: string
}): string | undefined {
    return selectedZev?.name ?? entries?.find((entry) => entry.id === selectedZevId)?.name
}

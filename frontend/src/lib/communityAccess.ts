import { useTranslation } from 'react-i18next'
import { useAuth } from './auth'
import { useOptionalManagedZev } from './managedZev'
import { relationOf, type CommunityRelation } from './membership'
import type { User } from '../types/api'

/**
 * The shell follows the selected community. Former participants keep their document inbox
 * without access to live community data.
 */
export type ShellRole = CommunityRelation | 'none'

export function shellRoleFor(user: Pick<User, 'role'> | null | undefined, relation?: CommunityRelation): ShellRole {
    if (!user) return 'none'
    if (user.role === 'admin') return 'admin'
    return relation ?? 'none'
}

/** Mirror self-setup eligibility for ordinary accounts. A viewer or participant may still create a ZEV. */
export function canResumeSignup(user: User | null): boolean {
    return user?.role === 'user' && !user.impersonated_by && !user.must_change_password
        && Boolean(user.may_create_zev) && user.memberships !== undefined
        && !user.memberships.some(m => m.access === 'manager' && !m.zev_disabled)
}

export interface CommunityAccess {
    shellRole: ShellRole
    /** Show the selected community's management view (read): admin, manager, viewer. */
    isZevScope: boolean
    /** Role capability: admin or manager. Does not consider whether the selected community permits writes. */
    canManage: boolean
    /** Effective write availability in the selected community: role capability plus community state. */
    canWriteSelectedCommunity: boolean
    /** Includes former participants, who retain access to delivered documents. */
    isParticipantScope: boolean
    isAdmin: boolean
}

export function accessFor(shellRole: ShellRole): CommunityAccess {
    const canManage = shellRole === 'admin' || shellRole === 'manager'
    const isAdmin = shellRole === 'admin'
    return {
        shellRole,
        isZevScope: shellRole === 'admin' || shellRole === 'manager' || shellRole === 'viewer',
        canManage,
        // Callers with a resolved community must also check its disabled state.
        canWriteSelectedCommunity: canManage,
        isParticipantScope: shellRole === 'participant' || shellRole === 'former',
        isAdmin,
    }
}

/** Managers need a loaded, active community to write. Admins can also edit disabled communities. */
export function canWriteInSelectedCommunity(
    access: Pick<CommunityAccess, 'canManage' | 'isAdmin'>,
    selectedZev: { disabled_at?: string | null } | null | undefined,
): boolean {
    return access.canManage && (access.isAdmin || (!!selectedZev && !selectedZev.disabled_at))
}

export function useCommunityAccess(): CommunityAccess {
    const auth = useAuth()
    // The outer authentication route runs before ManagedZevProvider mounts.
    const managed = useOptionalManagedZev()
    const base = accessFor(shellRoleFor(auth.user, managed?.relation))
    return {
        ...base,
        canWriteSelectedCommunity: canWriteInSelectedCommunity(base, managed?.selectedZev ?? null),
    }
}

/**
 * The account's relation to a given community — for pages about one record
 * (an invoice) that may belong to a community other than the selected one.
 * `undefined` when the account holds nothing there.
 */
export function relationToZev(user: User | null | undefined, zevId: string | null | undefined): CommunityRelation | undefined {
    if (!user) return undefined
    if (user.role === 'admin') return 'admin'
    const membership = zevId ? user.memberships?.find((entry) => entry.zev === zevId) : undefined
    return membership ? relationOf(membership) : undefined
}

/**
 * Live invoices require community read access. A participant link alone grants access to
 * delivered copies (#862).
 */
export function hasCommunityWideAccess(user: User | null | undefined): boolean {
    if (!user) return false
    return user.role === 'admin'
        || (user.memberships ?? []).some((membership) => !!membership.access || (membership.roles?.length ?? 0) > 0)
}

/** Let creators with an existing participant inbox resume setup from Account. */
export function canResumeCommunitySetup(user: User | null | undefined): boolean {
    return user?.role === 'user' && !!user.may_create_zev && !user.impersonated_by
        && !user.must_change_password && !user.privileged_mfa
        && !user.memberships?.some(m => !m.zev_disabled && (m.access === 'manager' || m.roles?.length))
}

export function shellRoleForZev(user: User | null | undefined, zevId: string | null | undefined): ShellRole {
    return shellRoleFor(user, relationToZev(user, zevId))
}

/**
 * The note beside a page's community name: read-only access for a viewer
 * (the switcher's own label), nothing for anyone who can act there.
 */
export function scopeNoteKey(shellRole: ShellRole): string | undefined {
    return shellRole === 'viewer' ? 'nav.relation.viewer' : undefined
}

/** The selected community's scope note, translated. */
export function useScopeNote(): string | undefined {
    const { t } = useTranslation()
    const key = scopeNoteKey(useCommunityAccess().shellRole)
    return key ? t(key) : undefined
}

import { describe, expect, it } from 'vitest'
import {
    DEFAULT_ACCOUNT_FILTERS,
    accountStats,
    canDeleteAccount,
    canImpersonateAccount,
    filterAccounts,
    hasActiveFilters,
    linkableAccounts,
    needsTwoFactor,
} from '../src/features/accounts/accountList'
import type { AdminUser, Membership, MfaCompliance } from '../src/types/api'

const row = (zev: string) => ({ id: `p-${zev}`, valid_from: '2026-01-01', valid_to: null, live: true })
const member = (zev: string, over: Partial<Membership> = {}): Membership => ({
    zev,
    zev_name: zev.toUpperCase(),
    zev_disabled: false,
    access: null,
    participants: [row(zev)],
    ...over,
})

let nextId = 1
const account = (over: Partial<AdminUser> = {}): AdminUser => ({
    id: nextId++,
    username: `user${nextId}`,
    email: `user${nextId}@example.com`,
    first_name: 'Ada',
    last_name: 'Lovelace',
    role: 'user',
    must_change_password: false,
    preferred_zev: null,
    is_active: true,
    memberships: [],
    mfa_methods: [],
    mfa_compliance: null,
    last_login: '2026-09-01T10:00:00Z',
    ...over,
})

describe('filterAccounts', () => {
    const tenantInA = account({ username: 'tina', first_name: 'Tina', last_name: 'Tenant', memberships: [member('a')] })
    const ownerOfB = account({
        username: 'olga', first_name: 'Olga', last_name: 'Owner', role: 'user',
        memberships: [member('b', { access: 'manager' })],
    })
    const both = account({
        username: 'ben', first_name: 'Ben', last_name: 'Both', role: 'user',
        memberships: [member('a', { access: 'manager' }), member('b', { participants: [], access: 'manager' })],
    })
    const all = [tenantInA, ownerOfB, both]

    it('returns everyone, ordered by name, with no filters', () => {
        expect(filterAccounts(all, DEFAULT_ACCOUNT_FILTERS).map((a) => a.username)).toEqual(['ben', 'olga', 'tina'])
    })

    it('matches a community through any membership, owner or participant', () => {
        const inA = filterAccounts(all, { ...DEFAULT_ACCOUNT_FILTERS, zevId: 'a' }).map((a) => a.username)
        expect(inA).toEqual(['ben', 'tina'])
        const inB = filterAccounts(all, { ...DEFAULT_ACCOUNT_FILTERS, zevId: 'b' }).map((a) => a.username)
        expect(inB).toEqual(['ben', 'olga'])
    })

    it('filters by platform role', () => {
        const admin = account({ username: 'ada', role: 'admin' })
        expect(filterAccounts([...all, admin], { ...DEFAULT_ACCOUNT_FILTERS, role: 'admin' })).toEqual([admin])
        expect(filterAccounts([...all, admin], { ...DEFAULT_ACCOUNT_FILTERS, role: 'user' })).toHaveLength(3)
    })

    it('searches name, username and email case-insensitively', () => {
        expect(filterAccounts(all, { ...DEFAULT_ACCOUNT_FILTERS, search: ' OLG ' }).map((a) => a.username)).toEqual(['olga'])
        expect(filterAccounts(all, { ...DEFAULT_ACCOUNT_FILTERS, search: tenantInA.email.toUpperCase() })).toEqual([tenantInA])
    })

    it('finds a name in any word order and without its accents', () => {
        const rene = account({ username: 'rene', first_name: 'René', last_name: 'Zürcher' })
        expect(filterAccounts([...all, rene], { ...DEFAULT_ACCOUNT_FILTERS, search: 'zurcher rene' })).toEqual([rene])
    })

    it('combines filters conjunctively', () => {
        expect(filterAccounts(all, { search: 'b', role: 'user', zevId: 'a', mfaCompliance: 'all' }).map((a) => a.username)).toEqual(['ben'])
    })

    it('falls back to the username when an account has no name', () => {
        const nameless = account({ username: 'zed', first_name: '', last_name: '' })
        expect(filterAccounts([nameless], { ...DEFAULT_ACCOUNT_FILTERS, search: 'zed' })).toEqual([nameless])
    })
})

describe('hasActiveFilters', () => {
    it('is false for the defaults and for a whitespace-only search', () => {
        expect(hasActiveFilters(DEFAULT_ACCOUNT_FILTERS)).toBe(false)
        expect(hasActiveFilters({ ...DEFAULT_ACCOUNT_FILTERS, search: '   ' })).toBe(false)
    })

    it('is true once any filter narrows the list', () => {
        expect(hasActiveFilters({ ...DEFAULT_ACCOUNT_FILTERS, search: 'x' })).toBe(true)
        expect(hasActiveFilters({ ...DEFAULT_ACCOUNT_FILTERS, role: 'admin' })).toBe(true)
        expect(hasActiveFilters({ ...DEFAULT_ACCOUNT_FILTERS, zevId: 'a' })).toBe(true)
    })
})

describe('linkableAccounts', () => {
    it('offers every non-admin account, also one that already holds participant rows (#761)', () => {
        const free = account({ username: 'free' })
        const guest = account({ username: 'guest' })
        const taken = account({ username: 'taken', memberships: [member('a')] })
        const owner = account({ username: 'owner', memberships: [member('b', { access: 'manager', participants: [] })] })
        const admin = account({ username: 'admin', role: 'admin' })

        expect(linkableAccounts([taken, owner, admin, guest, free]).map((a) => a.username)).toEqual(
            ['free', 'guest', 'owner', 'taken'],
        )
    })
})

describe('account action guards', () => {
    it('blocks deleting an account that belongs to a community', () => {
        expect(canDeleteAccount(account())).toBe(true)
        expect(canDeleteAccount(account({ memberships: [member('a')] }))).toBe(false)
    })

    it('impersonates only active non-admin accounts that completed setup', () => {
        expect(canImpersonateAccount(account())).toBe(true)
        expect(canImpersonateAccount(account({ role: 'admin' }))).toBe(false)
        expect(canImpersonateAccount(account({ is_active: false }))).toBe(false)
        expect(canImpersonateAccount(account({ must_change_password: true }))).toBe(false)
    })
})

describe('accountStats', () => {
    it('counts accounts, two-factor accounts, accounts without a community, accounts needing two-factor, and accounts never signed in', () => {
        const stats = accountStats([
            account({ mfa_methods: ['totp'], memberships: [member('a')] }),
            account({ mfa_methods: ['passkey', 'totp'] }),
            account({ role: 'admin' }),
            account({ mfa_compliance: grace(), memberships: [member('a')] }),
            account({ mfa_compliance: overdue(), last_login: null }),
        ])
        expect(stats).toEqual({ total: 5, withTwoFactor: 2, guests: 2, needsTwoFactor: 2, neverSignedIn: 1 })
    })
})

const grace = (): MfaCompliance => ({ status: 'grace', deadline: '2026-12-01T00:00:00Z' })
const overdue = (): MfaCompliance => ({ status: 'overdue', deadline: '2026-01-01T00:00:00Z' })

describe('needsTwoFactor', () => {
    it('is true only for an account the policy names that has not enrolled', () => {
        expect(needsTwoFactor(account({ mfa_compliance: null }))).toBe(false)
        expect(needsTwoFactor(account({ mfa_compliance: { status: 'compliant', deadline: '2026-01-01T00:00:00Z' } }))).toBe(false)
        expect(needsTwoFactor(account({ mfa_compliance: grace() }))).toBe(true)
        expect(needsTwoFactor(account({ mfa_compliance: overdue() }))).toBe(true)
        expect(needsTwoFactor(account({ mfa_compliance: { status: 'overdue', deadline: null } }))).toBe(true)
    })
})

describe('filterAccounts (two-factor compliance)', () => {
    it('the needsTwoFactor filter keeps only grace and overdue accounts', () => {
        const ok = account({ username: 'ok', mfa_compliance: null })
        const late = account({ username: 'late', mfa_compliance: overdue() })
        const soon = account({ username: 'soon', mfa_compliance: grace() })
        const result = filterAccounts([ok, late, soon], { ...DEFAULT_ACCOUNT_FILTERS, mfaCompliance: 'needsTwoFactor' })
        expect(result.map((a) => a.username).sort()).toEqual(['late', 'soon'])
    })
})

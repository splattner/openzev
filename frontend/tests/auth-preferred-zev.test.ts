import { createRoot } from 'react-dom/client'
import MockAdapter from 'axios-mock-adapter'
import { api } from '../src/lib/api/client'
import { act, createElement, useEffect } from 'react'
import { QueryClient, QueryClientProvider, QueryObserver } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider, useAuth } from '../src/lib/auth'
import { AppSettingsProvider, useAppSettings } from '../src/lib/appSettings'
import { queryKeys } from '../src/lib/api/queryKeys'
import type { LoginResult } from '../src/lib/api/auth'
import { OAuthCallbackPage } from '../src/pages/OAuthCallbackPage'
import { getPasskey, PasskeyCancelledError } from '../src/lib/webauthn'
import { bindPageSession, endLocalSession } from '../src/lib/api/client'
import type { User } from '../src/types/api'
import { Layout } from '../src/components/Layout'
import { ProtectedRoute } from '../src/components/ProtectedRoute'
import { ManagedZevProvider } from '../src/lib/managedZev'
import { ToastProvider } from '../src/lib/toast'
import i18n from '../src/i18n'
import type { ReactNode } from 'react'

const apiAuth = vi.hoisted(() => ({
    fetchMe: vi.fn(),
    fetchAppSettings: vi.fn(),
    oauthTokenExchange: vi.fn(),
    impersonateParticipant: vi.fn(),
    login: vi.fn(),
    passkeyAuthenticateBegin: vi.fn(),
    logout: vi.fn(),
    stopImpersonation: vi.fn(),
    updateProfile: vi.fn(),
}))

vi.mock('../src/lib/api/auth', () => ({
    fetchMe: apiAuth.fetchMe,
    fetchAppSettings: apiAuth.fetchAppSettings,
    oauthTokenExchange: apiAuth.oauthTokenExchange,
    impersonateParticipant: apiAuth.impersonateParticipant,
    login: apiAuth.login,
    passkeyAuthenticateBegin: apiAuth.passkeyAuthenticateBegin,
    logout: apiAuth.logout,
    stopImpersonation: apiAuth.stopImpersonation,
    updateProfile: apiAuth.updateProfile,
}))

vi.mock('../src/lib/webauthn', async importOriginal => ({
    ...await importOriginal<typeof import('../src/lib/webauthn')>(),
    getPasskey: vi.fn(),
}))

const baseUser = (preferredZev: string | null): User => ({
    id: 1,
    username: 'owner1',
    email: 'owner1@example.com',
    first_name: 'Owner',
    last_name: 'One',
    role: 'user',
    must_change_password: false,
    preferred_zev: preferredZev,
})

const adminUser: User = {
    id: 9,
    username: 'admin1',
    email: 'admin1@example.com',
    first_name: 'Admin',
    last_name: 'One',
    role: 'admin',
    must_change_password: false,
    preferred_zev: null,
}

describe('AuthProvider profile and preference saves', () => {
    let container: HTMLDivElement
    let root: ReturnType<typeof createRoot>

    beforeEach(() => {
        apiAuth.fetchMe.mockReset()
        apiAuth.impersonateParticipant.mockReset()
        apiAuth.login.mockReset()
        apiAuth.logout.mockReset()
        apiAuth.stopImpersonation.mockReset()
        apiAuth.updateProfile.mockReset()
        apiAuth.fetchMe.mockResolvedValue(baseUser(null))
        apiAuth.impersonateParticipant.mockResolvedValue(undefined)
        apiAuth.login.mockResolvedValue({ mfaRequired: false })
        apiAuth.logout.mockResolvedValue(undefined)
        apiAuth.stopImpersonation.mockResolvedValue(undefined)
        container = document.createElement('div')
        document.body.appendChild(container)
        root = createRoot(container)
    })

    afterEach(() => {
        act(() => {
            root.unmount()
        })
        container.remove()
    })

    // AuthProvider clears the surrounding QueryClient's cache at session
    // boundaries (see #573), so tests need a real client to assert against
    // rather than the mocked-away `useAuth` returned by other suites.
    function renderProvider(queryClient = new QueryClient()) {
        const latest = { current: null as ReturnType<typeof useAuth> | null }

        function Harness() {
            const context = useAuth()
            useEffect(() => {
                latest.current = context
            }, [context])
            return null
        }

        act(() => {
            root.render(
                createElement(
                    QueryClientProvider,
                    { client: queryClient },
                    createElement(AuthProvider, null, createElement(Harness)),
                ),
            )
        })

        return latest
    }

    async function flush() {
        await act(async () => {
            await new Promise((resolve) => setTimeout(resolve, 0))
            await new Promise((resolve) => setTimeout(resolve, 0))
        })
    }

    it('keeps the session while a factor remains and clears private queries on final removal', async () => {
        const client = new QueryClient()
        const latest = renderProvider(client)
        await flush()
        const mock = new MockAdapter(api, { onNoMatch: 'throwException' })
        try {
            client.setQueryData(['private'], 'old')
            mock.onDelete('/auth/me/mfa/totp/').reply(204)
            await act(async () => { await api.delete('/auth/me/mfa/totp/') })
            expect(latest.current?.isAuthenticated).toBe(true)
            expect(client.getQueryData(['private'])).toBe('old')
            mock.onDelete('/auth/me/passkeys/last/').reply(204, undefined, { 'x-openzev-session-ended': 'true' })
            await act(async () => { await api.delete('/auth/me/passkeys/last/') })
            expect(latest.current?.isAuthenticated).toBe(false)
            expect(client.getQueryData(['private'])).toBeUndefined()
        } finally {
            mock.restore()
        }
    })

    it('merges only saved names into this session, including during an older refresh', async () => {
        const client = new QueryClient()
        const latest = renderProvider(client)
        await flush()
        client.setQueryData(queryKeys.auth.users(), [])
        const refresh = Promise.withResolvers<User>()
        apiAuth.fetchMe.mockReturnValueOnce(refresh.promise)
        const pending = latest.current!.refreshUser()
        const name = { first_name: 'Alex', last_name: 'Meier' }
        apiAuth.updateProfile.mockResolvedValue({ ...adminUser, id: 1, ...name })
        await act(async () => { expect(await latest.current!.saveProfileName(name)).toBe(true) })
        expect(apiAuth.updateProfile).toHaveBeenCalledWith(name)
        expect(latest.current!.user).toEqual({ ...baseUser(null), ...name })
        expect(client.getQueryState(queryKeys.auth.users())?.isInvalidated).toBe(true)
        await act(async () => {
            refresh.resolve(baseUser('new-preference'))
            expect(await pending).toEqual({ ...baseUser('new-preference'), ...name })
        })
        expect(latest.current!.user).toEqual({ ...baseUser('new-preference'), ...name })
    })

    it('replaces an in-flight first account list read after saving', async () => {
        const client = new QueryClient()
        const latest = renderProvider(client)
        await flush()
        const stale = Promise.withResolvers<User[]>()
        const saved = { ...baseUser(null), first_name: 'Alex' }
        const queryFn = vi.fn().mockReturnValueOnce(stale.promise).mockResolvedValue([saved])
        const accounts = new QueryObserver(client, { queryKey: queryKeys.auth.users(), queryFn })
        const unsubscribe = accounts.subscribe(() => undefined)
        apiAuth.updateProfile.mockResolvedValue(saved)
        await act(async () => { await latest.current!.saveProfileName({ first_name: saved.first_name }) })
        stale.resolve([baseUser(null)])
        await flush()
        expect(queryFn).toHaveBeenCalledTimes(2)
        expect(accounts.getCurrentResult().data).toEqual([saved])
        unsubscribe()
    })

    it('ignores outgoing profile saves after signing back in, even as the same user', async () => {
        const client = new QueryClient()
        const latest = renderProvider(client)
        await flush()
        const response = Promise.withResolvers<User>()
        apiAuth.updateProfile.mockReturnValueOnce(response.promise)
        const previous = latest.current!
        const name = { first_name: 'Late', last_name: 'Edit' }
        const pending = previous.saveProfileName(name)
        await act(async () => { await previous.login('owner1@example.com', 'password') })
        await act(async () => {
            response.resolve({ ...baseUser(null), ...name })
            expect(await pending).toBe(false)
            expect(await previous.saveProfileName(name)).toBe(false)
        })
        expect(apiAuth.updateProfile).toHaveBeenCalledTimes(1)
        expect(latest.current!.user).toEqual(baseUser(null))
    })

    it('keeps profile saves working when the current user dismisses passkey sign-in', async () => {
        const latest = renderProvider()
        await flush()
        apiAuth.passkeyAuthenticateBegin.mockResolvedValueOnce({})
        vi.mocked(getPasskey).mockRejectedValueOnce(new PasskeyCancelledError())
        await act(async () => {
            await expect(latest.current!.loginWithPasskey()).rejects.toBeInstanceOf(PasskeyCancelledError)
        })
        const name = { first_name: 'Alex' }
        apiAuth.updateProfile.mockResolvedValueOnce({ ...baseUser(null), ...name })
        await act(async () => { expect(await latest.current!.saveProfileName(name)).toBe(true) })
        expect(latest.current?.user?.first_name).toBe(name.first_name)
    })

    it('does not leave a retired identity in the shell when a new login fails', async () => {
        const latest = renderProvider()
        await flush()
        apiAuth.login.mockRejectedValueOnce(new Error('Refused'))
        await act(async () => {
            await expect(latest.current!.login('other@example.com', 'wrong')).rejects.toThrow('Refused')
        })
        expect(latest.current?.user).toBeNull()
    })

    it('persists rapid selections in order so the latest choice wins', async () => {
        const latest = renderProvider()
        await flush()
        expect(latest.current?.user?.preferred_zev).toBeNull()

        let resolveB!: (value: User) => void
        let resolveC!: (value: User) => void
        apiAuth.updateProfile
            .mockImplementationOnce(() => new Promise<User>((resolve) => { resolveB = resolve }))
            .mockImplementationOnce(() => new Promise<User>((resolve) => { resolveC = resolve }))

        let saveB!: Promise<void>
        let saveC!: Promise<void>
        act(() => {
            saveB = latest.current!.updatePreferredZev('zB')
            saveC = latest.current!.updatePreferredZev('zC')
        })

        // The second PATCH waits for the first: only one request in flight.
        await flush()
        expect(apiAuth.updateProfile).toHaveBeenCalledTimes(1)
        expect(apiAuth.updateProfile).toHaveBeenLastCalledWith({ preferred_zev: 'zB' })

        await act(async () => {
            resolveB(baseUser('zB'))
            await saveB
            await new Promise((resolve) => setTimeout(resolve, 0))
            await new Promise((resolve) => setTimeout(resolve, 0))
        })
        expect(apiAuth.updateProfile).toHaveBeenCalledTimes(2)
        expect(apiAuth.updateProfile).toHaveBeenLastCalledWith({ preferred_zev: 'zC' })
        // The superseded response must not clobber the newer save.
        expect(latest.current?.user?.preferred_zev).toBeNull()

        await act(async () => {
            resolveC(baseUser('zC'))
            await saveC
            await new Promise((resolve) => setTimeout(resolve, 0))
        })
        expect(latest.current?.user?.preferred_zev).toBe('zC')
    })

    it('a logout in flight drops the late response instead of resurrecting state', async () => {
        const latest = renderProvider()
        await flush()

        let resolveSave!: (value: User) => void
        apiAuth.updateProfile.mockImplementationOnce(
            () => new Promise<User>((resolve) => { resolveSave = resolve }),
        )

        let save!: Promise<void>
        act(() => {
            save = latest.current!.updatePreferredZev('zB')
        })
        // Let the chained PATCH dispatch while the session is still current.
        await flush()
        expect(apiAuth.updateProfile).toHaveBeenCalledTimes(1)

        act(() => {
            latest.current!.logout()
        })

        await act(async () => {
            resolveSave(baseUser('zB'))
            await save.catch(() => undefined)
            await new Promise((resolve) => setTimeout(resolve, 0))
        })

        expect(latest.current?.user).toBeNull()
    })

    it('a logout before the first save resolves cancels the queued second PATCH', async () => {
        const latest = renderProvider()
        await flush()

        let resolveB!: (value: User) => void
        apiAuth.updateProfile.mockImplementationOnce(
            () => new Promise<User>((resolve) => { resolveB = resolve }),
        )

        let saveB!: Promise<void>
        let saveC!: Promise<void>
        act(() => {
            saveB = latest.current!.updatePreferredZev('zB')
            saveC = latest.current!.updatePreferredZev('zC')
        })
        // The first PATCH dispatches while the session is still current …
        await flush()
        expect(apiAuth.updateProfile).toHaveBeenCalledTimes(1)

        // … then the user logs out while it is pending.
        act(() => {
            latest.current!.logout()
        })

        await act(async () => {
            resolveB(baseUser('zB'))
            await saveB.catch(() => undefined)
            await saveC.catch(() => undefined)
            await new Promise((resolve) => setTimeout(resolve, 0))
            await new Promise((resolve) => setTimeout(resolve, 0))
        })

        // The queued save must never dispatch under the next session's cookies.
        expect(apiAuth.updateProfile).toHaveBeenCalledTimes(1)
        expect(latest.current?.user).toBeNull()
    })
})

// Query keys such as ['invoices', 'list', 'all', 'all'] are not partitioned
// by user identity (see queryKeys.ts), so the cache itself is the boundary
// that must turn over at login, logout and each impersonation edge —
// otherwise one account's cached invoices or metering data can render for
// the next (#573).
describe('AuthProvider clears the query cache at session boundaries', () => {
    let container: HTMLDivElement
    let root: ReturnType<typeof createRoot>
    let queryClient: QueryClient

    beforeEach(() => {
        apiAuth.fetchMe.mockReset()
        apiAuth.impersonateParticipant.mockReset()
        apiAuth.login.mockReset()
        apiAuth.logout.mockReset()
        apiAuth.stopImpersonation.mockReset()
        apiAuth.fetchMe.mockResolvedValue(baseUser(null))
        apiAuth.impersonateParticipant.mockResolvedValue(undefined)
        apiAuth.login.mockResolvedValue({ mfaRequired: false })
        apiAuth.logout.mockResolvedValue(undefined)
        apiAuth.stopImpersonation.mockResolvedValue(undefined)
        queryClient = new QueryClient()
        container = document.createElement('div')
        document.body.appendChild(container)
        root = createRoot(container)
    })

    afterEach(() => {
        act(() => {
            root.unmount()
        })
        container.remove()
    })

    function renderProvider(content?: ReactNode) {
        const latest = { current: null as ReturnType<typeof useAuth> | null }

        function Harness() {
            const context = useAuth()
            useEffect(() => {
                latest.current = context
            }, [context])
            return null
        }

        act(() => {
            root.render(
                createElement(
                    QueryClientProvider,
                    { client: queryClient },
                    createElement(AuthProvider, null, createElement(Harness), content),
                ),
            )
        })

        return latest
    }

    async function flush() {
        await act(async () => {
            await new Promise((resolve) => setTimeout(resolve, 0))
            await new Promise((resolve) => setTimeout(resolve, 0))
        })
    }

    it.each(['success', 'failure'])('keeps a completed link sign-in after a late boot %s', async outcome => {
        const boot = Promise.withResolvers<User>()
        apiAuth.fetchMe.mockReturnValueOnce(boot.promise)
        const latest = renderProvider()
        queryClient.setQueryData(['invoices'], [{ id: 'previous' }])
        await act(async () => latest.current!.completeLinkSignIn())
        expect(latest.current?.user?.id).toBe(1)
        expect(latest.current?.isLoading).toBe(false)
        expect(queryClient.getQueryData(['invoices'])).toBeUndefined()

        await act(async () => {
            if (outcome === 'success') boot.resolve(adminUser)
            else boot.reject(new Error('Signed out'))
        })
        expect(latest.current?.user?.id).toBe(1)
        expect(latest.current?.isCurrentSession()).toBe(true)
    })

    it('retires pending boot work and the previous cache on a provider sign-in', async () => {
        let finishBoot!: (user: User) => void
        apiAuth.fetchMe.mockReturnValueOnce(new Promise<User>(resolve => { finishBoot = resolve }))
        const latest = renderProvider()
        await flush()
        queryClient.setQueryData(['private'], 'previous account')
        apiAuth.fetchMe.mockResolvedValue(adminUser)
        await act(async () => { await latest.current!.refreshUser('signed-in') })
        expect(queryClient.getQueryData(['private'])).toBeUndefined()
        await act(async () => { finishBoot(baseUser(null)) })
        expect(latest.current!.user?.id).toBe(adminUser.id)
        expect(latest.current!.isCurrentSession()).toBe(true)
    })

    it('warns when logout cannot be confirmed, with a retry that clears the warning', async () => {
        apiAuth.fetchMe.mockResolvedValue({ ...baseUser(null), session_context: 'original' })
        apiAuth.logout.mockRejectedValueOnce(new Error('offline'))
        const latest = renderProvider()
        await flush()
        const refreshAfterMutation = latest.current!.refreshUser
        act(() => latest.current!.logout())
        await flush()
        await act(async () => { await refreshAfterMutation() })
        expect(apiAuth.fetchMe).toHaveBeenCalledOnce()
        expect(latest.current!.logoutFailed).toBe(true)
        expect(latest.current!.user).toBeNull()
        act(() => latest.current!.logout())
        await flush()
        expect(latest.current!.logoutFailed).toBe(false)
        expect(apiAuth.logout.mock.calls).toEqual([['original'], ['original']])
    })

    it.each([true, false])('retires logout retry on a session switch, failed request first %s', async failureFirst => {
        apiAuth.fetchMe.mockResolvedValue({ ...baseUser(null), session_context: 'old' })
        const request = Promise.withResolvers<void>()
        apiAuth.logout.mockReturnValueOnce(request.promise)
        const latest = renderProvider()
        await flush()
        act(() => latest.current!.logout())
        if (failureFirst) await act(async () => request.reject(new Error('offline')))
        const previousAction = latest.current!.logout
        act(() => endLocalSession('changed'))
        if (!failureFirst) await act(async () => request.reject(new Error('offline')))
        bindPageSession('different')
        act(() => previousAction())
        expect(latest.current!.logoutFailed).toBe(false)
        expect(latest.current!.sessionChanged).toBe(true)
        expect(apiAuth.logout.mock.calls).toEqual([['old']])
    })

    it('finishes a pending stop before logout without restoring the admin page', async () => {
        apiAuth.fetchMe.mockResolvedValue({ ...baseUser(null), session_context: 'child', impersonated_by: adminUser })
        const stop = Promise.withResolvers<string>()
        apiAuth.stopImpersonation.mockReturnValueOnce(stop.promise)
        const latest = renderProvider()
        await flush()
        const pending = latest.current!.stopImpersonation()
        await flush()
        const signOut = Promise.withResolvers<void>()
        apiAuth.logout.mockReturnValueOnce(signOut.promise)
        act(() => latest.current!.logout())
        expect(latest.current!.user).toBeNull()
        expect(latest.current!.isLoading).toBe(true)
        expect(apiAuth.logout).not.toHaveBeenCalled()
        // Cookies were installed before the IndexedDB lease was released.
        // A late child response must not cancel the pending parent logout.
        act(() => endLocalSession('changed'))
        await act(async () => {
            stop.resolve('parent')
            expect(await pending).toBe(false)
        })
        expect(apiAuth.logout.mock.calls).toEqual([['parent']])
        expect(latest.current!.isLoading).toBe(true)
        await act(async () => signOut.resolve())
        expect(latest.current!.isLoading).toBe(false)
        expect(apiAuth.fetchMe).toHaveBeenCalledOnce()
        expect(latest.current!.user).toBeNull()
    })

    it('pins logout to the new child while the impersonated identity is loading', async () => {
        const identity = Promise.withResolvers<User>()
        apiAuth.fetchMe.mockResolvedValueOnce({ ...adminUser, session_context: 'parent' })
            .mockReturnValueOnce(identity.promise)
        apiAuth.impersonateParticipant.mockResolvedValueOnce('child')
        const latest = renderProvider()
        await flush()
        const logout = latest.current!.logout
        const pending = latest.current!.startImpersonation(42)
        await flush()
        expect(latest.current!.user).toBeNull()
        expect(latest.current!.isLoading).toBe(true)
        act(logout)
        await flush()
        expect(apiAuth.logout.mock.calls).toEqual([['child']])
        await act(async () => {
            identity.resolve({ ...baseUser(null), session_context: 'child' })
            await pending
        })
        expect(latest.current!.user).toBeNull()
        expect(latest.current!.isLoading).toBe(false)
    })

    it('retires retry when logout itself reports an already detached session', async () => {
        apiAuth.fetchMe.mockResolvedValue({ ...baseUser(null), session_context: 'old' })
        apiAuth.logout.mockRejectedValueOnce({ isAxiosError: true, response: { data: { code: 'session_changed' } } })
        const latest = renderProvider()
        await flush()
        bindPageSession()
        act(() => latest.current!.logout())
        await flush()
        expect(latest.current!.sessionChanged).toBe(true)
        expect(latest.current!.logoutFailed).toBe(false)
    })

    it('drops cached data on logout', async () => {
        const latest = renderProvider()
        await flush()
        queryClient.setQueryData(['invoices', 'list', 'all', 'all'], [{ id: 'inv-a' }])

        act(() => {
            latest.current!.logout()
        })
        await flush()

        expect(queryClient.getQueryData(['invoices', 'list', 'all', 'all'])).toBeUndefined()
    })

    it('drops the previous session\'s cache before a new login resolves', async () => {
        const latest = renderProvider()
        await flush()
        queryClient.setQueryData(['invoices', 'list', 'all', 'all'], [{ id: 'inv-a' }])

        await act(async () => {
            await latest.current!.login('owner2@example.com', 'pw')
        })

        expect(queryClient.getQueryData(['invoices', 'list', 'all', 'all'])).toBeUndefined()
    })

    it('drops cached and pending participant settings when OAuth signs in an admin', async () => {
        const exchange = Promise.withResolvers<LoginResult>()
        const oldSettings = Promise.withResolvers<object>()
        const participant = { updated_at: 'participant' }
        const admin = { updated_at: 'admin', mfa_required: true, mfa_grace_period_days: 14 }
        const key = queryKeys.auth.appSettings()
        queryClient.setQueryData(key, participant)
        apiAuth.oauthTokenExchange.mockReturnValueOnce(exchange.promise)
        apiAuth.fetchAppSettings.mockReturnValueOnce(oldSettings.promise).mockResolvedValue(admin)
        apiAuth.fetchMe.mockResolvedValueOnce(baseUser(null)).mockResolvedValue(adminUser)

        function Policy() {
            const { settings } = useAppSettings()
            return createElement('output', null, settings.mfa_required ? settings.mfa_grace_period_days : 'unavailable')
        }
        const latest = renderProvider(createElement(AppSettingsProvider, null,
            createElement(Policy),
            createElement(MemoryRouter, { initialEntries: ['/oauth/callback?code=example'] },
                createElement(Routes, null,
                    createElement(Route, { path: '/oauth/callback', element: createElement(OAuthCallbackPage) }),
                    createElement(Route, { path: '/', element: null }),
                ))))
        await flush()
        const previousSession = latest.current!.isCurrentSession
        expect(previousSession()).toBe(true)
        expect(latest.current!.user?.role).toBe('user')
        expect(queryClient.getQueryData(key)).toEqual(participant)
        expect(queryClient.isFetching({ queryKey: key })).toBe(1)
        await act(async () => exchange.resolve({ mfaRequired: false }))
        await flush()
        expect(previousSession()).toBe(false)
        expect(latest.current!.user?.role).toBe('admin')
        await act(async () => oldSettings.resolve(participant))
        await flush()
        expect(queryClient.getQueryData(key)).toEqual(admin)
        expect(container.querySelector('output')?.textContent).toBe('14')
    })

    it('drops the admin\'s cache when impersonation starts', async () => {
        apiAuth.fetchMe.mockResolvedValue(adminUser)
        const latest = renderProvider()
        await flush()
        expect(latest.current?.user?.role).toBe('admin')
        queryClient.setQueryData(['invoices', 'list', 'all', 'all'], [{ id: 'admin-inv' }])

        await act(async () => {
            await latest.current!.startImpersonation(42)
        })

        expect(queryClient.getQueryData(['invoices', 'list', 'all', 'all'])).toBeUndefined()
    })

    it('allows fresh admin actions after refused impersonation without reviving old ones', async () => {
        apiAuth.fetchMe.mockResolvedValue(adminUser)
        apiAuth.impersonateParticipant.mockRejectedValue(new Error('Inactive account'))
        const latest = renderProvider()
        await flush()
        const oldSession = latest.current!.isCurrentSession

        await act(async () => {
            await expect(latest.current!.startImpersonation(42)).rejects.toThrow('Inactive account')
        })

        expect(oldSession()).toBe(false)
        expect(latest.current!.isCurrentSession()).toBe(true)
        expect(latest.current!.user).toEqual(adminUser)
    })

    it('clears the local identity if it cannot verify who is signed in after impersonation', async () => {
        apiAuth.fetchMe.mockResolvedValueOnce(adminUser).mockRejectedValueOnce(new Error('Unavailable'))
        const latest = renderProvider()
        await flush()
        await act(async () => {
            await expect(latest.current!.startImpersonation(42)).rejects.toThrow('Unavailable')
        })
        expect(latest.current!.user).toBeNull()
        expect(latest.current!.isCurrentSession()).toBe(false)
    })

    it('does not reload the admin after logout during an impersonation attempt', async () => {
        apiAuth.fetchMe.mockResolvedValue(adminUser)
        const request = Promise.withResolvers<void>()
        apiAuth.impersonateParticipant.mockReturnValueOnce(request.promise)
        const latest = renderProvider()
        await flush()
        const pending = latest.current!.startImpersonation(42)
        await flush()
        act(() => latest.current!.logout())
        await act(async () => {
            request.reject(new Error('Inactive account'))
            await expect(pending).rejects.toThrow('Inactive account')
        })
        expect(apiAuth.fetchMe).toHaveBeenCalledTimes(1)
        expect(latest.current!.user).toBeNull()
    })

    it('drops the impersonated participant\'s cache when impersonation stops', async () => {
        const latest = renderProvider()
        await flush()
        queryClient.setQueryData(['invoices', 'list', 'all', 'all'], [{ id: 'participant-inv' }])

        await act(async () => {
            await latest.current!.stopImpersonation()
        })

        expect(queryClient.getQueryData(['invoices', 'list', 'all', 'all'])).toBeUndefined()
    })

    it.each(['enrol', 'password', 'download'] as const)('retires private data on an MFA denial during %s', async mode => {
        const user: User = { ...baseUser('z1'), privileged_mfa: mode === 'download' ? undefined : mode }
        apiAuth.fetchMe.mockResolvedValue(user)
        const latest = renderProvider()
        await flush()
        queryClient.setQueryData(['private'], 'cached')
        const mock = new MockAdapter(api, { onNoMatch: 'throwException' })
        try {
            const denial = { code: 'privileged_mfa_required' }
            const blob = new Blob([JSON.stringify(denial)], { type: 'application/json' })
            // jsdom versions without Blob.text still need the browser's response contract.
            if (!blob.text) Object.assign(blob, { text: async () => JSON.stringify(denial) })
            mock.onGet('/unrelated').reply(403, { code: 'permission_denied' })
            mock.onGet('/protected').reply(403, mode === 'download' ? blob : denial)
            await act(async () => { await expect(api.get('/unrelated')).rejects.toBeDefined() })
            expect(latest.current?.user).toEqual(user)
            await act(async () => { await expect(api.get('/protected')).rejects.toBeDefined() })
            expect(latest.current?.user?.privileged_mfa).toBe('sign_in')
            expect(latest.current?.user?.preferred_zev).toBeNull()
            expect(queryClient.getQueryData(['private'])).toBeUndefined()
            expect(apiAuth.logout).not.toHaveBeenCalled()
        } finally {
            mock.restore()
        }
    })

    it.each(['read', 'stop'])('clears an impersonation when refresh rejects a %s request', async action => {
        apiAuth.fetchMe.mockResolvedValue({ ...baseUser(null), impersonated_by: adminUser })
        const latest = renderProvider()
        await flush()
        queryClient.setQueryData(['private'], 'participant')
        const mock = new MockAdapter(api, { onNoMatch: 'throwException' })
        try {
            const stop = '/auth/users/stop-impersonation/'
            apiAuth.stopImpersonation.mockImplementationOnce(() => api.post(stop))
            mock.onPost(stop).reply(401)
            mock.onGet('/protected').reply(401)
            mock.onPost('/auth/token/refresh/').reply(401, { code: 'impersonation_session_expired' })
            await act(async () => {
                const request = action === 'stop' ? latest.current!.stopImpersonation() : api.get('/protected')
                await expect(request).rejects.toMatchObject({
                    response: { data: { code: 'impersonation_session_expired' } },
                })
            })
            await flush()
            expect(latest.current?.user).toBeNull()
            expect(queryClient.getQueryData(['private'])).toBeUndefined()
            expect(apiAuth.logout).not.toHaveBeenCalled()
        } finally {
            mock.restore()
        }
    })

    it('clears expired impersonation locally without calling logout', async () => {
        apiAuth.fetchMe.mockResolvedValue({ ...baseUser(null), impersonated_by: adminUser })
        const error = { isAxiosError: true, response: { data: { code: 'impersonation_session_expired' } } }
        apiAuth.stopImpersonation.mockRejectedValue(error)
        const latest = renderProvider()
        await flush()
        queryClient.setQueryData(['invoices', 'list', 'all', 'all'], [{ id: 'participant-inv' }])

        await act(async () => {
            await expect(latest.current!.stopImpersonation()).rejects.toEqual(error)
        })

        expect(latest.current?.user).toBeNull()
        expect(latest.current?.isImpersonating).toBe(false)
        expect(queryClient.getQueryData(['invoices', 'list', 'all', 'all'])).toBeUndefined()
        expect(apiAuth.fetchMe).toHaveBeenCalledTimes(1)
        expect(apiAuth.logout).not.toHaveBeenCalled()
    })

    it('enables fresh saves after verifying the session when stopping fails with a network error', async () => {
        const participant = { ...baseUser(null), impersonated_by: adminUser }
        apiAuth.fetchMe.mockResolvedValue(participant)
        const error = new Error('Network unavailable')
        apiAuth.stopImpersonation.mockRejectedValue(error)
        const latest = renderProvider()
        await flush()
        const previousSession = latest.current!.isCurrentSession

        const previous = latest.current!
        await act(async () => { await expect(previous.stopImpersonation()).rejects.toEqual(error) })
        expect(latest.current?.user).toEqual(participant)
        expect(previousSession()).toBe(false)
        expect(latest.current!.isCurrentSession()).toBe(true)
        expect(apiAuth.fetchMe).toHaveBeenCalledTimes(2)
        expect(apiAuth.logout).not.toHaveBeenCalled()
        expect(await previous.saveProfileName({ first_name: 'Old' })).toBe(false)
        apiAuth.updateProfile.mockResolvedValue({ ...participant, first_name: 'Alex' })
        await act(async () => { expect(await latest.current!.saveProfileName({ first_name: 'Alex' })).toBe(true) })
        expect(latest.current?.user?.first_name).toBe('Alex')
        queryClient.setQueryData(['private'], 'participant')
        const mock = new MockAdapter(api, { onNoMatch: 'throwException' })
        try {
            mock.onGet('/protected').reply(401)
            mock.onPost('/auth/token/refresh/').reply(401, { code: 'impersonation_session_expired' })
            await act(async () => {
                await expect(api.get('/protected')).rejects.toMatchObject({
                    response: { data: { code: 'impersonation_session_expired' } },
                })
            })
            await flush()
        } finally {
            mock.restore()
        }
        expect(latest.current?.user).toBeNull()
        expect(queryClient.getQueryData(['private'])).toBeUndefined()
        expect(apiAuth.logout).not.toHaveBeenCalled()
    })

    it('clears the local identity if a failed stop cannot be verified', async () => {
        apiAuth.fetchMe.mockResolvedValueOnce({ ...baseUser(null), impersonated_by: adminUser })
        const error = new Error('Network unavailable')
        apiAuth.stopImpersonation.mockRejectedValue(error)
        const latest = renderProvider()
        await flush()
        apiAuth.fetchMe.mockRejectedValueOnce(error)
        await act(async () => { await expect(latest.current!.stopImpersonation()).rejects.toEqual(error) })
        expect(latest.current?.user).toBeNull()
        expect(apiAuth.logout).not.toHaveBeenCalled()
    })

    it('clears the participant identity while restoration reloads, including on failure', async () => {
        apiAuth.fetchMe.mockResolvedValue({ ...baseUser(null), impersonated_by: adminUser })
        const latest = renderProvider()
        await flush()
        let rejectMe!: (error: Error) => void
        apiAuth.fetchMe.mockImplementationOnce(() => new Promise<User>((_, reject) => { rejectMe = reject }))
        const error = new Error('Identity reload unavailable')
        const stopped = latest.current!.stopImpersonation()
        const rejected = expect(stopped).rejects.toEqual(error)
        await flush()

        expect(latest.current?.user).toBeNull()
        expect(latest.current?.isLoading).toBe(true)
        await act(async () => {
            rejectMe(error)
            await rejected
        })

        expect(latest.current?.user).toBeNull()
        expect(latest.current?.isLoading).toBe(false)
        expect(apiAuth.logout).not.toHaveBeenCalled()
    })

    it.each(['logout', 'restoration', 'expiry'])('ignores a late identity response after %s', async (transition) => {
        const participant = { ...baseUser(null), impersonated_by: adminUser }
        apiAuth.fetchMe.mockResolvedValue(participant)
        const latest = renderProvider()
        await flush()
        let resolveMe!: (value: User) => void
        apiAuth.fetchMe.mockImplementationOnce(() => new Promise<User>(resolve => { resolveMe = resolve }))
        const pending = latest.current!.refreshUser()
        apiAuth.fetchMe.mockResolvedValue(adminUser)
        const error = { isAxiosError: true, response: { data: { code: 'impersonation_session_expired' } } }
        await act(async () => {
            if (transition === 'logout') latest.current!.logout()
            else if (transition === 'expiry') {
                apiAuth.stopImpersonation.mockRejectedValueOnce(error)
                await expect(latest.current!.stopImpersonation()).rejects.toEqual(error)
            } else await latest.current!.stopImpersonation()
        })
        const expected = transition === 'restoration' ? adminUser : null
        expect(latest.current?.user).toEqual(expected)

        await act(async () => {
            resolveMe(participant)
            await pending
        })

        expect(latest.current?.user).toEqual(expected)
    })

    it('redirects expired impersonation to login and keeps the translated recovery toast', async () => {
        await i18n.changeLanguage('en')
        apiAuth.fetchMe.mockResolvedValue({ ...baseUser(null), impersonated_by: adminUser })
        apiAuth.stopImpersonation.mockRejectedValue({
            isAxiosError: true, response: { data: { code: 'impersonation_session_expired' } },
        })
        function LoginLocation() {
            return createElement('output', null, useLocation().pathname)
        }
        renderProvider(createElement(ToastProvider, null,
            createElement(MemoryRouter, { initialEntries: ['/'] },
                createElement(ManagedZevProvider, null,
                    createElement(Routes, null,
                        createElement(Route, { path: '/', element: createElement(ProtectedRoute, {
                            allowUnlinked: true, children: createElement(Layout),
                        }) }),
                        createElement(Route, { path: '/login', element: createElement(LoginLocation) }),
                    ),
                ),
            ),
        ))
        await flush()
        const stop = Array.from(container.querySelectorAll('button')).find(button => button.textContent === 'Stop')
        expect(stop).toBeDefined()

        await act(async () => { stop!.click() })
        await flush()

        expect(container.querySelector('output')?.textContent).toBe('/login')
        expect(container.querySelector('.toast')?.textContent).toBe('Impersonation ended. Sign in again.')
        expect(apiAuth.fetchMe).toHaveBeenCalledTimes(1)
        expect(apiAuth.logout).not.toHaveBeenCalled()
    })

    it('cancels an in-flight request so its late response cannot repopulate the cache for the next account', async () => {
        const latest = renderProvider()
        await flush()

        // Participant A's dashboard is mid-fetch when the account switches —
        // this reproduces the issue's "delayed request" scenario.
        let resolveInvoices!: (value: unknown) => void
        const pending = queryClient.fetchQuery({
            queryKey: ['invoices', 'list', 'all', 'all'],
            queryFn: () => new Promise((resolve) => { resolveInvoices = resolve }),
        })
        // Attach a handler in this tick — cancelQueries() rejects it inside
        // logout()'s own async work below, and Node flags a rejection as
        // unhandled unless a .catch already exists by the time that happens.
        const settled = pending.catch(() => undefined)

        act(() => {
            latest.current!.logout()
        })
        await flush()

        // Participant A's response finally arrives after the switch.
        await act(async () => {
            resolveInvoices([{ id: 'stale-for-a' }])
            await settled
            await new Promise((resolve) => setTimeout(resolve, 0))
        })

        expect(queryClient.getQueryData(['invoices', 'list', 'all', 'all'])).toBeUndefined()
    })
})

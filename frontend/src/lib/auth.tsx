import { createContext, useCallback, useContext, useEffect, useEffectEvent, useMemo, useRef, useState, type ReactNode } from 'react'
import { isAxiosError } from 'axios'
import { useQueryClient } from '@tanstack/react-query'
import {
    fetchMe,
    impersonateParticipant as impersonateParticipantRequest,
    login as loginRequest,
    logout as logoutRequest,
    passkeyAuthenticateBegin,
    passkeyAuthenticateComplete,
    stopImpersonation as stopImpersonationRequest,
    submitMfaChallenge,
    updateProfile,
} from './api/auth'
import type { User } from '../types/api'
import { apiErrorPayload, sessionErrorCode } from './api/errors'
import { api, sessionEnded as responseEnded } from './api/client'
import { runSessionExchange } from './linkVisit'
import { queryKeys } from './api/queryKeys'
import { consumeOAuthDestination } from './signInDestination'
import { captureSignIn, bindPageSession, currentPageSession, endLocalSession } from './api/client'
import { observeSession } from './sessionActivity'
import { getPasskey } from './webauthn'

/** Either the session is live (cookies set, `user` is the signed-in
 * account) or the account has a second factor and `completeMfaChallenge`
 * must be called with `mfaToken` + a code before one exists. */
export type LoginOutcome =
    | { status: 'authenticated'; user: User }
    | { status: 'mfa_required'; mfaToken: string; methods: ('totp' | 'recovery_code')[] }

export class SignInProfileError extends Error {}

interface AuthContextValue {
    user: User | null
    /** Remains valid for the session that supplied this user, including after navigation. */
    isCurrentSession: () => boolean
    isAuthenticated: boolean
    sessionEnded: boolean
    sessionExpiring: boolean
    sessionChanged: boolean
    logoutFailed: boolean
    isLoading: boolean
    isImpersonating: boolean
    impersonator: User | null
    login: (email: string, password: string) => Promise<LoginOutcome>
    completeMfaChallenge: (mfaToken: string, code: string) => Promise<User>
    /** Sign in with a passkey — no password (ADR 0020). Throws
     * `PasskeyCancelledError` when the user dismisses the browser prompt. */
    loginWithPasskey: (email?: string) => Promise<User>
    /** Adopt the session returned by a public link, including its MFA step. */
    completeLinkSignIn: () => Promise<User | undefined>
    refreshUser: (transition?: 'signed-in' | { isCurrent: () => boolean }) => Promise<User | null>
    saveProfileName: (name: Partial<Pick<User, 'first_name' | 'last_name'>>) => Promise<boolean>
    /** Persist the account's default community and refresh the cached user. */
    updatePreferredZev: (zevId: string | null) => Promise<void>
    startImpersonation: (participantUserId: number) => Promise<void>
    stopImpersonation: () => Promise<boolean>
    logoutStatus: 'failed' | 'pending' | 'checking' | 'confirmed' | null
    checkLogout: () => Promise<boolean>
    logout: () => void
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

/** `bootUser`: the `fetchMe()` boot started, used for the first identity load instead of a second request. */
export function AuthProvider({ children, bootUser }: { children: ReactNode; bootUser?: Promise<User> }) {
    const [user, setUser] = useState<User | null>(null)
    const [isLoading, setIsLoading] = useState(true)
    const [logoutStatus, setLogoutStatus] = useState<AuthContextValue['logoutStatus']>(null)
    const [sessionExpiring, setSessionExpiring] = useState(false)
    const [sessionEnded, setSessionEnded] = useState(false)
    const [sessionChanged, setSessionChanged] = useState(false)
    const [logoutFailed, setLogoutFailed] = useState(false)
    const queryClient = useQueryClient()
    const sessionVersion = useRef(0)
    const lastNameSave = useRef<Pick<User, 'id' | 'first_name' | 'last_name'> | null>(null)
    const switching = useRef<Promise<string | undefined> | null>(null)
    const awaitingLogoutTarget = useRef(false)
    const retryContext = useRef<string | undefined>(undefined)
    const [userSessionVersion, setUserSessionVersion] = useState(0)

    // Serializes preference saves per user: each PATCH waits for the previous
    // one, and only the latest save for the current user merges its response.
    const prefSaveRef = useRef<{ userId: number | null; seq: number; tail: Promise<unknown> }>({
        userId: null,
        seq: 0,
        tail: Promise.resolve(),
    })

    // Discard identity loads and preference saves from the outgoing session.
    function invalidateSessionRequests() {
        sessionVersion.current += 1
        lastNameSave.current = null
        prefSaveRef.current = { userId: null, seq: 0, tail: Promise.resolve() }
    }

    // Cancel in-flight queries before clearing on login, logout and both impersonation
    // transitions. Most keys omit the account ID, so late responses could expose the previous
    // account's data (#573).
    const resetQueryCache = useCallback(async () => {
        await queryClient.cancelQueries()
        queryClient.clear()
    }, [queryClient])

    // A rejected or unfinished sign-in must not leave a retired user in the shell.
    const beginSignIn = useCallback(async () => {
        invalidateSessionRequests()
        setUser(null)
        await resetQueryCache()
    }, [resetQueryCache])

    async function loadCurrentUser(request?: Promise<User>, isCurrent?: () => boolean, belongsToSignIn?: () => boolean) {
        const version = sessionVersion.current
        if (belongsToSignIn && !belongsToSignIn()) throw new Error('Sign-in changed')
        const snapshot = lastNameSave.current
        const response = await (request ?? fetchMe())
        if (belongsToSignIn && !belongsToSignIn()) throw new Error('Sign-in changed')
        // An older refresh can still supply memberships, but cannot undo a completed edit.
        const saved = lastNameSave.current
        const me = saved && saved !== snapshot && saved.id === response.id ? { ...response, ...saved } : response
        if (version === sessionVersion.current && (!isCurrent || isCurrent())) {
            bindPageSession(me.session_context)
            setSessionEnded(false)
            setSessionChanged(false)
            setLogoutFailed(false)
            retryContext.current = undefined
            setUser(me)
            setLogoutStatus(null)
            setUserSessionVersion(version)
            // A successful sign-in can supersede a stalled boot request.
            setIsLoading(false)
        }
        return me
    }

    async function loadSignedInUser() {
        try {
            return await loadCurrentUser(undefined, undefined, captureSignIn())
        } catch (cause) {
            throw new SignInProfileError('Unable to load the signed-in user', { cause })
        }
    }

    useEffect(() => {
        const version = sessionVersion.current
        void loadCurrentUser(bootUser)
            .catch(() => {
                if (version === sessionVersion.current) setUser(null)
            })
            .finally(() => setIsLoading(false))
    }, [bootUser])

    // A dated grant or the enforcement deadline can take effect while a tab
    // is open. Retire its cache and show setup without replaying the request.
    useEffect(() => {
        if (!user || user.privileged_mfa === 'sign_in') return
        const version = userSessionVersion
        const id = api.interceptors.response.use(response => {
            if (sessionVersion.current === version && responseEnded(response)) {
                invalidateSessionRequests()
                setUser(null)
                void resetQueryCache()
            }
            return response
        }, async error => {
            const code = await sessionErrorCode(error)
            if (sessionVersion.current === version && user.impersonated_by && code === 'impersonation_session_expired') {
                invalidateSessionRequests()
                setUser(null)
                await resetQueryCache()
            } else if (sessionVersion.current === version && code === 'privileged_mfa_required') {
                invalidateSessionRequests()
                setUser({ ...user, memberships: [], preferred_zev: null, privileged_mfa: 'sign_in' })
                await resetQueryCache()
            }
            throw error
        })
        return () => api.interceptors.response.eject(id)
    }, [user, userSessionVersion, resetQueryCache])

    useEffect(() => {
        function ended(event: Event) {
            // The browser may already have the new cookies while the switch
            // transport is releasing its lock. Ignore the outgoing page here.
            if (awaitingLogoutTarget.current) return
            invalidateSessionRequests()
            retryContext.current = undefined
            setLogoutFailed(false)
            setLogoutStatus(null)
            setSessionChanged(event instanceof CustomEvent && event.detail === 'changed')
            setSessionEnded(true)
            setIsLoading(false)
            setUser(null)
            void resetQueryCache()
        }
        window.addEventListener('openzev:session-ended', ended)
        return () => window.removeEventListener('openzev:session-ended', ended)
    }, [resetQueryCache])

    // Setup can only use the deadline from /me. A policy change while the
    // page is open must stop activity without restarting the countdown.
    const canUseActivity = useEffectEvent(() => !user?.must_change_password && !user?.privileged_mfa)
    useEffect(() => {
        if (user?.session_context && user.session_remaining_seconds !== undefined) {
            return observeSession(user.session_remaining_seconds, setSessionExpiring, () => canUseActivity())
        }
    }, [user?.session_context, user?.session_remaining_seconds])

    const value = useMemo<AuthContextValue>(
        () => ({
            user,
            isCurrentSession: () => user !== null && userSessionVersion === sessionVersion.current,
            isAuthenticated: Boolean(user),
            sessionEnded,
            sessionExpiring,
            sessionChanged,
            logoutFailed,
            isLoading,
            isImpersonating: Boolean(user?.impersonated_by),
            impersonator: user?.impersonated_by ?? null,
            login: (email, password) => runSessionExchange<LoginOutcome>(async () => {
                await beginSignIn()
                const result = await loginRequest(email, password)
                if (result.mfaRequired) {
                    // No session yet — nothing to load. The cache was
                    // already reset above, which is correct either way:
                    // whichever account completes the challenge (or none)
                    // must not see a stale previous session's data.
                    return { status: 'mfa_required', mfaToken: result.mfaToken, methods: result.methods }
                }
                const user = await loadSignedInUser()
                return { status: 'authenticated', user }
            }),
            completeMfaChallenge: (mfaToken, code) => runSessionExchange<User>(async () => {
                await beginSignIn()
                await submitMfaChallenge(mfaToken, code)
                return loadSignedInUser()
            }),
            loginWithPasskey: (email) => runSessionExchange<User>(async () => {
                // Dismissing the browser prompt leaves any existing session intact.
                const options = await passkeyAuthenticateBegin(email)
                const assertion = await getPasskey(options)
                await beginSignIn()
                await passkeyAuthenticateComplete(assertion)
                return loadSignedInUser()
            }),
            async completeLinkSignIn() {
                // The browser accepted the cookies even if the link page has
                // gone away. Always reconcile the account and its cached data.
                invalidateSessionRequests()
                const version = sessionVersion.current
                setIsLoading(true)
                setUser(null)
                try {
                    await resetQueryCache()
                    if (version !== sessionVersion.current) return
                    const me = await loadSignedInUser()
                    if (version === sessionVersion.current) return me
                } finally {
                    if (version === sessionVersion.current) setIsLoading(false)
                }
            },
            async refreshUser(transition) {
                if (transition === 'signed-in') {
                    // Link, provider and invitation endpoints have installed new
                    // cookies. Retire outstanding boot and profile requests first.
                    invalidateSessionRequests()
                    setUser(null)
                    setIsLoading(false)
                    const version = sessionVersion.current
                    await resetQueryCache()
                    if (version !== sessionVersion.current) return null
                } else if (!user || userSessionVersion !== sessionVersion.current) {
                    // Mutation callbacks can run after logout or a login switch.
                    return null
                }
                const version = sessionVersion.current
                const isCurrent = transition === 'signed-in' ? undefined : transition?.isCurrent
                const me = transition === 'signed-in' ? await loadSignedInUser() : await loadCurrentUser(undefined, isCurrent)
                return version === sessionVersion.current ? me : null
            },
            async saveProfileName(name) {
                if (!user || userSessionVersion !== sessionVersion.current) return false
                const saved = await updateProfile(name)
                if (saved.id !== user.id || userSessionVersion !== sessionVersion.current) return false
                // A preference or access change may have completed since this request started.
                const fields = { id: saved.id, first_name: saved.first_name, last_name: saved.last_name }
                lastNameSave.current = fields
                setUser(current => current?.id === saved.id ? { ...current, ...fields } : current)
                // Invalidation alone can reuse an unfinished first load from before the save.
                for (const queryKey of [queryKeys.auth.users(), queryKeys.teams(user.id), queryKeys.zev.accessRoot]) {
                    void queryClient.cancelQueries({ queryKey })
                    void queryClient.invalidateQueries({ queryKey })
                }
                return true
            },
            async updatePreferredZev(zevId: string | null) {
                const callerId = user?.id ?? null
                const slot = prefSaveRef.current
                if (slot.userId !== callerId) {
                    slot.userId = callerId
                    slot.seq = 0
                }
                const mySeq = (slot.seq += 1)
                const run = slot.tail
                    .catch(() => undefined)
                    .then(() =>
                        // Dispatch guard: the session may have turned over while
                        // queued. Never issue a PATCH under the next account's
                        // cookies. Skipped saves resolve null, which the merge
                        // below already ignores.
                        prefSaveRef.current !== slot ? null : updateProfile({ preferred_zev: zevId }),
                    )
                // Keep the chain alive for later saves even when this one fails.
                slot.tail = run.catch(() => undefined)
                const me = await run
                // Drop late responses from a superseded save, account switch, or logout.
                const latest = prefSaveRef.current
                if (latest.userId !== callerId || latest.seq !== mySeq) return
                setUser((current) =>
                    current && me && current.id === me.id
                        ? { ...current, preferred_zev: me.preferred_zev }
                        : current,
                )
            },
            async startImpersonation(participantUserId: number) {
                if (!user || user.role !== 'admin') {
                    throw new Error('Only admins can impersonate participants.')
                }
                invalidateSessionRequests()
                const version = sessionVersion.current
                await resetQueryCache()
                if (version !== sessionVersion.current) return
                const request = impersonateParticipantRequest(participantUserId)
                switching.current = request
                try {
                    try {
                        await request
                    } finally {
                        // A refusal also retired the admin's previous guard.
                        if (version === sessionVersion.current) {
                            setIsLoading(true)
                            setUser(null)
                            await loadCurrentUser()
                        }
                    }
                } finally {
                    if (switching.current === request) switching.current = null
                    if (version === sessionVersion.current) setIsLoading(false)
                }
            },
            async stopImpersonation() {
                invalidateSessionRequests()
                const version = sessionVersion.current
                await resetQueryCache()
                if (version !== sessionVersion.current) return false
                const request = stopImpersonationRequest()
                switching.current = request
                try {
                    try {
                        await request
                    } catch (error) {
                        if (version !== sessionVersion.current) return false
                        if (apiErrorPayload(error)?.code === 'impersonation_session_expired') {
                            bindPageSession()
                            setUser(null)
                            await resetQueryCache()
                        } else if (currentPageSession() === user?.session_context) {
                            // A lost response may still have changed the session cookies.
                            await loadCurrentUser().catch(() => {
                                if (sessionVersion.current === version) setUser(null)
                            })
                        } else {
                            setUser(null)
                        }
                        throw error
                    }
                    if (version !== sessionVersion.current) return false
                    setIsLoading(true)
                    setUser(null)
                    await loadCurrentUser()
                    return version === sessionVersion.current
                } finally {
                    if (switching.current === request) switching.current = null
                    if (version === sessionVersion.current) setIsLoading(false)
                }
            },
            logoutStatus,
            async checkLogout() {
                const version = sessionVersion.current
                setLogoutStatus('checking')
                bindPageSession()
                try {
                    await loadCurrentUser()
                    return version === sessionVersion.current
                } catch (error) {
                    if (version === sessionVersion.current) {
                        const signedOut = isAxiosError(error) && error.config?.url === '/auth/token/refresh/'
                            && error.response?.status === 401
                        if (signedOut) {
                            setLogoutFailed(false)
                            retryContext.current = undefined
                        }
                        setLogoutStatus(signedOut ? 'confirmed' : 'failed')
                    }
                    return false
                }
            },
            logout() {
                if (!user && (!logoutFailed || !retryContext.current)) return
                const transition = switching.current
                awaitingLogoutTarget.current = Boolean(transition)
                let target = user?.session_context ?? retryContext.current
                invalidateSessionRequests()
                // An abandoned OAuth flow can leave an email link in this tab.
                consumeOAuthDestination()
                // Keep the protected route on the loading screen. Login-page
                // queries must not start under the previous cookie binding.
                setIsLoading(true)
                setUser(null)
                void resetQueryCache()
                const version = sessionVersion.current
                setLogoutFailed(false)
                setLogoutStatus('pending')
                // A successful in-flight switch has replaced the cookies in this
                // same tab. Finish it before choosing the logout handle.
                async function finishLogout() {
                    if (transition) {
                        await transition.then(result => {
                            target = result ?? target
                        }, () => undefined)
                        awaitingLogoutTarget.current = false
                    }
                    if (version !== sessionVersion.current) return
                    try {
                        await logoutRequest(target)
                        if (version === sessionVersion.current) {
                            retryContext.current = undefined
                            setLogoutStatus(null)
                        }
                    } catch (error) {
                        if (version !== sessionVersion.current) return
                        if (apiErrorPayload(error)?.code === 'session_changed') {
                            endLocalSession('changed')
                            return
                        }
                        retryContext.current = target
                        setLogoutFailed(true)
                        setLogoutStatus('failed')
                    } finally {
                        if (version === sessionVersion.current) setIsLoading(false)
                    }
                }
                void finishLogout()
            },
        }),
        [beginSignIn, queryClient, isLoading, logoutStatus, logoutFailed, resetQueryCache, sessionChanged, sessionEnded, sessionExpiring, user, userSessionVersion],
    )

    return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
    const context = useContext(AuthContext)
    if (!context) {
        throw new Error('useAuth must be used within AuthProvider')
    }
    return context
}

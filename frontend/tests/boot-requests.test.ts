import { describe, it, expect, vi, afterEach } from 'vitest'
import { act, createElement, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { AppRoutes, preloadRoute } from '../src/components/AppRoutes'
import { AuthProvider, useAuth } from '../src/lib/auth'
import { consumeMagicLink } from '../src/lib/api/public'
import type { User } from '../src/types/api'

// Boot fetches the URL's page chunk while `/auth/me/` is in flight, and AuthProvider uses that boot request.
const loaded = vi.hoisted(() => [] as string[])
const fetchMe = vi.hoisted(() => vi.fn())

vi.mock('../src/lib/api/auth', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../src/lib/api/auth')>()),
    fetchMe,
}))
vi.mock('../src/components/Layout', () => ({ Layout: () => null }))
vi.mock('../src/pages/HomePage', () => (loaded.push('home'), { HomePage: () => null }))
vi.mock('../src/pages/DashboardPage', () => (loaded.push('dashboard'), { DashboardPage: () => null }))
vi.mock('../src/pages/InvoiceDetailPage', () => (loaded.push('invoice-detail'), { InvoiceDetailPage: () => null }))
vi.mock('../src/pages/LoginPage', () => ({ LoginPage: () => 'Sign in' }))
vi.mock('../src/lib/api/public', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../src/lib/api/public')>()),
    consumeMagicLink: vi.fn(),
}))

it.each([['/', 'home'], ['/billing/invoices/42', 'invoice-detail']])('preloads the page chunk %s renders, and no other', async (path, page) => {
    loaded.length = 0
    preloadRoute(path)
    await vi.waitFor(() => expect(loaded).toEqual([page]))
})

describe('AuthProvider bootUser', () => {
    const cleanups: (() => void)[] = []
    afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

    async function render(bootUser: Promise<User>) {
        const auth = { current: null as ReturnType<typeof useAuth> | null }
        function Harness() {
            const context = useAuth()
            useEffect(() => { auth.current = context }, [context])
            return null
        }
        const container = document.createElement('div')
        const root = createRoot(container)
        cleanups.push(() => act(() => root.unmount()))
        await act(async () => root.render(createElement(QueryClientProvider, { client: new QueryClient() },
            createElement(AuthProvider, { bootUser }, createElement(Harness)))))
        await act(() => new Promise((resolve) => setTimeout(resolve, 0)))
        return auth
    }

    it('signs in with the boot request instead of asking again', async () => {
        fetchMe.mockReset()
        const auth = await render(Promise.resolve({ id: 3, username: 'anna' } as User))
        expect(auth.current).toMatchObject({ isLoading: false, user: { id: 3 } })
        expect(fetchMe).not.toHaveBeenCalled()

        fetchMe.mockResolvedValue({ id: 3, username: 'anne' }) // later identity loads are fresh requests
        await act(() => auth.current!.refreshUser())
        expect(fetchMe).toHaveBeenCalledOnce()
    })

    it('treats a failed boot request as signed out', async () => {
        const failed = Promise.reject(new Error('401'))
        failed.catch(() => undefined) // as main.tsx does
        const auth = await render(failed)
        expect(auth.current).toMatchObject({ isLoading: false, user: null, isAuthenticated: false })
    })

    async function renderRoute(path: string, bootUser: Promise<User>) {
        const container = document.createElement('div')
        const root = createRoot(container)
        cleanups.push(() => act(() => root.unmount()))
        await act(async () => root.render(createElement(QueryClientProvider, { client: new QueryClient() },
            createElement(AuthProvider, { bootUser },
                createElement(MemoryRouter, { initialEntries: [path] }, createElement(AppRoutes))))))
        return container
    }

    it('renders the password form while the startup identity is still pending', async () => {
        const boot = Promise.withResolvers<User>()
        const container = await renderRoute('/login', boot.promise)
        await vi.waitFor(() => expect(container.textContent).toContain('Sign in'))
        await act(async () => boot.resolve({ id: 1 } as User))
    })

    it('holds automatic link redemption until startup identity and refresh settle', async () => {
        const boot = Promise.withResolvers<User>()
        vi.mocked(consumeMagicLink).mockResolvedValue({ mfaRequired: true, mfaToken: 'pending', methods: ['totp'] })
        const container = await renderRoute('/signin/#token=example', boot.promise)
        await vi.waitFor(() => expect(container.querySelector('[role="status"]')).not.toBeNull())
        expect(consumeMagicLink).not.toHaveBeenCalled()
        await act(async () => boot.resolve({ id: 1 } as User))
        await vi.waitFor(() => expect(container.querySelector('input[autocomplete="one-time-code"]')).not.toBeNull())
        expect(consumeMagicLink).toHaveBeenCalledExactlyOnceWith('example')
    })
})
